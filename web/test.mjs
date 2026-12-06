// Checks the build without a browser (smoke.mjs plays it in one):
//
//   node build.mjs && node test.mjs
//
// - release/ is what's used of the release, exactly as released: every file matches release/SHA256SUMS, and nothing
//   is unlisted
// - the Python the page runs is in dist/, unchanged: web.py and everything it imports; and so is Pyodide
// - every picture the game asks for is in dist/
// - every local link, script, stylesheet, and image the pages name is in dist/
// - each page carries the same site header, between the markers jistevenson.com's npm run sync-header writes
// - each page's CSP is the one in _headers (less frame-ancestors, which a meta tag can't set), with no 'unsafe-'
// - each icon is the release's, recolored by recolor.mjs, with its variant's color exactly
// - the fonts and favicon.ico are in dist/
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { crc32 } from 'node:zlib';
import { recolor, variants } from './recolor.mjs';

const web = new URL('./', import.meta.url).pathname;
const game = new URL('../scents/', import.meta.url).pathname;
const release = `${web}release/`;
const src = `${web}src/`;
const dist = `${web}dist/`;
assert.ok(existsSync(dist), 'dist/ is missing: run node build.mjs first');

let passed = 0;
const check = (name, run) => {
  try {
    run();
    passed++;
  } catch (error) {
    console.error(`test: ${name}\n  ${error.message}`);
    process.exitCode = 1;
  }
};
const read = (path) => readFileSync(path, 'utf8');
const sha256 = (path) => createHash('sha256').update(readFileSync(path)).digest('hex');
const walk = (dir) => readdirSync(dir).flatMap((name) => (statSync(join(dir, name)).isDirectory() ? walk(join(dir, name)) : [join(dir, name)]));

check('release/ matches SHA256SUMS', () => {
  const listed = new Map(
    read(`${release}SHA256SUMS`)
      .trim()
      .split('\n')
      .map((line) => [line.slice(66), line.slice(0, 64)]),
  );
  for (const [file, hash] of listed) assert.equal(sha256(join(release, file)), hash, `${file} differs from the release`);
  const unlisted = walk(release)
    .map((path) => relative(release, path))
    .filter((file) => file !== 'SHA256SUMS' && !listed.has(file));
  assert.deepEqual(unlisted, [], 'files in release/ that SHA256SUMS doesn\'t list');
});

check('dist/ has the Python the page runs, unchanged: web.py and everything it imports', () => {
  const listed = JSON.parse(read(`${dist}scents/files.json`));
  const needed = new Set(['__init__.py', 'data/corpus.json']);
  for (const queue = ['web.py']; queue.length; ) {
    const name = queue.pop();
    if (needed.has(name)) continue;
    needed.add(name);
    for (const [, module] of read(`${game}${name}`).matchAll(/^from \.(\w+) import/gm)) queue.push(`${module}.py`);
  }
  assert.deepEqual([...listed].sort(), [...needed].sort(), 'scents/files.json, which build.mjs writes');
  for (const name of listed) assert.equal(sha256(`${dist}scents/${name}`), sha256(`${game}${name}`), `${name} differs`);
});

check('dist/ has Pyodide, unchanged, at the version package.json pins, and boot.js loads it', () => {
  const pyodide = `${web}node_modules/pyodide/`;
  assert.equal(JSON.parse(read(`${pyodide}package.json`)).version, JSON.parse(read(`${web}package.json`)).devDependencies.pyodide);
  const files = readdirSync(`${dist}pyodide`).sort();
  assert.deepEqual(files, ['pyodide-lock.json', 'pyodide.asm.js', 'pyodide.asm.wasm', 'pyodide.mjs', 'python_stdlib.zip']);
  for (const name of files) assert.equal(sha256(`${dist}pyodide/${name}`), sha256(`${pyodide}${name}`), `${name} differs`);
  assert.match(read(`${src}boot.js`), /from '\.\/pyodide\/pyodide\.mjs'/);
});

check('dist/ has every picture the game asks for', () => {
  const named = (text) => text.match(/[\w-]+\.(?:png|jpg)(?=")/g) ?? [];
  // The 80 icons, the cover, the two modes' pictures, and modalbar.jpg
  const python = new Set([...named(read(`${game}story.py`)), ...named(read(`${game}data/corpus.json`))]);
  assert.ok(python.size >= 84, `only ${python.size} pictures found in the Python`);
  const missing = [...python].filter((name) => !existsSync(`${dist}${name}`));
  assert.deepEqual(missing, []);
});

const pages = readdirSync(src).filter((name) => name.endsWith('.html'));

check('every local file the pages name is in dist/', () => {
  const missing = [];
  for (const page of pages) {
    for (const [, url] of read(`${src}${page}`).matchAll(/(?:src|href)="([^"]+)"/g)) {
      if (/^(https?:|#|mailto:)/.test(url)) continue;
      let path = url.replace(/^\.?\//, '').split(/[?#]/)[0];
      if (path === '') path = 'index.html';
      else if (!/\.\w+$/.test(path)) path += '.html';
      if (!existsSync(`${dist}${path}`)) missing.push(`${page}: ${url}`);
    }
  }
  assert.deepEqual(missing, []);
});

check('every page carries the same site header, and the stylesheet its styles', () => {
  const blocks = pages.map((page) => {
    const block = read(`${src}${page}`).match(/<!-- site-header:start[\s\S]*?<!-- site-header:end -->/);
    assert.ok(block, `${page} has no site-header markers`);
    return block[0];
  });
  assert.equal(new Set(blocks).size, 1, 'the pages\' headers differ');
  assert.match(read(`${src}scents.css`), /\/\* site-header:start[\s\S]*?\/\* site-header:end \*\//);
});

check("every page's CSP is the one in _headers", () => {
  const headers = read(`${src}_headers`).match(/Content-Security-Policy: (.*)/)[1];
  const expected = headers.replace(/; frame-ancestors [^;]*/, '');
  for (const page of pages) {
    const meta = read(`${src}${page}`).match(/http-equiv="Content-Security-Policy"\s+content="([^"]+)"/);
    assert.ok(meta, `${page} has no CSP meta tag`);
    assert.equal(meta[1], expected, `${page}'s CSP differs from _headers`);
  }
  // Pyodide compiles WebAssembly ('wasm-unsafe-eval'); nothing runs strings as code, and nothing is inline.
  assert.doesNotMatch(headers, /'unsafe-(eval|inline)'/);
});

check('each icon is the release\'s, recolored, in its variant\'s color', () => {
  const icons = readdirSync(release).filter((name) => /^icon-\d+[a-e]\.png$/.test(name));
  assert.equal(icons.length, 80);
  for (const name of icons) {
    const hex = variants[name.at(-5)];
    const built = readFileSync(`${dist}${name}`);
    assert.ok(built.equals(recolor(readFileSync(`${release}${name}`), hex)), `${name} isn't recolor()'s output`);
    // Every chunk's CRC holds, and the palette has the variant's color itself, for the icon's main color.
    let palette;
    for (let at = 8; at < built.length; ) {
      const length = built.readUInt32BE(at);
      const typeAndData = built.subarray(at + 4, at + 8 + length);
      assert.equal(crc32(typeAndData) >>> 0, built.readUInt32BE(at + 8 + length), `${name}: a bad CRC`);
      if (typeAndData.toString('latin1', 0, 4) === 'PLTE') palette = typeAndData.subarray(4);
      at += 12 + length;
    }
    const target = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    const colors = Array.from({ length: palette.length / 3 }, (_, i) => [...palette.subarray(i * 3, i * 3 + 3)]);
    assert.ok(colors.some((color) => color.every((value, c) => value === target[c])), `${name} lacks ${hex}`);
  }
});

check('the fonts and favicon.ico are in dist/', () => {
  for (const font of ['newsreader', 'newsreader-italic', 'newsreader-ext', 'newsreader-ext-italic', 'hanken-grotesk']) {
    assert.ok(existsSync(`${dist}fonts/${font}.woff2`), `${font}.woff2 is missing`);
  }
  // Some browsers ask for /favicon.ico whatever a page names.
  assert.equal(readFileSync(`${dist}favicon.ico`).readUInt32LE(0), 0x10000, 'favicon.ico is missing or not an icon');
});

console.log(`test: ${passed} of 9 passed`);
