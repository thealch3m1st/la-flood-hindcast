import numpy as np,json,sys
from pyproj import Transformer
D="/data"; run=sys.argv[1]; dom=run.split("_")[0]
M=json.load(open(f"{D}/inputs/{dom}_meta.json")); I=np.load(f"{D}/inputs/{dom}.npz")
z=(np.cumsum(I["zq_delta"].astype(np.int32),axis=1).astype(np.uint16)/200.0+float(I["zmin"])).astype(np.float32)
h=np.load(f"{D}/runs/{run}/hmax.npy"); fw=I["fw"].astype(bool); ch=I["ch"].astype(bool); nod=I["nodata"].astype(bool)
tr=M["transform"]; T=Transformer.from_crs("EPSG:26911","EPSG:4326",always_xy=True)
out={}
for name,mask in [("all",~nod),("freeway",fw&~nod),("channel",ch&~nod),("street/other",~fw&~ch&~nod)]:
    hm=np.where(mask,h,0); k=np.unravel_index(np.argmax(hm),hm.shape); i,j=k
    x=tr[2]+tr[0]*(j+.5); y=tr[5]+tr[4]*(i+.5); lon,lat=T.transform(x,y)
    w=z[max(0,i-25):i+26,max(0,j-25):j+26]
    out[name]=dict(max_m=round(float(hm[k]),2),i=int(i),j=int(j),lat=round(lat,5),lon=round(lon,5),ground_z=round(float(z[i,j]),2),local_rim_p90_z=round(float(np.nanpercentile(w,90)),2),
                   cells_ge1m=int((hm>=1).sum()),area_ge1m_m2=float((hm>=1).sum()*M["dx"]**2),nodata_near=bool(nod[max(0,i-3):i+4,max(0,j-3):j+4].any()))
print(json.dumps(out,indent=1))
