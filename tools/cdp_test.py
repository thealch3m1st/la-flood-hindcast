# Minimal stdlib CDP client: opens a new tab on the viewer, captures console errors, failed requests, screenshots.
import socket, json, base64, os, sys, time, struct, urllib.request
URL=sys.argv[1] if len(sys.argv)>1 else "http://localhost:8787/"; OUT=sys.argv[2] if len(sys.argv)>2 else os.path.expanduser("~/fhxfer")
for t in json.load(urllib.request.urlopen("http://127.0.0.1:9222/json")):
    if t.get("type")=="page" and t.get("url","").startswith("http://localhost:8787"): urllib.request.urlopen("http://127.0.0.1:9222/json/close/"+t["id"])
req=urllib.request.Request("http://127.0.0.1:9222/json/new?"+URL,method="PUT"); tab=json.load(urllib.request.urlopen(req))
ws_url=tab["webSocketDebuggerUrl"]; host,rest=ws_url[5:].split("/",1); h,p=host.split(":")
s=socket.create_connection((h,int(p))); key=base64.b64encode(os.urandom(16)).decode()
s.sendall(f"GET /{rest} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
buf=b""
while b"\r\n\r\n" not in buf: buf+=s.recv(4096)
buf=buf.split(b"\r\n\r\n",1)[1]
def send(o):
    d=json.dumps(o).encode(); hd=bytearray([0x81]); n=len(d); m=os.urandom(4)
    if n<126: hd.append(0x80|n)
    elif n<65536: hd.append(0x80|126); hd+=struct.pack(">H",n)
    else: hd.append(0x80|127); hd+=struct.pack(">Q",n)
    s.sendall(bytes(hd)+m+bytes(b^m[i%4] for i,b in enumerate(d)))
def rd(n):
    global buf
    while len(buf)<n:
        c=s.recv(1<<20)
        if not c: raise EOFError
        buf+=c
    r,buf=buf[:n],buf[n:]; return r
def recv():
    msg=b""
    while True:
        b0,b1=rd(2); n=b1&0x7f
        if n==126: n=struct.unpack(">H",rd(2))[0]
        elif n==127: n=struct.unpack(">Q",rd(8))[0]
        msg+=rd(n)
        if b0&0x80: return json.loads(msg) if (b0&0x0f) in (1,0) else None
mid=[0]; events=[]
def call(meth,params=None,timeout=30):
    mid[0]+=1; i=mid[0]; send({"id":i,"method":meth,"params":params or {}}); t=time.time()
    while time.time()-t<timeout:
        m=recv()
        if m is None: continue
        if m.get("id")==i: return m
        events.append(m)
    raise TimeoutError(meth)
def pump(sec):
    s.settimeout(0.5); t=time.time()
    while time.time()-t<sec:
        try:
            m=recv()
            if m: events.append(m)
        except socket.timeout: pass
    s.settimeout(None)
res={}
for d in ["Runtime","Log","Network","Page"]: call(d+".enable")
call("Page.bringToFront")
def shot(path):
    try:
        call("Page.bringToFront"); r=call("Page.captureScreenshot",{"format":"png","fromSurface":True},timeout=60); open(path,"wb").write(base64.b64decode(r["result"]["data"])); return True
    except Exception as e: res["shot_err_"+os.path.basename(path)]=str(e); return False
for name,(w,hh,mob) in {"desktop":(1280,800,False),"phone":(390,844,True)}.items():
    call("Emulation.setDeviceMetricsOverride",{"width":w,"height":hh,"deviceScaleFactor":1 if not mob else 2,"mobile":mob})
    if mob: call("Emulation.setTouchEmulationEnabled",{"enabled":True})
    call("Page.reload",{"ignoreCache":True}); pump(12)
    ev=call("Runtime.evaluate",{"expression":"JSON.stringify({prog:document.getElementById('prog').innerText.slice(0,300),dom:document.getElementById('dom').innerHTML.length,layers:document.querySelectorAll('#lay input').length,leaflet:!!window.L,nores:document.getElementById('nores').innerText,playing:document.getElementById('play').textContent,zoom:map.getZoom()})","returnByValue":True})
    res[name+"_state1"]=ev["result"]["result"].get("value")
    pump(7)
    ev2=call("Runtime.evaluate",{"expression":"document.getElementById('prog').innerText.slice(0,120)","returnByValue":True})
    res[name+"_prog_after7s"]=ev2["result"]["result"].get("value")
    if name=="desktop":
        call("Runtime.evaluate",{"expression":"document.querySelector('[data-t=tProg]').click()"}); pump(1)
        shot(f"{OUT}/viewer-desktop-progress.png")
        call("Runtime.evaluate",{"expression":"document.querySelector('[data-t=tMap]').click()"}); pump(1)
    else:
        call("Runtime.evaluate",{"expression":"document.getElementById('tog').click()"}); pump(1.5)
        shot(f"{OUT}/viewer-phone-panel.png")
        call("Runtime.evaluate",{"expression":"document.getElementById('tog').click()"}); pump(1.5)
    shot(f"{OUT}/viewer-{name}.png")
errs=[]; failed=[]; reqs={}
for m in events:
    mt=m.get("method"); p=m.get("params",{})
    if mt=="Runtime.exceptionThrown": errs.append("EXC "+json.dumps(p["exceptionDetails"])[:400])
    elif mt=="Runtime.consoleAPICalled" and p.get("type") in ("error","warning"): errs.append(p["type"]+" "+" ".join(str(a.get("value",a.get("description","")))[:200] for a in p["args"]))
    elif mt=="Log.entryAdded" and p["entry"]["level"] in ("error","warning"): errs.append("LOG "+p["entry"]["level"]+" "+p["entry"]["text"][:200]+" "+p["entry"].get("url","")[:120])
    elif mt=="Network.requestWillBeSent": reqs[p["requestId"]]=p["request"]["url"]
    elif mt=="Network.loadingFailed": failed.append(reqs.get(p["requestId"],"?")[:150]+" "+p.get("errorText",""))
    elif mt=="Network.responseReceived" and p["response"]["status"]>=400: failed.append(f'{p["response"]["status"]} {p["response"]["url"][:150]}')
print(json.dumps(dict(state=res,errors=sorted(set(errs)),failed=sorted(set(failed)),n_requests=len(reqs)),indent=1))
call("Emulation.clearDeviceMetricsOverride"); call("Emulation.setTouchEmulationEnabled",{"enabled":False})
