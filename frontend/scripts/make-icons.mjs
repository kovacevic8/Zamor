// Generates the PWA icons (public/icons/icon-192.png, icon-512.png) and the Apple touch icon
// (src/app/apple-icon.png, a Next.js file convention) without any image dependency.
// Each icon is a solid brand-green square with a lighter centered disc, written as an
// 8-bit RGB PNG by hand (PNG signature + IHDR + zlib-deflated IDAT + IEND).
// Run with `npm run make:icons`; the output is committed, so this only needs re-running
// when the brand colours change.
import { deflateSync } from "node:zlib";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const BRAND = [0x1f, 0x6f, 0x5a]; // --primary (light theme)
const DISC = [0xd9, 0xf2, 0xe8]; // pale mint, high contrast on the brand green

const CRC_TABLE = new Int32Array(256).map((_, n) => {
  let c = n;
  for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c;
});

function crc32(bytes) {
  let crc = -1;
  for (const b of bytes) crc = CRC_TABLE[(crc ^ b) & 0xff] ^ (crc >>> 8);
  return (crc ^ -1) >>> 0;
}

function chunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const typeAndData = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(typeAndData));
  return Buffer.concat([len, typeAndData, crc]);
}

function png(size, pixelAt) {
  const raw = Buffer.alloc((size * 3 + 1) * size);
  for (let y = 0; y < size; y += 1) {
    const row = y * (size * 3 + 1);
    raw[row] = 0; // filter type: none
    for (let x = 0; x < size; x += 1) {
      const [r, g, b] = pixelAt(x, y);
      const i = row + 1 + x * 3;
      raw[i] = r;
      raw[i + 1] = g;
      raw[i + 2] = b;
    }
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 2; // colour type: RGB
  ihdr[10] = 0;
  ihdr[11] = 0;
  ihdr[12] = 0;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", ihdr),
    chunk("IDAT", deflateSync(raw, { level: 9 })),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

function icon(size) {
  const c = (size - 1) / 2;
  const r = size * 0.28;
  return png(size, (x, y) => {
    const d = Math.hypot(x - c, y - c);
    // 1px anti-aliased edge so the disc does not look jagged at 192px.
    const t = Math.min(1, Math.max(0, r - d + 0.5));
    return BRAND.map((v, i) => Math.round(v + (DISC[i] - v) * t));
  });
}

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const targets = [
  { size: 192, file: join(root, "public", "icons", "icon-192.png") },
  { size: 512, file: join(root, "public", "icons", "icon-512.png") },
  { size: 180, file: join(root, "src", "app", "apple-icon.png") },
];
for (const { size, file } of targets) {
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, icon(size));
  console.log(`wrote ${file}`);
}
