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

## Attribution and terms
- MRMS, HRRR, NWS products: NOAA / National Weather Service (public domain, US Government).
- 3DEP elevation: U.S. Geological Survey (public domain).
- Storm-drain inventory: Los Angeles County Public Works GIS (use per County terms; data not redistributed here).
- OpenStreetMap data © OpenStreetMap contributors, ODbL. Basemap tiles: OSM, Esri World Imagery/Topo, CARTO (per provider terms).
- USGS NWIS gauges (public domain); NOAA NWPS.
- Social-media reports: only post URLs and the derived location, time, confidence and depth estimate are kept (`reports/flood_reports_public.csv`). Media belongs to the original posters and is not included.
- Leaflet (BSD-2) is loaded from a CDN by the viewer.

## License
Code: MIT (see LICENSE). Derived report table: CC BY 4.0.
