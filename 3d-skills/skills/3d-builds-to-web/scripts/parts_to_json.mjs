#!/usr/bin/env node
// Shrink a folder of binary STL parts into one small JSON file for a web page.
//
//   node parts_to_json.mjs PARTS_DIR OUT.json [--skip NAME,NAME] [--error MM]
//   node parts_to_json.mjs --self-test
//
// Run it from a folder where meshoptimizer is installed:
//   npm i --ignore-scripts meshoptimizer@0.22.0
//
// OUT.json is {NAME: {p, i}}: p is base64 Int16 x,y,z in 1/50 mm, in the STL's own
// axes; i is base64 Uint16 triangle indices. --error is the most a surface may move,
// in mm (default 0.12).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const SCALE = 50; // steps per mm: 0.02 mm each, up to 655 mm from the origin

async function simplifier() {
  let file;
  try {
    file = createRequire(path.join(process.cwd(), 'x.js')).resolve('meshoptimizer');
  } catch {
    throw new Error('meshoptimizer is not installed here. Run: npm i --ignore-scripts meshoptimizer@0.22.0');
  }
  const { MeshoptSimplifier } = await import(pathToFileURL(file));
  await MeshoptSimplifier.ready;
  return MeshoptSimplifier;
}

// Read a binary STL, joining corners that land on the same 0.02 mm step.
function readStl(file) {
  const b = fs.readFileSync(file);
  const n = b.length >= 84 ? b.readUInt32LE(80) : -1;
  if (b.length !== 84 + n * 50) throw new Error(`${file} is not a binary STL`);
  const seen = new Map(), pos = [], idx = [];
  for (let t = 0; t < n; t++) {
    const tri = [];
    for (let v = 0; v < 3; v++) {
      const at = 84 + t * 50 + 12 + v * 12;
      const c = [0, 4, 8].map((k) => Math.round(b.readFloatLE(at + k) * SCALE));
      const key = c.join();
      let i = seen.get(key);
      if (i === undefined) { i = pos.length / 3; seen.set(key, i); pos.push(...c); }
      tri.push(i);
    }
    if (tri[0] !== tri[1] && tri[1] !== tri[2] && tri[0] !== tri[2]) idx.push(...tri);
  }
  return { n, pos, idx };
}

function shrink(S, { pos, idx }, mm) {
  const [kept, err] = S.simplify(new Uint32Array(idx), new Float32Array(pos), 3, 0, mm * SCALE, ['ErrorAbsolute']);
  const map = new Map(), p = [], i = [];
  for (const k of kept) {
    if (!map.has(k)) { map.set(k, map.size); p.push(pos[k * 3], pos[k * 3 + 1], pos[k * 3 + 2]); }
    i.push(map.get(k));
  }
  if (!i.length) throw new Error('nothing is left of it: lower --error');
  if (map.size > 65535) throw new Error(`${map.size} corners, over the 65,535 limit: raise --error or redraw it in Three.js`);
  if (p.some((v) => Math.abs(v) > 32767)) throw new Error(`it reaches more than ${Math.floor(32767 / SCALE)} mm from the origin`);
  return { p, i, err: err / SCALE };
}

const b64 = (a) => Buffer.from(a.buffer).toString('base64');

function box(p) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  p.forEach((v, k) => { lo[k % 3] = Math.min(lo[k % 3], v / SCALE); hi[k % 3] = Math.max(hi[k % 3], v / SCALE); });
  return { lo, hi };
}

async function convert(dir, out, skip, mm, S) {
  const names = fs.readdirSync(dir).filter((f) => f.endsWith('.stl')).map((f) => f.slice(0, -4)).sort();
  for (const s of skip) if (!names.includes(s)) throw new Error(`--skip ${s}: no such part in ${dir}`);
  const todo = names.filter((n) => !skip.includes(n));
  if (!todo.length) throw new Error(`no .stl files to convert in ${dir}`);
  const data = {};
  let total = 0;
  for (const name of todo) {
    let raw, r;
    try { raw = readStl(path.join(dir, `${name}.stl`)); r = shrink(S, raw, mm); } catch (e) { throw new Error(`${name}: ${e.message}`); }
    data[name] = { p: b64(new Int16Array(r.p)), i: b64(new Uint16Array(r.i)) };
    total += r.i.length / 3;
    const { lo, hi } = box(r.p), f = (a) => a.map((v) => v.toFixed(1)).join(', ');
    console.log(`${name}: ${raw.n} -> ${r.i.length / 3} triangles, error ${r.err.toFixed(3)} mm, box ${f(lo)} to ${f(hi)}`);
  }
  fs.writeFileSync(out, JSON.stringify(data));
  console.log(`${todo.length} parts, ${total} triangles, ${Math.round(fs.statSync(out).size / 1000)} KB${skip.length ? `; skipped ${skip.join(', ')}` : ''}`);
  return data;
}

// A cube cut into a fine grid must come back as a cube, with far fewer triangles. Without meshoptimizer
// (as in the pre-commit hook) a stand-in keeps every triangle, so all but the shrinking is still tested.
async function selfTest() {
  let S, real = true;
  try { S = await simplifier(); } catch { real = false; S = { simplify: (idx) => [idx, 0] }; }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'parts-'));
  try {
    const N = 10, L = 20, tris = [];
    for (let a = 0; a < 3; a++) for (const side of [0, L]) for (let u = 0; u < N; u++) for (let v = 0; v < N; v++) {
      const at = (du, dv) => { const c = [0, 0, 0]; c[a] = side; c[(a + 1) % 3] = (u + du) * L / N; c[(a + 2) % 3] = (v + dv) * L / N; return c; };
      const q = [at(0, 0), at(1, 0), at(1, 1), at(0, 1)];
      if (!side) q.reverse();
      tris.push([q[0], q[1], q[2]], [q[0], q[2], q[3]]);
    }
    const b = Buffer.alloc(84 + tris.length * 50);
    b.writeUInt32LE(tris.length, 80);
    tris.forEach((t, k) => t.flat().forEach((x, j) => b.writeFloatLE(x, 84 + k * 50 + 12 + j * 4)));
    fs.writeFileSync(path.join(dir, 'cube.stl'), b);
    fs.writeFileSync(path.join(dir, 'bad.stl'), 'solid text');
    const ok = (c, what) => { if (!c) throw new Error(`self-test failed: ${what}`); };
    let refused = '';
    await convert(dir, path.join(dir, 'o.json'), [], 0.12, S).catch((e) => { refused = e.message; });
    ok(/bad: .*not a binary STL/.test(refused), 'a text STL is refused by name');
    await convert(dir, path.join(dir, 'o.json'), ['bad'], 0.12, S);
    const cube = JSON.parse(fs.readFileSync(path.join(dir, 'o.json'))).cube;
    const bytes = (s) => { const u = Uint8Array.from(Buffer.from(s, 'base64')); return u.buffer; };
    const p = new Int16Array(bytes(cube.p)), i = new Uint16Array(bytes(cube.i)), { lo, hi } = box([...p]);
    ok(lo.every((v) => v === 0) && hi.every((v) => v === L), 'the box is kept');
    if (real) ok(i.length / 3 >= 12 && i.length / 3 < tris.length / 4, 'the triangles are cut');
    else ok(i.length / 3 === tris.length, 'every triangle is kept');
    ok(Math.max(...i) < p.length / 3, 'every index has a corner');
    console.log(real ? 'self-test passed' : 'self-test passed, without the shrinking: meshoptimizer is not installed here');
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}

const USAGE = 'usage: parts_to_json.mjs PARTS_DIR OUT.json [--skip NAME,NAME] [--error MM] | --self-test';
try {
  const args = process.argv.slice(2);
  if (args[0] === '--self-test') await selfTest();
  else {
    const rest = [];
    let skip = [], mm = 0.12;
    while (args.length) {
      const a = args.shift();
      if (a === '--skip') skip = (args.shift() || '').split(',').filter(Boolean);
      else if (a === '--error') mm = Number(args.shift());
      else if (a.startsWith('--')) throw new Error(USAGE);
      else rest.push(a);
    }
    if (rest.length !== 2 || !(mm > 0)) throw new Error(USAGE);
    await convert(rest[0], rest[1], skip, mm, await simplifier());
  }
} catch (e) { console.error(e.message); process.exit(1); }
