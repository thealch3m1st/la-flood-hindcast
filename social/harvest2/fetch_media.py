import json,os,subprocess,concurrent.futures as cf,urllib.request
C=json.load(open('cands_media.json'))
def get(u,p):
    if os.path.exists(p) and os.path.getsize(p)>1000: return True
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=30); open(p,"wb").write(r.read()); return True
    except Exception as e: return False
def job(x):
    i=x['id']; out=[]
    urls=[u for u in x['media_urls'].split(';') if u]; prev=[u for u in (x.get('preview') or '').split(';') if u]
    for k,u in enumerate(urls[:4]):
        if '.mp4' in u:
            d=[float(v)/1000 for v in (x.get('dur_ms') or '').split(';') if v not in ('','None')]
            dur=d[k] if k<len(d) and d[k] else 20
            for j,f in enumerate([0.15,0.45,0.8]):
                p=f"frames/{i}_{k}_{j}.jpg"
                if not os.path.exists(p):
                    subprocess.run(["ffmpeg","-loglevel","error","-y","-ss",f"{dur*f:.1f}","-i",u,"-frames:v","1","-vf","scale=480:-2,format=yuvj420p","-q:v","4",p],timeout=90)
                if os.path.exists(p): out.append(p)
        else:
            p=f"thumbs/{i}_{k}.jpg"
            if get(u+("?name=small" if "pbs.twimg.com/media" in u else ""),p): out.append(p)
    if not out:
        for k,u in enumerate(prev[:2]):
            p=f"thumbs/{i}_p{k}.jpg"
            if get(u,p): out.append(p)
    return i,out
R={}
with cf.ThreadPoolExecutor(12) as ex:
    for i,o in ex.map(job,C.values()): R[i]=o
json.dump(R,open('media_files.json','w'),indent=1)
print(len(R),sum(1 for v in R.values() if v))
