# Runs INSIDE local/flood-hindcast-post. Post-processes every finished run in /data/runs:
# GeoTIFFs, static PNG maps, GIF animation, validation scorecard, and viewer overlays (EPSG:4326 PNGs).
import os, sys, json, glob, math, datetime as dtm
import numpy as np, rasterio
from rasterio.transform import Affine
from rasterio.warp import reproject, Resampling, calculate_default_transform, transform_bounds
from pyproj import Transformer
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib import colors
from PIL import Image, ImageDraw
import imageio.v2 as imageio
D=os.environ.get("DATA","/data"); VW=f"{D}/viewer"; VD=f"{VW}/data"; RES=f"{D}/results"
for p in [VD,f"{RES}/geotiff",f"{RES}/maps",f"{RES}/anim"]: os.makedirs(p,exist_ok=True)
SRC="EPSG:26911"; T0=dtm.datetime(2026,12,1,12,0,tzinfo=dtm.timezone.utc)
toll=Transformer.from_crs(SRC,"EPSG:4326",always_xy=True)
def iso(tmin): return (T0+dtm.timedelta(minutes=float(tmin))).strftime("%Y-%m-%dT%H:%MZ")
def pst(tmin): return (T0+dtm.timedelta(minutes=float(tmin))-dtm.timedelta(hours=8)).strftime("%b %-d %-I:%M %p PST")
def tmin_of(s): return (dtm.datetime.fromisoformat(s.replace("Z","+00:00"))-T0).total_seconds()/60
# depth colormap 0.05..2 m
DEP=colors.LinearSegmentedColormap.from_list("dep",["#c6f0ff","#4fb3ff","#1f5fd6","#3a1fa8","#8a0a8a","#ff2a6d"])
RAIN=colors.LinearSegmentedColormap.from_list("rain",["#bfefff","#3ad13a","#ffe600","#ff8c00","#e00000","#c000c0"])
def rgba(arr,cmap,vmin,vmax,thr,log=False):
    a=np.nan_to_num(arr.astype(np.float32),nan=-1)
    x=np.clip((np.log(np.maximum(a,1e-6))-math.log(vmin))/(math.log(vmax)-math.log(vmin)) if log else (a-vmin)/(vmax-vmin),0,1)
    im=(cmap(x)*255).astype(np.uint8); im[...,3]=np.where(a>=thr,230,0); return im
_wcache={}
def warp(arr,tr,key,fac=1,resamp=Resampling.nearest):
    ny,nx=arr.shape
    if key not in _wcache:
        b=rasterio.transform.array_bounds(ny,nx,tr)
        dtr,w,h=calculate_default_transform(SRC,"EPSG:4326",nx,ny,*b,dst_width=max(1,nx//fac),dst_height=max(1,ny//fac))
        _wcache[key]=(dtr,w,h)
    dtr,w,h=_wcache[key]; out=np.full((h,w),np.nan,np.float32)
    reproject(arr.astype(np.float32),out,src_transform=tr,src_crs=SRC,dst_transform=dtr,dst_crs="EPSG:4326",resampling=resamp,src_nodata=np.nan,dst_nodata=np.nan)
    W,N=dtr.c,dtr.f; E,S=W+dtr.a*w,N+dtr.e*h
    return out,[[S,W],[N,E]]
def savepng(im,path): Image.fromarray(im,"RGBA").save(path,optimize=True)
def hillshade(z,dx,zf=3.0,az=315,alt=45):
    gy,gx=np.gradient(np.nan_to_num(z,nan=np.nanmean(z))*zf,dx)
    sl=np.arctan(np.hypot(gx,gy)); asp=np.arctan2(-gx,gy); a=math.radians(360-az+90); e=math.radians(alt)
    hs=np.sin(e)*np.cos(sl)+np.cos(e)*np.sin(sl)*np.cos(a-asp); return np.clip(hs,0,1)
index=json.load(open(f"{VD}/index.json")) if os.path.exists(f"{VD}/index.json") else {"domains":{}}
rundirs=sorted(d for d in glob.glob(f"{D}/runs/*_*") if os.path.exists(f"{d}/run.json") and not os.path.basename(d).startswith("_"))
only=sys.argv[1:]  # optional domain filter
score_rows=[]; named=[]
for dom in ["bell","nlb"]:
    if (only and dom not in only) or not os.path.exists(f"{D}/inputs/{dom}_meta.json"): continue
    M=json.load(open(f"{D}/inputs/{dom}_meta.json")); I=np.load(f"{D}/inputs/{dom}.npz")
    z=(np.cumsum(I["zq_delta"].astype(np.int32),axis=1).astype(np.uint16)/200.0+float(I["zmin"])).astype(np.float32) if "zq_delta" in I.files else I["z"].astype(np.float32)
    nod=I["nodata"].astype(bool) if "nodata" in I.files else np.zeros_like(z,bool); z[nod]=np.nan
    fw=I["fw"].astype(bool); ch=I["ch"].astype(bool); dx=M["dx"]
    tr=Affine(*M["transform"]); tr4=tr*Affine.scale(4); tr8=tr*Affine.scale(8)
    DI=index["domains"].setdefault(dom,{"runs":{}}); DI["name"]={"bell":"Bell (I-710 Firestone/Gage/Atlantic)","nlb":"North Long Beach (I-710 Long Beach Blvd–Artesia/91, Willow–PCH)"}[dom]
    # ---- static layers: hillshade, contours, freeway mask, rain
    if "contours" not in DI or "rain_mrms" not in DI:
        z4=z[::2,::2]; hs=hillshade(z4,dx*2); hs[np.isnan(z4)]=np.nan
        w,bd=warp(hs,tr*Affine.scale(2),f"{dom}_hs",1,Resampling.bilinear)
        im=np.zeros(w.shape+(4,),np.uint8); g=np.nan_to_num(w*255).astype(np.uint8); im[...,0]=im[...,1]=im[...,2]=g; im[...,3]=np.where(np.isnan(w),0,255)
        savepng(im,f"{VD}/{dom}_hillshade.png"); DI["hillshade"]={"url":f"data/{dom}_hillshade.png","bounds":bd}
        zc=z[::4,::4]; lv=np.arange(math.floor(np.nanmin(zc)),math.ceil(np.nanmax(zc))+1,1.0)
        fig=plt.figure(); cs=plt.contour(np.nan_to_num(zc,nan=-999),levels=lv); feats=[]
        for L,segs in zip(cs.levels,cs.allsegs):
            for s in segs:
                if len(s)<6: continue
                s=s[::2] if len(s)>40 else s
                X=tr4.c+tr4.a*(s[:,0]+0.5); Y=tr4.f+tr4.e*(s[:,1]+0.5); lo,la=toll.transform(X,Y)
                feats.append({"type":"Feature","properties":{"elev_m":float(L),"index":int(L)%5==0},"geometry":{"type":"LineString","coordinates":[[round(a,6),round(b,6)] for a,b in zip(lo,la)]}})
        plt.close(fig); json.dump({"type":"FeatureCollection","features":feats},open(f"{VD}/{dom}_contours.geojson","w"),separators=(",",":"))
        DI["contours"]={"url":f"data/{dom}_contours.geojson","interval_m":1,"n":len(feats)}
        # rain overlays (what the solver actually used, runoff-coefficient not applied) at 16 m
        for key,lab in [("rain","mrms"),("hrrr","hrrr")]:
            if key not in I.files: continue
            R=I[key]; ri=I["rii"][::8]; rj=I["rjj"][::8]; urls=[]; os.makedirs(f"{VD}/{dom}_rain_{lab}",exist_ok=True)
            for k in range(R.shape[0]):
                g=R[k][ri[:,None],rj[None,:]].astype(np.float32); w,bd=warp(g,tr8,f"{dom}_r8",1)
                savepng(rgba(w,RAIN,0.5,50,0.5),f"{VD}/{dom}_rain_{lab}/{k:03d}.png"); urls.append(f"data/{dom}_rain_{lab}/{k:03d}.png")
            DI[f"rain_{lab}"]={"urls":urls,"bounds":bd,"times":[iso(15*k) for k in range(R.shape[0])],"max_mmph":float(R.max())}
    json.dump(index,open(f"{VD}/index.json","w"))
    hs8=hillshade(z[::8,::8],dx*8)  # for maps/anim
    pts=M["points"]
    for rd in [r for r in rundirs if os.path.basename(r).startswith(dom+"_")]:
        rn=os.path.basename(rd); RJ=json.load(open(f"{rd}/run.json"))
        hmax=np.load(f"{rd}/hmax.npy"); t10=np.load(f"{rd}/tfirst10_min.npy"); S=np.load(f"{rd}/point_series.npy"); npt=len(pts)
        # GeoTIFFs (UTM 11N, 2 m)
        for nm,arr in [("maxdepth_m",hmax),("tfirst10cm_min",t10)]:
            a=arr.astype(np.float32).copy(); a[nod]=-9999; a[np.isnan(a)]=-9999
            with rasterio.open(f"{RES}/geotiff/{rn}_{nm}.tif","w",driver="GTiff",height=a.shape[0],width=a.shape[1],count=1,dtype="float32",crs=SRC,transform=tr,nodata=-9999,compress="deflate",tiled=True,predictor=3) as f: f.write(a,1)
        # validation
        rows=[]
        tend=S[-1,0]
        for k,p in enumerate(pts):
            tr_=tmin_of(p["time_utc"]); dep=S[:,1+k]; wet=S[:,1+npt+k]
            win=S[:,0]<=tr_+30; mx=float(dep[win].max()) if win.any() else float("nan")
            exc=np.nonzero(dep>=0.10)[0]; tf=float(S[exc[0],0]) if len(exc) else None
            at=float(np.interp(min(tr_,tend),S[:,0],dep))
            rows.append(dict(run=rn,domain=dom,report_id=p["id"],kind=p["kind"],conf=p["conf"],loc=p["loc"],url=p["url"],report_time_pst=pst(tr_),report_time_utc=p["time_utc"],
                after_sim_end=bool(tr_>tend),radius_m=p["radius_m"],freeway=p["freeway"],sim_max_depth_by_report_m=round(mx,3),sim_depth_at_report_m=round(at,3),
                sim_first10cm_pst=pst(tf) if tf is not None else None,lead_min=round(tr_-tf,1) if tf is not None else None,hit=bool(mx>=0.10)))
        score_rows+=rows
        # named events
        ev=[]
        def nev(label,t_utc,pred):
            ks=[k for k,p in enumerate(pts) if pred(p)]
            if not ks: return
            k=ks[0]; tr_=tmin_of(t_utc); dep=S[:,1+k]; at=float(np.interp(tr_,S[:,0],dep)); exc=np.nonzero(dep>=0.10)[0]
            tf=float(S[exc[0],0]) if len(exc) else None
            ev.append(dict(run=rn,event=label,event_time_pst=pst(tr_),point=pts[k]["loc"],sim_depth_at_event_m=round(at,3),sim_wetfrac_at_event=round(float(np.interp(tr_,S[:,0],S[:,1+npt+k])),3),
                sim_first10cm_pst=pst(tf) if tf is not None else None,lead_min=round(tr_-tf,1) if tf is not None else None,hit=bool(at>=0.10)))
        if dom=="bell": nev("NWS LSR car stuck I-710 near Gage Ave (01:12Z)","2026-12-02T01:12:00Z",lambda p:p["time_utc"].startswith("2026-12-02T01:12"))
        if dom=="bell" and not ev: nev("NWS LSR car stuck I-710 near Gage Ave (01:12Z)","2026-12-02T01:12:00Z",lambda p:"Gage" in p["loc"])
        if dom=="nlb": nev("CHP all-lanes closure I-710 at Long Beach Blvd (FOX11, 06:52Z)","2026-12-02T06:52:00Z",lambda p:"Long Beach Blvd" in p["loc"])
        named+=ev
        # viewer overlays: max depth (2 m, nlb at 4 m) and 15-min frames (8 m)
        fac=1 if dom=="bell" else 2
        w,bd=warp(np.where(nod,np.nan,hmax),tr,f"{dom}_h{fac}",fac,Resampling.max if fac>1 else Resampling.nearest)
        savepng(rgba(w,DEP,0.05,2.0,0.05,log=True),f"{VD}/{rn}_max.png")
        Fr=np.load(f"{rd}/frames_8m_15min.npz")["frames"].astype(np.float32); os.makedirs(f"{VD}/{rn}_frames",exist_ok=True); furls=[]
        for k in range(Fr.shape[0]):
            fw_,fbd=warp(Fr[k],tr4,f"{dom}_f4",2); savepng(rgba(fw_,DEP,0.05,2.0,0.05,log=True),f"{VD}/{rn}_frames/{k:03d}.png"); furls.append(f"data/{rn}_frames/{k:03d}.png")
        DI["runs"][rn]={"max":{"url":f"data/{rn}_max.png","bounds":bd},"frames":{"urls":furls,"bounds":fbd,"times":[iso(15*k) for k in range(Fr.shape[0])]},
            "args":RJ["args"],"wall_s":RJ["wall_s"],"mass":{k:RJ[k] for k in RJ if k.startswith("vol") or k.startswith("mass")},"steps":RJ["steps"],
            "max_depth_m":float(np.nanmax(hmax)),"area_ge10cm_ha":float((hmax>=0.10).sum()*dx*dx/1e4),"freeway_area_ge10cm_ha":float(((hmax>=0.10)&fw).sum()*dx*dx/1e4),
            "score":rows,"named":ev}
        # static PNG map
        fig,ax=plt.subplots(figsize=(8,8*min(2.6,hmax.shape[0]/hmax.shape[1])),dpi=130)
        ext=[tr.c,tr.c+tr.a*hmax.shape[1],tr.f+tr.e*hmax.shape[0],tr.f]
        ax.imshow(hs8,cmap="gray",extent=ext,vmin=0,vmax=1)
        hm=np.ma.masked_less(hmax[::2,::2],0.05)
        im=ax.imshow(hm,cmap=DEP,norm=colors.LogNorm(0.05,2.0),extent=ext,alpha=0.9,interpolation="nearest")
        ax.contour(np.flipud(fw[::4,::4]).astype(float) if False else fw[::4,::4].astype(float),levels=[0.5],colors="k",linewidths=0.4,extent=[ext[0],ext[1],ext[3],ext[2]],origin="upper")
        for r_ in rows:
            p=[q for q in pts if q["id"]==r_["report_id"]][0]; X=tr.c+tr.a*(p["j"]+.5); Y=tr.f+tr.e*(p["i"]+.5)
            ax.plot(X,Y,"o",ms=8,mfc="lime" if r_["hit"] else "red",mec="k"); ax.add_patch(plt.Circle((X,Y),p["radius_m"],fill=False,ec="k",lw=0.5,ls="--"))
        cb=plt.colorbar(im,ax=ax,shrink=0.6); cb.set_label("max depth (m)")
        a=RJ["args"]; ax.set_title(f"{dom.upper()} max depth, drains tier {a['tier']}, pumps {int(a['pump']*100)}%, rain {a['rain'].upper()}\nDec 1 4 AM – Dec 2 6 AM PST; green=hit, red=miss (≥0.10 m within radius by report+30 min)",fontsize=8)
        ax.set_xlabel("UTM 11N E (m)",fontsize=7); ax.tick_params(labelsize=6); fig.tight_layout(); fig.savefig(f"{RES}/maps/{rn}_maxdepth.png"); plt.close(fig)
        # GIF animation (8 m frames over hillshade)
        if a["tier"]==2 and abs(a["pump"]-0.5)<1e-6:
            base=(np.nan_to_num(hs8,nan=0.5)*200+30).astype(np.uint8); hh,ww=base.shape; out=[]
            for k in range(0,Fr.shape[0]):
                f=Fr[k][::2,::2][:hh,:ww]; c=rgba(f,DEP,0.05,2.0,0.05,log=True)[:hh,:ww]; al=c[...,3:4]/255.0
                img=(base[...,None]*(1-al)+c[...,:3]*al).astype(np.uint8)
                pil=Image.fromarray(img); ImageDraw.Draw(pil).text((4,4),pst(15*k),fill=(255,255,0)); out.append(np.asarray(pil))
            imageio.mimsave(f"{RES}/anim/{rn}_depth.gif",out,duration=0.12,loop=0)
        print("post",rn,"hits",sum(r["hit"] for r in rows),"/",len(rows),flush=True)
json.dump(index,open(f"{VD}/index.json","w"))
import csv
old=[]
if os.path.exists(f"{RES}/scorecard.json"):
    o=json.load(open(f"{RES}/scorecard.json")); done={r["run"] for r in score_rows}
    old=[r for r in o["points"] if r["run"] not in done]; oldn=[r for r in o["named"] if r["run"] not in done]
else: oldn=[]
allr=old+score_rows; alln=oldn+named
json.dump({"points":allr,"named":alln},open(f"{RES}/scorecard.json","w"),indent=1)
json.dump({"points":allr,"named":alln},open(f"{VD}/scorecard.json","w"))
for nm,rr in [("scorecard_points.csv",allr),("scorecard_named_events.csv",alln)]:
    if rr:
        with open(f"{RES}/{nm}","w",newline="") as f: w=csv.DictWriter(f,fieldnames=list(rr[0].keys())); w.writeheader(); w.writerows(rr)
print("POST_DONE",len(allr),len(alln))
