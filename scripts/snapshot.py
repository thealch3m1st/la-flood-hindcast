import sys; sys.path.insert(0,"scripts")
import numpy as np, xarray as xr, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import fclib
fclib.LON0,fclib.LON1,fclib.LAT0,fclib.LAT1=-119.6,-117.2,33.3,35.0
url="https://noaa-hrrr-bdp-pds.s3.amazonaws.com/hrrr.20261130/conus/hrrr.t18z.wrfsfcf36.grib2"
out={}
for nm,pat in [("u",r"^UGRD:10 m above ground"),("v",r"^VGRD:10 m above ground"),("p",r"^APCP:surface:35-36 hour acc")]:
    la,lo,v,d=fclib.grab(url,pat); out[nm]=fclib.clip2d(la,lo,v)
la,lo,u=out["u"]; _,_,v=out["v"]; _,_,p=out["p"]
obs=xr.open_dataset("rain_observed/mrms_ms_qpe_01h_pass2_LAcounty.nc").precip_mm.sel(time="2026-12-02T06:00")
fig,ax=plt.subplots(1,2,figsize=(15,6.5),facecolor="#0b0f1a")
lev=[0.5,1,2,4,6,8,10,15,20,30]
for a in ax: a.set_facecolor("#0b0f1a"); a.tick_params(colors="w")
c=ax[0].contourf(lo,la,p,levels=lev,cmap="turbo",extend="max")
spd=np.hypot(u,v)
ax[0].streamplot(lo[0,:] if np.allclose(lo,lo[0]) else np.linspace(lo.min(),lo.max(),lo.shape[1]), np.linspace(la.min(),la.max(),la.shape[0]), u, v, color="w", density=1.6, linewidth=0.6, arrowsize=0.6)
ax[0].set_title("HRRR init 2026-11-30 18Z (36 h lead): 1-h precip (mm) + 10 m wind\nvalid 2026-12-02 06Z = Dec 1 10 PM PST",color="w",fontsize=10)
ax[1].contourf(obs.lon,obs.lat,obs,levels=lev,cmap="turbo",extend="max")
ax[1].set_title("MRMS observed 1-h QPE (mm), hour ending 2026-12-02 06Z",color="w",fontsize=10)
for a in ax:
    a.set_xlim(-119.0,-117.6); a.set_ylim(33.65,34.85)
    a.plot([-118.146,-118.208,-118.165],[33.812,33.870,33.972],"m*",ms=10)
    a.text(-118.20,33.84,"710 flood sites",color="m",fontsize=8)
cb=fig.colorbar(c,ax=ax,shrink=0.8); cb.ax.tick_params(colors="w"); cb.set_label("mm/h",color="w")
fig.text(0.01,0.01,"Streamlines are approximate (HRRR Lambert grid treated as regular for plotting). Sources: NOAA HRRR (AWS noaa-hrrr-bdp-pds), NOAA MRMS (AWS noaa-mrms-pds).",color="#aaa",fontsize=7)
plt.savefig("figures/nullschool_style_hrrr_vs_mrms_20261202_06Z.png",dpi=110,facecolor=fig.get_facecolor())
print("ok", float(np.nanmax(p)), float(np.nanmax(spd)))
