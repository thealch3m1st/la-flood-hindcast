import pandas as pd, numpy as np, json
from scipy import stats
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
exec(open(OCEAN / "scripts" / "epoch_lib.py").read())
S=pd.read_csv(f'{R}/series_hourly_master.csv',parse_dates=['time']).set_index('time')
ev=pd.read_csv(f'{R}/quakes/events_used.csv',parse_dates=['time'])
ev=ev[ev.time<'2026-11-28'] if False else ev
pred=S.wl_pred; rate=S.tide_rate
rng=np.random.default_rng(3)
# (1) semidiurnal phase: height percentile within +-7 d window and rising/falling
def pct(t):
    t=t.round('h'); w=pred.loc[t-pd.Timedelta(days=7):t+pd.Timedelta(days=7)]; return float((w<pred.loc[t]).mean()), float(rate.loc[t])
r=[pct(t) for t in ev.time]; ev['tide_pct']=[a for a,b in r]; ev['tide_rate']=[b for a,b in r]
ks=stats.kstest(ev.tide_pct,'uniform'); rising=(ev.tide_rate>0).sum(); bt=stats.binomtest(int(rising),len(ev),0.5)
# Rayleigh test on M2 phase: fit phase from hourly predicted: use lunar-hour phase = (t - epoch) mod 12.4206h
M2=12.4206012
ph=((ev.time-pd.Timestamp('2000-01-01')).dt.total_seconds()/3600/M2%1)*2*np.pi
Rr=np.abs(np.exp(1j*ph).mean()); n=len(ph); p_ray=np.exp(-n*Rr**2)
# fortnightly (spring-neap) phase: 14.7653 d
Sf=14.765294
phf=((ev.time-pd.Timestamp('2000-01-01')).dt.total_seconds()/86400/Sf%1)*2*np.pi
Rf=np.abs(np.exp(1j*phf).mean()); p_rayf=np.exp(-n*Rf**2)
# (2) Ide-style ranking: rank of tidal range (predicted 24h range) on event day among 15 days (event day + 14 preceding days); 1=lowest..15=highest
rng24=S.tide_range24
rk=[]
for t in ev.time:
    d0=t.normalize(); vals=[rng24.loc[d0-pd.Timedelta(days=k)+pd.Timedelta(hours=12)] for k in range(15)]
    rk.append(1+sum(v<vals[0] for v in vals[1:]))
ev['range_rank']=rk
# control ranks from random times (many)
ctl=[]
for _ in range(5000):
    t=pd.Timestamp('2004-01-20')+pd.Timedelta(hours=int(rng.integers(0,24*365*22)))
    d0=t.normalize(); vals=[rng24.loc[d0-pd.Timedelta(days=k)+pd.Timedelta(hours=12)] for k in range(15)]
    ctl.append(1+sum(v<vals[0] for v in vals[1:]))
ctl=np.array(ctl); obs_h=np.bincount(ev.range_rank,minlength=16)[1:16]; exp_h=np.bincount(ctl,minlength=16)[1:16]/len(ctl)*len(ev)
chi=stats.chisquare(obs_h,exp_h*obs_h.sum()/exp_h.sum())
top5=(ev.range_rank>=11).sum(); bt5=stats.binomtest(int(top5),len(ev),(ctl>=11).mean())
out=dict(n_events=int(len(ev)),height_percentile_KS_p=float(ks.pvalue),rising_count=int(rising),rising_binom_p=float(bt.pvalue),M2_rayleigh_R=float(Rr),M2_rayleigh_p=float(p_ray),spring_neap_rayleigh_R=float(Rf),spring_neap_rayleigh_p=float(p_rayf),range_rank_top5_count=int(top5),range_rank_top5_expected=float((ctl>=11).mean()*len(ev)),range_rank_top5_binom_p=float(bt5.pvalue),range_rank_chi2_p=float(chi.pvalue),mean_rank=float(ev.range_rank.mean()),mean_rank_expected_random=float(ctl.mean()))
# solid-earth-tide proxy caveat; also event table
ev.to_csv(f'{R}/quakes/tide_phase_at_event_origin.csv',index=False)
json.dump(out,open(f'{R}/quakes/tide_phase_test.json','w'),indent=1); print(json.dumps(out,indent=1))
fig,ax=plt.subplots(1,3,figsize=(14,3.6))
ax[0].hist(ev.tide_pct,bins=10,range=(0,1),color='C0'); ax[0].axhline(len(ev)/10,color='k',ls='--'); ax[0].set_title(f'LA tide height percentile at quake origin\n(KS p={ks.pvalue:.2f}; flat = no phase preference)',fontsize=9)
ax[1].bar(range(1,16),obs_h,color='C3',label='quakes'); ax[1].plot(range(1,16),exp_h*obs_h.sum()/exp_h.sum(),'k.--',label='random times'); ax[1].set_title(f'Ide-style: rank of tidal range on quake day among 15 days\n(top-5 ranks: {top5} vs {(ctl>=11).mean()*len(ev):.1f} expected, p={bt5.pvalue:.2f})',fontsize=9); ax[1].legend(fontsize=7)
ax[2].hist(np.degrees(phf),bins=12,color='C2'); ax[2].set_title(f'Spring-neap phase at quake origin\nRayleigh p={p_rayf:.2f}',fontsize=9)
plt.tight_layout(); plt.savefig(f'{R}/plots/05_tide_phase_at_quake_origin.png',dpi=110)
