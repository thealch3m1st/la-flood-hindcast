"""Coarsen a 10 m LA inputs dir to 20 m for live forecasting (8x faster: 4x fewer cells, 2x larger stable dt).
Channel and freeway blocks keep the lowest channel/freeway elevation (burned beds, sunken trenches); other blocks
take the mean. Channel roughness is raised where a channel is narrower than the new cell, to keep bankfull conveyance
(same rule as la_prep at 10 m). Every index in vec.npz/meta.json is remapped. Runs in the live image."""
import numpy as np, json, os, sys
D=os.environ.get("DATA","/data")+"/la"; SRC=f"{D}/{sys.argv[1] if len(sys.argv)>1 else 'inputs_v2'}"; DST=f"{D}/{sys.argv[2] if len(sys.argv)>2 else 'inputs_live20'}"
os.makedirs(DST,exist_ok=True); M=json.load(open(f"{SRC}/meta.json")); ny,nx,dx=M["ny"],M["nx"],M["dx"]; F=2; ny2,nx2=(ny+F-1)//F,(nx+F-1)//F
def blk(a,fill):
    b=np.full((ny2*F,nx2*F),fill,a.dtype); b[:ny,:nx]=a; return b.reshape(ny2,F,nx2,F).transpose(0,2,1,3).reshape(ny2,nx2,F*F)
mk=np.load(f"{SRC}/masks.npy"); z=np.load(f"{SRC}/z.npy").astype(np.float32)
ch=(mk&1)>0; fw=(mk&2)>0; oc=(mk&4)>0; ur=(mk&8)>0
zb=blk(z,np.nan); chb=blk(ch,False); fwb=blk(fw,False); ocb=blk(oc,False); urb=blk(ur,False)
zm=np.nanmean(zb,2); zc=np.nanmin(np.where(chb,zb,np.nan),2) if True else None
zf=np.nanmin(np.where(fwb,zb,np.nan),2)
with np.errstate(all="ignore"):
    z2=np.where(chb.any(2),zc,np.where(fwb.any(2),zf,zm)).astype(np.float32)
m2=(chb.any(2)*1|fwb.any(2)*2|(ocb.sum(2)>=2)*4|urb.any(2)*8).astype(mk.dtype)
nn=np.load(f"{SRC}/n.npy").astype(np.float32); nb=blk(nn,np.nan)
rid=np.load(f"{SRC}/reach_id.npy"); rb=blk(rid,-1); W=np.array([r["W"] for r in M["reaches"]]+[1e9],np.float32)
with np.errstate(all="ignore"):
    nch=np.nanmean(np.where(chb,nb,np.nan),2); r2=rb.max(2); Wr=W[np.where(r2>=0,r2,len(W)-1)]
    nch=nch*np.maximum(1,2*dx/Wr)/np.maximum(1,dx/Wr); n2=np.where(chb.any(2),np.minimum(nch,0.2),np.nanmean(nb,2)).astype(np.float32)
C=np.load(f"{SRC}/C.npy").astype(np.float32); C2=np.nanmean(blk(C,np.nan),2).astype(np.float16)
bank=np.load(f"{SRC}/bank.npy").astype(np.float32); bk2=np.nanmax(blk(bank,np.nan),2).astype(np.float32)
for nm,arr in [("z",z2),("masks",m2),("n",n2),("C",C2),("reach_id",r2.astype(rid.dtype)),("bank",bk2)]: np.save(f"{DST}/{nm}.npy",np.nan_to_num(arr,nan=0.0) if arr.dtype.kind=="f" else arr)
if os.path.exists(f"{SRC}/deep.npy"): np.save(f"{DST}/deep.npy",blk(np.load(f"{SRC}/deep.npy"),False).any(2))
if os.path.exists(f"{SRC}/fwref.npy"): np.save(f"{DST}/fwref.npy",blk(np.load(f"{SRC}/fwref.npy"),-1).max(2))
for f in ["corridors.json","drain_area_100m.npy"]:
    if os.path.exists(f"{SRC}/{f}") and not os.path.exists(f"{DST}/{f}"): os.symlink(os.path.realpath(f"{SRC}/{f}"),f"{DST}/{f}")
def rm(idx): i,j=np.divmod(np.asarray(idx,np.int64),nx); return (i//F)*nx2+(j//F)
V=dict(np.load(f"{SRC}/vec.npz")); O=dict(V)
O["rii"]=V["rii"][::F]; O["rjj"]=V["rjj"][::F]; O["bidx"]=rm(V["bidx"]); O["ocell"]=rm(V["ocell"])
def rm_pairs(ix,idd):
    k=np.unique(rm(ix)*100000+idd.astype(np.int64)); return (k//100000).astype(ix.dtype),(k%100000).astype(idd.dtype)
O["acc_idx"],O["acc_id"]=rm_pairs(V["acc_idx"],V["acc_id"]); O["g_idx"],O["g_id"]=rm_pairs(V["g_idx"],V["g_id"])
np.savez(f"{DST}/vec.npz",**O)
M2=dict(M); M2.update(ny=ny2,nx=nx2,dx=dx*F,transform=[dx*F,0.0,M["transform"][2],0.0,-dx*F,M["transform"][5]],coarsened_from=os.path.basename(SRC))
M2["points"]=[dict(p,cells=sorted(set(rm(p["cells"]).tolist()))) for p in M["points"]]
ca=np.bincount(O["acc_id"],minlength=len(M["accumulators"])); M2["accumulators"]=[dict(a_,cells=int(ca[k])) for k,a_ in enumerate(M["accumulators"])]
cg=np.bincount(O["g_id"].astype(np.int64),minlength=len(M["gauges"])); M2["gauges"]=[dict(g,cells=int(cg[k])) for k,g in enumerate(M["gauges"])]
M2.setdefault("assumptions",{})["coarsen"]=__doc__
json.dump(M2,open(f"{DST}/meta.json","w"))
print("COARSEN_OK",ny2,nx2,"channel cells",int((m2&1>0).sum()),"freeway",int((m2&2>0).sum()),"ocean",int((m2&4>0).sum()))
