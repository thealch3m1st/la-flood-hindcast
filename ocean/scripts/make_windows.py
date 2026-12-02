import pandas as pd, numpy as np
ev=pd.read_csv('quakes/events_M4_declustered.csv',parse_dates=['time'])
ev=ev[ev.time>='2005-01-01'].reset_index(drop=True)
rng=np.random.default_rng(42)
allq=pd.read_csv('quakes/comcat_M3.5_100km_2000on.csv',parse_dates=['time'])
allq['time']=allq.time.dt.tz_localize(None)
big=allq[allq.mag>=4.0].time.values
lo,hi=pd.Timestamp('2005-01-15'),pd.Timestamp('2026-10-15')
ctrl=[]
while len(ctrl)<100:
    t=lo+pd.Timedelta(seconds=int(rng.integers(0,int((hi-lo).total_seconds()))))
    if np.abs((big-np.datetime64(t))/np.timedelta64(1,'D')).min()<14: continue
    if any(abs((t-c).days)<14 for c in ctrl): continue
    ctrl.append(t)
ctrl=sorted(ctrl)
pd.DataFrame({'time':ctrl}).to_csv('quakes/control_times.csv',index=False)
ev[['time','mag','lat','lon','depth','place']].to_csv('quakes/events_used.csv',index=False)
days=set()
for t in list(ev.time)+ctrl:
    for d in pd.date_range((t-pd.Timedelta(days=10)).normalize(),(t+pd.Timedelta(days=3)).normalize()): days.add(d)
for d in pd.date_range('2026-11-14','2026-12-02'): days.add(d)
days=sorted(days)
pd.Series([d.strftime('%Y-%m-%d') for d in days]).to_csv('micro/days_needed.txt',index=False,header=False)
print(len(ev),len(ctrl),len(days))
