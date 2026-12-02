import json,re
P=json.load(open("posts_all.json"))
kw=re.compile(r"710|long beach|bell gardens|\bbell\b|commerce|compton|lynwood|south gate|paramount|downey|carson|wilmington|signal hill|la river|los angeles river|willow|atlantic|florence|artesia|pch|larchmont|sun valley|mid-city|koreatown|culver|inglewood|studio city|north hollywood|pasadena|glendale|hollywood|van nuys|torrance|gardena|hawthorne|lakewood|downtown|dtla|110|405|105|101|605|\b91\b|sepulveda|canoga|woodland hills|reseda|burbank|san pedro|lax|westwood|silver lake|echo park|boyle|vernon|huntington park|maywood|cudahy|norwalk|cerritos|bellflower|los angeles|\bla\b",re.I)
out=open("candidates.txt","w")
n=0
for p in sorted(P.values(),key=lambda x:x["time"]):
    if p["time"]<"2026-12-01T14" or not p["media_types"] or not kw.search(p["text"]): continue
    n+=1; out.write(f'{p["id"]} {p["time"][5:16]}Z @{p["author"]} [{p["media_types"]}] {p["place"]} | {p["text"][:450]}\n')
print(n,len(P))
