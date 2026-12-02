# Download USGS NAIP imagery (public domain) and drape it onto the terrain grids as UTM JPEG tiles + overviews.
import os, sys, io, math, numpy as np, urllib.request, concurrent.futures as cf
from PIL import Image
import rasterio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
from common import *
URL = "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}"
H = {"User-Agent": "flood-hindcast-viewer3d/1.0 (research use)"}
CACHE = f"{ROOT}/cache/tiles"
def tile_of(lon, lat, z):
    n = 2**z; return (lon+180)/360*n, (1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n
def get(z, x, y):
    p = f"{CACHE}/{z}/{x}/{y}.jpg"
    if os.path.exists(p): return p
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for k in range(4):
        try:
            b = urllib.request.urlopen(urllib.request.Request(URL.format(z=z, x=x, y=y), headers=H), timeout=30).read()
            open(p, "wb").write(b); return p
        except Exception as e: err = e
    open(p, "wb").write(b""); return p   # empty = unavailable
def mosaic(z, bbox_ll):
    W, S, E, N = bbox_ll
    x0f, y0f = tile_of(W, N, z); x1f, y1f = tile_of(E, S, z)
    x0, x1, y0, y1 = int(x0f), int(x1f), int(y0f), int(y1f)
    jobs = [(z, x, y) for y in range(y0, y1+1) for x in range(x0, x1+1)]
    print("tiles", len(jobs), flush=True)
    with cf.ThreadPoolExecutor(24) as ex: paths = list(ex.map(lambda j: get(*j), jobs))
    arr = np.full(((y1-y0+1)*256, (x1-x0+1)*256, 3), 0, np.uint8); ok = 0
    for (zz, x, y), p in zip(jobs, paths):
        if os.path.getsize(p) == 0: continue
        try: im = np.asarray(Image.open(p).convert("RGB"))
        except Exception: continue
        arr[(y-y0)*256:(y-y0+1)*256, (x-x0)*256:(x-x0+1)*256] = im; ok += 1
    print("tiles ok", ok, "/", len(jobs), flush=True)
    ts = 2*20037508.342789244/2**z
    tr = from_origin(-20037508.342789244 + x0*ts, 20037508.342789244 - y0*ts, ts/256, ts/256)
    return arr, tr
def warp_to(arr, tr, dst_tr, w, h):
    out = np.zeros((h, w, 3), np.uint8)
    for b in range(3):
        o = np.zeros((h, w), np.uint8)
        reproject(np.ascontiguousarray(arr[..., b]), o, src_transform=tr, src_crs="EPSG:3857", dst_transform=dst_tr, dst_crs="EPSG:26911", resampling=Resampling.bilinear)
        out[..., b] = o
    return out
regs = rj("regions.json")
which = sys.argv[1:] or ["cor", "la"]
if "cor" in which:
    r = regs["cor"]; TS = 1280.0; TPX = 640
    ntx = math.ceil(r["nx"]*r["dx"]/TS); nty = math.ceil(r["ny"]*r["dx"]/TS)
    W, S, E, N = transform_bounds("EPSG:26911", "EPSG:4326", r["x0"], r["y0"]-nty*TS, r["x0"]+ntx*TS, r["y0"])
    arr, tr = mosaic(16, (W-0.002, S-0.002, E+0.002, N+0.002))
    res = TS/TPX
    for ty in range(nty):
        for tx in range(ntx):
            dtr = from_origin(r["x0"]+tx*TS, r["y0"]-ty*TS, res, res)
            im = warp_to(arr, tr, dtr, TPX, TPX)
            os.makedirs(f"{OUT}/img", exist_ok=True)
            Image.fromarray(im).save(f"{OUT}/img/cor_{tx}_{ty}.jpg", quality=84, optimize=True)
        print("row", ty, "/", nty, flush=True)
    # overview at 8 m/px
    ow = ntx*TPX//4; oh = nty*TPX//4
    dtr = from_origin(r["x0"], r["y0"], 8.0*1, 8.0*1)
    ow = int(ntx*TS/8); oh = int(nty*TS/8)
    im = warp_to(arr, tr, from_origin(r["x0"], r["y0"], 8.0, 8.0), ow, oh)
    Image.fromarray(im).save(f"{OUT}/img/cor_overview.jpg", quality=85, optimize=True)
    r["img"] = dict(tile=TS, tpx=TPX, ntx=ntx, nty=nty, overview=dict(w=ow, h=oh, res=8.0)); regs["cor"] = r
    del arr
if "la" in which:
    r = regs["la"]
    W, S, E, N = transform_bounds("EPSG:26911", "EPSG:4326", r["x0"], r["y0"]-r["ny"]*r["dx"], r["x0"]+r["nx"]*r["dx"], r["y0"])
    arr, tr = mosaic(13, (W-0.01, S-0.01, E+0.01, N+0.01))
    im = warp_to(arr, tr, from_origin(r["x0"], r["y0"], r["dx"], r["dx"]), r["nx"], r["ny"])
    os.makedirs(f"{OUT}/img", exist_ok=True)
    Image.fromarray(im).save(f"{OUT}/img/la_overview.jpg", quality=86, optimize=True)
    r["img"] = dict(overview=dict(w=r["nx"], h=r["ny"], res=r["dx"])); regs["la"] = r
cur = rj("regions.json", {}); cur.update({k: regs[k] for k in which if k in regs}); wj("regions.json", cur)
print("IMAGERY_OK", flush=True)
