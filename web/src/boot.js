// Starts the game. Pyodide (Python, compiled to WebAssembly) starts up, the game's Python files go into its file
// system (scents/files.json, which build.mjs writes, lists them), and scents/web.py takes over the page.
import { loadPyodide } from './pyodide/pyodide.mjs';

const message = document.getElementById('loader-message');

try {
  message.textContent = 'Loading Python';
  const pyodide = await loadPyodide({ indexURL: new URL('pyodide/', import.meta.url).href });
  message.textContent = 'Loading the story';
  const files = await (await get('scents/files.json')).json();
  await Promise.all(
    files.map(async (name) => {
      const path = `/app/scents/${name}`;
      const body = new Uint8Array(await (await get(`scents/${name}`)).arrayBuffer());
      pyodide.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')));
      pyodide.FS.writeFile(path, body);
    }),
  );
  pyodide.pyimport('sys').path.insert(0, '/app');
  pyodide.pyimport('scents.web').start();
} catch (error) {
  message.textContent = "The game couldn't start. Reloading the page may help.";
  document.getElementById('spinner')?.remove();
  console.error(error);
}

async function get(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} for ${response.url}`);
  return response;
}
