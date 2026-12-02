import json,os,subprocess,concurrent.futures as cf
from pathlib import Path
S=str(Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))/"social")+"/"
items=json.load(open(S+'harvest3/items.json'))
def dur(p):
    try: return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],capture_output=True,text=True,timeout=30).stdout.strip() or 0)
    except: return 0
def job(it):
    out=[]
    for k,p in enumerate(it['files'][:3]):
        b=os.path.basename(p).rsplit('.',1)[0]
        if p.endswith('.mp4'):
            d=dur(p) or 10
            for j,f in enumerate([0.1,0.35,0.6,0.85]):
                q=f"{S}frames/{b}_{j}.jpg"
                if not os.path.exists(q):
                    subprocess.run(["ffmpeg","-loglevel","error","-y","-ss",f"{d*f:.2f}","-i",p,"-frames:v","1","-vf","scale='min(720,iw)':-2","-q:v","3",q],timeout=120)
                if os.path.exists(q): out.append(q)
        else:
            q=f"{S}frames/{b}_0.jpg"
            if not os.path.exists(q):
                subprocess.run(["ffmpeg","-loglevel","error","-y","-i",p,"-vf","scale='min(720,iw)':-2","-q:v","3",q],timeout=60)
            if os.path.exists(q): out.append(q)
    return it['id'],out
R={}
with cf.ThreadPoolExecutor(8) as ex:
    for i,o in ex.map(job,items): R[i]=o
json.dump(R,open(S+'harvest3/frames_map.json','w'))
print(len(R),sum(1 for v in R.values() if v))
