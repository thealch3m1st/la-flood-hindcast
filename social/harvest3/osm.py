import json,urllib.request,urllib.parse,time
EP="https://overpass-api.de/api/interpreter"
def q(s):
    for _ in range(3):
        try:
            r=urllib.request.urlopen(urllib.request.Request(EP,data=urllib.parse.urlencode({"data":s}).encode(),headers={"User-Agent":"flood-hindcast-research/1.0"}),timeout=60)
            return json.load(r)
        except Exception as e: err=e; time.sleep(3)
    print("ERR",err); return None
def inter(a,b,bbox):
    s,w,n,e=bbox
    d=q(f'[out:json][timeout:50];way["name"~"{a}"]({s},{w},{n},{e});node(w)->.na;way["name"~"{b}"]({s},{w},{n},{e});node(w)->.nb;node.na.nb;out;')
    if not d or not d['elements']: return None
    el=d['elements']; return [round(sum(x['lat'] for x in el)/len(el),5),round(sum(x['lon'] for x in el)/len(el),5),len(el)]
def way_center(a,bbox):
    s,w,n,e=bbox
    d=q(f'[out:json][timeout:50];way["name"~"{a}"]({s},{w},{n},{e});out center;')
    if not d or not d['elements']: return None
    el=d['elements']; return [round(sum(x['center']['lat'] for x in el)/len(el),5),round(sum(x['center']['lon'] for x in el)/len(el),5),len(el)]
def waterway_cross(wname,road,bbox):
    s,w,n,e=bbox
    d=q(f'[out:json][timeout:50];way["waterway"]["name"~"{wname}"]({s},{w},{n},{e});node(w)->.na;way["name"~"{road}"]({s},{w},{n},{e});node(w)->.nb;node.na.nb;out;')
    if d and d['elements']:
        el=d['elements']; return [round(sum(x['lat'] for x in el)/len(el),5),round(sum(x['lon'] for x in el)/len(el),5),len(el)]
    return None
if __name__=="__main__":
    R={}
    R['lindero']=inter("Lake Lindero","Thousand Oaks",(34.12,-118.80,34.17,-118.72))
    R['lq']=inter("Highway 111|Washington","Adams",(33.68,-116.35,33.74,-116.25)) 
    R['laguna_lewis']=inter("Laguna Road","Lewis Road",(34.12,-119.10,34.20,-119.00))
    R['woodley_burbank']=inter("Burbank Boulevard","Woodley Avenue",(34.15,-118.52,34.19,-118.45))
    R['sr22_grand']=inter("Garden Grove Freeway|Chapman|22","Grand Avenue",(33.76,-117.92,33.80,-117.84))
    R['piuma']=way_center("Piuma Road",(34.05,-118.75,34.12,-118.65))
    R['triunfo']=way_center("Triunfo Canyon",(34.10,-118.85,34.20,-118.70))
    R['potrero']=way_center("Potrero Road",(34.10,-118.95,34.25,-118.80))
    R['sar405']=waterway_cross("Santa Ana River","San Diego Freeway|405",(33.66,-118.00,33.75,-117.88))
    R['calleguas_pch']=waterway_cross("Calleguas","Pacific Coast Highway|California 1|Highway 1",(34.08,-119.15,34.14,-119.05))
    json.dump(R,open('osm_res.json','w'),indent=1); print(R)
