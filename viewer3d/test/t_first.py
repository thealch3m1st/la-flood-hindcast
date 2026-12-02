import sys, json, time, os
sys.path.insert(0, os.path.dirname(__file__)); from cdp import Tab
OUT = os.path.expanduser("~/fh3d-out"); os.makedirs(OUT, exist_ok=True)
w, h, mob = (int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "1") if len(sys.argv) > 3 else (1280, 800, False)
name = sys.argv[4] if len(sys.argv) > 4 else "first"; extra = sys.argv[5] if len(sys.argv) > 5 else ""
tab = Tab("about:blank")
try:
    tab.enable(); tab.device(w, h, mob, 2 if mob else 1); tab.goto("http://localhost:8787/3d/index.html" + extra)
    ok = tab.wait_ready(150); tab.pump(6)
    print("ready", ok, "gpu", tab.ev("(()=>{const c=document.createElement('canvas').getContext('webgl2');if(!c)return 'no webgl2';const e=c.getExtension('WEBGL_debug_renderer_info');return e?c.getParameter(e.UNMASKED_RENDERER_WEBGL):'?'})()"))
    print("info", json.dumps(tab.ev("JSON.stringify(window.__v3d&&window.__v3d.info&&window.__v3d.info())")))
    print("v3d errors", tab.ev("JSON.stringify(window.__v3d&&window.__v3d.errors)"))
    print("loadmsg", tab.ev("document.getElementById('loadmsg').textContent"))
    tab.shot(f"{OUT}/{name}.png")
    print("ERRORS", json.dumps(tab.errors[:20], indent=1)); print("FAILED", tab.failed[:20])
finally:
    tab.close()
