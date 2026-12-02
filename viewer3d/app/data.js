// Data helpers: fetch, world coordinates, CPU height sampling, rain/gauge sampling, time conversion.
export const E0 = 390000, N0 = 3755000;
export const T0_MS = Date.UTC(2026, 11, 1, 12, 0, 0);          // t=0 -> 2026-12-01 12:00 UTC (4 AM PST)
export const T_MAX = 26;                                       // hours
export const DATA = (new URLSearchParams(location.search).get('data') || 'data').replace(/[^\w-]/g, '') + '/';
export async function jget(u) { const r = await fetch(DATA + u); if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); }
export async function bget(u) { const r = await fetch(DATA + u); if (!r.ok) throw new Error(u + ' ' + r.status); return r.arrayBuffer(); }
export function pst(t) { const d = new Date(T0_MS + t * 3600e3 - 8 * 3600e3); const D = d.getUTCDate(), h = d.getUTCHours(), m = d.getUTCMinutes();
  return { text: `${d.getUTCMonth() === 11 ? 'Dec' : 'Nov'} ${D}, ${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'} PST`, hour: h + m / 60 }; }
export class Region {
  constructor(meta, buf) {
    Object.assign(this, meta); this.h = new Int16Array(buf);
    this.wx0 = meta.x0 - E0; this.wz0 = N0 - meta.y0; this.wx1 = this.wx0 + meta.nx * meta.dx; this.wz1 = this.wz0 + meta.ny * meta.dx;
  }
  contains(x, z) { return x >= this.wx0 && x < this.wx1 && z >= this.wz0 && z < this.wz1; }
  at(x, z) {   // bilinear height (m), clamped
    const fx = (x - this.wx0) / this.dx - 0.5, fz = (z - this.wz0) / this.dx - 0.5; let j = Math.floor(fx), i = Math.floor(fz); const tx = fx - j, tz = fz - i;
    const nx = this.nx, ny = this.ny, c = (a, lim) => a < 0 ? 0 : a > lim ? lim : a; const h = this.h, s = this.scale;
    const j0 = c(j, nx - 1), j1 = c(j + 1, nx - 1), i0 = c(i, ny - 1), i1 = c(i + 1, ny - 1);
    return ((h[i0 * nx + j0] * (1 - tx) + h[i0 * nx + j1] * tx) * (1 - tz) + (h[i1 * nx + j0] * (1 - tx) + h[i1 * nx + j1] * tx) * tz) * s;
  }
}
export class World {
  constructor(regions) { this.cor = regions.cor; this.la = regions.la; }
  h(x, z) { return this.cor.contains(x, z) ? this.cor.at(x, z) : this.la.at(x, z); }
}
export class Rain {
  constructor(meta, buf) { this.m = meta; this.q = new Uint8Array(buf); this.n = meta.nx * meta.ny; }
  // mm/h at world xz, time t hours (smooth between hour centres)
  at(x, z, t) {
    const E = x + E0, N = -z + N0; const lon = utmToLon(E, N), lat = utmToLat(E, N); const m = this.m;
    const fj = (lon - m.lon0) / m.dlon, fi = (lat - m.lat0) / m.dlat; if (fj < 0 || fi < 0 || fj > m.nx - 1 || fi > m.ny - 1) return 0;
    const j = Math.round(fj), i = Math.round(fi); const tt = Math.max(0, Math.min(m.hours - 1, t - 0.5)); const k = Math.floor(tt), f = tt - k, k1 = Math.min(k + 1, m.hours - 1);
    return (this.q[k * this.n + i * m.nx + j] * (1 - f) + this.q[k1 * this.n + i * m.nx + j] * f) * m.scale;
  }
  cum(x, z, t) { let s = 0; for (let k = 0; k < t - 0.5 && k < this.m.hours; k++) s += this.at(x, z, k + 0.5) * Math.min(1, t - 0.5 - k); return s; }
}
// UTM11N -> lon/lat (inverse transverse Mercator, WGS84/NAD83) – accurate to ~1 m
export function utmToLonLat(E, N) {
  const a = 6378137, f = 1 / 298.257222101, k0 = 0.9996, e2 = f * (2 - f), ep2 = e2 / (1 - e2), x = E - 500000, y = N, M = y / k0;
  const mu = M / (a * (1 - e2 / 4 - 3 * e2 * e2 / 64 - 5 * e2 ** 3 / 256)), e1 = (1 - Math.sqrt(1 - e2)) / (1 + Math.sqrt(1 - e2));
  const p = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * Math.sin(2 * mu) + (21 * e1 * e1 / 16 - 55 * e1 ** 4 / 32) * Math.sin(4 * mu) + (151 * e1 ** 3 / 96) * Math.sin(6 * mu);
  const s = Math.sin(p), c = Math.cos(p), t = Math.tan(p), C1 = ep2 * c * c, T1 = t * t, N1 = a / Math.sqrt(1 - e2 * s * s), R1 = a * (1 - e2) / (1 - e2 * s * s) ** 1.5, D = x / (N1 * k0);
  const lat = p - (N1 * t / R1) * (D * D / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * ep2) * D ** 4 / 24 + (61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * ep2 - 3 * C1 * C1) * D ** 6 / 720);
  const lon = (D - (1 + 2 * T1 + C1) * D ** 3 / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * ep2 + 24 * T1 * T1) * D ** 5 / 120) / c;
  return [(-117 * Math.PI / 180 + lon) * 180 / Math.PI, lat * 180 / Math.PI];
}
export const utmToLon = (E, N) => utmToLonLat(E, N)[0], utmToLat = (E, N) => utmToLonLat(E, N)[1];
