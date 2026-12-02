// Main-thread side of the in-browser solver (web/js/engine/worker.js). Used by lib/api.js when the page is the
// static build (window.MSVE_ENGINE === 'browser'). Status lines go out as a 'msve-engine' window event.
let worker = null, seq = 0, failedStarts = 0;
const waiting = new Map();      // id -> { resolve, reject, body }
const RESTARTS = 2;             // a worker that fails to start is started again, fresh, this many times

function get() {
  if (worker) return worker;
  // fetched fresh every time: a worker script loads after the page, so a hard refresh may not replace a cached
  // copy, and a stale one must never outlive a release (the file is a few kB)
  const w = new Worker(new URL(`./worker.js?v=${Date.now()}`, import.meta.url), { type: 'module' });
  worker = w;
  w.onmessage = (e) => {
    const m = e.data;
    failedStarts = 0;                                   // it started
    if (m.type === 'status') { window.dispatchEvent(new CustomEvent('msve-engine', { detail: m })); return; }
    const p = waiting.get(m.id);
    if (!p) return;
    waiting.delete(m.id);
    if (m.ok) p.resolve(JSON.parse(m.json));
    else { const err = new Error(m.detail); err.status = m.status; err.boot = !!m.boot; p.reject(err); }
  };
  w.onerror = (e) => {
    // the worker script itself did not load or run: start a fresh copy and resend what was waiting
    e.preventDefault?.();
    if (worker === w) worker = null;
    w.terminate();
    failedStarts++;
    if (failedStarts <= RESTARTS) {
      if (waiting.size) for (const [id, p] of waiting) get().postMessage({ id, op: 'design', body: p.body });
      else get().postMessage({ op: 'warm' });
      return;
    }
    const where = e.filename ? ` (${e.filename.split('/').pop().split('?')[0]}, line ${e.lineno})` : '';
    const err = new Error(`In-browser solver failed to start: ${e.message || 'its script did not load'}${where}`);
    err.status = 500; err.boot = true;
    for (const p of waiting.values()) p.reject(err);
    waiting.clear();
    failedStarts = 0;                                   // the next design tries again from scratch
  };
  return w;
}

export const browserEngine = {
  // start downloading Python in the background so the first design is quicker
  warm() { get().postMessage({ op: 'warm' }); },
  design(body) {
    const id = ++seq;
    return new Promise((resolve, reject) => {
      waiting.set(id, { resolve, reject, body });
      get().postMessage({ id, op: 'design', body });
    });
  },
};
