"""Turn member forecast outputs into flood alerts with lead time, and score members against reports so far.
Freeway alert: an OSM freeway 500 m tile with >=FW_HA (0.25 ha) of freeway cells >=0.15 m deep.
Street alert: a 500 m tile with >=ST_HA (1 ha) of urban, non-channel, non-freeway cells >=0.30 m deep
(dams, debris basins, spreading grounds and deep storage excluded; flood-control basins tagged 'basin').
Predicted time = when that area first passed 10 cm (tfirst10). Lead = predicted time - cycle time."""
import numpy as np, json, ast, math, datetime as dt
from pyproj import Transformer
from common import LA, iso, pt, utc
FW_HA=0.25; ST_HA=1.0  # Dec 1 replay: 0.05/0.2 ha flagged ~800 freeway and ~2900 street tiles at 20 m
class Domain:
    def __init__(self,inputs):
        I=f"{LA}/{inputs}"; self.M=M=json.load(open(f"{I}/meta.json")); V=np.load(f"{I}/vec.npz"); self.rii=V["rii"]; self.rjj=V["rjj"]
        self.ny,self.nx,self.dx=M["ny"],M["nx"],M["dx"]; self.A=self.dx**2; self.x0,self.y1=M["transform"][2],M["transform"][5]
        mk=np.load(f"{I}/masks.npy"); self.ch=(mk&1)>0; self.fw=(mk&2)>0; self.oc=(mk&4)>0; self.ur=(mk&8)>0
        deep=np.load(f"{I}/deep.npy") if __import__("os").path.exists(f"{I}/deep.npy") else np.zeros_like(self.ch)
        kinds=[a["kind"] for a in M["accumulators"]]; aid=V["acc_id"]; aix=V["acc_idx"]
        excl=np.zeros(self.ny*self.nx,bool); fcb=np.zeros(self.ny*self.nx,bool)
        for k_ in ("dam","debris_basin","spreading_ground"): excl[aix[np.isin(aid,[i for i,k in enumerate(kinds) if k==k_])]]=True
        fcb[aix[np.isin(aid,[i for i,k in enumerate(kinds) if k=="flood_control_basin"])]]=True
        self.fcb=fcb.reshape(self.ny,self.nx)
        self.inv=Transformer.from_crs(M["crs"],"EPSG:4326",always_xy=True); self.fwd=Transformer.from_crs("EPSG:4326",M["crs"],always_xy=True)
        self.ftiles=[(a["name"],aix[aid==i]) for i,a in enumerate(M["accumulators"]) if a["kind"]=="freeway_tile"]
        T=int(round(500/self.dx)); st=(self.ur&~self.ch&~self.fw&~self.oc&~excl.reshape(self.ny,self.nx)&~deep)
        si,sj=np.nonzero(st); self.s_idx=si*self.nx+sj; ntx=(self.nx+T-1)//T; self.s_tile=(si//T)*ntx+(sj//T); self.T=T; self.ntx=ntx
        src=open(f"{LA}/post_la.py").read(); node=[n for n in ast.parse(src).body if isinstance(n,ast.Assign) and getattr(n.targets[0],"id","")=="PL"][0]
        self.PL=ast.literal_eval(node.value); self.PLa=np.array([[p[1],p[2]] for p in self.PL])
    def place(self,lat,lon): d=(self.PLa[:,0]-lat)**2+((self.PLa[:,1]-lon)*0.83)**2; return self.PL[int(np.argmin(d))][0]
    def ll(self,idx):
        i,j=np.divmod(np.asarray(idx),self.nx); lo,la=self.inv.transform(self.x0+(np.mean(j)+0.5)*self.dx,self.y1-(np.mean(i)+0.5)*self.dx); return round(la,5),round(lo,5)
    def cells_near(self,lat,lon,r,freeway):
        X,Y=self.fwd.transform(lon,lat); ci=int((self.y1-Y)/self.dx); cj=int((X-self.x0)/self.dx); R=max(int(math.ceil(r/self.dx)),1)
        i0,i1,j0,j1=max(ci-R,0),min(ci+R+1,self.ny),max(cj-R,0),min(cj+R+1,self.nx)
        if i0>=i1 or j0>=j1: return np.array([],np.int64)
        ii,jj=np.mgrid[i0:i1,j0:j1]; m=(ii-ci)**2+(jj-cj)**2<=R*R; ii,jj=ii[m],jj[m]
        sel=self.fw[ii,jj] if freeway and self.fw[ii,jj].any() else ~self.ch[ii,jj]
        return ii[sel]*self.nx+jj[sel]
def member_tiles(Dm,hmax,tf):
    out={}; h=hmax.ravel(); t=tf.ravel()
    kf=max(int(math.ceil(FW_HA*1e4/Dm.A)),1)
    for name,idx in Dm.ftiles:
        w=idx[h[idx]>=0.15]
        if len(w)<kf: continue
        tt=np.sort(np.nan_to_num(t[w],nan=1e9)); la,lo=Dm.ll(idx); ref=name.split(" @ ")[0]
        out["fw:"+name]=dict(kind="freeway",name=f"{ref} near {Dm.place(la,lo)}",ref=ref,lat=la,lon=lo,t_min=float(tt[kf-1]),max_m=round(float(np.percentile(h[w],95)),2),area_ha=round(len(w)*Dm.A/1e4,2))
    ks=max(int(math.ceil(ST_HA*1e4/Dm.A)),1); hv=h[Dm.s_idx]; m=hv>=0.30
    if m.any():
        tl=Dm.s_tile[m]; cnt=np.bincount(tl)
        for T_ in np.nonzero(cnt>=ks)[0]:
            sel=Dm.s_idx[m][tl==T_]; tt=np.sort(np.nan_to_num(t[sel],nan=1e9)); la,lo=Dm.ll(sel)
            basin=bool(Dm.fcb.ravel()[sel].mean()>0.5)
            out[f"st:{T_}"]=dict(kind="basin" if basin else "street",name=Dm.place(la,lo),lat=la,lon=lo,t_min=float(tt[ks-1]),max_m=round(float(np.percentile(h[sel],95)),2),area_ha=round(len(sel)*Dm.A/1e4,2))
    return out
def build(Dm,members,weights,t0,ta,horizon_h,reports):
    ta_m=(ta-t0).total_seconds()/60; per={m:member_tiles(Dm,*v) for m,v in members.items()}; keys=set().union(*[set(p) for p in per.values()])
    al=[]
    for k in keys:
        hit={m:p[k] for m,p in per.items() if k in p}; prob=round(sum(weights.get(m,0) for m in hit),3)
        base=next(iter(hit.values())); t_first=min(v["t_min"] for v in hit.values()); tw=t0+dt.timedelta(minutes=t_first)
        conf=[r["id"] for r in reports if abs(r["lat"]-base["lat"])<0.0045 and abs(r["lon"]-base["lon"])<0.0055]
        al.append(dict(id=k,kind=base["kind"],name=base["name"],lat=base["lat"],lon=base["lon"],probability=prob,
            first_10cm_utc=iso(tw),first_10cm_local=pt(tw),lead_min=int(round(t_first-ta_m)),already_wet=t_first<=ta_m,
            max_depth_m=max(v["max_m"] for v in hit.values()),area_ha=max(v["area_ha"] for v in hit.values()),
            members={m:dict(first_10cm_utc=iso(t0+dt.timedelta(minutes=v["t_min"])),max_depth_m=v["max_m"]) for m,v in hit.items()},confirmed_by=conf[:5]))
    rank={"freeway":0,"street":1,"basin":2}
    al.sort(key=lambda a:(rank[a["kind"]],-a["probability"],a["lead_min"]))
    fw=[a for a in al if a["kind"]=="freeway"]; st=[a for a in al if a["kind"]!="freeway"][:250]
    return fw+st
def score_reports(Dm,members,t0,reports,ledger,seg_start):
    for r in reports:
        if r["id"] in ledger: continue
        tr=(r["time"]-t0).total_seconds()/60
        if r["time"]<seg_start: continue
        cells=Dm.cells_near(r["lat"],r["lon"],r.get("radius_m",300),r.get("freeway",False))
        if len(cells)==0: continue
        ledger[r["id"]]=dict(time=iso(r["time"]),source=r["source"],text=r["text"],lat=r["lat"],lon=r["lon"],
            hits={m:bool(np.nanmin(np.nan_to_num(tf.ravel()[cells],nan=1e9))<=tr+30) for m,(h,tf) in members.items()})
    return ledger
def weights_from(ledger,names):
    n=len(ledger); w={m:(sum(v["hits"].get(m,False) for v in ledger.values())+1)/(n+2) for m in names}; s=sum(w.values())
    return {m:round(x/s,3) for m,x in w.items()},{m:sum(v["hits"].get(m,False) for v in ledger.values()) for m in names},n

# ---- Storm-excess alert guard (Dec 28, 2026) ----
# Alerts are evaluated on storm-excess depth = member hmax minus a zero-rain baseline (same configuration,
# same hot start, rain set to 0). Cells that already exceed the alert depth in the zero-rain control are
# model artifacts (water the model makes without rain) and cannot raise an alert.
# An alert is kept only if the rain that can feed it is meaningful: the maximum accumulated rain
# (observed + forecast, from the event start) over the alert tile expanded by RAIN_RADIUS_CELLS rain-grid
# cells (~1 km) must reach RAIN_MIN_MM. Light-rain ponding / channel water below the road is suppressed.
RAIN_MIN_MM=12.0; RAIN_RADIUS_CELLS=2
FW_DEPTH=0.15; ST_DEPTH=0.30
def excess_depth(hmax,baseline):
    if baseline is None: return hmax
    return np.maximum(hmax-baseline,0).astype(np.float32)
def _rain_lookup(Dm,cum,idx,radius=RAIN_RADIUS_CELLS):
    ii,jj=np.divmod(np.asarray(idx),Dm.nx)
    a=int(np.median(Dm.rii[ii])); b=int(np.median(Dm.rjj[jj]))
    w=cum[max(a-radius,0):a+radius+1,max(b-radius,0):b+radius+1]
    return float(cum[a,b]),float(w.max()) if w.size else float(cum[a,b])
def guard(Dm,alerts_in,members,baseline,rain_cum):
    """Split alerts into kept and suppressed. Adds storm_excess_m, baseline_m, contributing_rain_mm."""
    kept=[]; supp=[]
    tiles={"fw:"+n:idx for n,idx in Dm.ftiles}
    base=None if baseline is None else baseline.ravel()
    for a0 in alerts_in:
        a=dict(a0)
        if a["kind"]=="freeway":
            idx=tiles.get(a["id"]); depth=FW_DEPTH
        else:
            try: T_=int(a["id"].split(":")[1]); idx=Dm.s_idx[Dm.s_tile==T_]
            except Exception: idx=None
            depth=ST_DEPTH
        if idx is None or len(idx)==0:
            a.update(storm_excess_m=a["max_depth_m"],baseline_m=0.0,contributing_rain_mm=None); kept.append(a); continue
        trig=np.zeros(len(idx),bool)
        for m,(h,tf) in members.items():
            trig|=excess_depth(h,baseline).ravel()[idx]>=depth
        sel=idx[trig] if trig.any() else idx
        exc=[float(np.percentile(excess_depth(h,baseline).ravel()[sel],95)) for m,(h,tf) in members.items()]
        bl=0.0 if base is None else float(np.percentile(base[sel],95))
        art=False if base is None else bool((base[sel]>=depth).mean()>0.5)
        loc,near=_rain_lookup(Dm,rain_cum,sel) if rain_cum is not None else (None,None)
        a.update(storm_excess_m=round(max(exc),2),baseline_m=round(bl,2),contributing_rain_mm=None if near is None else round(near,1),local_rain_mm=None if loc is None else round(loc,1))
        if art: a["suppressed_reason"]="model artifact: zero-rain baseline already above alert depth"; supp.append(a)
        elif near is not None and near<RAIN_MIN_MM: a["suppressed_reason"]="insufficient contributing rain (<"+("%g"%RAIN_MIN_MM)+" mm accumulated within ~1 km)"; supp.append(a)
        else: kept.append(a)
    return kept,supp

