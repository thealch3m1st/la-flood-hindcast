import json,os,subprocess,concurrent.futures as cf,urllib.request,re,sys
from pathlib import Path
S=str(Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))/"social")+"/"
C={}
for f in ['posts_all.json','harvest2/cands_keep.json','harvest3/cands3.json']:
    d=json.load(open(S+f))
    for k,v in d.items():
        if v.get('media_urls'): C[k]=v
print(len(C),file=sys.stderr)
os.makedirs(S+"media",exist_ok=True); os.makedirs(S+"frames",exist_ok=True); os.makedirs(S+"thumbs",exist_ok=True)
def get(u,p):
    if os.path.exists(p) and os.path.getsize(p)>1000: return True
    for _ in range(2):
        try:
            r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=60); open(p,"wb").write(r.read()); return True
        except Exception as e: err=e
    print("FAIL",u,err,file=sys.stderr); return False
def job(x):
    i=x['id']; out=[]
    urls=[u for u in x['media_urls'].split(';') if u]; prev=[u for u in (x.get('preview') or '').split(';') if u]
    for k,u in enumerate(urls[:4]):
        if '.mp4' in u:
            p=f"{S}media/{i}_{k}.mp4"
            if get(u,p): out.append(p)
        else:
            uu=u+("?name=large" if "pbs.twimg.com/media" in u and '?' not in u else "")
            p=f"{S}media/{i}_{k}.jpg"
            if get(uu,p): out.append(p)
    if not out:
        for k,u in enumerate(prev[:1]):
            p=f"{S}media/{i}_p{k}.jpg"
            if get(u,p): out.append(p)
    return i,out
R={}
with cf.ThreadPoolExecutor(10) as ex:
    for i,o in ex.map(job,C.values()): R[i]=o
json.dump(R,open(S+"harvest3/media_local.json","w"),indent=1)
print(len(R),sum(1 for v in R.values() if v))
