import json,sys,os,glob
from pathlib import Path
S=str(Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))/"social")+"/"
old=set(json.load(open(S+"posts_all.json")))|set(json.load(open(S+"harvest2/posts2.json")))
P=json.load(open("posts3.json")) if os.path.exists("posts3.json") else {}
import re
def load(f):
    s=open(f).read()
    m=re.search(r'Full text: (/[^ ]*\.txt)',s)
    if m: s=open(m.group(1)).read()
    s=s[s.index("{"):]
    return json.JSONDecoder(strict=False).raw_decode(s)[0]
def ingest(f,tag,author=None):
    d=load(f); inc=d.get("includes",{})
    users={u["id"]:u for u in inc.get("users",[])}
    media={m["media_key"]:m for m in inc.get("media",[])}
    places={p["id"]:p for p in inc.get("places",[])}
    refs={p["id"]:p for p in inc.get("tweets",[])}
    allp=d.get("data",[]) if isinstance(d.get("data"),list) else ([d["data"]] if d.get("data") else [])
    allp+= [p for p in inc.get("tweets",[])]
    n=0;new=[]
    for p in allp:
        ms=[media.get(k,{}) for k in p.get("attachments",{}).get("media_keys",[])]
        murl=[]
        for m in ms:
            if m.get("type")=="photo": murl.append(m.get("url"))
            else:
                v=sorted([x for x in m.get("variants",[]) if x.get("content_type")=="video/mp4"],key=lambda x:x.get("bit_rate",0)); murl.append(v[-1]["url"] if v else m.get("preview_image_url"))
        pl=places.get(p.get("geo",{}).get("place_id"),{}); u=users.get(p.get("author_id"),{}) or ({'username':author} if author else {})
        if p["id"] in P and P[p["id"]]["media_urls"]: continue
        rec=dict(id=p["id"],time=p["created_at"],author=u.get("username"),author_loc=u.get("location",""),text=p.get("note_tweet",{}).get("text",p["text"]).replace("\n"," "),
            media_types=";".join(m.get("type","") for m in ms),media_urls=";".join(x for x in murl if x),preview=";".join(m.get("preview_image_url","") or m.get("url","") or "" for m in ms),
            dur_ms=";".join(str(m.get("duration_ms","")) for m in ms),place=pl.get("full_name",""),place_bbox=pl.get("geo",{}).get("bbox"),
            likes=p.get("public_metrics",{}).get("like_count"),views=p.get("public_metrics",{}).get("impression_count"),quotes=p.get("public_metrics",{}).get("quote_count"),
            ref=";".join(r["type"]+":"+r["id"] for r in p.get("referenced_tweets",[])),conv=p.get("conversation_id"),src=tag,url=f"https://x.com/{u.get('username','i')}/status/{p['id']}")
        isnew=p["id"] not in old and p["id"] not in P
        P[p["id"]]=rec
        if isnew: new.append(rec)
    json.dump(P,open("posts3.json","w"),indent=1)
    meta=d.get("meta",{})
    print(tag,"results",len(allp),"new",len(new),"new_media",sum(1 for r in new if r["media_urls"]),"next",meta.get("next_token"))
    with open("new_all.txt","a") as fo:
        for r in sorted(new,key=lambda x:x["time"]):
            if r["media_urls"]: fo.write(" ".join([r["id"],r["time"][5:16],str(r["author"]),"|",r["place"],"|",r["media_types"],str(r["views"]),"|",r["text"][:220]])+"\n")
if __name__=="__main__":
    ingest(sys.argv[1],sys.argv[2],sys.argv[3] if len(sys.argv)>3 else None)
