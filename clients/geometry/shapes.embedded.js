// Generated from shapes.mjs by embed.mjs. Do not edit.
const shapes = (() => {
// Pure geometry, no bridge access. Builders return a validated mesh { V, F }.
// Axes: x right, y away from the viewer, z up. "Front" outlines are (u,v) = (x,z).
const PI = Math.PI;

// Limits of blender_create_mesh (bridge 0.1.0, commit 0dc377a).
const BUDGET = Object.freeze({ vertices: 262144, faces: 262144, corners: 1048576, faceCorners: 64, coordinate: 1e6, requestBytes: 32 * 1024 * 1024 });
const MIN_EDGE = 1e-9, MIN_AREA = 1e-12; // absolute rejection limits of the bridge

class GeometryError extends Error { constructor(message) { super(message); this.name = "GeometryError"; } }
const fail = m => { throw new GeometryError(m); };

// ---------- vectors ----------
const sub = (a, b) => a.map((v, i) => v - b[i]);
const add = (a, b) => a.map((v, i) => v + b[i]);
const mul = (a, s) => a.map(v => v * s);
const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = a => Math.hypot(...a);
const unit = a => { const l = norm(a); return l ? mul(a, 1 / l) : a; };
const dist = (a, b) => norm(sub(a, b));

// ---------- input validation ----------
function points(p, dim, min, what) {
  if (!Array.isArray(p) || p.length < min) fail(`${what}: need at least ${min} points`);
  for (const q of p) if (!Array.isArray(q) || q.length !== dim || !q.every(Number.isFinite)) fail(`${what}: every point needs ${dim} finite numbers, got ${JSON.stringify(q)}`);
  return p;
}
const extent = p => Math.hypot(...p[0].map((_, k) => Math.max(...p.map(q => q[k])) - Math.min(...p.map(q => q[k]))));
/** remove consecutive duplicates; tolerance follows the size of the shape */
function dedupe(p, closed = false) {
  const tol = Math.max(MIN_EDGE * 10, extent(p) * 1e-6);
  const o = p.filter((q, i) => !i || dist(q, p[i - 1]) > tol);
  if (closed && o.length > 2 && dist(o[0], o[o.length - 1]) <= tol) o.pop();
  return o;
}

// ---------- 2D ----------
const signedArea = p => p.reduce((s, [x, y], i) => { const [u, v] = p[(i + 1) % p.length]; return s + (x * v - u * y) / 2; }, 0);
const orient = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
function segmentsTouch(a, b, c, d, eps) {
  const s = v => Math.abs(v) <= eps ? 0 : Math.sign(v);
  const d1 = s(orient(c, d, a)), d2 = s(orient(c, d, b)), d3 = s(orient(a, b, c)), d4 = s(orient(a, b, d));
  if (d1 * d2 < 0 && d3 * d4 < 0) return true;
  const on = (p, q, r) => Math.min(p[0], q[0]) - 1e-12 <= r[0] && r[0] <= Math.max(p[0], q[0]) + 1e-12 && Math.min(p[1], q[1]) - 1e-12 <= r[1] && r[1] <= Math.max(p[1], q[1]) + 1e-12;
  return (!d1 && on(c, d, a)) || (!d2 && on(c, d, b)) || (!d3 && on(a, b, c)) || (!d4 && on(a, b, d));
}
/** throws if any two non-adjacent edges of the rings touch or cross */
function assertSimple(rings) {
  const edges = [];
  rings.forEach((r, k) => r.forEach((a, i) => edges.push({ k, i, n: r.length, a, b: r[(i + 1) % r.length] })));
  const eps = 1e-10 * extent(rings.flat()) ** 2;
  for (let i = 0; i < edges.length; i++) for (let j = i + 1; j < edges.length; j++) {
    const e = edges[i], f = edges[j];
    if (e.k === f.k && ((e.i + 1) % e.n === f.i || (f.i + 1) % f.n === e.i)) continue;
    if (segmentsTouch(e.a, e.b, f.a, f.b, eps)) fail(`outline intersects itself or a hole near ${JSON.stringify(e.a)}`);
  }
}
const inside = (ring, [x, y]) => ring.reduce((c, [a, b], i) => { const [d, e] = ring[(i + 1) % ring.length]; return (b > y) !== (e > y) && x < (d - a) * (y - b) / (e - b) + a ? !c : c; }, false);

function prepareRing(p, ccw, what) {
  const r = dedupe(points(p, 2, 3, what), true);
  if (r.length < 3) fail(`${what}: fewer than 3 distinct points`);
  const a = signedArea(r);
  if (!(Math.abs(a) > MIN_AREA)) fail(`${what}: zero area`);
  return (a > 0) === ccw ? r : [...r].reverse();
}

/** ear clipping with holes. P: all points, outer: CCW index ring, holes: CW index rings */
function triangulate(P, outer, holes) {
  let ring = [...outer];
  const eps = 1e-12 * extent(P) ** 2;
  for (const hole of [...holes].sort((a, b) => Math.max(...b.map(i => P[i][0])) - Math.max(...a.map(i => P[i][0])))) {
    const m = hole.reduce((best, i, k) => P[i][0] > P[hole[best]][0] ? k : best, 0), M = P[hole[m]];
    // nearest visible ring vertex: try by distance, take the first bridge that crosses nothing
    const edges = [...ring.map((a, i) => [a, ring[(i + 1) % ring.length]]), ...holes.flatMap(h => h.map((a, i) => [a, h[(i + 1) % h.length]]))];
    const order = ring.map((v, k) => k).sort((a, b) => dist(P[ring[a]], M) - dist(P[ring[b]], M));
    const found = order.find(k => {
      const v = ring[k];
      if (edges.some(([a, b]) => a !== v && b !== v && a !== hole[m] && b !== hole[m] && segmentsTouch(M, P[v], P[a], P[b], eps))) return false;
      // the bridge must leave v into the polygon interior
      const prev = P[ring[(k + ring.length - 1) % ring.length]], cur = P[v], next = P[ring[(k + 1) % ring.length]];
      return orient(prev, cur, next) >= 0 ? orient(cur, next, M) > 0 && orient(prev, cur, M) > 0 : orient(cur, next, M) > 0 || orient(prev, cur, M) > 0;
    });
    if (found === undefined) fail("cannot connect a hole to the outline");
    ring = [...ring.slice(0, found + 1), ...hole.slice(m), ...hole.slice(0, m + 1), ...ring.slice(found)];
  }
  const tris = [], idx = [...ring];
  const same = (a, b) => a === b || dist(P[a], P[b]) < 1e-12;
  while (idx.length > 3) {
    let done = false;
    for (let i = 0; i < idx.length && !done; i++) {
      const a = idx[(i + idx.length - 1) % idx.length], b = idx[i], c = idx[(i + 1) % idx.length];
      if (orient(P[a], P[b], P[c]) <= eps) continue;
      if (idx.some(q => !same(q, a) && !same(q, b) && !same(q, c) && orient(P[a], P[b], P[q]) >= -eps && orient(P[b], P[c], P[q]) >= -eps && orient(P[c], P[a], P[q]) >= -eps)) continue;
      tris.push([a, b, c]); idx.splice(i, 1); done = true;
    }
    if (!done) fail("triangulation failed (collinear or near-degenerate outline)");
  }
  if (idx.length === 3) tris.push([...idx]);
  const want = signedArea(outer.map(i => P[i])) + holes.reduce((s, h) => s + signedArea(h.map(i => P[i])), 0);
  const got = tris.reduce((s, [a, b, c]) => s + orient(P[a], P[b], P[c]) / 2, 0);
  if (Math.abs(got - want) > 1e-6 * Math.abs(want) || tris.some(([a, b, c]) => !(orient(P[a], P[b], P[c]) / 2 > MIN_AREA))) fail("triangulation produced degenerate or wrong area");
  return tris;
}

// ---------- mesh checks ----------
/** topology and size report; does not detect self intersection of the surface */
function diagnose({ V, F }) {
  const dir = new Map(), und = new Map(), parent = V.map((_, i) => i);
  const root = i => { while (parent[i] !== i) i = parent[i] = parent[parent[i]]; return i; };
  let volume = 0;
  for (const f of F) for (let i = 0; i < f.length; i++) {
    const a = f[i], b = f[(i + 1) % f.length], u = a < b ? `${a},${b}` : `${b},${a}`;
    und.set(u, (und.get(u) ?? 0) + 1); dir.set(`${a},${b}`, (dir.get(`${a},${b}`) ?? 0) + 1);
    parent[root(a)] = root(b);
    if (i >= 1 && i + 1 < f.length) volume += dot(V[f[0]], cross(V[f[i]], V[f[i + 1]])) / 6;
  }
  const used = new Set(F.flat());
  return {
    openEdges: [...und.values()].filter(n => n === 1).length,
    nonManifoldEdges: [...und.values()].filter(n => n > 2).length,
    inconsistentEdges: [...dir.values()].filter(n => n > 1).length,
    components: new Set([...used].map(root)).size,
    looseVertices: V.length - used.size,
    volume,
    min: [0, 1, 2].map(k => V.reduce((m, v) => Math.min(m, v[k]), Infinity)),
    max: [0, 1, 2].map(k => V.reduce((m, v) => Math.max(m, v[k]), -Infinity)),
  };
}

/**
 * Pairs of faces whose surfaces cross each other (transverse crossings only, like the bridge's
 * analyze_geometry check; touching and coplanar overlap are not found). Quads are split along one
 * diagonal, so Blender may judge a warped quad differently.
 */
function selfIntersections({ V, F }) {
  const tris = [];
  F.forEach((f, face) => { for (let i = 1; i + 1 < f.length; i++) { const p = [V[f[0]], V[f[i]], V[f[i + 1]]]; tris.push({ face, p, lo: [0, 1, 2].map(k => Math.min(p[0][k], p[1][k], p[2][k])), hi: [0, 1, 2].map(k => Math.max(p[0][k], p[1][k], p[2][k])) }); } });
  const eps = extent(V) * 1e-7;
  tris.sort((a, b) => a.lo[0] - b.lo[0]);
  const side = (t, o) => {
    const n = unit(cross(sub(o[1], o[0]), sub(o[2], o[0])));
    return { n, d: t.map(v => { const x = dot(sub(v, o[0]), n); return Math.abs(x) <= eps ? 0 : x; }) };
  };
  const interval = (t, d, line) => {
    const hits = [];
    for (let i = 0; i < 3; i++) {
      const j = (i + 1) % 3;
      if (!d[i]) hits.push(dot(t[i], line));
      if (d[i] * d[j] < 0) hits.push(dot(add(t[i], mul(sub(t[j], t[i]), d[i] / (d[i] - d[j]))), line));
    }
    return [Math.min(...hits), Math.max(...hits)];
  };
  const found = new Map();
  for (let i = 0; i < tris.length; i++) {
    const a = tris[i];
    for (let j = i + 1; j < tris.length && tris[j].lo[0] <= a.hi[0]; j++) {
      const b = tris[j];
      if (a.face === b.face || b.lo[1] > a.hi[1] || a.lo[1] > b.hi[1] || b.lo[2] > a.hi[2] || a.lo[2] > b.hi[2]) continue;
      const A = side(a.p, b.p), B = side(b.p, a.p);
      if (!(Math.min(...A.d) < 0 && Math.max(...A.d) > 0 && Math.min(...B.d) < 0 && Math.max(...B.d) > 0)) continue;
      const line = unit(cross(B.n, A.n)), [a0, a1] = interval(a.p, A.d, line), [b0, b1] = interval(b.p, B.d, line);
      if (Math.min(a1, b1) - Math.max(a0, b0) > eps) found.set([a.face, b.face].sort((x, y) => x - y).join(), [a.face, b.face]);
    }
  }
  return [...found.values()];
}

/** everything create_mesh would reject, checked before sending */
function assertMesh({ V, F }) {
  if (!V?.length || !F?.length) fail("empty mesh");
  if (V.length > BUDGET.vertices) fail(`too many vertices: ${V.length}`);
  if (F.length > BUDGET.faces) fail(`too many faces: ${F.length}`);
  for (const v of V) if (v.length !== 3 || !v.every(c => Number.isFinite(c) && Math.abs(c) <= BUDGET.coordinate)) fail(`invalid coordinate ${JSON.stringify(v)}`);
  const f32 = V.map(v => v.map(Math.fround)), seen = new Set();
  let corners = 0;
  for (const f of F) {
    corners += f.length;
    if (f.length < 3 || f.length > BUDGET.faceCorners) fail(`face with ${f.length} corners`);
    if (new Set(f).size !== f.length || !f.every(i => Number.isInteger(i) && i >= 0 && i < V.length)) fail("invalid face indices");
    const key = [...f].sort((a, b) => a - b).join();
    if (seen.has(key)) fail("duplicate face");
    seen.add(key);
    let n = [0, 0, 0];
    for (let i = 0; i < f.length; i++) {
      const a = f32[f[i]], b = f32[f[(i + 1) % f.length]];
      if (dist(a, b) <= MIN_EDGE) fail("zero-length edge");
      n = add(n, cross(a, b));
    }
    if (!(norm(n) / 2 > MIN_AREA)) fail("degenerate face");
  }
  if (corners > BUDGET.corners) fail("too many face corners");
  return { V, F };
}
const closedMesh = (V, F) => {
  assertMesh({ V, F });
  const d = diagnose({ V, F });
  if (d.openEdges || d.nonManifoldEdges || d.inconsistentEdges) fail(`builder produced a non-manifold mesh: ${JSON.stringify(d)}`);
  if (!(Math.abs(d.volume) > 0)) fail("zero volume");
  return { V, F: d.volume > 0 ? F : F.map(f => [...f].reverse()) };
};

// ---------- path and outline helpers ----------
const arc = (cx, cy, r, a0, a1, n = 32) => Array.from({ length: n + 1 }, (_, i) => { const a = a0 + (a1 - a0) * i / n; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; });
const circle = (cx, cy, r, n = 48) => arc(cx, cy, r, 0, 2 * PI * (1 - 1 / n), n - 1);
/** right half from top to bottom, both ends on u=0: full outline, exactly symmetric */
function mirrorHalf(half) {
  points(half, 2, 3, "mirrorHalf");
  if (Math.abs(half[0][0]) > 1e-9 || Math.abs(half[half.length - 1][0]) > 1e-9) fail("mirrorHalf: both ends must lie on u=0");
  return [...half, ...half.slice(1, -1).reverse().map(([u, v]) => [-u, v])];
}
const onFront = (uv, y) => uv.map(([u, v]) => [u, y, v]);
/** Catmull-Rom through points of any dimension */
function smoothPath(p, n = 8, closed = false) {
  points(p, p[0]?.length, 2, "smoothPath");
  const out = [], L = p.length, at = i => closed ? p[(i + L) % L] : p[Math.max(0, Math.min(L - 1, i))];
  for (let i = 0; i < (closed ? L : L - 1); i++) for (let k = 0; k < n; k++) {
    const t = k / n, [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    out.push(b.map((_, j) => 0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t * t * t)));
  }
  if (!closed) out.push(p[L - 1]);
  return out;
}
/** scroll ornament: radius shrinks from r0 to r1 */
const spiral = (cx, cy, r0, r1, a0, turns, n = 48) => Array.from({ length: n + 1 }, (_, i) => { const t = i / n, a = a0 + 2 * PI * turns * t, r = r0 + (r1 - r0) * t; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; });
/** art deco stepped fan crest, flat bottom at v */
function fanOutline(u, v, halfWidth, height, steps = 4) {
  const right = [[u + halfWidth, v]];
  for (let i = 0; i < steps; i++) {
    const x = halfWidth * (1 - i / steps), top = v + height * Math.sin(PI / 2 * (i + 1) / (steps + 0.3));
    right.push([u + x, top], [u + x - halfWidth / steps * 0.6, top]);
  }
  return [...right, [u, v + height], ...right.slice().reverse().map(([x, y]) => [2 * u - x, y])];
}

// ---------- cross sections [a,b]: a = towards the sweep's `up`, b = sideways ----------
const profiles = {
  circle: (r, n = r > 0.009 ? 14 : 8) => circle(0, 0, r, n),
  rect: (depth, width) => [[0, -width / 2], [depth, -width / 2], [depth, width / 2], [0, width / 2]],
  dome: (depth, width, n = 16, back = depth * 0.2) => [[-back, width / 2], ...Array.from({ length: n + 1 }, (_, i) => [depth * Math.sin(PI * i / n), width / 2 * Math.cos(PI * i / n)]), [-back, -width / 2]],
  roof: (depth, width) => [[0, -width / 2], [depth, 0], [0, width / 2]],
  ridged: (depth, width, ridges = 3, groove = 0.5) => {
    const p = [[0, -width / 2]], w = width / ridges;
    for (let i = 0; i < ridges; i++) { const b = -width / 2 + i * w; p.push([depth, b + w * 0.15], [depth, b + w * 0.7]); if (i + 1 < ridges) p.push([depth * groove, b + w * 0.95]); }
    p.push([0, width / 2]);
    return p;
  },
};

// ---------- solids ----------
/** outline (u,v) extruded from y=yFront to y=yBack, with optional holes */
function extrude(outline, yFront, yBack, { holes = [] } = {}) {
  if (!Number.isFinite(yFront) || !Number.isFinite(yBack) || !(yBack > yFront)) fail("need finite yBack > yFront");
  const rings = [prepareRing(outline, true, "outline"), ...holes.map((h, i) => prepareRing(h, false, `hole ${i}`))];
  assertSimple(rings);
  for (const h of rings.slice(1)) if (!h.every(p => inside(rings[0], p))) fail("hole lies outside the outline");
  const P = rings.flat(), index = [];
  let o = 0; for (const r of rings) { index.push(r.map((_, i) => o + i)); o += r.length; }
  const n = P.length, V = [...P.map(([u, v]) => [u, yFront, v]), ...P.map(([u, v]) => [u, yBack, v])], F = [];
  for (const [a, b, c] of triangulate(P, index[0], index.slice(1))) F.push([a, b, c], [c + n, b + n, a + n]);
  for (const r of index) r.forEach((i, k) => { const j = r[(k + 1) % r.length]; F.push([i, i + n, j + n, j]); });
  return closedMesh(V, F);
}

function stationScale(stations) {
  if (!stations) return () => [1, 1];
  if (!Array.isArray(stations) || stations.length < 2) fail("stations: need at least 2 entries");
  const s = stations.map(([t, a, b = a]) => [t, a, b]);
  s.forEach(([t, a, b], i) => {
    if (![t, a, b].every(Number.isFinite) || !(a > 0 && b > 0)) fail("stations: values must be finite, scales > 0");
    if (i && !(t > s[i - 1][0])) fail("stations: t must increase");
  });
  if (s[0][0] !== 0 || s[s.length - 1][0] !== 1) fail("stations: must start at t=0 and end at t=1");
  return t => {
    let i = 1; while (i < s.length - 1 && t > s[i][0]) i++;
    const [t0, a0, b0] = s[i - 1], [t1, a1, b1] = s[i], k = Math.max(0, Math.min(1, (t - t0) / (t1 - t0)));
    return [a0 + (a1 - a0) * k, b0 + (b1 - b0) * k];
  };
}

/**
 * Sweep a cross section along a 3D path.
 * up: fixed reference for `a` (planar ornaments). Without it the frame is transported with minimal twist.
 * stations: [[t, scale]] or [[t, depthScale, widthScale]]. miter: keep width at sharp corners.
 */
function sweep(path3, profile, { closed = false, stations, up, miter = false, allowFold = false } = {}) {
  const path = dedupe(points(path3, 3, closed ? 3 : 2, "path"), closed), N = path.length;
  if (N < (closed ? 3 : 2)) fail("path: not enough distinct points");
  let prof = prepareRing(profile, true, "profile");
  assertSimple([prof]);
  if (!closed && prof.length > BUDGET.faceCorners) fail("profile has too many points for end caps");
  if (up && !(up.length === 3 && up.every(Number.isFinite) && norm(up) > 0)) fail("up: need a non-zero vector");
  const scale = stationScale(stations);
  const len = [0];
  for (let i = 1; i < N; i++) len.push(len[i - 1] + dist(path[i], path[i - 1]));
  const total = len[N - 1] + (closed ? dist(path[0], path[N - 1]) : 0);
  const frames = [];
  let U = null;
  for (let i = 0; i < N; i++) {
    const hasPrev = closed || i > 0, hasNext = closed || i < N - 1;
    const d0 = hasPrev ? unit(sub(path[i], path[(i + N - 1) % N])) : null, d1 = hasNext ? unit(sub(path[(i + 1) % N], path[i])) : null;
    if (d0 && d1 && dot(d0, d1) < -0.98) fail("path doubles back on itself");
    const T = unit(add(d0 ?? d1, d1 ?? d0));
    const ref = up ?? U ?? (Math.abs(T[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]);
    const proj = sub(ref, mul(T, dot(ref, T)));
    if (norm(proj) < 1e-6 * norm(ref)) fail("up is parallel to the path");
    U = unit(proj);
    frames.push({ T, U, d0: d0 ?? d1, d1: d1 ?? d0 });
  }
  if (closed && !up) { // spread the closing twist evenly
    const { T, U: first } = frames[0];
    const end = unit(sub(frames[N - 1].U, mul(T, dot(frames[N - 1].U, T))));
    const twist = Math.atan2(dot(cross(end, first), T), dot(end, first));
    frames.forEach((f, i) => { const a = twist * len[i] / total; f.U = add(mul(f.U, Math.cos(a)), mul(cross(f.T, f.U), Math.sin(a))); });
  }
  const V = [], F = [], M = prof.length;
  frames.forEach(({ T, U: u, d0, d1 }, i) => {
    const W = cross(T, u), [sa, sb] = scale(len[i] / total);
    const corner = miter && dot(d0, d1) < 0.9;
    const bis = corner ? unit(sub(d1, d0)) : null, k = corner ? 1 / Math.max(0.3, dot(d0, T)) - 1 : 0;
    for (const [a, b] of prof) {
      let o = add(mul(u, a * sa), mul(W, b * sb));
      if (corner) o = add(o, mul(bis, dot(o, bis) * k));
      V.push(add(path[i], o));
    }
  });
  const rings = closed ? N : N - 1;
  for (let i = 0; i < rings; i++) {
    const next = (i + 1) % N, dir = sub(path[next], path[i]);
    for (let j = 0; j < M; j++) {
      // a point that moves backwards means the profile is wider than the bend radius
      if (!allowFold && !(dot(sub(V[next * M + j], V[i * M + j]), dir) > 0)) fail(`sweep folds over itself near ${JSON.stringify(path[i])}: bend too tight for this profile`);
      F.push([i * M + j, i * M + (j + 1) % M, next * M + (j + 1) % M, next * M + j]);
    }
  }
  if (!closed) F.push(Array.from({ length: M }, (_, j) => M - 1 - j), Array.from({ length: M }, (_, j) => (N - 1) * M + j));
  return closedMesh(V, F);
}
const tube = (path, r, opts) => sweep(path, profiles.circle(r), opts);

// An end cap is a fan around the section's centre. That only works if the centre sees every edge,
// going once around, when viewed along the section's own normal.
function checkCap(section, centre, which) {
  const spokes = section.map(p => sub(p, centre)), next = i => spokes[(i + 1) % spokes.length];
  const turns = spokes.map((a, i) => cross(a, next(i)));
  const n = unit(turns.reduce(add)), size = Math.max(...spokes.map(norm));
  let around = 0;
  for (let i = 0; i < spokes.length; i++) {
    const sin = dot(turns[i], n);
    if (!(sin > size * size * 1e-12)) fail(`loft: the ${which} section cannot be capped, its centre does not see every edge (concave outline). Use extrude for flat outlines, or caps: false.`);
    around += Math.atan2(sin, dot(spokes[i], next(i)) - dot(spokes[i], n) * dot(next(i), n));
  }
  if (Math.abs(around - 2 * PI) > 1e-6) fail(`loft: the ${which} section winds around its centre more than once, it cannot be capped`);
}

/** connect equally long 3D cross sections; caps need sections that are convex or star-shaped around their centre */
function loft(sections, { caps = true } = {}) {
  if (!Array.isArray(sections) || sections.length < 2) fail("loft: need at least 2 sections");
  const M = sections[0].length;
  sections.forEach(s => { points(s, 3, 3, "loft section"); if (s.length !== M) fail("loft: sections need equal point counts"); });
  const V = sections.flat(), F = [];
  for (let i = 0; i + 1 < sections.length; i++) for (let j = 0; j < M; j++) F.push([i * M + j, i * M + (j + 1) % M, (i + 1) * M + (j + 1) % M, (i + 1) * M + j]);
  if (!caps) return assertMesh({ V, F });
  for (const [s, base, flip] of [[sections[0], 0, true], [sections[sections.length - 1], (sections.length - 1) * M, false]]) {
    const c = V.length, centre = mul(s.reduce(add), 1 / M); V.push(centre);
    checkCap(s, centre, flip ? "first" : "last");
    for (let j = 0; j < M; j++) { const f = [c, base + j, base + (j + 1) % M]; F.push(flip ? f.reverse() : f); }
  }
  return closedMesh(V, F);
}

/** revolve [[r, z]] around local Z, r > 0. flutes: { amplitude, cycles }, needs segments >= 8*cycles */
function lathe(profile, { segments = 72, flutes } = {}) {
  const prof = dedupe(points(profile, 2, 2, "lathe"));
  if (prof.length < 2 || prof.some(([r]) => !(r > 0))) fail("lathe: need 2 distinct points with radius > 0");
  if (!Number.isInteger(segments) || segments < 8 || segments > 1024) fail("lathe: segments must be 8..1024");
  if (flutes && !(Number.isInteger(flutes.cycles) && flutes.cycles >= 1 && flutes.amplitude >= 0 && flutes.amplitude < 1)) fail("lathe: invalid flutes");
  if (flutes && segments < flutes.cycles * 8) fail(`lathe: ${flutes.cycles} flutes need at least ${flutes.cycles * 8} segments`);
  const V = [], F = [], M = segments, N = prof.length;
  for (const [r, z] of prof) for (let j = 0; j < M; j++) {
    const a = 2 * PI * j / M, q = r * (1 + (flutes ? flutes.amplitude * Math.cos(flutes.cycles * a) : 0));
    V.push([q * Math.cos(a), q * Math.sin(a), z]);
  }
  for (let i = 0; i < N - 1; i++) for (let j = 0; j < M; j++) F.push([i * M + j, i * M + (j + 1) % M, (i + 1) * M + (j + 1) % M, (i + 1) * M + j]);
  const lo = V.length; V.push([0, 0, prof[0][1]]);
  const hi = V.length; V.push([0, 0, prof[N - 1][1]]);
  for (let j = 0; j < M; j++) F.push([lo, (j + 1) % M, j], [hi, (N - 1) * M + j, (N - 1) * M + (j + 1) % M]);
  return closedMesh(V, F);
}

/** many separate axis-aligned boxes [x0,x1,y0,y1,z0,z1] as one mesh */
function boxes(list) {
  const V = [], F = [];
  for (const b of list) {
    const [x0, x1, y0, y1, z0, z1] = b;
    if (b.length !== 6 || !b.every(Number.isFinite) || !(x1 > x0 && y1 > y0 && z1 > z0)) fail(`box: invalid ${JSON.stringify(b)}`);
    const o = V.length;
    V.push([x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]);
    for (const f of [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]) F.push(f.map(i => i + o));
  }
  return assertMesh({ V, F });
}

/** mirrored copy across axis=0, face orientation kept outward */
function mirror({ V, F }, axis = 0) {
  return { V: V.map(v => v.map((c, k) => k === axis ? (c ? -c : 0) : c)), F: F.map(f => [...f].reverse()) };
}
/** several meshes as one object (separate shells) */
function merge(...meshes) {
  const V = [], F = [];
  for (const m of meshes) { const o = V.length; V.push(...m.V); F.push(...m.F.map(f => f.map(i => i + o))); }
  return assertMesh({ V, F });
}

return { PI, BUDGET, GeometryError, dedupe, signedArea, diagnose, selfIntersections, assertMesh, arc, circle, mirrorHalf, onFront, smoothPath, spiral, fanOutline, profiles, extrude, sweep, tube, loft, lathe, boxes, mirror, merge };
})();
