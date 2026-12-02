import * as THREE from 'three';
import { U } from './atmos.js';
// ---- glowing flow trails advected by the (solver or derived) velocity field
const VS = /* glsl */`
attribute vec2 aC; attribute vec3 iHead; attribute vec3 iTail; attribute vec2 iInfo; uniform float uSize;
varying float vA; varying float vSp;
void main(){
  vec3 p=mix(iTail,iHead,aC.x); vec4 mv=viewMatrix*vec4(p,1.); vec3 dv=(viewMatrix*vec4(iHead-iTail,0.)).xyz;
  vec2 sd=normalize(vec2(-dv.y,dv.x)+vec2(1e-5,0.)); float dist=-mv.z; float w=clamp(dist*.0022*uSize,.16,5.5);
  mv.xy+=sd*aC.y*w; gl_Position=projectionMatrix*mv; vA=(aC.x*.85+.15)*iInfo.x; vSp=iInfo.y;
}`;
const FS = /* glsl */`
varying float vA; varying float vSp; uniform float uNight;
void main(){ vec3 c=mix(vec3(.15,.75,1.),vec3(1.,.95,.8),smoothstep(.2,2.2,vSp)); float a=vA; gl_FragColor=vec4(c*(1.6+uNight*.8)*a,a); }`;
export class FlowTrails {
  constructor(scene, world, sim, opts) {
    this.world = world; this.sim = sim; this.N = opts.phone ? 4000 : 14000; const N = this.N;
    const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(12), 3));
    g.setAttribute('aC', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 1, 1, -1, 1, 1]), 2)); g.setIndex([0, 2, 1, 1, 2, 3]);
    this.head = new Float32Array(N * 3); this.tail = new Float32Array(N * 3); this.info = new Float32Array(N * 2);
    this.aH = new THREE.InstancedBufferAttribute(this.head, 3); this.aT = new THREE.InstancedBufferAttribute(this.tail, 3); this.aI = new THREE.InstancedBufferAttribute(this.info, 2);
    for (const a of [this.aH, this.aT, this.aI]) a.setUsage(THREE.DynamicDrawUsage); g.setAttribute('iHead', this.aH); g.setAttribute('iTail', this.aT); g.setAttribute('iInfo', this.aI); g.instanceCount = N;
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e7);
    this.mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uNight: U.uNight, uSize: { value: 1 } } });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 8; scene.add(this.mesh);
    this.px = new Float32Array(N), this.pz = new Float32Array(N), this.age = new Float32Array(N), this.life = new Float32Array(N); this.spawn = []; this.spawnT = -9; this.vis = 6; this.dead = true;
    for (let i = 0; i < N; i++) { this.life[i] = 2 + Math.random() * 4; this.age[i] = Math.random() * this.life[i]; this.head[i * 3 + 1] = -1e5; this.tail[i * 3 + 1] = -1e5; }
  }
  rebuild() {
    this.spawn = [];
    for (const D of Object.values(this.sim.doms)) { if (!D.cur) continue; const m = D.meta, A = D.cur.a.data; const L = [];
      for (let j = 0; j < m.ny; j += 2) for (let i = 0; i < m.nx; i += 2) { const o = (j * m.nx + i) * 4; if (A[o] > 20) L.push(D.wx0 + (i + .5) * m.dx, D.wz0 + (j + .5) * m.dy); }
      this.spawn.push(Float32Array.from(L)); }
  }
  respawn(i, tgt) {
    let bx = 0, bz = 0, bd = 1e18, any = false;
    for (let k = 0; k < 5; k++) { const S = this.spawn[(Math.random() * this.spawn.length) | 0]; if (!S || !S.length) continue; const c = ((Math.random() * (S.length / 2)) | 0) * 2; const x = S[c] + (Math.random() - .5) * 8, z = S[c + 1] + (Math.random() - .5) * 8; const d = (x - tgt.x) ** 2 + (z - tgt.z) ** 2; if (d < bd) { bd = d; bx = x; bz = z; any = true; } }
    if (!any) { this.px[i] = NaN; return; } this.px[i] = bx; this.pz[i] = bz; this.age[i] = 0; this.life[i] = 1.5 + Math.random() * 3.5;
  }
  update(dt, tgt, enabled) {
    this.mesh.visible = enabled; if (!enabled) return; const now = performance.now();
    if (now - this.spawnT > 700) { this.rebuild(); this.spawnT = now; }
    const N = this.N, vis = this.vis, H = this.head, T = this.tail, I = this.info, w = this.world;
    for (let i = 0; i < N; i++) {
      this.age[i] += dt; let x = this.px[i], z = this.pz[i]; let s = Number.isNaN(x) ? null : this.sim.sample(x, z);
      if (!s || s.d < 0.04 || this.age[i] > this.life[i] || (x - tgt.x) ** 2 + (z - tgt.z) ** 2 > 9e6) { this.respawn(i, tgt); x = this.px[i]; z = this.pz[i]; if (Number.isNaN(x)) { H[i * 3 + 1] = T[i * 3 + 1] = -1e5; continue; } s = this.sim.sample(x, z); if (!s) { H[i * 3 + 1] = T[i * 3 + 1] = -1e5; continue; } }
      const sp = Math.hypot(s.u, s.v), mvx = s.u * vis * dt, mvz = -s.v * vis * dt; x += mvx; z += mvz; this.px[i] = x; this.pz[i] = z;
      const y = w.h(x, z) + s.d + .25, L = Math.max(sp * vis * .45, 2.2) / Math.max(sp, 1e-3), fade = Math.min(this.age[i] / .5, 1, (this.life[i] - this.age[i]) / .7);
      H[i * 3] = x; H[i * 3 + 1] = y; H[i * 3 + 2] = z; T[i * 3] = x - s.u * L; T[i * 3 + 1] = y; T[i * 3 + 2] = z + s.v * L; I[i * 2] = Math.max(fade, 0) * Math.min(1, .35 + s.d * 1.5); I[i * 2 + 1] = sp;
    }
    this.aH.needsUpdate = this.aT.needsUpdate = this.aI.needsUpdate = true;
  }
}
// ---- rain streaks around the camera, density driven by MRMS intensity
export class RainFX {
  constructor(scene, phone) {
    const N = phone ? 5000 : 22000, seed = new Float32Array(N * 2 * 3), end = new Float32Array(N * 2); const pos = new Float32Array(N * 2 * 3);
    for (let i = 0; i < N; i++) { const a = Math.random(), b = Math.random(), r = (i + .5) / N; for (let k = 0; k < 2; k++) { seed.set([a, b, r], (i * 2 + k) * 3); end[i * 2 + k] = k; } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aSeed', new THREE.BufferAttribute(seed, 3)); g.setAttribute('aEnd', new THREE.BufferAttribute(end, 1)); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e7);
    this.u = { uCamP: { value: new THREE.Vector3() }, uInt: { value: 0 }, uBase: { value: 0 }, uFade: { value: 1 }, uTime: U.uTime, uWind: { value: new THREE.Vector2(.18, .06) } };
    this.mat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: this.u,
      vertexShader: `attribute vec3 aSeed; attribute float aEnd; uniform vec3 uCamP; uniform float uInt,uBase,uTime,uFade; uniform vec2 uWind; varying float vA;
      void main(){ const float R=120., H=150.; if(aSeed.z>uInt||uFade<.01){ gl_Position=vec4(2.,2.,2.,1.); vA=0.; return; }
        vec2 xz=uCamP.xz+(fract(aSeed.xy*vec2(1.,1.)-uCamP.xz/(2.*R))-.5)*2.*R; float y=fract(aSeed.x*13.7+aSeed.y*7.1-uTime*(.9+.4*aSeed.z))*H;
        vec3 p=vec3(xz.x,uBase+y,xz.y); p.xz+=uWind*(y)*(1.-aEnd*0.); p.y+=aEnd*2.2; p.xz-=uWind*aEnd*2.2*5.; 
        vec4 mv=viewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv; vA=(.18+.22*aSeed.z)*uFade*(1.-aEnd*.7)*(1.-smoothstep(60.,R,length(xz-uCamP.xz))); }`,
      fragmentShader: `varying float vA; void main(){ gl_FragColor=vec4(.72,.82,1.,vA); }` });
    this.mesh = new THREE.LineSegments(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 9; scene.add(this.mesh);
  }
  update(cam, groundY, int01, enabled) { this.mesh.visible = enabled && int01 > .01; const agl = cam.y - groundY; this.u.uCamP.value.copy(cam); this.u.uBase.value = groundY; this.u.uInt.value = Math.min(1, int01); this.u.uFade.value = 1 - Math.min(1, Math.max(0, (agl - 90) / 160)); }
}
