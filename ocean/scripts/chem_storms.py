import pandas as pd, numpy as np, json
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, matplotlib.dates as mdates
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
exec(open(OCEAN / "scripts" / "epoch_lib.py").read())
exec(open(f'{R}/scripts/chem_load.py').read().split("if __name__")[0])
C=load_chem(); S=load_master(); rng=np.random.default_rng(11)
# ============ 1. storm panel
t0,t1=pd.Timestamp('2026-11-27'),pd.Timestamp('2026-12-03')
iv={}
for s in ['11078000','11087020','11102300','11092450']:
    d=pd.read_csv(f'{R}/runoff/iv_{s}.rdb',sep='\t',comment='#').iloc[1:]; d['time']=pd.to_datetime(d['datetime'])+pd.Timedelta(hours=8); iv[s]=pd.Series(pd.to_numeric(d.iloc[:,4],errors='coerce').values,index=d['time']).sort_index()
IV=pd.DataFrame(iv); Qs=IV.sum(axis=1)
rain=pd.read_csv(str(ROOT / "forecast" / "hourly_corridor_mean_timeseries.csv")); rain['time']=pd.to_datetime(rain.valid_hour_end_UTC,format='%Y-%m-%dT%H'); rain=rain.set_index('time')['MRMS_mm']
fig,ax=plt.subplots(8,1,figsize=(12,17),sharex=True)
ax[0].bar(rain.index,rain.values,width=1/24); ax[0].set_ylabel('rain mm/h')
ax[1].plot(Qs.index,Qs,'C1'); ax[1].set_ylabel('sum of 4 USGS gauges\n(cfs)')
d=S.loc[t0:t1]; ax[2].plot(d.index,d.wl_obs,'k',lw=.8); ax[2].plot(d.index,d.wl_pred,'r--',lw=.7); ax[2].set_ylabel('LA tide (m)')
ax[3].plot(S.loc[t0:t1].index,S.loc[t0:t1,'Hs'],label='Hs 46222'); ax[3].set_ylabel('Hs (m)')
ax[4].plot(C['smpier'].loc[t0:t1].index,C['smpier'].loc[t0:t1,'sal'],label='Santa Monica Pier (surface)',color='C0'); ax[4].plot(C['newport'].loc[t0:t1].index,C['newport'].loc[t0:t1,'sal'],label='Newport Pier',color='C1'); ax[4].plot(C['ocmoor'].loc[t0:t1].index,C['ocmoor'].loc[t0:t1,'sal'],label='OC mooring 20 m',color='C2'); ax[4].set_ylabel('salinity'); ax[4].legend(fontsize=7,loc='lower left')
ax[5].plot(C['newport'].loc[t0:t1].index,C['newport'].loc[t0:t1,'pH'],label='Newport Pier (SeaFET ext)',color='C1'); ax[5].plot(C['ocmoor'].loc[t0:t1].index,C['ocmoor'].loc[t0:t1,'pH'],label='OC mooring 20 m',color='C2'); ax[5].set_ylabel('pH (total)'); ax[5].legend(fontsize=7)
ax[6].plot(C['newport'].loc[t0:t1].index,C['newport'].loc[t0:t1,'DO'],label='Newport Pier',color='C1'); ax[6].plot(C['ocmoor'].loc[t0:t1].index,C['ocmoor'].loc[t0:t1,'DO'],label='OC mooring 20 m',color='C2'); ax[6].set_ylabel('DO (mg/L)'); ax[6].legend(fontsize=7)
ax[7].semilogy(C['smpier'].loc[t0:t1].index,C['smpier'].loc[t0:t1,'turb'].clip(lower=.05),label='Santa Monica Pier',color='C0'); ax[7].semilogy(C['newport'].loc[t0:t1].index,C['newport'].loc[t0:t1,'turb'].clip(lower=.05),label='Newport Pier',color='C1'); ax[7].semilogy(C['ocmoor'].loc[t0:t1].index,C['ocmoor'].loc[t0:t1,'turb'].clip(lower=.05),label='OC mooring 20 m',color='C2'); ax[7].set_ylabel('turbidity (NTU, sensors differ)'); ax[7].legend(fontsize=7)
for a in ax: a.axvspan(pd.Timestamp('2026-12-01 18:00'),pd.Timestamp('2026-12-02 03:00'),color='orange',alpha=.15); a.axvspan(pd.Timestamp('2026-12-02 05:00'),pd.Timestamp('2026-12-02 07:00'),color='red',alpha=.12); a.axvline(pd.Timestamp('2026-11-28 17:30'),color='r',lw=.8)
ax[0].set_xlim(t0,t1); ax[7].set_xlabel('UTC')
plt.suptitle('Nearshore chemistry through the Dec 1-2 2026 storm (SCCOOS shore stations, OC San mini-mooring; hourly means, provisional, no QC flags applied)',y=.995,fontsize=10); plt.tight_layout(); plt.savefig(f'{R}/plots/08_storm_chemistry.png',dpi=105); plt.close()
# storm numbers
def base(x,a,b): return x.loc[a:b].median()
out={}
for st,var in [('smpier','sal'),('smpier','turb'),('smpier','chl'),('newport','sal'),('newport','pH'),('newport','DO'),('newport','turb'),('ocmoor','sal'),('ocmoor','pH'),('ocmoor','DO'),('ocmoor','turb'),('ocmoor','temp'),('smpier','temp')]:
    x=C[st][var]; b=base(x,'2026-11-20','2026-11-29'); w=x.loc['2026-11-30 12:00':'2026-12-02 21:00']
    if w.notna().sum()==0: continue
    out[f'{st}_{var}']=dict(baseline_Nov20_29=float(b),storm_min=float(w.min()),storm_min_time=str(w.idxmin()),storm_max=float(w.max()),storm_max_time=str(w.idxmax()),delta_min=float(w.min()-b),delta_max=float(w.max()-b),n_storm_hours=int(w.notna().sum()),last_valid=str(x.dropna().index.max()))
json.dump(out,open(f'{R}/chem/storm_chemistry_summary.json','w'),indent=1); print(json.dumps(out,indent=1)[:5000])
# ============ 2. past storms
Q=pd.read_csv(f'{R}/runoff/past_storm_ranking_1995_2026_active_gauges.csv',parse_dates=['end','start'])
rows=[]
for _,r in Q.iterrows():
    for st,var in [('smpier','sal'),('newport','sal'),('newport','pH'),('newport','DO'),('smpier','turb'),('smpier','temp'),('ocmoor','sal'),('ocmoor','pH'),('ocmoor','DO')]:
        x=C[st][var]; e=r.end
        b=x.loc[e-pd.Timedelta(days=16):e-pd.Timedelta(days=7)]; w=x.loc[e-pd.Timedelta(days=4):e+pd.Timedelta(days=9)]
        if b.notna().sum()<100 or w.notna().sum()<100: continue
        bm=b.median(); 
        rows.append(dict(storm_end=str(e.date()),vol5d_Mm3=r.vol5d_Mm3,site=st,var=var,baseline=bm,window_min=w.min(),window_max=w.max(),d_min=w.min()-bm,d_max=w.max()-bm,hours_below_base_minus_0p5=int(((x.loc[e-pd.Timedelta(days=4):e+pd.Timedelta(days=20)])<bm-0.5).sum()) if var=='sal' else np.nan,n=int(w.notna().sum())))
P=pd.DataFrame(rows); P.to_csv(f'{R}/chem/past_storm_chemistry_response.csv',index=False)
pd.set_option('display.width',200)
for key in [('smpier','sal'),('newport','sal'),('newport','pH'),('newport','DO'),('smpier','turb'),('ocmoor','sal')]:
    p=P[(P.site==key[0])&(P['var']==key[1])].sort_values('vol5d_Mm3',ascending=False)
    print(key,len(p)); print(p.head(8)[['storm_end','vol5d_Mm3','baseline','window_min','window_max','d_min','d_max','hours_below_base_minus_0p5']].round(2).to_string())
# plot scatter
fig,ax=plt.subplots(1,3,figsize=(14,4))
for a,(st,var,lab) in zip(ax,[('smpier','sal','Santa Monica Pier: min salinity change'),('newport','sal','Newport Pier: min salinity change'),('newport','pH','Newport Pier: min pH change')]):
    p=P[(P.site==st)&(P['var']==var)]; a.scatter(p.vol5d_Mm3,p.d_min,c='C0'); 
    for _,r in p.iterrows(): a.annotate(r.storm_end[:7],(r.vol5d_Mm3,r.d_min),fontsize=6)
    a.set_xscale('log'); a.set_xlabel('5-day river volume, 4 active gauges (Mm³)'); a.set_ylabel('Δ vs pre-storm median'); a.set_title(lab,fontsize=9)
    k=f'{st}_{var}'
    if k in out: a.scatter([38.4],[out[k]['delta_min']],c='r',marker='*',s=150,label='Dec 2026 (to Dec 2 21Z, partial)'); a.legend(fontsize=7)
plt.tight_layout(); plt.savefig(f'{R}/plots/09_past_storms_chem_response.png',dpi=105); plt.close()
# ============ 3. baselines by tide phase and wave state (hourly, anomalies vs DOY clim) with day-block bootstrap CI
S['tide_med']=S.wl_pred.rolling(25,center=True,min_periods=20).median(); hi=S.wl_pred>S.tide_med; rising=S.tide_rate>0
S['tphase']=np.select([hi&rising,hi&~rising,~hi&~rising,~hi&rising],['high-flood','high-ebb','low-ebb','low-flood'],'')
rg=S.tide_range24; S['sn']=np.where(rg>rg.rolling(24*15,center=True,min_periods=100).median(),'spring','neap')
S['Hs24max']=S.Hs.rolling(24,min_periods=12).max()
rowsB=[]
specs=[('newport','sal'),('newport','temp'),('newport','pH'),('newport','DO'),('newport','turb'),('newport','chl'),('smpier','sal'),('smpier','temp'),('ocmoor','sal'),('ocmoor','temp'),('ocmoor','pH'),('ocmoor','DO'),('ocmoor','turb'),('ocmoor','chl')]
fig,axs=plt.subplots(3,len(specs)//2+len(specs)%2,figsize=(19,10)); axs=axs.ravel()
facs=[('tphase',['high-flood','high-ebb','low-ebb','low-flood']),('sn',['spring','neap']),('Hs_state',['calm','mid','big'])]
res_plot={}
for st,var in specs:
    x=C[st][var].reindex(S.index)
    if var=='turb': x=np.log10(x.clip(lower=0.05))
    z=doy_anom(x.dropna()).reindex(S.index) if x.notna().sum()>3000 else x-x.mean()
    D=pd.DataFrame({'z':z,'tphase':S.tphase,'sn':S.sn,'Hs24':S.Hs24max,'Ub30':S.Ub30,'logQ':S.logQ}).dropna(subset=['z'])
    D['Hs_state']=pd.qcut(D.Hs24,3,labels=['calm','mid','big']) if D.Hs24.notna().sum()>100 else np.nan
    D['day']=D.index.floor('D')
    for fac,lv in facs:
        for l in lv:
            g=D[D[fac]==l]; 
            if len(g)<50: continue
            # day-block bootstrap
            dm=g.groupby('day').z.agg(['sum','count']); bs=[]
            for _ in range(300):
                ix=rng.integers(0,len(dm),len(dm)); bs.append(dm['sum'].values[ix].sum()/dm['count'].values[ix].sum())
            rowsB.append(dict(site=st,var=var,factor=fac,level=l,n_hours=len(g),n_days=len(dm),mean_z=g.z.mean(),ci_lo=np.percentile(bs,2.5),ci_hi=np.percentile(bs,97.5)))
    # storm-runoff state: logQ > 3.5 (3000 cfs total) in preceding 48h
    D['wet']=np.where(D.logQ.rolling(48,min_periods=24).max()>np.log10(1+5000),'runoff pulse (>5000 cfs, prior 48h)','non-storm')
    for l in ['non-storm','runoff pulse (>5000 cfs, prior 48h)']:
        g=D[D.wet==l]
        if len(g)<50: continue
        dm=g.groupby('day').z.agg(['sum','count']); bs=[]
        for _ in range(300):
            ix=rng.integers(0,len(dm),len(dm)); bs.append(dm['sum'].values[ix].sum()/dm['count'].values[ix].sum())
        rowsB.append(dict(site=st,var=var,factor='storm_state',level=l,n_hours=len(g),n_days=len(dm),mean_z=g.z.mean(),ci_lo=np.percentile(bs,2.5),ci_hi=np.percentile(bs,97.5)))
B=pd.DataFrame(rowsB); B.to_csv(f'{R}/chem/chem_by_tide_wave_storm_state_nearshore.csv',index=False)
B2=B.copy(); B2['sig']=(B2.ci_lo>0)|(B2.ci_hi<0)
print(B2[B2.sig].round(3).to_string())
for a,(st,var) in zip(axs,specs):
    b=B[(B.site==st)&(B['var']==var)]; 
    lab=[];y=[];lo=[];hi_=[]
    for fac,lv in facs+[('storm_state',['non-storm','runoff pulse (>5000 cfs, prior 48h)'])]:
        for l in lv:
            r=b[(b.factor==fac)&(b.level==l)]
            if len(r): lab.append(l.replace('runoff pulse (>5000 cfs, prior 48h)','RUNOFF'));y.append(r.mean_z.iloc[0]);lo.append(r.mean_z.iloc[0]-r.ci_lo.iloc[0]);hi_.append(r.ci_hi.iloc[0]-r.mean_z.iloc[0])
    a.errorbar(range(len(y)),y,[lo,hi_],fmt='o',capsize=2,ms=3); a.axhline(0,color='k',lw=.5); a.set_xticks(range(len(lab))); a.set_xticklabels(lab,rotation=70,fontsize=6); a.set_title(f'{st} {var}',fontsize=8)
for a in axs[len(specs):]: a.axis('off')
plt.suptitle('Nearshore chemistry anomaly (z vs day-of-year climatology) by tide phase, spring/neap, prior-24h max Hs tercile and runoff pulse. 95% CI = day-block bootstrap.',fontsize=9)
plt.tight_layout(); plt.savefig(f'{R}/plots/10_nearshore_chem_by_tide_wave_storm_state.png',dpi=100)
# baseline table
rowsT=[]
for st,D in C.items():
    for c in D.columns:
        x=D[c].dropna()
        if len(x)<200: continue
        yrs=x.groupby(x.index.year).size()
        rowsT.append(dict(site=st,var=c,n_hours=len(x),first=str(x.index.min().date()),last=str(x.index.max().date()),mean=x.mean(),sd=x.std(),p01=x.quantile(.01),p05=x.quantile(.05),median=x.median(),p95=x.quantile(.95),p99=x.quantile(.99),years_with_data=len(yrs)))
pd.DataFrame(rowsT).round(3).to_csv(f'{R}/chem/baseline_stats_nearshore.csv',index=False)
