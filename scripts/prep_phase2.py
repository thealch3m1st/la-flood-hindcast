"""Build 2 m solver inputs for the two hot spots. All assumptions are flagged in meta['assumptions']."""
import numpy as np, rasterio, json, xarray as xr, csv, math, warnings
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.warp import transform as wtransform
from shapely.geometry import shape, LineString, Point, mapping
from shapely.ops import transform as stransform
from pyproj import Transformer
warnings.filterwarnings("ignore")
T=Transformer.from_crs(4326,26911,always_xy=True)
def to_utm(g): return stransform(lambda x,y,z=None:T.transform(x,y),g)
DOM={"nlb":"terrain/dem_3dep_focusA_NorthLongBeach_710_ArtesiaToPCH_1m_utm11n.tif","bell":"terrain/dem_3dep_focusB_Bell_710_FlorenceToAtlantic_1m_utm11n.tif"}
DX=2.0
# ---- rain: MRMS 15-min, RadarOnly pattern scaled to MultiSensor hourly
ms=xr.open_dataset("rain_observed/mrms_ms_qpe_01h_pass2_LAcounty.nc").precip_mm
ro=xr.open_dataset("rain_observed/mrms_radaronly_qpe_15m_LAcounty.nc").precip_mm
t0=np.datetime64("2026-12-01T12:00"); t1=np.datetime64("2026-12-02T14:00")
steps=np.arange(t0,t1,np.timedelta64(15,"m"))   # interval starts
def rain15():
    out=np.zeros((len(steps),ms.sizes["lat"],ms.sizes["lon"]),"float32"); src=[]
    for k,s in enumerate(steps):
        e=s+np.timedelta64(15,"m"); H=s.astype("datetime64[h]")+np.timedelta64(1,"h")  # hourly accumulation ending H covers (H-1,H]
        hourly=ms.sel(time=H).values
        q=[H-np.timedelta64(45,"m")+np.timedelta64(15*j,"m") for j in range(4)]
        if all(x in ro.time.values for x in q):
            r=np.stack([ro.sel(time=x).values for x in q]); tot=np.nansum(r,0); w=np.where(tot>0.1,ro.sel(time=e).values/np.where(tot>0,tot,1),0.25); src.append("RO-pattern")
        else: w=0.25; src.append("uniform")
        out[k]=np.nan_to_num(hourly*w)
    return out*4.0,src  # mm/h
R15,rsrc=rain15()
# ---- HRRR 11-30 18Z hourly, for forecast run
hr=xr.open_dataset("forecast/hrrr_2026113018_apcp_cum_LAcounty.nc")
def hrrr_rate_at(lat,lon):
    LA,LO=hr.lat.values,hr.lon.values; d=(LA-lat)**2+((LO-lon)*0.83)**2; i,j=np.unravel_index(np.argmin(d),d.shape); return i,j
reports=list(csv.DictReader(open("flood_reports.csv")))
chan=json.load(open("drainage/lacdpw_channels_domain.geojson"))["features"]
cbs=json.load(open("drainage/lacdpw_catch_basins_domain.geojson"))["features"]
mains=json.load(open("drainage/lacdpw_sd_main_lines_domain.geojson"))["features"]
mw=json.load(open("phase2/inputs/osm_motorways.json"))["elements"]
for name,path in DOM.items():
    with rasterio.open(path) as s:
        ny=int(s.height*s.res[1]/DX); nx=int(s.width*s.res[0]/DX)
        z=s.read(1,out_shape=(ny,nx),resampling=Resampling.average).astype("float32")
        tr=s.transform*s.transform.scale(s.width/nx,s.height/ny); crs=s.crs
    z[z<-100]=np.nan; nodata=np.isnan(z); z[nodata]=np.nanmax(z)+50  # nodata as high walls
    shp=(ny,nx)
    # freeway mask (non-bridge carriageways + links), channel mask
    fw=[]
    for e in mw:
        if e["tags"].get("bridge")=="yes": continue
        g=to_utm(LineString([(p["lon"],p["lat"]) for p in e["geometry"]]))
        fw.append((g.buffer(9.0 if e["tags"]["highway"]=="motorway" else 4.5),1))
    fwm=rasterize(fw,out_shape=shp,transform=tr,fill=0,dtype="uint8")
    ch=[]
    for f in chan:
        p=f["properties"]; nm=(p.get("NAME") or "").upper(); w=p.get("WIDTH")
        half=65 if "LOS ANGELES RIVER" in nm else (22 if "COMPTON CREEK" in nm or "RIO HONDO" in nm else (min(w,999)*0.0254/2+2 if w and w<999 else 8))
        ch.append((to_utm(shape(f["geometry"])).buffer(half),1))
    chm=rasterize(ch,out_shape=shp,transform=tr,fill=0,dtype="uint8")
    fwm[chm==1]=0
    # rain grid index (nearest MRMS pixel per cell, stored as coarse index maps)
    xs=tr.c+DX*(np.arange(nx)+0.5); ys=tr.f-DX*(np.arange(ny)+0.5)
    lonc,latc=wtransform(crs,"EPSG:4326",[xs.mean()]*ny,list(ys)); lonr,latr=wtransform(crs,"EPSG:4326",list(xs),[ys.mean()]*nx)
    ri=np.abs(ms.lat.values[None,:]-np.array(latc)[:,None]).argmin(1); rj=np.abs(ms.lon.values[None,:]-np.array(lonr)[:,None]).argmin(1)
    i0,i1,j0,j1=ri.min(),ri.max()+1,rj.min(),rj.max()+1
    rain=R15[:,i0:i1,j0:j1]; rii=(ri-i0).astype("int16"); rjj=(rj-j0).astype("int16")
    # HRRR hourly rate on the same coarse rain grid -> expand to 15 min
    hrr=np.zeros_like(rain); c=hr.apcp_cum_mm.values; vt=hr.valid_time.values; init=np.datetime64("2026-11-30T18:00")
    for a in range(rain.shape[1]):
        for b in range(rain.shape[2]):
            i,j=hrrr_rate_at(float(ms.lat.values[i0+a]),float(ms.lon.values[j0+b]))
            for k,s0 in enumerate(steps):
                H=s0.astype("datetime64[h]")+np.timedelta64(1,"h"); kk=np.where(vt==H)[0]; kp=np.where(vt==H-np.timedelta64(1,"h"))[0]
                cur=c[kk[0],i,j]; prev=0.0 if H-np.timedelta64(1,"h")==init else c[kp[0],i,j]
                hrr[k,a,b]=max(cur-prev,0)  # mm in that hour == mm/h
    # tier-2 catch basins: snap to local low cell within +-3 cells, exclude freeway/channel, capacity from nearest main
    mainsu=[]
    for f in mains:
        g=to_utm(shape(f["geometry"])); D=max(f["properties"].get("DIAMETER_HEIGHT") or 0,0)*0.0254; W=max(f["properties"].get("WIDTH") or 0,0)*0.0254; W=0 if W>30 else W; D=0.6 if D>10 else D
        if D<=0: D=0.6
        A=(math.pi*D*D/4) if not W else D*W; P=(math.pi*D) if not W else 2*(D+W); Rh=A/P
        Qf=(1/0.013)*A*Rh**(2/3)*math.sqrt(0.003)  # Manning full flow, S=0.003 assumed
        mainsu.append([g,Qf,0])
    from shapely.strtree import STRtree
    tree=STRtree([m[0] for m in mainsu])
    bas=[]
    xmin,ymax=tr.c,tr.f
    for f in cbs:
        x,y=T.transform(*f["geometry"]["coordinates"][:2]); j=int((x-xmin)/DX); i=int((ymax-y)/DX)
        if not(3<=i<ny-3 and 3<=j<nx-3): continue
        win=z[i-3:i+4,j-3:j+4]; a,b=np.unravel_index(np.argmin(win),win.shape); ii,jj=i-3+a,j-3+b
        if fwm[ii,jj] or chm[ii,jj]: continue
        k=tree.query_nearest(Point(x,y),max_distance=60)
        k=int(k[0]) if len(k) else -1
        if k>=0: mainsu[k][2]+=1
        w=f["properties"].get("WIDTH"); L=(w*0.3048 if w and w<40 else 2.13)  # default 7 ft curb opening
        bas.append([ii*nx+jj,L,k])
    cap=np.array([min(0.30,(mainsu[k][1]/max(mainsu[k][2],1)) if k>=0 else 0.05) for _,_,k in bas],"float32")
    bidx=np.array([b[0] for b in bas],"int64"); bL=np.array([b[1] for b in bas],"float32")
    # validation points in domain
    pts=[]
    for r in reports:
        if not r["lat"]: continue
        x,y=T.transform(float(r["lon"]),float(r["lat"])); j=(x-xmin)/DX; i=(ymax-y)/DX
        if not(0<=i<ny and 0<=j<nx): continue
        txt=(r["location_text"]+" "+r["text"]).lower()
        onfw=any(k in txt for k in ["710","i-5","freeway","fwy","91","110/405","interstate"])
        rad=min(float(r["location_uncertainty_m"] or 300),300.0)
        pts.append(dict(id=r["report_id"],time_utc=r["time_utc"],kind=r["report_kind"],conf=r["location_confidence"],loc=r["location_text"][:160],url=r["url"],lat=float(r["lat"]),lon=float(r["lon"]),i=int(i),j=int(j),radius_m=rad,freeway=bool(onfw)))
    A_fw=float(fwm.sum())*DX*DX
    meta=dict(name=name,dx=DX,ny=ny,nx=nx,transform=list(tr)[:6],crs="EPSG:26911",t0_utc="2026-12-01T12:00",dt_rain_s=900,n_rain=len(steps),
      rain_source=rsrc,freeway_area_m2=A_fw,n_basins=len(bas),points=pts,
      assumptions=dict(runoff_coeff=0.9,manning_n=0.025,tier1_capacity_mmph=12.7,tier1_basis="~2-yr 60-min intensity, Long Beach area (assumed, NOAA Atlas 14 order of magnitude); applied to every non-freeway, non-channel cell",
        tier2="LACDPW catch basins snapped to lowest cell within 6 m; weir Q=1.66*L*h^1.5, L=WIDTH or 2.13 m (7 ft) default; per-basin cap=min(0.30 m3/s, Manning full-flow of nearest main (S=0.003,n=0.013) / basins on that main, or 0.05 m3/s if no main within 60 m)",
        pump_design="100% = 33 mm/h (~1.3 in/h, assumed 25-yr 1-h) over freeway footprint area, removed from wet freeway cells in proportion to depth; one lumped sump per domain",
        boundary="free outfall on all 4 edges",buildings="none (bare-earth lidar)",channels="LA River/Compton Creek treated as empty terrain (no upstream inflow, no tailwater)"))
    np.savez_compressed(f"phase2/inputs/{name}.npz",z=z,nodata=nodata,fw=fwm,ch=chm,rain=rain,hrrr=hrr,rii=rii,rjj=rjj,bidx=bidx,bL=bL,bcap=cap)
    json.dump(meta,open(f"phase2/inputs/{name}_meta.json","w"),indent=1)
    print(name,shp,"fw cells",int(fwm.sum()),"ch cells",int(chm.sum()),"basins",len(bas),"pts",len(pts),"rain grid",rain.shape,"rain max mm/h",float(rain.max()),"HRRR max",float(hrr.max()),"basin cap median",float(np.median(cap)) if len(cap) else None)
