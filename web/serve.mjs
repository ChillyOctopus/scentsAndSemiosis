// Serves web/dist at http://localhost:4332 with the headers from its _headers file, as Cloudflare Pages does, so the
// CSP is tested too. It reads the two kinds of block this site has: `/*`, for everything, and `/dir/*`, for what's
// under a directory.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';

const root = new URL('./dist/', import.meta.url).pathname;
const port = Number(process.env.PORT ?? 4332);
const types = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json',
  '.wasm': 'application/wasm',
  '.zip': 'application/zip',
  '.txt': 'text/plain; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2',
};

const rules = [];
for (const line of (await readFile(join(root, '_headers'), 'utf8')).split('\n')) {
  if (/^\/\S*\*$/.test(line)) rules.push({ prefix: line.slice(0, -1), headers: {} });
  else if (/^\s+\S+:/.test(line)) {
    const [name, value] = line.trim().split(/:\s(.*)/s);
    rules.at(-1).headers[name] = value;
  }
}
const headersFor = (path) =>
  Object.assign({}, ...rules.filter((rule) => path.startsWith(rule.prefix)).map((rule) => rule.headers));

createServer(async (request, response) => {
  let path = normalize(decodeURIComponent(new URL(request.url, 'http://x').pathname));
  if (path.endsWith('/')) path += 'index.html';
  // Like Cloudflare Pages, /name serves name.html.
  else if (!extname(path)) path += '.html';
  try {
    const body = await readFile(join(root, path));
    response.writeHead(200, { 'Content-Type': types[extname(path)] ?? 'application/octet-stream', ...headersFor(path) });
    response.end(body);
  } catch {
    // Like Cloudflare Pages, a missing page gets 404.html.
    response.writeHead(404, { ...headersFor('/'), 'Content-Type': types['.html'] });
    response.end(await readFile(join(root, '404.html')));
  }
}).listen(port, () => console.log(`serve: http://localhost:${port}`));
