import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { jget, bget, Region, World, Rain, pst, T_MAX, E0, N0 } from './data.js';
import { U, updateAtmos, makeSky } from './atmos.js';
import { Terrain } from './terrain.js';
import { SimWater, Basins } from './water.js';
import { Channels } from './channels.js';
import { FlowTrails, RainFX } from './particles.js';
import { Buildings } from './buildings.js';
import { Overlay } from './overlay.js';
import { CameraRig } from './camera.js';

const $ = id => document.getElementById(id);
const qs = new URLSearchParams(location.search);
const phone = qs.has('phone') ? qs.get('phone') === '1' : (innerWidth < 700 || (matchMedia('(pointer:coarse)').matches && innerWidth < 900));
const quality = qs.get('q') || (phone ? 'low' : 'high');
const V = window.__v3d = { ready: false, errors: [], phone, quality, stats: {}, t: 0 };
addEventListener('error', e => { V.errors.push(String(e.message)); const s = $('status'); if (s) s.textContent = 'Error: ' + e.message; });
addEventListener('unhandledrejection', e => V.errors.push('promise: ' + (e.reason && e.reason.message || e.reason)));
const setStatus = s => { $('loadmsg').textContent = s; };
document.body.classList.toggle('phone', phone);

async function main() {
  setStatus('Loading terrain data…');
  const [regionsMeta, vec, rainMeta, waterIdx] = await Promise.all([jget('regions.json'), jget('vectors.json'), jget('rain.json'), jget('water/index.json').catch(() => ({ domains: {} }))]);
  const [corBuf, laBuf, rainBuf] = await Promise.all([bget('cor.i16'), bget('la.i16'), bget('rain.u8')]);
  const cor = new Region(regionsMeta.cor, corBuf), la = new Region(regionsMeta.la, laBuf); const world = new World({ cor, la }); const rain = new Rain(rainMeta, rainBuf);
  V.world = world; V.vec = vec; V.rain = rain;

  // renderer / scene
  const renderer = new THREE.WebGLRenderer({ canvas: $('gl'), antialias: !(quality === 'high' && !phone), powerPreference: 'high-performance', alpha: false });
  const dpr = Math.min(devicePixelRatio || 1, phone ? 1.5 : (quality === 'high' ? 1.75 : 1)); renderer.setPixelRatio(dpr); renderer.outputColorSpace = THREE.LinearSRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping;
  const scene = new THREE.Scene(); const camera = new THREE.PerspectiveCamera(55, 1, 2, 160000);
  const sky = makeSky(); scene.add(sky);
  let composer = null, bloom = null;
  const resize = () => { const w = innerWidth, h = innerHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.fov = w / h < 1 ? 70 : 55; camera.updateProjectionMatrix(); if (composer) { composer.setSize(w, h); composer.setPixelRatio(dpr); } };
  if (quality === 'high' && !phone) {
    const rt = new THREE.WebGLRenderTarget(innerWidth * dpr, innerHeight * dpr, { type: THREE.HalfFloatType, samples: 4 }); composer = new EffectComposer(renderer, rt); composer.addPass(new RenderPass(scene, camera));
    bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), .55, .55, .82); composer.addPass(bloom); composer.addPass(new OutputPass());
  }
  addEventListener('resize', resize); resize();

  const corWorld = { x0: cor.wx0, z0: cor.wz0, x1: cor.wx1, z1: cor.wz1 };
  const terrain = new Terrain(scene, { cor, la }, { phone, hole: corWorld, lodScale: phone ? .6 : 1 }); world.cor_tex = terrain.R.cor.tex; world.la_tex = terrain.R.la.tex;
  const sim = new SimWater(scene, world, { phone }); await sim.init(waterIdx);
  const channels = new Channels(scene, world, vec.channels, vec.gauges);
  const basins = new Basins(scene, terrain.R.la.tex, la, vec.accumulators, phone);
  const trails = new FlowTrails(scene, world, sim, { phone });
  const rainfx = new RainFX(scene, phone);
  const buildings = new Buildings(scene, phone); await buildings.init();
  const rig = new CameraRig(camera, $('gl'), world); V.rig = rig;
  V.sim = sim; V.terrain = terrain; V.buildings = buildings; V.channels = channels; V.basins = basins; V.camera = camera; V.scene = scene; V.renderer = renderer;

  // ---- overlay: pins + labels
  const card = $('card');
  const overlay = new Overlay($('ov'), camera, world, { pin: (r, it) => selectPin(r) }, phone); V.overlay = overlay;
  for (const r of vec.reports) overlay.addPin(r);
  vec.accumulators.forEach((a, i) => { a.item = overlay.addLabel('basin', a.xz[0], a.xz[1], 90, `<b>${a.name}</b><span class="vol">—</span><i>illustrative</i>`, { maxDist: 90000 }); });
  vec.sumps.forEach(s => { s.item = overlay.addLabel('sump', s.xz[0], s.xz[1], 26, `<b>${s.name}</b><span class="dep">—</span>`, { maxDist: 5200 }); });
  const placeTags = [['I-710 (Long Beach Fwy)', 'i710'], ['Los Angeles River', 'lariver']];
  for (const [nm, key] of placeTags) { const p = vec.routes[key]; if (p && p.length) { const m = p[Math.floor(p.length * (key === 'i710' ? .4 : .55))]; overlay.addLabel('place', m[0], m[1], 40, `<b>${nm}</b>`, { maxDist: 14000 }); } }

  function selectPin(r) {
    const s = sim.sample(r.xz[0], r.xz[1]); const media = r.img ? `<img src="${r.img}" alt="">` : r.vid ? `<video src="${r.vid}" muted playsinline controls preload="metadata"></video>` : '';
    card.innerHTML = `<button id="cardx" aria-label="close">×</button>${media}<div class="ct"><b>${r.who || r.id}</b> · ${r.pst ? r.pst.replace('2026-', '').replace(' PST', '') + ' PST' : 'time unknown'}</div><div class="cs">${r.kind || ''}</div><div class="cs">${r.where || ''}</div>
      <div class="cs dim">Location confidence: ${r.conf || 'unknown'}${r.unc ? ' (±' + r.unc + ' m)' : ''}${r.depth ? ' · reported depth: ' + r.depth : ''}</div>
      <div class="cs">${s ? `Simulated depth here now: <b>${s.d.toFixed(2)} m</b>` : 'Outside the simulated hot-spot domains (no solver output here yet).'}</div>${r.url ? `<a href="${r.url}" target="_blank" rel="noopener">source post ↗</a>` : ''}`;
    card.classList.add('on'); $('cardx').onclick = () => card.classList.remove('on'); V.selected = r;
    if (r.t >= 0) setTime(Math.max(0, Math.min(T_MAX, r.t)), true);
    rig.flyTo({ tx: r.xz[0], ty: world.h(r.xz[0], r.xz[1]), tz: r.xz[1], dist: 420, el: .5, az: rig.s.az }, 3.0); cinematic(false); stopTour();
  }

  // ---- time / play
  let t = 11, playing = false, speed = 900; V.t = t;
  function setTime(v, pause) { t = Math.max(0, Math.min(T_MAX, v)); if (pause) playing = false; syncUI(); }
  V.setTime = setTime;
  const accSeries = id => { const L = sim.doms.la; return L && L.run && L.run.acc && L.run.acc[id]; };
  const run = () => { const D = Object.values(sim.doms)[0]; return D && D.run; };
  // ---- UI wiring
  const slider = $('slider'); slider.max = T_MAX; slider.step = .0625;
  slider.oninput = () => { setTime(+slider.value, true); };
  $('play').onclick = () => { playing = !playing; if (playing && t >= T_MAX - .01) t = 0; syncUI(); };
  document.querySelectorAll('[data-speed]').forEach(b => b.onclick = () => { speed = +b.dataset.speed; document.querySelectorAll('[data-speed]').forEach(x => x.classList.toggle('on', x === b)); });
  const layers = { bld: true, water: true, flow: true, chan: true, basin: true, pins: true, rain: true, labels: true, bloom: !!bloom }; V.layers = layers;
  document.querySelectorAll('[data-layer]').forEach(inp => { const k = inp.dataset.layer; inp.checked = layers[k]; inp.onchange = () => { layers[k] = inp.checked; applyLayers(); }; if (k === 'bloom' && !bloom) inp.parentElement.style.display = 'none'; });
  function applyLayers() {
    sim.group.visible = layers.water; channels.mesh.visible = layers.chan; basins.group.visible = layers.basin; overlay.items.forEach(it => { const on = it.kind === 'pin' ? layers.pins : layers.labels; it.on = on; if (!on) { it.el.style.display = 'none'; it.vis = false; } });
    if (bloom) bloom.enabled = layers.bloom;
  }
  applyLayers();
  let tourTimer = null, tourIdx = 0;
  const flyDefs = {
    i710: () => { const p = vec.routes.i710; if (p && p.length > 3) { cinematic(false); rig.followPath(p, 85, 130, 420); } },
    river: () => { let p = (vec.routes.lariver || []).filter(q => q[0] > cor.wx0 && q[0] < cor.wx1 && q[1] > cor.wz0 && q[1] < cor.wz1).slice().reverse(); if (p.length > 3) { cinematic(false); rig.followPath(p, 95, 170, 450); } },
    bell: () => { const s = vec.sumps.find(s => /Bell/.test(s.name)); if (s) rig.orbitAround(s.xz[0], s.xz[1], 1100, 330, 70); },
  };
  vec.accumulators.forEach(a => { flyDefs[a.id] = () => rig.orbitAround(a.xz[0], a.xz[1], a.r * 1.35, 1000, 80); });
  function stopTour() { clearTimeout(tourTimer); tourTimer = null; $('tour').classList.remove('on'); }
  function cinematic(on) { rig.drift = on; $('cine').classList.toggle('on', on); }
  document.querySelectorAll('[data-fly]').forEach(b => b.onclick = () => { stopTour(); (flyDefs[b.dataset.fly] || (() => { }))(); document.querySelectorAll('[data-fly]').forEach(x => x.classList.toggle('on', x === b)); card.classList.remove('on'); });
  $('cine').onclick = () => { rig.interrupt(); cinematic(!rig.drift); };
  $('tour').onclick = () => { if (tourTimer) { stopTour(); return; } $('tour').classList.add('on'); const seq = ['bell', 'i710', 'sepulveda', 'river', 'whittier', 'hansen', 'santafe']; playing = true; const next = () => { const k = seq[tourIdx++ % seq.length]; flyDefs[k]?.(); tourTimer = setTimeout(next, 28000); }; next(); };
  rig.onInterrupt = () => { document.querySelectorAll('[data-fly]').forEach(x => x.classList.remove('on')); };
  $('menu').onclick = () => $('panel').classList.toggle('open');
  $('home').onclick = () => { stopTour(); rig.interrupt(); rig.flyTo({ tx: -3000, ty: 20, tz: -2000, dist: 24000, az: .6, el: .6 }, 3.5); };
  addEventListener('keydown', e => { if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return; if (e.key === ' ') { e.preventDefault(); $('play').click(); } else if (e.key === 'h') document.body.classList.toggle('hideui'); else if (e.key === 'f') $('fps').classList.toggle('on'); });

  // water run selector / status
  function runSelect() {
    const sel = $('runsel'); sel.innerHTML = ''; for (const [id, d] of Object.entries(sim.index.domains)) for (const r of d.runs) { const o = document.createElement('option'); o.value = id + '|' + r.id; o.textContent = `${id.toUpperCase()} · ${r.label} (${r.frames} frames)`; sel.appendChild(o); }
    if (!sel.options.length) { const o = document.createElement('option'); o.textContent = 'no solver output yet'; sel.appendChild(o); }
    sel.onchange = async () => { const [d, r] = sel.value.split('|'); await sim.selectRun(d, r); drawChart(); };
  }
  async function pollWater() {
    try { const idx = await jget('water/index.json?' + Date.now()); const had = JSON.stringify(sim.index.domains); if (JSON.stringify(idx.domains) !== had) { sim.index = idx; for (const [id, d] of Object.entries(idx.domains)) { const D = sim.addDomain(id, d); D.meta = d; if (!D.run) await sim.selectRun(id, d.runs[0].id); } runSelect(); statusText(); } } catch (e) { }
  }
  setInterval(pollWater, 45000);
  const statusText = () => {
    const parts = []; for (const [id, d] of Object.entries(sim.index.domains)) for (const r of d.runs) parts.push(`<b>${id.toUpperCase()}</b>: ${r.label} · ${r.frames} frames · flow = ${r.flow}`);
    const missing = ['bell', 'nlb', 'la'].filter(d => !sim.index.domains[d]); const L = sim.index.domains.la, lr = L && L.runs[0]; const cb = $('chipBasin'), cf = $('chipFlow'); if (lr && lr.acc) { cb.textContent = 'basin volumes = solver'; cb.classList.remove('warn'); } if (lr) { cf.textContent = 'flow = solver (LA-wide)'; cf.classList.remove('warn'); } $('simstat').innerHTML = parts.join('<br>') + (missing.length ? `<br><span class="warn">${missing.map(m => m === 'la' ? 'LA-WIDE' : m.toUpperCase()).join(', ')}: no solver output yet (placeholder: terrain only)</span>` : '');
  };
  // init water
  for (const [id, d] of Object.entries(sim.index.domains)) { await sim.selectRun(id, d.runs[0].id); }
  runSelect(); statusText();
  const r0 = run(); if (r0 && r0.peak != null) t = Math.max(0, Math.min(T_MAX, r0.peak / 4)); V.t = t;
  // initial camera: Bell / I-710 hot spot
  const bellS = vec.sumps.find(s => /Bell/.test(s.name)) || vec.sumps[0];
  rig.s.tx = rig.g.tx = bellS.xz[0] - 600; rig.s.tz = rig.g.tz = bellS.xz[1] + 300; rig.s.dist = rig.g.dist = 2600; rig.s.az = rig.g.az = 2.5; rig.s.el = rig.g.el = .5; rig.s.ty = rig.g.ty = world.h(rig.s.tx, rig.s.tz);

  // sparkline chart (sim volume + rain intensity)
  const chart = $('chart'), cctx = chart.getContext('2d'); let rainSeries = null;
  function drawChart() {
    const w = chart.width = chart.clientWidth * 2, h = chart.height = chart.clientHeight * 2; cctx.clearRect(0, 0, w, h);
    if (!rainSeries) { rainSeries = []; const c = bellS.xz; for (let k = 0; k < 105; k++) rainSeries.push(rain.at(c[0], c[1], k / 4)); }
    const rmax = Math.max(...rainSeries, 1); cctx.fillStyle = 'rgba(120,170,255,.35)'; cctx.beginPath(); cctx.moveTo(0, h); rainSeries.forEach((v, k) => cctx.lineTo(k / 104 * w, h - v / rmax * h * .9)); cctx.lineTo(w, h); cctx.fill();
    const rr = run(); if (rr && rr.vol) { const vm = Math.max(...rr.vol, 1); cctx.strokeStyle = '#4ff0ff'; cctx.lineWidth = 3; cctx.beginPath(); rr.vol.forEach((v, k) => { const x = k / (rr.vol.length - 1) * w, y = h - v / vm * h * .9; k ? cctx.lineTo(x, y) : cctx.moveTo(x, y); }); cctx.stroke(); }
  }
  drawChart(); addEventListener('resize', drawChart);
  function syncUI() { slider.value = t; $('tlabel').textContent = pst(t).text; $('play').textContent = playing ? '❚❚' : '▶'; $('cursor').style.left = (t / T_MAX * 100) + '%'; }
  syncUI();

  // ---- frame loop
  let last = performance.now(), frame = 0, stormS = 0, flash = 0, nextFlash = 3, fpsAcc = 0, fpsN = 0;
  const tgt = new THREE.Vector3(), fmt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(0) + 'k' : String(Math.round(n));
  let capAcc = 0;
  function loop(now) {
    requestAnimationFrame(loop); const dt = Math.min((now - last) / 1000, .1); last = now; frame++;
    if (playing) { t += dt * speed / 3600; if (t >= T_MAX) { t = T_MAX; playing = false; } syncUI(); } V.t = t;
    rig.update(dt); const cp = camera.position; tgt.set(rig.s.tx, rig.s.ty, rig.s.tz);
    const gy = world.h(cp.x, cp.z); const dist = cp.distanceTo(tgt);
    camera.near = Math.min(Math.max(dist * .012, 1.2), 80); camera.far = 160000; camera.updateProjectionMatrix();
    const mm = rain.at(rig.s.tx, rig.s.tz, t), s01 = Math.min(1, Math.sqrt(mm / 10)); stormS += (s01 - stormS) * Math.min(1, dt * 1.5);
    nextFlash -= dt; if (stormS > .55 && nextFlash < 0) { flash = .6 + Math.random() * .6; nextFlash = 2 + Math.random() * 9; } flash = Math.max(0, flash - dt * 3.5 * (1 + Math.random()));
    const elD = updateAtmos(t, stormS, flash * (flash > .3 ? 1 : flash * 2), now / 1000); U.uCam.value.copy(cp); V.sunEl = elD;
    sky.position.copy(cp);
    terrain.update(camera, frame); buildings.update(cp, layers.bld);
    sim.setTime(t); channels.setTime(t);
    for (let i = 0; i < basins.items.length; i++) { const a = vec.accumulators[i]; if (!a.cumEnd) a.cumEnd = Math.max(rain.cum(a.xz[0], a.xz[1], T_MAX), 1); let f = Math.pow(Math.min(1, rain.cum(a.xz[0], a.xz[1], t) / a.cumEnd), 1.15) * Math.min(.85, Math.max(.08, a.cumEnd / 170)); const av = accSeries(a.id); if (av) { const k = Math.min(Math.max(t * 4, 0), av.length - 1), k0 = Math.floor(k); f = (av[k0] + (av[Math.min(k0 + 1, av.length - 1)] - av[k0]) * (k - k0)) / a.cap_m3; } basins.setFill(i, f);
      if (frame % 10 === 0) a.item.el.querySelector('.vol').textContent = `${Math.round(f * a.cap_af).toLocaleString()} / ${a.cap_af.toLocaleString()} ac-ft · ${Math.round(f * 100)}%${accSeries(a.id) ? ' · solver' : ''}`; }
    if (frame % 15 === 0) vec.sumps.forEach(sp => { const q = sim.sample(sp.xz[0], sp.xz[1]); sp.item.el.querySelector('.dep').textContent = q ? `${q.d.toFixed(2)} m` : 'no sim'; });
    trails.update(dt, tgt, layers.flow && layers.water);
    rainfx.update(cp, gy, stormS, layers.rain);
    overlay.update(t, innerWidth, innerHeight, cp, 70000);
    if (composer) composer.render(); else renderer.render(scene, camera);
    fpsAcc += dt; fpsN++; if (fpsAcc > .5) { const fps = fpsN / fpsAcc; fpsAcc = 0; fpsN = 0; V.stats.fps = fps; $('fps').textContent = `${fps.toFixed(0)} fps · ${terrain.stats.chunks} chunks · ${fmt(terrain.stats.tris)} tris · rain ${mm.toFixed(1)} mm/h · sun ${elD.toFixed(0)}°`; $('rainnow').textContent = `${mm.toFixed(1)} mm/h`; }
    if (!V.ready && frame > 30 && terrain.R.cor.mat.uniforms.uOver.value !== terrain.R.cor.dummy) { V.ready = true; $('loading').classList.add('done'); }
  }
  requestAnimationFrame(loop);
  V.fly = k => { (flyDefs[k] || (() => { }))(); }; V.pose = p => { rig.interrupt(); Object.assign(rig.s, p); Object.assign(rig.g, p); }; V.play = (on, sp) => { playing = on; if (sp) speed = sp; syncUI(); };
  V.info = () => ({ t, layers, tiles: [...terrain.tileTex.values()].filter(v => v.tex).length, buildingTiles: buildings.tiles.size, bcount: buildings.count, water: Object.fromEntries(Object.entries(sim.doms).map(([k, D]) => [k, { loaded: D.loaded, frames: D.run && D.run.frames, cached: D.cache.size }])), stats: V.stats, chunks: terrain.stats });
}
main().catch(e => { console.error(e); V.errors.push('main: ' + (e.stack || e)); $('loadmsg').textContent = 'Failed to start: ' + e.message; });
