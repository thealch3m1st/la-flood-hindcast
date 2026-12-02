# Fetch I-710 and LA River centerlines (OSM Overpass, ODbL) -> routes_raw.json
import json, time, urllib.request, urllib.parse
from common import *
EPS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
H = {"User-Agent": "flood-hindcast-viewer3d/1.0 (research use)"}
def q(query, tries=8):
    for k in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(EPS[k % 2], data=urllib.parse.urlencode({"data": query}).encode(), headers=H), timeout=150); return json.loads(r.read())
        except Exception as e: print("retry", k, str(e)[:80], flush=True); time.sleep(8+4*k)
    return {"elements": []}
LW, LS, LE, LN = -118.75, 33.66, -117.68, 34.38
rt = q(f'[out:json][timeout:120];way["highway"="motorway"]["ref"~"I 710|CA 710"]({LS},{LW},{LN},{LE});out geom;')
rv = q(f'[out:json][timeout:120];(way["waterway"~"river|canal|drain"]["name"~"Los Angeles River"]({LS},{LW},{LN},{LE}););out geom;')
def ways(d): return [[(round(g["lon"], 6), round(g["lat"], 6)) for g in e["geometry"]] for e in d["elements"] if e.get("geometry")]
wj("routes_raw.json", {"i710": ways(rt), "lariver": ways(rv)}); print("ROUTES_OK", len(rt["elements"]), len(rv["elements"]), flush=True)
