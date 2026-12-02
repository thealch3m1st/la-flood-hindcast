// Sky, sun/moon, storm lighting: shared uniforms + GLSL helpers used by every material.
import * as THREE from 'three';
export const U = {
  uTime: { value: 0 }, uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uSunCol: { value: new THREE.Vector3(1, 1, 1) },
  uSkyHor: { value: new THREE.Vector3(.6, .7, .8) }, uSkyZen: { value: new THREE.Vector3(.2, .35, .6) },
  uAmbSky: { value: new THREE.Vector3(.3, .35, .4) }, uAmbGnd: { value: new THREE.Vector3(.1, .1, .1) }, uFogCol: { value: new THREE.Vector3(.6, .7, .8) },
  uFogDens: { value: 0.00006 }, uRain: { value: 0 }, uWet: { value: 0 }, uNight: { value: 0 }, uFlash: { value: 0 }, uExposure: { value: 1.0 }, uCloud: { value: 0.6 },
  uCam: { value: new THREE.Vector3() },
};
export const GLSL = /* glsl */`
precision highp isampler2D;
uniform float uTime, uFogDens, uRain, uWet, uNight, uFlash, uExposure, uCloud;
uniform vec3 uSunDir, uSunCol, uSkyHor, uSkyZen, uAmbSky, uAmbGnd, uFogCol, uCam;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.,1.); }
vec3 finish(vec3 c){ return pow(aces(c*uExposure), vec3(1./2.2)); }
float hash12(vec2 p){ vec3 p3=fract(vec3(p.xyx)*.1031); p3+=dot(p3,p3.yzx+33.33); return fract((p3.x+p3.y)*p3.z); }
vec2 hash22(vec2 p){ vec3 p3=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973)); p3+=dot(p3,p3.yzx+33.33); return fract((p3.xx+p3.yz)*p3.zy); }
float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hash12(i),hash12(i+vec2(1,0)),f.x),mix(hash12(i+vec2(0,1)),hash12(i+vec2(1,1)),f.x),f.y); }
float fbm(vec2 p){ float a=.5, s=0.; for(int i=0;i<4;i++){ s+=a*vnoise(p); p=p*2.03+vec2(17.1,9.2); a*=.5; } return s; }
vec3 skyBase(vec3 rd){
  float h=clamp(rd.y,-.3,1.); vec3 c=mix(uSkyHor,uSkyZen,pow(max(h,0.),.45));
  float sd=max(dot(rd,uSunDir),0.); c+=uSunCol*(pow(sd,6.)*.10+pow(sd,180.)*2.0)*(1.-uCloud*.85);
  return c+uFlash*vec3(.45,.55,.9)*.5;
}
vec3 applyFog(vec3 c,float d,float y){ float f=1.-exp(-d*uFogDens*(.5+1.5*exp(-max(y,0.)/260.))); return mix(c,uFogCol,clamp(f,0.,.96)); }
`;
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const MOON = new THREE.Vector3(-.45, .62, .5).normalize();
const mix3 = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
// t: hours since Dec 1 12Z; rain01: 0..1 storm intensity near the view; returns sun elevation (deg)
export function updateAtmos(tHours, rain01, flash, timeSec) {
  const hr = ((12 + tHours - 8) % 24 + 24) % 24;      // PST clock
  const lat = 34 * Math.PI / 180, dec = -21.9 * Math.PI / 180, H = (hr - 11.9) * 15 * Math.PI / 180;
  const sinEl = Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(H); const el = Math.asin(sinEl);
  const az = Math.atan2(-Math.sin(H) * Math.cos(dec), Math.cos(lat) * Math.sin(dec) - Math.sin(lat) * Math.cos(dec) * Math.cos(H)); // from north, east positive
  // world: x east, z south
  const elD = el * 180 / Math.PI; const moonW = 1 - smooth(-7, 1, elD);
  U.uSunDir.value.set(Math.sin(az) * Math.cos(el), Math.max(sinEl, 0.02), -Math.cos(az) * Math.cos(el)).lerp(MOON, moonW).normalize();
  const day = smooth(-5, 8, elD), dusk = Math.exp(-(((elD - 1) / 7) ** 2));
  const cloud = Math.min(1, 0.55 + 0.45 * rain01); U.uCloud.value = cloud;
  const clearHor = [.68, .80, .95], clearZen = [.20, .38, .75], stormHor = [.30, .33, .38], stormZen = [.13, .16, .21], nightHor = [.03, .042, .085], nightZen = [.008, .015, .04], duskHor = [.75, .38, .22];
  let hor = mix3(clearHor, stormHor, cloud * .92), zen = mix3(clearZen, stormZen, cloud * .92);
  hor = mix3(nightHor, hor, day); zen = mix3(nightZen, zen, day); hor = mix3(hor, mix3(duskHor, stormHor, cloud * .7).map(v => v * .7), dusk * .5 * (1 - cloud * .4));
  U.uSkyHor.value.set(...hor); U.uSkyZen.value.set(...zen); U.uFogCol.value.set(...hor.map(v => v * .95 + .004));
  const warm = [1.0, .62, .38], white = [1.0, .96, .9]; const sc = mix3(warm, white, smooth(2, 25, elD)); const sI = Math.max(Math.sin(el), 0) ** .6 * 5.0 * (1 - cloud * .88) * day;
  const mI = moonW * (1 - cloud * .55) * .22; U.uSunCol.value.set(sc[0] * sI + .55 * mI, sc[1] * sI + .72 * mI, sc[2] * sI + 1.0 * mI);
  const amb = mix3([.034, .05, .105], mix3([.55, .62, .78], [.28, .31, .37], cloud), day);
  U.uAmbSky.value.set(...amb.map(v => v * 1.0)); U.uAmbGnd.value.set(...amb.map(v => v * .45));
  U.uNight.value = 1 - day; U.uRain.value = rain01; U.uWet.value = Math.min(1, rain01 * 1.6 + 0.0); U.uFlash.value = flash; U.uTime.value = timeSec;
  U.uFogDens.value = 0.000004 + rain01 * 0.000007 + (1 - day) * 0.000003; U.uExposure.value = 1.05 + (1 - day) * 1.1 + flash * 0.3;
  return elD;
}
// Sky dome with fbm clouds
export function makeSky() {
  const m = new THREE.ShaderMaterial({
    uniforms: U, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    vertexShader: `varying vec3 vD; void main(){ vD=position; vec4 p=modelViewMatrix*vec4(position,1.); gl_Position=projectionMatrix*p; gl_Position.z=gl_Position.w; }`,
    fragmentShader: GLSL + `varying vec3 vD; void main(){
      vec3 rd=normalize(vD); vec3 c=skyBase(rd);
      float up=max(rd.y,0.); vec2 p=rd.xz/(up+.12)*1.4+vec2(uTime*.004,uTime*.002);
      float n=fbm(p*1.7), m=smoothstep(.55-uCloud*.32,.95,n)*smoothstep(-.02,.18,rd.y);
      vec3 cc=mix(vec3(.9,.92,.95)*(uAmbSky*1.8+uSunCol*.25),vec3(.12,.13,.16)*(uAmbSky*1.6+.12)+uSunCol*.04,uCloud);
      cc+=uFlash*vec3(.55,.65,1.)*(.6+n);
      c=mix(c,cc,m*(.55+.4*uCloud));
      c=mix(c,uFogCol,smoothstep(.12,-.02,rd.y));
      gl_FragColor=vec4(finish(c),1.);
    }`
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(1000, 32, 16), m); mesh.frustumCulled = false; mesh.renderOrder = -10; return mesh;
}
