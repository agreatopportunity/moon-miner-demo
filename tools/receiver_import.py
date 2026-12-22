#!/usr/bin/env python3
"""Receive-only offline log / IQ importer. IQ peaks are unverified candidates."""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path
import numpy as np
from observation_io import *

def ingest_log(source,output,meta,utc_column="utc",frequency_column="frequency_hz",offset=False):
    m=validate_meta(dict(meta));declared=m.get("source","unknown")
    if Path(output).exists():raise FileExistsError(output)
    input_hash=digest(source);freq=finite(m["freq_hz"]);rows=[]
    with open(source,newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not {utc_column,frequency_column}.issubset(reader.fieldnames):
            raise ValueError("Missing or ambiguous columns")
        for r in reader:
            if None in r or any(v is None for v in r.values()):raise ValueError("Ragged log row")
            y=finite(r[frequency_column])-(0 if offset else freq)
            row={"utc":utc(parse_time(r[utc_column])),"offset_hz":format(y,".9f")}
            if r.get("snr_db","")!="":row["snr_db"]=finite(r["snr_db"])
            rows.append(row)
            if len(rows)>20000:raise ValueError("Too many log rows")
    if input_hash!=digest(source):raise ValueError("Input changed during import")
    m.update(source="simulated" if declared=="simulated" else "receiver_log_unverified",input_source=declared,input_sha256=input_hash,ingest_method="frequency-log-v1")
    data=csv_bytes(m,rows,["utc","offset_hz","snr_db"]);exclusive_write(output,data)
    return {"rows":len(rows),"source":m["source"],"dataset_sha256":digest(output)}

def ingest_iq(source,output,report,meta,*,start,sample_rate,center_hz,block_seconds,search_center_hz=0,search_hz,fmt="cf32le",peak_db=18,dominance_db=6,max_drift_hz_s=20,min_run=2):
    """Windowed FFT candidate search with conservative heuristic gates, not calibrated detection."""
    m=validate_meta(dict(meta));declared=m.get("source","unknown")
    if len({Path(p).resolve() for p in (source,output,report)})!=3:raise ValueError("Input, output, report must be different")
    if Path(output).exists() or Path(report).exists():raise FileExistsError("Refusing to overwrite output/report")
    fs,center,win,band,sc,pdb,ddb,drift=map(finite,[sample_rate,center_hz,block_seconds,search_hz,search_center_hz,peak_db,dominance_db,max_drift_hz_s])
    if fs<=0 or win<=0 or band<=0 or center<=0 or abs(sc)+band>=fs/2 or pdb<15 or ddb<3 or drift<=0 or type(min_run) is not int or min_run<2:
        raise ValueError("Invalid settings (minimum peak 15 dB; dominance 3 dB; consecutive windows >=2; search within Nyquist)")
    n=round(fs*win)
    if not 64<=n<=2_000_000 or n/fs<.001:raise ValueError("Window size outside supported range")
    if fmt not in ("cf32le","ci16le"):raise ValueError("Unsupported raw IQ format")
    scale=1 if fmt=="cf32le" else 2;dtype=np.dtype("<c8" if scale==1 else "<i2")
    size=Path(source).stat().st_size; window_bytes=n*scale*dtype.itemsize
    sample_bytes=scale*dtype.itemsize
    if size%sample_bytes:raise ValueError("File size does not fit this IQ format; check --format")
    # Real captures rarely end on a window boundary. Leave the short tail out and say so.
    count,tail=size//window_bytes,(size%window_bytes)//sample_bytes
    if not 2<=count<=20000:raise ValueError("Need 2–20,000 complete windows")
    raw=np.memmap(source,dtype=dtype,mode="r");start_time=parse_time(start);input_hash=digest(source)
    bins=np.fft.fftshift(np.fft.fftfreq(n,1/fs));mask=np.flatnonzero(abs(bins-sc)<=band)
    if len(mask)<17:raise ValueError("Search band needs >=17 FFT bins for a meaningful local noise estimate")
    # Most SDRs show a false spike at their own centre frequency. Skip it, so it is neither
    # accepted as a signal nor allowed to hide a real one beside it.
    mask=mask[abs(bins[mask])>4*fs/n]
    if len(mask)<17:raise ValueError("Search band is too narrow once the receiver centre is skipped")
    window=np.hanning(n);nominal=finite(m["freq_hz"]);decisions=[]
    for i in range(count):
        t=utc(start_time+dt.timedelta(seconds=(i*n+(n-1)/2)/fs))
        row={"window":i,"utc":t,"status":"rejected","reason":None,"candidate_offset_hz":None,"peak_to_median_db":None,"peak_dominance_db":None}
        decisions.append(row)
        block=raw[i*n*scale:(i+1)*n*scale]
        if scale==2 and np.any((block==-32768)|(block==32767)):row["reason"]="integer_clipping";continue
        x=np.asarray(block,dtype=np.complex128) if scale==1 else block[::2].astype(float)+1j*block[1::2].astype(float)
        if not np.isfinite(x).all():row["reason"]="nonfinite_samples";continue
        p=abs(np.fft.fftshift(np.fft.fft(x*window)))**2;k=int(mask[np.argmax(p[mask])])
        if k<=mask[0]+2 or k>=mask[-1]-2:row["reason"]="search_edge";continue
        if max(p[k-1],p[k+1])>p[k]:row["reason"]="beside_receiver_centre";continue
        noise_bins=p[mask[abs(mask-k)>3]]
        med=float(np.median(noise_bins));other=float(np.max(noise_bins));peak=float(p[k])
        if peak<=0 or not np.isfinite(peak):row["reason"]="no_nonzero_peak";continue
        if med<=0 or other<=0:row["reason"]="noise_floor_unresolved";continue
        contrast=10*np.log10(peak/med);dominance=10*np.log10(peak/other)
        row["peak_to_median_db"]=float(contrast);row["peak_dominance_db"]=float(dominance)
        if contrast<pdb:row["reason"]="below_peak_threshold";continue
        if dominance<ddb:row["reason"]="ambiguous_competing_peak";continue
        a,b,c=np.log(np.maximum(p[k-1:k+2],1e-300));den=a-2*b+c
        frac=float(np.clip(.5*(a-c)/den,-.5,.5)) if den<0 else 0
        offset=float(center+bins[k]+frac*fs/n-nominal)
        row.update(candidate_offset_hz=offset,status="provisional",reason="awaiting_continuity")
    # Keep only adjacent runs whose peak follows the configured maximum step.
    group=[]
    def flush():
        for j in group:
            decisions[j]["status"]="candidate" if len(group)>=min_run else "rejected"
            decisions[j]["reason"]="persistent_peak_unverified" if len(group)>=min_run else "insufficient_continuity"
        group.clear()
    for i,d in enumerate(decisions):
        if d["status"]!="provisional":flush();continue
        if group and abs(d["candidate_offset_hz"]-decisions[group[-1]]["candidate_offset_hz"])>drift*n/fs:flush()
        group.append(i)
    flush()
    accepted=[d for d in decisions if d["status"]=="candidate"]
    if input_hash!=digest(source):raise ValueError("Input changed during analysis")
    out_source="simulated" if declared=="simulated" else "iq_candidate_unverified"
    settings={"format":fmt,"sample_rate_hz":fs,"rf_center_hz":center,"block_samples":n,"search_center_hz":sc,"search_half_width_hz":band,"peak_threshold_db":pdb,"dominance_threshold_db":ddb,"max_drift_hz_s":drift,"min_consecutive_windows":min_run}
    info={"schema":"moon-miner/iq-detection-report-v1","source":out_source,"input_source":declared,"input_sha256":input_hash,"settings":settings,"windows_total":count,"unused_tail_samples":tail,"candidate_windows":len(accepted),"rejected_windows":count-len(accepted),"output_csv_written":False,"dataset_sha256":None,"note":"Heuristic spectral candidates only; not calibrated SNR, source identification or proof of lunar reflection. RFI may pass; weak/drifting signals may be rejected.","windows":decisions}
    if len(accepted)>=2:
        m.update(source=out_source,input_source=declared,input_sha256=input_hash,ingest_method="iq-candidate-fft-v2",iq_windows_total=count,iq_candidate_windows=len(accepted),iq_rejected_windows=count-len(accepted),iq_peak_threshold_db=pdb,iq_dominance_threshold_db=ddb,iq_max_drift_hz_s=drift,iq_min_run=min_run,iq_sample_rate_hz=fs,iq_block_samples=n,iq_search_center_hz=sc,iq_search_half_width_hz=band,iq_rf_center_hz=center,iq_format=fmt)
        rows=[{"utc":d["utc"],"offset_hz":format(d["candidate_offset_hz"],".9f")} for d in accepted]
        data=csv_bytes(m,rows,["utc","offset_hz"]);info["dataset_sha256"]=hashlib.sha256(data).hexdigest();info["output_csv_written"]=True
        # Publish CSV, then report; if report cannot be written, remove our new CSV.
        exclusive_write(output,data)
        try:exclusive_write(report,json_bytes(info))
        except Exception:Path(output).unlink();raise
    else:exclusive_write(report,json_bytes(info))
    return info

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    log=sub.add_parser("log",help="Convert frequency log")
    for k in ("input","metadata","output"):log.add_argument(k)
    log.add_argument("--utc-column",default="utc");log.add_argument("--frequency-column",default="frequency_hz");log.add_argument("--offset",action="store_true")
    iq=sub.add_parser("iq",help="Detect persistent spectral candidates from raw IQ")
    for k in ("input","metadata","output","report"):iq.add_argument(k)
    for k in ("sample-rate","center-hz","block-seconds","search-hz"):iq.add_argument("--"+k,type=float,required=True)
    iq.add_argument("--start",required=True);iq.add_argument("--format",choices=["cf32le","ci16le"],default="cf32le");iq.add_argument("--search-center-hz",type=float,default=0);iq.add_argument("--peak-db",type=float,default=18);iq.add_argument("--dominance-db",type=float,default=6);iq.add_argument("--max-drift-hz-s",type=float,default=20);iq.add_argument("--min-run",type=int,default=2)
    a=parser.parse_args()
    try:
        meta=json.loads(Path(a.metadata).read_text())
        if a.command=="log":r=ingest_log(a.input,a.output,meta,a.utc_column,a.frequency_column,a.offset);print(json.dumps(r,indent=2));return 0
        r=ingest_iq(a.input,a.output,a.report,meta,start=a.start,sample_rate=a.sample_rate,center_hz=a.center_hz,block_seconds=a.block_seconds,search_center_hz=a.search_center_hz,search_hz=a.search_hz,fmt=a.format,peak_db=a.peak_db,dominance_db=a.dominance_db,max_drift_hz_s=a.max_drift_hz_s,min_run=a.min_run)
        print(json.dumps({k:v for k,v in r.items() if k!="windows"},indent=2))
        return 0 if r["output_csv_written"] else 1
    except (ValueError,KeyError,OSError,TypeError) as e:print(f"Import refused: {e}",file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
