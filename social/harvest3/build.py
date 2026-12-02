import json,csv,re,os,glob,datetime as dt
from collections import Counter
from PIL import Image
from pathlib import Path
S=str(Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))/"social")+"/"
exec(open('dec.py').read())
cache=json.load(open('geocache.json'))
OSM=json.load(open('osm_res.json')) if os.path.exists('osm_res.json') else {}
# ---- refined coordinates (lat,lon,uncertainty_m, method)
FLET=(34.1045,-118.2590)
GEO_OVR={
 'Laguna Road, Camarillo, CA':(34.1703,-119.0634,1500,'road centroid (OSM Laguna Rd); KTLA/ABC7 text: near Lewis Rd'),
 'Lake Lindero Drive and Thousand Oaks Boulevard, Agoura Hills, CA':(34.1553,-118.7590,1200,'Nominatim Thousand Oaks Blvd segment near Lake Lindero Dr; exact intersection not resolved'),
}
def geo(q):
    if q in GEO_OVR: return GEO_OVR[q]
    g=cache.get(q)
    if not g: return None
    ql=q.lower()
    if g[2]==q and ' and ' in ql: unc,m=400,'Nominatim intersection'
    elif re.match(r'^[A-Z]\w+, ?[A-Z]{2}$|^[\w\. ]+, CA$',q) and q.count(',')==1: unc,m=5000,'Nominatim city-level centroid'
    else: unc,m=1500,'Nominatim street/landmark level (fallback; exact point not resolved)'
    if g[2]!=q: unc=max(unc,2500); m='Nominatim fallback ('+g[2]+')'
    return (g[0],g[1],unc,m)
# ---- targeted refinements from web evidence (see notes in why)
REF={}
def ref(ids,lat,lon,conf,unc,method,add):
    for i in ids: REF[i]=(lat,lon,conf,unc,method,add)
ref([110],34.15796,-118.49572,'high',60,'street address from Citizen incident page','Citizen incident page lists 16640 Ventura Blvd (Encino); this tweet is the same incident text. ')
ref([236,254,281,292,293,330,336],34.1703,-119.0634,'med',1500,'OSM road centroid (Laguna Rd)','KTLA video page places the washout near Lewis Rd, Camarillo (Calleguas Creek levee breach). ')
ref([130],34.38446,-118.53110,'med',500,'OSM/Nominatim Railroad Ave; address block from Westside Current','Westside Current/LACoFD: rescue in 25800 block of Railroad Ave, Santa Clarita, call ~04:50 PST Dec 1. ')
ref([162,167,172,226,319],34.38446,-118.53110,'low',1500,'inferred Railroad Ave rescue site','Footage matches the widely reported Santa Clarita river rescue (25800 block Railroad Ave per Westside Current); not stated in this post. ')
ref([187,299],FLET[0],FLET[1],'low',2000,'inferred from LAFD incident text','Unconfirmed inference: the only reported LA River rafter rescue was ~2498 N Fletcher Dr, Elysian Valley ~11:30 PST Dec 1 (LAFD INC#0944); poster does not name the reach. ')
ref([65,67,77,83,114],34.1722,-118.4814,'med',500,'intersection recalled from map (Burbank Blvd/Woodley Ave)','CBS LA: Burbank Blvd & Woodley Ave intersection completely underwater just before 10:00 PST Dec 1 (aerial). ')
# ---- depth bins
def dbin(s):
    s=(s or '').lower()
    if s in ('<0.1m','0.1-0.3m','0.3-0.6m','0.6-1.0m','>1.0m'): return s
    if not s or s in('unknown',): return 'unknown'
    if s in('n/a',) or 'basin' in s or 'channel' in s or 'river' in s or 'no flooding' in s: return 'n/a'
    if s=='>0.3m': return 'unknown'
    nums=[float(x) for x in re.findall(r'\d+\.?\d*',s)]
    if not nums or 'light posts' in s: return 'unknown'
    v=nums[-1]
    if 'in' in s and 'm' not in s.replace('in',''): v*=0.0254
    if '10 in' in s: v=0.25
    return '<0.1m' if v<0.1 else '0.1-0.3m' if v<=0.3 else '0.3-0.6m' if v<=0.6 else '0.6-1.0m' if v<=1.0 else '>1.0m'
def pst(t):
    d=dt.datetime.strptime(t[:19],'%Y-%m-%dT%H:%M:%S')-dt.timedelta(hours=8); return d.strftime('%Y-%m-%d %H:%M PST')
def region(lat,lon):
    if lat is None: return ''
    if lon>-117.6: return 'Riverside/San Bernardino Co. (outside LA domain)'
    if lat<33.9 and lon>-118.0: return 'Orange Co. (outside LA domain)'
    if lat>34.1 and lon<-118.82: return 'Ventura Co. (neighbor, outside LA domain)'
    return 'LA Co.'
# ---- load
ex=list(csv.DictReader(open(S+'../flood_reports.csv')))
exid={e['report_id'] for e in ex}
reps=json.load(open('reps.json'))
byid={}
def thumb_src(pid):
    fr=sorted(glob.glob(S+f'frames/{pid}_*_*.jpg'))
    if fr:
        k0=[f for f in fr if re.search(rf'{pid}_0_\d+\.jpg$',f)] or fr
        return k0[len(k0)//2]
    ph=sorted(glob.glob(S+f'media/{pid}_*.jpg'))
    return ph[0] if ph else None
def mkthumb(src,rid):
    if not src: return ''
    out=S+f'thumbs/{rid}.jpg'
    try:
        im=Image.open(src).convert('RGB'); im.thumbnail((320,320)); im.save(out,quality=80); return f'thumbs/{rid}.jpg'
    except Exception as e: return ''
rows=[]
cols=['report_id','source','url','time_utc','time_pst','author','report_kind','location_text','lat','lon','location_method','location_confidence','location_uncertainty_m','water_depth_est','depth_basis','depth_bin','flow_direction','capture_time_est','capture_time_basis','media_types','media_urls','local_media','thumb','reposts','region','set_origin','text','notes']
rep_by_exid={}
for r in reps:
    if 'x_'+r['id'] in exid: rep_by_exid['x_'+r['id']]=r
def postlinks(r): 
    L=[]
    for k in r.get('vis_dups',[])+r.get('reposts',[]):
        k=str(k).split('/')[-1]
        L.append(f'https://x.com/i/status/{k}')
    return L
for e in ex:
    rid=e['report_id']; pid=rid.split('_',1)[1] if rid.startswith('x_') else None
    lat=float(e['lat']) if e['lat'] else None; lon=float(e['lon']) if e['lon'] else None
    conf={'medium':'med'}.get(e['location_confidence'],e['location_confidence'])
    rp=postlinks(rep_by_exid[rid]) if rid in rep_by_exid else []
    th=mkthumb(thumb_src(pid),rid) if pid else ''
    o=dict(e); o.update(location_confidence=conf,depth_bin=dbin(e['water_depth_est']),flow_direction='',capture_time_est=e['time_pst'] if e['report_kind']!='' else '',capture_time_basis='post/report time (upper bound; see notes)' if pid else 'NWS report valid time',local_media=';'.join(glob.glob(S+f'media/{pid}_*')) if pid else '',thumb=th,reposts=';'.join(rp),region=region(lat,lon),set_origin='v1')
    if e['source'].startswith('NWS'): o['capture_time_est']=e['time_pst']
    rows.append(o)
# ---- new reps
drop=0; used=0
for r in reps:
    rid='x_'+r['id']
    if rid in exid: continue
    d=D.get(r['idx'])
    if d is None: print('NO DECISION',r['idx']); continue
    if 'drop' in d: drop+=1; continue
    lat,lon,conf,why=d['lat'],d['lon'],d['conf'],d['why']; lat0=lat; unc='';meth='';
    extra=''
    if isinstance(lat,str):
        g=geo(lat[4:])
        if g: lat,lon,unc,meth=g
        else: lat=lon=None; conf='unplaced'; why+=' [geocode failed]'
    elif lat is not None: meth='coordinates typed from map/landmark/on-screen text (see reason)'; unc={'high':100,'med':500,'low':3000}[conf] if conf!='unplaced' else ''
    if conf=='high' and isinstance(d['lat'],str): conf='med'
    if r['idx'] in REF:
        la,lo,cf,un,me,add=REF[r['idx']]
        if conf!='high' or r['idx']==110: lat,lon,conf,unc,meth=la,lo,cf,un,me; why=add+why
    if lat is None: conf='unplaced'
    pt=pst(r['time']); cap=d.get('cap') or ''
    vids=[u for u in r['media_urls'].split(';') if u]
    pids=r['id']
    th=mkthumb(thumb_src(pids),rid)
    used+=1
    rows.append(dict(report_id=rid,source='X post',url=r.get('url') or f"https://x.com/{r['author']}/status/{r['id']}",time_utc=r['time'],time_pst=pt,author='@'+r['author'],report_kind='X post with media',
      location_text=(lat0[4:] if isinstance(lat0,str) else why.split(';')[0].split(' - ')[0][:140]),lat=lat if lat is not None else '',lon=lon if lon is not None else '',location_method=meth,location_confidence=conf,location_uncertainty_m=unc,
      water_depth_est=d['depth'],depth_basis='visual estimate from frames' if d['depth'] not in ('unknown','n/a') else '',depth_bin=dbin(d['depth']),flow_direction=d['flow'],
      capture_time_est=cap or pt,capture_time_basis='stated/inferred: '+cap if cap else 'post time (upper bound)',media_types=r.get('media_types',''),media_urls=r['media_urls'],
      local_media=';'.join(r.get('files',[])),thumb=th,reposts=';'.join(postlinks(r)),region=region(lat,lon) if lat is not None else '',set_origin='v2',text=r['text'],notes=why))
print('new x rows',used,'dropped',drop)
# ---- web rows (no downloaded media; page URLs)
def W(rid,url,src,t_pst,kind,loc,lat,lon,conf,unc,meth,why,depth,bin_,cap,mt='photo/video (web page)',author=''):
    rows.append(dict(report_id=rid,source=src,url=url,time_utc='',time_pst=t_pst,author=author,report_kind=kind,location_text=loc,lat=lat,lon=lon,location_method=meth,location_confidence=conf,location_uncertainty_m=unc,
      water_depth_est=depth,depth_basis='caption only' if depth else '',depth_bin=bin_,flow_direction='',capture_time_est=cap,capture_time_basis='article/caption time',media_types=mt,media_urls=url,local_media='',thumb='',reposts='',region=region(lat,lon),set_origin='v2-web',text='',notes=why))
W('web_cbs_sepulveda','https://www.cbsnews.com/losangeles/live-updates/southern-california-winter-storm-flooding-evacuations/','CBS LA aerial video','2026-12-01 13:44 PST','news aerial video','Burbank Blvd & Woodley Ave, Sepulveda Basin, Encino/Van Nuys',34.1722,-118.4814,'med',500,'intersection named in caption; coordinates from map','CBS LA: intersection "appeared to be completely underwater just before 10 a.m." Dec 1 (aerial video, 2:19). Coordinates approximate to the intersection.','','n/a','2026-12-01 ~09:55 PST')
W('web_cbs_newburypark','https://www.cbsnews.com/losangeles/video/video-shows-neighborhood-in-newbury-parked-experiencing-severe-flooding/','CBS LA resident video (Henry Chung)','2026-12-01 12:20 PST','resident video','Newbury Park neighborhood (street not named)',34.1837,-118.9118,'low',3000,'town-level centroid; street not stated','Garage flooded "several feet" (Tesla totaled); entire street flooded.','several feet (garage)','>1.0m','2026-12-01 morning (<12:20 PST)',author='Henry Chung via CBS LA')
W('web_cbs_moorpark','https://www.cbsnews.com/losangeles/live-updates/southern-california-winter-storm-flooding-evacuations/','CBS LA video','2026-12-01 12:19 PST','news video','Villa del Arroyo / Via del Arroyo mobile home park, Moorpark',34.2906,-118.8351,'med',400,'named mobile home park geocoded (Nominatim)','Residents knee-deep walking flooded streets; storm drains backed up (Arroyo Simi nearby).','knee-deep (~0.5 m)','0.3-0.6m','2026-12-01 morning (<12:19 PST)')
W('web_lbpost_710_longbeach','https://lbpost.com/news/el-nino/710-flooded-when-reopen-wednesday-rain','Long Beach Post photos (T. R. Cordova)','2026-12-02 ~11:00 PST','news photos (3)','I-710 NB at Long Beach Blvd, Long Beach',33.86286,-118.19948,'high',150,'caption names I-710 at Long Beach Blvd; point = OSM Long Beach Blvd overpass on I-710','Caltrans pumping; two vehicles submerged on NB I-710 at Long Beach Blvd; whole freeway closed Artesia-Long Beach Blvd. Photos taken Wed Dec 2 (aftermath).','vehicles submerged (>0.5 m)','0.6-1.0m','2026-12-02 morning',author='Thomas R. Cordova / Long Beach Post')
W('web_lbpost_710_chp','https://lbpost.com/news/el-nino/710-flooded-when-reopen-wednesday-rain','Long Beach Post article text (+ Threads post of CHP cruiser)','2026-12-02 ~11:00 PST','photo (CHP cruiser stuck, Threads post)','I-710 near Willow St / Long Beach Blvd, Long Beach',33.86286,-118.19948,'low',2500,'article says "near Willow Street and near Long Beach Boulevard"; placed at Long Beach Blvd end','Several vehicles including a CHP cruiser got stuck on Tue Dec 1; photo itself not downloaded (Threads).','','unknown','2026-12-01 evening')
W('web_westsidetoday_sanvicente','https://westsidetoday.com/2026/12/02/footage-shows-floods-across-west-los-angeles/','WestsideToday footage / Westside Current','2026-12-02','video','San Vicente Blvd WB between Montana Ave and Bundy Dr, Brentwood',34.0512,-118.4770,'low',800,'road segment named; coordinate approximate (segment midpoint estimated, not resolved on map)','Partial WB closure due to flooding (Westside Current).','','unknown','2026-12-01')
W('web_westsidetoday_venice_canals','https://westsidetoday.com/2026/12/02/footage-shows-floods-across-west-los-angeles/','WestsideToday footage / Yo! Venice','2026-12-02','video','Venice Canals, Los Angeles',33.9843,-118.4655,'low',500,'named neighborhood feature; coordinate approximate','Canal-side residential streets submerged.','','unknown','2026-12-01')
W('web_westsidetoday_venice_beach','https://westsidetoday.com/2026/12/02/footage-shows-floods-across-west-los-angeles/','WestsideToday footage / Yo! Venice','2026-12-02','video','Venice Beach, Los Angeles',33.9800,-118.4688,'low',800,'beach-level centroid (Nominatim)','Runoff cut a channel across the beach.','','n/a','2026-12-01')
W('web_getty_triunfo','https://www.gettyimages.com.au/detail/news-photo/vans-pilled-on-the-side-of-triunfo-creek-at-triunfo-canyon-news-photo/2307253249','Getty Images (news photo)','2026-12-01','news photo','Triunfo Creek at Triunfo Canyon Rd, Agoura Hills',OSM.get('triunfo',[34.14133,-118.82726])[0],OSM.get('triunfo',[34.14133,-118.82726])[1],'low',2500,'caption names creek crossing; coordinate is OSM Triunfo Canyon Rd centroid','Vans piled up beside Triunfo Creek after flooding.','','unknown','2026-12-01',author='Getty')
W('web_getty_la_river_atwater','https://www.gettyimages.hk/detail/%E6%96%B0%E8%81%9E%E7%85%A7%E7%89%87/bike-path-along-the-los-angeles-river-is-submerged-by-rising-%E6%96%B0%E8%81%9E%E7%85%A7%E7%89%87/2307251517','AFP/Getty (E. Laurent) news photos x2','2026-12-01','news photos','LA River bike path, Atwater Village',34.1187,-118.2624,'low',1200,'caption: Atwater; Nominatim neighborhood centroid','Bike path along the LA River submerged; person walking on flooded path.','','unknown','2026-12-01',author='Etienne Laurent / AFP')
W('web_getty_pch_palisades','https://www.gettyimages.de/editorial-images/news/event/major-storm-brings-heavy-rain-and-threats-of-flooding-to-southern-california/776599638','Getty gallery / USA Today','2026-12-01','news photo','Pacific Coast Highway, Pacific Palisades',34.0390,-118.5530,'low',2500,'caption-level; coordinate approximate','Rainwater flowing over a wall onto PCH.','','unknown','2026-12-01')
for r in rows:
    if r['report_id']=='web_getty_triunfo': r['region']='LA Co. (Agoura Hills/Westlake border)'
# ---- write
for r in rows:
    for c in cols: r.setdefault(c,'')
os.makedirs(S,exist_ok=True)
with open(S+'flood_media_v2.csv','w',newline='') as f:
    w=csv.DictWriter(f,cols,extrasaction='ignore'); w.writeheader(); w.writerows(rows)
feats=[]
for r in rows:
    props={k:v for k,v in r.items() if k not in('lat','lon')}
    g=None
    if r['lat']!='' and r['lon']!='': g={'type':'Point','coordinates':[float(r['lon']),float(r['lat'])]}
    feats.append({'type':'Feature','geometry':g,'properties':props})
json.dump({'type':'FeatureCollection','features':feats},open(S+'flood_media_v2.geojson','w'))
c=Counter((r['set_origin'],r['location_confidence']) for r in rows); print(sorted(c.items()))
print(len(rows),Counter(r['location_confidence'] for r in rows),Counter(r['region'] for r in rows))
print('thumbs',len(os.listdir(S+'thumbs')),'rows with thumb',sum(1 for r in rows if r['thumb']))
