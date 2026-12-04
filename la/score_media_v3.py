"""Score flood_media_v3.csv against LA runs. Standalone; reuses the hit rules of la/post_la.py (media scorecard). Run in local/flood-hindcast-la:20261202 with -v ~/flood-hindcast:/data."""
import os, sys, json, csv, math, datetime as dtm
import numpy as np
from rasterio.transform import Affine
from pyproj import Transformer
D="/data"; I=f"{D}/la/inputs"; OUT=f"{D}/results/la/v3"; os.makedirs(OUT,exist_ok=True)
MEDIA=sys.argv[1] if len(sys.argv)>1 else f"{D}/la/src/flood_media_v3.csv"
RUNS=sys.argv[2].split(",") if len(sys.argv)>2 else ["la_t2_p0_mrms_bw","la_t2_p50_mrms_bw","la_t2_p50_mrms_nobw"]
SRC="EPSG:26911"; T0=dtm.datetime(2026,12,1,12,0,tzinfo=dtm.timezone.utc)
def tmin_of(s): return (dtm.datetime.fromisoformat(s.replace("Z","+00:00"))-T0).total_seconds()/60
M=json.load(open(f"{I}/meta.json")); ny,nx,dx=M["ny"],M["nx"],M["dx"]; tr=Affine(*M["transform"])
mk=np.load(f"{I}/masks.npy"); chm=(mk&1)>0; fw=(mk&2)>0; ocean=(mk&4)>0; urban=(mk&8)>0; del mk
PL=[("Long Beach",33.77,-118.19),("North Long Beach",33.87,-118.19),("Compton",33.896,-118.22),("Lynwood",33.93,-118.21),("South Gate",33.955,-118.21),("Bell",33.977,-118.187),("Bell Gardens",33.965,-118.151),("Commerce",34.0,-118.155),("Downey",33.94,-118.13),
 ("Paramount",33.889,-118.16),("Carson",33.83,-118.28),("Wilmington",33.78,-118.26),("San Pedro",33.736,-118.29),("Torrance",33.835,-118.34),("Gardena",33.888,-118.31),("Inglewood",33.96,-118.35),("Hawthorne",33.916,-118.35),("LAX/Westchester",33.95,-118.4),
 ("Culver City",34.02,-118.396),("Santa Monica",34.02,-118.49),("West LA",34.045,-118.44),("Hollywood",34.098,-118.33),("Downtown LA",34.05,-118.25),("Boyle Heights",34.034,-118.205),("East LA",34.024,-118.172),("South LA",33.99,-118.29),("Watts",33.94,-118.243),
 ("Glendale",34.142,-118.255),("Burbank",34.18,-118.31),("Pasadena",34.148,-118.144),("Alhambra",34.095,-118.127),("El Monte",34.069,-118.028),("Pico Rivera",33.983,-118.096),("Whittier",33.979,-118.033),("Norwalk",33.902,-118.081),("Cerritos",33.858,-118.065),
 ("Lakewood",33.853,-118.134),("Bellflower",33.882,-118.117),("Van Nuys",34.186,-118.449),("North Hollywood",34.172,-118.379),("Sherman Oaks",34.151,-118.449),("Encino",34.159,-118.501),("Reseda",34.201,-118.536),("Northridge",34.228,-118.536),("Canoga Park",34.201,-118.597),
 ("Sun Valley",34.217,-118.37),("Pacoima",34.262,-118.427),("Sylmar",34.307,-118.449),("Sunland-Tujunga",34.256,-118.31),("Arcadia",34.14,-118.035),("Monrovia",34.148,-117.999),("Azusa",34.134,-117.907),("Baldwin Park",34.085,-117.961),("West Covina",34.068,-117.939),
 ("Pomona",34.055,-117.75),("Diamond Bar",34.029,-117.81),("La Puente",34.02,-117.95),("Hacienda Heights",33.993,-117.969),("La Mirada",33.917,-118.012),("Montebello",34.009,-118.105),("Huntington Park",33.982,-118.225),("Vernon",34.004,-118.23),("Malibu",34.035,-118.69)]
PLa=np.array([[p[1],p[2]] for p in PL])
def place(lat,lon): d=(PLa[:,0]-lat)**2+((PLa[:,1]-lon)*0.83)**2; return PL[int(np.argmin(d))][0]
FWK=["710","i-5","freeway","fwy","i-10","i-110","i-405","i-105","i-605","sr-91","101","i-210","interstate"]
W8={"high":1.0,"med":0.6,"low":0.3}
Tm=Transformer.from_crs("EPSG:4326",SRC,always_xy=True)
items=[]; skipped=[]
for m in csv.DictReader(open(MEDIA)):
    if not m["region"].startswith("LA Co.") or not m["lat"] or m["location_confidence"] not in W8: continue
    cf=m["location_confidence"]; unc=float(m["location_uncertainty_m"] or 500); rad=min(unc,800.0) if cf!="low" else min(unc,3000.0)
    if (m.get("evidence") or "")=="channel": rad=max(rad,600.0)
    X,Y=Tm.transform(float(m["lon"]),float(m["lat"])); ci=int((tr.f-Y)/dx); cj=int((X-tr.c)/dx); Rr=int(rad/dx)+1
    if not(0<=ci<ny and 0<=cj<nx): skipped.append((m["report_id"],"outside_domain")); continue
    a0,a1,b0,b1=max(ci-Rr,0),min(ci+Rr+1,ny),max(cj-Rr,0),min(cj+Rr+1,nx)
    yy,xx=np.mgrid[a0:a1,b0:b1]; cm=((yy-ci)**2+(xx-cj)**2)<=(rad/dx)**2
    txt=(m["location_text"]+" "+m["text"]).lower(); onfw=any(k in txt for k in FWK)
    ev=m.get("evidence","") or ""
    if ev in("channel","basin"): sel=cm&(chm[a0:a1,b0:b1] if ev=="channel" else urban[a0:a1,b0:b1]&~ocean[a0:a1,b0:b1])
    else: sel=cm&fw[a0:a1,b0:b1] if onfw and (cm&fw[a0:a1,b0:b1]).any() else cm&urban[a0:a1,b0:b1]&~chm[a0:a1,b0:b1]&~ocean[a0:a1,b0:b1]
    if not sel.any(): skipped.append((m["report_id"],"no_cells")); continue
    items.append(dict(m=m,cf=cf,rad=rad,ci=ci,cj=cj,a0=a0,a1=a1,b0=b0,b1=b1,sel=sel,onfw=onfw,ev=ev or "flood",timed=bool(m["time_utc"]),tt=(tmin_of(m["time_utc"])+30 if m["time_utc"] else 26*60),
        tr_=(tmin_of(m["time_utc"]) if m["time_utc"] else None)))
print("items",len(items),"skipped",skipped,flush=True)
def fnum(x): return float(x) if x not in ("",None) else None
allrows={}
for rn in RUNS:
    rd=f"{D}/runs/{rn}"; hmax=np.load(f"{rd}/hmax.npy",mmap_mode="r"); t10=np.load(f"{rd}/tfirst10_min.npy",mmap_mode="r")
    Dp=np.load(f"{rd}/depth_100m_15min.npz")["depth"]  # (105,710,914) 15-min frames, frame i at i*15 min
    nf=Dp.shape[0]; rows=[]
    for it in items:
        m=it["m"]; a0,a1,b0,b1,sel=it["a0"],it["a1"],it["b0"],it["b1"],it["sel"]
        tt_=np.asarray(t10[a0:a1,b0:b1],dtype=np.float32)[sel]; hh=np.asarray(hmax[a0:a1,b0:b1],dtype=np.float32)[sel]
        wet=np.nan_to_num(tt_,nan=1e9)<=it["tt"]; frac=float(wet.mean()); anyw=bool(wet.any()); hit=anyw if it["cf"]=="high" else frac>=0.01
        wet_any=np.nan_to_num(tt_,nan=1e9)<1e8; frac_any=float(wet_any.mean()); hit_any=bool(wet_any.any()) if it["cf"]=="high" else frac_any>=0.01
        fin=tt_[np.isfinite(tt_)]; t1=float(fin.min()) if len(fin) else None
        # sim depth near report time on 100 m frames (max over radius cells, urban/channel selection as above at 100 m)
        r100=int(it["rad"]/100)+1; c0,c1=it["ci"]//10,it["cj"]//10
        y0,y1_,x0,x1_=max(c0-r100,0),min(c0+r100+1,Dp.shape[1]),max(c1-r100,0),min(c1+r100+1,Dp.shape[2])
        if it["timed"]:
            k0=min(max(int(math.floor((it["tr_"]-30)/15)),0),nf-1); k1=min(int(math.ceil((it["tr_"]+30)/15)),nf-1)
        else: k0,k1=0,nf-1
        win=np.asarray(Dp[k0:k1+1,y0:y1_,x0:x1_],dtype=np.float32)
        # restrict to cells whose 10 m selection overlaps: use 100 m cell max of mask on 10 m grid
        sel100=np.zeros(win.shape[1:],bool); ys,xs=np.nonzero(sel)
        for yy_,xx_ in zip((ys+a0)//10,(xs+b0)//10):
            if y0<=yy_<y1_ and x0<=xx_<x1_: sel100[yy_-y0,xx_-x0]=True
        if sel100.any():
            wv=win[:,sel100]; dpk=float(np.nanmax(wv)); kk=int(np.nanargmax(wv.max(axis=1))); dmed=float(np.nanmedian(wv[kk])); dpk_t=(k0+kk)*15
        else: dpk=dmed=float("nan"); dpk_t=None
        rows.append(dict(run=rn,report_id=m["report_id"],new_in_v3=int(m["new_in_v3"]),placed_in_v3=int(m["placed_in_v3"]),source=m["source"],evidence=it["ev"],conf=it["cf"],weight=W8[it["cf"]],area=place(float(m["lat"]),float(m["lon"])),
            lat=float(m["lat"]),lon=float(m["lon"]),radius_m=round(it["rad"]),freeway=int(it["onfw"]),timed=int(it["timed"]),time_utc=m["time_utc"],loc=m["location_text"][:120],
            obs_depth_lo_m=fnum(m.get("depth_lo_m")),obs_depth_hi_m=fnum(m.get("depth_hi_m")),wet_frac_10cm_by_t30=round(frac,4),hit=int(hit),hit_anytime=int(hit_any),first10cm_min_after_t0=None if t1 is None else round(t1,0),
            lead_min=None if (t1 is None or it["tr_"] is None) else round(it["tr_"]-t1,0),hmax_in_radius_m=round(float(hh.max()),3),hmax_p50_in_radius_m=round(float(np.median(hh)),3),sim_depth_win_max_m=round(dpk,3),sim_depth_win_p50_m=round(dmed,3),sim_peak_frame_min=dpk_t))
    allrows[rn]=rows; print(rn,"scored",len(rows),flush=True)
    with open(f"{OUT}/{rn}_media_v3.csv","w",newline="") as f: w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    del Dp
json.dump(dict(skipped=skipped),open(f"{OUT}/skipped.json","w"))
# ---------- false-alarm / deep-no-post at 1 km using all reports (v2+v3, any evidence) ----------
Tr=Transformer.from_crs("EPSG:4326",SRC,always_xy=True); inv=Transformer.from_crs(SRC,"EPSG:4326",always_xy=True)
pts=[]
for m in csv.DictReader(open(MEDIA)):
    if m["lat"] and m["region"].startswith("LA Co."):
        X,Y=Tr.transform(float(m["lon"]),float(m["lat"])); pts.append((X,Y,min(float(m["location_uncertainty_m"] or 500),800.0 if m["location_confidence"]!="low" else 1500.0)))
for p in M["points"]:
    X,Y=Tr.transform(p["lon"],p["lat"]); pts.append((X,Y,500.0))
T=100  # 1 km tiles
gaps={}
for rn in RUNS:
    hmax=np.load(f"{D}/runs/{rn}/hmax.npy",mmap_mode="r"); out=[]
    ovl=urban&~chm&~ocean
    tny,tnx=ny//T+1,nx//T+1
    cnt=np.zeros((tny,tnx),np.float32); mx=np.zeros((tny,tnx),np.float32)
    for r0 in range(0,ny,500):
        h=np.asarray(hmax[r0:r0+500],dtype=np.float32); mm=ovl[r0:r0+500]&(h>=0.5)
        ti,tj=np.nonzero(mm)
        np.add.at(cnt,((ti+r0)//T,tj//T),1e-4)
        hh=np.where(ovl[r0:r0+500],h,0)
        for i in range(0,hh.shape[0],T):
            blk=hh[i:i+T]; 
            for j in range(0,nx,T): 
                v=blk[:,j:j+T].max() if blk.shape[0] else 0
                ti_=(r0+i)//T; tj_=j//T; mx[ti_,tj_]=max(mx[ti_,tj_],v)
    for t_ in np.nonzero(cnt.ravel()>=0.05)[0]:   # >=0.05 km2 with >=0.5 m
        i,j=divmod(int(t_),tnx); Xc=tr.c+(j*T+T/2)*dx; Yc=tr.f-(i*T+T/2)*dx
        near=min(math.hypot(Xc-X,Yc-Y)-u for X,Y,u in pts) if pts else 1e9
        lo,la=inv.transform(Xc,Yc); out.append(dict(run=rn,lat=round(la,4),lon=round(lo,4),area=place(la,lo),km2_ge50cm=round(float(cnt.ravel()[t_]),3),hmax_m=round(float(mx.ravel()[t_]),2),nearest_report_m=round(max(near,0)),n_reports_within_3km=sum(math.hypot(Xc-X,Yc-Y)<=3000 for X,Y,u in pts)))
    gaps[rn]=out
    with open(f"{OUT}/{rn}_deep_tiles_v3.csv","w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["run","lat","lon","area","km2_ge50cm","hmax_m","nearest_report_m","n_reports_within_3km"]); w.writeheader(); w.writerows(out)
    print(rn,"deep 1km tiles",len(out),"without report within 2 km:",sum(o["nearest_report_m"]>2000 for o in out),"; >1 km:",sum(o["nearest_report_m"]>1000 for o in out),flush=True)
print("SCORE_V3_DONE")
