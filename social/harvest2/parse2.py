import json,glob,sys,os
old=json.load(open("../posts_all.json"))
posts={}
for f in sorted(glob.glob("raw_*.txt")):
    s=open(f).read(); s=s[s.index("{"):]
    d=json.JSONDecoder(strict=False).raw_decode(s)[0]
    users={u["id"]:u for u in d.get("includes",{}).get("users",[])}
    media={m["media_key"]:m for m in d.get("includes",{}).get("media",[])}
    places={p["id"]:p for p in d.get("includes",{}).get("places",[])}
    for p in d.get("data",[]):
        ms=[media.get(k,{}) for k in p.get("attachments",{}).get("media_keys",[])]
        murl=[]
        for m in ms:
            if m.get("type")=="photo": murl.append(m.get("url"))
            else:
                v=sorted([x for x in m.get("variants",[]) if x.get("content_type")=="video/mp4"],key=lambda x:x.get("bit_rate",0)); murl.append(v[-1]["url"] if v else m.get("preview_image_url"))
        pl=places.get(p.get("geo",{}).get("place_id"),{}); u=users.get(p["author_id"],{})
        posts[p["id"]]=dict(id=p["id"],time=p["created_at"],author=u.get("username"),author_loc=u.get("location",""),text=p.get("note_tweet",{}).get("text",p["text"]).replace("\n"," "),
            media_types=";".join(m.get("type","") for m in ms),media_urls=";".join(x for x in murl if x),preview=";".join(m.get("preview_image_url","") or m.get("url","") or "" for m in ms),
            dur_ms=";".join(str(m.get("duration_ms","")) for m in ms),place=pl.get("full_name",""),place_bbox=pl.get("geo",{}).get("bbox"),
            likes=p.get("public_metrics",{}).get("like_count"),views=p.get("public_metrics",{}).get("impression_count"),quotes=p.get("public_metrics",{}).get("quote_count"),
            ref=";".join(r["type"]+":"+r["id"] for r in p.get("referenced_tweets",[])),src=f,url=f"https://x.com/{u.get('username','i')}/status/{p['id']}")
json.dump(posts,open("posts2.json","w"),indent=1)
new=[p for k,p in posts.items() if k not in old]
print("total",len(posts),"new",len(new),"new w/ media",sum(1 for p in new if p["media_urls"]),file=sys.stderr)
for p in sorted(new,key=lambda x:x["time"]):
    if p["media_urls"]: print(p["id"],p["time"][5:16],p["author"],"|",p["place"],"|",p["media_types"],p["views"],"|",p["text"][:200])
