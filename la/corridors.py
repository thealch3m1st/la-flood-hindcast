"""Label every freeway cell (masks bit 2) with its nearest named OSM motorway ref, so pumps can be set per corridor.
Writes <inputs>/fwref.npy (int16, -1 = not freeway) and <inputs>/corridors.json ([{id, ref, cells}]). Runs in the live image."""
import numpy as np, json, os, sys
from scipy.spatial import cKDTree
from pyproj import Transformer
D=os.environ.get("DATA","/data")+"/la"; I=f"{D}/{sys.argv[1] if len(sys.argv)>1 else 'inputs'}"
M=json.load(open(f"{I}/meta.json")); ny,nx,dx=M["ny"],M["nx"],M["dx"]; x0,y1=M["transform"][2],M["transform"][5]
fw=(np.load(f"{I}/masks.npy")&2)>0
fwd=Transformer.from_crs("EPSG:4326","EPSG:26911",always_xy=True)
refs=[];P=[];L=[]
for r in json.load(open(f"{D}/src/motorways.json")):
    ref=(r.get("ref") or "").split(";")[0].strip()
    if not ref or r.get("hw")!="motorway": continue
    g=np.array(r["g"]); X,Y=fwd.transform(g[:,0],g[:,1]); X=np.asarray(X); Y=np.asarray(Y)
    # densify to 5 m
    for k in range(len(X)-1):
        n=max(int(np.hypot(X[k+1]-X[k],Y[k+1]-Y[k])//5),1); t=np.linspace(0,1,n,endpoint=False)
        P+=list(zip(X[k]+(X[k+1]-X[k])*t,Y[k]+(Y[k+1]-Y[k])*t))
        if ref not in refs: refs.append(ref)
        L+=[refs.index(ref)]*n
P=np.array(P); L=np.array(L); tree=cKDTree(P)
fi,fj=np.nonzero(fw); d,k=tree.query(np.c_[x0+(fj+0.5)*dx,y1-(fi+0.5)*dx],distance_upper_bound=400)
lab=np.full(len(fi),-1,np.int16); ok=np.isfinite(d); lab[ok]=L[k[ok]]
out=np.full((ny,nx),-1,np.int16); out[fi,fj]=lab; np.save(f"{I}/fwref.npy",out)
cnt=np.bincount(lab[lab>=0],minlength=len(refs))
json.dump([dict(id=i,ref=r,cells=int(cnt[i])) for i,r in enumerate(refs)],open(f"{I}/corridors.json","w"),indent=0)
print("freeway cells",len(fi),"unlabelled",int((lab<0).sum()),"top",sorted([(int(cnt[i]),r) for i,r in enumerate(refs)],reverse=True)[:12])
