"""Post-process LA-wide runs (runs in local/flood-hindcast-la). Writes results/la/* and viewer/data/la_* and updates viewer/data/index.json domains.la.
Formats are documented in results/FORMATS.md."""
import os, sys, json, glob, math, csv, datetime as dtm
import numpy as np, rasterio
from rasterio.transform import Affine
from rasterio.warp import reproject, Resampling, calculate_default_transform
from pyproj import Transformer
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib import colors
from PIL import Image
D="/data"
# v2: a run made with --inputs <dir> is post-processed against that inputs dir (reaches, gauges, masks)
_inp=json.load(open(f"{D}/runs/{sys.argv[1]}/run.json"))["args"].get("inputs","inputs") if sys.argv[1:] and os.path.exists(f"{D}/runs/{sys.argv[1]}/run.json") else "inputs"
I=f"{D}/la/{_inp}"; VD=f"{D}/viewer/data"; R=f"{D}/results/la"
for p in [VD,R,f"{R}/geotiff",f"{R}/maps",f"{VD}/la"]: os.makedirs(p,exist_ok=True)
SRC="EPSG:26911"; T0=dtm.datetime(2026,12,1,12,0,tzinfo=dtm.timezone.utc)
def iso(tmin): return (T0+dtm.timedelta(minutes=float(tmin))).strftime("%Y-%m-%dT%H:%MZ")
def pst(tmin): return (T0+dtm.timedelta(minutes=float(tmin))-dtm.timedelta(hours=8)).strftime("%b %-d %-I:%M %p PST")
def tmin_of(s): return (dtm.datetime.fromisoformat(s.replace("Z","+00:00"))-T0).total_seconds()/60
DEP=colors.LinearSegmentedColormap.from_list("dep",["#c6f0ff","#4fb3ff","#1f5fd6","#3a1fa8","#8a0a8a","#ff2a6d"])
BLK=colors.LinearSegmentedColormap.from_list("blk",["#fff3b0","#ffb000","#ff5a00","#c0001a","#5a0030"])
def rgba(a,cmap,vmin,vmax,thr,log=False,alpha=230):
    a=np.nan_to_num(a.astype(np.float32),nan=-1)
    x=np.clip((np.log(np.maximum(a,1e-6))-math.log(vmin))/(math.log(vmax)-math.log(vmin)) if log else (a-vmin)/(vmax-vmin),0,1)
    im=(cmap(x)*255).astype(np.uint8); im[...,3]=np.where(a>=thr,alpha,0); return im
M=json.load(open(f"{I}/meta.json")); ny,nx,dx=M["ny"],M["nx"],M["dx"]; tr=Affine(*M["transform"])
toll=Transformer.from_crs("EPSG:3857","EPSG:4326",always_xy=True)
_wc={}
def warp(arr,src_tr,key,w=None,resamp=Resampling.nearest):
    h0,w0=arr.shape
    if key not in _wc:
        b=rasterio.transform.array_bounds(h0,w0,src_tr); dtr,W,H=calculate_default_transform(SRC,"EPSG:3857",w0,h0,*b,dst_width=w or w0,dst_height=int((w or w0)*h0/w0))
        x0,y1=dtr.c,dtr.f; x1,y0=x0+dtr.a*W,y1+dtr.e*H; (lw,ls),(le,ln)=toll.transform(x0,y0),toll.transform(x1,y1); _wc[key]=(dtr,W,H,[[ls,lw],[ln,le]])
    dtr,W,H,bd=_wc[key]; out=np.full((H,W),np.nan,np.float32)
    reproject(arr.astype(np.float32),out,src_transform=src_tr,src_crs=SRC,dst_transform=dtr,dst_crs="EPSG:3857",resampling=resamp,src_nodata=np.nan,dst_nodata=np.nan)
    return out,bd
def png(im,p): Image.fromarray(im,"RGBA").save(p,optimize=True)
mk=np.load(f"{I}/masks.npy"); chm=(mk&1)>0; fw=(mk&2)>0; ocean=(mk&4)>0; urban=(mk&8)>0; del mk
index=json.load(open(f"{VD}/index.json")) if os.path.exists(f"{VD}/index.json") else {"domains":{}}
DI=index["domains"].setdefault("la",{"runs":{}}); DI["name"]="LA-wide (coastal plain + San Fernando & San Gabriel valleys), 10 m"; DI["crs_overlays"]="EPSG:3857 images, bounds in lat/lon"
# ---- static: hillshade 40 m, rain (from inputs)
if "hillshade" not in DI:
    z=np.load(f"{I}/z.npy",mmap_mode="r")[::4,::4].astype(np.float32); gy,gx=np.gradient(z*2.0,40.0); sl=np.arctan(np.hypot(gx,gy)); asp=np.arctan2(-gx,gy); az=math.radians(360-315+90); e=math.radians(45)
    hs=np.clip(np.sin(e)*np.cos(sl)+np.cos(e)*np.sin(sl)*np.cos(az-asp),0,1); hs[ocean[::4,::4]]=np.nan
    w,bd=warp(hs,tr*Affine.scale(4),"hs4",None,Resampling.bilinear); im=np.zeros(w.shape+(4,),np.uint8); g=np.nan_to_num(w*255).astype(np.uint8); im[...,0]=im[...,1]=im[...,2]=g; im[...,3]=np.where(np.isnan(w),0,255)
    png(im,f"{VD}/la/hillshade.png"); DI["hillshade"]={"url":"data/la/hillshade.png","bounds":bd}
    V=np.load(f"{I}/vec.npz"); Rr=V["rain"]; ri=V["rii"][::40]; rj=V["rjj"][::40]; os.makedirs(f"{VD}/la/rain",exist_ok=True); urls=[]
    RAIN=colors.LinearSegmentedColormap.from_list("rain",["#bfefff","#3ad13a","#ffe600","#ff8c00","#e00000","#c000c0"])
    for k in range(Rr.shape[0]):
        g=Rr[k][ri[:,None],rj[None,:]].astype(np.float32); w,bd=warp(g,tr*Affine.scale(40),"r40"); png(rgba(w,RAIN,0.5,50,0.5),f"{VD}/la/rain/{k:03d}.png"); urls.append(f"data/la/rain/{k:03d}.png")
    DI["rain_mrms"]={"urls":urls,"bounds":bd,"times":[iso(15*k) for k in range(Rr.shape[0])],"max_mmph":float(Rr.max())}
    # static channel reaches, outfalls, accumulators geometry
    json.dump({"type":"FeatureCollection","features":[{"type":"Feature","properties":{k:r[k] for k in ["id","name","km0","km1","W","D"]},"geometry":{"type":"LineString","coordinates":r["line"]}} for r in M["reaches"]]},open(f"{VD}/la/reaches.geojson","w"),separators=(",",":"))
    json.dump(dict(gauges=M["gauges"]),open(f"{VD}/la/gauges_meta.json","w"))
# ---- observations
OBS={}
for g in M["gauges"]:
    gid=g["id"]
    if gid.startswith("USGS"): continue
    p=f"{D}/la/src/nwps_{gid}_20261130_20261202.csv"
    if not os.path.exists(p): continue
    rows=[r for r in csv.DictReader(open(p))]; t=[];s=[];q=[]
    for r in rows:
        try: tt=tmin_of(r["validTime_UTC"]); sv=float(r["primary_ft"]); qv=float(r["secondary_kcfs"])
        except Exception: continue
        if sv<-900: continue
        t.append(tt); s.append(sv*0.3048); q.append(qv*28.3168 if qv>-900 else None)
    OBS[gid]=dict(t=t,stage_m=s,q_m3s=q)
def rdb(path):
    out={}; hdr=None
    for line in open(path):
        if line.startswith("#"): continue
        f=line.rstrip("\n").split("\t")
        if hdr is None: hdr=f; continue
        if f[0].endswith("s") and f[0][:-1].isdigit(): continue
        d=dict(zip(hdr,f)); site=d.get("site_no"); 
        if not site or "datetime" not in d: continue
        try: tz=d.get("tz_cd","PST"); off={"PST":8,"PDT":7,"UTC":0}.get(tz,8); tt=(dtm.datetime.strptime(d["datetime"],"%Y-%m-%d %H:%M").replace(tzinfo=dtm.timezone.utc)+dtm.timedelta(hours=off)-T0).total_seconds()/60
        except Exception: continue
        e=out.setdefault(site,dict(t=[],stage_m=[],q_m3s=[]))
        qk=[k for k in hdr if k.endswith("_00060") and not k.endswith("_cd")]; sk=[k for k in hdr if k.endswith("_00065") and not k.endswith("_cd")]
        def fl(k):
            try: return float(d[k]) if k in d and d[k] not in ("","Ice","Eqp","Ssn","Dis") else None
            except Exception: return None
        e["t"].append(tt); e["q_m3s"].append(fl(qk[0])*0.0283168 if qk and fl(qk[0]) is not None else None); e["stage_m"].append(fl(sk[0])*0.3048 if sk and fl(sk[0]) is not None else None)
    return out
for p in glob.glob(f"{D}/la/src/usgs_iv_*.rdb"):
    for site,e in rdb(p).items(): OBS["USGS"+site]=e
FLAG={"LAAC1":"stuck (flat 1.44 ft) - skipped","LOFC1":"suspect (-9999, negative after peak) - skipped","LAWC1":"flat-top at 6.79 ft from ~08Z Dec 2 - peak timing only","OHBC1":"tide gauge - skipped","RHSC1":"no data","SGGC1":"no data"}
PL=[("Long Beach",33.77,-118.19),("North Long Beach",33.87,-118.19),("Compton",33.896,-118.22),("Lynwood",33.93,-118.21),("South Gate",33.955,-118.21),("Bell",33.977,-118.187),("Bell Gardens",33.965,-118.151),("Commerce",34.0,-118.155),("Downey",33.94,-118.13),
 ("Paramount",33.889,-118.16),("Carson",33.83,-118.28),("Wilmington",33.78,-118.26),("San Pedro",33.736,-118.29),("Torrance",33.835,-118.34),("Gardena",33.888,-118.31),("Inglewood",33.96,-118.35),("Hawthorne",33.916,-118.35),("LAX/Westchester",33.95,-118.4),
 ("Culver City",34.02,-118.396),("Santa Monica",34.02,-118.49),("West LA",34.045,-118.44),("Hollywood",34.098,-118.33),("Downtown LA",34.05,-118.25),("Boyle Heights",34.034,-118.205),("East LA",34.024,-118.172),("South LA",33.99,-118.29),("Watts",33.94,-118.243),
 ("Glendale",34.142,-118.255),("Burbank",34.18,-118.31),("Pasadena",34.148,-118.144),("Alhambra",34.095,-118.127),("El Monte",34.069,-118.028),("Pico Rivera",33.983,-118.096),("Whittier",33.979,-118.033),("Norwalk",33.902,-118.081),("Cerritos",33.858,-118.065),
 ("Lakewood",33.853,-118.134),("Bellflower",33.882,-118.117),("Van Nuys",34.186,-118.449),("North Hollywood",34.172,-118.379),("Sherman Oaks",34.151,-118.449),("Encino",34.159,-118.501),("Reseda",34.201,-118.536),("Northridge",34.228,-118.536),("Canoga Park",34.201,-118.597),
 ("Sun Valley",34.217,-118.37),("Pacoima",34.262,-118.427),("Sylmar",34.307,-118.449),("Sunland-Tujunga",34.256,-118.31),("Arcadia",34.14,-118.035),("Monrovia",34.148,-117.999),("Azusa",34.134,-117.907),("Baldwin Park",34.085,-117.961),("West Covina",34.068,-117.939),
 ("Pomona",34.055,-117.75),("Diamond Bar",34.029,-117.81),("La Puente",34.02,-117.95),("Hacienda Heights",33.993,-117.969),("La Mirada",33.917,-118.012),("Montebello",34.009,-118.105),("Huntington Park",33.982,-118.225),("Vernon",34.004,-118.23),("Malibu",34.035,-118.69)]
PLa=np.array([[p[1],p[2]] for p in PL])
def place(lat,lon): d=(PLa[:,0]-lat)**2+((PLa[:,1]-lon)*0.83)**2; return PL[int(np.argmin(d))][0]
def runpost(rd):
    rn=os.path.basename(rd); RJ=json.load(open(f"{rd}/run.json")); S=np.load(f"{rd}/series.npz"); nf=S["reach_vol"].shape[0]; tf=np.arange(nf)*15.0
    hmax=np.load(f"{rd}/hmax.npy").astype(np.float32); t10=np.load(f"{rd}/tfirst10_min.npy").astype(np.float32)
    for nm,arr in [("maxdepth_m",hmax),("tfirst10cm_min",t10)]:
        a=arr.copy(); a[ocean]=-9999; a[np.isnan(a)]=-9999
        with rasterio.open(f"{R}/geotiff/{rn}_{nm}.tif","w",driver="GTiff",height=ny,width=nx,count=1,dtype="float32",crs=SRC,transform=tr,nodata=-9999,compress="deflate",tiled=True,predictor=3,zlevel=6) as f: f.write(a,1)
    # overland max (channels masked) at 40 m max-pooled
    hm=np.where(chm|ocean,0,hmax); k=4; hp=hm[:ny//k*k,:nx//k*k].reshape(ny//k,k,nx//k,k).max(axis=(1,3))
    w,bd=warp(np.where(hp<0.05,np.nan,hp),tr*Affine.scale(k),"h4"); png(rgba(w,DEP,0.05,2.0,0.05,log=True),f"{VD}/la/{rn}_max.png")
    Dp=np.load(f"{rd}/depth_100m_15min.npz")["depth"].astype(np.float32); os.makedirs(f"{VD}/la/{rn}_frames",exist_ok=True); furls=[]
    ch100=chm[::10,::10][:Dp.shape[1],:Dp.shape[2]]
    for i in range(Dp.shape[0]):
        f_=Dp[i].copy(); f_[f_<0.02]=np.nan; w2,fbd=warp(f_,tr*Affine.scale(10),"d10"); png(rgba(w2,DEP,0.02,1.0,0.02,log=True),f"{VD}/la/{rn}_frames/{i:03d}.png"); furls.append(f"data/la/{rn}_frames/{i:03d}.png")
    # velocity: 200 m UTM -> 400 m, rotate to true north (grid convergence), warp to 3857 grid, int8 at 0.05 m/s, 30-min steps
    UV=np.load(f"{rd}/uv_200m_15min.npz"); U=UV["u"].astype(np.float32); Vv=UV["v"].astype(np.float32)
    lon_c=-118.2; lat_c=34.0; gam=math.atan(math.tan(math.radians(lon_c+117))*math.sin(math.radians(lat_c)))
    c,s=math.cos(-gam),math.sin(-gam); Ue=c*U-s*Vv; Vn=s*U+c*Vv
    sel=list(range(0,Ue.shape[0],2)); hh=Ue.shape[1]//2; ww=Ue.shape[2]//2
    def pool(a): return a[:hh*2,:ww*2].reshape(hh,2,ww,2).mean(axis=(1,3))
    ub=[];vb=[]
    for i in sel:
        uu,bdv=warp(pool(Ue[i]),tr*Affine.scale(40),"uv40"); vv,_=warp(pool(Vn[i]),tr*Affine.scale(40),"uv40"); ub.append(np.nan_to_num(uu)); vb.append(np.nan_to_num(vv))
    ub=np.clip(np.round(np.stack(ub)/0.05),-127,127).astype(np.int8); vb=np.clip(np.round(np.stack(vb)/0.05),-127,127).astype(np.int8)
    with open(f"{VD}/la/{rn}_uv400.bin","wb") as f: f.write(np.stack([ub,vb],1).tobytes())
    vel=dict(url=f"data/la/{rn}_uv400.bin",dtype="int8",scale_mps=0.05,layout="[t][u|v][row(N->S)][col(W->E)]",nt=len(sel),ny=int(ub.shape[1]),nx=int(ub.shape[2]),bounds=bdv,crs="EPSG:3857 grid",times=[iso(15*i) for i in sel],
             note="depth-averaged velocity (m/s) east (u) / north (v); 0 where block-mean depth < 1 cm")
    # channels: reach stage/vol series at 30 min
    rv=S["reach_vol"]; rdm=S["reach_dmax"]; sel2=list(range(0,nf,2))
    reach_stats=[]
    for r in M["reaches"]:
        i=r["id"]; k_=int(np.argmax(rdm[:,i])); reach_stats.append(dict(id=i,name=r["name"],km0=r["km0"],km1=r["km1"],W=r["W"],D=r["D"],peak_depth_m=round(float(rdm[k_,i]),2),peak_time_pst=pst(tf[k_]),peak_vol_m3=round(float(rv[:,i].max())),bankfull_ratio=round(float(rdm[k_,i]/max(r["D"],0.5)),2),lon=r["lon"],lat=r["lat"]))
    json.dump(dict(times=[iso(tf[i]) for i in sel2],depth_cm=np.round(rdm[sel2]*100).astype(int).T.tolist(),vol_m3=np.round(rv[sel2]).astype(int).T.tolist(),stats=reach_stats),open(f"{VD}/la/{rn}_reaches.json","w"),separators=(",",":"))
    # accumulators
    av=S["acc_vol"]; accs=[]
    for a in M["accumulators"]:
        i=a["id"]; k_=int(np.argmax(av[:,i])); accs.append(dict(a,peak_vol_m3=round(float(av[k_,i])),peak_time_pst=pst(tf[k_]),end_vol_m3=round(float(av[-1,i]))))
    top=sorted(accs,key=lambda a:-a["peak_vol_m3"])[:300]
    json.dump(dict(times=[iso(tf[i]) for i in sel2],all=accs,top=[dict(a,vol_series_m3=np.round(av[sel2,a["id"]]).astype(int).tolist()) for a in top]),open(f"{VD}/la/{rn}_accumulators.json","w"),separators=(",",":"))
    # outfalls / backwater
    ow=S["out_wse"]; of=S["out_f"]; oq=S["out_q"]; outs=[]
    for o in M["outfalls"]:
        i=o["id"]; outs.append(dict(o,hours_submerged=round(float(S["t_sub_s"][i])/3600,2),hours_half_blocked=round(float(S["t_half_s"][i])/3600,2),hours_reversed=round(float(S["t_rev_s"][i])/3600,2),
            peak_wse_minus_invert_m=round(float((ow[:,i]-o["invert"]).max()),2),peak_inflow_m3s=round(float(oq[:,i].max()),3)))
    json.dump({"type":"FeatureCollection","features":[{"type":"Feature","properties":{k:v for k,v in o.items() if k not in("lon","lat")},"geometry":{"type":"Point","coordinates":[o["lon"],o["lat"]]}} for o in outs]},open(f"{VD}/la/{rn}_outfalls.geojson","w"),separators=(",",":"))
    topo=sorted(outs,key=lambda o:-o["hours_half_blocked"])[:250]
    json.dump(dict(times=[iso(tf[i]) for i in sel2],series=[dict(id=o["id"],channel=o["channel"],invert=o["invert"],bank=o["bank"],wse=np.round(ow[sel2,o["id"]],2).tolist(),f=np.round(of[sel2,o["id"]],2).tolist(),q_m3s=np.round(oq[sel2,o["id"]],3).tolist()) for o in topo]),open(f"{VD}/la/{rn}_outfall_series.json","w"),separators=(",",":"))
    # blocking hours per drainage area (100 m)
    da=np.load(f"{I}/drain_area_100m.npy"); hb=np.array([o["hours_half_blocked"] for o in outs]); bm=np.where(da>=0,hb[np.clip(da,0,None)],np.nan).astype(np.float32); bm[bm<0.25]=np.nan
    w3,bdb=warp(bm,tr*Affine.scale(10),"d10"); png(rgba(w3,BLK,0.25,12,0.25,alpha=170),f"{VD}/la/{rn}_blocking.png")
    nst=dict(outfalls=len(outs),with_basins=sum(o["basins"]>0 for o in outs),submerged_any=sum(o["hours_submerged"]>0 for o in outs),half_blocked_ge1h=sum(o["hours_half_blocked"]>=1 for o in outs),reversed_any=sum(o["hours_reversed"]>0 for o in outs),
        basins_on_half_blocked_ge1h=int(sum(o["basins"] for o in outs if o["hours_half_blocked"]>=1)),median_half_blocked_h_where_any=float(np.median([o["hours_half_blocked"] for o in outs if o["hours_half_blocked"]>0])) if any(o["hours_half_blocked"]>0 for o in outs) else 0.0,
        by_channel=sorted([dict(channel=c,outfalls=n_,hours_half_blocked_sum=round(sum(o["hours_half_blocked"] for o in outs if o["channel"]==c),1)) for c,n_ in __import__("collections").Counter(o["channel"] for o in outs).items()],key=lambda x:-x["hours_half_blocked_sum"])[:20])
    # 710 corridor: LA River / Compton Creek outfalls between Commerce and Long Beach (lagged-report check: 710 still closed Dec 2 11:48 AM, river at capacity)
    cor=[o for o in outs if ("LOS ANGELES RIVER" in o["channel"] or "COMPTON" in o["channel"] or "RIO HONDO" in o["channel"]) and -118.24<=o["lon"]<=-118.13 and 33.76<=o["lat"]<=34.02]
    if cor:
        fe=np.array([float(of[-1,o["id"]]) for o in cor]); nst["corridor_710"]=dict(outfalls=len(cor),basins=int(sum(o["basins"] for o in cor)),mean_hours_half_blocked=round(float(np.mean([o["hours_half_blocked"] for o in cor])),2),
            max_hours_half_blocked=round(float(max(o["hours_half_blocked"] for o in cor)),2),f_at_sim_end_mean=round(float(fe.mean()),2),frac_blocked_at_sim_end_f_lt_0p5=round(float((fe<0.5).mean()),2),
            first_half_blocked_pst=(lambda ks: pst(tf[min(ks)]) if ks else None)([int(np.nonzero(of[:,o["id"]]<0.5)[0][0]) for o in cor if (of[:,o["id"]]<0.5).any()]),
            note="sim ends Dec 2 6 AM PST; the 11:48 AM closure report is later, so compare against the end-of-run state (f still <0.5 => drains still blocked)")
    # gauges: sim vs obs
    G=S["gauge"]; tg=G[:,0]; ng=len(M["gauges"]); gres=[]
    for k_,g in enumerate(M["gauges"]):
        dep=G[:,1+k_]; q=G[:,1+ng+k_]; o=OBS.get(g["id"]); e=dict(id=g["id"],name=g["name"],lat=g["lat"],lon=g["lon"],flag=FLAG.get(g["id"]),sim_t_min=np.round(tg,1).tolist()[::3],sim_depth_m=np.round(dep,3).tolist()[::3],sim_q_m3s=np.round(q,2).tolist()[::3])
        ip=int(np.argmax(dep)); e.update(sim_peak_depth_m=round(float(dep[ip]),2),sim_peak_pst=pst(tg[ip]),sim_peak_q_m3s=round(float(q.max()),1))
        if o and o["t"]:
            ot=np.array(o["t"]); os_=np.array([x if x is not None else np.nan for x in o["stage_m"]],float); oq_=np.array([x if x is not None else np.nan for x in o["q_m3s"]],float)
            w_=(ot>=0)&(ot<=26*60)
            if w_.any() and np.isfinite(os_[w_]).any():
                base=np.nanmedian(os_[(ot>=-180)&(ot<=0)]) if np.isfinite(os_[(ot>=-180)&(ot<=0)]).any() else np.nanmin(os_[w_])
                j=np.nanargmax(np.where(w_,os_,-np.inf)); e.update(obs_t_min=np.round(ot[w_],1).tolist(),obs_stage_rise_m=np.round(os_[w_]-base,3).tolist(),obs_peak_rise_m=round(float(os_[j]-base),2),obs_peak_pst=pst(ot[j]),
                    peak_timing_err_min=round(float(tg[ip]-ot[j]),0),rise_ratio_sim_over_obs=round(float(dep[ip])/max(float(os_[j]-base),0.05),2))
            if np.isfinite(oq_[w_]).any():
                e.update(obs_q_m3s=[None if not np.isfinite(x) else round(float(x),2) for x in oq_[w_]],obs_peak_q_m3s=round(float(np.nanmax(oq_[w_])),1),q_ratio_sim_over_obs=round(float(q.max())/max(float(np.nanmax(oq_[w_])),0.1),2))
        gres.append(e)
    json.dump(gres,open(f"{VD}/la/{rn}_gauges.json","w"),separators=(",",":"))
    # report validation (hits/misses by area) + false alarms on 5 km tiles
    P=S["points"]; rows=[]
    for k_,p in enumerate(M["points"]):
        tr_=tmin_of(p["time_utc"]); win=tf<=tr_+30; mx=float(P[win,k_].max()) if win.any() else float("nan"); exc=np.nonzero(P[:,k_]>=0.10)[0]; t1=float(tf[exc[0]]) if len(exc) else None
        rows.append(dict(run=rn,report_id=p["id"],kind=p["kind"],conf=p["conf"],area=place(p["lat"],p["lon"]),loc=p["loc"],url=p["url"],report_time_pst=pst(tr_),freeway=p["freeway"],radius_m=p["radius_m"],
            sim_max_depth_by_report_m=round(mx,3),sim_first10cm_pst=pst(t1) if t1 is not None else None,lead_min=round(tr_-t1,1) if t1 is not None else None,after_sim_end=bool(tr_>26*60),hit=bool(mx>=0.10)))
    # countywide media (flood_media_v2): LA Co. rows with coordinates, weighted by location confidence
    mrows=[]; mskip=[]; W8={"high":1.0,"med":0.6,"low":0.3}; FWK=["710","i-5","freeway","fwy","i-10","i-110","i-405","i-105","i-605","sr-91","101","i-210","interstate"]
    mp=f"{D}/la/src/flood_media_v2.csv"
    if os.path.exists(mp):
        Tm=Transformer.from_crs("EPSG:4326",SRC,always_xy=True)
        for m in csv.DictReader(open(mp)):
            if not m["region"].startswith("LA Co.") or not m["lat"] or m["location_confidence"] not in W8: continue
            cf=m["location_confidence"]; unc=float(m["location_uncertainty_m"] or 500); rad=min(unc,800.0) if cf!="low" else min(unc,3000.0)
            X,Y=Tm.transform(float(m["lon"]),float(m["lat"])); ci=int((tr.f-Y)/dx); cj=int((X-tr.c)/dx); Rr=int(rad/dx)+1
            a0,a1,b0,b1=max(ci-Rr,0),min(ci+Rr+1,ny),max(cj-Rr,0),min(cj+Rr+1,nx)
            if a0>=a1 or b0>=b1 or not(0<=ci<ny and 0<=cj<nx): mskip.append(m['report_id']); continue
            yy,xx=np.mgrid[a0:a1,b0:b1]; cm=((yy-ci)**2+(xx-cj)**2)<=(rad/dx)**2
            txt=(m["location_text"]+" "+m["text"]).lower(); onfw=any(k in txt for k in FWK)
            sel=cm&fw[a0:a1,b0:b1] if onfw and (cm&fw[a0:a1,b0:b1]).any() else cm&urban[a0:a1,b0:b1]&~chm[a0:a1,b0:b1]&~ocean[a0:a1,b0:b1]
            if not sel.any(): mskip.append(m['report_id']); continue
            tt=tmin_of(m["time_utc"])+30 if m["time_utc"] else 26*60
            tt_=t10[a0:a1,b0:b1][sel]; hh=hmax[a0:a1,b0:b1][sel]; wet=np.nan_to_num(tt_,nan=1e9)<=tt
            frac=float(wet.mean()); anyw=bool(wet.any())
            hit=anyw if cf=="high" else frac>=0.01
            mrows.append(dict(run=rn,report_id=m["report_id"],lat=float(m["lat"]),lon=float(m["lon"]),conf=cf,weight=W8[cf],area=place(float(m["lat"]),float(m["lon"])),loc=m["location_text"][:160],url=m["url"],time_pst=m["time_pst"],timed=bool(m["time_utc"]),
                radius_m=round(rad),freeway=bool(onfw),wet_frac_10cm_by_t30=round(frac,4),max_depth_in_radius_m=round(float(hh.max()),2),depth_bin_obs=m["depth_bin"],hit=bool(hit)))
    fl=(hmax>=0.30)&urban&~chm&~ocean; T=500; tny,tnx=ny//T+1,nx//T+1
    ti,tj=np.nonzero(fl); cnt=np.bincount((ti//T)*tnx+tj//T,minlength=tny*tnx)*1e-4
    inv=Transformer.from_crs(SRC,"EPSG:4326",always_xy=True); Tr=Transformer.from_crs("EPSG:4326",SRC,always_xy=True)
    rep_t=set()
    for p in M["points"]:
        X,Y=Tr.transform(p["lon"],p["lat"]); rep_t.add(int((tr.f-Y)/dx)//T*tnx+int((X-tr.c)/dx)//T)
    for r in mrows:
        X,Y=Tr.transform(r['lon'],r['lat']); rep_t.add(int((tr.f-Y)/dx)//T*tnx+int((X-tr.c)/dx)//T)
    tiles=[]
    for t_ in np.nonzero(cnt>=0.05)[0]:
        i,j=divmod(int(t_),tnx); X=tr.c+(j*T+T/2)*dx; Y=tr.f-(i*T+T/2)*dx; lo,la=inv.transform(X,Y)
        tiles.append(dict(tile=int(t_),area=place(la,lo),lat=round(la,4),lon=round(lo,4),flooded_km2_ge30cm=round(float(cnt[t_]),3),has_report=t_ in rep_t,false_alarm=t_ not in rep_t))
    by={}
    for r in rows: b=by.setdefault(r["area"],dict(area=r["area"],hits=0,misses=0,false_alarm_tiles=0,flooded_km2_ge30cm=0.0)); b["hits" if r["hit"] else "misses"]+=1
    for t_ in tiles:
        b=by.setdefault(t_["area"],dict(area=t_["area"],hits=0,misses=0,false_alarm_tiles=0,flooded_km2_ge30cm=0.0)); b["flooded_km2_ge30cm"]=round(b["flooded_km2_ge30cm"]+t_["flooded_km2_ge30cm"],3); b["false_alarm_tiles"]+=int(t_["false_alarm"])
    for r in mrows:
        b=by.setdefault(r["area"],dict(area=r["area"],hits=0,misses=0,false_alarm_tiles=0,flooded_km2_ge30cm=0.0)); b["media_w_hits"]=round(b.get("media_w_hits",0)+r["weight"]*r["hit"],2); b["media_w_total"]=round(b.get("media_w_total",0)+r["weight"],2); b["media_n"]=b.get("media_n",0)+1
    mw=dict(n=len(mrows),skipped_outside_domain_or_no_cells=len(mskip),skipped_ids=mskip,by_conf={c:dict(n=sum(r["conf"]==c for r in mrows),hits=sum(r["hit"] for r in mrows if r["conf"]==c)) for c in W8},
        weighted_hit_rate=round(sum(r["weight"]*r["hit"] for r in mrows)/max(sum(r["weight"] for r in mrows),1e-9),3),
        rule="high: any cell >=0.10 m within min(uncertainty,800 m) by post time+30 min; med: >=1% of cells within min(unc,800 m); low (area-level): >=1% of cells within min(unc,3 km). Freeway cells if the text names a freeway, else urban non-channel cells. Weights high 1.0, med 0.6, low 0.3. Untimed rows use the whole event. Only LA Co. rows with coordinates (outside-county and unplaced rows excluded).")
    sc=dict(run=rn,criteria="(media and reports both count as 'observed' for false-alarm tiles) hit = >=0.10 m within report radius (freeway cells if freeway report) by report time+30 min; false alarm = 5 km tile with >=0.05 km2 of urban non-channel cells >=0.30 m and no report in the tile. Reports are a biased sample (where people film), so false alarms are an upper bound.",
        hits=sum(r["hit"] for r in rows),misses=sum(not r["hit"] for r in rows),false_alarm_tiles=sum(t_["false_alarm"] for t_ in tiles),flooded_tiles=len(tiles),media=mrows,media_weighted=mw,by_area=sorted(by.values(),key=lambda b:-(b["hits"]+b["misses"]+b["false_alarm_tiles"])),points=rows,tiles=tiles)
    json.dump(sc,open(f"{R}/{rn}_scorecard.json","w"),indent=1); json.dump(sc,open(f"{VD}/la/{rn}_scorecard.json","w"))
    with open(f"{R}/{rn}_scorecard_points.csv","w",newline="") as f: w_=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w_.writeheader(); w_.writerows(rows)
    if mrows:
        with open(f"{R}/{rn}_scorecard_media.csv","w",newline="") as f: w_=csv.DictWriter(f,fieldnames=list(mrows[0].keys())); w_.writeheader(); w_.writerows(mrows)
    with open(f"{R}/{rn}_scorecard_by_area.csv","w",newline="") as f: w_=csv.DictWriter(f,fieldnames=["area","hits","misses","false_alarm_tiles","flooded_km2_ge30cm","media_n","media_w_hits","media_w_total"]); w_.writeheader(); w_.writerows(sc["by_area"])
    # static map
    fig,ax=plt.subplots(figsize=(11,8),dpi=110); z4=np.load(f"{I}/z.npy",mmap_mode="r")[::8,::8].astype(np.float32); ax.imshow(np.where(ocean[::8,::8],np.nan,z4),cmap="Greys",vmin=-50,vmax=900,extent=[tr.c,tr.c+nx*dx,tr.f-ny*dx,tr.f])
    h8=np.where(chm|ocean,np.nan,hmax)[:ny//8*8,:nx//8*8].reshape(ny//8,8,nx//8,8).max(axis=(1,3)); h8[h8<0.1]=np.nan
    im_=ax.imshow(h8,cmap=DEP,norm=colors.LogNorm(0.1,2.0),extent=[tr.c,tr.c+nx//8*8*dx,tr.f-ny//8*8*dx,tr.f]); plt.colorbar(im_,ax=ax,shrink=0.6,label="max depth (m), overland")
    for r in rows:
        p=[q for q in M["points"] if q["id"]==r["report_id"]][0]; X,Y=Tr.transform(p["lon"],p["lat"]); ax.plot(X,Y,"o",ms=5,mfc="lime" if r["hit"] else "red",mec="k")
    for t_ in tiles:
        if t_["false_alarm"]: X,Y=Tr.transform(t_["lon"],t_["lat"]); ax.plot(X,Y,"s",ms=6,mfc="none",mec="orange")
    ax.set_title(f"{rn}: LA-wide 10 m max depth (channels masked). green hit, red miss, orange box = flooded tile w/o report\nDec 1 4 AM – Dec 2 6 AM PST, MRMS, catch-basin inlets {'with' if RJ['args']['backwater'] else 'without'} outfall backwater, pumps 50%",fontsize=8)
    fig.tight_layout(); fig.savefig(f"{R}/maps/{rn}_maxdepth.png"); plt.close(fig)
    DI["runs"][rn]={"max":{"url":f"data/la/{rn}_max.png","bounds":bd},"frames":{"urls":furls,"bounds":fbd,"times":[iso(15*i) for i in range(len(furls))]},"velocity":vel,
        "reaches":{"geometry":"data/la/reaches.geojson","series":f"data/la/{rn}_reaches.json"},"accumulators":f"data/la/{rn}_accumulators.json","outfalls":{"points":f"data/la/{rn}_outfalls.geojson","series":f"data/la/{rn}_outfall_series.json","stats":nst},
        "blocking":{"url":f"data/la/{rn}_blocking.png","bounds":bdb,"units":"hours with backwater factor f<0.5"},"gauges":f"data/la/{rn}_gauges.json","scorecard":f"data/la/{rn}_scorecard.json",
        "args":RJ["args"],"wall_s":RJ["wall_s"],"mass":{k:RJ[k] for k in RJ if k.startswith("vol") or k.startswith("mass")},"steps":RJ["steps"],"summary":dict(hits=sc["hits"],misses=sc["misses"],media_weighted=mw,false_alarm_tiles=sc["false_alarm_tiles"],outfalls=nst)}
    json.dump(dict(run=rn,outfalls=nst,mass=DI["runs"][rn]["mass"],gauges=[{k:v for k,v in g.items() if not isinstance(v,list)} for g in gres],top_accumulators=[{k:a[k] for k in ["kind","name","peak_vol_m3","peak_time_pst"]} for a in top[:40]],
        top_reaches=sorted(reach_stats,key=lambda r:-r["bankfull_ratio"])[:40]),open(f"{R}/{rn}_summary.json","w"),indent=1)
    print("post_la",rn,"hits",sc["hits"],"/",len(rows),"FA tiles",sc["false_alarm_tiles"],"media weighted hit rate",mw["weighted_hit_rate"],"n",mw["n"],flush=True)
for rd in sorted(glob.glob(f"{D}/runs/la_*")):
    if os.path.exists(f"{rd}/run.json") and (not sys.argv[1:] or os.path.basename(rd) in sys.argv[1:]): runpost(rd)
# backwater on/off comparison
a_,b_=f"{D}/runs/la_t2_p50_mrms_bw",f"{D}/runs/la_t2_p50_mrms_nobw"
if os.path.exists(f"{a_}/run.json") and os.path.exists(f"{b_}/run.json"):
    ha=np.load(f"{a_}/hmax.npy").astype(np.float32); hb=np.load(f"{b_}/hmax.npy").astype(np.float32); dd=np.where(chm|ocean,np.nan,ha-hb)
    with rasterio.open(f"{R}/geotiff/la_backwater_minus_nobackwater_maxdepth_m.tif","w",driver="GTiff",height=ny,width=nx,count=1,dtype="float32",crs=SRC,transform=tr,nodata=-9999,compress="deflate",tiled=True,predictor=3) as f: f.write(np.nan_to_num(dd,nan=-9999),1)
    m=urban&~chm&~ocean; sa=json.load(open(f"{R}/la_t2_p50_mrms_bw_scorecard.json")); sb=json.load(open(f"{R}/la_t2_p50_mrms_nobw_scorecard.json"))
    cmp=dict(flooded_km2_ge30cm_bw=round(float(((ha>=0.3)&m).sum())*1e-4,2),flooded_km2_ge30cm_nobw=round(float(((hb>=0.3)&m).sum())*1e-4,2),cells_deeper_10cm_with_bw_km2=round(float(((dd>=0.1)&m).sum())*1e-4,2),
        hits_bw=sa["hits"],hits_nobw=sb["hits"],fa_bw=sa["false_alarm_tiles"],fa_nobw=sb["false_alarm_tiles"],
        report_changes=[dict(report_id=x["report_id"],area=x["area"],loc=x["loc"][:80],bw=x["sim_max_depth_by_report_m"],nobw=y["sim_max_depth_by_report_m"]) for x,y in zip(sa["points"],sb["points"]) if abs(x["sim_max_depth_by_report_m"]-y["sim_max_depth_by_report_m"])>=0.02])
    json.dump(cmp,open(f"{R}/la_backwater_comparison.json","w"),indent=1); DI["backwater_comparison"]=cmp
    k=4; dp=dd[:ny//k*k,:nx//k*k].reshape(ny//k,k,nx//k,k); dp=np.nanmax(dp,axis=(1,3)); dp[~(dp>=0.05)]=np.nan
    w,bd=warp(dp,tr*Affine.scale(k),"h4"); png(rgba(w,BLK,0.05,1.0,0.05,log=True),f"{VD}/la/backwater_diff.png"); DI["backwater_diff"]={"url":"data/la/backwater_diff.png","bounds":bd,"units":"m deeper with backwater"}
    print("backwater comparison",json.dumps({k:v for k,v in cmp.items() if k!="report_changes"}),flush=True)
json.dump(index,open(f"{VD}/index.json","w")); print("POST_LA_DONE",flush=True)
