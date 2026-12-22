#!/usr/bin/env python3
"""Optional local JPL geometric reference + exact-grid evaluation (no network)."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from observation_io import *

C=299792458.0

def make_predictor(meta,kernel,step_s=2.0):
    """Path length in the Earth-centred frame, with light travel time and a nominal lunar radius.

    The frame matters. Seen from the solar system's centre, Earth and Moon share a 30 km/s motion
    that shifts a one-way path by up to about 0.7 Hz at 2250 MHz. Clocks on the Moon and Earth
    cancel that shift, so it must not appear in the prediction. Working Earth-centred avoids it."""
    from astropy import units as u
    from astropy.coordinates import EarthLocation,get_body_barycentric
    from astropy.time import Time
    from astropy.utils import iers
    iers.conf.auto_download=False
    step=finite(step_s)
    if not 0<step<=30:raise ValueError("step_s must be >0 and <=30")
    loc=EarthLocation.from_geodetic(float(meta["lon"])*u.deg,float(meta["lat"])*u.deg,float(meta.get("alt_m",0))*u.m)
    radius=1737400.0
    def moon(t):return (get_body_barycentric("moon",t)-get_body_barycentric("earth",t)).xyz.to_value(u.m)
    def station(t):return loc.get_gcrs_posvel(t)[0].xyz.to_value(u.m)
    def path(t):
        rx=station(t);down=3.8e8
        for _ in range(6):
            bounce=t-down/C*u.s;point=moon(bounce);down=np.linalg.norm(point-rx)-radius
        if meta["path"]!="eme":return down
        up=down
        for _ in range(6):up=np.linalg.norm(point-station(bounce-up/C*u.s))-radius
        return down+up
    def predict(when):
        t=Time(when,scale="utc");v=-float(meta["freq_hz"])*(path(t+step*u.s)-path(t-step*u.s))/(2*step*C)
        return finite(v)
    return predict

def find_kernel(kernel):
    """'builtin' is Astropy's own approximate Moon. Anything else must be a local SPK file."""
    if str(kernel)=="builtin":return "builtin","builtin"
    path=Path(kernel).resolve()
    if not path.is_file():raise ValueError("Supply an existing offline JPL SPK kernel, or the word builtin")
    return str(path),digest(path)

def generate(source,kernel,output,step_s=2.0):
    from astropy.coordinates import solar_system_ephemeris
    data=Path(source).read_bytes();m,rows=observation(data);kernel,kh=find_kernel(kernel)
    if Path(output).exists():raise FileExistsError(output)
    with solar_system_ephemeris.set(kernel):
        predict=make_predictor(m,kernel,step_s)
        table=[{"utc":r["utc"],"predicted_hz":format(predict(r["utc"]),".9f")} for r in rows]
    if find_kernel(kernel)[1]!=kh:raise ValueError("Kernel changed during analysis")
    import astropy
    md={"dataset_sha256":hashlib.sha256(data).hexdigest(),"provider":"Astropy built-in approximate Moon" if kh=="builtin" else "Astropy + local JPL SPK","model":"Earth-centred geometry / approximate lunar radius / offline IERS","kernel_sha256":kh,"difference_step_s":step_s,"astropy_version":astropy.__version__}
    exclusive_write(output,csv_bytes(md,table,["utc","predicted_hz"],validate=False))

def reference(source,ref):
    """Match exact timestamps and exact observation SHA; reject extrapolation or duplicates."""
    data=Path(source).read_bytes();m,rows=observation(data);raw=Path(ref).read_bytes();md={};lines=[]
    for line in raw.decode("utf-8-sig").splitlines():
        if line.startswith("#"):
            if lines:raise ValueError("Reference metadata after header")
            if ":" not in line:continue
            k,v=line[1:].split(":",1);k=k.strip()
            if k in md:raise ValueError("Duplicate reference metadata")
            md[k]=v.strip()
        elif line.strip():lines.append(line)
    if md.get("dataset_sha256")!=hashlib.sha256(data).hexdigest() or not md.get("provider") or not md.get("model"):raise ValueError("Reference SHA/provenance mismatch")
    reader=csv.DictReader(lines)
    if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not {"utc","predicted_hz"}.issubset(reader.fieldnames):raise ValueError("Reference needs utc,predicted_hz")
    table=[]
    for r in reader:
        if None in r or any(v is None for v in r.values()):raise ValueError("Invalid reference row")
        table.append((parse_time(r["utc"]),finite(r["predicted_hz"])))
    if len(table)!=len(rows) or any(t!=r["t"] for (t,_),r in zip(table,rows)):raise ValueError("Reference UTC grid must exactly match sorted observation")
    d=np.array([r["offset_hz"]-p for (_,p),r in zip(table,rows)])
    if not np.isfinite(d).all():raise ValueError("Nonfinite residual")
    return {"schema":"moon-miner/reference-review-v1","dataset_sha256":hashlib.sha256(data).hexdigest(),"reference_sha256":hashlib.sha256(raw).hexdigest(),"source":m.get("source","unknown"),"provider":md["provider"],"model":md["model"],"readings":len(d),"mean_residual_hz":float(np.mean(d)),"rms_residual_hz":float(np.sqrt(np.mean(d*d))),"max_abs_residual_hz":float(np.max(abs(d))),"note":"Reference data are not authenticated by the observation signature. Validate provider/model; no calibrated uncertainty claim."}

def check_fixture(kernel,fixture,tolerance=.3):
    from astropy.coordinates import solar_system_ephemeris
    data=json.loads(Path(fixture).read_text());station=data["station"];results=[]
    tolerance=finite(tolerance)
    if tolerance<=0:raise ValueError("Tolerance must be positive")
    kernel,kh=find_kernel(kernel)
    with solar_system_ephemeris.set(kernel):
        for path,freq,stamp,truth,_ in data["rows"]:
            m={"lat":station["lat"],"lon":station["lon"],"alt_m":station["alt"],"freq_hz":freq,"path":path}
            pred=make_predictor(m,kernel)(utc(dt.datetime.fromtimestamp(stamp,UTC)))
            results.append({"path":path,"utc":utc(dt.datetime.fromtimestamp(stamp,UTC)),"reference_hz":truth,"prediction_hz":pred,"difference_hz":pred-truth})
    maximum=max(abs(r["difference_hz"]) for r in results)
    return {"fixture":str(fixture),"kernel_sha256":kh,"max_abs_difference_hz":maximum,"tolerance_hz":tolerance,"passed":maximum<=tolerance,"rows":results}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    g=sub.add_parser("generate");g.add_argument("csv");g.add_argument("kernel");g.add_argument("output");g.add_argument("--step-s",type=float,default=2.0)
    r=sub.add_parser("compare");r.add_argument("csv");r.add_argument("reference")
    c=sub.add_parser("check-fixture");c.add_argument("kernel",nargs="?",default="builtin");c.add_argument("--fixture",default=str(Path(__file__).resolve().parents[1]/"tests/jpl_reference.json"));c.add_argument("--tolerance-hz",type=float,default=.3)
    a=p.parse_args()
    try:
        if a.command=="generate":generate(a.csv,a.kernel,a.output,a.step_s);return 0
        if a.command=="compare":print(json.dumps(reference(a.csv,a.reference),indent=2));return 0
        result=check_fixture(a.kernel,a.fixture,a.tolerance_hz);print(json.dumps(result,indent=2));return 0 if result["passed"] else 1
    except (ValueError,KeyError,TypeError,OSError,ImportError) as e:print(f"Reference refused: {e}",file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
