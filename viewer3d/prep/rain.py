# MRMS MultiSensor Pass2 1-h QPE -> hourly mm/h grids for the storm window (Dec 1 12Z .. Dec 2 14Z) as uint8 (0.2 mm/h steps).
import os, netCDF4 as nc, numpy as np, json, datetime as dt
from common import *
NC=os.environ.get("MRMS_NC", os.path.join(os.environ.get("FH_ROOT", "/data"), "rain_observed", "mrms_ms_qpe_01h_pass2_LAcounty.nc"))
d = nc.Dataset(NC); P = d["precip_mm"][:]; lat = d["lat"][:]; lon = d["lon"][:]
t0 = dt.datetime(2026, 11, 30, 8); T0 = dt.datetime(2026, 12, 1, 12)
i0 = int((T0-t0).total_seconds()//3600)+1   # first hour ENDING 13Z covers 12-13Z
n = 26; G = np.nan_to_num(np.ma.filled(P[i0:i0+n], 0), nan=0); G[G < 0] = 0
print("max mm/h", G.max(), "frames", G.shape, flush=True)
Q = np.clip(np.round(G/0.2), 0, 255).astype(np.uint8); Q.tofile(f"{OUT}/rain.u8")
wj("rain.json", dict(nx=len(lon), ny=len(lat), lon0=float(lon[0]), lat0=float(lat[0]), dlon=float(lon[1]-lon[0]), dlat=float(lat[1]-lat[0]), hours=n, scale=0.2, t0="2026-12-01T12:00:00Z",
  note="MRMS MultiSensor QPE 1h Pass2; value = mm/h for the hour starting at t0+k h; row 0 = lat0 (check dlat sign)"))
