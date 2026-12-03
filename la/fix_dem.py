"""Find and remove spurious DEM pits in the burned LA grid (inputs/z.npy) -> inputs_v2/z.npy.
Runs in the flood-hindcast-live image (scikit-image). A pit is a closed depression found by
morphological reconstruction (priority fill to the domain edge / ocean). Real storage is kept:
any depression touching a dam, flood-control basin, debris basin or spreading-ground footprint,
any freeway cell (sunken trenches/underpasses are real and pumped), or larger than --keep-ha.
The rest, if deeper than --min-depth, is filled to its spill level (flat, flow-through).
Writes inputs_v2/pits.json (every candidate with decision) so nothing is silent."""
import numpy as np, json, os, argparse, shutil
from scipy import ndimage
from skimage.morphology import reconstruction
from pyproj import Transformer
p=argparse.ArgumentParser(); p.add_argument("--min-depth",type=float,default=3.0); p.add_argument("--keep-ha",type=float,default=5.0)
p.add_argument("--deep-m",type=float,default=8.0); p.add_argument("--src",default="inputs"); p.add_argument("--dst",default="inputs_v2"); a=p.parse_args()
D=os.environ.get("DATA","/data")+"/la"; I=f"{D}/{a.src}"; O=f"{D}/{a.dst}"; os.makedirs(O,exist_ok=True)
M=json.load(open(f"{I}/meta.json")); V=np.load(f"{I}/vec.npz"); ny,nx,dx=M["ny"],M["nx"],M["dx"]
z=np.load(f"{I}/z.npy").astype(np.float32); mk=np.load(f"{I}/masks.npy"); chm=(mk&1)>0; fw=(mk&2)>0; ocean=(mk&4)>0
seed=np.full_like(z,z.max()+1); edge=np.zeros_like(chm); edge[0,:]=edge[-1,:]=edge[:,0]=edge[:,-1]=True
out=edge|ocean; seed[out]=z[out]
print("filling",ny,nx,flush=True); fill=reconstruction(seed,z,method="erosion").astype(np.float32)
d=fill-z; lab,nl=ndimage.label(d>0.01,structure=np.ones((3,3))); print("depressions",nl,flush=True)
idx=np.arange(1,nl+1); dmax=ndimage.maximum(d,lab,idx); area=ndimage.sum(np.ones_like(d),lab,idx)
cand=idx[dmax>=a.min_depth]
# protection code per cell: 1 dam / flood-control basin, 2 debris basin / spreading ground, 4 freeway
KB={"dam":1,"flood_control_basin":1,"debris_basin":2,"spreading_ground":2}
kc=np.array([KB.get(acc["kind"],0) for acc in M["accumulators"]],np.uint8)
prot=np.zeros(ny*nx,np.uint8); aid=V["acc_id"]; aidx=V["acc_idx"]; np.bitwise_or.at(prot,aidx,kc[aid]); prot=prot.reshape(ny,nx)|(fw.astype(np.uint8)*4)
# plausible maximum depth of real storage by kind (m); tiny deep holes are never real storage
CAP={1:1e9,2:15.0,4:12.0}
inv=Transformer.from_crs("EPSG:26911","EPSG:4326",always_xy=True); x0,y1=M["transform"][2],M["transform"][5]
sl=ndimage.find_objects(lab); rows=[]; zn=z.copy()
for L in cand:
    s=sl[L-1]; r=lab[s]==L; dd=np.where(r,d[s],0); i,j=np.unravel_index(np.argmax(dd),dd.shape); gi,gj=i+s[0].start,j+s[1].start
    lo,la=inv.transform(x0+(gj+0.5)*dx,y1-(gi+0.5)*dx); ar=float(area[L-1])*dx*dx/1e4
    pc=int(np.bitwise_or.reduce(prot[s][r])); onch=bool(chm[s][r].any()); dm=float(dmax[L-1])
    tiny = ar<0.2 and dm>10.0
    okk=[b for b in (1,2,4) if pc&b and dm<=CAP[b]]
    keep = (ar>=a.keep_ha or bool(okk)) and not tiny
    why = ("tiny deep hole (<0.2 ha, >10 m) filled" if tiny else "large depression kept as real storage" if ar>=a.keep_ha else
           ("kept: "+"/".join({1:"dam or flood-control basin",2:"debris basin or spreading ground",4:"freeway trench"}[b] for b in okk)) if okk else
           ("filled: deeper than plausible for its footprint" if pc else "spurious pit filled"))
    if not keep: zn[s][r]=fill[s][r]
    rows.append(dict(label=int(L),lat=round(la,5),lon=round(lo,5),max_depth_m=round(float(dmax[L-1]),2),area_ha=round(ar,3),cells=int(area[L-1]),on_channel=onch,ground_z=round(float(z[gi,gj]),2),spill_z=round(float(fill[gi,gj]),2),filled=not keep,reason=why))
rows.sort(key=lambda r:-r["max_depth_m"])
for f in os.listdir(I):
    if f not in ("z.npy","pits.json","deep.npy") and not os.path.exists(f"{O}/{f}"): os.symlink(f"../{a.src}/{f}",f"{O}/{f}")
np.save(f"{O}/z.npy",zn)
# deep real storage (kept reservoirs, quarries, basins): cells whose closed-depression depth exceeds --deep-m.
# The solver can lump water above that depth into a storage counter (--deep-cap) so one deep still pool does not set dt.
deep=(fill-zn>a.deep_m); np.save(f"{O}/deep.npy",deep); print("deep-storage cells",int(deep.sum()),flush=True)
summ=dict(min_depth_m=a.min_depth,keep_ha=a.keep_ha,candidates=len(rows),filled=sum(r["filled"] for r in rows),kept=sum(not r["filled"] for r in rows),
  filled_cells=int(sum(r["cells"] for r in rows if r["filled"])),volume_removed_m3=float(((zn-z)*dx*dx).sum()),pits=rows)
json.dump(summ,open(f"{O}/pits.json","w"),indent=1)
print(json.dumps({k:v for k,v in summ.items() if k!="pits"}))
for r in rows[:25]: print(r)
H=os.environ.get("HMAX")
if H:
    hm=np.load(H).astype(np.float32); hm[chm&False]=0
    for thr in (20,10,5):
        ii,jj=np.nonzero(hm>=thr); inpit=(zn[ii,jj]>z[ii,jj]+0.01)
        print(f"old-run cells hmax>={thr} m: {len(ii)}, inside filled pits: {int(inpit.sum())}")
    ii,jj=np.nonzero(hm>=20); keepL=sorted(set(int(lab[i,j]) for i,j in zip(ii,jj) if zn[i,j]<=z[i,j]+0.01))
    print("hmax>=20 m cells NOT filled, by depression:",[next((dict(lat=r["lat"],lon=r["lon"],d=r["max_depth_m"],ha=r["area_ha"],why=r["reason"]) for r in rows if r["label"]==L),L) for L in keepL][:30])
