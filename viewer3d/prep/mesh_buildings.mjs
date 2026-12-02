// node: triangulate OSM building footprints (earcut) into compact per-tile binary meshes. Run in the node:22 container.
import fs from 'fs'; import earcut from 'earcut';
const DATA = '/out', CACHE = '/v/cache';
const regs = JSON.parse(fs.readFileSync(`${DATA}/regions.json`)); const r = regs.cor; const E0 = 390000, N0 = 3755000;
const TS = 1280, ox = r.x0 - E0, oz = N0 - r.y0;       // world coords of tile grid origin
const B = JSON.parse(fs.readFileSync(`${CACHE}/buildings_local.json`));
const tiles = new Map();
function hash(i) { let h = i * 2654435761 >>> 0; h ^= h >>> 15; return (h * 2246822519 >>> 0) & 255; }
let nb = 0;
B.forEach((b, bi) => {
  let [h, base, pts, house] = b; const n = pts.length / 2; if (n < 3) return;
  let cx = 0, cz = 0; for (let i = 0; i < n; i++) { cx += pts[2 * i]; cz += pts[2 * i + 1]; } cx /= n; cz /= n;
  const tx = Math.floor((cx - ox) / TS), ty = Math.floor((cz - oz) / TS); if (tx < 0 || ty < 0 || tx >= r.img.ntx || ty >= r.img.nty) return;
  // ensure consistent winding (area sign)
  let A = 0; for (let i = 0; i < n; i++) { const j = (i + 1) % n; A += pts[2 * i] * pts[2 * j + 1] - pts[2 * j] * pts[2 * i + 1]; }
  const P = []; for (let i = 0; i < n; i++) P.push([pts[2 * i], pts[2 * i + 1]]); if (A < 0) P.reverse();
  const key = tx + '_' + ty; let t = tiles.get(key); if (!t) { t = { tx, ty, v: [] }; tiles.set(key, t); }
  const y0 = base - 1.0, y1 = base + h, hs = hash(bi), kw = house ? 2 : 0;
  const push = (x, y, z, k) => t.v.push(x, y, z, k | kw, hs);
  for (let i = 0; i < n; i++) { const a = P[i], c = P[(i + 1) % n]; // wall quad
    push(a[0], y0, a[1], 0); push(c[0], y0, c[1], 0); push(c[0], y1, c[1], 0); push(a[0], y0, a[1], 0); push(c[0], y1, c[1], 0); push(a[0], y1, a[1], 0); }
  const flat = []; for (const p of P) flat.push(p[0], p[1]); const idx = earcut(flat);
  for (const i of idx) push(P[i][0], y1, P[i][1], 1);
  nb++;
});
fs.mkdirSync(`${DATA}/bld`, { recursive: true }); const index = {};
for (const [key, t] of tiles) {
  const nv = t.v.length / 5, buf = Buffer.alloc(4 + nv * 8); buf.writeUInt32LE(nv, 0);
  const wx = ox + t.tx * TS, wz = oz + t.ty * TS;
  for (let i = 0; i < nv; i++) { const o = 4 + i * 8, q = i * 5;
    buf.writeInt16LE(Math.round((t.v[q] - wx) / 0.05), o); buf.writeInt16LE(Math.round((t.v[q + 1] + 50) / 0.02), o + 2); buf.writeInt16LE(Math.round((t.v[q + 2] - wz) / 0.05), o + 4);
    buf.writeUInt8(t.v[q + 3], o + 6); buf.writeUInt8(t.v[q + 4], o + 7); }
  fs.writeFileSync(`${DATA}/bld/${key}.bin`, buf); index[key] = nv;
}
fs.writeFileSync(`${DATA}/bld/index.json`, JSON.stringify({ tile: TS, ox, oz, xs: 0.05, ys: 0.02, yoff: -50, tiles: index, count: nb, source: 'OpenStreetMap contributors (ODbL); heights from OSM tags/levels else type default (estimated)' }));
console.log('BUILDINGS_OK', nb, 'tiles', tiles.size, 'verts', [...tiles.values()].reduce((s, t) => s + t.v.length / 5, 0));
