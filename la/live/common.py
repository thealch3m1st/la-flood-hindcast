"""Shared helpers for live mode. Paths come from DATA (container mount, default /data)."""
import os, json, datetime as dt, math
DATA=os.environ.get("DATA","/data"); LA=f"{DATA}/la"; LIVE=f"{DATA}/live"
UTC=dt.timezone.utc
try:
    from zoneinfo import ZoneInfo; PT=ZoneInfo("America/Los_Angeles")
except Exception: PT=dt.timezone(dt.timedelta(hours=-8))
def utc(s):
    d=dt.datetime.fromisoformat(str(s).replace("Z","+00:00")); return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
def iso(d): return d.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")
def stamp(d): return d.astimezone(UTC).strftime("%Y%m%dT%H%MZ")
def pt(d): x=d.astimezone(PT); return x.strftime("%b %-d %-I:%M %p ")+(x.tzname() or "PT")
def floor15(d): return d.replace(minute=d.minute//15*15,second=0,microsecond=0)
def rj(p,default=None):
    try: return json.load(open(p))
    except Exception: return default
def wj(p,obj):
    os.makedirs(os.path.dirname(p),exist_ok=True); tmp=p+".tmp"; json.dump(obj,open(tmp,"w"),separators=(",",":")); os.replace(tmp,p)
def log(*a):
    print(dt.datetime.now(UTC).strftime("%H:%M:%SZ"),*a,flush=True)
