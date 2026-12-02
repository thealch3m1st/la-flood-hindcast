import pandas as pd, numpy as np, glob, os, json, warnings
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
warnings.filterwarnings('ignore')
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
exec(open(OCEAN / "scripts" / "epoch_lib.py").read())
rng=np.random.default_rng(7)
ev=pd.read_csv(f'{R}/quakes/events_used.csv',parse_dates=['time'])
ct=pd.read_csv(f'{R}/quakes/control_times.csv',parse_dates=['time'])
allq=pd.read_csv(f'{R}/quakes/comcat_M3.5_100km_2000on.csv',parse_dates=['time']); allq['time']=allq.time.dt.tz_localize(None)
big=allq[allq.mag>=4].time.values
NB=13  # epoch days -10..+2
S=load_master()
idx=S.index
# ---------- hourly z series (DOY anomaly)
Z={}
for v in LOCAL:
    Z[v]=doy_anom(S[v].dropna()).reindex(idx) if v not in ('tide_range',) else ((S[v]-S[v].mean())/S[v].std())
Z=pd.DataFrame(Z)
Z['surge_max']=np.nan
exec(open(f'{R}/scripts/chem_load.py').read().split("if __name__")[0])
CH=load_chem()
CHV={'smp_sal':('smpier','sal'),'smp_temp':('smpier','temp'),'smp_turb':('smpier','turb'),'npt_pH':('newport','pH'),'npt_sal':('newport','sal'),'npt_DO':('newport','DO'),'npt_temp':('newport','temp'),'oc_pH':('ocmoor','pH'),'oc_DO':('ocmoor','DO'),'oc_sal':('ocmoor','sal'),'oc_turb':('ocmoor','turb')}
for k,(st,c) in CHV.items():
    x=CH[st][c].reindex(idx)
    if k.endswith('turb'): x=np.log10(x.clip(lower=0.05))
    Z[k]=doy_anom(x.dropna()).reindex(idx) if x.notna().sum()>2000 else np.nan
def epoch_hourly(x,times):
    arr=x.values; pos=idx.get_indexer(pd.DatetimeIndex(times).round('h'))
    out=np.full((len(times),NB),np.nan)
    for i,p in enumerate(pos):
        if p<240 or p+72>len(arr): continue
        seg=arr[p-240:p+72].reshape(NB,24)
        ok=np.isfinite(seg).sum(1)>=12
        out[i,ok]=np.nanmean(seg[ok],axis=1)
    return out
# large control pool for local variables
lo,hi=pd.Timestamp('2004-01-15'),pd.Timestamp('2026-10-15')
pool=[]
while len(pool)<3000:
    t=lo+pd.Timedelta(seconds=int(rng.integers(0,int((hi-lo).total_seconds()))))
    if np.abs((big-np.datetime64(t))/np.timedelta64(1,'D')).min()<14: continue
    pool.append(t)
pool=pd.DatetimeIndex(pool)
# ---------- window-based variables
def load_win(wid,t):
    out={}
    t0=(t-pd.Timedelta(days=10)).floor('h')
    h=pd.date_range(t0,periods=312,freq='1h')
    f=f'{R}/waves/cdip/{wid}_092.csv'
    if os.path.exists(f) and 'nodata' not in open(f).read(20):
        d=pd.read_csv(f,parse_dates=['time']).set_index('time').resample('1h').mean().reindex(h)
        out['bimod_swell']=d.bimod_swell; out['Ub20_spec']=d.Ub_rms_20m; out['Hs_cdip092']=d.Hs_spec
        out['r1_swell']=d.r1_swell; out['Esea_frac']=d.E_sea/(d.E_sea+d.E_swell)
    f=f'{R}/waves/cdip/{wid}_213.csv'
    if os.path.exists(f) and 'nodata' not in open(f).read(20):
        d=pd.read_csv(f,parse_dates=['time']).set_index('time').resample('1h').mean().reindex(h)
        out['Ub66_213']=d.Ub_rms_66m
    # micro
    rows=[]
    for dd in pd.date_range(t0.normalize(),(t+pd.Timedelta(days=3)).normalize()):
        ff=f'{R}/micro/hourly/RPV_{dd.date()}.csv'
        if os.path.exists(ff) and 'nodata' not in open(ff).read(10): rows.append(pd.read_csv(ff,parse_dates=['time']))
    if rows:
        m=pd.concat(rows).set_index('time').astype(float).reindex(h)
        for tq in allq.time:
            m.loc[(m.index>=tq.floor('h'))&(m.index<=tq.floor('h')+pd.Timedelta(hours=4))]=np.nan
        m.loc[(m.secondary<1e3)|(m.primary<=0)]=np.nan
        out['micro_primary']=np.log10(m.primary); out['micro_secondary']=np.log10(m.secondary)
    return pd.DataFrame(out,index=h)
def win_epoch(df):
    fn=lambda c: np.nanmedian if c.startswith('micro') else np.nanmean
    return {c:fn(c)(df[c].values.reshape(NB,24),axis=1) if np.isfinite(df[c].values).sum()>100 else np.full(NB,np.nan) for c in df.columns}
WV=['bimod_swell','Ub20_spec','Hs_cdip092','r1_swell','Esea_frac','Ub66_213','micro_primary','micro_secondary']
EW={w:[] for w in WV}; CW={w:[] for w in WV}
evW=[load_win(f'ev{i:02d}',t) for i,t in enumerate(ev.time)]
ctW=[load_win(f'ct{i:03d}',t) for i,t in enumerate(ct.time)]
def stack(lst):
    M={w:np.full((len(lst),NB),np.nan) for w in WV}
    for i,df in enumerate(lst):
        e=win_epoch(df) if len(df.columns) else {}
        for w in WV:
            if w in e: M[w][i]=e[w]
    return M
EWm,CWm=stack(evW),stack(ctW)
# standardise window vars with pooled control windows (mean/sd over all control-window days)
for w in WV:
    a=CWm[w]; a=np.where(np.isfinite(a),a,np.nan); mu,sd=np.nanmean(a),np.nanstd(a)
    if np.isfinite(sd) and sd>0: EWm[w]=(EWm[w]-mu)/sd; CWm[w]=(CWm[w]-mu)/sd
# ---------- assemble matrices
E,Cm={}, {}
for v in LOCAL+list(CHV):
    E[v]=epoch_hourly(Z[v],ev.time); Cm[v]=epoch_hourly(Z[v],pool)
# also hourly-max style variables: daily max of Hs / surge computed via hourly z -> use separate simple path
for v in WV: E[v]=EWm[v]; Cm[v]=CWm[v]
# ---------- joint scores (Set A daily on local variables, set B on windows)
def mahal_series(Zdf,fitmask,varnames,var_expl=0.9):
    X=Zdf[varnames]; Xf=X[fitmask].dropna()
    mu=Xf.mean(); sd=Xf.std(); Xs=(X-mu)/sd
    U,s,Vt=np.linalg.svd(((Xf-mu)/sd).values,full_matrices=False)
    lam=s**2/(len(Xf)-1); ev_=np.cumsum(lam)/lam.sum(); k=int(np.searchsorted(ev_,var_expl)+1)
    sc=Xs.values@Vt.T; d2=(sc[:,:k]**2/lam[:k]).sum(1); d2[~np.isfinite(Xs.values).all(1)]=np.nan
    return pd.Series(d2,index=X.index),pd.DataFrame(sc[:,:4],index=X.index,columns=[f'PC{i+1}' for i in range(4)]),dict(k=k,explained=ev_[:6].round(3).tolist(),loadings=pd.DataFrame(Vt[:3].T,index=varnames,columns=['PC1','PC2','PC3']).round(2).to_dict(),n=len(Xf))
JA=['surge','tide_range','Hs','Tp','Ub30','cosMWD','sinMWD','logQ','SST','P_hPa']
Zd=Z[JA].resample('1D').mean()
ZdHour=Z[JA].copy()
d2A,pcA,infoA=mahal_series(Zd,(Zd.index>='2005-01-01')&(Zd.index<'2026-10-01'),JA)
sA=np.log(d2A); sA=(sA-sA.mean())/sA.std()
def epoch_daily(x,times):
    out=np.full((len(times),NB),np.nan)
    di=x.index
    for i,t in enumerate(times):
        d0=pd.Timestamp(t).normalize(); r=pd.date_range(d0-pd.Timedelta(days=10),periods=NB,freq='1D')
        out[i]=x.reindex(r).values
    return out
E['JOINT_A_logD2']=epoch_daily(sA,ev.time); Cm['JOINT_A_logD2']=epoch_daily(sA,pool)
E['PC1_A']=epoch_daily(pcA['PC1'],ev.time); Cm['PC1_A']=epoch_daily(pcA['PC1'],pool)
E['PC2_A']=epoch_daily(pcA['PC2'],ev.time); Cm['PC2_A']=epoch_daily(pcA['PC2'],pool)
JC=['surge','Hs','Ub30','logQ','smp_sal','smp_temp','npt_pH','npt_DO','npt_sal']
ZdC=Z[JC].resample('1D').mean()
d2C,pcC,infoC=mahal_series(ZdC,(ZdC.index>='2014-01-01')&(ZdC.index<'2026-10-01'),JC)
sC=np.log(d2C); sC=(sC-sC.mean())/sC.std()
E['JOINT_C_chem_logD2']=epoch_daily(sC,ev.time); Cm['JOINT_C_chem_logD2']=epoch_daily(sC,pool)
E['PC1_C']=epoch_daily(pcC['PC1'],ev.time); Cm['PC1_C']=epoch_daily(pcC['PC1'],pool)
# Set B: window variables jointly. build daily frames per window (use already standardised window epochs + local epochs from same windows)
JB=['surge','Hs','Ub30','logQ','SST','micro_primary','micro_secondary','bimod_swell','Ub20_spec']
def tensor(Eloc,Ewin,n):
    return np.stack([ (Eloc[v] if v in Eloc else Ewin[v]) for v in JB],axis=2)  # (n,NB,nvar)
# local epochs for the exact 100 control windows and the events (hourly-aligned)
Cloc={v:epoch_hourly(Z[v],ct.time) for v in ['surge','Hs','Ub30','logQ','SST']}
Eloc={v:E[v] for v in ['surge','Hs','Ub30','logQ','SST']}
TE=np.stack([Eloc[v] if v in Eloc else EWm[v] for v in JB],axis=2); TC=np.stack([Cloc[v] if v in Cloc else CWm[v] for v in JB],axis=2)
flat=TC.reshape(-1,len(JB)); okc=np.isfinite(flat).all(1)
muB,sdB=flat[okc].mean(0),flat[okc].std(0); fz=(flat[okc]-muB)/sdB
U,s,Vt=np.linalg.svd(fz,full_matrices=False); lam=s**2/(len(fz)-1); kB=int(np.searchsorted(np.cumsum(lam)/lam.sum(),0.9)+1)
def d2B(T):
    sh=T.shape; x=((T.reshape(-1,len(JB))-muB)/sdB)@Vt.T; d=(x[:,:kB]**2/lam[:kB]).sum(1); d[~np.isfinite(T.reshape(-1,len(JB))).all(1)]=np.nan
    return np.log(d).reshape(sh[0],sh[1])
lB=d2B(TC); mB,sB_=np.nanmean(lB),np.nanstd(lB)
E['JOINT_B_logD2']=(d2B(TE)-mB)/sB_; Cm['JOINT_B_logD2']=(lB-mB)/sB_
infoB=dict(k=kB,explained=(np.cumsum(lam)/lam.sum()).round(3).tolist(),vars=JB,n_days=int(okc.sum()),loadings=pd.DataFrame(Vt[:3].T,index=JB,columns=['PC1','PC2','PC3']).round(2).to_dict())
# ---------- permutation tests
def perm(obs_mat,ctrl_mat,M=10000):
    """two-sample label permutation: statistic = event mean - control mean, per bin; null = random relabeling of pooled windows."""
    ok=np.isfinite(obs_mat).sum(1)>=7
    O=obs_mat[ok]; n=len(O)
    if n<5: return None
    C=ctrl_mat[np.isfinite(ctrl_mat).sum(1)>=7]
    if len(C)<20: return None
    A=np.vstack([O,C]); N=len(A); V=np.isfinite(A).astype(float); A0=np.nan_to_num(A)
    def stat(mask):  # mask: (m,N) bool-ish float for 'event' label
        ne=mask@V; se=mask@A0; nc=(1-mask)@V; sc=(1-mask)@A0
        with np.errstate(invalid='ignore',divide='ignore'): return se/ne-sc/nc
    m0=np.zeros((1,N)); m0[0,:n]=1; obs=stat(m0)[0]
    nul=[]
    for ch in range(M//1000):
        r=rng.random((1000,N)); thr=np.partition(r,n-1,axis=1)[:,n-1][:,None]; nul.append(stat((r<=thr).astype(float)))
    nul=np.vstack(nul); mu,sd=np.nanmean(nul,0),np.nanstd(nul,0)
    zb=(obs-mu)/sd
    p_bin=(1+(np.abs(nul-mu)>=np.abs(obs-mu)).sum(0))/(1+len(nul))
    zn=np.abs((nul-mu)/sd); pmax=(1+(zn.max(1)>=np.abs(zb).max()).sum())/(1+len(nul))
    res=dict(n_events=int(n),n_ctrl_pool=int(len(C)),obs=obs,null_mu=mu,null_lo=np.percentile(nul,2.5,axis=0),null_hi=np.percentile(nul,97.5,axis=0),z_bin=zb,p_bin=p_bin,p_maxbin_FWER=float(pmax))
    for nm,sl in [('pre3',slice(7,10)),('pre10',slice(0,10)),('post3',slice(10,13))]:
        so=np.nanmean(obs[sl]); sn=np.nanmean(nul[:,sl],axis=1)
        res[nm]=dict(obs=float(so),null_mu=float(sn.mean()),null_sd=float(sn.std()),z=float((so-sn.mean())/sn.std()),p=float((1+(np.abs(sn-sn.mean())>=abs(so-sn.mean())).sum())/(1+len(sn))))
    return res
RES={}
for v in E:
    r=perm(E[v],Cm[v]); 
    if r: RES[v]=r
# multiple comparisons: BH across variables for pre3, pre10, post3 separately and jointly (primary tests = pre3,pre10 over all variables)
def bh(p):
    p=np.asarray(p); o=np.argsort(p); n=len(p); q=np.empty(n); prev=1
    for rank,i in zip(range(n,0,-1),o[::-1]): prev=min(prev,p[i]*n/rank); q[i]=prev
    return q
prim=[(v,s) for v in RES for s in ('pre3','pre10')]
praw=[RES[v][s]['p'] for v,s in prim]; q=bh(praw); bon=np.minimum(1,np.array(praw)*len(praw))
tab=[]
for (v,s),p_,q_,b_ in zip(prim,praw,q,bon):
    r=RES[v]; tab.append(dict(variable=v,test=s+(' (days -3..-1)' if s=='pre3' else ' (days -10..-1)'),n_events=r['n_events'],obs_mean_z=r[s]['obs'],null_mean=r[s]['null_mu'],z=r[s]['z'],p_raw=p_,p_BH=q_,p_Bonferroni=b_,p_maxbin_FWER_all_bins=r['p_maxbin_FWER']))
for v in RES:
    s='post3'; r=RES[v]; tab.append(dict(variable=v,test='post3 (days 0..+2) [secondary, not in correction family]',n_events=r['n_events'],obs_mean_z=r[s]['obs'],null_mean=r[s]['null_mu'],z=r[s]['z'],p_raw=r[s]['p'],p_BH=np.nan,p_Bonferroni=np.nan,p_maxbin_FWER_all_bins=r['p_maxbin_FWER']))
TAB=pd.DataFrame(tab); nv=len(RES); TAB['p_maxbin_Bonf_over_variables']=np.minimum(1,TAB['p_maxbin_FWER_all_bins']*nv); TAB.to_csv(f'{R}/quakes/superposed_epoch_results.csv',index=False)
print(f'N tests in correction family: {len(prim)}')
pd.set_option('display.width',220); print(TAB.round(3).to_string())
json.dump(dict(JOINT_A=infoA,JOINT_B=infoB,JOINT_C=infoC),open(f'{R}/quakes/joint_state_info.json','w'),indent=1,default=str)
np.save(f'{R}/quakes/_dummy.npy',np.zeros(1))
# ---------- plots
names={'smp_sal':'Santa Monica Pier salinity (z)','smp_temp':'Santa Monica Pier temp (z)','smp_turb':'Santa Monica Pier log turbidity (z)','npt_pH':'Newport Pier pH (z)','npt_sal':'Newport Pier salinity (z)','npt_DO':'Newport Pier DO (z)','npt_temp':'Newport Pier temp (z)','oc_pH':'OC mooring 20 m pH (z)','oc_DO':'OC mooring 20 m DO (z)','oc_sal':'OC mooring 20 m salinity (z)','oc_turb':'OC mooring 20 m log turb (z)','JOINT_C_chem_logD2':'JOINT C score incl. chemistry (2014+)','PC1_C':'PC1 (C)','surge':'tide residual (surge), z','tide_range':'predicted tidal range (spring/neap), z','Hs':'Hs 46222 (z)','Tp':'Tp 46222 (z)','Ub30':'near-bed orbital vel @30 m (z)','cosMWD':'wave dir cos (z)','sinMWD':'wave dir sin (z)','logQ':'log river discharge (z)','SST':'SST 46222 (z)','P_hPa':'air pressure 46025 (z)','bimod_swell':'swell bimodality/reflection proxy (z)','Ub20_spec':'Ub@20 m spectral CDIP092 (z)','Hs_cdip092':'Hs CDIP092 (z)','r1_swell':'swell directional r1 (z)','Esea_frac':'wind-sea fraction (z)','Ub66_213':'Ub@66 m CDIP213 (z)','micro_primary':'microseism primary RPV (log z)','micro_secondary':'microseism secondary RPV (log z)','JOINT_A_logD2':'JOINT A anomaly score (z of log D²)','PC1_A':'PC1 (A)','PC2_A':'PC2 (A)','JOINT_B_logD2':'JOINT B anomaly score incl. microseism+reflection'}
vs=[v for v in names if v in RES]
nc=5; nr=int(np.ceil(len(vs)/nc)); fig,axs=plt.subplots(nr,nc,figsize=(20,3*nr),sharex=True)
days=np.arange(-10,3)
for a,v in zip(axs.ravel(),vs):
    r=RES[v]; a.fill_between(days,r['null_lo'],r['null_hi'],color='0.8',label='95% of relabeled sets'); a.plot(days,r['obs'],'r.-',label=f"events minus controls (n={r['n_events']})")
    sig=r['p_bin']<0.05/NB; a.plot(days[sig],r['obs'][sig],'ko',ms=7,mfc='none')
    a.axvline(0,color='k',lw=.6); a.set_title(names[v]+f"\npre3 p={r['pre3']['p']:.2f}  pre10 p={r['pre10']['p']:.2f}  maxbin FWER p={r['p_maxbin_FWER']:.2f}",fontsize=8)
for a in axs.ravel()[len(vs):]: a.axis('off')
axs[0,0].legend(fontsize=7); [a.set_xlabel('epoch day (0 = quake day)') for a in axs[-1]]
plt.suptitle(f'Superposed epoch: M≥4 quakes within 100 km of LA (2005–2026, declustered) vs random control sets. Black rings = bin p<0.05/13.',y=1.0)
plt.tight_layout(); plt.savefig(f'{R}/plots/03_superposed_epoch_all_variables.png',dpi=100); plt.close()
fig,ax=plt.subplots(figsize=(10,7)); Hm=np.array([RES[v]['z_bin'] for v in vs])
im=ax.imshow(Hm,aspect='auto',cmap='RdBu_r',vmin=-4,vmax=4); ax.set_yticks(range(len(vs))); ax.set_yticklabels([names[v][:40] for v in vs],fontsize=7); ax.set_xticks(range(NB)); ax.set_xticklabels(days)
plt.colorbar(im,label='z of event-mean vs random-set null'); ax.set_xlabel('epoch day'); ax.set_title('Event-mean deviation from random controls (z), by variable and day')
plt.tight_layout(); plt.savefig(f'{R}/plots/03b_epoch_zheatmap.png',dpi=100); plt.close()
# event table with preceding-days values
rows=[]
for i,r in ev.iterrows():
    row=dict(time_utc=str(r.time)[:16],mag=r.mag,place=r.place,weekday_PST=(r.time-pd.Timedelta(hours=8)).day_name())
    for v in ['surge','Hs','Ub30','logQ','JOINT_A_logD2','micro_secondary','bimod_swell','JOINT_B_logD2']:
        m=E[v][i]; row[v+'_pre3_z']=np.nanmean(m[7:10]) if np.isfinite(m[7:10]).any() else np.nan; row[v+'_pre10_z']=np.nanmean(m[:10]) if np.isfinite(m[:10]).any() else np.nan
    rows.append(row)
pd.DataFrame(rows).to_csv(f'{R}/quakes/event_table_with_preceding_conditions.csv',index=False)
print(pd.DataFrame(rows).round(2).to_string())
print(json.dumps(dict(A=infoA,B=infoB),indent=1,default=str)[:2500])
# ---------- leave-one-out / per-event listing for chemistry-based hits
loo={}
for v in ['npt_pH','npt_DO','oc_pH','JOINT_C_chem_logD2','smp_temp','SST','JOINT_B_logD2']:
    O=E[v]; ok=np.isfinite(O[:,:10]).sum(1)>=5; idxs=np.where(ok)[0]
    rows=[]
    for drop in [None]+list(idxs):
        keep=[i for i in idxs if i!=drop]
        O2=np.full_like(O,np.nan); O2[keep]=O[keep]
        r=perm(O2,Cm[v],M=4000)
        rows.append((None if drop is None else str(ev.time[drop])[:10], r['pre10']['p'], r['pre10']['obs'], r['n_events']))
    ps=[x[1] for x in rows[1:]]
    loo[v]=dict(all_p=rows[0][1],all_obs=rows[0][2],n=rows[0][3],loo_p_min=min(ps),loo_p_max=max(ps),most_influential_drop=rows[1:][int(np.argmax(ps))][0],per_event_pre10=[(str(ev.time[i])[:10],float(ev.mag[i]),float(np.nanmean(O[i,:10]))) for i in idxs])
json.dump(loo,open(f'{R}/quakes/leave_one_out_pre10.json','w'),indent=1)
for v,d in loo.items(): print(v,'n',d['n'],'p_all',round(d['all_p'],4),'LOO p range',round(d['loo_p_min'],3),round(d['loo_p_max'],3),'worst drop',d['most_influential_drop'])
print([x for x in loo['npt_pH']['per_event_pre10']])
print([x for x in loo['JOINT_C_chem_logD2']['per_event_pre10']])
