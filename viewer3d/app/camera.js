import * as THREE from 'three';
const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const lerp = (a, b, t) => a + (b - a) * t;
const lerpAng = (a, b, t) => { let d = ((b - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; return a + d * t; };
export class CameraRig {
  constructor(camera, dom, world) {
    this.cam = camera; this.dom = dom; this.world = world;
    this.s = { tx: -3000, ty: 20, tz: -4000, dist: 6500, az: 0.6, el: 0.55 };    // current (smoothed)
    this.g = { ...this.s };                                                       // goal
    this.tween = null; this.path = null; this.drift = false; this.pointers = new Map(); this.userT = 0;
    this.bind();
  }
  bind() {
    const d = this.dom; d.style.touchAction = 'none';
    d.addEventListener('pointerdown', e => { d.setPointerCapture(e.pointerId); this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, b: e.button, sh: e.shiftKey }); this.interrupt(); });
    d.addEventListener('pointerup', e => { this.pointers.delete(e.pointerId); }); d.addEventListener('pointercancel', e => this.pointers.delete(e.pointerId));
    d.addEventListener('pointermove', e => {
      const p = this.pointers.get(e.pointerId); if (!p) return; const dx = e.clientX - p.x, dy = e.clientY - p.y; const prev = { ...p }; p.x = e.clientX; p.y = e.clientY;
      if (this.pointers.size === 1) { if (p.b === 2 || p.sh || p.b === 1) this.pan(dx, dy); else { this.g.az -= dx * .0052; this.g.el = Math.min(1.5, Math.max(.04, this.g.el + dy * .0045)); } }
      else if (this.pointers.size === 2) { const [a, b] = [...this.pointers.values()]; const o = [...this.pointers.values()].find(q => q !== p); const dOld = Math.hypot(prev.x - o.x, prev.y - o.y), dNew = Math.hypot(p.x - o.x, p.y - o.y); this.g.dist *= dOld / Math.max(dNew, 1); this.pan(dx * .5, dy * .5); this.g.dist = Math.min(Math.max(this.g.dist, 40), 90000); }
    });
    d.addEventListener('wheel', e => { e.preventDefault(); this.interrupt(); this.g.dist = Math.min(Math.max(this.g.dist * Math.exp(e.deltaY * .0012), 40), 90000); }, { passive: false });
    d.addEventListener('contextmenu', e => e.preventDefault());
    addEventListener('keydown', e => { if (e.target.tagName === 'INPUT') return; const k = e.key; const m = this.g.dist * .04; const fx = -Math.sin(this.g.az), fz = -Math.cos(this.g.az);
      if (k === 'w') { this.g.tx += fx * m; this.g.tz += fz * m; } else if (k === 's') { this.g.tx -= fx * m; this.g.tz -= fz * m; } else if (k === 'a') { this.g.tx += fz * m; this.g.tz -= fx * m; } else if (k === 'd') { this.g.tx -= fz * m; this.g.tz += fx * m; } else if (k === 'q') this.g.az += .08; else if (k === 'e') this.g.az -= .08; });
  }
  pan(dx, dy) { const k = this.s.dist * .0016; const rx = Math.cos(this.s.az), rz = -Math.sin(this.s.az), fx = -Math.sin(this.s.az), fz = -Math.cos(this.s.az); this.g.tx -= (rx * dx - fx * dy) * k; this.g.tz -= (rz * dx - fz * dy) * k; }
  interrupt() { this.tween = null; this.path = null; this.drift = false; this.onInterrupt?.(); }
  flyTo(p, secs = 3.2) { this.path = null; this.drift = false; this.tween = { from: { ...this.s }, to: { ...this.g, ...p }, t: 0, d: secs }; if (p.az === undefined) this.tween.to.az = this.s.az; this.tween.to.dist = p.dist ?? this.g.dist; }
  orbitAround(cx, cz, radius, alt, period, secs) { this.drift = false; this.tween = null; this.path = { fn: sec => { const a = sec / period * Math.PI * 2; const x = cx + Math.sin(a) * radius, z = cz + Math.cos(a) * radius; return { pos: [x, this.world.h(x, z) + alt, z], look: [cx, this.world.h(cx, cz) + 4, cz] }; }, t: 0, d: secs || 1e9 }; }
  followPath(pts, speed, alt, ahead = 380, secs) {
    const L = [0]; for (let i = 1; i < pts.length; i++) L.push(L[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); const tot = L[L.length - 1];
    const at = s => { s = Math.min(Math.max(s, 0), tot); let i = 1; while (i < L.length - 1 && L[i] < s) i++; const f = (s - L[i - 1]) / Math.max(L[i] - L[i - 1], 1e-3); return [lerp(pts[i - 1][0], pts[i][0], f), lerp(pts[i - 1][1], pts[i][1], f)]; };
    this.drift = false; this.tween = null; let hs = null;
    this.path = { fn: sec => { const s = (sec * speed) % (tot + 1); const p = at(s), q = at(s + ahead), r = at(s + ahead * 2.2); const sway = Math.sin(sec * .21) * 40; const dx = q[0] - p[0], dz = q[1] - p[1], l = Math.hypot(dx, dz) || 1;
      const px = p[0] - dz / l * sway, pz = p[1] + dx / l * sway; const gy = Math.max(this.world.h(px, pz), this.world.h(p[0], p[1])); const target = gy + alt; hs = hs === null ? target : hs + (target - hs) * .05;
      return { pos: [px, hs, pz], look: [r[0], this.world.h(r[0], r[1]) + alt * .25, r[1]] }; }, t: 0, d: secs || (tot / speed) };
  }
  apply() {
    const s = this.s, cam = this.cam; const ce = Math.cos(s.el);
    cam.position.set(s.tx + s.dist * ce * Math.sin(s.az), s.ty + s.dist * Math.sin(s.el), s.tz + s.dist * ce * Math.cos(s.az));
    const gh = this.world.h(cam.position.x, cam.position.z) + 6; if (cam.position.y < gh) cam.position.y = gh; cam.lookAt(s.tx, s.ty, s.tz);
  }
  update(dt) {
    const s = this.s, g = this.g;
    if (this.tween) { const T = this.tween; T.t += dt; const f = ease(Math.min(T.t / T.d, 1)); for (const k of ['tx', 'ty', 'tz']) s[k] = lerp(T.from[k], T.to[k], f); s.dist = Math.exp(lerp(Math.log(T.from.dist), Math.log(T.to.dist), f)); s.az = lerpAng(T.from.az, T.to.az, f); s.el = lerp(T.from.el, T.to.el, f);
      if (T.t >= T.d) { Object.assign(g, T.to); this.tween = null; } else Object.assign(g, s); this.apply(); return; }
    if (this.path) { const P = this.path; P.t += dt; const r = P.fn(P.t); const c = this.cam; if (!P.cur) { P.cur = new THREE.Vector3(...r.pos); P.look = new THREE.Vector3(...r.look); } P.cur.lerp(new THREE.Vector3(...r.pos), Math.min(1, dt * 3)); P.look.lerp(new THREE.Vector3(...r.look), Math.min(1, dt * 2.5));
      c.position.copy(P.cur); c.lookAt(P.look); // keep orbit state in sync so a user takeover starts from here
      const dx = P.cur.x - P.look.x, dz = P.cur.z - P.look.z, dy = P.cur.y - P.look.y; const hd = Math.hypot(dx, dz); Object.assign(s, { tx: P.look.x, ty: P.look.y, tz: P.look.z, dist: Math.hypot(hd, dy), az: Math.atan2(dx, dz), el: Math.atan2(dy, hd) }); Object.assign(g, s);
      if (P.t > P.d) { this.path = null; this.onPathEnd?.(); } return; }
    if (this.drift) g.az += dt * .05; const k = 1 - Math.exp(-dt * 7);
    for (const key of ['tx', 'ty', 'tz', 'el']) s[key] += (g[key] - s[key]) * k; s.az += (g.az - s.az) * k; s.dist *= Math.exp((Math.log(g.dist) - Math.log(s.dist)) * k);
    const th = this.world.h(s.tx, s.tz); if (!this.pointers.size) { s.ty += (th - s.ty) * .02; g.ty = s.ty; }   // keep the focus point on the ground
    this.apply();
  }
}
