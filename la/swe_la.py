"""LA-wide 10 m local-inertial solver (same scheme as swe_inertial.py) with burned channels (1D-in-2D, two-way by bank overtopping),
catch-basin inlets routed to channel pseudo-outfalls with an optional backwater factor, per-cell freeway pumps, ocean sink.
Outputs: hmax/tfirst10 (10 m), depth 100 m + u,v 200 m every 15 min, reach/accumulator/outfall series (15 min), gauge series (5 min), report points."""
import torch, numpy as np, json, time, os, math, argparse
p=argparse.ArgumentParser(); p.add_argument("--out"); p.add_argument("--backwater",type=int,default=1); p.add_argument("--hours",type=float,default=26.0)
p.add_argument("--pump",type=float,default=0.5); p.add_argument("--alpha",type=float,default=0.7); p.add_argument("--dtmax",type=float,default=5.0)
a=p.parse_args(); dev="cuda"; g=9.81
I="/data/la/inputs"; M=json.load(open(f"{I}/meta.json")); V=np.load(f"{I}/vec.npz")
ny,nx,dx=M["ny"],M["nx"],M["dx"]; A=dx*dx
z=torch.tensor(np.load(f"{I}/z.npy"),device=dev)
mk=np.load(f"{I}/masks.npy"); chm=torch.tensor((mk&1)>0,device=dev); fw=torch.tensor((mk&2)>0,device=dev); ocean=torch.tensor((mk&4)>0,device=dev); del mk
nn=torch.tensor(np.load(f"{I}/n.npy"),device=dev); n2=nn**2
n2x=torch.nn.functional.pad(n2,(1,1),mode="replicate"); n2x=0.5*(n2x[:,:-1]+n2x[:,1:])
n2y=torch.nn.functional.pad(n2[None],(0,0,1,1),mode="replicate")[0]; n2y=0.5*(n2y[:-1]+n2y[1:]); del nn,n2
C=torch.tensor(np.load(f"{I}/C.npy").astype(np.float32),device=dev)
rain=torch.tensor(V["rain"],device=dev)/1000/3600; rii=torch.tensor(V["rii"].astype(np.int64),device=dev); rjj=torch.tensor(V["rjj"].astype(np.int64),device=dev)
bidx=torch.tensor(V["bidx"],device=dev); bL=torch.tensor(V["bL"],device=dev); bcap=torch.tensor(V["bcap"],device=dev); bout=torch.tensor(V["bout"],device=dev)
routed=bout>=0; boutc=bout.clamp(min=0)
ocell=torch.tensor(V["ocell"],device=dev); oinv=torch.tensor(V["o_inv"],device=dev); obank=torch.tensor(V["o_bank"],device=dev); no=len(ocell)
reach=torch.tensor(np.load(f"{I}/reach_id.npy").astype(np.int64),device=dev).view(-1); rmask=reach>=0; ridx=torch.nonzero(rmask).view(-1); rid=reach[ridx]; nr=len(M["reaches"]); del reach
aidx=torch.tensor(V["acc_idx"],device=dev); aid=torch.tensor(V["acc_id"],device=dev); na=len(M["accumulators"])
gidx=torch.tensor(V["g_idx"],device=dev); gid=torch.tensor(V["g_id"].astype(np.int64),device=dev); ngg=len(M["gauges"])
gW=torch.tensor([max(gg["W"],10.0) for gg in M["gauges"]],device=dev)
gi=gidx//nx; gj=gidx%nx
pc=[];pk=[]
for k,pt in enumerate(M["points"]): pc+=pt["cells"]; pk+=[k]*len(pt["cells"])
pidx=torch.tensor(pc,dtype=torch.long,device=dev); pid=torch.tensor(pk,dtype=torch.long,device=dev); npt=len(M["points"])
pump_rate=a.pump*33.0/1000/3600
zp=torch.nn.functional.pad(z[None,None],(1,1,1,1),mode="replicate")[0,0]
zp[0,:]-=0.1; zp[-1,:]-=0.1; zp[:,0]-=0.1; zp[:,-1]-=0.1
h=torch.zeros(ny,nx,device=dev); qx=torch.zeros(ny,nx+1,device=dev); qy=torch.zeros(ny+1,nx,device=dev)
hmax=torch.zeros_like(h); tfirst10=torch.full_like(h,float("nan"))
def face(q,etaL,etaR,zL,zR,n2f,dt):
    hf=torch.clamp(torch.maximum(etaL,etaR)-torch.maximum(zL,zR),min=0); S=(etaR-etaL)/dx
    qn=(q-g*hf*dt*S)/(1+g*dt*n2f*q.abs()/torch.clamp(hf,min=1e-3)**(7/3)); qn=torch.where(hf>1e-3,qn,torch.zeros_like(qn))
    lim=hf*torch.sqrt(g*hf); return torch.clamp(qn,-lim,lim)
def step(h,qx,qy,r,dt,tm,hmax,tf):
    hp=torch.nn.functional.pad(h,(1,1,1,1)); eta=zp+hp
    qx=face(qx,eta[1:-1,:-1],eta[1:-1,1:],zp[1:-1,:-1],zp[1:-1,1:],n2x,dt); qy=face(qy,eta[:-1,1:-1],eta[1:,1:-1],zp[:-1,1:-1],zp[1:,1:-1],n2y,dt)
    out=torch.relu(qx[:,1:])+torch.relu(-qx[:,:-1])+torch.relu(qy[1:,:])+torch.relu(-qy[:-1,:])
    f=torch.clamp(h*dx/(out*dt+1e-12),max=1.0); fp=torch.nn.functional.pad(f,(1,1,1,1),value=1.0)
    qx=torch.where(qx>0,qx*fp[1:-1,:-1],qx*fp[1:-1,1:]); qy=torch.where(qy>0,qy*fp[:-1,1:-1],qy*fp[1:,1:-1])
    bout_=(qx[:,-1].clamp(min=0).sum()-qx[:,0].clamp(max=0).sum()+qy[-1,:].clamp(min=0).sum()-qy[0,:].clamp(max=0).sum())*dx*dt
    h=torch.clamp(h+(qx[:,:-1]-qx[:,1:]+qy[:-1,:]-qy[1:,:])*dt/dx+r*dt,min=0)
    pr=torch.where(fw,torch.clamp(h,max=pump_rate*dt),torch.zeros_like(h)); h=h-pr
    oc=torch.where(ocean,h,torch.zeros_like(h)); h=h-oc
    hmax=torch.maximum(hmax,h); tf=torch.where(torch.isnan(tf)&(h>=0.10),tm,tf)
    return h,qx,qy,bout_,pr.sum()*A,oc.sum()*A,hmax,tf
stepc=torch.compile(step)
fb=torch.ones(len(bidx),device=dev); fo=torch.ones(no,device=dev)
t_sub=torch.zeros(no,device=dev); t_rev=torch.zeros(no,device=dev); t_half=torch.zeros(no,device=dev); oin=torch.zeros(no,device=dev)
def backwater():
    wse=z.view(-1)[ocell]+h.view(-1)[ocell]
    f=torch.where(wse<=oinv,torch.ones_like(wse),torch.where(wse>=obank,torch.zeros_like(wse),torch.sqrt(((obank-wse)/(obank-oinv).clamp(min=0.05)).clamp(0,1))))
    return f,wse
def inlets(h,dt):
    hv=h.view(-1); hb=hv[bidx]; Q=torch.minimum(1.66*bL*hb.clamp(min=0)**1.5,bcap)*fb
    vol=torch.minimum(Q*dt,hb*A); hv=hv.clone(); hv.index_add_(0,bidx,-vol/A)
    vr=torch.where(routed,vol,torch.zeros_like(vol)); add=torch.zeros(no,device=dev).index_add_(0,boutc,vr)
    hv.index_add_(0,ocell,add/A)
    return hv.view(ny,nx).clamp(min=0),vol.sum(),(vol-vr).sum(),add
os.makedirs(a.out,exist_ok=True)
T=a.hours*3600; t=0.0; dt=1.0; nstep=0; nextframe=0.0; nextg=0.0; kcur=-1
acc={k:torch.zeros((),device=dev,dtype=torch.float64) for k in ["rain","inlet","lost","pump","ocean","bnd"]}
D100=[];U200=[];V200=[];RV=[];RD=[];AV=[];OW=[];OF=[];OQ=[];GS=[];PS=[]
def block(x,k): return torch.nn.functional.avg_pool2d(x[None,None],k,ceil_mode=True)[0,0]
def snapshot():
    global oin
    D100.append(block(h,10).half().cpu().numpy())
    qxc=0.5*(qx[:,:-1]+qx[:,1:]); qyc=0.5*(qy[:-1,:]+qy[1:,:]); hb=block(h,20); m=hb>0.01
    U200.append(torch.where(m,block(qxc,20)/hb.clamp(min=0.01),torch.zeros_like(hb)).half().cpu().numpy()); V200.append(torch.where(m,-block(qyc,20)/hb.clamp(min=0.01),torch.zeros_like(hb)).half().cpu().numpy())
    hv=h.view(-1); hr=hv[ridx]
    RV.append(torch.zeros(nr,device=dev,dtype=torch.float64).index_add_(0,rid,(hr*A).double()).float().cpu().numpy())
    RD.append(torch.zeros(nr,device=dev).scatter_reduce(0,rid,hr,reduce="amax",include_self=True).cpu().numpy())
    AV.append(torch.zeros(na,device=dev,dtype=torch.float64).index_add_(0,aid,(hv[aidx]*A).double()).float().cpu().numpy())
    f,wse=backwater(); OW.append(wse.cpu().numpy()); OF.append(f.cpu().numpy()); OQ.append((oin/900.0).cpu().numpy()); oin=torch.zeros(no,device=dev)
    hp_=hv[pidx]; PS.append(torch.zeros(npt,device=dev).scatter_reduce(0,pid,hp_,reduce="amax",include_self=True).cpu().numpy())
def gsnap():
    hv=h.view(-1); hg=hv[gidx]
    qxc=0.5*(qx[gi,gj]+qx[gi,gj+1]); qyc=0.5*(qy[gi,gj]+qy[gi+1,gj]); qm=torch.sqrt(qxc**2+qyc**2)
    dmax=torch.zeros(ngg,device=dev).scatter_reduce(0,gid,hg,reduce="amax",include_self=True)
    wmin=torch.full((ngg,),1e9,device=dev).scatter_reduce(0,gid,z.view(-1)[gidx]+hg,reduce="amin",include_self=True)
    cnt=torch.zeros(ngg,device=dev).index_add_(0,gid,torch.ones_like(hg)); qmean=torch.zeros(ngg,device=dev).index_add_(0,gid,qm)/cnt.clamp(min=1)
    GS.append(np.r_[[t/60],dmax.cpu().numpy(),(qmean*gW).cpu().numpy()])
print(json.dumps(dict(domain="la",backwater=a.backwater,cells=ny*nx,basins=len(bidx),outfalls=no,reaches=nr,accumulators=na)),flush=True)
tw=time.time()
while t<T-1e-6:
    if nstep%20==0:
        hm=float(h.max()); dt=min(a.dtmax,a.alpha*dx/math.sqrt(g*max(hm,0.01)))
        if a.backwater:
            fo,_=backwater(); fb=torch.where(routed,fo[boutc],torch.ones_like(fb))
        else: fo,_=backwater()
        if nstep>0:
            t_sub+=(fo<0.999).float()*dt20; t_rev+=(fo<=0).float()*dt20; t_half+=(fo<0.5).float()*dt20
        dt20=0.0
    k=min(int(t//900),M["n_rain"]-1); dtk=min(dt,T-t)
    if k!=kcur: r=(rain[k][rii[:,None],rjj[None,:]]*C).contiguous(); rsum=r.sum()*A; kcur=k
    if t>=nextframe: snapshot(); nextframe+=900
    if t>=nextg: gsnap(); nextg+=300
    h,qx,qy,bo,pp,oc,hmax,tfirst10=stepc(h,qx,qy,r,torch.tensor(dtk,device=dev),torch.tensor((t+dtk)/60,device=dev),hmax,tfirst10)
    h,vi,vl,add=inlets(h,dtk); oin+=add
    acc["rain"]+=rsum*dtk; acc["inlet"]+=vi; acc["lost"]+=vl; acc["pump"]+=pp; acc["ocean"]+=oc; acc["bnd"]+=bo
    t+=dtk; nstep+=1; dt20+=dtk
    if nstep%2000==0 or t>=T-1e-6:
        pass
    if abs((t%900))<dtk and t>1:
        vv={k_:float(v) for k_,v in acc.items()}
        print(f"t={t/3600:6.2f} h  dt={dt:.3f}  hmax={hm:.2f}  steps={nstep}  wall={time.time()-tw:.0f}s  vin={vv['rain']:.0f} drain={vv['inlet']:.0f} lost={vv['lost']:.0f} pump={vv['pump']:.0f} ocean={vv['ocean']:.0f} bnd={vv['bnd']:.0f} stored={float(h.sum())*A:.0f}",flush=True)
snapshot(); gsnap()
wall=time.time()-tw; vv={k_:float(v) for k_,v in acc.items()}; vs=float(h.sum())*A
o=a.out
np.save(f"{o}/hmax.npy",hmax.cpu().numpy().astype(np.float16)); np.save(f"{o}/tfirst10_min.npy",tfirst10.cpu().numpy().astype(np.float16))
np.savez_compressed(f"{o}/depth_100m_15min.npz",depth=np.stack(D100)); np.savez_compressed(f"{o}/uv_200m_15min.npz",u=np.stack(U200),v=np.stack(V200))
np.savez_compressed(f"{o}/series.npz",reach_vol=np.stack(RV),reach_dmax=np.stack(RD),acc_vol=np.stack(AV),out_wse=np.stack(OW),out_f=np.stack(OF),out_q=np.stack(OQ),
    gauge=np.stack(GS),points=np.stack(PS),t_sub_s=t_sub.cpu().numpy(),t_rev_s=t_rev.cpu().numpy(),t_half_s=t_half.cpu().numpy())
mb=dict(vol_rain_m3=vv["rain"],vol_inlet_m3=vv["inlet"],vol_drain_lost_m3=vv["lost"],vol_pump_m3=vv["pump"],vol_ocean_m3=vv["ocean"],vol_boundary_out_m3=vv["bnd"],vol_stored_m3=vs,
  mass_error_m3=vv["rain"]-vv["lost"]-vv["pump"]-vv["ocean"]-vv["bnd"]-vs,steps=nstep,wall_s=wall,sim_hours=a.hours,args=vars(a),gpu=torch.cuda.get_device_name(0),torch=torch.__version__)
json.dump(mb,open(f"{o}/run.json","w"),indent=1); print("DONE",json.dumps(mb),flush=True)
