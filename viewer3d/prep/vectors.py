# Vector overlays for the 3D viewer: channels (with gauge-driven stage), flood reports, accumulators (stage-volume curves from the DEM), sumps, flyover routes, gauge series.
import os, json, csv, math, datetime as dt, numpy as np
from pyproj import Transformer
from common import *
tu = Transformer.from_crs("EPSG:4326", "EPSG:26911", always_xy=True)
def loc(lon, lat): E, N = tu.transform(lon, lat); return E-E0, -(N-N0)
T0 = dt.datetime(2026, 12, 1, 12, tzinfo=dt.timezone.utc)
def th(s): return (dt.datetime.fromisoformat(s.replace("Z", "+00:00"))-T0).total_seconds()/3600
regs = rj("regions.json"); R = {k: regs[k] for k in ("cor", "la")}
Z = {k: np.fromfile(f"{OUT}/{k}.i16", "<i2").reshape(R[k]["ny"], R[k]["nx"]).astype("float32")*R[k]["scale"] for k in R}
def zat(k, wx, wz):
    r = R[k]; j = int((wx+E0-r["x0"])/r["dx"]); i = int((r["y0"]-(-wz+N0))/r["dx"])
    return float(Z[k][min(max(i, 0), r["ny"]-1), min(max(j, 0), r["nx"]-1)])
# ---- gauges: NWPS observed stage (ft) resampled to 105 frames (15 min) from 12-01 12Z
G = {"LAWC1": ("LA River @ Wardlow", 33.8208, -118.2046, "questionable: flat-tops at 6.79 ft"), "LOFC1": ("LA River @ Firestone", 33.9440, -118.1840, "suspect (-9999 values)"),
     "CMGC1": ("Compton Creek", 33.8960, -118.2110, ""), "RHCC1": ("Rio Hondo", 33.9620, -118.1680, ""), "RHGC1": ("Rio Hondo @ Garfield", 34.0180, -118.1130, ""),
     "LRTC1": ("LA River @ Tujunga", 34.1500, -118.3770, ""), "LAAC1": ("Arroyo Seco", 34.1470, -118.1730, "stuck at 1.44 ft"), "VDWC1": ("Verdugo Wash", 34.1460, -118.2640, ""),
     "BLNC1": ("Ballona Creek", 34.0090, -118.3830, ""), "ALWC1": ("Alhambra Wash", 34.0770, -118.1470, "")}
gser = {}
for lid in G:
    p = f"{IN}/usgs/nwps_{lid}_20261130_20261202.csv"
    if not os.path.exists(p): continue
    pts = [(th(r["validTime_UTC"]), float(r["primary_ft"])) for r in csv.DictReader(open(p))]; pts = [(t, v) for t, v in pts if v > -100]
    if len(pts) < 10: continue
    ts = np.array([a for a, b in pts]); vs = np.array([b for a, b in pts]); fr = np.arange(105)*0.25
    gser[lid] = dict(name=G[lid][0], lon=G[lid][2], lat=G[lid][1], xz=loc(G[lid][2], G[lid][1]), note=G[lid][3], ft=[round(float(x), 2) for x in np.interp(fr, ts, vs)], peak_ft=float(vs.max()))
# ---- channels
feats = json.load(open(f"{IN}/drainage/labasin/lacdpw_channels.geojson"))["features"]
ch = []; GX = {k: np.array(v["xz"]) for k, v in gser.items()}
for f in feats:
    p = f["properties"]; w_in = p.get("WIDTH") or 0
    if w_in < 480 or f["geometry"]["type"] != "LineString": continue
    c = [loc(*xy[:2]) for xy in f["geometry"]["coordinates"]]
    out = [c[0]]
    for q in c[1:]:
        if math.hypot(q[0]-out[-1][0], q[1]-out[-1][1]) >= 20: out.append(q)
    if out[-1] != c[-1]: out.append(c[-1])
    if len(out) < 2: continue
    mid = np.array(out[len(out)//2]); gd = {k: float(np.hypot(*(mid-v))) for k, v in GX.items()}
    gk = min(gd, key=gd.get)
    ch.append(dict(w=round(w_in*0.0254, 1), depth=round((p.get("DIAMETER_HEIGHT") or 0)*0.0254, 1), name=p.get("NAME") or "", g=gk if gd[gk] < 12000 else None, p=[round(v, 1) for xy in out for v in xy]))
print("channels", len(ch), flush=True)
# ---- accumulators: stage-volume curves from the 30 m DEM inside a circular patch
ACC = [("sepulveda", "Sepulveda Basin", -118.4790, 34.1745, 2300, 17400, "Sepulveda Dam"), ("hansen", "Hansen Basin", -118.3790, 34.2720, 2200, 25800, "Hansen Dam"),
       ("whittier", "Whittier Narrows Basin", -118.0880, 34.0230, 2400, 36500, "Whittier Narrows Dam"), ("santafe", "Santa Fe Basin", -117.9690, 34.1330, 1500, 20000, "Santa Fe Dam")]
acc = []
for aid, nm, lo, la, rad, cap_af, dam in ACC:
    cx, cz = loc(lo, la); r = R["la"]; dx = r["dx"]; zs = []
    j0 = int((cx+E0-r["x0"])/dx); i0 = int((r["y0"]-(-cz+N0))/dx); n = int(rad/dx)+1
    sub = Z["la"][max(i0-n, 0):i0+n+1, max(j0-n, 0):j0+n+1]; yy, xx = np.mgrid[max(i0-n, 0):i0+n+1, max(j0-n, 0):j0+n+1]
    m = np.hypot((xx-j0)*dx, (yy-i0)*dx) <= rad; zz = sub[m]; mi = np.hypot((xx-j0)*dx, (yy-i0)*dx) <= rad*0.6; floor = float(np.percentile(sub[mi], 15))
    cap_m3 = cap_af*1233.48; stages = np.linspace(floor, floor+40, 161)
    vols = np.array([float(np.maximum(s-zz, 0).sum()*dx*dx) for s in stages])
    smax = float(np.interp(cap_m3, vols, stages)) if vols[-1] > cap_m3 else float(stages[-1])
    if smax <= floor+0.5: smax = floor+6; cap_m3 = float(np.interp(smax, stages, vols)); cap_af = cap_m3/1233.48
    if smax > floor+14: smax = floor+14; cap_m3 = float(np.interp(smax, stages, vols)); cap_af = cap_m3/1233.48
    acc.append(dict(id=aid, name=nm, dam=dam, xz=[round(cx, 1), round(cz, 1)], r=rad, floor=round(floor, 2), cap_af=int(round(cap_af)), cap_m3=cap_m3, smax=round(smax, 2), stages=[round(float(s), 2) for s in stages[::4]], vols=[round(float(v)) for v in vols[::4]],
        note="capacity approximate (USACE-published values recalled, unverified); water level in the viewer is ILLUSTRATIVE until the LA-wide run exists"))
    print(aid, "floor", floor, "smax", smax, flush=True)
# ---- sumps / pinch points on I-710 (lon/lat from closure + report locations)
SUMPS = [("PCH / Willow", -118.2078, 33.7899), ("Willow St", -118.2074, 33.8046), ("Long Beach Blvd / SR-91", -118.1994, 33.8626), ("Artesia Blvd", -118.1960, 33.8680), ("Atlantic Blvd (Bell)", -118.1680, 33.9770), ("Firestone Blvd", -118.1678, 33.9682)]
sumps = [dict(name=n, xz=[round(v, 1) for v in loc(lo, la)]) for n, lo, la in SUMPS]
# ---- flood reports
rep = []
LA = R["la"]; MEDIA = "/viewer/static/media/flood_media_v2.geojson"
for f in json.load(open(MEDIA))["features"]:
    p = f["properties"]
    if not f.get("geometry"): continue
    lo, la = f["geometry"]["coordinates"]; x, z = loc(lo, la)
    if not (LA["x0"]-E0 < x < LA["x0"]-E0+LA["nx"]*LA["dx"] and -(LA["y0"]-N0) < z < -(LA["y0"]-LA["ny"]*LA["dx"]-N0)): continue   # outside the 3D terrain (Ventura / Orange / Inland Empire rows)
    mu = [u for u in (p.get("media_urls") or "").split(";") if u]; vid = next((u for u in mu if ".mp4" in u), None)
    try: unc = float(p.get("location_uncertainty_m") or 0) or None
    except ValueError: unc = None
    rep.append(dict(id=p["report_id"], xz=[round(x, 1), round(z, 1)], lon=lo, lat=la, t=(round(th(p["time_utc"]), 3) if p.get("time_utc") else -1), pst=p.get("time_pst") or "", who=p.get("author", ""), kind=p.get("report_kind", ""), where=p.get("location_text", ""),
        conf=p.get("location_confidence", ""), unc=unc, depth=p.get("water_depth_est", ""), url=p.get("url", ""), img=("../static/media/" + p["thumb"]) if p.get("thumb") else None, vid=vid, text=(p.get("text") or "")[:240],
        region=p.get("region", ""), media=p.get("media_types", "")))
print("reports", len(rep), flush=True)
# ---- routes (centerlines averaged by latitude bins)
def route(ways, bin_m=120.0, lat_range=None):
    P = np.array([loc(lo, la) for w in ways for lo, la in w]); 
    if not len(P): return []
    order = np.argsort(P[:, 1]); P = P[order]; b = np.floor(P[:, 1]/bin_m); out = []
    for k in np.unique(b): s = P[b == k]; out.append([float(s[:, 0].mean()), float(s[:, 1].mean())])
    return out[::-1] if out[0][1] < out[-1][1] else out
raw = json.load(open(f"{OUT}/../../../v3d/cache/routes_raw.json")) if False else (rj("routes_raw.json") or {})
routes = {}
if raw:
    r7 = [w for w in raw["i710"] if all(-118.30 < lo < -118.10 and 33.75 < la < 34.03 for lo, la in w)]
    routes["i710"] = [[round(a, 1), round(b, 1)] for a, b in route(r7)]
    routes["lariver"] = [[round(a, 1), round(b, 1)] for a, b in route(raw["lariver"], 150)]
    print("routes", {k: len(v) for k, v in routes.items()}, flush=True)
wj("vectors.json", dict(origin=dict(E0=E0, N0=N0), gauges=gser, channels=ch, accumulators=acc, sumps=sumps, reports=rep, routes=routes))
print("VECTORS_OK", flush=True)
