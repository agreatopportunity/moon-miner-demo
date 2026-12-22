"""Strict, browser-compatible observation I/O shared by receive-only tools."""
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import os
from pathlib import Path

UTC = dt.timezone.utc
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?", re.I)

def finite(value):
    if isinstance(value, bool) or not NUMBER.fullmatch(str(value)):
        raise ValueError(f"Expected numeric value: {value!r}")
    n = float(value)
    if not math.isfinite(n): raise ValueError("Non-finite number")
    return n

def parse_time(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z",value):
        raise ValueError("Expected ISO UTC ending Z, with at most millisecond resolution")
    t=dt.datetime.fromisoformat(value[:-1]+"+00:00")
    if not 1950<=t.year<=2100: raise ValueError("Date outside supported range")
    return t

def utc(t):
    # Millisecond truncation is explicit; duplicate times are rejected.
    return t.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00","Z")

def digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def validate_meta(meta):
    if not isinstance(meta,dict): raise ValueError("Metadata must be a JSON object")
    for k,v in meta.items():
        if not re.fullmatch(r"[A-Za-z0-9_]+",k) or k!=k.lower() or not isinstance(v,(str,int,float)) or isinstance(v,bool) or "\n" in str(v) or "\r" in str(v):
            raise ValueError(f"Unsupported metadata field: {k}")
        if isinstance(v,float) and not math.isfinite(v): raise ValueError("Non-finite metadata")
    lat,lon,alt,freq=[finite(meta.get(k,0) if k=="alt_m" else meta[k]) for k in ("lat","lon","alt_m","freq_hz")]
    if not (-90<=lat<=90 and -180<=lon<=180 and -500<=alt<=10000 and 0<freq<=1e12):raise ValueError("Station position/frequency out of range")
    if meta.get("path") not in ("eme","moon-to-earth"):raise ValueError("path must be eme or moon-to-earth")
    return meta

def observation(data):
    meta={}; lines=[]
    for raw in data.decode("utf-8-sig").splitlines():
        line=raw.strip()
        if not line:continue
        if line.startswith("#"):
            if lines:raise ValueError("Metadata after column header")
            if ":" not in line:continue
            k,v=line[1:].split(":",1);k=k.strip().lower()
            if k in meta:raise ValueError("Duplicate metadata: "+k)
            meta[k]=v.strip()
        else:lines.append(line)
    validate_meta(meta)
    reader=csv.DictReader(lines)
    if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not {"utc","offset_hz"}.issubset(reader.fieldnames):raise ValueError("Expected utc and offset_hz")
    rows=[]
    for r in reader:
        if None in r or any(v is None for v in r.values()):raise ValueError("Malformed row")
        t=parse_time(r["utc"])
        row={"utc":utc(t),"t":t,"offset_hz":finite(r["offset_hz"])}
        if r.get("snr_db","")!="":row["snr_db"]=finite(r["snr_db"])
        rows.append(row)
        if len(rows)>20000:raise ValueError("Too many observations")
    rows.sort(key=lambda r:r["t"])
    if len(rows)<2 or any(a["t"]>=b["t"] for a,b in zip(rows,rows[1:])):raise ValueError("Need 2–20,000 unique timestamps")
    return meta,rows

def csv_bytes(meta,rows,fields,validate=True):
    out=io.StringIO(newline="")
    for k,v in meta.items():out.write(f"# {k}: {v}\n")
    writer=csv.DictWriter(out,fields,lineterminator="\n",extrasaction="ignore")
    writer.writeheader();writer.writerows(rows)
    data=out.getvalue().encode("utf-8")
    if validate:observation(data)
    if len(data)>5_000_000:raise ValueError("Output exceeds browser limit")
    return data

def exclusive_write(path,data):
    # Reserve output filename atomically, never overwrite existing evidence.
    p=Path(path)
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data)
    except Exception:
        p.unlink(missing_ok=True)
        raise

def json_bytes(obj):
    return (json.dumps(obj,indent=2,allow_nan=False)+"\n").encode("utf-8")
