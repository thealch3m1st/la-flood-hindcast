#!/usr/bin/env python3
"""Build a GitHub Pages-sized static copy of the 2D and 3D viewers.

Reads a full viewer tree (the running site layout: index.html, data/, static/,
3d/data/, 3d/app.js) and writes a downsampled tree under docs/ that stays well
under GitHub's file-size limits. Third-party media, post text, and host details
are stripped. Our own landing-page figures are copied from --assets if given.

Typical use, from a checkout, after downloading the live viewer to ./viewer-export:

    python scripts/prep_pages.py --src ./viewer-export --dst docs --assets docs/assets
"""
from __future__ import annotations

import argparse, json, os, re, shutil, struct, sys
from pathlib import Path

import numpy as np
from PIL import Image

# UTM 11N origin used by the 3D viewer
E0, N0 = 390000.0, 3755000.0
DROP_REPORT = {"text", "img", "vid", "media", "media_urls", "media_url"}
KEEP_REPORT_GEOJSON = {
    "report_id", "source", "url", "time_utc", "time_pst", "author", "report_kind",
    "location_text", "location_method", "location_confidence", "location_uncertainty_m",
    "water_depth_est", "depth_basis", "media_types", "notes",
}
HOST_RE = re.compile(
    r"(10\.77\.|192\.168\.|spark-backup|\bomen\b|ControlPath|cm-flood|\.ssh/"
    r"|/home/|/workspace/|/cursor/|/tmp/fh|X_BIO_|ghp_|github_pat_)"
)


def log(*a):
    print(*a, flush=True)


def ensure(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")


def pool2(a: np.ndarray) -> np.ndarray:
    """2x2 mean, truncate odd leftover."""
    ny, nx = (a.shape[0] // 2) * 2, (a.shape[1] // 2) * 2
    b = a[:ny, :nx]
    return b.reshape(ny // 2, 2, nx // 2, 2).mean(axis=(1, 3))


def downsample_i16(src: Path, dst: Path, meta: dict, factor: int, scale: float) -> dict:
    a = np.fromfile(src, "<i2").reshape(meta["ny"], meta["nx"]).astype(np.float32) * meta["scale"]
    for _ in range(int(factor).bit_length() - 1):
        a = pool2(a)
    q = np.clip(np.round(a / scale), -32768, 32767).astype("<i2")
    dst.parent.mkdir(parents=True, exist_ok=True)
    q.tofile(dst)
    out = dict(meta)
    out.update(dx=meta["dx"] * factor, nx=int(q.shape[1]), ny=int(q.shape[0]), scale=scale,
               zmin=float(a.min()), zmax=float(a.max()))
    return out


def resize_jpeg(src: Path, dst: Path, max_edge: int, quality: int) -> tuple[int, int]:
    im = Image.open(src).convert("RGB")
    w, h = im.size
    if max(w, h) > max_edge:
        im.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
    return im.size


def downsample_png(src: Path, dst: Path, factor: int) -> tuple[int, int]:
    im = Image.open(src)
    w, h = im.size
    if factor > 1:
        im = im.resize((max(1, w // factor), max(1, h // factor)), Image.Resampling.NEAREST)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "PNG", compress_level=7)
    return im.size


def in_buffer(wx: float, wz: float, boxes: list[tuple[float, float, float, float]]) -> bool:
    return any(x0 <= wx <= x1 and z0 <= wz <= z1 for x0, z0, x1, z1 in boxes)


def domain_box(d: dict, pad: float) -> tuple[float, float, float, float]:
    # water domains: x0,y0 UTM of top-left, dx, dy, nx, ny
    e0, n1 = d["x0"], d["y0"]
    e1 = e0 + d["nx"] * d["dx"]
    n0 = n1 - d["ny"] * d["dy"]
    wx0, wx1 = e0 - E0 - pad, e1 - E0 + pad
    # world z: wz = N0 - N, so north (larger N) is smaller wz
    wz0, wz1 = N0 - n1 - pad, N0 - n0 + pad
    return (wx0, min(wz0, wz1), wx1, max(wz0, wz1))


def reduce_buildings(src_dir: Path, dst_dir: Path, water: dict, keep_pad_m: float = 700.0) -> dict:
    idx = json.loads((src_dir / "index.json").read_text())
    # Keep buildings only near published flood domains so the Pages payload stays lean.
    boxes = [domain_box(d, keep_pad_m) for d in water.get("domains", {}).values()]
    tiles = {}
    kept_b = kept_v = src_v = 0
    ensure(dst_dir)
    for key, nv in idx["tiles"].items():
        raw = (src_dir / f"{key}.bin").read_bytes()
        n = struct.unpack_from("<I", raw, 0)[0]
        src_v += n
        # each vert: i16 x,y,z + u8 k + u8 hash
        verts = np.frombuffer(raw, dtype=np.int16, offset=4, count=n * 4).reshape(n, 4)
        tx, ty = map(int, key.split("_"))
        ox = idx["ox"] + tx * idx["tile"]
        oz = idx["oz"] + ty * idx["tile"]
        if n < 3:
            continue
        xyz = verts[:, :3].astype(np.float32)
        xs, zs = ox + xyz[:, 0] * idx["xs"], oz + xyz[:, 2] * idx["xs"]
        ntri = n // 3
        used = np.zeros(ntri, dtype=bool)
        for t in range(ntri):
            sl = slice(t * 3, t * 3 + 3)
            cx, cz = float(xs[sl].mean()), float(zs[sl].mean())
            if in_buffer(cx, cz, boxes):
                used[t] = True
        if not used.any():
            continue
        sel = np.repeat(used, 3)
        outv = verts[sel]
        nv_out = int(outv.shape[0])
        buf = bytearray(4 + nv_out * 8)
        struct.pack_into("<I", buf, 0, nv_out)
        buf[4:] = outv.tobytes()
        (dst_dir / f"{key}.bin").write_bytes(buf)
        tiles[key] = nv_out
        kept_v += nv_out
        kept_b += 1
    out = dict(idx)
    out["tiles"] = tiles
    out["count"] = int(round(idx.get("count", 0) * (kept_v / src_v))) if src_v else 0
    out["pages_note"] = (
        f"reduced for GitHub Pages: all buildings within {int(keep_pad_m)} m of published flood domains; "
        f"{kept_b} tiles, {kept_v} of {src_v} vertices"
    )
    dump(dst_dir / "index.json", out)
    log("buildings", kept_b, "tiles", kept_v, "of", src_v, "verts")
    return out


def scrub_reports(reports: list) -> list:
    out = []
    for r in reports:
        if not isinstance(r, dict):
            continue
        q = {k: v for k, v in r.items() if k not in DROP_REPORT}
        out.append(q)
    return out


def scrub_geojson(src: Path, dst: Path) -> None:
    g = json.loads(src.read_text())
    for f in g.get("features", []):
        p = f.get("properties") or {}
        f["properties"] = {k: p[k] for k in KEEP_REPORT_GEOJSON if k in p}
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(g, separators=(",", ":")), encoding="utf-8")


def static_status(src: Path | None) -> dict:
    # A frozen, host-free snapshot of published runs. No live GPU, no log tails.
    runs = [
        {"name": "bell_t2_p50_mrms", "domain": "bell", "tier": 2, "pump_pct": 50, "rain": "mrms", "status": "done"},
        {"name": "nlb_t2_p50_mrms", "domain": "nlb", "tier": 2, "pump_pct": 50, "rain": "mrms", "status": "done"},
        {"name": "bell_t1_p50_mrms", "domain": "bell", "tier": 1, "pump_pct": 50, "rain": "mrms", "status": "done"},
    ]
    if src and src.exists():
        raw = json.loads(src.read_text())
        for s in raw.get("scenarios") or []:
            for r in runs:
                if r["name"] == s.get("name") and s.get("status") == "done":
                    for k in ("sim_h", "pct", "wall_s", "mass_error_m3", "steps", "hmax_m"):
                        if k in s:
                            r[k] = s[k]
        updated = raw.get("updated_utc")
    else:
        updated = None
    return {
        "updated_utc": updated,
        "storm_window": "Dec 1 4:00 AM – Dec 2 6:00 AM PST (26 h)",
        "all_done": False,
        "note": "Static snapshot for GitHub Pages. Live GPU progress is not published here. Bell and North Long Beach tier-2 / 50% pump runs are included; other scenarios remain in the research queue.",
        "scenarios": runs,
    }


def patch_map_html(text: str) -> str:
    text = text.replace('href="3d/index.html"', 'href="../3d/"')
    if 'href="../"' not in text and "I-710 flood hindcast" in text:
        text = text.replace(
            "<h2>I-710 flood hindcast · Dec 1 4 AM – Dec 2 6 AM PST</h2>",
            "<h2>I-710 flood hindcast · Dec 1 4 AM – Dec 2 6 AM PST</h2>"
            '<p style="margin:0 0 8px"><a href="../">← project page</a></p>',
        )
    text = text.replace("pollStatus();setInterval(pollStatus,5000);", "pollStatus();")
    text = text.replace("auto-refresh 5 s", "published snapshot")
    gpu = "GPU ${g.name||''}: <b>${g.util_pct??'?'}%</b> util"
    if gpu in text:
        # drop through the trailing <br>
        i = text.index(gpu)
        j = text.index("<br>", i) + 4
        text = text[:i] + "${S.note?S.note+'<br>':''}" + text[j:]
    out = []
    for line in text.splitlines(True):
        if "TRITON cross-check" in line:
            out.append(' if(S.triton)h+=`<div class="sc"><b>TRITON cross-check</b> — ${S.triton.status||""}</div>`;' + ("\n" if line.endswith("\n") else ""))
        else:
            out.append(line)
    return "".join(out)


def patch_3d_html(text: str) -> str:
    text = text.replace('href="../index.html"', 'href="../map/"')
    if 'href="../"' not in text:
        text = text.replace(
            'LA storm hindcast · 3D <a href="../map/">← 2D map</a>',
            'LA storm hindcast · 3D <a href="../">project</a> · <a href="../map/">2D map</a>',
        )
    return text


def copy_tree_filtered(src: Path, dst: Path, skip_name=None):
    skip_name = skip_name or (lambda p: False)
    for p in src.rglob("*"):
        if p.is_dir():
            continue
        rel = p.relative_to(src)
        if skip_name(rel):
            continue
        q = dst / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)


def scrub_strings(obj):
    if isinstance(obj, dict):
        return {k: scrub_strings(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub_strings(v) for v in obj]
    if isinstance(obj, str) and HOST_RE.search(obj):
        return "[removed]"
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, type=Path, help="downloaded viewer root (data/, static/, 3d/)")
    ap.add_argument("--dst", required=True, type=Path, help="docs/ output")
    ap.add_argument("--repo", type=Path, default=None, help="code checkout (for viewer HTML). Default: parent of docs/")
    ap.add_argument("--assets", type=Path, default=None, help="already-built landing-page images")
    ap.add_argument("--nlb-water-factor", type=int, default=2, help="spatial downsample of NLB 3D water frames")
    args = ap.parse_args()
    src, dst = args.src, args.dst
    repo = args.repo or dst.parent
    ensure(dst)
    # Rebuild derived viewer trees from scratch so stale building tiles cannot accumulate.
    for sub in ("3d", "map"):
        pth = dst / sub
        if pth.exists():
            shutil.rmtree(pth)


    # ---- 3D terrain / imagery / rain
    d3s, d3d = src / "3d" / "data", dst / "3d" / "data"
    ensure(d3d)
    regs = json.loads((d3s / "regions.json").read_text())
    cor = downsample_i16(d3s / "cor.i16", d3d / "cor.i16", regs["cor"], 2, 0.02)
    la = downsample_i16(d3s / "la.i16", d3d / "la.i16", regs["la"], 2, 0.12)
    # imagery: shrink overviews and corridor tiles (texture is stretched to tile metres)
    img_in, img_out = d3s / "img", d3d / "img"
    ensure(img_out)
    ow, oh = resize_jpeg(img_in / "cor_overview.jpg", img_out / "cor_overview.jpg", 2000, 72)
    lw, lh = resize_jpeg(img_in / "la_overview.jpg", img_out / "la_overview.jpg", 1800, 72)
    ntx, nty = int(regs["cor"]["img"]["ntx"]), int(regs["cor"]["img"]["nty"])
    for ty in range(nty):
        for tx in range(ntx):
            p = img_in / f"cor_{tx}_{ty}.jpg"
            if p.exists():
                resize_jpeg(p, img_out / p.name, 384, 70)
        if ty % 5 == 0:
            log("img row", ty, "/", nty)
    cor["img"] = dict(regs["cor"]["img"])
    cor["img"]["overview"] = dict(w=ow, h=oh, res=cor["img"]["overview"]["res"] * (regs["cor"]["img"]["overview"]["w"] / ow))
    cor["name"] = "I-710 corridor, 10 m 3DEP lidar DEM (Pages downsample of 5 m)"
    la["img"] = dict(overview=dict(w=lw, h=lh, res=la["dx"]))
    la["name"] = "LA basin, 60 m 3DEP 1/3 arc-sec (Pages downsample of 30 m)"
    dump(d3d / "regions.json", {"cor": cor, "la": la})
    shutil.copy2(d3s / "rain.u8", d3d / "rain.u8")
    shutil.copy2(d3s / "rain.json", d3d / "rain.json")

    # vectors: strip media and post text
    vec = json.loads((d3s / "vectors.json").read_text())
    if "reports" in vec:
        vec["reports"] = scrub_reports(vec["reports"])
    dump(d3d / "vectors.json", scrub_strings(vec))
    if (d3s / "routes_raw.json").exists():
        # not referenced by the app; skip to save bytes
        pass

    # water
    wsrc, wdst = d3s / "water", d3d / "water"
    widx = json.loads((wsrc / "index.json").read_text())
    # keep Bell at full frame size; downsample NLB spatially
    for dom, D in list(widx["domains"].items()):
        new_runs = []
        for run in D.get("runs", []):
            rid = run["id"]
            sdir, odir = wsrc / rid, wdst / rid
            if not sdir.exists():
                log("missing run", rid)
                continue
            factor = args.nlb_water_factor if dom == "nlb" else 1
            ensure(odir)
            frames = sorted(sdir.glob("f*.png"))
            nx = ny = None
            for fp in frames:
                w, h = downsample_png(fp, odir / fp.name, factor)
                nx, ny = w, h
            if factor > 1:
                D = dict(D)
                D["dx"] = D["dx"] * factor
                D["dy"] = D["dy"] * factor
                D["nx"] = nx
                D["ny"] = ny
                widx["domains"][dom] = D
            new_runs.append(run)
            log("water", rid, "frames", len(frames), "factor", factor)
        widx["domains"][dom]["runs"] = new_runs
    dump(wdst / "index.json", widx)

    reduce_buildings(d3s / "bld", d3d / "bld", widx)

    # 3D html + bundle
    app_src = src / "3d" / "app.js"
    if not app_src.exists():
        app_src = repo / "viewer" / "3d" / "app.js"
    if app_src.exists():
        ensure(dst / "3d")
        shutil.copy2(app_src, dst / "3d" / "app.js")
        mp = src / "3d" / "app.js.map"
        # skip sourcemap (and any absolute paths it may contain)
    html3 = (repo / "viewer3d" / "web" / "index.html").read_text(encoding="utf-8")
    (dst / "3d" / "index.html").write_text(patch_3d_html(html3), encoding="utf-8")

    # ---- 2D map
    mdst, mdata, mstatic = dst / "map", dst / "map" / "data", dst / "map" / "static"
    ensure(mdata)
    ensure(mstatic)
    html2 = (repo / "viewer" / "index.html").read_text(encoding="utf-8")
    (mdst / "index.html").write_text(patch_map_html(html2), encoding="utf-8")

    # copy 2D data, skip nothing essential; recompress large pngs slightly if needed
    def skip2d(rel: Path) -> bool:
        s = str(rel).replace("\\", "/")
        return s.startswith("media/") or "/media/" in s

    copy_tree_filtered(src / "data", mdata, skip2d)
    for p in (src / "static").iterdir() if (src / "static").exists() else []:
        if p.name == "media" or p.is_dir() and p.name == "media":
            continue
        if p.is_dir():
            continue
        if p.name == "flood_reports.geojson":
            scrub_geojson(p, mstatic / p.name)
        elif p.suffix.lower() == ".js":
            # keep la.js only if it has no host leaks; spark() is a sparkline helper
            txt = p.read_text(encoding="utf-8", errors="replace")
            if HOST_RE.search(txt):
                log("skip static js with host pattern", p.name)
                continue
            (mstatic / p.name).write_text(txt, encoding="utf-8")
        else:
            shutil.copy2(p, mstatic / p.name)

    # scrub 2d index/scorecard and write static status
    idxp = mdata / "index.json"
    if idxp.exists():
        dump(idxp, scrub_strings(json.loads(idxp.read_text())))
    scp = mdata / "scorecard.json"
    if scp.exists():
        dump(scp, scrub_strings(json.loads(scp.read_text())))
    dump(mdata / "status.json", static_status(src / "data" / "status.json"))

    # landing assets: leave existing docs/assets if --assets points there
    if args.assets and args.assets.exists() and args.assets.resolve() != (dst / "assets").resolve():
        ensure(dst / "assets")
        for p in args.assets.glob("*"):
            if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".svg", ".webp"}:
                shutil.copy2(p, dst / "assets" / p.name)

    (dst / ".nojekyll").write_text("", encoding="utf-8")

    # size report
    total = nbig = nfiles = 0
    biggest = []
    for p in dst.rglob("*"):
        if not p.is_file():
            continue
        nfiles += 1
        sz = p.stat().st_size
        total += sz
        if sz > 90 * 1024 * 1024:
            nbig += 1
            log("OVER 90MB", p, sz)
        biggest.append((sz, str(p.relative_to(dst))))
    biggest.sort(reverse=True)
    log("PAGES_OK", nfiles, "files", f"{total/1e6:.1f} MB")
    for sz, rel in biggest[:15]:
        log(f"  {sz/1e6:7.2f} MB  {rel}")
    if nbig or total > 500 * 1024 * 1024:
        sys.exit("pages output exceeds size budget")


if __name__ == "__main__":
    main()
