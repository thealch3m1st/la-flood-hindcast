# Box-side: clip LACDPW drainage layers to each hot-spot domain (lon/lat), slim properties, for the Leaflet viewer.
import json, numpy as np
from pyproj import Transformer
from shapely.geometry import shape, box, mapping
import os; R=os.environ.get("FH_ROOT","."); OUT=f"{R}/phase2/viewer/static"
tr=Transformer.from_crs("EPSG:26911","EPSG:4326",always_xy=True)
layers={"mains":"lacdpw_sd_main_lines_domain","laterals":"lacdpw_sd_lateral_lines_domain","channels":"lacdpw_channels_domain",
        "basins":"lacdpw_catch_basins_domain","pumps":"lacdpw_pump_stations_domain","outlets":"lacdpw_inlets_outlets_domain"}
keep={"mains":["NAME","DIAMETER_HEIGHT","WIDTH","Q_DESIGN","OWNER"],"laterals":["NAME","DIAMETER_HEIGHT","WIDTH"],
      "channels":["NAME","WIDTH","DIAMETER_HEIGHT","Q_DESIGN","SOFT_BOTTOM"],"basins":["WIDTH","NO_GRATES","SUBTYPE","OUTLET_DIAMETER","Q_DESIGN","NAME"],
      "pumps":["NAME","ADDRESS","NO_PUMPS","CW_ASSETID"],"outlets":["TYPE","NAME"]}
data={k:json.load(open(f"{R}/drainage/{v}.geojson"))["features"] for k,v in layers.items()}
def rnd(g):
    if isinstance(g,(list,tuple)): 
        return [round(g[0],6),round(g[1],6)] if g and isinstance(g[0],float) else [rnd(x) for x in g]
    return g
doms={}
for d in ["bell","nlb"]:
    M=json.load(open(f"{R}/phase2/inputs/{d}_meta.json")); a,b,x0,c,e,y0=M["transform"]
    xs=[x0,x0+a*M["nx"]]; ys=[y0,y0+e*M["ny"]]
    lon,lat=tr.transform([xs[0],xs[1],xs[1],xs[0]],[ys[0],ys[0],ys[1],ys[1]])
    bb=box(min(lon),min(lat),max(lon),max(lat)); doms[d]=dict(bbox=[min(lon),min(lat),max(lon),max(lat)],corners=list(zip(lat,lon)))
    out={"type":"FeatureCollection","features":[]}; n={}
    for k,fs in data.items():
        n[k]=0
        for f in fs:
            if not f.get("geometry"): continue
            g=shape(f["geometry"])
            if not g.intersects(bb): continue
            g=g.intersection(bb) if g.geom_type!="Point" else g
            if g.is_empty: continue
            p={kk:f["properties"].get(kk) for kk in keep[k] if f["properties"].get(kk) not in (None,"",9999)}
            p["layer"]=k; gm=mapping(g); gm={"type":gm["type"],"coordinates":rnd(json.loads(json.dumps(gm["coordinates"])))}
            out["features"].append({"type":"Feature","properties":p,"geometry":gm}); n[k]+=1
    json.dump(out,open(f"{OUT}/{d}_drains.geojson","w"),separators=(",",":"))
    print(d,n)
json.dump(doms,open(f"{OUT}/domains.json","w"),indent=1)
