"""LA-wide 10 m inputs (runs in local/flood-hindcast-la). Every assumption is written to la/inputs/meta.json['assumptions'].
Channels: LACDPW channel lines (WIDTH, DIAMETER_HEIGHT in inches) merged by name, bed carved monotonic downstream
(removes bridge decks / dam embankments across the channel), narrow channels burned to bank-depth; 1D-in-2D burned cells.
Drains: LACDPW catch basins -> weir inlets routed to pseudo-outfalls on channels every 300 m (backwater factor applied in solver)."""
import json, os, numpy as np, rasterio, xarray as xr, csv, math, time
from rasterio.features import rasterize
from shapely.geometry import shape, LineString, Point, mapping
from shapely.ops import linemerge, transform as stransform
from pyproj import Transformer
from scipy import ndimage
from scipy.spatial import cKDTree
T0=time.time()
def log(*a): print(f"[{time.time()-T0:6.0f}s]",*a,flush=True)
D="/data/la"; S=f"{D}/src"; O=f"{D}/"+os.environ.get("LA_OUT","inputs"); os.makedirs(O,exist_ok=True)
src=rasterio.open(f"{D}/la_dem10.tif"); z=src.read(1); tr=src.transform; ny,nx=z.shape; dx=10.0
fwd=Transformer.from_crs("EPSG:4326","EPSG:26911",always_xy=True); inv=Transformer.from_crs("EPSG:26911","EPSG:4326",always_xy=True)
x0,y1=tr.c,tr.f
def ij(x,y): return ((y1-np.asarray(y))/dx).astype(np.int64),((np.asarray(x)-x0)/dx).astype(np.int64)
def inb(i,j): return (i>=0)&(i<ny)&(j>=0)&(j<nx)
# ---- ocean / nodata
nod=np.isnan(z); low=nod|(z<=0.3)
lab,nl=ndimage.label(low); edge=np.unique(np.r_[lab[0],lab[-1],lab[:,0],lab[:,-1]]); edge=edge[edge>0]
ocean=np.isin(lab,edge)&(nod|(z<=0.0)); z=np.where(nod,0.0,z).astype(np.float32); del lab
log("dem",ny,nx,"ocean cells",int(ocean.sum()),"nodata",int(nod.sum()))
# ---- channels
OVR=[("LOS ANGELES RIVER",90,6.0),("RIO HONDO",60,5.0),("COMPTON CREEK",30,4.0),("SAN GABRIEL RIVER",60,5.0),("BALLONA CREEK",40,5.0),("DOMINGUEZ CHANNEL",30,4.0)]
ch=json.load(open(f"{S}/channels.geojson"))["features"]
groups={}
for f in ch:
    p=f["properties"]; nm=(p.get("NAME") or "").strip().upper() or f"UNNAMED_{p.get('OBJECTID')}"
    W=p.get("WIDTH"); Dh=p.get("DIAMETER_HEIGHT")
    Wm=W*0.0254 if W and 0<W<9000 else None; Dm=Dh*0.0254 if Dh and 0<Dh<9000 else None
    for key,w,d in OVR:
        if nm.startswith(key) and "BRANCH" not in nm: Wm,Dm=float(w),float(d)  # v2: main stems only (v1 matched tributaries named "... TO RIO HONDO")
    if Wm is None: Wm=6.0
    if Dm is None: Dm=float(np.clip(0.12*Wm+1.5,1.5,6.0))
    g=stransform(lambda x,y,zz=None: fwd.transform(x,y),shape(f["geometry"]))
    soft=(p.get("SOFT_BOTTOM") or "N").upper()=="Y"
    groups.setdefault(nm,[]).append((g,Wm,Dm,soft))
log("channel groups",len(groups))
def sample_line(L,step):
    n=max(int(L.length//step),1); d=np.linspace(0,L.length,n+1); pts=[L.interpolate(s) for s in d]
    return np.array([[p.x,p.y] for p in pts]),d
def zat(xy):
    i,j=ij(xy[:,0],xy[:,1]); ok=inb(i,j); out=np.full(len(xy),np.nan,np.float32); out[ok]=z[i[ok],j[ok]]; return out
S_x=[];S_y=[];S_bed=[];S_W=[];S_D=[];S_bank=[];S_soft=[];S_reach=[];reaches=[];outf=[]
for nm,parts in groups.items():
    lines=[p[0] for p in parts]; merged=linemerge(lines) if len(lines)>1 else lines[0]
    geoms=list(merged.geoms) if merged.geom_type=="MultiLineString" else [merged]
    Wg=float(np.median([p[1] for p in parts])); Dg=float(np.median([p[2] for p in parts])); soft=any(p[3] for p in parts)
    for L in geoms:
        if L.length<20: continue
        xy,dist=sample_line(L,5.0); zc=zat(xy)
        if np.all(np.isnan(zc)): continue
        zc=np.where(np.isnan(zc),np.nanmax(zc),zc)
        if zc[-1]>zc[0]: xy=xy[::-1]; zc=zc[::-1]; dist=dist[-1]-dist[::-1]
        # bank elevation: min of DEM at +-(W/2+8 m) perpendicular
        d=np.gradient(xy,axis=0); nrm=np.c_[-d[:,1],d[:,0]]; nrm/=np.linalg.norm(nrm,axis=1,keepdims=True)+1e-9
        off=Wg/2+8; zl=zat(xy+nrm*off); zr=zat(xy-nrm*off); bank=np.fmin(zl,zr); bank=np.where(np.isnan(bank),zc,bank)
        bank=ndimage.median_filter(bank,size=21,mode="nearest")
        carved=np.minimum.accumulate(zc)
        bed=carved if Wg>=30 else np.minimum(carved,bank-Dg)
        bed=np.minimum.accumulate(bed).astype(np.float32)
        bank=np.maximum(bank,bed+0.5)
        # reaches every 2 km
        rid0=len(reaches); nr=max(int(dist[-1]//2000),0)+1
        for r in range(nr):
            m=(dist>=r*2000)&(dist<(r+1)*2000)
            if not m.any(): m=np.zeros(len(dist),bool); m[-1]=True
            c=xy[m][len(xy[m])//2]; lo,la=inv.transform(c[0],c[1])
            reaches.append(dict(id=len(reaches),name=nm,km0=round(r*2.0,1),km1=round(min((r+1)*2.0,dist[-1]/1000),2),W=round(Wg,1),D=round(Dg,2),lon=round(lo,5),lat=round(la,5),
                                line=[[round(v,5) for v in inv.transform(*q)] for q in xy[m][::20]]+[[round(v,5) for v in inv.transform(*xy[m][-1])]]))
        rid=rid0+np.minimum((dist//2000).astype(int),nr-1)
        S_x.append(xy[:,0]);S_y.append(xy[:,1]);S_bed.append(bed);S_W.append(np.full(len(xy),Wg,np.float32));S_D.append(np.full(len(xy),Dg,np.float32));S_bank.append(bank);S_soft.append(np.full(len(xy),soft));S_reach.append(rid)
        if Wg>=3:
            for k in range(30,len(xy),60):   # every 300 m
                outf.append((xy[k,0],xy[k,1],float(bed[k]),float(bank[k]),Dg,Wg,nm,int(rid[k])))
sx=np.concatenate(S_x);sy=np.concatenate(S_y);sbed=np.concatenate(S_bed);sW=np.concatenate(S_W);sD=np.concatenate(S_D);sbank=np.concatenate(S_bank);ssoft=np.concatenate(S_soft);sreach=np.concatenate(S_reach)
log("channel samples",len(sx),"reaches",len(reaches),"outfalls",len(outf))
# rasterize channel footprint: buffer W/2 (>= half cell) around lines
shapes=[]
for nm,parts in groups.items():
    for g,Wm,Dm,soft in parts: shapes.append((g.buffer(max(Wm/2,5.0)),1))
chm=rasterize(shapes,out_shape=(ny,nx),transform=tr,fill=0,dtype="uint8").astype(bool)
si,sj=ij(sx,sy); ok=inb(si,sj); si,sj=si[ok],sj[ok]
has=np.zeros((ny,nx),bool); has[si,sj]=True; chm|=has
order=np.argsort(-sbed[ok]); idxgrid=np.full((ny,nx),-1,np.int64); idxgrid[si[order],sj[order]]=np.nonzero(ok)[0][order]  # lowest bed wins per cell
_,(ni,nj)=ndimage.distance_transform_edt(~has,return_indices=True)
near=idxgrid[ni,nj]; del ni,nj
cbed=np.where(chm,sbed[near],np.inf); z_ch=np.where(chm,np.minimum(z,cbed),z).astype(np.float32)
Wc=np.where(chm,sW[near],0).astype(np.float32); softc=np.where(chm,ssoft[near],False); reach_id=np.where(chm,sreach[near],-1).astype(np.int32)
bankc=np.where(chm,sbank[near],np.nan).astype(np.float32); del near,idxgrid,cbed
log("channel cells",int(chm.sum()))
# ---- freeways (OSM motorway, non-bridge)
mw=json.load(open(f"{S}/motorways.json")); fsh=[];refs=[]
for w in mw:
    if w["bridge"] or w["tunnel"] or len(w["g"])<2: continue
    g=LineString([fwd.transform(*p) for p in w["g"]]); fsh.append((g.buffer(7.5 if w["hw"]=="motorway_link" else 15.0),1)); refs.append((g,w["ref"]))
fw=rasterize(fsh,out_shape=(ny,nx),transform=tr,fill=0,dtype="uint8").astype(bool)&~chm&~ocean
log("freeway cells",int(fw.sum()))
# ---- catch basins -> lowest cell in 3x3, inlet length, outfall assignment
cb=np.load(f"{S}/catch_basins_lonlat_width.npy"); bx,by=fwd.transform(cb[:,0],cb[:,1]); bi,bj=ij(bx,by)
ok=inb(bi,bj)&(bi>0)&(bi<ny-1)&(bj>0)&(bj<nx-1); bi,bj,bw=bi[ok],bj[ok],cb[ok,2]
best=np.full(len(bi),np.inf); ii=bi.copy(); jj=bj.copy()
for a in (-1,0,1):
    for b in (-1,0,1):
        zz=z_ch[bi+a,bj+b]+np.where(chm[bi+a,bj+b]|ocean[bi+a,bj+b],1e6,0); m=zz<best; best[m]=zz[m]; ii[m]=bi[m]+a; jj[m]=bj[m]+b
keep=~(chm[ii,jj]|ocean[ii,jj]); ii,jj,bw=ii[keep],jj[keep],bw[keep]
bL=np.where((bw>0)&(bw<40),bw*0.3048,2.13).astype(np.float32); bcap=np.full(len(ii),0.10,np.float32)
of=np.array([[o[0],o[1]] for o in outf]); oi,oj=ij(of[:,0],of[:,1]); okk=inb(oi,oj)
outf=[o for o,k in zip(outf,okk) if k]; of=of[okk]; oi,oj=oi[okk],oj[okk]
tree=cKDTree(of); dd,ob=tree.query(np.c_[x0+(jj+0.5)*dx,y1-(ii+0.5)*dx],distance_upper_bound=3000.0); ob=np.where(np.isfinite(dd),ob,-1).astype(np.int64)
log("basins",len(ii),"routed",int((ob>=0).sum()))
# outfall cell = lowest channel cell within 2 cells of sample point
ocell=[]
for k in range(len(oi)):
    a0,a1,b0,b1=max(oi[k]-2,0),min(oi[k]+3,ny),max(oj[k]-2,0),min(oj[k]+3,nx); w=np.where(chm[a0:a1,b0:b1],z_ch[a0:a1,b0:b1],np.inf)
    a,b=np.unravel_index(np.argmin(w),w.shape); ocell.append((a0+a)*nx+b0+b)
ocell=np.array(ocell,np.int64)
o_bed=z_ch.reshape(-1)[ocell]; o_D=np.array([o[4] for o in outf],np.float32); o_bank=np.maximum(np.array([o[3] for o in outf],np.float32),o_bed+0.5)
o_inv=(o_bed+0.3*np.minimum(o_D,o_bank-o_bed)).astype(np.float32)
# urban proxy: within 150 m of a catch basin
bas=np.zeros((ny,nx),bool); bas[ii,jj]=True; urban=ndimage.binary_dilation(bas,iterations=15)|fw; del bas
# drainage areas (Voronoi of outfalls within 3 km) on 100 m grid for the blocking map
gy,gx=np.mgrid[0:ny:10,0:nx:10]; dd,da=tree.query(np.c_[x0+(gx.ravel()+5)*dx,y1-(gy.ravel()+5)*dx],distance_upper_bound=3000.0)
da=np.where(np.isfinite(dd),da,-1).reshape(gy.shape).astype(np.int32); da[~urban[::10,::10]]=-1
# ---- manning, runoff coefficient
n=np.where(urban,0.030,0.060).astype(np.float32)
nch=np.where(softc,0.035,0.015)*np.clip(10.0/np.maximum(Wc,1.0),1.0,6.0)  # sub-cell channels: keep conveyance ~ W*d^(5/3)/n
n=np.where(chm,np.minimum(nch,0.10),n).astype(np.float32)
C=np.where(urban,0.9,0.5).astype(np.float32); C[ocean]=0
# ---- accumulators
acc=[]; acc_idx=[]; acc_id=[]
def add_acc(kind,name,lon,lat,cells):
    if len(cells)==0: return
    acc_idx.append(cells.astype(np.int64)); acc_id.append(np.full(len(cells),len(acc),np.int64)); acc.append(dict(id=len(acc),kind=kind,name=name,lon=round(lon,5),lat=round(lat,5),cells=int(len(cells))))
def circle(lon,lat,r):
    x,y=fwd.transform(lon,lat); i,j=ij(x,y); R=int(r/dx)
    a0,a1,b0,b1=max(i-R,0),min(i+R+1,ny),max(j-R,0),min(j+R+1,nx)
    if a0>=a1 or b0>=b1: return None
    yy,xx=np.mgrid[a0:a1,b0:b1]; m=(yy-i)**2+(xx-j)**2<=R*R; return yy[m],xx[m]
USACE=[("Sepulveda Dam basin",-118.490,34.170,2200,10),("Hansen Dam basin",-118.395,34.270,2000,18),("Whittier Narrows Dam basin",-118.070,34.035,2500,12),("Santa Fe Dam basin",-117.965,34.130,2000,20)]
for nm,lo,la,r,H in USACE:
    c=circle(lo,la,r)
    if c is None: continue
    yy,xx=c; zz=z_ch[yy,xx]; m=zz<=np.percentile(zz,2)+H; add_acc("flood_control_basin",nm,lo,la,yy[m]*nx+xx[m])
for kind,fn,r in [("dam","dams",1500),("spreading_ground","spreading_grounds",400),("debris_basin","debris_basins",60)]:
    for f in json.load(open(f"{S}/{fn}.geojson"))["features"]:
        lo,la=f["geometry"]["coordinates"][:2]; c=circle(lo,la,r)
        if c is None: continue
        yy,xx=c
        if kind=="dam":
            pi_,pj_=ij(*fwd.transform(lo,la))
            if not inb(pi_,pj_): continue
            zc=z_ch[pi_,pj_]; m=z_ch[yy,xx]<=zc; yy,xx=yy[m],xx[m]
        add_acc(kind,f["properties"].get("NAME") or f"{kind} {f['properties'].get('OBJECTID')}",lo,la,yy*nx+xx)
# freeway 500 m tiles
fi,fj=np.nonzero(fw); tid=(fi//50)*((nx+49)//50)+(fj//50)
rtree=[r for r in refs]; from shapely.strtree import STRtree
st=STRtree([g for g,_ in rtree])
for t in np.unique(tid):
    m=tid==t; cy=fi[m].mean(); cx=fj[m].mean(); X=x0+(cx+0.5)*dx; Y=y1-(cy+0.5)*dx; lo,la=inv.transform(X,Y)
    k=st.nearest(Point(X,Y)); ref=rtree[int(k)][1] or "motorway"
    add_acc("freeway_tile",f"{ref} @ {la:.4f},{lo:.4f}",lo,la,fi[m]*nx+fj[m])
log("accumulators",len(acc))
# ---- gauges
G=[("LAWC1","Los Angeles River below Wardlow Road",33.817222,-118.205556),("LAAC1","Los Angeles River at Arroyo Seco",34.081111,-118.226667),
   ("LOFC1","Los Angeles River at Firestone",33.949444,-118.173056),("RHGC1","Rio Hondo at Garvey",34.058333,-118.070833),("ALWC1","Alhambra Wash at Klingerman",34.055556,-118.086111),
   ("BLNC1","Ballona Creek at Sawtelle Boulevard",33.99836,-118.402318),("CMGC1","Compton Creek at Greenleaf",33.881667,-118.224167),("LRTC1","Los Angeles River at Tujunga Avenue",34.141111,-118.378333),
   ("RHCC1","Rio Hondo below Whittier Narrows Dam",34.016667,-118.0875),("RHSC1","Rio Hondo above Stewart and Gray Road",33.946667,-118.161944),("SGGC1","San Gabriel River at Spring Street",33.811944,-118.090278),
   ("VDWC1","Verdugo Wash at Estrella Ave",34.156389,-118.273056),("USGS11085000","San Gabriel R bl Santa Fe Dam",34.11223,-117.96951),("USGS11087020","San Gabriel R ab Whittier Narrows Dam",34.03418,-118.03812),
   ("USGS11101250","Rio Hondo ab Whittier Narrows Dam",34.05834,-118.07173),("USGS11102300","Rio Hondo bl Whittier Narrows Dam",34.01668,-118.08840)]
gauges=[];g_idx=[];g_id=[]
for gid,nm,la,lo in G:
    c=circle(lo,la,200)
    if c is None: continue
    yy,xx=c; m=chm[yy,xx]
    if not m.any(): continue
    yy,xx=yy[m],xx[m]; X,Y=fwd.transform(lo,la); d=np.hypot(x0+(xx+0.5)*dx-X,y1-(yy+0.5)*dx-Y); k=np.argmin(d); ci,cj=yy[k],xx[k]
    c2=circle(*inv.transform(x0+(cj+0.5)*dx,y1-(ci+0.5)*dx),40); y2,x2=c2; m2=chm[y2,x2]; cells=y2[m2]*nx+x2[m2]
    g_idx.append(cells); g_id.append(np.full(len(cells),len(gauges))); gauges.append(dict(id=gid,name=nm,lat=la,lon=lo,snap_m=round(float(d[k]),1),W=float(Wc[ci,cj]),bed=float(z_ch[ci,cj]),cells=int(len(cells))))
log("gauges",len(gauges))
# ---- report points
pts=[]
for r in csv.DictReader(open(f"{S}/flood_reports.csv")):
    if not r["lat"]: continue
    X,Y=fwd.transform(float(r["lon"]),float(r["lat"])); i,j=ij(X,Y)
    if not inb(i,j): continue
    txt=(r["location_text"]+" "+r["text"]).lower(); onfw=any(k in txt for k in ["710","i-5","freeway","fwy","91","110","405","101","105","605","interstate"])
    rad=min(float(r["location_uncertainty_m"] or 300),300.0)
    c=circle(float(r["lon"]),float(r["lat"]),max(rad,15)); yy,xx=c; m=(fw[yy,xx] if onfw and fw[yy,xx].any() else ~chm[yy,xx])
    pts.append(dict(id=r["report_id"],time_utc=r["time_utc"],kind=r["report_kind"],conf=r["location_confidence"],loc=r["location_text"][:160],url=r["url"],lat=float(r["lat"]),lon=float(r["lon"]),radius_m=rad,freeway=bool(onfw),cells=(yy[m]*nx+xx[m]).tolist()))
log("report points",len(pts))
# ---- rain (MRMS 15 min: RadarOnly 15-min pattern scaled to MultiSensor pass2 hourly), same as hot spots
ms=xr.open_dataset("/data/ref/mrms_ms_qpe_01h_pass2_LAcounty.nc").precip_mm; ro=xr.open_dataset("/data/ref/mrms_radaronly_qpe_15m_LAcounty.nc").precip_mm
t0=np.datetime64("2026-12-01T12:00"); steps=np.arange(t0,t0+np.timedelta64(26*60,"m"),np.timedelta64(15,"m"))
xs=x0+dx*(np.arange(nx)+0.5); ys=y1-dx*(np.arange(ny)+0.5)
lonc,latc=inv.transform(np.full(ny,xs.mean()),ys); lonr,latr=inv.transform(xs,np.full(nx,ys.mean()))
ri=np.abs(ms.lat.values[None,:]-latc[:,None]).argmin(1); rj=np.abs(ms.lon.values[None,:]-lonr[:,None]).argmin(1)
i0,i1,j0,j1=ri.min(),ri.max()+1,rj.min(),rj.max()+1
R=np.zeros((len(steps),i1-i0,j1-j0),np.float32); rsrc=[]
rot=set(ro.time.values)
for k,s in enumerate(steps):
    e=s+np.timedelta64(15,"m"); H=s.astype("datetime64[h]")+np.timedelta64(1,"h"); hourly=ms.sel(time=H).values[i0:i1,j0:j1]
    q=[H-np.timedelta64(45,"m")+np.timedelta64(15*jj_,"m") for jj_ in range(4)]
    if all(x in rot for x in q):
        r_=np.stack([ro.sel(time=x).values[i0:i1,j0:j1] for x in q]); tot=np.nansum(r_,0); w=np.where(tot>0.1,ro.sel(time=e).values[i0:i1,j0:j1]/np.where(tot>0,tot,1),0.25); rsrc.append("RO-pattern")
    else: w=0.25; rsrc.append("uniform")
    R[k]=np.nan_to_num(hourly*w)*4.0
log("rain",R.shape,"basin-mean total mm",float(R.mean(axis=(1,2)).sum()/4))
# ---- save
np.save(f"{O}/z.npy",z_ch); np.save(f"{O}/n.npy",n); np.save(f"{O}/C.npy",C.astype(np.float16))
np.save(f"{O}/masks.npy",(chm.astype(np.uint8)|(fw.astype(np.uint8)<<1)|(ocean.astype(np.uint8)<<2)|(urban.astype(np.uint8)<<3)))
np.save(f"{O}/reach_id.npy",reach_id); np.save(f"{O}/bank.npy",np.nan_to_num(bankc,nan=0)); np.save(f"{O}/drain_area_100m.npy",da)
np.savez(f"{O}/vec.npz",rain=R,rii=(ri-i0).astype(np.int32),rjj=(rj-j0).astype(np.int32),bidx=(ii*nx+jj).astype(np.int64),bL=bL,bcap=bcap,bout=ob,
         ocell=ocell,o_inv=o_inv,o_bank=o_bank,o_bed=o_bed,acc_idx=np.concatenate(acc_idx),acc_id=np.concatenate(acc_id),g_idx=np.concatenate(g_idx),g_id=np.concatenate(g_id))
olist=[dict(id=k,lon=round(inv.transform(o[0],o[1])[0],5),lat=round(inv.transform(o[0],o[1])[1],5),channel=o[6],reach=o[7],W=o[5],D=o[4],bed=float(o_bed[k]),invert=float(o_inv[k]),bank=float(o_bank[k]),basins=int((ob==k).sum())) for k,o in enumerate(outf)]
meta=dict(nx=nx,ny=ny,dx=dx,transform=list(tr)[:6],crs="EPSG:26911",t0_utc="2026-12-01T12:00",dt_rain_s=900,n_rain=len(steps),rain_source=rsrc,
  reaches=reaches,outfalls=olist,accumulators=acc,gauges=gauges,points=pts,n_basins=int(len(ii)),n_basins_unrouted=int((ob<0).sum()),
  area_km2=dict(channel=float(chm.sum())*1e-4,freeway=float(fw.sum())*1e-4,ocean=float(ocean.sum())*1e-4,urban=float(urban.sum())*1e-4),
  assumptions=dict(dem="USGS 3DEP 1/3 arc-second, averaged to 10 m UTM 11N; bare earth, no buildings",
   channels="LACDPW channel lines merged by NAME; WIDTH/DIAMETER_HEIGHT read as inches (9999=unknown -> W=6 m, D=clip(0.12W+1.5,1.5,6)); overrides LA River 90 m/6 m, Rio Hondo 60/5, SGR 60/5, Ballona 40/5, Compton 30/4, Dominguez 30/4. Bed = DEM carved monotonic downstream (removes bridges/dam embankments); channels <30 m wide: bed=min(carved, bank-D). Represented as burned 2D cells (1D-in-2D), two-way exchange by bank overtopping; no separate 1D Saint-Venant solver.",
   manning="urban 0.030, natural 0.060, concrete channel 0.015, soft-bottom 0.035; channels narrower than 10 m: n scaled by 10/W (cap 0.10) to keep bankfull conveyance",
   runoff="C=0.9 within 150 m of a catch basin or on freeways (urban proxy), 0.5 elsewhere (natural/pervious), applied to MRMS rain",
   drains="every LACDPW catch basin: weir Q=1.66*L*h^1.5, L=WIDTH ft or 7 ft default, cap 0.10 m3/s per inlet (assumed); captured water routed instantly to nearest pseudo-outfall (channel point every 300 m, within 3 km); unrouted basins' water removed and counted as drain_lost",
   backwater="per outfall invert=bed+0.3*min(D,bank-bed); f=1 if channel WSE<=invert, f=sqrt((bank-WSE)/(bank-invert)) if submerged, f=0 if WSE>bank (reversed; no backflow injection); inlet capture multiplied by f of its outfall",
   pumps="freeway cells: 50% pump = 16.5 mm/h per-cell sink (same design as hot spots)",
   boundaries="free outfall on domain edges; ocean cells (connected to edge, z<=0 or nodata) absorb water; NO inflow from catchments outside the box (Big Tujunga, upper Arroyo Seco, San Gabriel Canyon above the domain)",
   accumulators="USACE basins: cells within r of a hand-placed basin centre with z<=p2+H; LACDPW dams: cells within 1.5 km below the dam-point elevation; spreading grounds 400 m radius; debris basins 60 m radius; freeway 500 m tiles of OSM motorway cells. Footprints approximate."))
json.dump(meta,open(f"{O}/meta.json","w"))
log("LA_PREP_OK")
