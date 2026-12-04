"""Storm-mode trigger check. Prints one JSON line: {"start": bool, "stop": bool, ...}.
start: an NWS flood product (Flood/Flash Flood Watch, Warning or Advisory) is active for Los Angeles County,
       or NWS gridded QPF for the next 24 h is >= 12.7 mm (0.5 in) at any of the check points.
stop:  no such product, QPF next 24 h < 2.5 mm at every point, and (if live mode is running) the last 6 h of
       observed MRMS rain was < 1 mm basin-mean.
Uses api.weather.gov only (no key)."""
import json, re, sys, os, datetime as dt, requests
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import LIVE, UTC, utc, rj
PTS={"Downtown LA":(34.05,-118.25),"Long Beach (I-710)":(33.87,-118.19),"Bell (I-710)":(33.977,-118.17),"Van Nuys":(34.19,-118.45),"Pasadena":(34.15,-118.14)}
S=requests.Session(); S.headers.update({"User-Agent":"la-flood-hindcast storm-mode check (research)","Accept":"application/geo+json"})
def dur_h(s):
    m=re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?",s); return int(m.group(1) or 0)*24+int(m.group(2) or 0)
out=dict(checked_utc=dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"),alerts=[],qpf_24h_mm={},errors=[])
try:
    r=S.get("https://api.weather.gov/alerts/active?area=CA",timeout=30); r.raise_for_status()
    for f in r.json()["features"]:
        p=f["properties"]
        if re.search(r"flood",p.get("event",""),re.I) and "Los Angeles" in (p.get("areaDesc") or ""):
            out["alerts"].append(dict(event=p["event"],headline=p.get("headline"),ends=p.get("ends") or p.get("expires")))
except Exception as e: out["errors"].append(f"alerts: {e}")
now=dt.datetime.now(UTC)
for name,(la,lo) in PTS.items():
    try:
        g=S.get(f"https://api.weather.gov/points/{la},{lo}",timeout=30).json()["properties"]["forecastGridData"]
        q=S.get(g,timeout=30).json()["properties"]["quantitativePrecipitation"]["values"]; tot=0.0
        for v in q:
            t,d=v["validTime"].split("/"); t=utc(t); h=max(dur_h(d),1); end=t+dt.timedelta(hours=h)
            ov=(min(end,now+dt.timedelta(hours=24))-max(t,now)).total_seconds()/3600
            if ov>0 and v["value"]: tot+=v["value"]*ov/h
        out["qpf_24h_mm"][name]=round(tot,1)
    except Exception as e: out["errors"].append(f"qpf {name}: {e}")
qmax=max(out["qpf_24h_mm"].values(),default=0.0)
st=rj(f"{LIVE}/latest_status.json",{}); last6=(st.get("rain") or {}).get("observed_last6h_mm") if st.get("mode")=="live" else None  # replay/old status is not evidence the storm ended
out["qpf_24h_max_mm"]=qmax; out["live_last6h_obs_mm"]=last6
out["start"]=bool(out["alerts"]) or qmax>=12.7
out["stop"]=(not out["alerts"]) and qmax<2.5 and (last6 is None or last6<1.0) and not (out["errors"] and not out["qpf_24h_mm"])
print(json.dumps(out))
