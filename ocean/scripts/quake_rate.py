import pandas as pd, numpy as np, json
from scipy.optimize import minimize
from scipy import stats
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
R=str(OCEAN)
q=pd.read_csv(f'{R}/quakes/comcat_M1.5_100km_60d.csv',parse_dates=['time']); q['time']=q.time.dt.tz_localize(None)
main=pd.Timestamp('2026-11-28 17:30:29'); mlat,mlon=33.8572,-118.4598
def hav(a,b,c,d):
    p=np.pi/180; x=np.sin((c-a)*p/2)**2+np.cos(a*p)*np.cos(c*p)*np.sin((d-b)*p/2)**2; return 2*6371*np.arcsin(np.sqrt(x))
q['dist_main']=hav(mlat,mlon,q.latitude,q.longitude)
last=q.time.max(); out=dict(catalog_last_event=str(last),n_total_60d=len(q))
# regional background (>25 km from mainshock) daily rates
bg=q[(q.dist_main>25)|(q.time<main)]
bgd=bg.set_index('time').resample('1D').size()
pre=bgd.loc['2026-10-02':'2026-11-27']; 
out['background_M1.5_per_day_Oct2_Nov27_mean_excl_Nov28seq']=float(pre.mean()); 
out['background_daily_counts_Nov28_to_last']={str(k.date()):int(v) for k,v in bgd.loc['2026-11-28':].items()}
# Omori fit for aftershocks within 25 km, M>=Mc
for Mc in (2.0,2.5):
    a=q[(q.time>main)&(q.dist_main<25)&(q.mag>=Mc)].copy(); a['t']=(a.time-main).dt.total_seconds()/86400
    def fit(tmax):
        x=a.t[a.t<=tmax].values
        def nll(p):
            lk,lc,pp=p; K,c=np.exp(lk),np.exp(lc)
            if pp<0.3 or pp>2.5: return 1e9
            I=K*((tmax+c)**(1-pp)-c**(1-pp))/(1-pp) if abs(pp-1)>1e-6 else K*np.log((tmax+c)/c)
            return I-np.sum(np.log(K)-pp*np.log(x+c))
        r=minimize(nll,[np.log(len(x)/2),np.log(0.05),1.0],method='Nelder-Mead',options=dict(maxiter=4000,xatol=1e-4,fatol=1e-6)); return r.x
    tr=(pd.Timestamp('2026-12-01 18:00')-main).total_seconds()/86400   # start of main rain (10AM PST)
    tend=(last-main).total_seconds()/86400
    lk,lc,pp=fit(tr); K,c=np.exp(lk),np.exp(lc)
    F=lambda t:K*((t+c)**(1-pp)-c**(1-pp))/(1-pp)
    expct=F(tend)-F(tr); obs=int(((a.t>tr)&(a.t<=tend)).sum())
    # total fit to everything for reference
    out[f'omori_M{Mc}']=dict(fit_window_days=round(tr,2),K=float(K),c=float(c),p=float(pp),n_fit=int((a.t<=tr).sum()),expected_after_rain_start=float(expct),observed_after_rain_start=obs,poisson_p_two_sided=float(min(1,2*min(stats.poisson.cdf(obs,expct),stats.poisson.sf(obs-1,expct)))),window_days_after=round(tend-tr,2))
json.dump(out,open(f'{R}/quakes/aftershock_omori_and_rate_check.json','w'),indent=1,default=str); print(json.dumps(out,indent=1,default=str))
# plot
fig,ax=plt.subplots(2,1,figsize=(13,7),sharex=True)
q2=q[q.time>='2026-11-01']
ax[0].scatter(q2.time,q2.mag,s=6+14*q2.mag**2,c=np.where(q2.dist_main<25,'C3','0.3'),alpha=.6); ax[0].set_ylabel('M (red = within 25 km of Nov 28 M5.0)')
for a_ in ax: a_.axvspan(pd.Timestamp('2026-12-01 18:00'),pd.Timestamp('2026-12-02 03:00'),color='orange',alpha=.2); a_.axvline(main,color='r',ls='--',lw=.8)
dd=q2.set_index('time').resample('1D').size(); ax[1].bar(dd.index+pd.Timedelta(hours=12),dd.values,width=.8,color='C0'); ax[1].set_yscale('log'); ax[1].set_ylabel('M≥1.5 per day (≤100 km LA)')
ax[1].text(0.01,0.9,'Orange = main rain Dec 1 10AM-7PM PST. Red dashed = M5.0 Nov 28 09:30 AM PST (before storm). Last day partial.',transform=ax[1].transAxes,fontsize=8)
plt.tight_layout(); plt.savefig(f'{R}/plots/06_quake_timeline_recent.png',dpi=110)
