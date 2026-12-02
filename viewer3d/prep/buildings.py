# Overture buildings -> local-metre footprints with heights + base elevation (from the 5 m DEM) -> cache/buildings_local.json (input of mesh_buildings.mjs)
import json, numpy as np
from pyproj import Transformer
from common import *
tu = Transformer.from_crs("EPSG:4326", "EPSG:26911", always_xy=True)
r = rj("regions.json")["cor"]; z = np.fromfile(f"{OUT}/cor.i16", "<i2").reshape(r["ny"], r["nx"]).astype("float32")*r["scale"]
src = json.load(open(f"{ROOT}/cache/overture_buildings.json")); print("src", len(src), flush=True)
rings = []; meta = []
for b in src:
    g = b["g"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
    for p in polys:
        ring = p[0][:-1] if p[0][0] == p[0][-1] else p[0]
        if len(ring) < 3 or len(ring) > 80: continue
        rings.append(ring); meta.append(b)
lens = np.array([len(x) for x in rings]); allp = np.array([pt for x in rings for pt in x]); E, N = tu.transform(allp[:, 0], allp[:, 1]); print("pts", len(allp), flush=True)
HOUSE = {"house", "detached", "residential", "garage", "shed", "carport", "garages", "cabin", "semidetached_house", "bungalow", "static_caravan", "greenhouse"}
DEF = {"apartments": 13., "industrial": 9., "warehouse": 10., "commercial": 9., "retail": 6.5, "church": 10., "school": 8., "hospital": 18., "office": 15., "civic": 9., "service": 4., "garage": 3.2, "shed": 2.8, "house": 6., "residential": 7.}
out = []; off = 0; kinds = {"h": 0, "fl": 0, "def": 0}
for ring, b, n in zip(rings, meta, lens):
    e = E[off:off+n]; nn = N[off:off+n]; off += n
    xs = e-E0; zs = -(nn-N0); area = 0.5*abs(np.dot(xs, np.roll(zs, -1))-np.dot(zs, np.roll(xs, -1)))
    if area < 9: continue
    j = np.clip(((e-r["x0"])/r["dx"]).astype(int), 0, r["nx"]-1); i = np.clip(((r["y0"]-nn)/r["dx"]).astype(int), 0, r["ny"]-1); base = float(z[i, j].min())-0.2
    if b["h"]: h = float(b["h"]); kinds["h"] += 1
    elif b["fl"]: h = float(b["fl"])*3.3+1.0; kinds["fl"] += 1
    else: h = DEF.get(b["cls"] or b["st"] or "", 7.0 if area > 60 else 4.5); kinds["def"] += 1
    h = min(max(h, 2.5), 250.0); cls = b["cls"] or b["st"] or ""
    out.append([round(h, 1), round(base, 2), [round(float(c), 2) for c in np.column_stack([xs, zs]).ravel()], 1 if cls in HOUSE else 0])
print("buildings", len(out), kinds, flush=True)
json.dump(out, open(f"{ROOT}/cache/buildings_local.json", "w"), separators=(",", ":")); print("BUILDINGS_PREP_OK", flush=True)
