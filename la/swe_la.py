"""LA-wide 10 m local-inertial solver (same scheme as swe_inertial.py) with burned channels (1D-in-2D, two-way by bank overtopping),
catch-basin inlets routed to channel pseudo-outfalls with an optional backwater factor, per-cell freeway pumps, ocean sink.
Outputs: hmax/tfirst10 (10 m), depth 100 m + u,v 200 m every 15 min, reach/accumulator/outfall series (15 min), gauge series (5 min), report points.
v2 (all off by default, so old command lines reproduce old runs): --inputs dir, per-corridor pumps (--pump-corr "I 710=0", --pump-710),
lumped deep storage (--deep-cap), channel Froude cap / roughness (--fr-chan, --n-chan), pervious runoff (--c-nat, --ia-mm),
external rain (--rain-npz), and hot start (--state-in / --state-out / --save-state-at / --reset-max) for live rolling runs."""
import torch, numpy as np, json, time, os, math, argparse
p=argparse.ArgumentParser(); p.add_argument("--out"); p.add_argument("--backwater",type=int,default=1); p.add_argument("--hours",type=float,default=26.0)
p.add_argument("--pump",type=float,default=0.5); p.add_argument("--alpha",type=float,default=0.7); p.add_argument("--dtmax",type=float,default=5.0)
p.add_argument("--inputs",default="inputs"); p.add_argument("--pump-corr",action="append",default=[],help='REF=frac, e.g. "I 710=0" (OSM ref)')
p.add_argument("--pump-710",type=float,default=None,help="shorthand for --pump-corr 'I 710=X'")
p.add_argument("--deep-cap",type=float,default=0.0,help="m; water deeper than this in deep real storage (inputs deep.npy) is lumped into a storage counter")
p.add_argument("--fr-chan",type=float,default=1.0,help="Froude cap on faces touching channel cells (1 = old)"); p.add_argument("--n-chan",type=float,default=1.0,help="multiplier on channel Manning n")
p.add_argument("--c-nat",type=float,default=-1.0,help="runoff coefficient for pervious cells (C<0.85); <0 keeps inputs"); p.add_argument("--ia-mm",type=float,default=0.0,help="initial abstraction on pervious cells, mm")
p.add_argument("--rain-npz",default=None,help="npz with rain (n,rny,rnx) mm/h on the inputs rain grid and dt_s"); p.add_argument("--rain-scale",type=float,default=1.0)
p.add_argument("--state-in",default=None); p.add_argument("--state-out",default=None); p.add_argument("--save-state-at",type=float,default=-1.0,help="sim hours")
p.add_argument("--reset-max",type=int,default=0,help="after --state-in, restart hmax/tfirst10 at the hot-start time (forecast segments)")
p.add_argument("--frames",type=int,default=1,help="0 skips 100 m/200 m frame stacks")
a=p.parse_args(); dev="cuda"; g=9.81
I=os.environ.get("DATA","/data")+f"/la/{a.inputs}"; M=json.load(open(f"{I}/meta.json")); V=np.load(f"{I}/vec.npz")
ny,nx,dx=M["ny"],M["nx"],M["dx"]; A=dx*dx
z=torch.tensor(np.load(f"{I}/z.npy"),device=dev)
mk=np.load(f"{I}/masks.npy"); chm=torch.tensor((mk&1)>0,device=dev); fw=torch.tensor((mk&2)>0,device=dev); ocean=torch.tensor((mk&4)>0,device=dev); del mk
nn=torch.tensor(np.load(f"{I}/n.npy"),device=dev); nn=torch.where(chm,nn*a.n_chan,nn); n2=nn**2
n2x=torch.nn.functional.pad(n2,(1,1),mode="replicate"); n2x=0.5*(n2x[:,:-1]+n2x[:,1:])
n2y=torch.nn.functional.pad(n2[None],(0,0,1,1),mode="replicate")[0]; n2y=0.5*(n2y[:-1]+n2y[1:]); del nn,n2
C=torch.tensor(np.load(f"{I}/C.npy").astype(np.float32),device=dev); perv=C<0.85
if a.c_nat>=0: C=torch.where(perv,torch.full_like(C,a.c_nat),C)
T0UTC=M.get("t0_utc","2026-12-01T12:00")
if a.rain_npz: RZ=np.load(a.rain_npz); RA=RZ["rain"].astype(np.float32)*a.rain_scale; dtr=float(RZ["dt_s"]); T0UTC=str(RZ["t0_utc"]) if "t0_utc" in RZ else T0UTC
else: RA=V["rain"].astype(np.float32)*a.rain_scale; dtr=float(M.get("dt_rain_s",900))
nrain=RA.shape[0]
# initial abstraction on the rain grid: fraction of each block's rain left after the first ia_mm (cumulative from event start)
dep=RA*dtr/3600; cum0=np.cumsum(dep,0)-dep; IAF=np.clip((cum0+dep-a.ia_mm)/np.maximum(dep,1e-6),0,1) if a.ia_mm>0 else np.ones_like(RA)
iaf=torch.tensor(IAF,device=dev); del dep,cum0,IAF
rain=torch.tensor(RA,device=dev)/1000/3600; rii=torch.tensor(V["rii"].astype(np.int64),device=dev); rjj=torch.tensor(V["rjj"].astype(np.int64),device=dev)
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
# per-cell pump rate (m/s): --pump everywhere on freeway cells, overridden per corridor
corr={}
for s_ in a.pump_corr: k_,v_=s_.rsplit("=",1); corr[k_.strip()]=float(v_)
if a.pump_710 is not None: corr["I 710"]=a.pump_710
pump_rate=torch.where(fw,torch.full((ny,nx),a.pump*33.0/1000/3600,device=dev),torch.zeros(ny,nx,device=dev))
if corr:
    CJ=json.load(open(f"{I}/corridors.json")); FR=torch.tensor(np.load(f"{I}/fwref.npy").astype(np.int64),device=dev)
    for c_ in CJ:
        if c_["ref"] in corr: pump_rate=torch.where(fw&(FR==c_["id"]),torch.full_like(pump_rate,corr[c_["ref"]]*33.0/1000/3600),pump_rate)
    del FR
deep=torch.tensor(np.load(f"{I}/deep.npy"),device=dev) if a.deep_cap>0 else torch.zeros(ny,nx,dtype=torch.bool,device=dev); dcap=a.deep_cap if a.deep_cap>0 else 1e9
chp=torch.nn.functional.pad(chm.float()[None],(1,1,1,1))[0]; frx=torch.where(torch.maximum(chp[1:-1,:-1],chp[1:-1,1:])>0,a.fr_chan,1.0); fry=torch.where(torch.maximum(chp[:-1,1:-1],chp[1:,1:-1])>0,a.fr_chan,1.0); del chp
zp=torch.nn.functional.pad(z[None,None],(1,1,1,1),mode="replicate")[0,0]
zp[0,:]-=0.1; zp[-1,:]-=0.1; zp[:,0]-=0.1; zp[:,-1]-=0.1
h=torch.zeros(ny,nx,device=dev); qx=torch.zeros(ny,nx+1,device=dev); qy=torch.zeros(ny+1,nx,device=dev)
hmax=torch.zeros_like(h); tfirst10=torch.full_like(h,float("nan"))
def face(q,etaL,etaR,zL,zR,n2f,frf,dt):
    hf=torch.clamp(torch.maximum(etaL,etaR)-torch.maximum(zL,zR),min=0); S=(etaR-etaL)/dx
    qn=(q-g*hf*dt*S)/(1+g*dt*n2f*q.abs()/torch.clamp(hf,min=1e-3)**(7/3)); qn=torch.where(hf>1e-3,qn,torch.zeros_like(qn))
    lim=frf*hf*torch.sqrt(g*hf); return torch.clamp(qn,-lim,lim)
def step(h,qx,qy,r,dt,tm,hmax,tf):
    hp=torch.nn.functional.pad(h,(1,1,1,1)); eta=zp+hp
    qx=face(qx,eta[1:-1,:-1],eta[1:-1,1:],zp[1:-1,:-1],zp[1:-1,1:],n2x,frx,dt); qy=face(qy,eta[:-1,1:-1],eta[1:,1:-1],zp[:-1,1:-1],zp[1:,1:-1],n2y,fry,dt)
    out=torch.relu(qx[:,1:])+torch.relu(-qx[:,:-1])+torch.relu(qy[1:,:])+torch.relu(-qy[:-1,:])
    f=torch.clamp(h*dx/(out*dt+1e-12),max=1.0); fp=torch.nn.functional.pad(f,(1,1,1,1),value=1.0)
    qx=torch.where(qx>0,qx*fp[1:-1,:-1],qx*fp[1:-1,1:]); qy=torch.where(qy>0,qy*fp[:-1,1:-1],qy*fp[1:,1:-1])
    bout_=(qx[:,-1].clamp(min=0).sum()-qx[:,0].clamp(max=0).sum()+qy[-1,:].clamp(min=0).sum()-qy[0,:].clamp(max=0).sum())*dx*dt
    h=torch.clamp(h+(qx[:,:-1]-qx[:,1:]+qy[:-1,:]-qy[1:,:])*dt/dx+r*dt,min=0)
    pr=torch.where(fw,torch.clamp(h,max=pump_rate*dt),torch.zeros_like(h)); h=h-pr
    oc=torch.where(ocean,h,torch.zeros_like(h)); h=h-oc
    ds=torch.where(deep,torch.relu(h-dcap),torch.zeros_like(h)); h=h-ds
    hmax=torch.maximum(hmax,h); tf=torch.where(torch.isnan(tf)&(h>=0.10),tm,tf)
    return h,qx,qy,bout_,pr.sum()*A,oc.sum()*A,ds.sum()*A,hmax,tf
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
acc={k:torch.zeros((),device=dev,dtype=torch.float64) for k in ["rain","inlet","lost","pump","ocean","bnd","deep"]}
t_start=0.0
if a.state_in:
    ST=np.load(a.state_in); h=torch.tensor(ST["h"].astype(np.float32),device=dev); qx=torch.tensor(ST["qx"].astype(np.float32),device=dev); qy=torch.tensor(ST["qy"].astype(np.float32),device=dev)
    t=float(ST["t"]); t_start=t; nstep=int(ST["nstep"])//20*20; h0_vol=float(h.sum())*A
    for k_ in acc: acc[k_]+=float(ST["acc_"+k_]) if "acc_"+k_ in ST else 0.0
    if a.reset_max: hmax=h.clone(); tfirst10=torch.where(h>=0.10,torch.full_like(h,t/60),torch.full_like(h,float("nan")))
    else: hmax=torch.tensor(ST["hmax"].astype(np.float32),device=dev); tfirst10=torch.tensor(ST["tfirst10"].astype(np.float32),device=dev)
    nextframe=math.ceil(t/900-1e-9)*900.0; nextg=math.ceil(t/300-1e-9)*300.0; del ST
else: h0_vol=0.0
def save_state(path):
    vv={("acc_"+k_):float(v) for k_,v in acc.items()}; tmp=path+".tmp.npz"
    np.savez(tmp,h=h.cpu().numpy(),qx=qx.half().cpu().numpy(),qy=qy.half().cpu().numpy(),hmax=hmax.half().cpu().numpy(),tfirst10=tfirst10.half().cpu().numpy(),t=t,nstep=nstep,**vv)
    os.replace(tmp,path); print(f"STATE {path} t={t/3600:.3f} h",flush=True)
saved=False; dt20=0.0
D100=[];U200=[];V200=[];RV=[];RD=[];AV=[];OW=[];OF=[];OQ=[];GS=[];PS=[]
KB1=int(round(100/dx)); KB2=int(round(200/dx))  # frames stay on the 100 m / 200 m grids at any dx
def block(x,k): return torch.nn.functional.avg_pool2d(x[None,None],k,ceil_mode=True)[0,0]
def snapshot():
    global oin
    if a.frames: D100.append(block(h,KB1).half().cpu().numpy())
    qxc=0.5*(qx[:,:-1]+qx[:,1:]); qyc=0.5*(qy[:-1,:]+qy[1:,:]); hb=block(h,KB2); m=hb>0.01
    if a.frames: U200.append(torch.where(m,block(qxc,KB2)/hb.clamp(min=0.01),torch.zeros_like(hb)).half().cpu().numpy()); V200.append(torch.where(m,-block(qyc,KB2)/hb.clamp(min=0.01),torch.zeros_like(hb)).half().cpu().numpy())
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
    k=min(int(t//dtr),nrain-1); dtk=min(dt,T-t)
    if a.save_state_at>0 and not saved: dtk=min(dtk,max(a.save_state_at*3600-t,1e-3)) if t<a.save_state_at*3600 else dtk
    if k!=kcur: r=(rain[k][rii[:,None],rjj[None,:]]*C*torch.where(perv,iaf[k][rii[:,None],rjj[None,:]],torch.ones_like(C))).contiguous(); rsum=r.sum()*A; kcur=k
    if t>=nextframe: snapshot(); nextframe+=900
    if t>=nextg: gsnap(); nextg+=300
    h,qx,qy,bo,pp,oc,dsv,hmax,tfirst10=stepc(h,qx,qy,r,torch.tensor(dtk,device=dev),torch.tensor((t+dtk)/60,device=dev),hmax,tfirst10)
    h,vi,vl,add=inlets(h,dtk); oin+=add
    acc["rain"]+=rsum*dtk; acc["inlet"]+=vi; acc["lost"]+=vl; acc["pump"]+=pp; acc["ocean"]+=oc; acc["bnd"]+=bo; acc["deep"]+=dsv
    t+=dtk; nstep+=1; dt20+=dtk
    if a.save_state_at>0 and not saved and t>=a.save_state_at*3600-1e-6 and a.state_out: save_state(a.state_out); saved=True
    if nstep%2000==0 or t>=T-1e-6:
        pass
    if abs((t%900))<dtk and t>1:
        vv={k_:float(v) for k_,v in acc.items()}
        print(f"t={t/3600:6.2f} h  dt={dt:.3f}  hmax={hm:.2f}  steps={nstep}  wall={time.time()-tw:.0f}s  vin={vv['rain']:.0f} drain={vv['inlet']:.0f} lost={vv['lost']:.0f} pump={vv['pump']:.0f} deep={vv['deep']:.0f} ocean={vv['ocean']:.0f} bnd={vv['bnd']:.0f} stored={float(h.sum())*A:.0f}",flush=True)
snapshot(); gsnap()
if a.state_out and not saved: save_state(a.state_out)
wall=time.time()-tw; vv={k_:float(v) for k_,v in acc.items()}; vs=float(h.sum())*A
o=a.out
if a.frames: np.savez_compressed(f"{o}/depth_100m_15min.npz",depth=np.stack(D100)); np.savez_compressed(f"{o}/uv_200m_15min.npz",u=np.stack(U200),v=np.stack(V200))
np.save(f"{o}/hmax.npy",hmax.cpu().numpy().astype(np.float16)); np.save(f"{o}/tfirst10_min.npy",tfirst10.cpu().numpy().astype(np.float16))
np.savez_compressed(f"{o}/series.npz",reach_vol=np.stack(RV),reach_dmax=np.stack(RD),acc_vol=np.stack(AV),out_wse=np.stack(OW),out_f=np.stack(OF),out_q=np.stack(OQ),
    gauge=np.stack(GS),points=np.stack(PS),t_sub_s=t_sub.cpu().numpy(),t_rev_s=t_rev.cpu().numpy(),t_half_s=t_half.cpu().numpy())
mb=dict(t0_utc=T0UTC,dx=dx,t_start_h=t_start/3600,vol_initial_m3=h0_vol,vol_deep_storage_m3=vv["deep"],vol_rain_m3=vv["rain"],vol_inlet_m3=vv["inlet"],vol_drain_lost_m3=vv["lost"],vol_pump_m3=vv["pump"],vol_ocean_m3=vv["ocean"],vol_boundary_out_m3=vv["bnd"],vol_stored_m3=vs,
  mass_error_m3=vv["rain"]-vv["lost"]-vv["pump"]-vv["ocean"]-vv["bnd"]-vv["deep"]-vs,steps=nstep,wall_s=wall,sim_hours=a.hours,args=vars(a),gpu=torch.cuda.get_device_name(0),torch=torch.__version__)
json.dump(mb,open(f"{o}/run.json","w"),indent=1); print("DONE",json.dumps(mb),flush=True)
