import json,subprocess,time,re
def q(s):
    for _ in range(3):
        r=subprocess.run(['curl','-s','-m','90','-A','flood-hindcast-research/1.0','--data-urlencode','data='+s,'https://overpass-api.de/api/interpreter'],capture_output=True,text=True)
        try: return json.loads(r.stdout)['elements']
        except Exception: time.sleep(5)
    return None
def ways(rx,bb,extra=''):
    return q(f'[out:json][timeout:60];way["name"~"{rx}"]{extra}({bb});out geom;')
def nodes_of(el): 
    s={}
    for w in el:
        for nid,g in zip(w['nodes'],w['geometry']): s[nid]=(g['lat'],g['lon'])
    return s
def inter(a,b,bb):
    A=ways(a,bb);B=ways(b,bb)
    if not A or not B: return ('nodata',bool(A),bool(B))
    na,nb=nodes_of(A),nodes_of(B); sh=[na[k] for k in na if k in nb]
    if sh: return [round(sum(x[0] for x in sh)/len(sh),5),round(sum(x[1] for x in sh)/len(sh),5),len(sh)]
    # nearest approach
    best=min(((abs(p[0]-r[0])+abs(p[1]-r[1]),p) for p in na.values() for r in nb.values()))
    return ['nearest',round(best[1][0],5),round(best[1][1],5),round(best[0]*111000)]
def center(rx,bb):
    A=ways(rx,bb)
    if not A: return None
    pts=[(g['lat'],g['lon']) for w in A for g in w['geometry']]
    return [round(sum(p[0] for p in pts)/len(pts),5),round(sum(p[1] for p in pts)/len(pts),5),len(A)]
if __name__=='__main__':
    R={}
    jobs={
     'lindero':lambda:inter("^Lake Lindero Drive$","^Thousand Oaks Boulevard$","34.12,-118.80,34.17,-118.72"),
     'lq':lambda:inter("^Adams Street$","^(Highway 111|Washington Street|Calle Tampico)$|111","33.68,-116.35,33.74,-116.25"),
     'laguna_lewis':lambda:inter("^Laguna Road$","^Lewis Road$","34.12,-119.10,34.20,-119.00"),
     'woodley_burbank':lambda:inter("^Burbank Boulevard$","^Woodley Avenue$","34.15,-118.52,34.19,-118.45"),
     'sr22_grand':lambda:inter("^Grand Avenue$","Garden Grove Freeway|California 22|State Route 22","33.76,-117.95,33.80,-117.84"),
     'piuma':lambda:center("^Piuma Road$","34.05,-118.75,34.12,-118.65"),
     'triunfo':lambda:center("^Triunfo Canyon Road$","34.10,-118.85,34.20,-118.70"),
     'potrero':lambda:center("^Potrero Road$","34.10,-118.95,34.25,-118.80"),
     'fletcher':lambda:center("^North Fletcher Drive$|^Fletcher Drive$","34.07,-118.26,34.12,-118.22"),
     'sanvicente_bundy':lambda:inter("^San Vicente Boulevard$","^Bundy Drive$","34.03,-118.50,34.07,-118.45"),
    }
    for k,f in jobs.items():
        R[k]=f(); print(k,R[k],flush=True); time.sleep(2)
    json.dump(R,open('osm_res.json','w'),indent=1)
