// GLSL water shading shared by sim water, basins, ocean. Needs atmos GLSL first.
export const WATER_GLSL = /* glsl */`
vec3 depthColor(float d){
  vec3 c0=vec3(.42,.60,.56), c1=vec3(.08,.38,.52), c2=vec3(.03,.16,.44), c3=vec3(.12,.04,.30);
  return mix(mix(mix(c0,c1,smoothstep(0.,.35,d)),c2,smoothstep(.3,1.,d)),c3,smoothstep(1.,2.6,d));
}
float wh(vec2 q1,vec2 q2,vec2 q3){ return vnoise(q1)*.6+vnoise(q2)*.3+vnoise(q3)*.15; }
vec3 waterNormal(vec2 p, vec2 flow, float amp){
  float t=uTime; vec2 q1=p*.35+flow*t*.25+vec2(t*.05,t*.03), q2=p*1.1-flow*t*.45+vec2(-t*.07,t*.04), q3=p*3.1+vec2(t*.21,-t*.15); float e=.07;
  float h0=wh(q1,q2,q3), hx=wh(q1+vec2(e*.35,0.),q2+vec2(e*1.1,0.),q3+vec2(e*3.1,0.)), hz=wh(q1+vec2(0.,e*.35),q2+vec2(0.,e*1.1),q3+vec2(0.,e*3.1));
  return normalize(vec3(-(hx-h0)/e*amp,1.,-(hz-h0)/e*amp));
}
vec2 rainRipple(vec2 p){
  vec2 g=vec2(0.); for(int k=0;k<2;k++){ vec2 pp=p*(1.6+float(k)*.9)+float(k)*7.3; vec2 c=floor(pp), f=fract(pp)-.5; vec2 o=(hash22(c)-.5)*.6; float ph=fract(uTime*(.7+hash12(c+3.))+hash12(c));
    vec2 dv=f-o; float r=length(dv); float w=sin((r-ph*.45)*38.)*exp(-abs(r-ph*.45)*18.)*(1.-ph); g+=normalize(dv+1e-4)*w; }
  return g;
}
// returns rgb (display-referred after finish, fog applied) + alpha
vec4 shadeWater(vec3 W, float d, vec2 vel, float cover){
  vec3 toC=uCam-W; float dist=length(toC); vec3 V=toC/max(dist,1e-3); float sp=length(vel);
  float lodAmp=1./(1.+dist*.0016);
  vec3 N=waterNormal(W.xz,vel*.35,mix(.20,.65,clamp(sp*.45+uRain*.5,0.,1.))*lodAmp);
  if(uRain>.02&&dist<500.){ vec2 rr=rainRipple(W.xz); N=normalize(N+vec3(rr.x,0.,rr.y)*.5*uRain*(1.-dist/500.)); }
  float NdV=max(dot(N,V),0.); float F=.02+.98*pow(1.-NdV,5.); F=clamp(F*(1.+.5*uWet),0.,1.);
  vec3 R=reflect(-V,N); R.y=abs(R.y)+.02; vec3 refl=min(skyBase(R),vec3(.85));
  vec3 body=depthColor(d)*(uAmbSky*1.9+uSunCol*.3*max(N.y,0.)+.02);
  vec3 col=mix(body,refl,F);
  col+=uSunCol*pow(max(dot(R,uSunDir),0.),260.)*3.5*(1.-uCloud*.7);
  float foamN=fbm(W.xz*.9+vel*uTime*.35); float edge=(1.-smoothstep(.012,.07,d))*.8; float fast=smoothstep(.8,2.0,sp);
  float foam=clamp(edge*(foamN*1.2-.15)+fast*(foamN*1.4-.1),0.,1.);
  col=mix(col,vec3(.9,.94,.96)*(uAmbSky*1.7+uSunCol*.22+.04),foam*.8);
  float a=mix(.62,.96,1.-exp(-d*3.))*cover; a=max(a,foam*.85*cover);
  col=applyFog(col,dist,W.y);
  return vec4(finish(col),a);
}
`;
