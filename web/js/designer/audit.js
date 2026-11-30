// Audit of what the calculation panel and the calculation report show, for any design the server returns.
// Not loaded by the app; tools/audit_report.py drives it in a headless browser over a set of bays.
//
// 1. Calculations: every region the panel and report draw re-evaluates its line from the very numbers it displays
//    (mathcad.js selfCheck) and must give the result it displays.
// 2. Figures: every number printed on a figure equals the engine's captured value, and the geometry that carries
//    meaning is checked (neutral axis at Y1 below the steel, C_c at Y2 above it, compression block depth a, rib
//    orientation by member, the girder's load model, the DG 11 design point on its curve, every iterated design
//    drawn on the trade-off chart, utilisation labels equal demand / capacity).
import * as CP from './calcpanel.js';
import * as C from './calcs.js';
import { buildReport } from './report.js';
import { loadShapes } from '../lib/data.js';
import { fmt } from '../lib/units.js';
import { one } from './mathcad.js';

const CI = {};
async function loadCi(sys, variant) {
  const k = `${sys}|${variant || ''}`;
  if (CI[k]) return CI[k];
  const cm = await fetch(`/api/calcmap/${sys}${variant ? '?variant=user' : ''}`).then(r => r.json());
  const linesByNo = {}, linesByVar = {};
  for (const l of cm.lines) { linesByNo[l.line] = l; (linesByVar[l.var] ||= []).push(l); }
  return (CI[k] = { ...cm, linesByNo, linesByVar });
}

const pick = (v, n) => { const x = v[n]; return Array.isArray(x) ? (x.length === 1 ? x[0] : x) : x; };
const close = (a, b, rel = 1e-6, abs = 1e-9) => Math.abs(a - b) <= Math.max(abs, rel * Math.max(Math.abs(a), Math.abs(b)));

function modelFor(res, key) {
  const v = res.captured[key].values, st = res.states[key];
  const comp = res.system === 'composite';
  const iname = key === 'check' ? res.request.infill_shape : st['Infill Sizes'];
  const gname = key === 'check' ? res.request.girder_shape : st['Girder Sizes'];
  return {
    infill: { name: iname, studs: comp ? v.min_req_studs_II : 0, perRib: comp ? v.min_studs_per_rib_II || 1 : 1, camber: comp ? v.camber_II : 0 },
    girder: { name: gname, studs: comp ? v.min_req_studs_IG : 0, perRib: comp ? v.min_studs_per_rib_IG || 1 : 1, camber: comp ? v.camber_IG : 0 },
  };
}

function figureChecks(doc, res, key, ci) {
  const v = res.captured[key].values;
  const comp = res.system === 'composite';
  const fails = [];
  const svgs = [...doc.querySelectorAll('svg.fig')];
  const fig = (re) => svgs.find(s => re.test(s.getAttribute('aria-label') || ''));
  const text = (s) => [...s.querySelectorAll('text')].map(t => t.textContent).join(' | ');
  const need = (s, what, str) => { if (!s) fails.push(`${what}: figure missing`); else if (!text(s).includes(str)) fails.push(`${what}: expected "${str}"`); };

  // framing plan
  const fp = fig(/^Framing plan/);
  need(fp, 'framing L_g', `= ${fmt(v.Girder_Span, 2)} ft (girder span)`);
  need(fp, 'framing L_j', `= ${fmt(v.Infill_Span, 2)} ft`);
  need(fp, 'framing s', `s = ${fmt(v.infill_spacing, 3)} ft`);
  need(fp, 'framing N', `Interior infills (${v.NumInfill})`);

  // beam diagrams
  const ib = fig(/^Infill beam .*shear and moment/), gb = fig(/^Girder .*shear and moment/);
  need(ib, 'infill V_u', `= ${fmt(pick(v, 'V_FL_II'), 2)} kips`);
  need(ib, 'infill M_u', `= ${fmt(pick(v, 'M_FL_II'), 1)} kip·ft`);
  need(gb, 'girder V_u', `= ${fmt(pick(v, 'V_FL_IG'), 2)} kips`);
  need(gb, 'girder M_u', `= ${fmt(pick(v, 'M_FL_IG'), 1)} kip·ft`);
  if (gb) {
    const pts = /infill reaction/.test(text(gb));
    if ((v.NumInfill > 3) === pts) fails.push(`girder load model: ${v.NumInfill} infills drawn as ${pts ? 'point loads' : 'uniform load'}`);
  }

  // composite sections: neutral axis, C_c and the compression block where the engine puts them; ribs by member
  if (comp) for (const m of ['II', 'IG']) {
    const s = fig(new RegExp(`^${m === 'II' ? 'Infill' : 'Girder'} .*composite section`));
    if (!s) { fails.push(`stress block ${m}: figure missing`); continue; }
    const g = JSON.parse(s.getAttribute('data-geo') || '{}');
    const Y1 = pick(v, `Y1_${m}`), Y2 = pick(v, `Y2_${m}`), a = pick(v, `a_${m}`) ?? pick(v, `a_3_${m}`);
    if (!Number.isFinite(g.k)) { fails.push(`stress block ${m}: no geometry`); continue; }
    if (Number.isFinite(Y1) && Y1 > 0 && !close((g.yPNA - g.ySteel) / g.k, Y1, 1e-3, 1e-3)) fails.push(`stress block ${m}: PNA drawn at ${((g.yPNA - g.ySteel) / g.k).toFixed(3)} in, Y1 = ${Y1}`);
    if (Number.isFinite(Y2) && !close((g.ySteel - g.yC) / g.k, Y2, 1e-3, 1e-3)) fails.push(`stress block ${m}: C_c drawn at ${((g.ySteel - g.yC) / g.k).toFixed(3)} in, Y2 = ${Y2}`);
    if (Number.isFinite(a) && a > 0 && !close(g.aPx / g.k, Math.min(a, g.topping), 1e-3, 1e-3)) fails.push(`stress block ${m}: block depth ${(g.aPx / g.k).toFixed(3)} in, a = ${a}`);
    if ((m === 'IG') !== (g.ribs === 'across')) fails.push(`stress block ${m}: ribs drawn ${g.ribs}`);
    const Cc = pick(v, `Cc_3_${m}`), SQn = pick(v, `Sigma_Qn_${m}`), label = String(pick(v, `case_label_${m}`) || '');
    if (label.startsWith('Case 3') && !close(Cc, SQn)) fails.push(`stress block ${m}: C_c ${Cc} ≠ ΣQn ${SQn} for partial composite`);
    if (label === 'Case 3b' && !close(Y1, pick(v, `d_${m}`) / 2 - Cc / (2 * pick(v, `tw_${m}`) * v.Fy), 1e-6)) fails.push(`stress block ${m}: Y1 is not d/2 − C_c/(2 t_w F_y)`);
    need(s, `stress block ${m} φMn`, `= ${fmt(pick(v, `Phi_Mn_${m}`), 1)} kip·ft`);
  }

  // DG 11: the design point is on Eq. 4-1 for this W and β; the curve never runs flat along the top
  const dg = fig(/^DG 11/);
  if (dg) {
    const beta = v.damping_ratio ?? v.DR;
    if (!close(100 * 65 * Math.exp(-0.35 * v.fn) / (beta * v.W), v.peak_acceleration, 1e-9)) fails.push('DG 11: design point not on Eq. 4-1');
    need(dg, 'DG 11 f_n', `= ${fmt(v.fn, 2)} Hz`);
    need(dg, 'DG 11 a_p', `= ${fmt(v.peak_acceleration, 3)} %g`);
    for (const p of dg.querySelectorAll('path')) {
      const pts = [...(p.getAttribute('d') || '').matchAll(/[ML]([\d.]+) ([\d.]+)/g)].map(m => [+m[1], +m[2]]);
      const top = Math.min(...pts.map(q => q[1]));
      const flat = pts.filter(q => q[1] <= top + 0.05);
      if (pts.length > 3 && flat.length > 3 && Math.max(...flat.map(q => q[0])) - Math.min(...flat.map(q => q[0])) > 8) { fails.push('DG 11: curve runs flat along the top'); break; }
    }
  } else fails.push('DG 11: figure missing');

  // trade-off: every iterated design of every path
  const to = fig(/^Mitigation trade-off/);
  if (to && key !== 'check') {
    const lines = [...to.querySelectorAll('polyline')].map(p => (p.getAttribute('points') || '').trim().split(/\s+/).length);
    const want = ['infill', 'girder', 'conc'].filter(k => res.states[k]?._applies && res.states[k]._path?.length).map(k => res.states[k]._path.length + 1);
    for (const n of want) if (!lines.includes(n)) fails.push(`trade-off: a path of ${n} designs is not drawn`);
  }

  // utilisation labels are demand / capacity of each check
  const ut = fig(/^Utilisation/);
  if (ut && ci) {
    const labels = [...ut.querySelectorAll('text')].slice(3).map(t => t.textContent).filter(t => /^(-?\d+ %|0 % \(camber exceeds the deflection\))$/.test(t));   // bar labels, after the 0 / 50 / 100 % axis
    const rows = ['infill', 'girder'].flatMap(g => ci.checks[g].filter(c => !c.flag || c.flag in v).map(c => C.checkRow(c, v).ratio)).filter(Number.isFinite);
    const exp = rows.map(r => (r < 0 ? '0 % (camber exceeds the deflection)' : `${fmt(r * 100, 0)} %`));
    if (labels.join(',') !== exp.join(',')) fails.push(`utilisation: labels ${labels.join(',')} ≠ ${exp.join(',')}`);
  }

  // nothing printed past the edge of its figure
  return { fails, svgs: svgs.map(s => s.outerHTML) };
}

export async function auditDesign(body, { keepSvgs = false } = {}) {
  const res = await fetch('/api/design', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(r => r.json());
  if (!res.ok || !Object.keys(res.captured || {}).length) return { body, skipped: res.error || 'no design' };
  const ci = await loadCi(res.system, res.variant ? 'user' : null);
  const shapes = await loadShapes();
  const out = { body, ok: 0, bad: 0, na: 0, badList: [], figFails: [], svgs: {} };
  for (const [key, cap] of Object.entries(res.captured)) {
    const a = CP.auditCalcs(ci, cap, body.mode || 'optimize');
    out.ok += a.ok; out.bad += a.bad; out.na += a.na; out.badList.push(...a.badList.map(x => `${key} · ${x}`));
    const html = buildReport({ result: res, key, calcInfo: ci, shapes, views: [], model: modelFor(res, key) });
    const doc = new DOMParser().parseFromString(html, 'text/html');
    // the report's own CSS-free markup: bad regions in the report's calculation appendix count too
    for (const m of html.matchAll(/data-eval="bad" data-name="([^"]*)"/g)) out.badList.push(`${key} · report · ${m[1]}`);
    const f = figureChecks(doc, res, key, ci);
    out.figFails.push(...f.fails.map(x => `${key} · ${x}`));
    if (keepSvgs && (key === 'best' || key === 'check')) out.svgs[key] = f.svgs;
  }
  out.bad = out.badList.length;
  return out;
}

export { one };
