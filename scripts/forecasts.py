import requests, numpy as np, pygrib, xarray as xr, tempfile, datetime as dt, re, sys
LON0,LON1,LAT0,LAT1=-119.0,-117.6,33.65,34.85
def idx(url):
    r=requests.get(url+".idx",timeout=60)
    if r.status_code!=200: return None
    L=[l.split(":") for l in r.text.strip().split("\n")]
    return [(int(l[1]),":".join(l[3:])) for l in L]
def grab(url,pattern):
    ix=idx(url)
    if ix is None: return None
    for k,(off,desc) in enumerate(ix):
        if re.search(pattern,desc):
            end=ix[k+1][0]-1 if k+1<len(ix) else ""
            r=requests.get(url,headers={"Range":f"bytes={off}-{end}"},timeout=120)
            with tempfile.NamedTemporaryFile(suffix=".grib2") as f:
                f.write(r.content); f.flush(); g=pygrib.open(f.name); m=g[1]
                v=np.ma.filled(m.values,np.nan); la,lo=m.latlons()
            lo=np.where(lo>180,lo-360,lo); return la,lo,v,desc
    return None
def clip2d(la,lo,v):  # works for curvilinear (HRRR) and regular (GFS)
    msk=(la>=LAT0)&(la<=LAT1)&(lo>=LON0)&(lo<=LON1)
    ii=np.where(msk.any(1))[0]; jj=np.where(msk.any(0))[0]
    s=(slice(ii[0],ii[-1]+1),slice(jj[0],jj[-1]+1)); return la[s],lo[s],v[s]
def run(model,init,hours,out):
    vals=[];vt=[];descs=[]
    for h in hours:
        if model=="hrrr":
            url=f"https://noaa-hrrr-bdp-pds.s3.amazonaws.com/hrrr.{init:%Y%m%d}/conus/hrrr.t{init:%H}z.wrfsfcf{h:02d}.grib2"
            pat=r"^APCP:surface:0-(%d hour|%d day) acc"%(h,h//24) if h%24==0 else r"^APCP:surface:0-%d hour acc"%h
        else:
            url=f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{init:%Y%m%d}/{init:%H}/atmos/gfs.t{init:%H}z.pgrb2.0p25.f{h:03d}"
            pat=r"^APCP:surface:0-(%d hour|%d day) acc"%(h,h//24) if h%24==0 else r"^APCP:surface:0-%d hour acc"%h
        r=grab(url,pat)
        if r is None: print("missing",url,file=sys.stderr); continue
        la,lo,v,d=r; la,lo,v=clip2d(la,lo,v); vals.append(v.astype("float32")); vt.append(np.datetime64((init+dt.timedelta(hours=h)).replace(tzinfo=None))); descs.append(d)
    ds=xr.Dataset({"apcp_cum_mm":(("valid_time","y","x"),np.stack(vals))},coords={"valid_time":vt,"lat":(("y","x"),la),"lon":(("y","x"),lo)})
    ds.attrs.update(model=model,init_time=init.isoformat(),note="accumulated precip from init (kg/m2 = mm); difference two valid_times for a window total",grib_descs="|".join(descs))
    ds.to_netcdf(out,encoding={"apcp_cum_mm":{"zlib":True}}); print(out,len(vt))
U=dt.timezone.utc
for init in [dt.datetime(2026,11,30,12,tzinfo=U),dt.datetime(2026,11,30,18,tzinfo=U),dt.datetime(2026,12,1,0,tzinfo=U),dt.datetime(2026,12,1,6,tzinfo=U),dt.datetime(2026,12,1,12,tzinfo=U)]:
    run("hrrr",init,range(1,49),f"forecast/hrrr_{init:%Y%m%d%H}_apcp_cum_LAcounty.nc")
for init in [dt.datetime(2026,11,29,12,tzinfo=U),dt.datetime(2026,11,30,0,tzinfo=U),dt.datetime(2026,11,30,12,tzinfo=U),dt.datetime(2026,12,1,0,tzinfo=U)]:
    run("gfs",init,range(3,85,3),f"forecast/gfs_{init:%Y%m%d%H}_apcp_cum_LAcounty.nc")
