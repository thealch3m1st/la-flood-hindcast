# Minimal stdlib-only CDP client (RFC6455 websocket by hand). Opens its OWN new tab in the debug Chrome; never touches other tabs.
import socket, json, base64, os, struct, time, urllib.request, urllib.parse
HOST = "127.0.0.1"; PORT = 9222
class Tab:
    def __init__(self, url="about:blank"):
        req = urllib.request.Request(f"http://{HOST}:{PORT}/json/new?{url}", method="PUT"); self.info = json.load(urllib.request.urlopen(req)); self.id = self.info["id"]
        u = self.info["webSocketDebuggerUrl"]; hp, path = u[5:].split("/", 1); h, p = hp.split(":")
        self.s = socket.create_connection((h, int(p))); key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET /{path} HTTP/1.1\r\nHost: {hp}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        buf = b""
        while b"\r\n\r\n" not in buf: buf += self.s.recv(4096)
        self.buf = buf.split(b"\r\n\r\n", 1)[1]; self.mid = 0; self.events = []; self.errors = []; self.failed = []; self.frames = []; self.s.settimeout(1.0)
    def _send(self, o):
        d = json.dumps(o).encode(); hd = bytearray([0x81]); n = len(d); m = os.urandom(4)
        if n < 126: hd.append(0x80 | n)
        elif n < 65536: hd.append(0x80 | 126); hd += struct.pack(">H", n)
        else: hd.append(0x80 | 127); hd += struct.pack(">Q", n)
        self.s.sendall(bytes(hd) + m + bytes(b ^ m[i % 4] for i, b in enumerate(d)))
    def _rd(self, n):
        while len(self.buf) < n:
            c = self.s.recv(1 << 20)
            if not c: raise EOFError
            self.buf += c
        r, self.buf = self.buf[:n], self.buf[n:]; return r
    def _recv(self):
        msg = b""
        while True:
            b0, b1 = self._rd(2); n = b1 & 0x7f
            if n == 126: n = struct.unpack(">H", self._rd(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._rd(8))[0]
            msg += self._rd(n)
            if b0 & 0x80: return json.loads(msg) if (b0 & 0x0f) in (1, 0) else None
    def _handle(self, m):
        mt = m.get("method"); p = m.get("params", {})
        if mt == "Runtime.exceptionThrown": self.errors.append("EXC " + json.dumps(p["exceptionDetails"])[:500])
        elif mt == "Runtime.consoleAPICalled" and p.get("type") in ("error", "warning", "assert"): self.errors.append(p["type"] + " " + " ".join(str(a.get("value", a.get("description", "")))[:300] for a in p["args"]))
        elif mt == "Log.entryAdded" and p["entry"].get("level") in ("error", "warning"): self.errors.append("log." + p["entry"]["level"] + " " + p["entry"].get("text", "")[:200] + " " + p["entry"].get("url", "")[:120])
        elif mt == "Network.loadingFailed": self.failed.append(p.get("errorText", "") + " " + str(p.get("requestId")))
        elif mt == "Network.responseReceived" and p["response"]["status"] >= 400: self.failed.append(f'{p["response"]["status"]} {p["response"]["url"]}')
        elif mt == "Page.screencastFrame":
            self.frames.append((p["metadata"].get("timestamp", time.time()), p["data"])); self._send({"id": self._nid(), "method": "Page.screencastFrameAck", "params": {"sessionId": p["sessionId"]}})
    def _nid(self): self.mid += 1; return self.mid
    def call(self, meth, params=None, timeout=60):
        i = self._nid(); self._send({"id": i, "method": meth, "params": params or {}}); t = time.time()
        while time.time() - t < timeout:
            try: m = self._recv()
            except socket.timeout: continue
            if m is None: continue
            if m.get("id") == i: return m
            self._handle(m)
        raise TimeoutError(meth)
    def pump(self, secs):
        t = time.time()
        while time.time() - t < secs:
            try: m = self._recv()
            except socket.timeout: continue
            if m: self._handle(m)
    def ev(self, expr, timeout=60):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout)
        return r.get("result", {}).get("result", {}).get("value", r.get("result", {}).get("exceptionDetails"))
    def shot(self, path, fmt="png"):
        r = self.call("Page.captureScreenshot", {"format": fmt, "captureBeyondViewport": False}); open(path, "wb").write(base64.b64decode(r["result"]["data"]))
    def enable(self):
        for m in ("Runtime.enable", "Log.enable", "Page.enable", "Network.enable"): self.call(m)
    def device(self, w, h, mobile=False, dpr=1):
        self.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": dpr, "mobile": mobile})
        self.call("Emulation.setTouchEmulationEnabled", {"enabled": mobile})
    def goto(self, url): self.call("Page.navigate", {"url": url})
    def wait_ready(self, secs=120):
        t = time.time()
        while time.time() - t < secs:
            self.pump(1.0)
            if self.ev("!!(window.__v3d&&window.__v3d.ready)"): return True
            if self.ev("(window.__v3d&&window.__v3d.errors.length)||0"): return False
        return False
    def close(self):
        try: urllib.request.urlopen(f"http://{HOST}:{PORT}/json/close/{self.id}")
        except Exception: pass
