import * as THREE from 'three';
import { U, GLSL } from './atmos.js';
const VS = /* glsl */`
attribute vec3 aInfo; attribute float aG; attribute float aDepth; attribute float aY; uniform float uSt[16]; uniform vec3 uCam;
varying vec3 vInfo; varying float vFill; varying vec3 vW; varying float vHas;
void main(){
  float st=aG>=0.?uSt[int(aG+.5)]:0.; vHas=aG>=0.?1.:0.; float dep=max(aDepth,3.5);
  vFill=clamp(st/dep,0.,1.); vec3 w=position; w.y=aY+st+.45; vW=w; vInfo=aInfo; // x=u (-1..1), y=s (m)
  gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);
}`;
const FS = GLSL + /* glsl */`
varying vec3 vInfo; varying float vFill; varying vec3 vW; varying float vHas;
vec3 ramp(float f){ vec3 a=vec3(.08,.62,.78), b=vec3(.95,.85,.2), c=vec3(1.,.5,.1), d=vec3(1.,.12,.2); return f<.4?mix(a,b,f/.4):f<.7?mix(b,c,(f-.4)/.3):mix(c,d,clamp((f-.7)/.3,0.,1.)); }
void main(){
  float u=abs(vInfo.x); float edge=1.-smoothstep(.55,1.,u); float fl=.5+.5*sin(vInfo.y*.12-uTime*(1.2+vFill*5.));
  vec3 col=ramp(vFill); float lit=.55+(uAmbSky.b*1.1+uSunCol.r*.12); col*=lit*(.75+.4*fl);
  col+=ramp(vFill)*.35*(1.-smoothstep(.0,.4,u))*uNight;
  float a=vHas>.5?(.30+.55*edge)*(.45+.55*smoothstep(0.,.1,vFill)):(.16*edge);
  float dist=distance(vW,uCam); col=applyFog(col,dist,vW.y);
  gl_FragColor=vec4(finish(col),a*(1.-smoothstep(25000.,60000.,dist)));
}`;
export class Channels {
  constructor(scene, world, list, gauges) {
    this.gauges = gauges; this.gids = Object.keys(gauges); this.gidx = Object.fromEntries(this.gids.map((g, i) => [g, i]));
    const P = [], I = [], G = [], D = [], Y = [], IDX = []; let vc = 0;
    for (const c of list) {
      const p = c.p, n = p.length / 2; if (n < 2) continue; const hw = Math.max(c.w, 4) / 2 * 1.0; let s = 0; const gi = c.g != null && this.gidx[c.g] != null ? this.gidx[c.g] : -1; const base = vc;
      for (let i = 0; i < n; i++) {
        const x = p[2 * i], z = p[2 * i + 1]; const ax = p[2 * Math.min(i + 1, n - 1)] - p[2 * Math.max(i - 1, 0)], az = p[2 * Math.min(i + 1, n - 1) + 1] - p[2 * Math.max(i - 1, 0) + 1]; const l = Math.hypot(ax, az) || 1; const nx = -az / l, nz = ax / l;
        if (i) s += Math.hypot(x - p[2 * i - 2], z - p[2 * i - 1]); const y = world.h(x, z);
        for (const u of [-1, 1]) { P.push(x + nx * hw * u, y, z + nz * hw * u); I.push(u, s, 0); G.push(gi); D.push(c.depth || 0); Y.push(y); vc++; }
        if (i) { const a = base + 2 * (i - 1); IDX.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
      }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('aInfo', new THREE.Float32BufferAttribute(I, 3)); g.setAttribute('aG', new THREE.Float32BufferAttribute(G, 1));
    g.setAttribute('aDepth', new THREE.Float32BufferAttribute(D, 1)); g.setAttribute('aY', new THREE.Float32BufferAttribute(Y, 1)); g.setIndex(vc > 65535 ? new THREE.Uint32BufferAttribute(IDX, 1) : new THREE.Uint16BufferAttribute(IDX, 1));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0, 0), 1e6);
    this.st = new Float32Array(16); this.mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3, uniforms: { ...U, uSt: { value: this.st } } });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.renderOrder = 3; this.mesh.frustumCulled = false; scene.add(this.mesh); this.count = list.length;
  }
  setTime(t) { const f = Math.min(Math.max(t * 4, 0), 104), i = Math.floor(f), fr = f - i; this.gids.forEach((g, k) => { const a = this.gauges[g].ft; this.st[k] = (a[i] * (1 - fr) + a[Math.min(i + 1, 104)] * fr) * 0.3048; }); }
  stageFt(g) { return this.st[this.gidx[g]] / 0.3048; }
}
