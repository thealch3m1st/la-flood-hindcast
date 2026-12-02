import json,re,os,collections
from pathlib import Path
S=str(Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))/"social")+"/"
C={}
for f in ['posts_all.json','harvest2/cands_keep.json','harvest3/cands3.json']:
    for k,v in json.load(open(S+f)).items():
        if v.get('media_urls'): C[k]=v
ML=json.load(open(S+'harvest3/media_local.json'))
EXA={'NWSLosAngeles','NWSSanDiego','StormTrackingHQ','NoticeNearYou','OfficialYallbot','Go511','CaltransDist7_x'}
EXT=re.compile(r'Flash Flood Warning (including|continues)|Flood Advisory|Sig ?Alert|Radar Loop|satellite shows|Turn Around|forecast|\bmodel\b|Pantone|plumb|Wall Street|crypto|IPO',re.I)
def mid(u):
    m=re.search(r'(amplify_video|ext_tw_video|tweet_video|media)/([A-Za-z0-9_-]+)',u); return m.group(2) if m else u
items=[];seen={};dropped=collections.Counter()
for k,v in sorted(C.items(),key=lambda kv:kv[1]['time']):
    if v['author'] in EXA and not v['author']=='CaltransDist7': dropped['auth']+=1; continue
    if EXT.search(v['text']) and not re.search(r'710|flooded street|rescue',v['text'],re.I): dropped['text']+=1; continue
    if not ML.get(k): dropped['nomedia']+=1; continue
    keys=[mid(u) for u in v['media_urls'].split(';') if u]
    dup=[s for s in keys if s in seen]
    if dup:
        items[seen[dup[0]]].setdefault('reposts',[]).append(k); dropped['dupmedia']+=1; continue
    it=dict(v); it['files']=ML[k]; it['reposts']=[]
    items.append(it)
    for s in keys: seen[s]=len(items)-1
print(len(items),dropped)
json.dump(items,open(S+'harvest3/items.json','w'),indent=1)
