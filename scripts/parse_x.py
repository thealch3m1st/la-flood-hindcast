import json,glob,re,sys
posts={}
for f in sorted(glob.glob("raw_*.txt")):
    s=open(f).read(); s=s[s.index("{"):s.rindex("}")+1]
    try: d=json.loads(s,strict=False)
    except Exception as e:
        # might have trailing notes; find first full json object
        d=json.JSONDecoder(strict=False).raw_decode(s)[0]
    users={u["id"]:u for u in d.get("includes",{}).get("users",[])}
    media={m["media_key"]:m for m in d.get("includes",{}).get("media",[])}
    places={p["id"]:p for p in d.get("includes",{}).get("places",[])}
    print(f,len(d.get("data",[])),d.get("meta",{}).get("next_token","")[:10],file=sys.stderr)
    for p in d.get("data",[]):
        ms=[media.get(k,{}) for k in p.get("attachments",{}).get("media_keys",[])]
        murl=[]
        for m in ms:
            if m.get("type")=="photo": murl.append(m.get("url"))
            else:
                v=[x for x in m.get("variants",[]) if x.get("content_type")=="video/mp4"]
                v=sorted(v,key=lambda x:x.get("bit_rate",0)); murl.append(v[-1]["url"] if v else m.get("preview_image_url"))
        pl=places.get(p.get("geo",{}).get("place_id"),{})
        posts[p["id"]]=dict(id=p["id"],time=p["created_at"],author=users.get(p["author_id"],{}).get("username"),text=p.get("note_tweet",{}).get("text",p["text"]).replace("\n"," "),media_types=";".join(m.get("type","") for m in ms),media_urls=";".join(u for u in murl if u),preview=";".join(m.get("preview_image_url","") or "" for m in ms),place=pl.get("full_name",""),place_bbox=pl.get("geo",{}).get("bbox"),likes=p.get("public_metrics",{}).get("like_count"),ref=";".join(r["type"]+":"+r["id"] for r in p.get("referenced_tweets",[])))
import os
if os.path.exists("posts_manual.json"): posts.update(json.load(open("posts_manual.json")))
json.dump(posts,open("posts_all.json","w"),indent=1)
for p in sorted(posts.values(),key=lambda x:x["time"]):
    print(p["id"],p["time"][5:16],p["author"],"|",p["place"],"|",p["media_types"],"|",p["text"][:230])
