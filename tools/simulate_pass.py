# Makes the two simulated recordings. Truth = JPL DE421 + ERFA Earth rotation, independent of the page's own model.
import numpy as np, erfa, de421, datetime as dt, json
from jplephem import Ephemeris
eph=Ephemeris(de421); C=299792458.
lat,lon,alt=40.0,-100.0,800.
def moon(u): return eph.position('moon',2440587.5+(u+69.184)/86400).reshape(3)*1e3
x0=erfa.gd2gc(1,np.radians(lon),np.radians(lat),alt)
def st(u):
    return erfa.c2t06a(2440587.5,(u+69.184)/86400,2440587.5,u/86400,0,0).T@x0
n=np.linalg.norm
def path(u,kind):
    s=st(u);d=3.8e8
    for _ in range(5): m=moon(u-d/C); d=n(m-s)-1737400
    if kind!='eme': return d
    q=3.8e8
    for _ in range(5): q=n(m-st(u-(d+q)/C))-1737400
    return d+q
def el(u):
    s=st(u);v=moon(u)-s
    up=erfa.c2t06a(2440587.5,(u+69.184)/86400,2440587.5,u/86400,0,0).T@np.array([np.cos(np.radians(lat))*np.cos(np.radians(lon)),np.cos(np.radians(lat))*np.sin(np.radians(lon)),np.sin(np.radians(lat))])
    return np.degrees(np.arcsin(v@up/n(v)))
t0=int(dt.datetime(2026,12,19,12,tzinfo=dt.timezone.utc).timestamp())
T=[u for u in range(t0,t0+86400,60) if el(u)>12]
# keep the first continuous run
T=[u for i,u in enumerate(T) if u-T[0]==60*i]
E=np.array([el(u) for u in T])
truth={}
def make(name,title,f0,kind,seed,noise,snr0,every,drop):
    true=np.array([-f0*(path(u+5,kind)-path(u-5,kind))/10/C for u in T])
    truth[name]=[T,true.tolist(),E.tolist(),f0,kind]
    r=np.random.default_rng(seed); k=np.arange(len(T))/len(T)
    snr=snr0+5*np.sin(np.radians(E))+r.normal(0,.7,len(T))
    meas=true+0.9+0.7*np.sin(2.2*np.pi*k+.6)+r.normal(0,noise,len(T))
    rows=[f"{dt.datetime.fromtimestamp(u,dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ},{m:.2f},{s:.1f}" for u,m,s in zip(T,meas,snr)]
    rows=[x for i,x in enumerate(rows) if i%every==0 and i not in drop]
    hd=f"""# title: {title}
# source: simulated
# station: N0CALL
# lat: {lat}
# lon: {lon}
# alt_m: {alt:.0f}
# freq_hz: {f0:.0f}
# path: {kind}
# time_reference: simulated GPS-disciplined clock
utc,offset_hz,snr_db
"""
    open(name,'w',newline='\n').write(hd+'\n'.join(rows)+'\n')
make('sample.csv','Simulated moonbounce pass',1296.1e6,'eme',97,1.05,-21,1,range(212,219))
make('sample-direct.csv','Simulated Moon-to-Earth link',2250e6,'moon-to-earth',41,.35,12,2,())
json.dump(truth,open('truth.json','w'))
