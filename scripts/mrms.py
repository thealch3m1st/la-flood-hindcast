import gzip, io, os, sys, datetime as dt, requests, numpy as np, pygrib, xarray as xr, tempfile
B="https://noaa-mrms-pds.s3.amazonaws.com/"
LON0,LON1,LAT0,LAT1=-119.0,-117.6,33.65,34.85   # LA County bbox (+margin)
def fetch(key):
    r=requests.get(B+key,timeout=120)
    if r.status_code!=200: return None
    raw=gzip.decompress(r.content)
    with tempfile.NamedTemporaryFile(suffix=".grib2") as f:
        f.write(raw); f.flush()
        g=pygrib.open(f.name); m=g[1]; v=m.values; lats,lons=m.latlons()
    la=lats[:,0]; lo=lons[0,:]; lo=np.where(lo>180,lo-360,lo)
    i=(la>=LAT0)&(la<=LAT1); j=(lo>=LON0)&(lo<=LON1)
    a=np.ma.filled(v,np.nan)[np.ix_(i,j)].astype("float32"); a[a<0]=np.nan
    return la[i],lo[j],a
def run(product,start,end,step_min,outname,fmt):
    t=start; times=[];arrs=[];missing=[]
    while t<=end:
        key=f"CONUS/{product}/{t:%Y%m%d}/MRMS_{product}_{t:%Y%m%d-%H%M%S}.grib2.gz"
        res=fetch(key)
        if res is None: missing.append(t.isoformat())
        else:
            la,lo,a=res; times.append(np.datetime64(t.replace(tzinfo=None))); arrs.append(a)
        t+=dt.timedelta(minutes=step_min)
    ds=xr.Dataset({"precip_mm":(("time","lat","lon"),np.stack(arrs))},coords={"time":times,"lat":la,"lon":lo})
    ds.precip_mm.attrs.update(units="mm",long_name=f"MRMS {product} accumulation ending at time (UTC)")
    ds.attrs.update(source=B+f"CONUS/{product}/",missing_times=",".join(missing))
    ds.to_netcdf(outname,encoding={"precip_mm":{"zlib":True,"complevel":4}})
    print(outname,len(times),"missing",missing)
U=dt.timezone.utc
run("MultiSensor_QPE_01H_Pass2_00.00",dt.datetime(2026,11,30,8,tzinfo=U),dt.datetime(2026,12,2,14,tzinfo=U),60,"rain_observed/mrms_ms_qpe_01h_pass2_LAcounty.nc","")
run("RadarOnly_QPE_15M_00.00",dt.datetime(2026,12,1,16,tzinfo=U),dt.datetime(2026,12,2,12,tzinfo=U),15,"rain_observed/mrms_radaronly_qpe_15m_LAcounty.nc","")
