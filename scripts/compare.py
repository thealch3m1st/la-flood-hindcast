import xarray as xr, numpy as np, glob, json, csv, warnings; warnings.filterwarnings("ignore")
obs=xr.open_dataset("rain_observed/mrms_ms_qpe_01h_pass2_LAcounty.nc").precip_mm
pts={"LGB_airport":(33.812,-118.146),"I710_LongBeachBlvd":(33.870,-118.208),"I710_Florence_Bell":(33.972,-118.165),"DTLA_USC":(34.024,-118.291),"LAX":(33.938,-118.389),"BUR":(34.201,-118.358),"VNY":(34.210,-118.489)}
CB=(33.76,34.02,-118.26,-118.12)  # 710 corridor box
def obs_win(t0,t1):  # accumulation for hours ending in (t0,t1]
    s=obs.sel(time=slice(np.datetime64(t0)+np.timedelta64(1,'h'),np.datetime64(t1)))
    return s.sum("time"), s.sizes["time"]
def fc_win(ds,t0,t1):
    c=ds.apcp_cum_mm; vt=ds.valid_time.values
    init=np.datetime64(ds.attrs["init_time"][:19])
    def at(t):
        t=np.datetime64(t)
        if t==init: return xr.zeros_like(c.isel(valid_time=0))
        if t not in vt: return None
        return c.sel(valid_time=t)
    a,b=at(t0),at(t1)
    if a is None or b is None: return None
    return b-a
def nearest2d(da,lat,lon,LA,LO):
    d=(LA-lat)**2+((LO-lon)*np.cos(np.radians(lat)))**2; i=np.unravel_index(np.argmin(d),d.shape); return float(da.values[i])
def boxmean2d(da,LA,LO):
    m=(LA>=CB[0])&(LA<=CB[1])&(LO>=CB[2])&(LO<=CB[3]); return float(np.nanmean(da.values[m])), float(np.nanmax(da.values[m]))
windows={"main_24h_Dec1_12Z_to_Dec2_12Z":("2026-12-01T12:00","2026-12-02T12:00"),"storm_48h_Nov30_12Z_to_Dec2_12Z":("2026-11-30T12:00","2026-12-02T12:00")}
rows=[]
for wname,(t0,t1) in windows.items():
    o,n=obs_win(t0,t1)
    LA,LO=np.meshgrid(o.lat.values,o.lon.values,indexing="ij")
    r={"window":wname,"source":"MRMS_MultiSensor_Pass2 (observed)","init":"","lead_h_to_window_start":"","n_hours":n}
    for k,(la,lo) in pts.items(): r[k+"_in"]=round(nearest2d(o,la,lo,LA,LO)/25.4,2)
    bm,bx=boxmean2d(o,LA,LO); r["corridor_mean_in"]=round(bm/25.4,2); r["corridor_max_in"]=round(bx/25.4,2); rows.append(r)
    for f in sorted(glob.glob("forecast/*_apcp_cum_LAcounty.nc")):
        ds=xr.open_dataset(f); w=fc_win(ds,t0,t1)
        if w is None: continue
        LA,LO=ds.lat.values,ds.lon.values
        init=ds.attrs["init_time"][:16]
        r={"window":wname,"source":ds.attrs["model"].upper(),"init":init,"lead_h_to_window_start":int((np.datetime64(t0)-np.datetime64(init))/np.timedelta64(1,'h')),"n_hours":""}
        for k,(la,lo) in pts.items(): r[k+"_in"]=round(nearest2d(w,la,lo,LA,LO)/25.4,2)
        bm,bx=boxmean2d(w,LA,LO); r["corridor_mean_in"]=round(bm/25.4,2); r["corridor_max_in"]=round(bx/25.4,2); rows.append(r)
with open("forecast/forecast_vs_observed_summary.csv","w") as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
for r in rows: print({k:v for k,v in r.items() if k in("window","source","init","lead_h_to_window_start","LGB_airport_in","I710_LongBeachBlvd_in","I710_Florence_Bell_in","DTLA_USC_in","corridor_mean_in","corridor_max_in")})
# hourly corridor-mean timing (HRRR runs vs MRMS)
out=open("forecast/hourly_corridor_mean_timeseries.csv","w"); cw=csv.writer(out)
om=obs.sel(lat=slice(CB[1],CB[0]),lon=slice(CB[2],CB[3]))
if om.sizes["lat"]==0: om=obs.sel(lat=slice(CB[0],CB[1]),lon=slice(CB[2],CB[3]))
om=om.mean(("lat","lon"))
series={"MRMS":{str(t)[:13]:float(v) for t,v in zip(om.time.values,om.values)}}
for f in sorted(glob.glob("forecast/hrrr_*.nc")):
    ds=xr.open_dataset(f); c=ds.apcp_cum_mm; LA,LO=ds.lat.values,ds.lon.values
    m=(LA>=CB[0])&(LA<=CB[1])&(LO>=CB[2])&(LO<=CB[3])
    cm=np.array([np.nanmean(c.values[i][m]) for i in range(c.sizes["valid_time"])])
    hr=np.diff(np.concatenate([[0],cm]))
    series["HRRR_"+ds.attrs["init_time"][:13]]={str(t)[:13]:float(v) for t,v in zip(ds.valid_time.values,hr)}
keys=sorted(set().union(*[s.keys() for s in series.values()]))
cw.writerow(["valid_hour_end_UTC"]+[k+"_mm" for k in series])
for k in keys: cw.writerow([k]+[round(series[s].get(k,np.nan),2) for s in series])
out.close()
for s,d in series.items():
    sub={k:v for k,v in d.items() if "2026-12-01T12"<=k<="2026-12-02T12"}
    if sub: pk=max(sub,key=sub.get); print(s,"peak corridor-mean hour ending",pk,"Z",round(sub[pk],1),"mm")
