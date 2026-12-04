# Convert finished solver runs (runs/<dom>_*/frames_8m_15min.npz, float16 depth m) into per-frame RGBA PNGs for the 3D viewer:
#   R = depth (sqrt-quantised, 0..DMAX m), G/B = east/north flow velocity (128 = 0, +-VMAX m/s), A = 255.
# Velocity: uses solver 'u','v' arrays in the npz when present, else derives it from the water-surface slope (Manning, n=0.035). Flagged in index.json.
import os, sys, glob, json, numpy as np
from PIL import Image
from common import *
DMAX, VMAX, MAN_N = 4.0, 4.0, 0.035
def solver_dem(dom):
    I = np.load(f"/inputs/{dom}.npz"); M = json.load(open(f"/inputs/{dom}_meta.json"))
    z = (np.cumsum(I["zq_delta"].astype(np.int32), axis=1).astype(np.uint16)/200.0+float(I["zmin"])).astype(np.float32)
    z[I["nodata"].astype(bool)] = np.nan; return z, M
def pool4(z, ny, nx):
    H, W = z.shape; zz = np.full((ny*4, nx*4), np.nan, np.float32); zz[:H, :W] = z
    b = zz.reshape(ny, 4, nx, 4); cnt = np.isfinite(b).sum((1, 3)); s = np.nansum(b, (1, 3))
    return np.where(cnt > 0, s/np.maximum(cnt, 1), np.nan)
def box3(a):
    p = np.pad(a, 1, mode="edge"); return sum(p[i:i+a.shape[0], j:j+a.shape[1]] for i in range(3) for j in range(3))/9
idx = rj("water_index.json", {"domains": {}}) if False else {"domains": {}}
old = json.load(open(f"{OUT}/water/index.json")) if os.path.exists(f"{OUT}/water/index.json") else {"domains": {}}
idx = old
for rd in sorted(glob.glob("/runs/*_*")):
    name = os.path.basename(rd); dom = name.split("_")[0]
    fz = f"{rd}/frames_8m_15min.npz"
    if name.startswith("_") or not os.path.exists(f"{rd}/run.json") or not os.path.exists(fz) or dom not in ("bell", "nlb"): continue
    outd = f"{OUT}/water/{name}"
    rj_ = json.load(open(f"{rd}/run.json")); stamp = os.path.getmtime(fz)
    D = idx["domains"].setdefault(dom, {})
    if os.path.exists(f"{outd}/done.json") and json.load(open(f"{outd}/done.json")).get("stamp") == stamp: continue
    print("convert", name, flush=True); os.makedirs(outd, exist_ok=True)
    F = np.load(fz); fr = F["frames"].astype(np.float32); T, ny, nx = fr.shape
    has_uv = "u" in F.files and "v" in F.files
    z2, M = solver_dem(dom); z8 = pool4(z2, ny, nx); tr = M["transform"]; dx = 8.0; dy = abs(tr[4])*4
    z8f = np.where(np.isfinite(z8), z8, np.nanmin(z8))
    for t in range(T):
        h = np.nan_to_num(fr[t], nan=0.0); h[h < 0.004] = 0
        if has_uv: u = F["u"][t].astype(np.float32); v = F["v"][t].astype(np.float32)
        else:
            eta = box3(z8f+h); gy, gx = np.gradient(eta, dy, dx)       # d/drow (south), d/dcol (east)
            Sx, Sn = -gx, gy                                          # downhill east, north components
            S = np.hypot(Sx, Sn)+1e-9; sp = np.where(h > 0.01, np.clip(h**(2/3)*np.sqrt(np.minimum(S, 0.5))/MAN_N, 0, VMAX), 0)
            u = sp*Sx/S; v = sp*Sn/S
        img = np.zeros((ny, nx, 4), np.uint8)
        img[..., 0] = np.clip(np.sqrt(np.minimum(h, DMAX)/DMAX)*255+0.5, 0, 255)
        img[..., 1] = np.clip(128+u/VMAX*127, 0, 255); img[..., 2] = np.clip(128+v/VMAX*127, 0, 255); img[..., 3] = 255
        Image.fromarray(img, "RGBA").save(f"{outd}/f{t:03d}.png", compress_level=6)
    vol = [round(float(np.nansum(np.nan_to_num(fr[t]))*64.0)) for t in range(T)]; peak = int(np.argmax(vol))
    json.dump({"stamp": stamp}, open(f"{outd}/done.json", "w"))
    D.update(dict(x0=tr[2], y0=tr[5], dx=dx, dy=dy, nx=nx, ny=ny))
    D.setdefault("runs", [])
    D["runs"] = [r for r in D["runs"] if r["id"] != name] + [dict(id=name, label=rj_.get("label") or name.replace("_", " "), frames=T, t0=(rj_.get("frames_t0_utc") or "2026-12-01T12:00Z").replace("Z", ":00Z") if rj_.get("frames_t0_utc") else "2026-12-01T12:00:00Z", dtMin=15, dmax=DMAX, vmax=VMAX,
        flow="solver" if has_uv else "derived from water-surface slope (Manning n=0.035), not solver output", hmax=float(fr.max()), vol=vol, peak=peak, stamp=int(stamp), tier=rj_.get("args", {}).get("tier"), pump=rj_.get("args", {}).get("pump"),
        status="finished", volRain=rj_.get("vol_rain_m3"), volStored=rj_.get("vol_stored_m3"))]

# ---- LA-wide runs (la_*): depth_100m_15min.npz (105,710,914; 10 m block means) + uv_200m_15min.npz (u east, v north; UTM grid, solver output, 0 where depth<1 cm).
def la_acc(rd, nT):
    import re
    try: meta = json.load(open("/la/inputs/meta.json")); S = np.load(f"{rd}/series.npz"); av = S["acc_vol"].astype(np.float64)
    except Exception as e: print("no acc series", e); return None
    keys = {"sepulveda": r"sepulveda", "hansen": r"hansen", "whittier": r"whittier", "santafe": r"santa\s*fe"}; out = {}
    for k, pat in keys.items():
        cand = [(i, a) for i, a in enumerate(meta.get("accumulators", [])) if a.get("kind") == "flood_control_basin" and re.search(pat, a.get("name", ""), re.I)]
        if cand: out[k] = [round(float(v)) for v in av[:nT, cand[0][0]]]
    return out or None
for rd in sorted(glob.glob("/runs/la_*")):
    name = os.path.basename(rd); fz = f"{rd}/depth_100m_15min.npz"; fu = f"{rd}/uv_200m_15min.npz"
    if not (os.path.exists(f"{rd}/run.json") and os.path.exists(fz) and os.path.exists(fu)): continue
    stamp = max(os.path.getmtime(fz), os.path.getmtime(fu)); outd = f"{OUT}/water/{name}"
    if os.path.exists(f"{outd}/done.json") and json.load(open(f"{outd}/done.json")).get("stamp") == stamp: continue
    print("convert", name, flush=True); os.makedirs(outd, exist_ok=True)
    fr = np.load(fz)["depth"].astype(np.float32); UV = np.load(fu); T, ny, nx = fr.shape; rj_ = json.load(open(f"{rd}/run.json"))
    for t in range(T):
        h = np.nan_to_num(fr[t], nan=0.0); h[h < 0.004] = 0
        up = lambda a: np.repeat(np.repeat(np.nan_to_num(a.astype(np.float32)), 2, 0), 2, 1)[:ny, :nx]
        u, v = up(UV["u"][t]), up(UV["v"][t])
        img = np.zeros((ny, nx, 4), np.uint8); img[..., 0] = np.clip(np.sqrt(np.minimum(h, DMAX)/DMAX)*255+0.5, 0, 255)
        img[..., 1] = np.clip(128+u/VMAX*127, 0, 255); img[..., 2] = np.clip(128+v/VMAX*127, 0, 255); img[..., 3] = 255
        Image.fromarray(img, "RGBA").save(f"{outd}/f{t:03d}.png", compress_level=6)
    vol = [round(float(np.nansum(np.nan_to_num(fr[t]))*1e4)) for t in range(T)]; json.dump({"stamp": stamp}, open(f"{outd}/done.json", "w"))
    D = idx["domains"].setdefault("la", {}); D.update(dict(x0=342440.0, y0=3800060.0, dx=100.0, dy=100.0, nx=nx, ny=ny, hole=True)); D["runs"] = [r for r in D.get("runs", []) if r["id"] != name] + [dict(
        id=name, label=rj_.get("label") or name.replace("_", " "), frames=T, t0=(rj_.get("frames_t0_utc") or "2026-12-01T12:00Z").replace("Z", ":00Z") if rj_.get("frames_t0_utc") else "2026-12-01T12:00:00Z", dtMin=15, dmax=DMAX, vmax=VMAX, flow="solver (200 m block velocity)", hmax=float(fr.max()), vol=vol, peak=int(np.argmax(vol)), stamp=int(stamp),
        tier=rj_.get("args", {}).get("tier"), pump=rj_.get("args", {}).get("pump"), status="finished", acc=la_acc(rd, T), volRain=rj_.get("vol_rain_m3"), volStored=rj_.get("vol_stored_m3"))]
os.makedirs(f"{OUT}/water", exist_ok=True); json.dump(idx, open(f"{OUT}/water/index.json", "w"), separators=(",", ":")); print("WATER_OK", json.dumps(idx)[:400], flush=True)
