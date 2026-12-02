import * as THREE from 'three';
import { U, GLSL } from './atmos.js';
import { DATA, E0, N0 } from './data.js';
const VS = /* glsl */`
attribute float aMeta; uniform vec3 uOrg; uniform vec3 uQ; varying vec3 vW; varying float vK; varying float vHash; varying float vDist;
void main(){ vec3 p=vec3(position.x*uQ.x+uOrg.x, position.y*uQ.y+uOrg.y, position.z*uQ.x+uOrg.z); float m=aMeta<0.?aMeta+65536.:aMeta; vK=mod(m,256.); vHash=floor(m/256.)/255.; vW=p;
  vDist=distance(p,cameraPosition); gl_Position=projectionMatrix*viewMatrix*vec4(p,1.); }`;
const FS = GLSL + /* glsl */`
varying vec3 vW; varying float vK; varying float vHash; varying float vDist;
void main(){
  vec3 N=normalize(cross(dFdx(vW),dFdy(vW))); bool roof=mod(vK,2.)>.5; bool house=vK>1.5;
  vec3 base=house?mix(vec3(.55,.42,.34),vec3(.62,.58,.5),vHash):mix(vec3(.42,.43,.45),vec3(.62,.6,.55),vHash);
  vec3 alb=roof?base*.62:base; alb*=mix(1.,.7,uWet);
  float win=0.; vec3 emis=vec3(0.);
  if(!roof){ vec2 g=vec2((vW.x+vW.z)/3.2,vW.y/3.3); vec2 f=fract(g); float on=step(.28,f.x)*step(f.x,.72)*step(.3,f.y)*step(f.y,.78); float lit=step(.55,hash12(floor(g)+vHash*37.));
    win=on*step(2.5,vW.y-vHash*0.); alb=mix(alb,vec3(.07,.09,.13),win*.8); emis=win*lit*vec3(1.,.72,.38)*(.5+1.5*uNight)*.55; }
  float ndl=max(dot(N,uSunDir),0.); vec3 col=alb*(uSunCol*ndl+mix(uAmbGnd,uAmbSky,N.y*.5+.5))+emis;
  vec3 V=normalize(uCam-vW); vec3 R=reflect(-V,N); col+=skyBase(R)*(.04+.28*pow(1.-max(dot(N,V),0.),4.))*(.15+.7*uWet)*(roof?.6:1.)*win;
  col=applyFog(col,vDist,vW.y); gl_FragColor=vec4(finish(col),1.);
}`;
export class Buildings {
  constructor(scene, phone) {
    this.group = new THREE.Group(); scene.add(this.group); this.tiles = new Map(); this.phone = phone; this.ready = false; this.loading = 0; this.count = 0;
    this.mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms: { ...U, uOrg: { value: new THREE.Vector3() }, uQ: { value: new THREE.Vector3(.05, .02, 0) } }, side: THREE.DoubleSide});
  }
  async init() { try { this.idx = await (await fetch(DATA + 'bld/index.json')).json(); this.ready = true; this.count = this.idx.count; } catch (e) { this.ready = false; } }
  tileKey(tx, ty) { return tx + '_' + ty; }
  update(cam, enabled) {
    this.group.visible = enabled; if (!this.ready || !enabled) return; const T = this.idx.tile, R = this.phone ? 1600 : 2600;
    const tx0 = Math.floor((cam.x - R - this.idx.ox) / T), tx1 = Math.floor((cam.x + R - this.idx.ox) / T), ty0 = Math.floor((cam.z - R - this.idx.oz) / T), ty1 = Math.floor((cam.z + R - this.idx.oz) / T);
    const want = new Set();
    for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) { const k = this.tileKey(tx, ty); if (!this.idx.tiles[k]) continue; const cx = this.idx.ox + (tx + .5) * T, cz = this.idx.oz + (ty + .5) * T; if (Math.hypot(cx - cam.x, cz - cam.z) > R + T * .71) continue; want.add(k); if (!this.tiles.has(k) && this.loading < 3) this.load(k, tx, ty); }
    for (const [k, t] of this.tiles) { if (t.mesh) t.mesh.visible = want.has(k); t.last = want.has(k) ? performance.now() : t.last; }
    if (this.tiles.size > (this.phone ? 8 : 20)) { const old = [...this.tiles.entries()].filter(([k, t]) => t.mesh && !want.has(k)).sort((a, b) => a[1].last - b[1].last).slice(0, this.tiles.size - (this.phone ? 8 : 20)); for (const [k, t] of old) { this.group.remove(t.mesh); t.mesh.geometry.dispose(); this.tiles.delete(k); } }
  }
  async load(k, tx, ty) {
    this.tiles.set(k, { mesh: null, last: performance.now() }); this.loading++;
    try { const buf = await (await fetch(`${DATA}bld/${k}.bin`)).arrayBuffer(); const nv = new Uint32Array(buf, 0, 1)[0]; const i16 = new Int16Array(buf, 4, nv * 4); const ib = new THREE.InterleavedBuffer(i16, 4);
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.InterleavedBufferAttribute(ib, 3, 0, false)); g.setAttribute('aMeta', new THREE.InterleavedBufferAttribute(ib, 1, 3, false));
      g.boundingSphere = new THREE.Sphere(new THREE.Vector3(this.idx.ox + (tx + .5) * this.idx.tile, 50, this.idx.oz + (ty + .5) * this.idx.tile), this.idx.tile);
      const m = this.mat.clone(); m.uniforms = { ...U, uOrg: { value: new THREE.Vector3(this.idx.ox + tx * this.idx.tile, this.idx.yoff, this.idx.oz + ty * this.idx.tile) }, uQ: { value: new THREE.Vector3(this.idx.xs, this.idx.ys, 0) } };
      const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; this.group.add(mesh); this.tiles.get(k).mesh = mesh;
    } catch (e) { this.tiles.delete(k); }
    this.loading--;
  }
}
