import sys, json, time, os
sys.path.insert(0, os.path.dirname(__file__)); from cdp import Tab
OUT = os.path.expanduser("~/fh3d-out"); os.makedirs(OUT, exist_ok=True)
w, h, mob, prefix = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "1", sys.argv[4]; names = sys.argv[5].split(","); extra = sys.argv[6] if len(sys.argv) > 6 else ""
def S(name):   # JS setup per scene: returns expression
    sump = lambda pat: f"(()=>{{const s=__v3d.vec.sumps.find(s=>/{pat}/.test(s.name));return s.xz}})()"
    pose = lambda pat, dist, el, az, t: f"(()=>{{const c={sump(pat)};__v3d.pose({{tx:c[0],tz:c[1],ty:__v3d.world.h(c[0],c[1]),dist:{dist},el:{el},az:{az}}});__v3d.setTime({t},true)}})()"
    return {
      "overview": "(()=>{__v3d.setTime(11,true);__v3d.pose({tx:-3000,tz:-2000,ty:20,dist:26000,el:.62,az:.7})})()",
      "bell_low": pose("Bell", 380, .22, 2.6, 10.5), "bell_mid": pose("Bell", 1500, .5, 2.2, 11.5), "bell_night": pose("Bell", 420, .2, 2.0, 17.2),
      "nlb": pose("Long Beach Blvd", 600, .3, 1.2, 11.0), "pch": pose("PCH", 700, .35, 3.4, 11.5),
      "sepulveda": "(()=>{__v3d.setTime(14,true);__v3d.fly('sepulveda')})()", "hansen": "(()=>{__v3d.setTime(14,true);__v3d.fly('hansen')})()", "whittier": "(()=>{__v3d.setTime(14,true);__v3d.fly('whittier')})()", "santafe": "(()=>{__v3d.setTime(14,true);__v3d.fly('santafe')})()",
      "i710": "(()=>{__v3d.setTime(10.5,true);__v3d.fly('i710')})()", "river": "(()=>{__v3d.setTime(10.5,true);__v3d.fly('river')})()",
      "card": "(()=>{const r=__v3d.vec.reports.filter(r=>r.img&&r.conf==='high'&&r.t>=0)[2]||__v3d.vec.reports.find(r=>r.img&&r.t>=0);__v3d.overlay.items.find(i=>i.kind==='pin'&&i.data.id===r.id).el.click()})()",
      "dawn": pose("Bell", 900, .25, 2.0, 2.8), "ocean": "(()=>{__v3d.pose({tx:-9000,tz:9000,ty:0,dist:12000,el:.18,az:3.4});__v3d.setTime(9,true)})()",
    }[name]
tab = Tab("about:blank")
try:
    tab.enable(); tab.device(w, h, mob, 2 if mob else 1); tab.goto("http://localhost:8787/3d/index.html" + extra)
    print("ready", tab.wait_ready(150)); tab.pump(3)
    tab.ev("document.body.classList.add('hideui')") if "hide" in os.environ.get("FH3D_MODE", "") else None
    for n in names:
        tab.ev(S(n)); tab.pump(float(os.environ.get("FH3D_WAIT", "9")))
        tab.shot(f"{OUT}/{prefix}-{n}.png"); print(n, "fps", round(tab.ev("__v3d.stats.fps||0"), 1), tab.ev("JSON.stringify(__v3d.info().chunks)"), "bt", tab.ev("__v3d.info().buildingTiles"))
    print("v3d errors", tab.ev("JSON.stringify(window.__v3d.errors)")); print("ERRORS", json.dumps([e for e in tab.errors if "ObjectMultiplex" not in e and "MaxListeners" not in e and "pbs.twimg" not in e][:20], indent=1)); print("FAILED", [f for f in tab.failed if "twimg" not in f][:10])
finally:
    tab.close()
