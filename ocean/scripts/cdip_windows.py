import netCDF4 as nc, numpy as np, pandas as pd, sys, os, concurrent.futures as cf
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
G=9.81; RHO=1025.
OUT=str(OCEAN / "waves" / "cdip"); os.makedirs(OUT,exist_ok=True)
def disp_k(f,h):
    w=2*np.pi*f; k=w**2/G
    for _ in range(40):
        k=k-(w**2-G*k*np.tanh(k*h))/(-G*np.tanh(k*h)-G*k*h/np.cosh(k*h)**2)
        k=np.maximum(k,1e-6)
    return k
def metrics(E,a1,b1,a2,b2,f,bw,depths):
    # arrays (n,64). E in m2/Hz
    res={}
    df=bw[None,:]
    m0=np.nansum(E*df,axis=1); res['Hs_spec']=4*np.sqrt(m0)
    swell=(f>=0.04)&(f<0.125); sea=(f>=0.125)&(f<0.33)
    res['E_swell']=np.nansum((E*df)[:,swell],axis=1); res['E_sea']=np.nansum((E*df)[:,sea],axis=1)
    r1=np.hypot(a1,b1); th1=np.arctan2(b1,a1); r2=np.hypot(a2,b2); th2=np.arctan2(b2,a2)/2
    m2=r2*np.cos(2*(th2-th1))  # second moment projected on mean direction axis
    B=m2-r1**4
    for nm,msk in [('swell',swell),('sea',sea),('all',(f>=0.04)&(f<0.33))]:
        w=(E*df)[:,msk]; ws=np.nansum(w,axis=1)
        res['bimod_'+nm]=np.nansum(w*B[:,msk],axis=1)/ws
        res['r1_'+nm]=np.nansum(w*r1[:,msk],axis=1)/ws
        res['r2proj_'+nm]=np.nansum(w*m2[:,msk],axis=1)/ws
    # two-delta opposing fraction (valid only if r2 close to 1)
    r1s=res['r1_swell']; res['popp_swell']=np.where(res['r2proj_swell']>0.8,(1-r1s)/2,np.nan)
    for h in depths:
        k=np.array([disp_k(ff,h) for ff in f]); w=2*np.pi*f
        ub2=np.nansum(E*df*(w/np.sinh(k*h))**2,axis=1)
        res[f'Ub_rms_{h}m']=np.sqrt(ub2)
        pb=np.nansum(E*df*(1/np.cosh(k*h))**2,axis=1)
        res[f'Pb_rms_{h}m_Pa']=RHO*G*np.sqrt(pb)
    return res
def pick(st,t0,t1):
    for kind in ['hist','rt']:
        u=f'https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/archive/{st}p1/{st}p1_historic.nc' if kind=='hist' else f'https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/realtime/{st}p1_rt.nc'
        try: d=nc.Dataset(u)
        except Exception: continue
        t=d.variables['waveTime'][:]; 
        tt=pd.to_datetime(t,unit='s')
        if tt[0]<=t0 and tt[-1]>=t1-pd.Timedelta(days=0.5):
            return d,tt
        d.close()
    return None,None
def run(job):
    wid,st,t0,t1=job
    out=f'{OUT}/{wid}_{st}.csv'
    if os.path.exists(out): return wid,st,'cached'
    try:
        d,tt=pick(st,t0,t1)
        if d is None:
            open(out,'w').write('nodata\n'); return wid,st,'nodata'
        i0,i1=np.searchsorted(tt.values,np.datetime64(t0)),np.searchsorted(tt.values,np.datetime64(t1))
        if i1-i0<10:
            open(out,'w').write('nodata\n'); return wid,st,'gap'
        sl=slice(i0,i1)
        g=lambda v: np.ma.filled(d.variables[v][sl],np.nan).astype(float)
        E=g('waveEnergyDensity'); a1=g('waveA1Value'); b1=g('waveB1Value'); a2=g('waveA2Value'); b2=g('waveB2Value')
        f=np.array(d.variables['waveFrequency'][:]); bw=np.array(d.variables['waveBandwidth'][:])
        depth=float(np.array(d.variables['metaWaterDepth'][:]).ravel()[0])
        hs=g('waveHs'); tp=g('waveTp'); dp=g('waveDp'); ta=g('waveTa')
        for v in (E,a1,b1,a2,b2): v[(v>1e5)|(v<-1e5)]=np.nan
        res=metrics(E,a1,b1,a2,b2,f,bw,[20,66])
        df=pd.DataFrame(res); df['time']=tt[sl].values; df['Hs']=hs; df['Tp']=tp; df['Dp']=dp; df['Ta']=ta
        df['depth_buoy']=depth
        df=df.replace([-999.99,-999.9],np.nan)
        df.to_csv(out,index=False); d.close()
        return wid,st,len(df)
    except Exception as e:
        return wid,st,'ERR '+str(e)[:80]
if __name__=='__main__':
    ev=pd.read_csv(str(OCEAN / "quakes" / "events_used.csv"),parse_dates=['time'])
    ct=pd.read_csv(str(OCEAN / "quakes" / "control_times.csv"),parse_dates=['time'])
    jobs=[('storm','092',pd.Timestamp('2026-11-14'),pd.Timestamp('2026-12-03')),('storm','028',pd.Timestamp('2026-11-14'),pd.Timestamp('2026-12-03')),('storm','213',pd.Timestamp('2026-11-14'),pd.Timestamp('2026-12-03'))]
    for i,t in enumerate(ev.time):
        for st in ['092','028','213']: jobs.append((f'ev{i:02d}',st,t-pd.Timedelta(days=10),t+pd.Timedelta(days=3)))
    for i,t in enumerate(ct.time):
        for st in ['092','028','213']: jobs.append((f'ct{i:03d}',st,t-pd.Timedelta(days=10),t+pd.Timedelta(days=3)))
    jobs=[j for j in jobs if not (j[1]=='213' and j[3]<pd.Timestamp('2014-10-20'))]
    with cf.ProcessPoolExecutor(4) as ex:
        for r in ex.map(run,jobs): print(*r,flush=True)
