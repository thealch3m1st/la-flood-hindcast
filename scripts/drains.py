import requests,json,sys
B="https://dpw.gis.lacounty.gov/dpw/rest/services/cityworks/cityworks_swmd/FeatureServer/"
layers={0:"catch_basins",12:"inlets_outlets",13:"pump_stations",19:"sd_lateral_lines",27:"sd_main_lines",39:"channels",92:"maintenance_holes"}
env="-118.26,33.76,-118.12,34.02"
for lid,name in layers.items():
    feats=[];off=0
    while True:
        r=requests.get(B+f"{lid}/query",params=dict(where="1=1",geometry=env,geometryType="esriGeometryEnvelope",inSR=4326,spatialRel="esriSpatialRelIntersects",outFields="*",outSR=4326,f="geojson",resultOffset=off,resultRecordCount=1000),timeout=180)
        try: d=r.json()
        except Exception:
            import time; time.sleep(5); print(name,"retry",off,r.status_code,r.text[:100],flush=True); continue
        fs=d.get("features",[])
        if "error" in d: print(name,d["error"]); break
        feats+=fs; off+=len(fs)
        if len(fs)<1000 and not d.get("properties",{}).get("exceededTransferLimit") and not d.get("exceededTransferLimit"): break
        if not fs: break
    json.dump({"type":"FeatureCollection","features":feats},open(f"drainage/lacdpw_{name}_domain.geojson","w"))
    print(name,len(feats),flush=True)
