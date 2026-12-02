# Fetch OSM buildings + I-710 / LA River centerlines (Overpass, ODbL) into cache, then emit buildings_raw.json (local metres) and routes.json.
import os, sys, json, time, math, urllib.request, urllib.parse, numpy as np
from pyproj import Transformer
from common import *
EPS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
H = {"User-Agent": "flood-hindcast-viewer3d/1.0 (research use)"}
os.makedirs(f"{ROOT}/cache/osm", exist_ok=True)
def q(name, query, tries=8):
    p = f"{ROOT}/cache/osm/{name}.json"
    if os.path.exists(p) and os.path.getsize(p) > 20: return json.load(open(p))
    for k in range(tries):
        ep = EPS[k % len(EPS)]
        try:
            r = urllib.request.urlopen(urllib.request.Request(ep, data=urllib.parse.urlencode({"data": query}).encode(), headers=H), timeout=200)
            b = r.read(); d = json.loads(b); open(p, "wb").write(b); print("got", name, len(d.get("elements", [])), flush=True); return d
        except Exception as e:
            print("retry", name, k, str(e)[:80], flush=True); time.sleep(10+5*k)
    return {"elements": []}
regs = rj("regions.json"); r = regs["cor"]
tf = Transformer.from_crs("EPSG:26911", "EPSG:4326", always_xy=True); tu = Transformer.from_crs("EPSG:4326", "EPSG:26911", always_xy=True)
W, S = tf.transform(r["x0"], r["y0"]-r["ny"]*r["dx"]); E_, N = tf.transform(r["x0"]+r["nx"]*r["dx"], r["y0"])
W -= 0.003; S -= 0.003; E_ += 0.003; N += 0.003
els = []
ny, nx = 14, 2
for j in range(ny):
    for i in range(nx):
        s0 = S+(N-S)*j/ny; s1 = S+(N-S)*(j+1)/ny; w0 = W+(E_-W)*i/nx; w1 = W+(E_-W)*(i+1)/nx
        d = q(f"bld_{j}_{i}", f'[out:json][timeout:180];way["building"]({s0:.5f},{w0:.5f},{s1:.5f},{w1:.5f});out geom qt;')
        els += d["elements"]
print("building ways", len(els), flush=True)
# routes (LA-wide boxes)
LW, LS, LE, LN = -118.75, 33.66, -117.68, 34.38
rt = q("route_i710", f'[out:json][timeout:120];way["highway"="motorway"]["ref"~"I 710|CA 710"]({LS},{LW},{LN},{LE});out geom;')
rv = q("route_lariver", f'[out:json][timeout:120];(way["waterway"~"river|canal|drain"]["name"~"Los Angeles River"]({LS},{LW},{LN},{LE}););out geom;')
def ways(d): return [[(round(g["lon"], 6), round(g["lat"], 6)) for g in e["geometry"]] for e in d["elements"] if e.get("geometry")]
wj("routes_raw.json", {"i710": ways(rt), "lariver": ways(rv)})
# buildings -> local metres + height
z = np.fromfile(f"{OUT}/cor.i16", "<i2").reshape(r["ny"], r["nx"]).astype("float32")*r["scale"]
def zat(E, N):
    j = int((E-r["x0"])/r["dx"]); i = int((r["y0"]-N)/r["dx"])
    return float(z[min(max(i, 0), r["ny"]-1), min(max(j, 0), r["nx"]-1)])
def height(t):
    for k in ("height", "building:height"):
        if k in t:
            try: return float(str(t[k]).split()[0].replace("m", "")), "tag"
            except Exception: pass
    if "building:levels" in t:
        try: return max(float(t["building:levels"]), 1)*3.3+1.0, "levels"
        except Exception: pass
    b = t.get("building", "yes")
    d = {"house": 6.0, "residential": 7.0, "detached": 6.0, "garage": 3.0, "garages": 3.0, "shed": 2.8, "apartments": 12.0, "industrial": 9.0, "warehouse": 10.0, "commercial": 9.0, "retail": 6.5, "church": 10.0, "school": 8.0, "hospital": 18.0, "office": 15.0, "roof": 4.0, "carport": 3.0}
    return d.get(b, 7.0), "default"
out = []; seen = set(); kinds = {"tag": 0, "levels": 0, "default": 0}
for e in els:
    if e["id"] in seen or not e.get("geometry") or len(e["geometry"]) < 4: continue
    seen.add(e["id"]); t = e.get("tags", {})
    pts = [(g["lon"], g["lat"]) for g in e["geometry"]]
    if pts[0] == pts[-1]: pts = pts[:-1]
    if len(pts) < 3: continue
    EN = [tu.transform(lo, la) for lo, la in pts]
    zs = [zat(E, Nn) for E, Nn in EN]
    h, how = height(t); kinds[how] += 1
    out.append([round(h, 1), round(min(zs)-0.2, 2), [round(c, 2) for E, Nn in EN for c in (E-E0, -(Nn-N0))], 1 if t.get("building") in ("house", "detached", "residential", "garage", "shed", "carport", "garages") else 0])
print("buildings", len(out), kinds, flush=True)
json.dump(out, open(f"{ROOT}/cache/buildings_local.json", "w"), separators=(",", ":"))
print("OSM_OK", flush=True)
