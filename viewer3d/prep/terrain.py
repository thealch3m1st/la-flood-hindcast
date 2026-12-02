# Build Int16 heightfields: 'cor' (5 m lidar-derived 3DEP, I-710 corridor) and 'la' (30 m, LA basin from 3DEP 1/3 arc-sec tiles).
import os, sys, numpy as np, rasterio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
from common import *
def fill(a):
    a = a.copy(); bad = ~np.isfinite(a)
    if not bad.any(): return a
    x = np.arange(a.shape[1])
    for i in np.where(bad.any(1))[0]:
        g = ~bad[i]
        if g.any(): a[i, bad[i]] = np.interp(x[bad[i]], x[g], a[i, g])
    bad = ~np.isfinite(a)
    for i in np.where(bad.all(1))[0]: a[i] = a[i-1] if i else 0
    return a
def write_region(rid, name, a, x0, y0, dx, scale, extra=None):
    ny, nx = a.shape
    q = np.clip(np.round(a/scale), -32768, 32767).astype("<i2"); q.tofile(f"{OUT}/{rid}.i16")
    m = dict(id=rid, name=name, x0=x0, y0=y0, dx=dx, nx=nx, ny=ny, scale=scale, zmin=float(a.min()), zmax=float(a.max()))
    if extra: m.update(extra)
    regs = rj("regions.json", {}); regs[rid] = m; wj("regions.json", regs); print(rid, m, flush=True)
which = sys.argv[1:] or ["cor", "la"]
if "cor" in which:
    s = rasterio.open(f"{IN}/terrain/dem_3dep_domain_LowerLARiver_710corridor_5m_utm11n.tif")
    a = s.read(1).astype("float32"); a[a < -9000] = np.nan
    print("cor nodata frac", np.isnan(a).mean(), flush=True)
    write_region("cor", "I-710 corridor, 5 m 3DEP lidar DEM", fill(a), s.bounds.left, s.bounds.top, 5.0, 0.01)
if "la" in which:
    W, S, E, N = -118.75, 33.66, -117.68, 34.38
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", "EPSG:26911", W, S, E, N)
    dx = 30.0; x0 = math.floor(x0/dx)*dx; y1 = math.ceil(y1/dx)*dx; nx = int((x1-x0)//dx); ny = int((y1-y0)//dx)
    tr = from_origin(x0, y1, dx, dx); out = np.full((ny, nx), np.nan, np.float32); used = []; missing = []
    for t in ["n34w119", "n34w118", "n35w119", "n35w118"]:
        p = f"/la/dem_src/USGS_13_{t}.tif"
        if not os.path.exists(p): missing.append(t); print("missing", t, flush=True); continue
        with rasterio.open(p) as src:
            tmp = np.full((ny, nx), np.nan, np.float32)
            reproject(rasterio.band(src, 1), tmp, dst_transform=tr, dst_crs="EPSG:26911", resampling=Resampling.average, dst_nodata=np.nan)
        m = np.isnan(out) & ~np.isnan(tmp); out[m] = tmp[m]; used.append(t); print(t, "done", flush=True)
    out[out < -50] = np.nan
    miss_frac = float(np.isnan(out).mean())
    out = np.nan_to_num(out, nan=0.0)   # ocean / missing -> sea level
    write_region("la", "LA basin, 30 m 3DEP 1/3 arc-sec", out, x0, y1, dx, 0.06, dict(tiles_used=used, tiles_missing=missing, nan_frac=miss_frac))
