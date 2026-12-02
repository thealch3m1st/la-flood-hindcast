import pandas as pd, numpy as np, glob, json, os
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, matplotlib.dates as mdates
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
R=str(OCEAN); FH=str(ROOT)
T0,T1=pd.Timestamp('2026-11-24'),pd.Timestamp('2026-12-03')
out={}
# ---- tides 6-min
tid={}
for s,n in [('9410660','Los Angeles'),('9410840','Santa Monica'),('9410230','La Jolla'),('9410170','San Diego'),('9411340','Santa Barbara')]:
    a=pd.read_csv(f'{R}/tides/{s}_water_level.csv'); b=pd.read_csv(f'{R}/tides/{s}_predictions.csv')
    a.columns=[c.strip() for c in a.columns]; b.columns=[c.strip() for c in b.columns]
    a['time']=pd.to_datetime(a['Date Time']); b['time']=pd.to_datetime(b['Date Time'])
    d=a.set_index('time')[['Water Level']].rename(columns={'Water Level':'obs'}).join(b.set_index('time')[['Prediction']].rename(columns={'Prediction':'pred'}),how='outer')
    d['obs']=pd.to_numeric(d.obs,errors='coerce'); d['res']=d.obs-d.pred
    # remove pre-storm mean offset (Nov 25-29) so surge is relative to calm baseline
    base=d.loc['2026-11-25':'2026-11-29','res'].median(); d['surge']=d.res-base
    tid[s]=d
    sub=d.loc['2026-11-30':'2026-12-02 20:36']
    out[f'tide_{s}']=dict(name=n,baseline_resid_median_m=round(float(base),3),max_surge_m=round(float(sub.surge.max()),3),max_surge_time_utc=str(sub.surge.idxmax()),min_surge_m=round(float(sub.surge.min()),3),obs_max_m=round(float(sub.obs.max()),3),obs_max_time=str(sub.obs.idxmax()),n=int(sub.obs.notna().sum()))
# ---- runoff IV
iv={}
names={'11078000':'Santa Ana R @ Santa Ana','11074000':'Santa Ana R bl Prado Dam','11087020':'San Gabriel R ab Whittier Narrows','11102300':'Rio Hondo bl Whittier Narrows','11092450':'LA R @ Sepulveda Dam'}
for s in names:
    d=pd.read_csv(f'{R}/runoff/iv_{s}.rdb',sep='\t',comment='#').iloc[1:]
    d['time']=pd.to_datetime(d['datetime'])+pd.Timedelta(hours=8)   # PST -> UTC
    q=pd.to_numeric(d.iloc[:,4],errors='coerce'); iv[s]=pd.Series(q.values,index=d['time']).sort_index()
IV=pd.DataFrame(iv)
vol={}
for s in names:
    x=IV[s].loc['2026-11-30 08:00':'2026-12-02 20:00'].dropna()
    base=IV[s].loc['2026-11-25':'2026-11-29'].median()
    dt=x.index.to_series().diff().dt.total_seconds().fillna(900)
    v=(x*0.0283168*dt).sum(); vb=(base*0.0283168*dt).sum()
    pk=x.idxmax()
    vol[s]=dict(name=names[s],peak_cfs=float(x.max()),peak_time_utc=str(pk),pre_storm_median_cfs=float(base),volume_m3=float(v),volume_above_base_m3=float(v-vb))
    pt=tid['9410660'].loc[pk-pd.Timedelta(minutes=5):pk+pd.Timedelta(minutes=5)]
    # tide state at peak and over next 0-12h
    pred=tid['9410660'].pred
    out_t=pred.loc[pk:pk+pd.Timedelta(hours=12)]
    vol[s]['LA_tide_pred_at_peak_m']=float(pred.reindex([pk.round('6min')]).iloc[0]) if pk.round('6min') in pred.index else None
    vol[s]['LA_tide_pred_range_next12h_m']=[float(out_t.min()),float(out_t.max())]
out['runoff']=vol
# ---- storm-window tide phase at the observed peaks (upstream peak + travel 3-8 h)
pred=tid['9410660'].pred; obs=tid['9410660'].obs
out['tide_at_times']={}
for lab,t in [('Compton Ck peak 21:30Z Dec1','2026-12-01 21:30'),('Rio Hondo peak','2026-12-02 03:15'),('Long Beach burst start 05Z','2026-12-02 05:00'),('Long Beach burst end 07Z','2026-12-02 07:00'),('710 closure 10:52PM PST=06:52Z','2026-12-02 06:52')]:
    t=pd.Timestamp(t).round('6min'); out['tide_at_times'][lab]=dict(pred_m=float(pred.loc[t]),obs_m=float(obs.loc[t]) if t in obs.index and not np.isnan(obs.loc[t]) else None,surge_m=float(tid['9410660'].surge.loc[t]) if not np.isnan(tid['9410660'].surge.loc[t]) else None,rate_m_per_h=float((pred.loc[t+pd.Timedelta(minutes=6)]-pred.loc[t-pd.Timedelta(minutes=6)])/0.2))
# daily highs/lows predicted during storm
p=pred.loc['2026-12-01 12:00':'2026-12-02 12:00']
from scipy.signal import find_peaks
v=p.values; hi,_=find_peaks(v,distance=40,prominence=0.3); lo,_=find_peaks(-v,distance=40,prominence=0.3)
out['LA_tide_extremes_Dec1_12Z_to_Dec2_12Z']=[(str(p.index[i]),'HIGH',float(v[i])) for i in hi]+[(str(p.index[i]),'LOW',float(v[i])) for i in lo]
# inverse barometer + percentile of max level
ap=pd.read_csv(f'{R}/tides/9410660_air_pressure.csv'); ap.columns=[c.strip() for c in ap.columns]; ap['t']=pd.to_datetime(ap['Date Time']); ap=ap.set_index('t')['Pressure']
p0=ap.loc['2026-11-25':'2026-11-29'].median(); ib=(p0-ap)/100.0  # m (1 hPa = 1 cm)
sg=tid['9410660'].surge
j=pd.concat([sg,ib.rename('ib')],axis=1).loc['2026-11-30':'2026-12-02 20:30']
out['inverse_barometer']=dict(baseline_hPa=float(p0),min_hPa=float(ap.loc['2026-11-30':].min()),min_time=str(ap.loc['2026-11-30':].idxmin()),ib_at_min_m=float(ib.loc[ap.loc['2026-11-30':].idxmin()]),surge_at_pressure_min_m=float(sg.loc[ap.loc['2026-11-30':].idxmin()]),max_surge_minus_ib_m=float((j.surge-j.ib).max()),surge_ib_corr=float(j.dropna().corr().iloc[0,1]))
Sm=pd.read_csv(f'{R}/series_hourly_master.csv',parse_dates=['time']).set_index('time')
hist=Sm['wl_obs'].loc[:'2026-11-29'].dropna(); mx=tid['9410660'].obs.loc['2026-11-30':].max()
out['LA_obs_max_vs_2003_2026_hourly']=dict(obs_max_m=float(mx),percentile=float((hist<mx).mean()),n_hours_higher=int((hist>=mx).sum()),record_max_hourly_2003_2026=float(hist.max()),record_time=str(hist.idxmax()))
# ---- waves
W={}
for st in ['092','028','213']:
    f=f'{R}/waves/cdip/storm_{st}.csv'
    if os.path.exists(f): W[st]=pd.read_csv(f,parse_dates=['time']).set_index('time')
for st,w in W.items():
    sub=w.loc['2026-11-30':'2026-12-02 20:00']
    out[f'cdip_{st}']=dict(depth_m=float(w.depth_buoy.iloc[0]),Hs_max=float(sub.Hs.max()),Hs_max_time=str(sub.Hs.idxmax()),Tp_at_max=float(sub.Tp.loc[sub.Hs.idxmax()]),Hs_median_prior_Nov14_28=float(w.loc['2026-11-14':'2026-11-28'].Hs.median()),Ub20_max=float(sub.Ub_rms_20m.max()),Ub66_max=float(sub.Ub_rms_66m.max()),Pb20_max_Pa=float(sub.Pb_rms_20m_Pa.max()),Pb66_max_Pa=float(sub.Pb_rms_66m_Pa.max()),bimod_swell_storm_mean=float(sub.bimod_swell.mean()),bimod_swell_prior_mean=float(w.loc['2026-11-14':'2026-11-28'].bimod_swell.mean()),popp_swell_median=float(sub.popp_swell.median()))
M=pd.concat([pd.read_csv(f,parse_dates=['time']) for f in sorted(glob.glob(f'{R}/micro/hourly/RPV_2026-1*.csv')) if 'nodata' not in open(f).read()]) if glob.glob(f'{R}/micro/hourly/RPV_2026-1*.csv') else None
if M is not None:
    M=M.set_index('time').sort_index(); M=M.loc[~M.index.duplicated()]
    M.to_csv(f'{R}/micro/RPV_storm_hourly.csv')
# ---- rain
rain=pd.read_csv(f'{FH}/forecast/hourly_corridor_mean_timeseries.csv'); rain['time']=pd.to_datetime(rain.valid_hour_end_UTC,format='%Y-%m-%dT%H')
rain=rain.set_index('time')['MRMS_mm']
# ---- quakes
q=pd.read_csv(f'{R}/quakes/comcat_M1.5_100km_60d.csv',parse_dates=['time']); q['time']=q.time.dt.tz_localize(None)
# ---- NDBC SST
S=pd.read_csv(f'{R}/series_hourly_master.csv',parse_dates=['time']).set_index('time')
# ---- plot
fig,ax=plt.subplots(8,1,figsize=(13,19),sharex=True)
lo_,hi_=pd.Timestamp('2026-11-24'),pd.Timestamp('2026-12-03')

ax[0].bar(rain.index,rain.values,width=1/24,color='#3b78c4'); ax[0].set_ylabel('MRMS rain\nmm/h (710 corridor)')
for s,c in zip(['11078000','11087020','11102300','11092450','11074000'],['C0','C1','C2','C3','C4']): ax[1].plot(IV.index,IV[s],label=names[s],color=c,lw=1)
ax[1].set_yscale('symlog',linthresh=100); ax[1].set_ylabel('discharge (cfs)\nUSGS IV'); ax[1].legend(fontsize=7,ncol=2,loc='upper left')
d=tid['9410660']; ax[2].plot(d.index,d.obs,'k',lw=1,label='LA 9410660 observed'); ax[2].plot(d.index,d.pred,'r--',lw=.8,label='predicted'); ax[2].set_ylabel('water level\nm MLLW'); 
a2=ax[2].twinx(); a2.plot(d.index,d.surge,'b',lw=.8,alpha=.7); a2.set_ylabel('surge (blue) m',color='b'); ax[2].legend(fontsize=7,loc='upper left')
for st,c in [('092','C0'),('028','C1'),('213','C2')]:
    if st in W: ax[3].plot(W[st].index,W[st].Hs,color=c,lw=.9,label=f'CDIP {st} Hs')
ax[3].set_ylabel('Hs (m)'); ax[3].legend(fontsize=7,loc='upper left')
if '092' in W:
    ax[4].plot(W['092'].index,W['092'].Tp,'.',ms=2,color='C0'); ax[4].set_ylabel('Tp (s) 092 (dots)')
    b=ax[4].twinx(); b.plot(W['092'].index,W['092'].Pb_rms_20m_Pa/1000,'k',lw=.8); b.set_ylabel('bed pressure rms\nkPa @20 m (black)')
if M is not None:
    ax[5].semilogy(M.index,M.primary,label='primary 0.02-0.1 Hz',lw=.8); ax[5].semilogy(M.index,M.secondary,label='secondary 0.1-0.3 Hz',lw=.8); ax[5].legend(fontsize=7); ax[5].set_ylabel('CI.RPV LHZ\nPSD band power (counts²)')
exec(open(f'{R}/scripts/chem_load.py').read().split("if __name__")[0])
CH=load_chem()
ax[6].plot(CH['smpier'].index,CH['smpier'].sal,label='salinity Santa Monica Pier',color='C0'); ax[6].plot(CH['newport'].index,CH['newport'].sal,label='Newport Pier',color='C1'); ax[6].plot(CH['ocmoor'].index,CH['ocmoor'].sal,label='OC mooring 20 m',color='C2'); ax[6].set_ylabel('salinity'); ax[6].legend(fontsize=7,loc='lower left')
b6=ax[6].twinx(); b6.plot(CH['ocmoor'].index,CH['ocmoor'].pH,'k',lw=.8); b6.set_ylabel('OC mooring pH (black)'); b6.set_ylim(7.6,7.9)
ax[7].scatter(q.time,q.mag,s=8+10*(q.mag**2),c='k',alpha=.6); ax[7].set_ylabel('M (ComCat\nM≥1.5, ≤100 km LA)')
ax7=ax[7].twinx(); ax7.step(q.time,np.arange(1,len(q)+1),color='C3',lw=.8); ax7.set_ylabel('cumulative count (red)')
for a in ax:
    a.set_xlim(lo_,hi_); a.axvspan(pd.Timestamp('2026-12-01 18:00'),pd.Timestamp('2026-12-02 03:00'),color='orange',alpha=.12); a.axvspan(pd.Timestamp('2026-12-02 05:00'),pd.Timestamp('2026-12-02 07:00'),color='red',alpha=.12)
ax[7].xaxis.set_major_formatter(mdates.DateFormatter('%m-%d')); ax[7].set_xlabel('UTC (orange = main rain, red = Long Beach burst; Nov 28 17:30Z M5.0 off Manhattan Beach)')
fig.suptitle('LA storm Dec 1-2, 2026: rain, discharge, tide/surge, waves, microseism, salinity/pH, quakes (all UTC)',y=0.995)
plt.tight_layout(); plt.savefig(f'{R}/plots/01_storm_stacked_timeline.png',dpi=110); plt.close()
json.dump(out,open(f'{R}/storm_summary.json','w'),indent=1,default=str)
print(json.dumps(out,indent=1,default=str)[:6000])
