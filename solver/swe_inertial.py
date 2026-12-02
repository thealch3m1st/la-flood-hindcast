"""GPU local-inertial 2D flood solver (de Almeida & Bates 2012 / LISFLOOD-FP 'ACC' scheme), PyTorch.
Rain forcing on a coarse grid (MRMS/HRRR) mapped by index; tier-1 uniform drain sink, tier-2 catch-basin weir sinks,
lumped freeway pump sink; free-outfall edges. Writes max depth, first-wet times, 15-min frames, point series, mass balance."""
import torch, numpy as np, json, time, sys, os, math, argparse
p=argparse.ArgumentParser()
p.add_argument("--domain"); p.add_argument("--tier",type=int,default=1); p.add_argument("--pump",type=float,default=1.0)
p.add_argument("--rain",default="mrms"); p.add_argument("--out"); p.add_argument("--hours",type=float,default=26.0)
p.add_argument("--alpha",type=float,default=0.7); p.add_argument("--dtmax",type=float,default=5.0); p.add_argument("--nocompile",action="store_true")
a=p.parse_args()
dev="cuda" if torch.cuda.is_available() else "cpu"; g=9.81
DATA=os.environ.get("DATA","/data")
I=np.load(f"{DATA}/inputs/{a.domain}.npz"); M=json.load(open(f"{DATA}/inputs/{a.domain}_meta.json")); A=M["assumptions"]
if "zq_delta" in I.files:
    ZZ=(np.cumsum(I["zq_delta"].astype(np.int32),axis=1).astype(np.uint16)/200.0+float(I["zmin"])).astype(np.float32)
else: ZZ=I["z"]
dx=M["dx"]; ny,nx=M["ny"],M["nx"]; cellA=dx*dx
z=torch.tensor(ZZ,device=dev); fw=torch.tensor(I["fw"].astype(bool),device=dev); ch=torch.tensor(I["ch"].astype(bool),device=dev)
rain=torch.tensor(I["hrrr" if a.rain=="hrrr" else "rain"],device=dev)/1000/3600*A["runoff_coeff"]  # m/s effective
rii=torch.tensor(I["rii"].astype(np.int64),device=dev); rjj=torch.tensor(I["rjj"].astype(np.int64),device=dev)
n2=A["manning_n"]**2
t1sink=(A["tier1_capacity_mmph"]/1000/3600) if a.tier==1 else 0.0
t1mask=(~fw)&(~ch)
bidx=torch.tensor(I["bidx"],device=dev); bL=torch.tensor(I["bL"],device=dev); bcap=torch.tensor(I["bcap"],device=dev)
Qpump=a.pump*(33.0/1000/3600)*M["freeway_area_m2"]   # m3/s
# ghost ring: edge elevation minus 0.1 m, depth 0 -> free outfall
zp=torch.nn.functional.pad(z[None,None],(1,1,1,1),mode="replicate")[0,0]-0.0
zp[0,:]-=0.1; zp[-1,:]-=0.1; zp[:,0]-=0.1; zp[:,-1]-=0.1
h=torch.zeros(ny,nx,device=dev); qx=torch.zeros(ny,nx+1,device=dev); qy=torch.zeros(ny+1,nx,device=dev)
hmax=torch.zeros_like(h); tfirst10=torch.full_like(h,float("nan")); tfirst30=torch.full_like(h,float("nan"))
def face(q,etaL,etaR,zL,zR,dt):
    hf=torch.clamp(torch.maximum(etaL,etaR)-torch.maximum(zL,zR),min=0)
    S=(etaR-etaL)/dx
    qn=(q-g*hf*dt*S)/(1+g*dt*n2*q.abs()/torch.clamp(hf,min=1e-3)**(7/3))
    qn=torch.where(hf>1e-3,qn,torch.zeros_like(qn))
    lim=hf*torch.sqrt(g*hf); return torch.clamp(qn,-lim,lim)
def step(h,qx,qy,r,dt):
    hp=torch.nn.functional.pad(h,(1,1,1,1)); eta=zp+hp
    qx=face(qx,eta[1:-1,:-1],eta[1:-1,1:],zp[1:-1,:-1],zp[1:-1,1:],dt)
    qy=face(qy,eta[:-1,1:-1],eta[1:,1:-1],zp[:-1,1:-1],zp[1:,1:-1],dt)
    # outflow limiter (mass conservative, no negative depth)
    out=torch.relu(qx[:,1:])+torch.relu(-qx[:,:-1])+torch.relu(qy[1:,:])+torch.relu(-qy[:-1,:])
    f=torch.clamp(h*dx/(out*dt+1e-12),max=1.0)
    fp=torch.nn.functional.pad(f,(1,1,1,1),value=1.0)
    qx=torch.where(qx>0,qx*fp[1:-1,:-1],qx*fp[1:-1,1:]); qy=torch.where(qy>0,qy*fp[:-1,1:-1],qy*fp[1:,1:-1])
    bout=(qx[:,-1].clamp(min=0).sum()-qx[:,0].clamp(max=0).sum()+qy[-1,:].clamp(min=0).sum()-qy[0,:].clamp(max=0).sum())*dx*dt
    h=h+(qx[:,:-1]-qx[:,1:]+qy[:-1,:]-qy[1:,:])*dt/dx+r*dt
    h=torch.clamp(h,min=0)
    return h,qx,qy,bout
stepc=step if a.nocompile else torch.compile(step)
def sinks(h,dt):
    d1=torch.zeros((),device=dev); d2=torch.zeros((),device=dev); pp=torch.zeros((),device=dev)
    if a.tier==1:
        rem=torch.where(t1mask,torch.clamp(h,max=t1sink*dt),torch.zeros_like(h)); h=h-rem; d1=rem.sum()*cellA
    if a.tier==2 and len(bidx):
        hb=h.view(-1)[bidx]; Q=torch.minimum(1.66*bL*hb.clamp(min=0)**1.5,bcap)
        vol=torch.minimum(Q*dt,hb*cellA); hv=h.view(-1).clone(); hv.index_add_(0,bidx,-vol/cellA); h=hv.view(ny,nx).clamp(min=0); d2=vol.sum()
    if Qpump>0:
        hf=torch.where(fw,h,torch.zeros_like(h)); V=hf.sum()*cellA
        s=torch.clamp(Qpump*dt/(V+1e-9),max=1.0); h=h-hf*s; pp=V*s
    return h,d1+d2,pp
# point series: cells within radius (freeway-only if report is on freeway, else non-channel)
yy,xx=torch.meshgrid(torch.arange(ny,device=dev),torch.arange(nx,device=dev),indexing="ij")
pidx=[];pid=[]
for k,pt in enumerate(M["points"]):
    rc=pt["radius_m"]/dx; m=((yy-pt["i"])**2+(xx-pt["j"])**2)<=rc*rc
    m&=(fw if pt["freeway"] else ~ch)
    ix=torch.nonzero(m.view(-1)).view(-1); pidx.append(ix); pid.append(torch.full_like(ix,k))
pidx=torch.cat(pidx) if pidx else torch.zeros(0,dtype=torch.long,device=dev); pid=torch.cat(pid) if len(pid) else pidx
npt=len(M["points"]); pts_series=[]
os.makedirs(a.out,exist_ok=True)
T=a.hours*3600; t=0.0; dt=1.0; nstep=0; vin=0.0; vdrain=0.0; vpump=0.0; vbnd=0.0; frames=[]; nextframe=0.0; nextpt=0.0
t_wall=time.time(); hmax_cur=0.0; kcur=-1
vin_t=torch.zeros((),device=dev,dtype=torch.float64); vdr_t=vin_t.clone(); vpu_t=vin_t.clone(); vbn_t=vin_t.clone()
print(json.dumps(dict(domain=a.domain,tier=a.tier,pump=a.pump,rain=a.rain,cells=ny*nx,Qpump_m3s=Qpump,basins=int(len(bidx)))),flush=True)
while t<T-1e-6:
    if nstep%20==0:
        hmax_cur=float(h.max()); dt=min(a.dtmax,a.alpha*dx/math.sqrt(g*max(hmax_cur,0.01)))
    k=min(int(t//M["dt_rain_s"]),M["n_rain"]-1)
    dtk=min(dt,T-t)
    if k!=kcur: r=rain[k][rii[:,None],rjj[None,:]].contiguous(); rsum=r.sum()*cellA; kcur=k
    h,qx,qy,bo=stepc(h,qx,qy,r,torch.tensor(dtk,device=dev))
    h,dd,pp=sinks(h,dtk)
    vin_t+=rsum*dtk; vdr_t+=dd; vpu_t+=pp; vbn_t+=bo
    t+=dtk; nstep+=1
    hmax=torch.maximum(hmax,h); tm=t/60
    tfirst10=torch.where(torch.isnan(tfirst10)&(h>=0.10),torch.full_like(h,tm),tfirst10)
    tfirst30=torch.where(torch.isnan(tfirst30)&(h>=0.30),torch.full_like(h,tm),tfirst30)
    if t>=nextpt:
        hv=h.view(-1)[pidx]
        mx=torch.zeros(npt,device=dev).scatter_reduce(0,pid,hv,reduce="amax",include_self=True)
        wet=torch.zeros(npt,device=dev).scatter_add(0,pid,(hv>=0.10).float())
        cnt=torch.zeros(npt,device=dev).scatter_add(0,pid,torch.ones_like(hv))
        pts_series.append([t/60]+mx.tolist()+(wet/cnt.clamp(min=1)).tolist()); nextpt+=60
    if t>=nextframe:
        vin,vdrain,vpump,vbnd=float(vin_t),float(vdr_t),float(vpu_t),float(vbn_t)
        fr=torch.nn.functional.max_pool2d(h[None,None],4,ceil_mode=True)[0,0] if False else torch.nn.functional.avg_pool2d(h[None,None],4,ceil_mode=True)[0,0]
        frames.append(fr.half().cpu().numpy()); nextframe+=900
        print(f"t={t/3600:6.2f} h  dt={dt:.3f}  hmax={hmax_cur:.2f}  steps={nstep}  wall={time.time()-t_wall:.0f}s  vin={vin:.0f} drain={vdrain:.0f} pump={vpump:.0f} bnd={vbnd:.0f} stored={float(h.sum())*cellA:.0f}",flush=True)
wall=time.time()-t_wall
vin,vdrain,vpump,vbnd=float(vin_t),float(vdr_t),float(vpu_t),float(vbn_t)
vstore=float(h.sum())*cellA
np.save(f"{a.out}/hmax.npy",hmax.cpu().numpy()); np.save(f"{a.out}/tfirst10_min.npy",tfirst10.cpu().numpy()); np.save(f"{a.out}/tfirst30_min.npy",tfirst30.cpu().numpy())
np.save(f"{a.out}/h_final.npy",h.cpu().numpy())
np.savez_compressed(f"{a.out}/frames_8m_15min.npz",frames=np.stack(frames))
np.save(f"{a.out}/point_series.npy",np.array(pts_series,"float32"))
mb=dict(vol_rain_m3=vin,vol_drain_m3=vdrain,vol_pump_m3=vpump,vol_boundary_out_m3=vbnd,vol_stored_m3=vstore,mass_error_m3=vin-vdrain-vpump-vbnd-vstore,
  steps=nstep,wall_s=wall,sim_hours=a.hours,args=vars(a),gpu=torch.cuda.get_device_name(0) if dev=="cuda" else "cpu",torch=torch.__version__)
json.dump(mb,open(f"{a.out}/run.json","w"),indent=1); print("DONE",json.dumps(mb),flush=True)
