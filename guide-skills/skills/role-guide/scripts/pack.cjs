// The one way to hand a guide over: zips the whole guide folder, under its own name, after refusing anything a tool
// left in it (leftovers.cjs) and a page that was never built.
//   node pack.cjs <guide-dir> <out.zip>
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const { leftovers, report } = require("./leftovers.cjs");

const [dirArg, outArg] = process.argv.slice(2);
if (!dirArg || !outArg) { console.log("usage: node pack.cjs <guide-dir> <out.zip>"); process.exit(2); }
const dir = path.resolve(dirArg);
const out = path.resolve(outArg);
if (out.startsWith(dir + path.sep)) { console.log("REFUSED the zip would be written inside the guide folder"); process.exit(2); }

const found = leftovers(dir);
if (!fs.existsSync(path.join(dir, "index.html"))) found.push({ file: "index.html", why: "missing: run build.cjs" });
if (found.length) { console.log(report(found)); process.exit(1); }

const files = [];
const walk = (d) => {
  for (const e of fs.readdirSync(d, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p); else files.push(p);
  }
};
walk(dir);

// A plain zip: one deflated entry per file, then the central directory.
const top = path.basename(dir);
const local = [], central = [];
let offset = 0;
for (const f of files) {
  const name = Buffer.from(`${top}/${path.relative(dir, f).split(path.sep).join("/")}`, "utf8");
  const raw = fs.readFileSync(f);
  const data = zlib.deflateRawSync(raw);
  const crc = zlib.crc32(raw);
  const head = Buffer.alloc(30);
  head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(20, 4); head.writeUInt16LE(0x0800, 6); head.writeUInt16LE(8, 8);
  head.writeUInt32LE(crc, 14); head.writeUInt32LE(data.length, 18); head.writeUInt32LE(raw.length, 22); head.writeUInt16LE(name.length, 26);
  const cen = Buffer.alloc(46);
  cen.writeUInt32LE(0x02014b50, 0); cen.writeUInt16LE(20, 4); cen.writeUInt16LE(20, 6); cen.writeUInt16LE(0x0800, 8); cen.writeUInt16LE(8, 10);
  cen.writeUInt32LE(crc, 16); cen.writeUInt32LE(data.length, 20); cen.writeUInt32LE(raw.length, 24); cen.writeUInt16LE(name.length, 28);
  cen.writeUInt32LE(offset, 42);
  local.push(head, name, data);
  central.push(cen, name);
  offset += head.length + name.length + data.length;
}
const cenSize = central.reduce((n, b) => n + b.length, 0);
const end = Buffer.alloc(22);
end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(files.length, 8); end.writeUInt16LE(files.length, 10);
end.writeUInt32LE(cenSize, 12); end.writeUInt32LE(offset, 16);
fs.writeFileSync(out, Buffer.concat([...local, ...central, end]));
console.log(`packed ${files.length} files into ${out} (${fs.statSync(out).size} bytes)`);
