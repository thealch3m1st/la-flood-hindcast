"""Live observations for comparison and nudging: NWPS gauges (stage), USGS IV gauges, NWS local storm reports
(IEM), CHP traffic incidents mentioning flooding. Replay mode reads the archived Dec 1-2 copies instead and only
returns what had been published by 'now'."""
import os, csv, json, re, datetime as dt, numpy as np, requests
from common import LA, utc, log, UTC
S=requests.Session(); S.headers["User-Agent"]="la-flood-hindcast live (research)"
FLAG={"LAAC1","LOFC1","OHBC1"}      # stuck / suspect / tide gauge in Dec 2026 (see post_la FLAG)
def _get(url,**kw):
    try: r=S.get(url,timeout=40,**kw); r.raise_for_status(); return r
    except Exception as e: log("obs fail",url[:90],e); return None
def gauges(ids,now,replay=False,since=None):
    """{id: [(t_utc, stage_m)]} for t<=now."""
    out={}; since=since or now-dt.timedelta(hours=30)
    for gid in ids:
        if gid in FLAG: continue
        if gid.startswith("USGS"):
            site=gid[4:]
            if replay:
                for p in [f for f in os.listdir(f"{LA}/src") if f.startswith("usgs_iv_")]:
                    hdr=None
                    for line in open(f"{LA}/src/{p}"):
                        if line.startswith("#"): continue
                        f=line.rstrip("\n").split("\t")
                        if hdr is None: hdr=f; continue
                        if f[0]!="USGS" or f[1]!=site: continue
                        d=dict(zip(hdr,f)); sk=[k for k in d if k.endswith("_00065")]
                        try: t=dt.datetime.strptime(d["datetime"],"%Y-%m-%d %H:%M").replace(tzinfo=UTC)+dt.timedelta(hours={"PST":8,"PDT":7}.get(d.get("tz_cd"),8)); v=float(d[sk[0]])*0.3048
                        except Exception: continue
                        if since<=t<=now: out.setdefault(gid,[]).append((t,v))
            else:
                r=_get(f"https://waterservices.usgs.gov/nwis/iv/?format=json&sites={site}&parameterCd=00065&startDT={since:%Y-%m-%dT%H:%MZ}")
                if r:
                    for ts in r.json()["value"]["timeSeries"]:
                        for v in ts["values"][0]["value"]:
                            t=utc(v["dateTime"]); x=float(v["value"])
                            if x>-900 and t<=now: out.setdefault(gid,[]).append((t,x*0.3048))
        else:
            if replay:
                p=f"{LA}/src/nwps_{gid}_observed.json"; js=json.load(open(p)) if os.path.exists(p) else None
            else:
                r=_get(f"https://api.water.noaa.gov/nwps/v1/gauges/{gid}/stageflow/observed"); js=r.json() if r else None
            for d in (js or {}).get("data",[]):
                t=utc(d["validTime"]); x=d.get("primary")
                if x is not None and x>-900 and since<=t<=now: out.setdefault(gid,[]).append((t,x*0.3048))
    return {k:sorted(v) for k,v in out.items()}
FLOODWORDS=re.compile(r"flood|water (in|on|over|across)|ponding|stuck in water|swift water|standing water|street flooding|road(way)? flood",re.I)
def reports(now,replay=False,since=None):
    """Flood reports with time<=now: [{id,source,time,lat,lon,text,freeway}]."""
    since=since or now-dt.timedelta(hours=30); out=[]
    if replay:
        for r in csv.DictReader(open(f"{LA}/src/flood_reports.csv")):
            if not r["lat"] or not r["time_utc"]: continue
            t=utc(r["time_utc"])
            if since<=t<=now:
                txt=(r["location_text"]+" "+r["text"]).lower()
                out.append(dict(id=r["report_id"],source=r["source"],time=t,lat=float(r["lat"]),lon=float(r["lon"]),text=r["location_text"][:120],url=r["url"],
                    freeway=any(k in txt for k in ["710","i-5","freeway","fwy","91","110","405","101","105","605","interstate"]),radius_m=min(float(r["location_uncertainty_m"] or 300),300.0)))
        return out
    r=_get(f"https://mesonet.agron.iastate.edu/geojson/lsr.geojson?wfo=LOX&sts={since:%Y%m%d%H%M}&ets={now:%Y%m%d%H%M}")
    for f in (r.json()["features"] if r else []):
        p=f["properties"]
        if not re.search("FLOOD|HEAVY RAIN",p.get("typetext",""),re.I): continue
        if "HEAVY RAIN" in p.get("typetext","").upper() and not FLOODWORDS.search(p.get("remark") or ""): continue
        lon,lat=f["geometry"]["coordinates"]; txt=f'{p.get("city","")}: {p.get("remark") or p.get("typetext")}'
        out.append(dict(id=f'lsr_{p.get("valid")}_{p.get("city","").replace(" ","_")}',source="NWS LSR",time=utc(p["valid"]),lat=lat,lon=lon,text=txt[:160],url="https://mesonet.agron.iastate.edu/lsr/",
            freeway=bool(re.search(r"\b(I-?\d+|SR-?\d+|freeway|fwy|hwy)\b",txt,re.I)),radius_m=300.0))
    r=_get("https://media.chp.ca.gov/sa_xml/sa.xml")
    if r:
        import xml.etree.ElementTree as ET
        try:
            root=ET.fromstring(r.content)
            for c in root.iter("Center"):
                for d in c.iter("Dispatch"):
                    for lg in d.iter("Log"):
                        typ=(lg.findtext("LogType") or "")+" "+" ".join(x.text or "" for x in lg.iter("Details"))
                        if not FLOODWORDS.search(typ): continue
                        ll=(lg.findtext("LATLON") or "").split(":")
                        if len(ll)!=2: continue
                        lat=int(ll[0])/1e6; lon=-int(ll[1])/1e6
                        if not (33.6<lat<34.9 and -119<lon<-117.6): continue
                        out.append(dict(id=f'chp_{lg.get("ID")}',source="CHP",time=now,lat=lat,lon=lon,text=(lg.findtext("Location") or "")[:120]+" - "+(lg.findtext("LogType") or "")[:60],url="https://cad.chp.ca.gov/",freeway=True,radius_m=300.0))
        except Exception as e: log("chp parse",e)
    return out
