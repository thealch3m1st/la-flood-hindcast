import * as THREE from 'three';
import { U, GLSL } from './atmos.js';
import { WATER_GLSL } from './waterlib.js';
import { E0, N0, DATA } from './data.js';
const HB = /* glsl */`
precision highp isampler2D;
uniform isampler2D uH; uniform vec4 uReg; uniform vec2 uDim;
float Hi(ivec2 p){ return float(texelFetch(uH,clamp(p,ivec2(0),ivec2(uDim)-1),0).r)*uReg.w; }
float Hb(vec2 w){ vec2 f=(w-uReg.xy)/uReg.z-.5; ivec2 i=ivec2(floor(f)); vec2 t=f-vec2(i); return mix(mix(Hi(i),Hi(i+ivec2(1,0)),t.x),mix(Hi(i+ivec2(0,1)),Hi(i+ivec2(1,1)),t.x),t.y); }
`;
const SIM_VS = HB + /* glsl */`
attribute vec2 aIJ; uniform sampler2D uFa,uFb; uniform float uMix,uDmax; uniform vec4 uDom; uniform vec2 uDDim;
varying vec3 vW; varying vec2 vUV;
void main(){
  vec2 uv=(aIJ+.5)/uDDim; float e=mix(texture(uFa,uv).r,texture(uFb,uv).r,uMix); float d=e*e*uDmax;
  vec3 w=vec3(uDom.x+(aIJ.x+.5)*uDom.z,0.,uDom.y+(aIJ.y+.5)*uDom.w); w.y=Hb(w.xz)+d+.03; if(d<.003) w.y-=.7;
  vW=w; vUV=uv; gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);
}`;
const SIM_FS = GLSL + WATER_GLSL + /* glsl */`
uniform sampler2D uFa,uFb; uniform float uMix,uDmax,uVmax; uniform vec4 uHoleA,uHoleB; varying vec3 vW; varying vec2 vUV;
bool inR(vec4 r){ return vW.x>r.x&&vW.x<r.z&&vW.z>r.y&&vW.z<r.w; }
void main(){
  if(inR(uHoleA)||inR(uHoleB)) discard;
  vec4 s=mix(texture(uFa,vUV),texture(uFb,vUV),uMix); float d=s.r*s.r*uDmax; float cover=smoothstep(.004,.045,d); if(cover<.02) discard;
  vec2 vel=(s.gb-.50196)*2.*uVmax; gl_FragColor=shadeWater(vW,d,vel,cover);
}`;
export class SimWater {
  constructor(scene, world, opts) { this.scene = scene; this.world = world; this.opts = opts; this.doms = {}; this.group = new THREE.Group(); scene.add(this.group); this.cur = null; }
  async init(index) {
    this.index = index;
    for (const [id, d] of Object.entries(index.domains)) { if (!d.runs || !d.runs.length) continue; this.addDomain(id, d); }
  }
  addDomain(id, d) {
    if (this.doms[id]) return this.doms[id];
    const step = d.hole ? (this.opts.phone ? 3 : 2) : (this.opts.phone ? 2 : 1), nx = Math.floor(d.nx / step), ny = Math.floor(d.ny / step); const isLA = !!d.hole, reg = isLA ? this.world.la : this.world.cor;
    const wx0 = d.x0 - E0, wz0 = N0 - d.y0; const aij = new Float32Array(nx * ny * 2); let k = 0;
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { aij[k++] = i * step; aij[k++] = j * step; }
    const idx = new Uint32Array((nx - 1) * (ny - 1) * 6); k = 0;
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) { const a = j * nx + i; idx[k++] = a; idx[k++] = a + nx; idx[k++] = a + 1; idx[k++] = a + 1; idx[k++] = a + nx; idx[k++] = a + nx + 1; }
    const g = new THREE.BufferGeometry(); g.setAttribute('aIJ', new THREE.BufferAttribute(aij, 2)); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(nx * ny * 3), 3)); g.setIndex(new THREE.BufferAttribute(idx, 1)); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(wx0 + d.nx * d.dx / 2, 0, wz0 + d.ny * d.dy / 2), Math.hypot(d.nx * d.dx, d.ny * d.dy) / 2 + 100);
    const blank = new THREE.DataTexture(new Uint8Array([0, 128, 128, 255]), 1, 1); blank.needsUpdate = true;
    const mat = new THREE.ShaderMaterial({ vertexShader: SIM_VS, fragmentShader: SIM_FS, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
      uniforms: { ...U, uH: { value: isLA ? this.world.la_tex : this.world.cor_tex }, uHoleA: { value: new THREE.Vector4(0, 0, 0, 0) }, uHoleB: { value: new THREE.Vector4(0, 0, 0, 0) }, uReg: { value: new THREE.Vector4(reg.wx0, reg.wz0, reg.dx, reg.scale) }, uDim: { value: new THREE.Vector2(reg.nx, reg.ny) },
        uFa: { value: blank }, uFb: { value: blank }, uMix: { value: 0 }, uDmax: { value: 4 }, uVmax: { value: 4 }, uDom: { value: new THREE.Vector4(wx0, wz0, d.dx, d.dy) }, uDDim: { value: new THREE.Vector2(d.nx, d.ny) } } });
    const mesh = new THREE.Mesh(g, mat); mesh.renderOrder = 5; mesh.frustumCulled = true; this.group.add(mesh);
    const D = { id, meta: d, mesh, mat, wx0, wz0, run: null, blobs: [], cache: new Map(), blank, cur: null, loaded: 0 };
    this.doms[id] = D; this.refreshHoles(); return D;
  }
  refreshHoles() {
    const L = this.doms.la; if (!L) return; const hs = Object.values(this.doms).filter(D => !D.meta.hole).map(D => new THREE.Vector4(D.wx0, D.wz0, D.wx0 + D.meta.nx * D.meta.dx, D.wz0 + D.meta.ny * D.meta.dy));
    L.mat.uniforms.uHoleA.value.copy(hs[0] || new THREE.Vector4()); L.mat.uniforms.uHoleB.value.copy(hs[1] || new THREE.Vector4());
  }
  setCorTexture(tex) { this.world.cor_tex = tex; for (const D of Object.values(this.doms)) if (!D.meta.hole) D.mat.uniforms.uH.value = tex; }
  async selectRun(domId, runId) {
    const D = this.doms[domId]; const run = D.meta.runs.find(r => r.id === runId) || D.meta.runs[0]; D.run = run; D.blobs = new Array(run.frames); D.loaded = 0;
    for (const t of D.cache.values()) { t.tex.dispose(); } D.cache.clear(); D.mat.uniforms.uDmax.value = run.dmax; D.mat.uniforms.uVmax.value = run.vmax;
    const base = `${DATA}water/${run.id}/`; let next = 0; const stamp = ++D.stamp || (D.stamp = 1);
    const worker = async () => { while (next < run.frames && D.stamp === stamp) { const i = next++; try { D.blobs[i] = await (await fetch(`${base}f${String(i).padStart(3, '0')}.png?v=${run.stamp || ''}`)).blob(); D.loaded++; } catch (e) { D.blobs[i] = null; } } };
    await Promise.all([worker(), worker(), worker(), worker()].slice(0, 2));   // first frames fast; remainder streams on
    for (let w = 0; w < 4; w++) worker();
  }
  async decode(D, i) {
    let e = D.cache.get(i); if (e) { e.last = performance.now(); return e; } const b = D.blobs[i]; if (!b) return null;
    if (D.pend?.has(i)) return null; (D.pend = D.pend || new Set()).add(i);
    const bm = await createImageBitmap(b, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    const tex = new THREE.Texture(bm); tex.minFilter = tex.magFilter = THREE.LinearFilter; tex.flipY = false; tex.generateMipmaps = false; tex.needsUpdate = true;
    const c = new OffscreenCanvas(bm.width, bm.height), cx = c.getContext('2d', { willReadFrequently: true }); cx.drawImage(bm, 0, 0); const data = cx.getImageData(0, 0, bm.width, bm.height).data;
    e = { tex, data, last: performance.now(), w: bm.width, h: bm.height }; D.cache.set(i, e); D.pend.delete(i);
    if (D.cache.size > 12) { const old = [...D.cache.entries()].sort((a, b) => a[1].last - b[1].last).slice(0, D.cache.size - 12); for (const [k, v] of old) { v.tex.dispose(); D.cache.delete(k); } }
    return e;
  }
  setTime(t) {
    for (const D of Object.values(this.doms)) {
      if (!D.run) continue; const f = Math.min(Math.max(t * 4, 0), D.run.frames - 1), i0 = Math.floor(f), i1 = Math.min(i0 + 1, D.run.frames - 1);
      for (const i of [i0, i1, i1 + 1, i0 - 1]) if (i >= 0 && i < D.run.frames) this.decode(D, i);
      const a = D.cache.get(i0), b = D.cache.get(i1); D.fr = f;
      if (a && b) { D.mat.uniforms.uFa.value = a.tex; D.mat.uniforms.uFb.value = b.tex; D.mat.uniforms.uMix.value = f - i0; D.cur = { a, b, mix: f - i0 }; D.mesh.visible = true; }
    }
  }
  // sample sim at world xz: {d, u, v} (m, m/s east, m/s north), or null outside any domain
  sample(x, z) {
    for (const D of Object.values(this.doms)) {
      if (!D.cur) continue; const m = D.meta, j = Math.floor((x - D.wx0) / m.dx), i = Math.floor((z - D.wz0) / m.dy); if (j < 0 || i < 0 || j >= m.nx || i >= m.ny) continue;
      const o = (i * m.nx + j) * 4, A = D.cur.a.data, B = D.cur.b.data, f = D.cur.mix, run = D.run;
      const e = (A[o] * (1 - f) + B[o] * f) / 255, u = ((A[o + 1] * (1 - f) + B[o + 1] * f) / 255 - .50196) * 2 * run.vmax, v = ((A[o + 2] * (1 - f) + B[o + 2] * f) / 255 - .50196) * 2 * run.vmax;
      return { d: e * e * run.dmax, u, v, dom: D };
    }
    return null;
  }
}
// ---- flood-control basins: flat stage plane clipped by the DEM
const BAS_VS = /* glsl */`attribute vec2 aXZ; uniform float uStage; varying vec3 vW; void main(){ vW=vec3(aXZ.x,uStage,aXZ.y); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }`;
const BAS_FS = GLSL + WATER_GLSL + HB + /* glsl */`
uniform vec3 uC; varying vec3 vW;
void main(){ float h=Hb(vW.xz); float d=vW.y-h; float rr=length(vW.xz-uC.xy); if(d<.02||rr>uC.z) discard;
  float cover=smoothstep(.02,.15,d)*(1.-smoothstep(uC.z*.96,uC.z,rr)); gl_FragColor=shadeWater(vW,d,vec2(0.),cover); }`;
export class Basins {
  constructor(scene, laTex, la, list, phone) {
    this.items = []; this.group = new THREE.Group(); scene.add(this.group);
    for (const a of list) {
      const cs = phone ? 24 : 14, n = Math.ceil(a.r * 2 / cs) + 1, xz = new Float32Array(n * n * 2); let k = 0;
      for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { xz[k++] = a.xz[0] - a.r + i * cs; xz[k++] = a.xz[1] - a.r + j * cs; }
      const idx = new Uint32Array((n - 1) * (n - 1) * 6); k = 0; for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) { const q = j * n + i; idx.set([q, q + n, q + 1, q + 1, q + n, q + n + 1], k); k += 6; }
      const g = new THREE.BufferGeometry(); g.setAttribute('aXZ', new THREE.BufferAttribute(xz, 2)); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * n * 3), 3)); g.setIndex(new THREE.BufferAttribute(idx, 1)); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(a.xz[0], 100, a.xz[1]), a.r * 1.5 + 3000);
      const mat = new THREE.ShaderMaterial({ vertexShader: BAS_VS, fragmentShader: BAS_FS, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2,
        uniforms: { ...U, uH: { value: laTex }, uReg: { value: new THREE.Vector4(la.wx0, la.wz0, la.dx, la.scale) }, uDim: { value: new THREE.Vector2(la.nx, la.ny) }, uStage: { value: a.floor - 1 }, uC: { value: new THREE.Vector3(a.xz[0], a.xz[1], a.r) } } });
      const mesh = new THREE.Mesh(g, mat); mesh.renderOrder = 4; this.group.add(mesh); this.items.push({ a, mesh, mat, frac: 0, stage: a.floor, vol: 0 });
    }
  }
  // fill fraction 0..1 per basin set by caller; volume->stage by inverting the DEM stage-volume table
  setFill(i, frac) {
    const it = this.items[i], a = it.a; it.frac = frac; const v = frac * a.cap_m3; it.vol = v; let s = a.floor;
    if (v > 0) { const V = a.vols, S = a.stages; let k = 0; while (k < V.length - 1 && V[k + 1] < v) k++; s = S[k] + (S[Math.min(k + 1, S.length - 1)] - S[k]) * ((v - V[k]) / Math.max(V[Math.min(k + 1, V.length - 1)] - V[k], 1)); }
    it.stage = s; it.mat.uniforms.uStage.value = frac <= 0.0005 ? a.floor - 2 : s;
  }
}
