import pandas as pd, numpy as np, json
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from scipy import stats
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
exec(open(OCEAN / "scripts" / "epoch_lib.py").read())
S=load_master()
out={}
cce={n:pd.read_csv(f'{R}/chem/{n}_clean.csv',parse_dates=['time'],index_col='time').resample('1h').mean() for n in ['cce1','cce2']}
# tide phase from LA predicted: phase classes using height (above/below daily median) and rate
S['tide_med']=S.wl_pred.rolling(25,center=True,min_periods=20).median()
def phase(r):
    pass
hi=S.wl_pred>S.tide_med; rising=S.tide_rate>0
S['tphase']=np.select([hi&rising,hi&~rising,~hi&~rising,~hi&rising],['high-flood','high-ebb','low-ebb','low-flood'],'')
rng=S.tide_range24; S['springneap']=np.where(rng>rng.rolling(24*15,center=True,min_periods=100).median(),'spring-ish','neap-ish')
rows=[]
for n,w in [('cce2','46054'),('cce1','46025')]:
    c=cce[n].join(S[[f'{w}_WVHT','tphase','springneap','wl_pred','tide_rate']],how='inner')
    c['Hs']=c[f'{w}_WVHT']
    # remove seasonal cycle per variable (DOY anomaly in units of sd)
    for v in ['SST','SSS','pH_sw','DOXY','NTU','CHL','pCO2_sw']:
        if c[v].notna().sum()>2000:
            a=doy_anom(c[v].dropna()); c[v+'_z']=a
    c['Hs_state']=pd.qcut(c['Hs'],3,labels=['calm(<33%)','mid','big(>67%)'])
    for v in ['SST','SSS','pH_sw','DOXY','NTU','pCO2_sw']:
        if v+'_z' not in c: continue
        for fac in ['tphase','springneap','Hs_state']:
            g=c.groupby(fac,observed=True)[v+'_z']
            kw=stats.kruskal(*[x.dropna().values for _,x in g if len(x.dropna())>30]) if g.ngroups>1 else None
            for k,x in g:
                rows.append(dict(mooring=n,wave_buoy=w,var=v,factor=fac,level=k,n=int(x.notna().sum()),mean_z=float(x.mean()),sem=float(x.std()/np.sqrt(max(1,x.notna().sum()))),kruskal_p=float(kw.pvalue) if kw else None))
T=pd.DataFrame(rows); T.to_csv(f'{R}/chem/chem_by_tide_and_wave_state_CCE.csv',index=False)
print(T[T.level.isin(['high-flood','low-ebb','big(>67%)','calm(<33%)','spring-ish','neap-ish'])].round(3).to_string())
# Plot
fig,ax=plt.subplots(2,3,figsize=(14,7))
for i,fac in enumerate(['tphase','springneap','Hs_state']):
    for j,n in enumerate(['cce2','cce1']):
        a=ax[j,i]; t=T[(T.mooring==n)&(T.factor==fac)]
        for v,col in zip(['SST','SSS','pH_sw','DOXY','NTU'],['C3','C0','C2','C1','C4']):
            d=t[t['var']==v]
            if len(d): a.errorbar(range(len(d)),d.mean_z,d['sem']*1.96,fmt='o-',label=v,color=col,capsize=2,ms=4)
        if len(t): a.set_xticks(range(len(t[t['var']=='SSS']))); a.set_xticklabels(t[t['var']=='SSS'].level,rotation=15,fontsize=8)
        a.axhline(0,color='k',lw=.5); a.set_title(f'{n.upper()} by {fac}',fontsize=9); a.set_ylabel('seasonally-adjusted anomaly (z)')
ax[0,0].legend(fontsize=7)
plt.suptitle('Offshore PMEL OA moorings (nearest long public chem time series): anomaly by LA tide phase, spring/neap and wave state (95% CI). No LA/OC nearshore equivalent found.',fontsize=9)
plt.tight_layout(); plt.savefig(f'{R}/plots/04_chem_by_tide_wave_state_CCE.png',dpi=110)
# storm pulses vs non-storm: CCE2/CCE1 daily anomalies around top runoff storms
q=pd.read_csv(f'{R}/runoff/past_storm_ranking_1995_2026_active_gauges.csv')
q['end']=pd.to_datetime(q.end); q=q[(q.end>='2010-02-01')&(q.end<='2025-02-01')].head(12)
res=[]
for n in ['cce2','cce1']:
    d=cce[n].resample('1D').mean()
    for v in ['SSS','SST','pH_sw','DOXY','NTU','pCO2_sw']:
        if d[v].notna().sum()<500: continue
        z=doy_anom(d[v].dropna())
        for _,r in q.iterrows():
            pre=z.loc[r.end-pd.Timedelta(days=14):r.end-pd.Timedelta(days=5)].mean()
            post=z.loc[r.end-pd.Timedelta(days=2):r.end+pd.Timedelta(days=10)]
            res.append(dict(mooring=n,var=v,storm_end=str(r.end.date()),vol5d_Mm3=r.vol5d_Mm3,pre_z=pre,post_min_z=post.min(),post_max_z=post.max(),post_mean_z=post.mean(),n_post=int(post.notna().sum())))
Rr=pd.DataFrame(res); Rr.to_csv(f'{R}/chem/chem_response_after_runoff_storms_CCE.csv',index=False)
print(Rr.groupby(['mooring','var'])[['pre_z','post_min_z','post_max_z','post_mean_z']].agg(['mean','count']).round(2).to_string())
