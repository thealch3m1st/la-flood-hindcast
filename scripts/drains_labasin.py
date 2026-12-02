import requests,json,sys,time
B="https://dpw.gis.lacounty.gov/dpw/rest/services/cityworks/cityworks_swmd/FeatureServer/"
layers={39:"channels",7:"debris_basins",13:"pump_stations",36:"spreading_grounds",37:"dams",12:"inlets_outlets",0:"catch_basins"}
env="-118.70,33.68,-117.70,34.35"
fields={0:"OBJECTID,WIDTH,SUBTYPE",12:"OBJECTID,TYPE,NAME,DIAMETER_HEIGHT"}
for lid,name in layers.items():
    feats=[];off=0;tries=0
    while True:
        try:
            r=requests.get(B+f"{lid}/query",params=dict(where="1=1",geometry=env,geometryType="esriGeometryEnvelope",inSR=4326,spatialRel="esriSpatialRelIntersects",outFields=fields.get(lid,"*"),outSR=4326,f="geojson",resultOffset=off,resultRecordCount=2000),timeout=180)
            d=r.json()
        except Exception as e:
            tries+=1; time.sleep(5); print(name,"retry",off,e,flush=True)
            if tries>5: break
            continue
        if "error" in d: print(name,d["error"],flush=True); break
        fs=d.get("features",[]); feats+=fs; off+=len(fs)
        if not fs or (len(fs)<1000 and not d.get("properties",{}).get("exceededTransferLimit") and not d.get("exceededTransferLimit")): break
    json.dump({"type":"FeatureCollection","features":feats},open(f"/workspace/flood-hindcast/drainage/labasin/lacdpw_{name}.geojson","w"))
    print(name,len(feats),flush=True)
