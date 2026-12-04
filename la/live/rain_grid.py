"""Write <inputs>/rain_grid.json: lat/lon centres of the model rain grid (the MRMS 0.01 deg crop used by la_prep),
so live MRMS/HRRR rain can be put on exactly the same grid. Same index rule as la_prep. Runs in the live image."""
import numpy as np, json, sys, os, xarray as xr
from pyproj import Transformer
D=os.environ.get("DATA","/data"); I=f"{D}/la/{sys.argv[1] if len(sys.argv)>1 else 'inputs_v2'}"
M=json.load(open(f"{I}/meta.json")); ny,nx,dx=M["ny"],M["nx"],M["dx"]; x0,y1=M["transform"][2],M["transform"][5]
inv=Transformer.from_crs("EPSG:26911","EPSG:4326",always_xy=True)
ms=xr.open_dataset(f"{D}/ref/mrms_ms_qpe_01h_pass2_LAcounty.nc").precip_mm
xs=x0+dx*(np.arange(nx)+0.5); ys=y1-dx*(np.arange(ny)+0.5)
lonc,latc=inv.transform(np.full(ny,xs.mean()),ys); lonr,latr=inv.transform(xs,np.full(nx,ys.mean()))
ri=np.abs(ms.lat.values[None,:]-latc[:,None]).argmin(1); rj=np.abs(ms.lon.values[None,:]-lonr[:,None]).argmin(1)
i0,i1,j0,j1=ri.min(),ri.max()+1,rj.min(),rj.max()+1
V=np.load(f"{I}/vec.npz"); assert (V["rii"]==ri-i0).all() and (V["rjj"]==rj-j0).all(), "rain index mismatch"
out=dict(lat=[round(float(x),4) for x in ms.lat.values[i0:i1]],lon=[round(float(x),4) for x in ms.lon.values[j0:j1]])
json.dump(out,open(f"{I}/rain_grid.json","w")); print("rain grid",len(out["lat"]),len(out["lon"]),out["lat"][0],out["lat"][-1],out["lon"][0],out["lon"][-1])
