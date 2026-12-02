import sys, os, io, requests, numpy as np
from obspy import read
from scipy.signal import welch, detrend
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
day=sys.argv[1]; sta=sys.argv[2] if len(sys.argv)>2 else 'RPV'
out=str(OCEAN / "micro" / "hourly" / f"{sta}_{day}.csv")
if os.path.exists(out): sys.exit()
os.makedirs(os.path.dirname(out),exist_ok=True)
t0=np.datetime64(day); t1=t0+np.timedelta64(1,'D')
url=f'https://service.scedc.caltech.edu/fdsnws/dataselect/1/query?net=CI&sta={sta}&loc=*&cha=LHZ&starttime={t0}&endtime={t1}'
for k in range(3):
    try:
        r=requests.get(url,timeout=90); break
    except Exception as e: r=None
if r is None or r.status_code!=200 or len(r.content)<1000:
    open(out,'w').write('nodata\n'); sys.exit()
st=read(io.BytesIO(r.content)); st.merge(fill_value=0)
tr=st[0]; x=tr.data.astype(float); sr=tr.stats.sampling_rate
rows=[]
n=int(3600*sr)
for h in range(24):
    seg=x[h*n:(h+1)*n]
    if len(seg)<n*0.9: continue
    seg=detrend(seg)
    f,p=welch(seg,fs=sr,nperseg=1024,noverlap=512)
    def bp(a,b):
        m=(f>=a)&(f<b); return float(np.trapezoid(p[m],f[m]))
    rows.append((f'{day}T{h:02d}:00',bp(0.02,0.1),bp(0.1,0.3),bp(0.03,0.06)))
open(out,'w').write('time,primary,secondary,lowprimary\n'+'\n'.join(','.join(map(str,r)) for r in rows)+'\n')
