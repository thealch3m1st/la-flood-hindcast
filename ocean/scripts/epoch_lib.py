import pandas as pd, numpy as np, glob, os
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
R=str(OCEAN)
G=9.81
def ub_param(hs,tp,h):
    w=2*np.pi/tp; k=w**2/G
    for _ in range(30):
        k=k-(w**2-G*k*np.tanh(k*h))/(-G*np.tanh(k*h)-G*k*h/np.cosh(k*h)**2)
    return hs/4*w/np.sinh(k*h)
def load_master():
    S=pd.read_csv(f'{R}/series_hourly_master.csv',parse_dates=['time']).set_index('time')
    hs=S['46222_WVHT']; tp=S['46222_DPD'].clip(lower=3)
    S['Hs']=hs; S['Tp']=S['46222_DPD']
    S['Ub30']=ub_param(hs.values,tp.values,30.)
    S['Pb30_kPa']=1.025*G*hs/4/np.cosh(0.0 + 0)*0  # placeholder replaced below
    # bed pressure rms (kPa) at 30 m from param: rho g (Hs/4) / cosh(kh)
    w=2*np.pi/tp.values; k=w**2/G
    for _ in range(30): k=k-(w**2-G*k*np.tanh(k*30.)) /(-G*np.tanh(k*30.)-G*k*30.*(1/np.cosh(k*30.))**2)
    S['Pb30_kPa']=1.025*G*(hs.values/4)/np.cosh(k*30.)
    rad=np.deg2rad(S['46222_MWD'])
    S['cosMWD']=np.cos(rad); S['sinMWD']=np.sin(rad)
    S['logQ']=np.log10(1+S['Q_total_cfs'])
    S['SST']=S['46222_WTMP']; S['P_hPa']=S['46025_PRES']
    S['tide_range']=S['tide_range24']
    S['surge']=S['resid_anom']
    return S
LOCAL=['surge','tide_range','Hs','Tp','Ub30','cosMWD','sinMWD','logQ','SST','P_hPa']
def doy_anom(x):
    d=x.copy(); doy=d.index.dayofyear
    mu=d.groupby(doy).mean(); sd=d.groupby(doy).std()
    # circular smoothing +-15 d
    def sm(s):
        s=s.reindex(range(1,367)).interpolate(limit_direction='both'); a=pd.concat([s.iloc[-15:],s,s.iloc[:15]])
        return a.rolling(31,center=True).mean().iloc[15:-15].set_axis(range(1,367))
    mu,sd=sm(mu),sm(sd)
    return (d-mu.reindex(doy).values)/sd.reindex(doy).values
def daily_local(S):
    D=S[LOCAL].resample('1D').mean()
    D['surge_max']=S['surge'].resample('1D').max()
    D['Hs_max']=S['Hs'].resample('1D').max()
    return D
