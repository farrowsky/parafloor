"""
Audit what ParaFloor shows against what the engine computed, over a spread of bays.

    tools/video/.venv/Scripts/python tools/audit_report.py [--url http://127.0.0.1:8765] [--png out/audit]

Runs web/js/designer/audit.js in headless Chromium (Playwright) against the local server (started here if it is not
running). For every bay and every design state:

* every calculation region the panel and the report draw re-evaluates its line from the numbers it displays and must
  give the result it displays (mathcad.js selfCheck);
* every figure in the calculation report: its printed values equal the engine's, the neutral axis, C_c and the
  compression block sit at Y1, Y2 and a, ribs are drawn by member, the girder follows the solver's load model, the
  DG 11 point lies on Eq. 4-1, every iterated design is on the trade-off chart, utilisation labels are demand/capacity.

With --png, each figure of each bay's best (or checked) design is also saved as an image for review by eye.
Exit code 0 only when nothing fails.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BASE = dict(system='composite', girder_span=30, infill_span=30, conc_type=0, deck_type=3, percent_comp=50,
            building_use=3, clear_spans=3, floor_length=200, floor_width=200, mode='optimize')
DESIGNS = [
    {}, dict(girder_span=50, infill_span=30), dict(girder_span=12, infill_span=18), dict(girder_span=30, infill_span=45),
    dict(conc_type=1, deck_type=2, percent_comp=75, girder_span=25, infill_span=35),
    dict(deck_type=2, percent_comp=25, girder_span=40, infill_span=20), dict(conc_type=1, girder_span=45, infill_span=40),
    dict(girder_span=20, infill_span=20, percent_comp=75), dict(deck_type=1.5, girder_span=24, infill_span=24),
    dict(system='noncomposite', girder_span=40, infill_span=40), dict(system='noncomposite'),
    dict(system='noncomposite', conc_type=1, deck_type=2, girder_span=25, infill_span=35),
    dict(system='noncomposite', girder_span=50, infill_span=20),
    dict(mode='check', infill_shape='W16X26', girder_shape='W24X55'),
    dict(mode='check', infill_shape='W18X35', girder_shape='W24X55', slab_total=6.5, camber_infill=1, studs_infill=30, studs_girder=40),
    dict(damping=0.03, ec_steel=2.5),
    dict(system='noncomposite', mode='check', infill_shape='W21X44', girder_shape='W27X84', num_infill=3, ec_conc=0.2),
    dict(building_use=1, girder_span=35, infill_span=28), dict(clear_spans=1, girder_span=28, infill_span=24),
]


def up(url):
    try:
        urllib.request.urlopen(url + '/api/health', timeout=3)
        return True
    except Exception:
        return False


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:8765')
    ap.add_argument('--png', default=None, help='folder for figure images of each bay')
    args = ap.parse_args()

    server = None
    if not up(args.url):
        port = args.url.rsplit(':', 1)[-1]
        server = subprocess.Popen([sys.executable, '-m', 'uvicorn', '--app-dir', REPO, 'server.app:app', '--port', port],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            if up(args.url):
                break
            time.sleep(1)
    try:
        from playwright.sync_api import sync_playwright
        bodies = [{**BASE, **d} for d in DESIGNS]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1400, 'height': 900})
            page.goto(args.url + '/#/about')
            page.evaluate("localStorage.setItem('msve.disclaimer.v1', 'true')")
            results = []
            for i, body in enumerate(bodies):
                r = page.evaluate("async ([b, keep]) => { const A = await import('/js/designer/audit.js'); return A.auditDesign(b, { keepSvgs: keep }); }",
                                  [body, bool(args.png)])
                results.append(r)
                tag = f"{body['system'][:2]} {body['girder_span']}x{body['infill_span']} {body['mode']}" + \
                      (' ' + ','.join(k for k in ('slab_total', 'studs_infill', 'damping', 'ec_steel', 'ec_conc', 'num_infill') if k in body) if any(k in body for k in ('slab_total', 'studs_infill', 'damping', 'ec_steel', 'ec_conc', 'num_infill')) else '')
                if r.get('skipped'):
                    print(f'{tag:46s} skipped: {r["skipped"]}')
                    continue
                print(f"{tag:46s} calc regions ok {r['ok']:5d}  not checkable {r['na']:4d}  WRONG {r['bad']:3d}  figure problems {len(r['figFails']):3d}")
                for x in r['badList'] + r['figFails']:
                    print('    ', x)
                if args.png:
                    for key, svgs in (r.get('svgs') or {}).items():
                        d = os.path.join(args.png, f'{i:02d}_{tag.replace(" ", "_").replace(",", "-")}_{key}')
                        os.makedirs(d, exist_ok=True)
                        for j, s in enumerate(svgs):
                            page.set_content(f'<html><body style="margin:0;background:#fff">{s}</body></html>')
                            page.evaluate("document.querySelector('svg').style.width = '1300px'")
                            page.locator('svg').screenshot(path=os.path.join(d, f'fig{j + 1}.png'))
                            over = page.evaluate("""() => { const s = document.querySelector('svg'), vb = s.viewBox.baseVal;
                              return [...s.querySelectorAll('text:not([transform])')].filter(t => { const b = t.getBBox(); return b.x < -0.5 || b.x + b.width > vb.width + 0.5; }).map(t => t.textContent.slice(0, 40)); }""")
                            for t in over:
                                r['figFails'].append(f'{key} · fig{j + 1}: text runs off the figure: "{t}"')
                                print(f'     {key} · fig{j + 1}: text runs off the figure: "{t}"')
                        page.goto(args.url + '/#/about')
            browser.close()
        ok = sum(r.get('ok', 0) for r in results)
        bad = sum(r.get('bad', 0) for r in results)
        figs = sum(len(r.get('figFails', [])) for r in results)
        print(f'\nTotal: {ok} calculation regions reproduce their result, {bad} do not; {figs} figure problems.')
        return 0 if bad == 0 and figs == 0 else 1
    finally:
        if server:
            server.terminate()


if __name__ == '__main__':
    sys.exit(main())
