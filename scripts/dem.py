import rasterio, numpy as np
from rasterio.merge import merge
from rasterio.warp import transform_bounds
from rasterio.enums import Resampling
import os
os.environ["GDAL_DISABLE_READDIR_ON_OPEN"]="EMPTY_DIR"; os.environ["CPL_VSIL_CURL_ALLOWED_EXTENSIONS"]=".tif"
base="/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/CA_LosAngeles_B23/TIFF/USGS_1M_11_x{x}y{y}_CA_LosAngeles_B23.tif"
tiles=[base.format(x=x,y=y) for x in (38,39) for y in (374,375,376,377)]
boxes={ # name: (lonmin,latmin,lonmax,latmax,res_m)
 "focusA_NorthLongBeach_710_ArtesiaToPCH_1m":(-118.225,33.780,-118.180,33.880,1),
 "focusB_Bell_710_FlorenceToAtlantic_1m":(-118.185,33.955,-118.150,34.000,1),
 "domain_LowerLARiver_710corridor_5m":(-118.26,33.76,-118.12,34.02,5),
}
srcs=[rasterio.open(t) for t in tiles]
for name,(a,b,c,d,res) in boxes.items():
    bb=transform_bounds("EPSG:4326","EPSG:26911",a,b,c,d)
    arr,tr=merge(srcs,bounds=bb,res=res,resampling=Resampling.average if res>1 else Resampling.nearest,nodata=-9999)
    prof=srcs[0].profile.copy(); prof.update(driver="GTiff",height=arr.shape[1],width=arr.shape[2],transform=tr,count=1,dtype="float32",nodata=-9999,compress="deflate",predictor=3,tiled=True,blockxsize=512,blockysize=512,BIGTIFF="IF_SAFER")
    out=f"terrain/dem_3dep_{name}_utm11n.tif"
    with rasterio.open(out,"w",**prof) as o: o.write(arr[:1].astype("float32"))
    v=arr[0][arr[0]>-9000]; print(out,arr.shape,"elev min/max",v.min(),v.max(),"nodata frac",1-v.size/arr[0].size,flush=True)
