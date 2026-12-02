# Runs in local/flood-hindcast-post in the post-processing container: download USGS 3DEP 1/3" tiles and build a 10 m UTM 11N DEM of the LA basin.
import os, urllib.request, numpy as np, rasterio, json
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
D="/data/la"; os.makedirs(f"{D}/dem_src",exist_ok=True)
tiles=["n34w119","n34w118","n35w119","n35w118"]
for t in tiles:
    p=f"{D}/dem_src/USGS_13_{t}.tif"
    if not os.path.exists(p):
        u=f"https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/{t}/USGS_13_{t}.tif"
        print("get",u,flush=True); urllib.request.urlretrieve(u,p+".part"); os.replace(p+".part",p)
W,S,E,N=-118.70,33.70,-117.72,34.33
x0,y0,x1,y1=transform_bounds("EPSG:4326","EPSG:26911",W,S,E,N)
dx=10.0; x0=np.floor(x0/dx)*dx; y1=np.ceil(y1/dx)*dx; nx=int((x1-x0)//dx); ny=int((y1-y0)//dx)
tr=from_origin(x0,y1,dx,dx); out=np.full((ny,nx),np.nan,np.float32)
for t in tiles:
    with rasterio.open(f"{D}/dem_src/USGS_13_{t}.tif") as s:
        tmp=np.full((ny,nx),np.nan,np.float32)
        reproject(rasterio.band(s,1),tmp,dst_transform=tr,dst_crs="EPSG:26911",resampling=Resampling.average,dst_nodata=np.nan)
        m=np.isnan(out)&~np.isnan(tmp); out[m]=tmp[m]; print(t,"done",flush=True)
out[out<-100]=np.nan
with rasterio.open(f"{D}/la_dem10.tif","w",driver="GTiff",height=ny,width=nx,count=1,dtype="float32",crs="EPSG:26911",transform=tr,nodata=np.nan,compress="deflate",tiled=True,predictor=3) as f: f.write(out,1)
json.dump(dict(nx=nx,ny=ny,dx=dx,transform=list(tr)[:6],bbox_ll=[W,S,E,N]),open(f"{D}/la_dem10.json","w"))
print("LA_DEM_OK",ny,nx,np.nanmin(out),np.nanmax(out),flush=True)
