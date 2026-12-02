// In-browser solver (static build, tools/build_pages.py): runs the paper's published code with Pyodide
// (CPython compiled to WebAssembly) in a Web Worker, through the same server/service.py the Python server uses.
//
// Messages in:  { id, op: 'design', body }      out: { id, ok: true, json } | { id, ok: false, status, detail }
//               { op: 'warm' }                   out: { type: 'status', text, ready? }
import { PYODIDE_VERSION } from './version.js';

const CDN = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const ROOT = '/msve';

const status = (text, extra = {}) => postMessage({ type: 'status', text, ...extra });

let ready = null, pyodide = null;
// Each download is retried before giving up: work and campus networks often stall or drop the first fetch of a large
// file (a proxy scanning it), and a cached file from before a release can fail its checksum. A retry bypasses the cache.
const TRIES = 3;
async function retry(what, fn) {
  for (let i = 1; ; i++) {
    try { return await fn(i); } catch (err) {
      if (i >= TRIES) throw new Error(`${what}: ${err?.message || err}`);
      status(`Retrying the download (${what}, attempt ${i + 1} of ${TRIES})…`);
      await new Promise(r => setTimeout(r, 1200 * i));
    }
  }
}
function boot() {
  if (ready) return ready;
  ready = (async () => {
    const t0 = performance.now();
    status('Loading Python in your browser (first run only)…');
    const py = pyodide || (pyodide = await retry('Python (Pyodide) from cdn.jsdelivr.net', async () => {
      const { loadPyodide } = await import(`${CDN}pyodide.mjs`);
      return loadPyodide({ indexURL: CDN });
    }));
    status('Loading numpy, pandas and the paper\'s solver…');
    const base = new URL('../../py/', import.meta.url);
    const cache = (i) => (i > 1 ? 'reload' : 'no-cache');     // revalidate, so a new release never meets old files
    const [man] = await Promise.all([
      retry('the solver file list', (i) => fetch(new URL('manifest.json', base), { cache: cache(i) })
        .then(r => { if (!r.ok) throw new Error(`py/manifest.json: ${r.status}`); return r.json(); })),
      retry('numpy, pandas and pydantic', () => py.loadPackage(['numpy', 'pandas', 'pydantic'], { messageCallback: () => {} })),
    ]);
    await Promise.all(man.files.map((f) => retry(`py/${f.path}`, async (i) => {
      const r = await fetch(new URL(f.path.split('/').map(encodeURIComponent).join('/'), base), { cache: cache(i) });
      if (!r.ok) throw new Error(`${r.status}`);
      const buf = new Uint8Array(await r.arrayBuffer());
      const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', buf)), b => b.toString(16).padStart(2, '0')).join('');
      if (hash !== f.sha256) throw new Error('SHA-256 does not match the build manifest');
      const dst = `${ROOT}/${f.path}`;
      py.FS.mkdirTree(dst.slice(0, dst.lastIndexOf('/')));
      py.FS.writeFile(dst, buf);
    })));
    py.runPython(`
import sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
from server import service as _msve

def _msve_design(body):
    try:
        return [200, _msve.design_json(body)]
    except _msve.ServiceError as e:
        return [e.status, str(e.detail)]
`);
    const design = py.globals.get('_msve_design');
    status('Python ready', { ready: true, seconds: (performance.now() - t0) / 1000 });
    return { py, design };
  })();
  ready.catch(() => { ready = null; });       // a failed boot (offline, CDN down) can be retried
  return ready;
}

self.onmessage = async (e) => {
  const m = e.data || {};
  if (m.op === 'warm') { boot().catch(() => {}); return; }
  if (m.op !== 'design') return;
  let design;
  try { ({ design } = await boot()); } catch (err) {
    // Python could not be downloaded even after retries: say so, rather than blaming the inputs
    postMessage({ id: m.id, ok: false, status: 500, boot: true, detail: String(err?.message || err).trim().split('\n').slice(-1)[0] });
    return;
  }
  try {
    status('Running the paper\'s solver in your browser…');
    const r = design(JSON.stringify(m.body));
    const [code, payload] = r.toJs();
    r.destroy();
    if (code === 200) postMessage({ id: m.id, ok: true, json: payload });
    else postMessage({ id: m.id, ok: false, status: code, detail: payload });
  } catch (err) {
    // Pyodide failed to load, or an unexpected Python error: report it like a server error
    postMessage({ id: m.id, ok: false, status: 500, detail: String(err?.message || err).trim().split('\n').slice(-1)[0] });
  }
};
