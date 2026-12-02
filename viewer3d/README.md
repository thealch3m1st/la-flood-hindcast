# 3D flood viewer

Browser 3D view of the Dec 1–2, 2026 LA storm hindcast: terrain, draped imagery, buildings, channels, rain and simulated flood depth. The app lives in `app/` and is served from `web/index.html` (copy or bundle into `viewer/3d/` next to the 2D Leaflet viewer).

Building footprints and aerial imagery are **not** in this repository. The prep scripts rebuild them. Set `V3D` to a working directory that holds `cache/` and input DEMs (default in the container is `/v`) and `V3D_OUT` to the generated data directory (default `/out`, typically `viewer/3d/data`). `FH_ROOT` should point at the data pack root when scripts need rain or reports.

## Regenerate the derived data

Suggested order, from a Python environment with numpy, rasterio, Pillow, pyproj, netCDF4, shapely and scipy as needed, plus a `node:22` image for the two shell scripts:

1. `python prep/terrain.py` — Int16 heightfields (`cor.i16`, `la.i16`) and `regions.json` from the 3DEP DEM clips (`scripts/dem.py` / `analysis/la_dem.py`).
2. `python prep/imagery.py` — drape USDA NAIP imagery (USGS National Map `USGSImageryOnly` tiles, public domain) onto those grids as JPEGs under `$V3D_OUT/img/`.
3. `python prep/osm.py` and `python prep/routes.py` — OpenStreetMap buildings and I-710 / LA River centerlines via Overpass (© OpenStreetMap contributors, ODbL).
4. Download [Overture Maps](https://docs.overturemaps.org/) building footprints for the corridor and write `cache/overture_buildings.json` as a list of `{g, h, fl, cls, st}` records (`g` is a GeoJSON Polygon/MultiPolygon, `h` height in metres if known, `fl` floor count, `cls`/`st` Overture class/subtype). Then `python prep/buildings.py` and `./mesh.sh` to emit meshes under `$V3D_OUT/bld/`.
5. `python prep/vectors.py` — channels, flood-report points, accumulators, sumps, flyover routes, gauges (needs drain layers and `reports/`).
6. `python prep/water.py` — solver run frames (`runs/<domain>_*/frames_8m_15min.npz`) to RGBA PNG sequences under `$V3D_OUT/water/`.
7. `python prep/rain.py` — MRMS hourly grids; set `MRMS_NC` or `FH_ROOT` so the script can find `rain_observed/mrms_ms_qpe_01h_pass2_LAcounty.nc`.
8. `./bundle.sh` — esbuild-bundles `app/main.js` to `viewer/3d/app.js`. Copy `web/index.html` to `viewer/3d/index.html`.

The 2D viewer’s “3D mode” button (`viewer/index.html`) opens `3d/index.html` beside it. Tests in `test/` drive `http://localhost:8787/3d/index.html`.
