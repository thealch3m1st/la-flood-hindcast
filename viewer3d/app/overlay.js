// HTML overlay: floating flood-report pins with thumbnails, basin / sump labels. Projected each frame.
import * as THREE from 'three';
export class Overlay {
  constructor(root, camera, world, cb, phone) {
    this.root = root; this.camera = camera; this.world = world; this.cb = cb; this.items = []; this.v = new THREE.Vector3(); this.phone = phone;
  }
  add(kind, x, z, lift, html, cls, data) {
    const el = document.createElement('div'); el.className = 'ov ' + kind + ' ' + (cls || ''); el.innerHTML = html; this.root.appendChild(el);
    const it = { kind, x, z, lift, el, data, y: this.world.h(x, z), vis: true }; this.items.push(it); return it;
  }
  addPin(r) {
    const thumb = r.img ? `<img loading="lazy" src="${r.img}" alt="" onerror="this.replaceWith(Object.assign(document.createElement('span'),{textContent:'📷'}))">` : r.vid ? `<span>▶</span>` : `<span>⚠</span>`; const md = { high: 60000, med: 26000, low: 13000 }[r.conf] || 13000; r.maxDist = md;
    const it = this.add('pin', r.xz[0], r.xz[1], 55, `<div class="stem"></div><div class="bub">${thumb}</div><div class="tag">${r.pst ? r.pst.slice(11, 16) : '—'}</div>`, 'conf-' + (r.conf || 'low'), r);
    it.el.addEventListener('click', e => { e.stopPropagation(); this.cb.pin(r, it); }); return it;
  }
  addLabel(kind, x, z, lift, html, data, cls) { return this.add(kind, x, z, lift, html, cls, data); }
  update(t, w, h, camPos, maxDist) {
    const cam = this.camera;
    for (const it of this.items) {
      this.v.set(it.x, it.y + it.lift, it.z); const d = this.v.distanceTo(camPos); this.v.project(cam);
      const ok = this.v.z < 1 && this.v.z > -1 && Math.abs(this.v.x) < 1.15 && Math.abs(this.v.y) < 1.15 && d < (it.data?.maxDist || maxDist) && it.on !== false;
      if (!ok) { if (it.vis) { it.el.style.display = 'none'; it.vis = false; } continue; } if (!it.vis) { it.el.style.display = ''; it.vis = true; }
      const sx = (this.v.x * .5 + .5) * w, sy = (-this.v.y * .5 + .5) * h; const sc = Math.min(1.25, Math.max(.5, 900 / (d + 250) + .3)) * (this.phone ? .8 : 1);
      it.el.style.transform = `translate(${sx.toFixed(1)}px,${sy.toFixed(1)}px) translate(-50%,-100%) scale(${sc.toFixed(2)})`; it.el.style.zIndex = String(10000 - Math.round(d / 10));
      if (it.kind === 'pin') { const r = it.data; const dt = r.t < 0 ? 99 : t - r.t; const cls = dt < 0 ? 'future' : dt < 1.5 ? 'fresh' : 'past'; if (it.cls !== cls) { it.el.classList.remove('future', 'fresh', 'past'); it.el.classList.add(cls); it.cls = cls; } }
    }
  }
}
