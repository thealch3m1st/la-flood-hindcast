import pandas as pd, numpy as np, glob, json, os
from scipy import stats
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
exec(open(OCEAN / "scripts" / "epoch_lib.py").read())
S=load_master()
allq=pd.read_csv(f'{R}/quakes/comcat_M3.5_100km_2000on.csv',parse_dates=['time']); allq['time']=allq.time.dt.tz_localize(None)
fr=[]
for f in sorted(glob.glob(f'{R}/micro/hourly/RPV_*.csv')):
    if 'nodata' in open(f).read(10): continue
    fr.append(pd.read_csv(f,parse_dates=['time']))
M=pd.concat(fr).set_index('time').astype(float); M=M[~M.index.duplicated()].sort_index()
M=M[(M.secondary>1e3)&(M.primary>0)]
for tq in allq.time: M=M[~((M.index>=tq.floor('h'))&(M.index<=tq.floor('h')+pd.Timedelta(hours=4)))]
M['lsec']=np.log10(M.secondary); M['lpri']=np.log10(M.primary)
D=M.join(S[['Hs','Tp','Ub30','46025_WVHT','46025_DPD','46054_WVHT']],how='inner').dropna(subset=['Hs','Tp'])
D['HsTp']=D.Hs*D.Tp
out=dict(n_hours=len(D),first=str(D.index.min()),last=str(D.index.max()))
for y in ['lsec','lpri']:
    for x in ['Hs','Tp','Ub30','HsTp']:
        r=stats.spearmanr(D[y],D[x]); out[f'spearman_{y}_vs_{x}']=round(float(r.statistic),3)
# lag scan secondary vs Hs
lags=range(-12,13,2); out['lag_scan_lsec_vs_Hs']={}
for L in lags:
    x=D.Hs.shift(L,freq='h').reindex(D.index) if False else S['Hs'].shift(L).reindex(D.index)
    ok=x.notna(); out['lag_scan_lsec_vs_Hs'][int(L)]=round(float(stats.spearmanr(D.lsec[ok],x[ok]).statistic),3)
# long-period swell (Tp>=14) vs primary
sw=D[D.Tp>=14]; out['n_Tp14']=len(sw); out['spearman_lpri_vs_Hs_Tp>=14']=round(float(stats.spearmanr(sw.lpri,sw.Hs).statistic),3)
json.dump(out,open(f'{R}/micro/microseism_vs_waves_stats.json','w'),indent=1); print(json.dumps(out,indent=1))
fig,ax=plt.subplots(1,3,figsize=(15,4.2))
ax[0].hexbin(D.Hs,D.lsec,gridsize=40,bins='log',cmap='viridis'); ax[0].set_xlabel('Hs 46222 (m)'); ax[0].set_ylabel('log10 secondary band power (0.1-0.3 Hz), CI.RPV LHZ'); ax[0].set_title(f"secondary microseism vs Hs, Spearman {out['spearman_lsec_vs_Hs']}")
ax[1].hexbin(D.Hs,D.lpri,gridsize=40,bins='log',cmap='viridis'); ax[1].set_xlabel('Hs (m)'); ax[1].set_ylabel('log10 primary band (0.02-0.1 Hz)'); ax[1].set_title(f"primary vs Hs, Spearman {out['spearman_lpri_vs_Hs']}")
ax[2].plot(list(out['lag_scan_lsec_vs_Hs'].keys()),list(out['lag_scan_lsec_vs_Hs'].values()),'o-'); ax[2].set_xlabel('Hs shifted by lag (h); + = Hs earlier'); ax[2].set_ylabel('Spearman with secondary power'); ax[2].set_title('lag scan')
plt.suptitle('Microseism (CI.RPV, Palos Verdes) vs wave height, hours from all analysed windows 2005-2026, local-quake hours masked, no instrument-response removal',fontsize=9)
plt.tight_layout(); plt.savefig(f'{R}/plots/07_microseism_vs_waves.png',dpi=105)
# storm-time wave / reflection / near-bed figure from CDIP
W={st:pd.read_csv(f'{R}/waves/cdip/storm_{st}.csv',parse_dates=['time']).set_index('time') for st in ['092','028','213']}
fig,ax=plt.subplots(5,1,figsize=(12,13),sharex=True)
for st,c in zip(['092','028','213'],['C0','C1','C2']):
    w=W[st]; ax[0].plot(w.index,w.Hs,color=c,label=f"CDIP {st} ({w.depth_buoy.iloc[0]:.0f} m)"); ax[1].plot(w.index,w.bimod_swell,color=c); ax[2].plot(w.index,w.r1_swell,color=c)
ax[0].set_ylabel('Hs (m)'); ax[0].legend(fontsize=8); ax[1].set_ylabel('swell-band bimodality\n(m2proj - r1^4; opposing-wave proxy)'); ax[2].set_ylabel('swell directional r1\n(1 = unidirectional)')
w=W['092']; ax[3].plot(w.index,w.Ub_rms_20m,'k',label='20 m depth (spectral)'); ax[3].plot(w.index,w.Ub_rms_66m,'C3',label='66 m depth'); ax[3].set_ylabel('near-bed orbital velocity rms (m/s)\nfrom CDIP 092 spectra'); ax[3].legend(fontsize=8)
ax[4].plot(w.index,w.Pb_rms_20m_Pa/1000,'k',label='20 m'); ax[4].plot(w.index,w.Pb_rms_66m_Pa/1000,'C3',label='66 m'); ax[4].set_ylabel('seabed wave-pressure rms (kPa)'); ax[4].legend(fontsize=8)
for a in ax:
    a.axvspan(pd.Timestamp('2026-12-01 18:00'),pd.Timestamp('2026-12-02 03:00'),color='orange',alpha=.15); a.axvspan(pd.Timestamp('2026-11-28 17:30'),pd.Timestamp('2026-11-28 17:45'),color='r',alpha=.6)
ax[4].set_xlabel('UTC (red = Nov 28 M5.0; orange = main rain)'); plt.suptitle('Wave loading proxies: CDIP directional spectra (a1,b1,a2,b2), Nov 14 - Dec 2 2026',y=0.995)
plt.tight_layout(); plt.savefig(f'{R}/plots/02_wave_loading_reflection_storm.png',dpi=105)
