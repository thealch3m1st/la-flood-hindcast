from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
"""Build hourly (UTC) master series from local downloads: tide/surge, NDBC waves/SST/pressure, runoff, CCE chem."""
import pandas as pd, numpy as np, glob, gzip, io, os, re
R=str(OCEAN)
def ndbc(st):
    fr=[]
    for f in sorted(glob.glob(f'{R}/waves/hist/{st}_*.txt*')):
        op=gzip.open if f.endswith('.gz') else open
        with op(f,'rt') as fh: txt=fh.read()
        lines=[l for l in txt.splitlines() if l and l.split()[0].isdigit()]
        hdr=[l for l in txt.splitlines() if re.match(r'#?YY',l)][0].lstrip('#').split()
        rows=[l.split() for l in lines]
        if rows and len(rows[0])==len(hdr)+1 and 'mm' not in hdr: hdr=hdr[:4]+['mm']+hdr[4:]
        rows=[(r+[None]*len(hdr))[:len(hdr)] for r in rows]
        df=pd.DataFrame(rows,columns=hdr)
        yc=[c for c in df.columns if c in('YY','YYYY')][0]
        df['time']=pd.to_datetime(dict(year=df[yc].astype(int).where(df[yc].astype(int)>100,df[yc].astype(int)+1900),month=df['MM'].astype(int),day=df['DD'].astype(int),hour=df['hh'].astype(int),minute=df['mm'].astype(int)) if 'mm' in df else dict(year=df[yc].astype(int),month=df['MM'].astype(int),day=df['DD'].astype(int),hour=df['hh'].astype(int)))
        for c in df.columns:
            if c not in ('time',): df[c]=pd.to_numeric(df[c],errors='coerce')
        fr.append(df)
    # realtime2
    rt=f'{R}/waves/ndbc_{st}.txt'
    if os.path.exists(rt):
        t=open(rt).read().splitlines(); hdr=t[0].lstrip('#').split()
        rows=[l.split() for l in t[2:]]
        df=pd.DataFrame(rows,columns=hdr).replace('MM',np.nan)
        df['time']=pd.to_datetime(dict(year=df['YY'].astype(int),month=df['MM'].astype(int),day=df['DD'].astype(int),hour=df['hh'].astype(int),minute=df['mm'].astype(int)))
        for c in df.columns:
            if c!='time': df[c]=pd.to_numeric(df[c],errors='coerce')
        fr.append(df)
    d=pd.concat(fr,ignore_index=True)
    d=d.drop_duplicates('time').sort_values('time').set_index('time')
    for c,bad in [('WVHT',90),('DPD',90),('APD',90),('MWD',990),('PRES',9000),('WTMP',90),('WDIR',990),('WSPD',90)]:
        if c in d: d.loc[d[c]>=bad,c]=np.nan
    keep=[c for c in ['WVHT','DPD','MWD','PRES','WTMP','WSPD'] if c in d]
    return d[keep].resample('1h').mean() if False else d[keep].resample('1h').agg({**{c:'mean' for c in keep},'MWD':'median'} if 'MWD' in keep else 'mean')
def tides():
    wl=[];pr=[]
    for y in range(2003,2027):
        a=pd.read_csv(f'{R}/tides/long/9410660_wl_{y}.csv'); b=pd.read_csv(f'{R}/tides/long/9410660_pred_{y}.csv')
        a.columns=[c.strip() for c in a.columns]; b.columns=[c.strip() for c in b.columns]
        if 'Water Level' in a: wl.append(a[['Date Time','Water Level']].rename(columns={'Water Level':'wl_obs'}))
        if 'Prediction' in b: pr.append(b)
    wl=pd.concat(wl); pr=pd.concat(pr).rename(columns={'Prediction':'wl_pred'})
    for d in (wl,pr): d['time']=pd.to_datetime(d['Date Time'])
    wl=wl.set_index('time')[['wl_obs']]; wl['wl_obs']=pd.to_numeric(wl['wl_obs'],errors='coerce')
    pr=pr.set_index('time')[['wl_pred']]; pr['wl_pred']=pd.to_numeric(pr['wl_pred'],errors='coerce')
    t=wl.join(pr,how='outer'); t['resid']=t.wl_obs-t.wl_pred
    # fix datum drift: remove 30-day running median of residual to keep storm surge (<~1 day) and drop MSL seasonal cycle
    t['resid_anom']=t['resid']-t['resid'].rolling(24*30,center=True,min_periods=24*10).median()
    t['tide_rate']=t.wl_pred.diff()          # m/h, + flooding / - ebbing
    t['tide_range24']=t.wl_pred.rolling(25,center=True,min_periods=20).max()-t.wl_pred.rolling(25,center=True,min_periods=20).min()
    return t
def runoff():
    out={}
    for s in ['11078000','11074000','11087020','11102300','11092450']:
        d=pd.read_csv(f'{R}/runoff/dv_{s}.rdb',sep='\t',comment='#').iloc[1:]
        d=d[d.columns[:4]]; d.columns=['a','site','date','q']; d['q']=pd.to_numeric(d['q'],errors='coerce')
        out[s]=d.set_index(pd.to_datetime(d['date']))['q']
    q=pd.DataFrame(out); q['total']=q[['11078000','11087020','11102300','11092450']].sum(axis=1,min_count=3)
    return q
def pmel(n):
    d=pd.read_csv(f'{R}/chem/pmel_{n}.csv',skiprows=[1],parse_dates=['time'])
    d['time']=d['time'].dt.tz_localize(None)
    return d.set_index('time').drop(columns=['station_id','longitude','latitude'],errors='ignore').apply(pd.to_numeric,errors='coerce')
if __name__=='__main__':
    idx=pd.date_range('2003-01-01','2026-12-03',freq='1h')
    S=tides().reindex(idx)
    for st in ['46222','46221','46025','46054']:
        w=ndbc(st); print(st,w.index.min(),w.index.max(),w.notna().mean().round(2).to_dict())
        w=w.reindex(idx); w.columns=[f'{st}_{c}' for c in w.columns]; S=S.join(w)
    q=runoff(); S['Q_total_cfs']=q['total'].reindex(idx.floor('D')).values
    S['Q_SantaAna']=q['11078000'].reindex(idx.floor('D')).values
    S['Q_RioHondo']=q['11102300'].reindex(idx.floor('D')).values
    S['Q_SGR']=q['11087020'].reindex(idx.floor('D')).values
    S['Q_LA_Sepulveda']=q['11092450'].reindex(idx.floor('D')).values
    S.index.name='time'; S.to_csv(f'{R}/series_hourly_master.csv')
    for n in ['cce1','cce2']:
        p=pmel(n); p.to_csv(f'{R}/chem/{n}_clean.csv'); print(n,p.index.min(),p.index.max(),p.notna().mean().round(2).to_dict())
    print(S.notna().mean().round(2).to_string())
