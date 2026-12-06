// The icons' colors: each icon comes in five variants, a to e, in the release's golds (gold, tan, brown, orange, and
// mustard); here they are olive, light olive, deep olive, cherry, and amber, the site's colors. build.mjs writes them
// into dist/, and test.mjs checks them.
import { crc32, inflateSync } from 'node:zlib';

export const variants = { a: '#4d6a26', b: '#6b8a34', c: '#3a501c', d: '#b02a3a', e: '#8a5a00' };

// Recolors a palette PNG by rewriting its PLTE chunk, so the pixels are untouched. Each icon is one color on white,
// with antialiased tints between them: every palette entry is mapped by how far it sits from white compared with the
// icon's main color (the most-used entry that isn't white), so the main color becomes `hex` and the tints follow.
export function recolor(png, hex) {
  const target = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const chunks = [];
  for (let at = 8; at < png.length; ) {
    const length = png.readUInt32BE(at);
    chunks.push({ type: png.toString('latin1', at + 4, at + 8), start: at, data: png.subarray(at + 8, at + 8 + length) });
    at += 12 + length;
  }
  const header = chunks.find((c) => c.type === 'IHDR').data;
  const [width, height, depth, colorType, interlace] = [header.readUInt32BE(0), header.readUInt32BE(4), header[8], header[9], header[12]];
  if (depth !== 8 || colorType !== 3 || interlace !== 0) throw new Error('recolor: expects 8-bit, non-interlaced palette PNGs');
  const plte = chunks.find((c) => c.type === 'PLTE');
  const palette = Buffer.from(plte.data);

  // Count how often each palette entry is used: unfilter the scanlines (one byte a pixel).
  const raw = inflateSync(Buffer.concat(chunks.filter((c) => c.type === 'IDAT').map((c) => c.data)));
  const counts = new Array(palette.length / 3).fill(0);
  let previous = Buffer.alloc(width);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (width + 1)];
    const line = Buffer.from(raw.subarray(y * (width + 1) + 1, (y + 1) * (width + 1)));
    for (let x = 0; x < width; x++) {
      const left = x > 0 ? line[x - 1] : 0;
      const up = previous[x];
      const upLeft = x > 0 ? previous[x - 1] : 0;
      const p = left + up - upLeft;
      const paeth =
        Math.abs(p - left) <= Math.abs(p - up) && Math.abs(p - left) <= Math.abs(p - upLeft) ? left : Math.abs(p - up) <= Math.abs(p - upLeft) ? up : upLeft;
      line[x] = (line[x] + [0, left, up, (left + up) >> 1, paeth][filter]) & 255;
      counts[line[x]]++;
    }
    previous = line;
  }

  const average = (i) => (palette[i * 3] + palette[i * 3 + 1] + palette[i * 3 + 2]) / 3;
  const main = counts
    .map((count, i) => ({ count, i }))
    .filter(({ i }) => average(i) < 250)
    .sort((a, b) => b.count - a.count)[0].i;
  const span = 255 - average(main);
  for (let i = 0; i < palette.length / 3; i++) {
    const k = (255 - average(i)) / span;
    for (let c = 0; c < 3; c++) palette[i * 3 + c] = Math.max(0, Math.min(255, Math.round(255 - (255 - target[c]) * k)));
  }

  const out = Buffer.from(png);
  palette.copy(out, plte.start + 8);
  out.writeUInt32BE(crc32(Buffer.concat([Buffer.from('PLTE', 'latin1'), palette])) >>> 0, plte.start + 8 + palette.length);
  return out;
}
