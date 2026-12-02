import pandas as pd, numpy as np
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
q=pd.read_csv(str(OCEAN / "quakes" / "comcat_M3.5_100km_2000on.csv"),parse_dates=['time'])
q['time']=q['time'].dt.tz_localize(None)
q=q[q.mag>=4.0].sort_values('time').reset_index(drop=True)
# decluster: group events within 5 days and 25 km of the cluster's first event; keep largest
def hav(a,b,c,d):
    R=6371;p=np.pi/180
    x=np.sin((c-a)*p/2)**2+np.cos(a*p)*np.cos(c*p)*np.sin((d-b)*p/2)**2
    return 2*R*np.arcsin(np.sqrt(x))
cl=[];cur=[]
for i,r in q.iterrows():
    if cur and (r.time-q.loc[cur[0],'time']).days<5 and hav(q.loc[cur[0],'latitude'],q.loc[cur[0],'longitude'],r.latitude,r.longitude)<25: cur.append(i)
    else:
        if cur: cl.append(cur)
        cur=[i]
cl.append(cur)
rows=[]
for c in cl:
    sub=q.loc[c]; m=sub.loc[sub.mag.idxmax()]
    rows.append(dict(time=m.time,mag=m.mag,lat=m.latitude,lon=m.longitude,depth=m.depth,place=m.place,n_in_cluster=len(c)))
ev=pd.DataFrame(rows)
ev.to_csv(str(OCEAN / "quakes" / "events_M4_declustered.csv"),index=False)
print(len(q),len(ev)); print(ev.to_string())
