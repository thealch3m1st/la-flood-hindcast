# LA flood hindcast: Dec 1–2, 2026 storm (I-710 and LA basin)

Hindcast of the Dec 1–2, 2026 Los Angeles storm, focused on the I-710 freeway floods
(North Long Beach and Bell), with an LA-basin-wide run in progress.

- 2-D local-inertial shallow-water solver on the GPU (PyTorch), 2 m lidar DEM for the hot spots
- MRMS 15-min rain (RadarOnly pattern scaled to MultiSensor Pass2 hourly), HRRR as a forecast alternative
- LA County DPW storm-drain inventory (catch basins, mains, channels, pump stations)
- validation against geotagged social-media video, NWS storm reports, CHP/Caltrans closures, USGS/NWPS gauges
- Leaflet viewer with a run-progress panel, served from a container on 127.0.0.1

No data is committed. Everything is re-downloaded by the scripts in `scripts/` (sources listed below).
Status: work in progress. Results are not final and are not a forecast.

## Data sources (re-download)
| Data | Source |
|---|---|
| MRMS QPE (RadarOnly 15-min, MultiSensor Pass2 1-h) | https://noaa-mrms-pds.s3.amazonaws.com/CONUS/ |
| HRRR APCP | NOAA HRRR on AWS (noaa-hrrr-bdp-pds) |
| 3DEP 1 m lidar DEM, 1/3" (10 m) DEM | https://tnmaccess.nationalmap.gov/api/v1/products, https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/ |
| LA County DPW storm drains | https://dpw.gis.lacounty.gov/dpw/rest/services/cityworks/cityworks_swmd/FeatureServer/ |
| OSM motorways | Overpass API |
| NWS storm reports, warning polygons | Iowa Environmental Mesonet |
| Gauges | USGS NWIS IV, NOAA NWPS |
| Social media | X API (post IDs only are kept; media is not redistributed) |


| NDBC wave/met buoys (stdmet historical + realtime) | https://www.ndbc.noaa.gov/data/ |
| CDIP directional wave spectra | https://thredds.cdip.ucsd.edu/ |
| NOAA CO-OPS hourly water level and predictions (Los Angeles, 9410660) | https://api.tidesandcurrents.noaa.gov/api/prod/datagetter |
| USGS NWIS daily and instantaneous discharge | https://waterservices.usgs.gov/nwis/ |
| Nearshore chemistry (CalOOS / SCCOOS ERDDAP) | https://sensors.erddap.caloos.org/erddap/ |
| PMEL California Current Ecosystem moorings (CCE1, CCE2) | https://data.pmel.noaa.gov/pmel/erddap/ |
| USGS ComCat earthquakes | https://earthquake.usgs.gov/fdsnws/event/1/ |
| SCEDC / IRIS seismic waveforms (microseisms) | https://service.scedc.caltech.edu/fdsnws/ |
| USDA NAIP aerial imagery (via USGS National Map tiles) | https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/ |
| Overture Maps buildings | https://docs.overturemaps.org/ |

## Attribution and terms
- MRMS, HRRR, NWS products: NOAA / National Weather Service (public domain, US Government).
- 3DEP elevation: U.S. Geological Survey (public domain).
- Storm-drain inventory: Los Angeles County Public Works GIS (use per County terms; data not redistributed here).
- OpenStreetMap data © OpenStreetMap contributors, ODbL. Basemap tiles: OSM, Esri World Imagery/Topo, CARTO (per provider terms).
- USDA NAIP aerial imagery (public domain) via USGS National Map `USGSImageryOnly` tiles, used by the 3D viewer.
- Overture Maps building footprints: CDLA-Permissive-2.0; OSM-derived portions © OpenStreetMap contributors, ODbL. Derived building meshes are not committed; regenerate with `viewer3d/prep`.
- USGS NWIS gauges (public domain); NOAA NWPS.
- Social-media reports: only post URLs and the derived location, time, confidence and depth estimate are kept (`reports/flood_reports_public.csv`). Media belongs to the original posters and is not included.
- Leaflet (BSD-2) is loaded from a CDN by the viewer.
- NDBC and CO-OPS water level: NOAA (public domain).
- CDIP: Coastal Data Information Program, Scripps Institution of Oceanography.
- CalOOS / SCCOOS nearshore chemistry: Southern California Coastal Ocean Observing System and partners (use per provider terms; data not redistributed here).
- PMEL CCE moorings: NOAA Pacific Marine Environmental Laboratory.
- Earthquake catalog: USGS ComCat (public domain). Waveforms: SCEDC / Caltech and IRIS (use per provider terms; media and miniseed are not redistributed here).



## Methods (summary)

The flood model is a 2-D local-inertial shallow-water solver (`solver/swe_inertial.py`) run on a GPU in PyTorch.
Hot-spot grids (North Long Beach and Bell) are built at 2 m from USGS 3DEP 1 m lidar (`scripts/dem.py`, `scripts/prep_phase2.py`).
Rain is MRMS RadarOnly 15-minute patterns scaled to MultiSensor Pass2 hourly totals; HRRR is an optional forcing.
Storm-drain inlets are treated in tiers: a capacity for each catch basin, a cap from the downstream main, and a reduced outfall when the receiving channel is high. Freeway sumps are point sinks at 0 / 50 / 100 % of an assumed pump capacity.

Validation is against the derived flood-report table (`reports/flood_reports_public.csv`: public post URLs plus derived location, time, confidence and depth only), NWS local storm reports and warning polygons, road closures, and USGS / NWPS gauges. The Leaflet viewer (`viewer/`) plays rain and depth, drain and channel layers, and a live run-progress panel.

An LA-basin 10 m DEM builder lives in `analysis/la_dem.py`. Channel / drain coupling and an LA-wide run are in progress.

The 3D viewer (`viewer3d/`) is a three.js scene of the same storm: terrain, NAIP imagery, Overture/OSM buildings, channels and flood-depth animations. The 2D Leaflet viewer links to it with a “3D mode” button (`viewer/index.html` → `3d/index.html`). Derived meshes and imagery are regenerated by the prep scripts, not committed; see `viewer3d/README.md`.

### Ocean loading and earthquakes

`ocean/scripts/` downloads waves, tides, runoff, nearshore chemistry and microseisms and compares them with earthquakes near Los Angeles (see `ocean/README.md`). Paths default to the repository root, or to `FH_ROOT` if set. Those analysis scripts write into an `ocean/` data directory that is not in this repository; re-download it with the fetch scripts. A companion private repository, `la-flood-hindcast-data`, holds a copy of the data pack, media (not for redistribution), and a manifest of files that are too large for Git LFS.

## How to re-download the data

From a working copy, with a Python environment that has the packages used by each script (numpy, pandas, rasterio, requests, xarray, pygrib, shapely, pyproj, netCDF4, matplotlib, obspy, scipy as needed):

1. `python scripts/dem.py` — 3DEP DEM clips into `terrain/`
2. `python scripts/drains.py` and `python scripts/drains_labasin.py` — LA County DPW storm-drain layers into `drainage/`
3. `python scripts/mrms.py` and `python scripts/forecasts.py` — MRMS and HRRR rain into `rain_observed/` and `forecast/`
4. `python scripts/snapshot.py` and `python scripts/build_reports.py` — NWS products and the derived report table
5. `python scripts/prep_phase2.py` — 2 m solver inputs
6. `ocean/scripts/fetch_ndbc.sh`, `fetch_tides_long.sh`, `fetch_usgs.sh`, and `python ocean/scripts/fetch_caloos.py` — ocean series; then `build_series.py` and the analysis scripts listed in `ocean/README.md`

Large rasters, NetCDF and video are gitignored here. Point `FH_ROOT` at a data checkout (or the private data repository) if it is not laid out next to this code.


## GitHub Pages

A static project site and in-browser copy of the 2D and 3D viewers is published from the `docs/` folder:

https://thealch3m1st.github.io/la-flood-hindcast/

The live Flood Watch page is at `/live/`. It counts down from each modeled crossing UTC versus the current clock, labels past crossings as modeled unless a report confirmed water, and shows pump-scenario agreement rather than a calibrated flood probability. Cycle time, generation time, and first public availability are logged separately; lead-time validation uses first public availability.

That site uses downsampled terrain, reduced buildings, Bell flood frames, a spatially downsampled North Long Beach run, and 100 m LA-wide water frames for the backwater-on and backwater-off 10 m runs, plus LA-wide max-depth layers and scorecards on the 2D map, so the deploy stays well under GitHub’s file-size limits. Isolated 20–60 m cells (including 58 m under Rancho Palos Verdes) are DEM pit artifacts and are marked on the map; they are not real floods. The site does not include third-party videos, thumbnails, or post text; report pins still link to the original posts. Rebuild the derived tree with `python scripts/prep_pages.py` after downloading a full viewer export (see the script’s docstring), then merge any newer LA-wide layers. Landing-page figures are our own stills only. Scorecards and the backwater comparison for the LA-wide runs are in `reports/la/`.

## License
Code: MIT (see LICENSE). Derived report table: CC BY 4.0.
