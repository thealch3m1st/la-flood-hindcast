import json, csv, datetime as dt
P=json.load(open("posts_all.json"))

# curated placements: id -> (location_text, lat, lon, method, confidence, uncert_m, depth, depth_basis, report_kind, notes)
C={
"2127956647159169517":("NB I-710 approaching Atlantic Blvd/Bandini Blvd exit (sign: Atlantic N 1 1/4 mi, Atlantic S/Bandini E 1 1/2 mi), Bell/Bell Gardens, near Gage Ave",33.977,-118.168,"overhead guide sign + 15 ft clearance overpass read from video frames; consistent with NWS LSR 'car stuck on I-710 near Gage Ave' 01:12Z","medium",800,"~0.15-0.3 m","rough visual: water across all visible lanes, car at right throwing wake at lower-wheel height","eyewitness video (repost; watermark @e_bencomo213 Instagram)","Filmed after dark and before 02:42Z post, so ~00:45-02:42Z Dec 2. Same clip as LiveStormChaser 2127984973525184567."),
"2127984973525184567":("NB I-710 near Atlantic Blvd, Bell area",33.977,-118.168,"text + same footage as Kevin Dalton clip","medium",800,"","","aggregator repost (credit e_bencomo213)","duplicate of 2127956647159169517; also lists CHP closures SB at Long Beach Blvd and PCH, 3 NB lanes at PCH"),
"2128001621611491362":("I-710 near Atlantic Blvd",33.985,-118.172,"text only (Atlantic Blvd interchange, Commerce/Bell)","low",1500,"","","eyewitness or repost video","may duplicate the e_bencomo213 clip"),
"2128030553379385402":("I-710 at Atlantic Blvd exit",33.985,-118.172,"text only","low",1500,"","","video (likely repost)","may duplicate the e_bencomo213 clip"),
"2127949140097478943":("near Florence Ave, Bell Gardens (I-710 closures nearby)",33.9682,-118.1678,"text; placed at Florence Ave/I-710 crossing (OSM)","low",1200,"","","storm chaser video",""),
"2127875190587896257":("'Firestone/Florence' office (likely Florence-Firestone, unincorporated LA)",33.962,-118.243,"text only; ambiguous between Florence-Firestone community and Firestone Blvd/Florence Ave","low",2500,"","","eyewitness video+photo","author blames clogged drains"),
"2127979366923874402":("I-710 NB and SB at Long Beach Blvd, North Long Beach",33.8626,-118.1994,"text, OSM crossing of Long Beach Blvd over I-710","high",300,"","water covering all lanes both directions (text)","reporter video (KNX)",""),
"2128141275622981870":("I-710 all lanes under Long Beach Blvd, North Long Beach",33.8626,-118.1994,"text, OSM crossing","high",300,"","all lanes still flooded next morning (text)","reporter video (KNX)","persistence observation ~06:56 AM PST Dec 2"),
"2128151490842001454":("I-710 at Long Beach Blvd exit",33.8626,-118.1994,"text","high",400,"","","video (Fox 11 footage repost)","morning Dec 2"),
"2128118332100354347":("I-710 Long Beach, two closed sections",33.8626,-118.1994,"text + ABC7 article (Long Beach Blvd and Willow/PCH sections)","medium",1500,"","","TV news video",""),
"2127979691177115926":("I-710 NB all lanes closed at Long Beach Blvd",33.8626,-118.1994,"agency text","high",300,"","closure (no depth)","agency (Caltrans D7)",""),
"2128142584346456221":("I-710 closed both directions Long Beach Blvd to Artesia Blvd",33.868,-118.196,"agency text; midpoint of segment","high",700,"","closure (no depth)","agency (Caltrans D7)","segment, not point"),
"2128122035746550039":("I-710 NB/SB between Artesia Blvd and Long Beach Blvd",33.868,-118.196,"agency text; segment midpoint","high",700,"","closure","agency (Go511 SigAlert)",""),
"2128138755471270223":("I-710 near Long Beach Blvd, Caltrans pumping",33.8626,-118.1994,"agency text","high",400,"","closure; pumping ongoing","agency (Go511)",""),
"2127938564680016225":("I-710 both directions shut near PCH; Harry Bridges Blvd at Alameda St also closed",33.7899,-118.2078,"text; OSM PCH crossing of I-710","medium",500,"","closure (no depth)","reporter video (KNX)","second location Harry Bridges/Alameda ~33.7748,-118.2396 (medium)"),
"2127843111535796693":("Harry Bridges Blvd, Wilmington (sign 'flooded'); SB I-110 near Carson St crash",33.7745,-118.265,"text; exact spot on Harry Bridges unknown","low",1500,"","","reporter video (KNX)","early: 11:11 AM PST Dec 1"),
"2127923088096444915":("CHP cruiser stuck in flooding on I-710 (Willow St per Long Beach Post photo caption)",33.8046,-118.2074,"LBPost article caption; OSM exit 3B node near Willow St","medium",500,"","vehicle stuck (depth not measured)","news photo",""),
"2127999611541586195":("flooded I-710, motorists at a crawl through deep water (KTLA article: 710 in Bell, Priscilla Flores)",33.975,-118.168,"KTLA article caption","low",1500,"","'frighteningly deep' (text, no number)","TV news photo/video",""),
"2127916005133529420":("many roads around Long Beach",33.80,-118.17,"text: city-level only","low",6000,"","","meteorologist photo","area report, not point"),
"2127929606749802583":("Downtown Long Beach, water quickly rising",33.7701,-118.1937,"text: neighborhood-level","low",1500,"","","eyewitness video+photo",""),
"2127906432880464111":("I-710 'flooded in 3 places, impassable in 1' (drive ~2 PM PST)",None,None,"text gives no locations","unplaced","","","","eyewitness video","observation time ~22:00Z Dec 1"),
"2128058710551310782":("'newly fixed part of the 710'",None,None,"no location in text","unplaced","","","'deep water' (text)","video (repost)",""),
"2128008291473391620":("I-710 Long Beach",None,None,"city-level only","unplaced","","","","aggregator video (credit @TaraBull)",""),
"2128119496003178606":("I-710 Long Beach",None,None,"city-level only","unplaced","","","","aggregator video",""),
"2127945275977187646":("street between Western and Normandie Aves, South LA ('early Tuesday')",None,-118.30,"cross-street range only; no north-south position","unplaced","","","","TV news video","lon known roughly, lat unknown"),
"2127946154004635739":("Downtown LA, Alameda St and Ord St",34.0597,-118.2376,"named intersection","medium",200,"","street getting flooded (text)","eyewitness video","6:01 PM PST Dec 1"),
"2128014199133733031":("Downtown LA, outside a commercial building",34.045,-118.25,"text: neighborhood-level","low",2000,"","water inside building (photo)","eyewitness photos",""),
"2127887724451410299":("Wilshire/Vermont Metro station",34.0625,-118.2910,"named station","medium",200,"","","video","same clip reposted by @davidjeremif 2127925152692473940"),
"2128206839817105497":("Larchmont, flooded street (man on raft)",34.0745,-118.3237,"neighborhood-level (Larchmont Blvd)","low",1000,"","deep enough to paddle a raft (text/video)","TV news video",""),
"2127847729523241251":("Sepulveda Basin, Van Nuys (Burbank Blvd 405-Havenhurst closed)",34.1735,-118.4850,"named area/road","medium",1000,"","","TV news video","flood-control basin filling as designed"),
"2127928735504691315":("Sepulveda Basin, Burbank Blvd 405 to Havenhurst",34.1735,-118.4850,"named area/road","medium",1000,"claimed 'halfway up the light posts' (unverified)","text claim","video",""),
"2127859732077842840":("Lankershim Blvd bridge over LA River, Studio City/Universal City",34.1393,-118.3613,"named bridge","medium",300,"","claim: water overtopping river walls (unverified)","aggregator video",""),
"2127881055789309957":("I-5 NB near Lankershim Blvd, Sun Valley: lanes 2-4 blocked by roadway flooding",34.2190,-118.3785,"agency text, interchange","medium",500,"","lane blockage","agency (Go511 SigAlert)",""),
"2127935882250592681":("Tujunga Ave, North Hollywood (cars stranded)",34.165,-118.379,"street name only","low",2000,"","","storm chaser video",""),
"2127827087335846137":("Sun Valley streets, muddy water",34.217,-118.37,"neighborhood-level","low",2500,"","","eyewitness video","early: 10:08 AM PST Dec 1"),
"2128001242026877387":("Sun Valley near Hollywood Burbank Airport (Reuters)",34.205,-118.37,"caption neighborhood-level","low",2000,"","","wire photo","photo time Dec 1 (exact time unknown)"),
"2127882076833931546":("North Hollywood subway station (earlier) / Sunland-Tujunga",34.1687,-118.3767,"named station","low",1000,"","","eyewitness video",""),
"2128157244478898273":("Santa Monica Third Street Promenade standing water; Venice Beach; Brentwood",34.0160,-118.4965,"named places (multiple)","low",1500,"","","local news video",""),
"2128044650850295813":("I-405 off Wilshire: NO flooding",34.0600,-118.4480,"text","medium",800,"0 m (no flooding reported)","negative report","eyewitness video","useful as a dry control point; 12:32 AM PST Dec 2"),
"2127861165946544129":("Port of Long Beach, maintenance crews draining flooding",33.754,-118.216,"agency text, port-level","low",3000,"","","agency photo",""),
"2128002811577147869":("Wilmington properties with up to 10 inches of water",33.785,-118.262,"text: neighborhood-level","low",2500,"up to ~0.25 m (10 in, reported)","secondary news text","media outlet photos",""),
"2128200980135117276":("I-710 Long Beach all lanes closed",None,None,"city-level only","unplaced","","","","aggregator video",""),
}
def pst(t): 
    d=dt.datetime.fromisoformat(t.replace("Z","+00:00")); return (d-dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M PST")
rows=[]
for i,(loc,la,lo,meth,conf,unc,depth,db,kind,notes) in C.items():
    p=P.get(i)
    if p is None: print("missing",i); continue
    rows.append(dict(report_id="x_"+i,source="X post",url=f"https://x.com/{p['author']}/status/{i}",time_utc=p["time"],time_pst=pst(p["time"]),author="@"+str(p["author"]),report_kind=kind,location_text=loc,lat=la if la is not None else "",lon=lo if lo is not None else "",location_method=meth,location_confidence=conf,location_uncertainty_m=unc,water_depth_est=depth,depth_basis=db,media_types=p["media_types"],media_urls=p["media_urls"],text=p["text"][:500],notes=notes))
# NWS LSRs (official spotter/public/law-enforcement reports) for validation
L=json.load(open("../nws/nws_lsr_LOX_LAcounty_flood_rain_20261130_20261202.geojson"))
for f in L["features"]:
    q=f["properties"]
    if q["typetext"] not in("FLASH FLOOD","FLOOD"): continue
    rows.append(dict(report_id="lsr_"+q["valid"].replace(":","")+"_"+q["city"].replace(" ","_"),source="NWS LSR (IEM archive)",url="https://mesonet.agron.iastate.edu/lsr/",time_utc=q["valid"],time_pst=pst(q["valid"]),author="NWS LOX / "+str(q.get("source")),report_kind="official local storm report",location_text=f"{q['city']}: {q.get('remark') or ''}"[:300],lat=q["lat"],lon=q["lon"],location_method="LSR coordinates (rounded to ~0.01 deg)",location_confidence="medium",location_uncertainty_m=1000,water_depth_est="",depth_basis="",media_types="",media_urls="",text=q.get("remark") or "",notes="remark is not about flooding" if ("Tree down" in (q.get("remark") or "") or "rockslide" in (q.get("remark") or "").lower()) else ""))
fields=list(rows[0].keys())
with open("../flood_reports.csv","w",newline="") as fh:
    w=csv.DictWriter(fh,fieldnames=fields); w.writeheader(); w.writerows(rows)
feats=[{"type":"Feature","geometry":{"type":"Point","coordinates":[r["lon"],r["lat"]]},"properties":{k:v for k,v in r.items() if k not in("lat","lon")}} for r in rows if r["lat"]!="" and r["lon"]!=""]
json.dump({"type":"FeatureCollection","features":feats},open("../flood_reports.geojson","w"),indent=1)
x=[r for r in rows if r["source"]=="X post"]
print("X posts:",len(x),"placed:",sum(1 for r in x if r["lat"]!=""),"by conf:",{c:sum(1 for r in x if r["location_confidence"]==c) for c in("high","medium","low","unplaced")})
print("LSR rows:",len(rows)-len(x),"geojson features:",len(feats))
