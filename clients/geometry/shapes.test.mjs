// Offline tests of the geometry library: analytic references and refusal of bad input.
// Run: node --test shapes.test.mjs     Nothing here talks to Blender.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as s from "./shapes.mjs";
import { embedded } from "./embed.mjs";

const PI = Math.PI;
const near = (a, b, rel = 1e-9) => assert.ok(Math.abs(a - b) <= rel * Math.max(1e-12, Math.abs(b)), `${a} != ${b}`);
const sound = (m, components = 1) => {
  s.assertMesh(m);
  const d = s.diagnose(m);
  assert.deepEqual([d.openEdges, d.nonManifoldEdges, d.inconsistentEdges, d.looseVertices], [0, 0, 0, 0]);
  assert.equal(d.components, components);
  assert.ok(d.volume > 0, "volume " + d.volume);
  return d;
};
const refuses = (fn, pattern) => assert.throws(fn, e => e.name === "GeometryError" && pattern.test(e.message));
const square = (u, v, a) => [[u, v], [u + a, v], [u + a, v + a], [u, v + a]];

test("box: volume and bounding box", () => {
  const d = sound(s.extrude(square(0, 0, 2), -1, 2));
  near(d.volume, 12);
  assert.deepEqual([d.min, d.max], [[0, -1, 0], [2, 2, 2]]);
});
test("clockwise input gives the same solid", () => near(sound(s.extrude(square(0, 0, 1).reverse(), 0, 1)).volume, 1));
test("concave outline", () => near(sound(s.extrude([[0, 0], [1, 0], [1, 1], [0.6, 1], [0.6, 0.4], [0.4, 0.4], [0.4, 1], [0, 1]], 0, 1)).volume, 1 - 0.2 * 0.6));
test("collinear outline points", () => near(sound(s.extrude([[0, 0], [0.5, 0], [1, 0], [1, 0.5], [1, 1], [0, 1]], 0, 1)).volume, 1));
test("one and several holes", () => {
  near(sound(s.extrude(square(0, 0, 4), 0, 1, { holes: [square(1, 1, 2)] })).volume, 12);
  near(sound(s.extrude(square(0, 0, 10), 0, 1, { holes: [square(1, 1, 2), square(5, 1, 2), square(1, 5, 2), square(5, 5, 3)] })).volume, 100 - 4 * 3 - 9);
  const n = 32, ring = r => (n * r * r * Math.sin(2 * PI / n)) / 2;
  near(sound(s.extrude(s.circle(0, 0, 1, n), 0, 1, { holes: [s.circle(0, 0, 0.5, n)] })).volume, ring(1) - ring(0.5));
});
test("tube: polygonal cylinder", () => near(sound(s.tube([[0, 0, 0], [1, 0, 0]], 0.1)).volume, (14 * 0.01 * Math.sin(2 * PI / 14)) / 2));
test("closed sweep follows Pappus", () => {
  const n = 96, R = 1, r = 0.1, area = (14 * r * r * Math.sin(2 * PI / 14)) / 2;
  near(sound(s.sweep(s.onFront(s.circle(0, 0, R, n), 0), s.profiles.circle(r), { closed: true })).volume, area * 2 * PI * R, 0.002);
});
test("lathe: cylinder, cone frustum, flutes", () => {
  const n = 72, k = (n * Math.sin(2 * PI / n)) / 2;
  near(sound(s.lathe([[1, 0], [1, 2]])).volume, k * 2);
  near(sound(s.lathe([[1, 0], [0.5, 3]])).volume, k * 3 * (1 + 0.5 + 0.25) / 3);
  near(sound(s.lathe([[1, 2], [1, 0]])).volume, k * 2); // top-down input is flipped outward
  sound(s.lathe([[0.1, 0], [0.1, 0.3]], { segments: 176, flutes: { amplitude: 0.05, cycles: 22 } }));
});
test("loft", () => near(sound(s.loft([s.circle(0, 0, 1, 4).map(([x, y]) => [x, y, 0]), s.circle(0, 0, 1, 4).map(([x, y]) => [x, y, 1])])).volume, 2));
test("profiles and ornaments are valid sections", () => {
  for (const p of [s.profiles.dome(0.05, 0.1), s.profiles.roof(0.02, 0.05), s.profiles.ridged(0.01, 0.06, 3), s.profiles.rect(0.01, 0.03)])
    sound(s.sweep([[0, 0, 0], [0, 0, 0.5]], p, { up: [0, -1, 0] }));
  sound(s.extrude(s.fanOutline(0, 0, 0.1, 0.1, 4), 0, 0.02));
  sound(s.tube(s.smoothPath(s.onFront(s.spiral(0, 0, 0.2, 0.08, 0, 1.2), 0), 2), 0.008));
});
test("variable width and depth along a path", () => {
  const d = sound(s.sweep([[0, 0, 0], [0, 0, 0.5], [0, 0, 1]], s.profiles.rect(1, 1), { up: [0, -1, 0], stations: [[0, 1, 1], [1, 0.5, 0.25]] }));
  near(d.max[0] - d.min[0], 1); near(d.min[1], -1);
});
test("spatial sweep has no twist jumps", () => {
  const path = Array.from({ length: 121 }, (_, i) => { const a = i / 120 * 4 * PI; return [Math.cos(a), Math.sin(a), a / (2 * PI)]; });
  const m = s.sweep(path, [[-0.05, -0.02], [0.05, -0.02], [0.05, 0.02], [-0.05, 0.02]]);
  sound(m);
  for (let i = 1; i < path.length; i++) for (let j = 0; j < 4; j++) assert.ok(Math.hypot(...m.V[i * 4 + j].map((v, k) => v - m.V[(i - 1) * 4 + j][k])) < 0.2);
});
test("mitered corner keeps its width", () => {
  const d = sound(s.sweep([[1, 0, 0], [0, 0, 0], [0, 0, 1]], s.profiles.rect(0.1, 0.2), { up: [0, -1, 0], miter: true }));
  near(d.min[0], -0.1); near(d.min[2], -0.1);
});
test("mirror: exact symmetry and outward faces", () => {
  const a = s.tube([[0.2, 0, 0], [0.5, 0.1, 0.3]], 0.02), b = s.mirror(a);
  near(sound(b).volume, sound(a).volume);
  b.V.forEach((v, i) => assert.deepEqual([v[0], v[1], v[2]], [-a.V[i][0], a.V[i][1], a.V[i][2]]));
  const half = [[0, 1], [0.4, 0.8], [0.5, 0.3], [0, 0]], full = s.mirrorHalf(half);
  for (const [u, v] of full) assert.ok(full.some(([x, y]) => x === -u && y === v || (u === 0 && x === 0 && y === v)));
});
test("self intersection check: positive and negative", () => {
  assert.ok(s.selfIntersections(s.merge(s.extrude(square(0, 0, 1), 0, 1), s.extrude(square(0.5, 0.3, 1), 0.4, 1.4))).length > 0);
  // two branches of one path crossing each other pass the local fold check
  const loop = s.tube(s.smoothPath(s.onFront([[0, 0], [0.4, 0.3], [0.2, 0.5], [0, 0.3], [0.4, 0]], 0), 12), 0.02);
  assert.ok(s.selfIntersections(loop).length > 0);
  const clean = [s.boxes([[0, 1, 0, 1, 0, 1]]), s.tube(s.smoothPath([[0, 0, 0], [0.15, 0, 0.25], [-0.1, 0.1, 0.5]], 16), 0.03, { stations: [[0, 0.5], [0.5, 1], [1, 0.3]] }),
    s.extrude(square(0, 0, 4), 0, 1, { holes: [square(1, 1, 2)] })];
  for (const m of clean) assert.equal(s.selfIntersections(m).length, 0);
});
test("separate components and merge", () => {
  sound(s.boxes([[0, 1, 0, 1, 0, 1], [2, 3, 0, 1, 0, 1]]), 2);
  sound(s.merge(s.extrude(square(0, 0, 1), 0, 1), s.extrude(square(3, 0, 1), 0, 1)), 2);
});
test("loft caps: concave or double wound sections are refused, star shaped ones are not", () => {
  const at = (outline, z) => outline.map(([x, y]) => [x, y, z]);
  const u = [[0, 0], [3, 0], [3, 3], [2, 3], [2, 1], [1, 1], [1, 3], [0, 3]];
  const star = Array.from({ length: 10 }, (_, i) => { const a = Math.PI * i / 5, r = i % 2 ? 0.4 : 1; return [r * Math.cos(a), r * Math.sin(a)]; });
  const twice = Array.from({ length: 10 }, (_, i) => { const a = Math.PI * 2 * i / 5, r = i < 5 ? 1 : 0.6; return [r * Math.cos(a), r * Math.sin(a)]; });
  const other = Array.from({ length: 8 }, (_, i) => [Math.cos(Math.PI * i / 4), Math.sin(Math.PI * i / 4)]);
  for (const size of [1, 0.001]) {
    const scaled = o => o.map(([x, y]) => [x * size, y * size]);
    for (const bad of [u, [...u].reverse()]) assert.throws(() => s.loft([at(scaled(bad), 0), at(scaled(bad), size)]), /first section cannot be capped/);
    assert.throws(() => s.loft([at(scaled(other), 0), at(scaled(u), size)]), /last section cannot be capped/);
    assert.throws(() => s.loft([at(scaled(twice), 0), at(scaled(twice), size)]), /more than once/);
    for (const good of [star, [...star].reverse()]) assert.equal(s.selfIntersections(s.loft([at(scaled(good), 0), at(scaled(good), size)])).length, 0);
    assert.ok(s.loft([at(scaled(u), 0), at(scaled(u), size)], { caps: false }).F.length);
    // curved (non planar) sections stay allowed
    const wavy = star.map(([x, y], i) => [x * size, y * size, (i % 2) * 0.1 * size]);
    assert.ok(s.loft([wavy, wavy.map(([x, y, z]) => [x, y, z + size])]).F.length);
  }
});
test("deterministic", () => {
  const make = () => s.sweep(s.smoothPath([[0, 0, 0], [0.2, 0.1, 0.3], [0, 0.2, 0.6]], 12), s.profiles.dome(0.02, 0.04));
  assert.deepEqual(make(), make());
});
test("small and large scale", () => { for (const k of [1e-3, 1, 1e3]) near(sound(s.extrude(square(0, 0, k), 0, k)).volume, k ** 3, 1e-6); });

test("refuses bad input", () => {
  refuses(() => s.extrude([[0, 0], [1, NaN], [1, 1]], 0, 1), /finite/);
  refuses(() => s.tube([[0, 0, 0], [Infinity, 0, 0]], 0.1), /finite/);
  refuses(() => s.extrude([[0, 0], [1, 1], [1, 0], [0, 1]], 0, 1), /intersects|zero area/);
  refuses(() => s.extrude([[0, 0], [2, 0], [2, 2], [0.5, 2], [1.5, -1]], 0, 1), /intersects/);
  refuses(() => s.extrude([[0, 0], [1, 0], [2, 0]], 0, 1), /zero area/);
  refuses(() => s.extrude(square(0, 0, 1), 1, 1), /yBack/);
  refuses(() => s.extrude(square(0, 0, 1), 0, 1, { holes: [square(2, 2, 0.5)] }), /outside/);
  refuses(() => s.extrude(square(0, 0, 1), 0, 1, { holes: [square(0.5, 0.5, 1)] }), /intersects/);
  refuses(() => s.tube([[0, 0, 0], [0, 0, 0]], 0.1), /distinct/);
  refuses(() => s.tube([[0, 0, 0], [1, 0, 0], [0, 0, 0]], 0.1), /doubles back/);
  refuses(() => s.tube(s.smoothPath([[0, 0, 0], [0.03, 0, 0.05], [0.06, 0, 0]], 12), 0.08), /folds over/);
  refuses(() => s.sweep([[0, 0, 0], [0, 0, 1]], s.profiles.rect(0.1, 0.1), { up: [0, 0, 1] }), /parallel/);
  for (const bad of [[[0, 1]], [[0, 1], [0.5, 1]], [[0, 1], [1, 0]], [[0, 1], [0.6, 1], [0.6, 1], [1, 1]]])
    refuses(() => s.tube([[0, 0, 0], [0, 0, 1]], 0.1, { stations: bad }), /stations/);
  refuses(() => s.lathe([[0, 0], [1, 1]]), /radius/);
  refuses(() => s.lathe([[1, 0], [1, 1]], { segments: 144, flutes: { amplitude: 0.02, cycles: 24 } }), /segments/);
  refuses(() => s.boxes([[0, 0, 0, 1, 0, 1]]), /invalid/);
  refuses(() => s.tube([[0, 0, 0], [1, 0, 0]], 1e-7), /zero area|zero-length|degenerate|distinct/);
});
test("assertMesh refuses what the bridge would refuse", () => {
  const V = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [2, 0, 0]];
  refuses(() => s.assertMesh({ V, F: [[0, 1, 3]] }), /degenerate/);
  refuses(() => s.assertMesh({ V, F: [[0, 1, 9]] }), /indices/);
  refuses(() => s.assertMesh({ V, F: [[0, 1, 1]] }), /indices/);
  refuses(() => s.assertMesh({ V, F: [[0, 1, 2], [2, 1, 0]] }), /duplicate/);
  refuses(() => s.assertMesh({ V: [[0, 0, 0], [1, 0, 0], [0, 2e6, 0]], F: [[0, 1, 2]] }), /coordinate/);
  refuses(() => s.assertMesh({ V: Array.from({ length: 65 }, (_, i) => [Math.cos(i / 10), Math.sin(i / 10), 0]), F: [Array.from({ length: 65 }, (_, i) => i)] }), /corners/);
});
test("diagnose finds open, non-manifold and flipped geometry", () => {
  const cube = s.boxes([[0, 1, 0, 1, 0, 1]]);
  assert.equal(s.diagnose({ V: cube.V, F: cube.F.slice(1) }).openEdges, 4);
  assert.equal(s.diagnose({ V: cube.V, F: [[...cube.F[0]].reverse(), ...cube.F.slice(1)] }).inconsistentEdges, 4);
  assert.equal(s.diagnose({ V: [...cube.V, [2, 2, 2]], F: [...cube.F, [0, 1, 8]] }).nonManifoldEdges, 1);
});

test("embedded form runs without a module system and matches the library", () => {
  const code = embedded();
  assert.equal(readFileSync(new URL("shapes.embedded.js", import.meta.url), "utf8"), code, "run: node embed.mjs");
  const lib = new Function(code + "return shapes;")();
  const make = k => k.sweep(k.onFront(k.circle(0, 0, 0.3, 24), 0), k.profiles.roof(0.02, 0.04), { closed: true, up: [0, -1, 0] });
  assert.deepEqual(make(lib), make(s));
  assert.deepEqual(Object.keys(lib).sort(), Object.keys(s).sort());
});
