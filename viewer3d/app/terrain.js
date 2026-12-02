import * as THREE from 'three';
import { U, GLSL } from './atmos.js';
import { WATER_GLSL } from './waterlib.js';
import { E0, N0, Region } from './data.js';
const CH = 32;   // quads per quadtree node (all LODs)
function lodGeometry(g) {
  const nv = (g + 1) * (g + 1) + 4 * (g + 1), a = new Float32Array(nv * 3), idx = []; let k = 0;
  for (let y = 0; y <= g; y++) for (let x = 0; x <= g; x++) { a[k++] = x; a[k++] = y; a[k++] = 0; }
  const base = (g + 1) * (g + 1); const edge = [];   // skirt verts: top, bottom, left, right
  for (let s = 0; s < 4; s++) for (let i = 0; i <= g; i++) { const p = [[i, 0], [i, g], [0, i], [g, i]][s]; a[k++] = p[0]; a[k++] = p[1]; a[k++] = 1; }
  for (let y = 0; y < g; y++) for (let x = 0; x < g; x++) { const i = y * (g + 1) + x; idx.push(i, i + g + 1, i + 1, i + 1, i + g + 1, i + g + 2); }
  const E = (s, i) => s === 0 ? i : s === 1 ? g * (g + 1) + i : s === 2 ? i * (g + 1) : i * (g + 1) + g;
  for (let s = 0; s < 4; s++) for (let i = 0; i < g; i++) { const a0 = E(s, i), a1 = E(s, i + 1), b0 = base + s * (g + 1) + i, b1 = b0 + 1; idx.push(a0, b0, a1, a1, b0, b1, a0, a1, b0, a1, b1, b0); }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('aGrid', new THREE.BufferAttribute(a, 3)); geo.setIndex(idx);
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(nv * 3), 3)); geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e9); return geo;
}
const VS = /* glsl */`
precision highp isampler2D;
uniform isampler2D uH; uniform vec4 uReg; uniform vec2 uDim, uChunk; uniform float uStride, uSkirt; uniform vec3 uCam;
attribute vec3 aGrid; varying vec3 vW; varying float vDist;
float Hc(vec2 c){ return float(texelFetch(uH, ivec2(clamp(c,vec2(0.),uDim-1.)), 0).r)*uReg.w; }
void main(){
  vec2 cell=uChunk+aGrid.xy*uStride; float o=floor(uStride*.25);
  float h=uStride<1.5?Hc(cell):.25*(Hc(cell+vec2(o))+Hc(cell-vec2(o))+Hc(cell+vec2(o,-o))+Hc(cell+vec2(-o,o)));
  h-=aGrid.z*uSkirt; vec3 w=vec3(uReg.x+cell.x*uReg.z,h,uReg.y+cell.y*uReg.z); vW=w; vDist=distance(w,uCam);
  gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);
}`;
const FS = (isLA) => GLSL + WATER_GLSL + /* glsl */`
uniform isampler2D uH; uniform vec4 uReg; uniform vec2 uDim; uniform sampler2D uOver; uniform vec4 uOverRect; uniform sampler2D uDetail; uniform vec3 uDetailRect; uniform float uHasDetail; uniform vec4 uHole;
varying vec3 vW; varying float vDist;
float Hc(vec2 c){ return float(texelFetch(uH, ivec2(clamp(c,vec2(0.),uDim-1.)), 0).r)*uReg.w; }
void main(){
  ${isLA ? 'if(vW.x>uHole.x&&vW.x<uHole.z&&vW.z>uHole.y&&vW.z<uHole.w) discard;' : ''}
  vec2 c=(vW.xz-uReg.xy)/uReg.z; float s=clamp(floor(vDist/900.),1.,${isLA ? '2.' : '8.'});
  float hL=Hc(c-vec2(s,0.)),hR=Hc(c+vec2(s,0.)),hN=Hc(c-vec2(0.,s)),hS=Hc(c+vec2(0.,s)),h0=Hc(c);
  vec3 N=normalize(vec3(hL-hR,2.*s*uReg.z,hN-hS)); float curv=(hL+hR+hN+hS-4.*h0)/(s*uReg.z);
  vec3 alb;
  if(uHasDetail>.5){ vec2 uv=(vW.xz-uDetailRect.xy)/uDetailRect.z; alb=texture(uDetail,uv).rgb; }
  else alb=texture(uOver,(vW.xz-uOverRect.xy)/uOverRect.zw).rgb;
  ${isLA ? `if(h0<.12&&vW.y<.2){ vec4 w=shadeWater(vec3(vW.x,0.,vW.z),30.,vec2(0.),1.); gl_FragColor=vec4(w.rgb,1.); return; }` : ''}
  alb=pow(alb,vec3(1.08))*1.12; float lg=dot(alb,vec3(.3,.55,.15)); alb=mix(vec3(lg),alb,1.22+.55*smoothstep(3000.,16000.,vDist))*mix(1.,.72,uWet)*(1.-.18*smoothstep(3000.,16000.,vDist)); vec3 V=normalize(uCam-vW);
  float ao=clamp(1.+curv*.9,.55,1.15); float ndl=max(dot(N,uSunDir),0.);
  vec3 amb=mix(uAmbGnd,uAmbSky,N.y*.5+.5)*ao;
  vec3 col=alb*(uSunCol*ndl*(1.-uWet*.3)+amb);
  vec3 R=reflect(-V,N); float F=(.02+.4*pow(1.-max(dot(N,V),0.),4.))*uWet; col+=skyBase(vec3(R.x,abs(R.y),R.z))*F*.3;
  float lum=dot(alb,vec3(.3,.5,.2)); float urban=smoothstep(.12,.32,lum)*(1.-smoothstep(.25,.5,max(alb.g-alb.r,0.)*4.)); col+=vec3(1.,.62,.3)*urban*.035*uNight*(.4+.6*hash12(floor(vW.xz/9.)));
  col=applyFog(col,vDist,vW.y); gl_FragColor=vec4(finish(col),1.);
}`;
export class Terrain {
  constructor(scene, regions, opts) {
    this.scene = scene; this.regions = regions; this.opts = opts; this.group = new THREE.Group(); scene.add(this.group);
    this.geo = lodGeometry(CH);
    this.tileTex = new Map(); this.tileQ = new Set(); this.loading = 0; this.R = {};
    this.imgOK = true;
    for (const id of ['la', 'cor']) this.R[id] = this.build(id, regions[id]);
    this.frustum = new THREE.Frustum(); this.pv = new THREE.Matrix4();
  }
  build(id, reg) {
    const isLA = id === 'la'; const tex = new THREE.DataTexture(reg.h, reg.nx, reg.ny, THREE.RedIntegerFormat, THREE.ShortType);
    tex.internalFormat = 'R16I'; tex.minFilter = tex.magFilter = THREE.NearestFilter; tex.generateMipmaps = false; tex.needsUpdate = true;
    const ov = reg.img.overview; const TS = reg.img.tile || 0;
    const over = new THREE.Texture(); over.colorSpace = THREE.SRGBColorSpace; over.minFilter = THREE.LinearMipmapLinearFilter; over.magFilter = THREE.LinearFilter; over.anisotropy = 8; over.generateMipmaps = true;
    over.image = new Uint8Array(4); const dummy = new THREE.DataTexture(new Uint8Array([90, 100, 90, 255]), 1, 1); dummy.colorSpace = THREE.SRGBColorSpace; dummy.needsUpdate = true;
    const ovW = isLA ? reg.nx * reg.dx : reg.img.ntx * TS, ovH = isLA ? reg.ny * reg.dx : reg.img.nty * TS;
    const mat = new THREE.ShaderMaterial({
      vertexShader: VS, fragmentShader: FS(isLA), side: THREE.FrontSide,
      uniforms: { ...U, uH: { value: tex }, uReg: { value: new THREE.Vector4(reg.wx0, reg.wz0, reg.dx, reg.scale) }, uDim: { value: new THREE.Vector2(reg.nx, reg.ny) }, uChunk: { value: new THREE.Vector2() }, uStride: { value: 1 }, uSkirt: { value: 5 },
        uOver: { value: dummy }, uOverRect: { value: new THREE.Vector4(reg.wx0, reg.wz0, ovW, ovH) }, uDetail: { value: dummy }, uDetailRect: { value: new THREE.Vector3() }, uHasDetail: { value: 0 }, uHole: { value: new THREE.Vector4(1e9, 1e9, -1e9, -1e9) } }
    });
    // min/max pyramid over 32-cell nodes (level 0), reduced 2x2 per level
    const lv = []; { const w0 = Math.ceil(reg.nx / CH), h0 = Math.ceil(reg.ny / CH); const mn = new Float32Array(w0 * h0).fill(1e9), mx = new Float32Array(w0 * h0).fill(-1e9);
      for (let i = 0; i < reg.ny; i += 2) for (let j = 0; j < reg.nx; j += 2) { const v = reg.h[i * reg.nx + j] * reg.scale, k = ((i / CH) | 0) * w0 + ((j / CH) | 0); if (v < mn[k]) mn[k] = v; if (v > mx[k]) mx[k] = v; }
      lv.push({ w: w0, h: h0, mn, mx }); while (lv[lv.length - 1].w > 1 || lv[lv.length - 1].h > 1) { const p = lv[lv.length - 1], w = Math.ceil(p.w / 2), h = Math.ceil(p.h / 2), mn = new Float32Array(w * h).fill(1e9), mx = new Float32Array(w * h).fill(-1e9);
        for (let i = 0; i < p.h; i++) for (let j = 0; j < p.w; j++) { const k = (i >> 1) * w + (j >> 1); mn[k] = Math.min(mn[k], p.mn[i * p.w + j]); mx[k] = Math.max(mx[k], p.mx[i * p.w + j]); } lv.push({ w, h, mn, mx }); } }
    const overL = new Image();
    const r = { id, reg, mat, lv, pool: [], used: 0, tex, over, dummy, isLA };
    if (this.opts.hole && isLA) mat.uniforms.uHole.value.set(this.opts.hole.x0, this.opts.hole.z0, this.opts.hole.x1, this.opts.hole.z1);
    this.loadOverview(r, `img/${id}_overview.jpg`);
    return r;
  }
  async loadOverview(r, url) {
    try { const b = await (await fetch('data/' + url)).blob(); const bm = await createImageBitmap(b, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
      const t = new THREE.Texture(bm); t.colorSpace = THREE.SRGBColorSpace; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = 8; t.generateMipmaps = true; t.flipY = false; t.needsUpdate = true;
      r.mat.uniforms.uOver.value = t; r.over = t; } catch (e) { console.warn('overview failed', url, e); }
  }
  getMesh(r) {
    if (r.used < r.pool.length) return r.pool[r.used++];
    const m = new THREE.Mesh(this.geo, r.mat); m.frustumCulled = false; m.matrixAutoUpdate = false; m.userData = { x: 0, y: 0, stride: 1, detail: null };
    m.onBeforeRender = function (renderer, scene, camera, geometry, material) {
      const u = material.uniforms, d = this.userData; u.uChunk.value.set(d.x, d.y); u.uStride.value = d.stride; u.uSkirt.value = Math.max(2.5, d.stride * r.reg.dx * .55);
      if (d.detail) { u.uDetail.value = d.detail.tex; u.uDetailRect.value.set(d.detail.x, d.detail.z, r.reg.img.tile); u.uHasDetail.value = 1; } else u.uHasDetail.value = 0;
      material.uniformsNeedUpdate = true;
    };
    this.group.add(m); r.pool.push(m); r.used++; return m;
  }
  tileKey(tx, ty) { return tx + '_' + ty; }
  getTile(r, tx, ty, prio) {
    const k = this.tileKey(tx, ty), t = this.tileTex.get(k);
    if (t) { t.last = this.frame; return t.tex ? t : null; }
    if (!this.tileQ.has(k)) { this.tileQ.add(k); this.pending = this.pending || []; this.pending.push({ k, tx, ty, prio, r }); }
    else { const p = this.pending.find(p => p.k === k); if (p) p.prio = Math.min(p.prio, prio); }
    return null;
  }
  pump() {
    if (!this.pending || !this.pending.length) return; const maxLoad = this.opts.phone ? 2 : 4;
    this.pending.sort((a, b) => a.prio - b.prio);
    while (this.loading < maxLoad && this.pending.length) {
      const p = this.pending.shift(); this.loading++; const { k, tx, ty, r } = p; this.tileTex.set(k, { tex: null, last: this.frame, x: r.reg.wx0 + tx * r.reg.img.tile, z: r.reg.wz0 + ty * r.reg.img.tile });
      fetch(`data/img/cor_${tx}_${ty}.jpg`).then(res => res.blob()).then(b => createImageBitmap(b, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' })).then(bm => {
        const t = new THREE.Texture(bm); t.colorSpace = THREE.SRGBColorSpace; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = 8; t.flipY = false; t.generateMipmaps = true; t.needsUpdate = true;
        const e = this.tileTex.get(k); e.tex = t; this.tileQ.delete(k); this.loading--;
      }).catch(() => { this.tileQ.delete(k); this.loading--; });
    }
    // evict
    const loaded = [...this.tileTex.entries()].filter(([k, v]) => v.tex); const cap = this.opts.phone ? 14 : 34;
    if (loaded.length > cap) { loaded.sort((a, b) => a[1].last - b[1].last); for (const [k, v] of loaded.slice(0, loaded.length - cap)) { v.tex.dispose(); v.tex.image?.close?.(); this.tileTex.delete(k); } }
  }
  visit(r, L, ci, cj, cp, K) {
    const reg = r.reg, size = CH << L, lvl = r.lv[L]; if (cj >= lvl.w || ci >= lvl.h) return;
    const sw = size * reg.dx, x0 = reg.wx0 + cj * sw, z0 = reg.wz0 + ci * sw, k = ci * lvl.w + cj, mn = lvl.mn[k], mx = lvl.mx[k];
    const sph = this.sph; sph.center.set(x0 + sw / 2, (mn + mx) / 2, z0 + sw / 2); sph.radius = Math.hypot(sw * .71, (mx - mn) / 2) + 4;
    if (!this.frustum.intersectsSphere(sph)) return;
    const cor = this.R.cor.reg; if (r.isLA && x0 >= cor.wx0 && x0 + sw <= cor.wx1 && z0 >= cor.wz0 && z0 + sw <= cor.wz1) return;
    const d = Math.max(sph.center.distanceTo(cp) - sph.radius, 0);
    if (L > 0 && d < sw * K) { for (let a = 0; a < 2; a++) for (let b = 0; b < 2; b++) this.visit(r, L - 1, ci * 2 + a, cj * 2 + b, cp, K); return; }
    const m = this.getMesh(r), ud = m.userData; ud.x = cj * size; ud.y = ci * size; ud.stride = 1 << L; m.visible = true;
    if (!r.isLA && sw <= reg.img.tile + 1 && d < 3800) { const tx = Math.floor((x0 - reg.wx0) / reg.img.tile), ty = Math.floor((z0 - reg.wz0) / reg.img.tile); ud.detail = this.getTile(r, tx, ty, d); } else ud.detail = null;
    this.stats.chunks++; this.stats.tris += CH * CH * 2;
  }
  update(camera, frame) {
    this.frame = frame; this.pv.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse); this.frustum.setFromProjectionMatrix(this.pv); this.sph = this.sph || new THREE.Sphere();
    this.stats = { chunks: 0, tris: 0 }; const K = 2.4 * (this.opts.lodScale || 1);
    for (const id of ['la', 'cor']) { const r = this.R[id]; for (let i = 0; i < r.pool.length; i++) r.pool[i].visible = false; r.used = 0; this.visit(r, r.lv.length - 1, 0, 0, camera.position, K); }
    this.pump();
  }
}
