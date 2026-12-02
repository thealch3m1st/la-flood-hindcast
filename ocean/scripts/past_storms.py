import pandas as pd, numpy as np, json
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
R=str(OCEAN)
exec(open(f'{R}/scripts/build_series.py').read().split("if __name__")[0])
q=runoff()
q=q.loc['1995-01-01':'2026-12-01']
cols=['11078000','11087020','11102300','11092450']
names={'11078000':'SantaAna@SantaAna','11087020':'SGR ab WN','11102300':'RioHondo bl WN','11092450':'LA@Sepulveda'}
m3=q[cols]*0.0283168*86400
tot=m3.sum(axis=1,min_count=3)
roll=tot.rolling(5,center=False).sum()   # 5-day volume m3
# greedy top storm windows
r=roll.copy(); res=[]
for _ in range(25):
    t=r.idxmax(); 
    if np.isnan(r.loc[t]): break
    w=slice(t-pd.Timedelta(days=4),t)
    res.append(dict(end=str(t.date()),start=str((t-pd.Timedelta(days=4)).date()),vol5d_Mm3=float(r.loc[t]/1e6),peak_daily_total_cfs=float(q.loc[w,cols].sum(axis=1).max()),**{names[c]+'_peak_cfs':float(q.loc[w,c].max()) for c in cols},**{names[c]+'_vol_Mm3':float(m3.loc[w,c].sum()/1e6) for c in cols}))
    r.loc[t-pd.Timedelta(days=12):t+pd.Timedelta(days=12)]=np.nan
D=pd.DataFrame(res)
# this storm from IV (Nov30 08Z - Dec 2 20Z already ~2.5 d) : use values from storm_summary
S=json.load(open(f'{R}/storm_summary.json'))['runoff']
this=sum(S[c]['volume_m3'] for c in cols)/1e6
D.to_csv(f'{R}/runoff/past_storm_ranking_1995_2026_active_gauges.csv',index=False)
# Named storms
named={'Oct 2004/Jan 2005 (Jan 7-12 2005)':('2005-01-05','2005-01-12'),'Feb 2005':('2005-02-17','2005-02-24'),'Feb 2019':('2019-02-12','2019-02-18'),'Jan 2023':('2023-01-08','2023-01-17'),'Feb 2024 (Feb 4-7 AR)':('2024-02-03','2024-02-09'),'Dec 2010':('2010-12-18','2010-12-23'),'Feb 2017':('2017-02-16','2017-02-23'),'Mar 2011':('2011-03-17','2011-03-23'),'Jan 2008':('2008-01-03','2008-01-08')}
rows=[]
for k,(a,b) in named.items():
    w=slice(a,b); rows.append(dict(storm=k,window=f'{a}..{b}',total_vol_Mm3=float(m3.loc[w].sum().sum()/1e6),peak_daily_total_cfs=float(q.loc[w,cols].sum(axis=1).max()),**{names[c]+'_peak_cfs':float(q.loc[w,c].max()) for c in cols},**{names[c]+'_vol_Mm3':float(m3.loc[w,c].sum()/1e6) for c in cols}))
N=pd.DataFrame(rows); N.to_csv(f'{R}/runoff/named_past_storms_comparison.csv',index=False)
pd.set_option('display.width',250); pd.set_option('display.max_columns',30)
print('THIS STORM IV volume (4 gauges, Nov30-Dec2 20Z) Mm3:',round(this,1),{c:round(S[c]['volume_m3']/1e6,1) for c in cols}, 'peaks',{c:S[c]['peak_cfs'] for c in cols})
print(D[['start','end','vol5d_Mm3','peak_daily_total_cfs']].round(1).to_string())
print(N.round(1).to_string())
# data completeness
print(q[cols].notna().groupby(q.index.year).mean().round(2).T.to_string())
