import json,re,time,urllib.request,urllib.parse,os
from gaz import G
K=json.load(open('cands_keep.json')); GR=json.load(open('clip_groups.json'))
cache=json.load(open('geocache.json')) if os.path.exists('geocache.json') else {}
def geo(q):
    if q in cache: return cache[q]
    u="https://nominatim.openstreetmap.org/search?"+urllib.parse.urlencode(dict(q=q,format="json",limit=1,countrycodes="us"))
    try:
        r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"flood-hindcast-research/1.0 (box)"}),timeout=20))
        cache[q]=[float(r[0]["lat"]),float(r[0]["lon"])] if r else None
    except Exception as e: cache[q]=None
    time.sleep(1.1); json.dump(cache,open('geocache.json','w')); return cache[q]
out=[]
for n,g in enumerate(GR):
    x=K[g[0]]; t=x['text']
    for rx,q,lab,prec in [(a,b,(b if isinstance(b,str) else c),(d if isinstance(b,str) else d)) if False else (a,b,c,d) for a,b,c,d in [(e[0],e[1],e[2] if len(e)==4 else e[1],e[-1]) for e in G]]:
        if re.search(rx,t,re.I):
            ll=list(q) if isinstance(q,tuple) else geo(q)
            if ll: out.append(dict(clip=f"C{n:03d}",ids=g,lat=ll[0],lon=ll[1],loc=lab,precision=prec)); break
json.dump(out,open('geotag_text.json','w'),indent=1)
print(len(out),"of",len(GR),"clips text-geotagged")
import collections; print(collections.Counter(o['precision'] for o in out))
