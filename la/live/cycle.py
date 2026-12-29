"""Live rolling forecast cycles (or a replay of a past storm as if live).
Each cycle: observed MRMS rain to the analysis time ta, HRRR forecast rain for +H h (scaled by the gauge nudge),
then for every ensemble member a hot-started run from that member's previous analysis state to ta (state saved)
and on to ta+H. Members differ only in I-710 pump capacity; every other freeway runs at --other-pump.
After the runs: score members against reports so far (weights), compare gauges (nudge), write alerts/status,
a public bundle for the Pages site and feed the 3D viewer (runs/la_live_<member>)."""
import os, sys, json, time, glob, shutil, argparse, subprocess, tarfile, datetime as dt, numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import DATA, LA, LIVE, UTC, utc, iso, stamp, pt, floor15, rj, wj, log
import ingest, obs, alerts
p=argparse.ArgumentParser()
p.add_argument("--mode",choices=["live","replay"],default="live"); p.add_argument("--event",default=None)
p.add_argument("--t0",default=None,help="event start (UTC ISO); live default: first cycle time minus --spinup-h")
p.add_argument("--spinup-h",type=float,default=6.0); p.add_argument("--inputs",default="inputs_live20"); p.add_argument("--horizon",type=float,default=6.0)
p.add_argument("--members",default="p710_100=1.0,p710_50=0.5,p710_0=0.0"); p.add_argument("--other-pump",type=float,default=0.5)
p.add_argument("--extra",default="--fr-chan 1.5 --ia-mm 10 --deep-cap 8 --backwater 1",help="solver options shared by all members")
p.add_argument("--times",default="",help="replay: comma-separated UTC ISO cycle times"); p.add_argument("--interval-min",type=float,default=60)
p.add_argument("--once",action="store_true"); p.add_argument("--no-bias",dest="bias",action="store_false",help="use raw HRRR (default: scale by recent obs/HRRR and blend radar persistence into the first hours)"); a=p.parse_args()
MEM=[(k,float(v)) for k,v in (x.split("=") for x in a.members.split(","))]; CENTRAL=MEM[len(MEM)//2][0]
replay=a.mode=="replay"
EV=None; T0=None; TA=None
def latest_state(m,ta):
    best=None
    for f in glob.glob(f"{EV}/members/{m}/state_*.npz"):
        t=dt.datetime.strptime(os.path.basename(f)[6:-4],"%Y%m%dT%H%MZ").replace(tzinfo=UTC)
        if t<ta and (best is None or t>best[0]): best=(t,f)
    return best
def run_member(m,x710,rain_npz,ta,cyc):
    o=f"{cyc}/{m}"; os.makedirs(o,exist_ok=True); os.makedirs(f"{EV}/members/{m}",exist_ok=True)
    ta_h=(ta-T0).total_seconds()/3600; st=latest_state(m,ta)
    cmd=[sys.executable,f"{LA}/swe_la.py","--inputs",a.inputs,"--rain-npz",rain_npz,"--pump",str(a.other_pump),"--pump-710",str(x710),*a.extra.split(),
         "--hours",f"{ta_h+a.horizon:.4f}","--save-state-at",f"{ta_h:.4f}","--state-out",f"{EV}/members/{m}/state_{stamp(ta)}.npz","--out",o]
    if st: cmd+=["--state-in",st[1],"--reset-max","1"]
    t1=time.time(); rc=subprocess.run(cmd,stdout=open(f"{o}/log.txt","w"),stderr=subprocess.STDOUT).returncode
    seg=st[0] if st else T0
    return dict(member=m,pump_710=x710,rc=rc,wall_s=round(time.time()-t1),seg_start=iso(seg),hot_start=bool(st))
def gauge_compare(cyc,now,ta):
    M=json.load(open(f"{LA}/{a.inputs}/meta.json")); ids=[g["id"] for g in M["gauges"]]; ng=len(ids)
    S=np.load(f"{cyc}/{CENTRAL}/series.npz")["gauge"]; hist=rj(f"{EV}/gauge_sim.json",{})
    for row in S:
        tm=float(row[0])
        if T0+dt.timedelta(minutes=tm)<=ta: hist[f"{tm:.0f}"]=[round(float(x),3) for x in row[1:1+ng]]
    wj(f"{EV}/gauge_sim.json",hist)
    O=obs.gauges(ids,now,replay=replay,since=T0-dt.timedelta(hours=3)); res=[]; win0=ta-dt.timedelta(hours=3)
    for k,gid in enumerate(ids):
        ob=O.get(gid)
        if not ob: continue
        pre=[v for t,v in ob if t<=T0]; base=float(np.median(pre)) if pre else min(v for t,v in ob)
        orise=max([v-base for t,v in ob if win0<=t<=ta],default=None)
        srise=max([v[k] for tm,v in hist.items() if win0<=T0+dt.timedelta(minutes=float(tm))<=ta],default=None)
        if orise is None or srise is None: continue
        res.append(dict(id=gid,name=M["gauges"][k]["name"],obs_rise_m=round(orise,2),sim_depth_m=round(srise,2),used=max(orise,srise)>=0.2,ratio=round((orise+0.05)/(srise+0.05),2)))
    used=[r["ratio"] for r in res if r["used"]]; prev=rj(f"{EV}/nudging.json",{}).get("rain_factor",1.0)
    raw=float(np.clip(np.median(used)**1.5,0.7,1.3)) if used else 1.0; f=float(np.clip(np.sqrt(prev*raw),0.7,1.3))
    nud=dict(cycle=iso(ta),rain_factor=round(f,3),raw=round(raw,3),gauges_used=len(used),rule="factor=sqrt(prev*clip(median((obs+.05)/(sim+.05))^1.5,0.7,1.3)) over the last 3 h, central member; applied to the HRRR rain of the next cycle",gauges=res)
    wj(f"{EV}/nudging.json",nud); return nud
def public_bundle(cyc,status,al,Dm,hm):
    import rasterio
    from rasterio.warp import reproject, Resampling, calculate_default_transform
    from rasterio.transform import Affine
    from PIL import Image
    from pyproj import Transformer
    pub=f"{cyc}/public"; os.makedirs(pub,exist_ok=True)
    k=4; h=np.where(Dm.ch|Dm.oc,0,hm); ny,nx=h.shape; hp=h[:ny//k*k,:nx//k*k].reshape(ny//k,k,nx//k,k).max(axis=(1,3)).astype(np.float32); hp[hp<0.10]=np.nan
    tr=Affine(*Dm.M["transform"])*Affine.scale(k); b=rasterio.transform.array_bounds(*hp.shape,tr)
    dtr,W,H=calculate_default_transform(Dm.M["crs"],"EPSG:3857",hp.shape[1],hp.shape[0],*b); out=np.full((H,W),np.nan,np.float32)
    reproject(hp,out,src_transform=tr,src_crs=Dm.M["crs"],dst_transform=dtr,dst_crs="EPSG:3857",resampling=Resampling.nearest,src_nodata=np.nan,dst_nodata=np.nan)
    tl=Transformer.from_crs("EPSG:3857","EPSG:4326",always_xy=True)
    (lw,ls),(le,ln)=tl.transform(dtr.c,dtr.f+dtr.e*H),tl.transform(dtr.c+dtr.a*W,dtr.f)
    x=np.clip((np.log(np.nan_to_num(out,nan=0.1).clip(0.1))-np.log(0.1))/(np.log(3.0)-np.log(0.1)),0,1)
    cm=np.array([[198,240,255],[79,179,255],[31,95,214],[58,31,168],[138,10,138],[255,42,109]],float); xi=x*(len(cm)-1); i0=np.floor(xi).astype(int).clip(0,len(cm)-2); fr=(xi-i0)[...,None]
    rgb=(cm[i0]*(1-fr)+cm[i0+1]*fr).astype(np.uint8); im=np.dstack([rgb,np.where(np.isnan(out),0,220).astype(np.uint8)])
    Image.fromarray(im,"RGBA").save(f"{pub}/maxdepth.png",optimize=True)
    keep=["id","kind","name","lat","lon","probability","first_10cm_utc","first_10cm_local","lead_min","already_wet","max_depth_m","area_ha","members","confirmed_by","storm_excess_m","baseline_m","contributing_rain_mm","local_rain_mm"]
    wj(f"{pub}/alerts.json",dict(cycle_utc=status["cycle_utc"],cycle_local=status["cycle_local"],horizon_h=a.horizon,alerts=[{k_:x_[k_] for k_ in keep if k_ in x_} for x_ in al],alert_guard=status.get("alert_guard")))
    st=dict(status); st.pop("members",None); st["maxdepth"]=dict(url="maxdepth.png",bounds=[[round(ls,5),round(lw,5)],[round(ln,5),round(le,5)]],member=CENTRAL,note="max depth over streets and freeways (channels hidden), analysis + forecast window, 80 m")
    wj(f"{pub}/status.json",st)
    buf=f"{EV}/public.tgz.tmp"
    with tarfile.open(buf,"w:gz") as tf:
        for f in os.listdir(pub): tf.add(f"{pub}/{f}",arcname=f)
    os.replace(buf,f"{EV}/public.tgz"); shutil.copyfile(f"{EV}/public.tgz",f"{LIVE}/latest_public.tgz.tmp"); os.replace(f"{LIVE}/latest_public.tgz.tmp",f"{LIVE}/latest_public.tgz")
def viewer_feed(cyc,runinfo):
    for r in runinfo:
        if r["rc"]!=0: continue
        m=r["member"]; src=f"{cyc}/{m}"; d=f"{DATA}/runs/la_live_{m}"; os.makedirs(d,exist_ok=True)
        open(f"{d}/.posted","w").write("live run: the 2-D post_la step is skipped on purpose")
        for f in ["depth_100m_15min.npz","uv_200m_15min.npz","series.npz"]:
            if os.path.exists(f"{src}/{f}"):
                tmp=f"{d}/.{f}"; shutil.copyfile(f"{src}/{f}",tmp); os.replace(tmp,f"{d}/{f}")
        R=rj(f"{src}/run.json",{}); R.update(frames_t0_utc=r["seg_start"],live=True,label=f"LIVE {m} (cycle {iso(TA)})"); wj(f"{d}/run.json",R)
def prune(m,keep=3):
    for f in sorted(glob.glob(f"{EV}/members/{m}/state_*.npz"))[:-keep]: os.remove(f)
DRY_STATE_MAX_M=0.01  # hot-start state drier than this everywhere -> zero-rain baseline is ~0 (verified by an explicit zero-rain run, Dec 28)
def zero_rain_baseline(cyc,ok,ta):
    """Zero-rain control for the alert guard: same solver, same options, same hot start, rain = 0.
    Skipped (baseline = 0) when the hot-start state is dry, which is the normal pre-storm case."""
    cen=CENTRAL if any(r["member"]==CENTRAL for r in ok) else ok[0]["member"]
    st=latest_state(cen,ta+dt.timedelta(seconds=1))
    hs=None
    if st and st[0]==ta:
        S=np.load(st[1]); hs=S["h"].astype(np.float32); del S
    if hs is None or float(np.nanmax(hs))<DRY_STATE_MAX_M:
        return None,dict(method="hot_start_dry" if hs is not None else "no_hot_start_state",hot_start_max_m=None if hs is None else round(float(np.nanmax(hs)),4),baseline_max_m=0.0)
    o=f"{cyc}/dry_baseline"; os.makedirs(o,exist_ok=True)
    R=np.load(f"{cyc}/rain.npz"); np.savez(f"{o}/rain_zero.npz",rain=np.zeros_like(R["rain"]),dt_s=R["dt_s"],t0_utc=str(R["t0_utc"]))
    x710=dict(MEM).get(cen,0.5); ta_h=(ta-T0).total_seconds()/3600
    cmd=[sys.executable,f"{LA}/swe_la.py","--inputs",a.inputs,"--rain-npz",f"{o}/rain_zero.npz","--pump",str(a.other_pump),"--pump-710",str(x710),*a.extra.split(),
         "--hours",f"{ta_h+a.horizon:.4f}","--state-in",st[1],"--reset-max","1","--frames","0","--out",o]
    t1=time.time(); rc=subprocess.run(cmd,stdout=open(f"{o}/log.txt","w"),stderr=subprocess.STDOUT).returncode
    if rc!=0 or not os.path.exists(f"{o}/hmax.npy"):
        return hs,dict(method="hot_start_depth_fallback",rc=rc,hot_start_max_m=round(float(np.nanmax(hs)),3))
    b=np.load(f"{o}/hmax.npy").astype(np.float32)
    return b,dict(method="zero_rain_run",member=cen,hot_start_max_m=round(float(np.nanmax(hs)),3),baseline_max_m=round(float(np.nanmax(b)),3),
        baseline_cells_ge_15cm=int((b>=0.15).sum()),wall_s=round(time.time()-t1))
def cycle(now):
    global TA
    ta=floor15(now) if replay else floor15(now-dt.timedelta(minutes=5)); TA=ta
    if ta<=T0: log("cycle before event start; skip"); return None
    cyc=f"{EV}/cycles/{stamp(ta)}"; os.makedirs(cyc,exist_ok=True); grid=ingest.Grid(f"{LA}/{a.inputs}"); t1=time.time()
    ob,src=ingest.obs_blocks(T0,ta,grid,now=now); nud=rj(f"{EV}/nudging.json",{}).get("rain_factor",1.0)
    fc,init,fh=ingest.fcst_blocks(ta,a.horizon,grid,now=now)
    bias=ingest.hrrr_bias(ta,init,grid,ob) if a.bias else 1.0
    if a.bias: fc=ingest.blend_nowcast(ob,fc*bias)
    np.savez(f"{cyc}/rain.npz",rain=np.concatenate([ob,fc*nud]).astype(np.float32),dt_s=900,t0_utc=iso(T0))
    obs_mm=float(ob.mean(axis=(1,2)).sum()/4); last6=float(ob[-24:].mean(axis=(1,2)).sum()/4); fc_mm=float(fc.mean(axis=(1,2)).sum()/4)
    log(f"cycle {iso(ta)} rain obs {obs_mm:.1f} mm (last 6 h {last6:.1f}) HRRR {init} fh {fh[:1]}..{fh[-1:]} {fc_mm:.1f} mm x{nud}")
    runinfo=[run_member(m,x,f"{cyc}/rain.npz",ta,cyc) for m,x in MEM]
    ok=[r for r in runinfo if r["rc"]==0]
    if not ok: log("all members failed",runinfo); wj(f"{cyc}/status.json",dict(error="all members failed",members=runinfo)); return None
    Dm=alerts.Domain(a.inputs); members={}
    for r in ok: members[r["member"]]=(np.load(f"{cyc}/{r['member']}/hmax.npy").astype(np.float32),np.load(f"{cyc}/{r['member']}/tfirst10_min.npy").astype(np.float32))
    try: baseline,baseinfo=zero_rain_baseline(cyc,ok,ta)
    except Exception as e: log("zero-rain baseline failed",repr(e)); baseline,baseinfo=None,dict(method="failed",error=str(e))
    gmembers={m:(alerts.excess_depth(h,baseline),tf) for m,(h,tf) in members.items()}
    reps=obs.reports(now,replay=replay,since=T0-dt.timedelta(hours=1)); led=rj(f"{EV}/ledger.json",{})
    seg=min(utc(r["seg_start"]) for r in ok); led=alerts.score_reports(Dm,gmembers,T0,reps,led,seg); wj(f"{EV}/ledger.json",led)
    w,hits,n=alerts.weights_from(led,[r["member"] for r in ok]); al_raw=alerts.build(Dm,members,w,T0,ta,a.horizon,reps)
    al_ex=alerts.build(Dm,gmembers,w,T0,ta,a.horizon,reps)
    rain_cum=np.concatenate([ob,fc*nud]).astype(np.float32).sum(0)/4
    al,supp=alerts.guard(Dm,al_ex,members,baseline,rain_cum)
    ex_ids={x["id"] for x in al_ex}
    artifact=[dict(x,suppressed_reason="model artifact: zero-rain baseline already above alert depth") for x in al_raw if x["id"] not in ex_ids]
    supp=artifact+supp
    guard_info=dict(baseline=baseinfo,rain_min_mm=alerts.RAIN_MIN_MM,rain_radius_km=round(alerts.RAIN_RADIUS_CELLS*1.0,1),
        alerts_before_guard=len(al_raw),alerts_after_guard=len(al),artifact_suppressed=len(artifact),
        low_rain_suppressed=sum(1 for x in supp if x.get("suppressed_reason","").startswith("insufficient")),
        suppressed=[dict(id=x["id"],name=x["name"],lat=x["lat"],lon=x["lon"],max_depth_m=x["max_depth_m"],storm_excess_m=x.get("storm_excess_m"),baseline_m=x.get("baseline_m"),contributing_rain_mm=x.get("contributing_rain_mm"),reason=x.get("suppressed_reason")) for x in supp])
    log(f"alert guard: raw {len(al_raw)} -> kept {len(al)}; artifact {len(artifact)}, low rain {guard_info['low_rain_suppressed']}; baseline {baseinfo.get('method')}")
    try: nudn=gauge_compare(cyc,now,ta)
    except Exception as e: log("gauge compare failed",repr(e)); nudn=dict(error=str(e))
    fwA=[x for x in al if x["kind"]=="freeway"]; up=[x for x in al if not x["already_wet"] and x["probability"]>=0.5]
    status=dict(event=a.event,mode=a.mode,cycle_utc=iso(ta),cycle_local=pt(ta),generated_utc=iso(dt.datetime.now(UTC)),event_t0_utc=iso(T0),inputs=a.inputs,horizon_h=a.horizon,
        rain=dict(observed_mm_basin_mean=round(obs_mm,1),observed_last6h_mm=round(last6,1),forecast_mm=round(fc_mm,1),hrrr_init_utc=iso(init) if init else None,hrrr_fh=fh,forecast_scale=nud,hrrr_bias=round(bias,3),obs_sources=sorted(set(src))),
        members=runinfo,weights=w,report_hits=hits,reports_scored=n,nudging=nudn,
        counts=dict(alerts=len(al),freeway=len(fwA),freeway_upcoming_p50=sum(1 for x in fwA if not x["already_wet"] and x["probability"]>=0.5),upcoming_p50=len(up)),
        wall_s=round(time.time()-t1),alert_guard=guard_info)
    wj(f"{cyc}/alerts.json",dict(cycle_utc=iso(ta),alerts=al)); wj(f"{cyc}/status.json",status)
    wj(f"{LIVE}/latest_alerts.json",dict(event=a.event,cycle_utc=iso(ta),cycle_local=pt(ta),generated_utc=status["generated_utc"],weights=w,alerts=al,alert_guard=guard_info))
    wj(f"{LIVE}/latest_status.json",status)
    try: public_bundle(cyc,status,al,Dm,members[CENTRAL][0] if CENTRAL in members else next(iter(members.values()))[0])
    except Exception as e: log("public bundle failed",repr(e))
    viewer_feed(cyc,runinfo)
    for m,_ in MEM:
        prune(m)
        for f in ["hmax.npy","tfirst10_min.npy"]:
            for old in sorted(glob.glob(f"{EV}/cycles/*/{m}/{f}"))[:-2]: os.remove(old)
    log(f"cycle done {iso(ta)} alerts {len(al)} freeway {len(fwA)} weights {w} wall {status['wall_s']} s"); return status
def main():
    global EV,T0
    times=[utc(x) for x in a.times.split(",") if x] if replay else []
    first=times[0] if replay else dt.datetime.now(UTC)
    name=a.event or (f"replay_{first:%Y%m%d}" if replay else f"storm_{first:%Y%m%dT%H}Z"); a.event=name; EV=f"{LIVE}/{name}"; os.makedirs(EV,exist_ok=True)
    E=rj(f"{EV}/event.json")
    if not E:
        t0=utc(a.t0) if a.t0 else (first-dt.timedelta(hours=a.spinup_h)).replace(minute=0,second=0,microsecond=0)
        E=dict(event=name,t0_utc=iso(t0),inputs=a.inputs,members=a.members,other_pump=a.other_pump,extra=a.extra,mode=a.mode,created_utc=iso(dt.datetime.now(UTC))); wj(f"{EV}/event.json",E)
    T0=utc(E["t0_utc"]); wj(f"{LIVE}/current_event.json",dict(event=name,dir=f"live/{name}",t0_utc=E["t0_utc"],mode=a.mode))
    if replay:
        for t in times: cycle(t)
        return
    while True:
        if os.path.exists(f"{LIVE}/STOP"): log("STOP file present; exiting"); return
        t1=dt.datetime.now(UTC)
        try: cycle(t1)
        except Exception as e: log("cycle error",repr(e))
        wj(f"{LIVE}/heartbeat.json",dict(event=name,last_cycle_start_utc=iso(t1),utc=iso(dt.datetime.now(UTC))))
        if a.once: return
        nxt=t1+dt.timedelta(minutes=a.interval_min)
        while dt.datetime.now(UTC)<nxt and not os.path.exists(f"{LIVE}/STOP"): time.sleep(20)
main()
