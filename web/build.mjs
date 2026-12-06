// Assembles web/dist, the static site at scents.jistevenson.com:
//
//   (cd web && npm ci && node build.mjs)
//
//   scents/       the game, in Python, from ../scents: its rules (story.py), the generator that writes its text
//                 (engine.py, state.py) from the source's word lists (data/corpus.json), the page (screen.py), and
//                 the browser's part (web.py); scents/files.json lists them for boot.js
//   pyodide/      Pyodide, which runs Python in the browser, from node_modules
//   release/*     what the game uses of Sam Kabo Ashwell's release: the art, the icons, and Vorple's stylesheet,
//                 unchanged (release/SHA256SUMS, which pins them for test.mjs, isn't copied). The play page's base
//                 stylesheet, Vorple's, is served as vorple.min.css rather than in interpreter/.
//   src/*         this site's page around it: index.html (the release's play page, with the site header and the
//                 menu's row), scents.css (the release's stylesheet, in this site's colors and type, with the same
//                 timings), boot.js, 404.html, the favicons (favicon.ico is favicon.svg at 16, 32, and 48 px, for
//                 browsers that ask for it whatever a page names), _headers
//   icon-*.png    the release's icons, recolored from its golds into the site's palette (recolor.mjs)
//   fonts/        Newsreader and Hanken Grotesk, as on jistevenson.com, from node_modules
import { copyFileSync, cpSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { recolor, variants } from './recolor.mjs';

const web = new URL('./', import.meta.url).pathname;
const dist = `${web}dist/`;

// The Python the page runs: web.py and what it imports, and theirs (test.mjs checks the list is complete)
const game = ['__init__.py', 'web.py', 'screen.py', 'story.py', 'engine.py', 'state.py', 'data/corpus.json'];
const pyodide = ['pyodide.mjs', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];

rmSync(dist, { recursive: true, force: true });
cpSync(`${web}release/`, dist, { recursive: true, filter: (from) => !/\/(SHA256SUMS|interpreter)$/.test(from) });
copyFileSync(`${web}release/interpreter/vorple.min.css`, `${dist}vorple.min.css`);
cpSync(`${web}src/`, dist, { recursive: true });

mkdirSync(`${dist}scents/data`, { recursive: true });
for (const name of game) copyFileSync(`${web}../scents/${name}`, `${dist}scents/${name}`);
writeFileSync(`${dist}scents/files.json`, `${JSON.stringify(game)}\n`);

mkdirSync(`${dist}pyodide`);
for (const name of pyodide) copyFileSync(`${web}node_modules/pyodide/${name}`, `${dist}pyodide/${name}`);

// The icons, in the site's colors (recolor.mjs)
let icons = 0;
for (const name of readdirSync(`${web}release/`)) {
  const match = name.match(/^icon-\d+([a-e])\.png$/);
  if (!match) continue;
  writeFileSync(`${dist}${name}`, recolor(readFileSync(`${web}release/${name}`), variants[match[1]]));
  icons++;
}
if (icons !== 80) throw new Error(`build: expected 80 icons, found ${icons}`);

mkdirSync(`${dist}fonts`);
const fonts = {
  '@fontsource-variable/newsreader/files/newsreader-latin-wght-normal.woff2': 'newsreader.woff2',
  '@fontsource-variable/newsreader/files/newsreader-latin-wght-italic.woff2': 'newsreader-italic.woff2',
  '@fontsource-variable/newsreader/files/newsreader-latin-ext-wght-normal.woff2': 'newsreader-ext.woff2',
  '@fontsource-variable/newsreader/files/newsreader-latin-ext-wght-italic.woff2': 'newsreader-ext-italic.woff2',
  '@fontsource-variable/hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2': 'hanken-grotesk.woff2',
};
for (const [from, to] of Object.entries(fonts)) copyFileSync(`${web}node_modules/${from}`, `${dist}fonts/${to}`);

console.log(`build: web/dist (${icons} icons recolored)`);
