import sys, os, json, time, base64
sys.path.insert(0, os.path.dirname(__file__)); from cdp import Tab
OUT = os.path.expanduser("~/fh3d-out/vid"); os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT): os.remove(f"{OUT}/{f}")
tab = Tab("about:blank")
try:
    tab.enable(); tab.device(1280, 800, False, 1); tab.goto("http://localhost:8787/3d/index.html"); print("ready", tab.wait_ready(150)); tab.pump(3)
    tab.call("Page.startScreencast", {"format": "jpeg", "quality": 78, "maxWidth": 1280, "maxHeight": 800, "everyNthFrame": 1})
    pose = lambda pat, dist, el, az, t: f"(()=>{{const s=__v3d.vec.sumps.find(s=>/{pat}/.test(s.name));const c=s.xz;__v3d.rig.flyTo({{tx:c[0],tz:c[1],ty:__v3d.world.h(c[0],c[1]),dist:{dist},el:{el},az:{az}}},5);__v3d.setTime({t},false)}})()"
    seq = [("(()=>{__v3d.setTime(9.5,true);document.getElementById('play').click()})()", 3), ("__v3d.fly('bell')", 11), ("__v3d.fly('i710')", 12), (pose("Bell", 380, .22, 2.6, 17.5) , 9),
           ("__v3d.fly('sepulveda')", 9), ("__v3d.fly('river')", 12), ("(()=>{__v3d.setTime(11,true);__v3d.fly('whittier')})()", 8)]
    for js, secs in seq:
        tab.ev(js); tab.pump(secs); print(js[:40], len(tab.frames), flush=True)
    tab.call("Page.stopScreencast"); tab.pump(1)
    fr = tab.frames; print("frames", len(fr), "span", fr[-1][0] - fr[0][0])
    with open(f"{OUT}/ts.txt", "w") as f:
        for i, (ts, d) in enumerate(fr):
            open(f"{OUT}/{i:05d}.jpg", "wb").write(base64.b64decode(d)); f.write(f"{ts}\n")
    print("v3d errors", tab.ev("JSON.stringify(window.__v3d.errors)"), [e for e in tab.errors if "ObjectMultiplex" not in e and "MaxListeners" not in e and "pbs.twimg" not in e][:5])
finally:
    tab.close()
