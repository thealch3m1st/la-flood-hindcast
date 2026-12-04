"""Live rain on the model rain grid (rain_grid.json, 0.01 deg).
Observed: MRMS PrecipRate (2-min instantaneous rate) averaged into 15-min blocks, then, once MRMS MultiSensor
QPE 1-h Pass1 for that hour exists, rescaled cell by cell so the hour matches the gauge-corrected total
(the same pattern-times-hourly rule the hindcast used with Pass2). Forecast: HRRR hourly APCP (f01..f18),
fetched by byte range from the .idx and regridded bilinearly. Everything is cached under live/cache."""
import os, io, gzip, json, math, time, datetime as dt, numpy as np, requests, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from concurrent.futures import ThreadPoolExecutor
from common import LIVE, utc, iso, log, UTC
MRMS="https://noaa-mrms-pds.s3.amazonaws.com"; HRRR="https://noaa-hrrr-bdp-pds.s3.amazonaws.com"
S=requests.Session(); S.headers["User-Agent"]="la-flood-hindcast live (research)"
def get(url,**kw):
    for k in range(3):
        try:
            r=S.get(url,timeout=60,**kw)
            if r.status_code==404: return None
            r.raise_for_status(); return r
        except requests.RequestException as e:
            if k==2: log("GET fail",url,e); return None
            time.sleep(2+3*k)
class Grid:
    def __init__(self,inputs_dir):
        g=json.load(open(f"{inputs_dir}/rain_grid.json")); self.lat=np.array(g["lat"]); self.lon=np.array(g["lon"])
        self.shape=(len(self.lat),len(self.lon)); self.tr=from_origin(self.lon[0]-0.005,self.lat[0]+0.005,0.01,0.01)
def _read_grib(buf,grid,resample=False):
    with rasterio.MemoryFile(buf) as mf, mf.open() as src:
        if resample:
            out=np.zeros(grid.shape,np.float32)
            reproject(rasterio.band(src,1),out,dst_transform=grid.tr,dst_crs="EPSG:4326",resampling=Resampling.bilinear,dst_nodata=0)
            return out
        a,b,c,d,e,f=src.transform[:6]; lon=grid.lon+(360 if c>180 else 0)
        cols=np.floor((lon-c)/a).astype(int); rows=np.floor((grid.lat-f)/e).astype(int)
        win=rasterio.windows.Window(cols.min(),rows.min(),cols.max()-cols.min()+1,rows.max()-rows.min()+1)
        arr=src.read(1,window=win).astype(np.float32); return arr[np.ix_(rows-rows.min(),cols-cols.min())]
_keys={}
def mrms_keys(product,day):
    k=(product,day)
    if k in _keys and _keys[k][0]>time.time()-90: return _keys[k][1]
    out={}; tok=None
    while True:
        url=f"{MRMS}/?list-type=2&prefix=CONUS/{product}_00.00/{day}/&max-keys=1000"+(f"&continuation-token={requests.utils.quote(tok)}" if tok else "")
        r=get(url)
        if r is None: break
        import re
        for key in re.findall(r"<Key>([^<]+)</Key>",r.text):
            ts=key.rsplit("_",1)[-1].split(".")[0]; out[ts]=key
        m=re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>",r.text); tok=m.group(1) if m else None
        if not tok: break
    _keys[k]=(time.time(),out); return out
def mrms_field(product,t,grid):
    """One MRMS field at UTC time t (datetime) cropped to the grid; None if not published (yet)."""
    c=f"{LIVE}/cache/mrms/{product}/{t:%Y%m%d-%H%M%S}.npy"
    if os.path.exists(c): return np.load(c)
    key=mrms_keys(product,f"{t:%Y%m%d}").get(f"{t:%Y%m%d-%H%M%S}")
    if not key: return None
    r=get(f"{MRMS}/{key}")
    if r is None: return None
    a=_read_grib(gzip.decompress(r.content),grid); a=np.where(a<0,0,a).astype(np.float32)
    os.makedirs(os.path.dirname(c),exist_ok=True); np.save(c,a); return a
def obs_blocks(t0,ta,grid,now=None):
    """15-min observed rain blocks (mm/h) from t0 to ta (both on 15-min marks). Returns (array, sources)."""
    now=now or dt.datetime.now(UTC); nb=int((ta-t0).total_seconds()//900); out=np.zeros((nb,)+grid.shape,np.float32); src=[]
    def block(k):
        s=t0+dt.timedelta(minutes=15*k); c=f"{LIVE}/cache/blocks/{s:%Y%m%dT%H%M}.npz"
        if os.path.exists(c): z=np.load(c); return z["r"],str(z["src"])
        ts=[s+dt.timedelta(minutes=m) for m in range(15) if (s.minute+m)%2==0]   # PrecipRate is on even minutes
        f=[mrms_field("PrecipRate",x,grid) for x in ts]; f=[x for x in f if x is not None]
        if f: r=np.mean(f,0); sname=f"PrecipRate x{len(f)}"
        else:
            q=mrms_field("RadarOnly_QPE_15M",s+dt.timedelta(minutes=15),grid); r=q*4 if q is not None else np.zeros(grid.shape,np.float32); sname="RadarOnly_QPE_15M" if q is not None else "missing"
        final=(len(f)>=7 or sname=="RadarOnly_QPE_15M") and s+dt.timedelta(minutes=15)<now-dt.timedelta(minutes=10)
        if final: os.makedirs(os.path.dirname(c),exist_ok=True); np.savez(c,r=r,src=sname)
        return r,sname
    with ThreadPoolExecutor(8) as ex: res=list(ex.map(block,range(nb)))
    for k,(r,sn) in enumerate(res): out[k]=r; src.append(sn)
    # gauge-corrected hourly rescale (MultiSensor Pass1) for every complete hour in the window
    for k in range(nb):
        s=t0+dt.timedelta(minutes=15*k)
        if s.minute!=45: continue
        H=s+dt.timedelta(minutes=15); ks=[k-3,k-2,k-1,k]
        if ks[0]<0: continue
        ms=mrms_field("MultiSensor_QPE_01H_Pass1",H,grid)
        if ms is None: continue
        blk=out[ks]/4.0; tot=blk.sum(0); w=np.where(tot>0.1,blk/np.where(tot>0,tot,1),0.25)
        out[ks]=ms[None]*w*4.0
        for j in ks: src[j]+="+MS1h"
    return out,src
def hrrr_init(now):
    """Newest HRRR cycle whose f18 is published before 'now' (replays use the same latency rule)."""
    for back in range(1,5):
        init=(now-dt.timedelta(hours=back)).replace(minute=0,second=0,microsecond=0)
        if init+dt.timedelta(minutes=55+back*0)>now: continue
        r=S.head(f"{HRRR}/hrrr.{init:%Y%m%d}/conus/hrrr.t{init:%H}z.wrfsfcf18.grib2.idx",timeout=30)
        if r.status_code==200: return init
    return None
def hrrr_apcp(init,fh,grid):
    c=f"{LIVE}/cache/hrrr/{init:%Y%m%d%H}_f{fh:02d}.npy"
    if os.path.exists(c): return np.load(c)
    base=f"{HRRR}/hrrr.{init:%Y%m%d}/conus/hrrr.t{init:%H}z.wrfsfcf{fh:02d}.grib2"; r=get(base+".idx")
    if r is None: return None
    L=r.text.strip().splitlines(); want=f":APCP:surface:{fh-1}-{fh} hour acc fcst:"
    for i,l in enumerate(L):
        if want in l:
            a=int(l.split(":")[1]); b=int(L[i+1].split(":")[1])-1 if i+1<len(L) else ""
            rr=get(base,headers={"Range":f"bytes={a}-{b}"})
            if rr is None: return None
            arr=np.maximum(_read_grib(rr.content,grid,resample=True),0).astype(np.float32)
            os.makedirs(os.path.dirname(c),exist_ok=True); np.save(c,arr); return arr
    return None
def fcst_blocks(ta,hours,grid,now=None,init=None):
    """15-min forecast blocks (mm/h) from ta for 'hours', from the newest HRRR available at 'now'."""
    init=init or hrrr_init(now or dt.datetime.now(UTC)); nb=int(hours*4); out=np.zeros((nb,)+grid.shape,np.float32); fh_used=[]
    if init is None: return out,None,[]
    for k in range(nb):
        s=ta+dt.timedelta(minutes=15*k); fh=math.ceil(((s-init).total_seconds()+900)/3600)
        if 1<=fh<=18:
            a=hrrr_apcp(init,fh,grid)
            if a is not None: out[k]=a; fh_used.append(fh)
    return out,init,sorted(set(fh_used))

def blend_nowcast(ob,fc,tau_h=2.0,pers_h=1.0):
    """Persistence nowcast blended into the NWP rain: weight exp(-lead/tau) on the mean of the last pers_h hours of observed
    rain (per cell), the rest on HRRR. Early lead hours follow what radar saw; later hours follow HRRR (it over-forecast badly at 15Z on Dec 1)."""
    n=int(pers_h*4); pers=ob[-n:].mean(axis=0) if len(ob) else np.zeros(fc.shape[1:],np.float32)
    k=np.arange(1,len(fc)+1,dtype=np.float32)*0.25; w=np.exp(-k/tau_h)[:,None,None]
    return (w*pers[None]+(1-w)*fc).astype(np.float32)

def hrrr_bias(ta,init,grid,ob,lo=0.4,hi=1.5):
    """Scale for HRRR rain: sqrt(clip(observed/HRRR)) over the hours since the HRRR init (>=1 h before ta), basin mean.
    Early-lead HRRR can be several times too wet when the front is late (Dec 1, 15Z run)."""
    if init is None: return 1.0
    h=int((ta-init).total_seconds()//3600)
    if h<1: return 1.0
    o=0.0; f=0.0
    for j in range(1,h+1):
        a=hrrr_apcp(init,j,grid)
        if a is None: continue
        f+=float(a.mean()); b0=len(ob)-4*(h-j+1); o+=float(ob[b0:b0+4].mean(axis=(1,2)).sum()/4) if b0>=0 else 0.0
    if f<1.0: return 1.0
    return float(np.sqrt(np.clip((o+0.5)/(f+0.5),lo,hi)))
