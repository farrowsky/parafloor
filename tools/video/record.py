"""
Record the tutorial's screen track: Playwright drives the app scene by scene, each scene held at least as long as its
narration, with a drawn cursor, a ripple on every click, and the page zoomed onto whatever the narration is about.

    tools/video/.venv/Scripts/python tools/video/record.py [--url http://127.0.0.1:8765]

Needs out/audio/scenes.json from narrate.py. Writes out/screen.webm and out/timeline.json (scene start times in the
video and each scene's narration lead, in seconds). The app must be served at --url (the local server; the UI is the
same as the published site). Runs Edge on the GPU: headless Chromium draws WebGL in software (~7 fps at 1080p).

Zoom is a CSS transform on the app (or the report viewer), so text stays sharp; the cursor sits outside it.
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import time

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
W, H = 1920, 1080
START = '#/designer?sys=c&g=30&i=30&c=0&d=3&p=50&u=3&cs=3&fl=200&fw=200&m=opt'
# seconds of action before a scene's narration starts (default 0.3): the thing it names is on screen when it's named
LEAD = {6: 1.6, 8: 4.0, 10: 2.0, 11: 1.6}
REC = [None]


def SAY_AT(n, phrase):
    """seconds into scene n's narration at which phrase starts (proportional within its sentence); None = the end"""
    sys.path.insert(0, HERE)
    import assemble as A
    m = {x['n']: x for x in json.load(open(os.path.join(OUT, 'audio', 'scenes.json'), encoding='utf-8'))}[n]
    if phrase is None:
        return m['duration']
    for text, a, b in A.sentence_times(m):
        if phrase in text:
            return a + (b - a) * text.index(phrase) / len(text)
    raise KeyError(phrase)

CURSOR_JS = r"""
(() => {
  const mk = () => {
    if (document.getElementById('__vc') || !document.body) return;
    const st = document.createElement('style');
    st.textContent = `#__vc{position:fixed;left:0;top:0;width:30px;height:30px;z-index:2147483647;pointer-events:none;
      transform:translate(-100px,-100px);filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))}
      .__rp{position:fixed;z-index:2147483646;pointer-events:none;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;
      border:3px solid #ffb020;background:rgba(255,176,32,.25);animation:__rp .6s ease-out forwards}
      @keyframes __rp{from{transform:scale(.6);opacity:1}to{transform:scale(3.6);opacity:0}}
      html,body{overflow:hidden!important}
      #__spot{position:fixed;left:0;top:0;width:0;height:0;z-index:2147483600;pointer-events:none;border-radius:12px;opacity:0;
      box-shadow:0 0 0 4000px rgba(14,22,32,.46);transition-property:left,top,width,height,opacity;transition-timing-function:cubic-bezier(.4,0,.2,1)}`;
    document.head.append(st);
    const c = document.createElement('div');
    c.id = '__vc';
    c.innerHTML = '<svg viewBox="0 0 24 24" width="30" height="30"><path d="M3 2l7.5 19 2.6-7.9L21 10.5z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.body.append(c);
  };
  window.__cur = (x, y) => { mk(); const c = document.getElementById('__vc'); if (c) c.style.transform = `translate(${x - 4}px, ${y - 3}px)`; };
  window.__ripple = (x, y) => { mk(); const r = document.createElement('div'); r.className = '__rp'; r.style.left = x + 'px'; r.style.top = y + 'px'; document.body.append(r); setTimeout(() => r.remove(), 700); };
  window.__zoom = (sel, s, tx, ty, ms) => {
    const e = document.querySelector(sel); if (!e) return;
    e.style.transformOrigin = '0 0';
    e.style.transition = `transform ${ms}ms cubic-bezier(.4,0,.2,1)`;
    e.style.transform = s === 1 ? 'none' : `translate(${tx}px, ${ty}px) scale(${s})`;
  };
  window.__spot = (x, y, w, h, ms) => {
    mk(); let s = document.getElementById('__spot');
    if (!s) { s = document.createElement('div'); s.id = '__spot'; document.body.append(s); }
    s.style.transitionDuration = ms + 'ms';
    if (w <= 0) { s.style.opacity = 0; return; }
    if (getComputedStyle(s).opacity < 0.05) {
      s.style.transitionDuration = '0ms';
      Object.assign(s.style, { left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px' });
      s.getBoundingClientRect();
      s.style.transitionDuration = ms + 'ms';
    }
    Object.assign(s.style, { left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px', opacity: 1 });
  };
  window.__unscroll = () => { for (const e of [document.documentElement, document.body, document.getElementById('app'), document.getElementById('views'), ...document.querySelectorAll('.view')]) if (e) { e.scrollTop = 0; e.scrollLeft = 0; } };
  // the page itself never scrolls (the app scrolls its panels); undo any document scroll the moment it happens
  // (the app's page only: inside the report's frame the document is what scrolls)
  // (also the app's outer, overflow-hidden containers: scrollIntoView moves those too)
  if (window.top === window) document.addEventListener('scroll', (e) => {
    const t = e.target === document ? document.scrollingElement : e.target;
    if (t && (t === document.scrollingElement || t === document.body || t.id === 'app' || t.id === 'views' || t.classList?.contains('view'))
        && (t.scrollTop || t.scrollLeft)) { t.scrollTop = 0; t.scrollLeft = 0; } }, true);
  if (window.top === window) {
    try { localStorage.setItem('msve.disclaimer.v1', 'true'); } catch (e) {}
    document.addEventListener('DOMContentLoaded', mk);
  }
})();
"""


class Rec:
    def __init__(self, page):
        self.p = page
        self.x, self.y = W * 0.55, H * 0.5
        self.z = {}                                    # target selector -> (scale, tx, ty)

    def log(self, *a):
        print(f'    {time.time() - getattr(self, "t0", time.time()):5.1f}', *[str(x)[-90:] for x in a], flush=True)

    def _draw(self):
        try:
            self.p.evaluate('([x, y]) => window.__cur && window.__cur(x, y)', [self.x, self.y])
        except Exception:
            pass

    # ---------------------------------------------------------------- pointer
    def move(self, x, y, dur=0.7):
        x0, y0 = self.x, self.y
        n = max(6, int(dur * 45))
        for i in range(1, n + 1):
            e = 0.5 - 0.5 * math.cos(math.pi * i / n)          # ease in-out
            self.x, self.y = x0 + (x - x0) * e, y0 + (y - y0) * e
            self.p.mouse.move(self.x, self.y)
            self._draw()
            time.sleep(dur / n)

    def box(self, loc):
        loc.wait_for(state='visible', timeout=20000)
        b = loc.bounding_box()
        if b['y'] < 0 or b['y'] + b['height'] > H or b['x'] < 0 or b['x'] + b['width'] > W:
            loc.evaluate("e => e.scrollIntoView({block: 'center'})")
            self.p.evaluate('() => window.__unscroll && window.__unscroll()')
            time.sleep(0.25)
            b = loc.bounding_box()
        return b

    def center(self, loc):
        b = self.box(loc)
        return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2

    def reveal(self, loc, block='center', wait=0.8):
        self.spot(None, 150)
        loc.wait_for(state='attached', timeout=20000)
        loc.evaluate(f"e => e.scrollIntoView({{behavior: 'smooth', block: '{block}'}})")
        time.sleep(wait)
        self.p.evaluate('() => window.__unscroll && window.__unscroll()')

    def hover(self, loc, dur=0.7, hold=0.8, dx=0, dy=0):
        self.log('hover', loc)
        x, y = self.center(loc)
        self.move(x + dx, y + dy, dur)
        time.sleep(hold)

    def click_at(self, x, y, dur=0.7):
        self.move(x, y, dur)
        time.sleep(0.12)
        self.p.evaluate('([x, y]) => window.__ripple && window.__ripple(x, y)', [x, y])
        self.p.mouse.click(x, y)
        time.sleep(0.2)

    def click(self, loc, dur=0.7, dx=0, dy=0):
        self.log('click', loc)
        x, y = self.center(loc)
        self.click_at(x + dx, y + dy, dur)

    def type(self, text, delay=0.1):
        for ch in text:
            self.p.keyboard.type(ch)
            time.sleep(delay)

    def wheel(self, total, step=90, pause=0.05):
        for _ in range(max(1, int(abs(total) / step))):
            self.p.mouse.wheel(0, step if total > 0 else -step)
            time.sleep(pause)

    def wait_done(self, timeout=90):
        t = time.time()
        time.sleep(0.5)
        while time.time() - t < timeout:
            if not self.p.evaluate("() => !!document.querySelector('#runBtn .spinner, #staleB, #vpOverlay .solving')"):
                return
            time.sleep(0.2)

    # ---------------------------------------------------------------- zoom
    def _untransformed(self, b, target):
        s, tx, ty = self.z.get(target, (1, 0, 0))
        return {'x': (b['x'] - tx) / s, 'y': (b['y'] - ty) / s, 'width': b['width'] / s, 'height': b['height'] / s}

    def reveal_top(self, loc, offset=150, wait=0.7):
        """scroll the element's panel so the element sits just under the panel's sticky header"""
        self.spot(None, 150)
        loc.wait_for(state='attached', timeout=20000)
        loc.evaluate("""(e, off) => { let c = e.parentElement;
            while (c && !/(auto|scroll)/.test(getComputedStyle(c).overflowY)) c = c.parentElement;
            if (!c) { e.scrollIntoView({behavior: 'smooth', block: 'start'}); return; }
            const d = e.getBoundingClientRect().top - c.getBoundingClientRect().top - off;
            c.scrollTo({top: c.scrollTop + d * (c.getBoundingClientRect().height / c.getBoundingClientRect().height), behavior: 'smooth'}); }""", offset)
        time.sleep(wait)
        self.p.evaluate('() => window.__unscroll && window.__unscroll()')

    def settle(self, locs, timeout=1.6):
        """wait until the targets stop moving (smooth scrolls finish)"""
        last, t = None, time.time()
        while time.time() - t < timeout:
            cur = [tuple(round(v) for v in (l.bounding_box() or {}).values()) for l in locs]
            if cur == last:
                return
            last = cur
            time.sleep(0.12)

    def at(self, t):
        """wait until t seconds into this scene's narration"""
        left = self.t0 + self.lead + t - time.time()
        if left > 0:
            time.sleep(left)

    def spot(self, rect=None, ms=700):
        if rect is None:
            self.p.evaluate('([ms]) => window.__spot(0, 0, 0, 0, ms)', [ms])
        else:
            self.p.evaluate('([x, y, w, h, ms]) => window.__spot(x, y, w, h, ms)', [*rect, ms])

    def zoom(self, locs=(), target='#app', smax=2.0, pad=0.9, ms=900, rect=None, spot=False):
        """zoom so the union of locs (or rect, in page coordinates) fills the frame, up to smax"""
        if rect is None:
            self.settle(locs)
            bs = [self._untransformed(self.box(l), target) for l in locs]
            x0 = min(b['x'] for b in bs); y0 = min(b['y'] for b in bs)
            x1 = max(b['x'] + b['width'] for b in bs); y1 = max(b['y'] + b['height'] for b in bs)
        else:
            x0, y0, x1, y1 = rect
        s = max(1.0, min(smax, pad * W / (x1 - x0), pad * H / (y1 - y0)))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        tx = min(0.0, max(W - s * W, W / 2 - s * cx))
        ty = min(0.0, max(H - s * H, H / 2 - s * cy))
        self.log(f'zoom {target} x{s:.2f}')
        self.spot(None, 150)
        self.p.evaluate('([sel, s, tx, ty, ms]) => window.__zoom(sel, s, tx, ty, ms)', [target, s, tx, ty, ms])
        self.z[target] = (s, tx, ty)
        time.sleep(ms / 1000 + 0.1)
        # spotlight what is actually on screen once the zoom has landed; nothing to dim if it fills the frame
        if spot and locs:
            self.settle(locs, timeout=0.8)
            bs = [l.bounding_box() for l in locs]
            sx0 = max(4, min(b['x'] for b in bs) - 12); sy0 = max(4, min(b['y'] for b in bs) - 12)
            sx1 = min(W - 4, max(b['x'] + b['width'] for b in bs) + 12); sy1 = min(H - 4, max(b['y'] + b['height'] for b in bs) + 12)
            if (sx1 - sx0) * (sy1 - sy0) < 0.8 * W * H:
                self.spot((sx0, sy0, sx1 - sx0, sy1 - sy0), 300)
                time.sleep(0.3)

    def unzoom(self, target='#app', ms=700):
        self.spot(None, ms // 2)
        if self.z.get(target, (1, 0, 0))[0] == 1:
            return
        self.p.evaluate('([sel, ms]) => window.__zoom(sel, 1, 0, 0, ms)', [target, ms])
        self.z[target] = (1, 0, 0)
        time.sleep(ms / 1000 + 0.1)


def scenes_actions(r: Rec):
    """one function per narrated scene; scene 12 (the closing line) plays over the end card, so it has none"""
    p = r.p
    btn = lambda txt, root='body': p.locator(root).locator('button', has_text=txt).filter(visible=True).first
    state = lambda st: p.locator(f'#sec-states .state[data-st="{st}"]')

    def s1():                                    # what this is: the Start here card, up close
        time.sleep(0.6)
        r.zoom([p.locator('#intro')], smax=2.0, ms=1400, spot=True)
        for b in p.locator('#intro button').filter(has_text='ft').all()[:3]:
            r.hover(b, dur=0.7, hold=1.4)
        time.sleep(0.8)
        r.unzoom(ms=1000)

    def s2():                                    # run a bay; the initial design, then each mitigation the solver tried
        r.click(btn('30 × 30 ft composite', '#intro'), dur=0.8)
        r.wait_done()
        r.reveal_top(p.locator('#sec-states'))
        r.zoom([p.locator('#sec-states')], smax=2.0, spot=True)
        r.hover(state('initial'), dur=0.6, hold=4.2, dx=-60)
        for st in ('infill', 'girder', 'conc', 'both', 'best'):
            if state(st).count():
                r.hover(state(st), dur=0.45, hold=0.75, dx=-60)

    def s3():                                    # the result: a_p and f_n on the KPI card; members and carbon on its row
        r.reveal_top(p.locator('#sec-result'))
        kp = p.locator('#sec-result .kpi')
        r.zoom([p.locator('#sec-result .kpis')], smax=2.3, spot=True)
        r.hover(kp.nth(0), dur=0.6, hold=2.6)
        r.hover(kp.nth(1), dur=0.5, hold=2.2)
        r.reveal(state('best'), 'center', 0.5)
        r.zoom([state('best')], smax=2.4, ms=800, spot=True)
        r.hover(state('best'), dur=0.5, hold=4.6, dx=-40)

    def s4():                                    # the floor moving: mode shape, peak acceleration, vibrate, then the walker up close
        r.unzoom(ms=700)
        r.click(btn('Mode shape', '#vpTools'))
        r.at(SAY_AT(4, 'The peak-acceleration') - 0.4)
        r.click(btn('Peak accel.', '#vpTools'))
        r.at(SAY_AT(4, 'Vibrate') - 0.4)
        r.click(btn('Vibrate', '#vpTools'))
        time.sleep(2.2)
        r.at(SAY_AT(4, 'Walk test') - 0.3)
        p.evaluate("() => { const s = document.querySelector('#slSl'); s.value = 0.5; s.dispatchEvent(new Event('input')); }")   # a quicker walk
        r.click(btn('Walk test', '#vpTools'))
        vp = r.box(p.locator('#vp'))
        r.zoom(rect=(vp['x'] + vp['width'] * 0.16, vp['y'] + vp['height'] * 0.2, vp['x'] + vp['width'] * 0.84, vp['y'] + vp['height'] * 0.82), smax=1.7, ms=900)
        p.wait_for_function("() => +((document.querySelector('#hudLive')?.textContent || '').match(/walker at\s*([-\d.]+)/) || [])[1] >= 20", timeout=15000)   # past the peak
        r.at(SAY_AT(4, 'You can also click') - 0.4)
        vx, vy = r.center(p.locator('#vp canvas').first)
        r.click_at(vx + 30, vy + 50, dur=0.8)
        time.sleep(2.2)
        r.unzoom(ms=800)
        r.click(btn('Neighbours', '#vpTools'))
        time.sleep(2.0)

    def s5():                                    # step through the mitigation strategies: the strip, up close, with the bay above it
        r.click(btn('Still', '#vpTools'), dur=0.5)
        r.click(btn('None', '#vpTools'), dur=0.5)
        r.click(btn('Neighbours', '#vpTools'), dur=0.4)       # off again: the strip is the subject now
        vp, st = r.box(p.locator('#vp')), r.box(p.locator('#vpStates'))
        r.zoom(rect=(st['x'] - 20, vp['y'] + vp['height'] * 0.45, st['x'] + st['width'] + 20, st['y'] + st['height'] + 34), smax=1.9)
        r.click(btn('Initial', '#vpStates'), dur=0.45)
        time.sleep(1.55)
        r.click(btn('Upsize infills', '#vpStates'), dur=0.45)
        r.at(SAY_AT(5, 'Drag the slider') - 1.0)
        sl = r.box(p.locator('#stR'))                     # scrub: from the initial design to the last step
        y = sl['y'] + sl['height'] / 2
        n = int(p.locator('#stR').get_attribute('max'))
        r.move(sl['x'] + 6, y, 0.5)
        p.mouse.down()
        for k in range(1, n):                             # one move per step, each waiting for that step to show
            r.move(sl['x'] + 6 + (sl['width'] - 12) * k / (n - 1), y, 0.12)
            p.wait_for_function("(v) => +document.querySelector('#stR').value >= v", arg=k + 1, timeout=3000)
        p.mouse.up()
        time.sleep(0.3)
        for name, said in [('Upsize girders', 'upsizing girders alone'), ('Add topping', 'topping works'), ('Infills + girders', 'Upsizing both wins'), ('Best', None)]:
            r.at(SAY_AT(5, said) - 0.5 if said else SAY_AT(5, 'Upsizing both wins') + 1.0)
            r.click(btn(name, '#vpStates'), dur=0.45)
        time.sleep(0.8)

    def s6():                                    # the trade-off card, whole; one point loads its design
        r.unzoom(ms=500)
        r.click(p.locator('a[data-jump="sec-trade"]'), dur=0.5)
        r.reveal_top(p.locator('#sec-trade'))
        r.zoom([p.locator('#sec-trade')], smax=2.2, pad=0.92, spot=True)
        for h in (74, 75, 76):
            r.hover(p.locator(f'#toChart circle[data-h="{h}"]'), dur=0.5, hold=0.7)
        r.click(p.locator('#toChart circle[data-h="77"]'), dur=0.5)
        time.sleep(0.6)
        r.unzoom(ms=700)
        time.sleep(1.3)
        r.click(btn('Best', '#vpStates'), dur=0.6)
        time.sleep(0.5)

    def s7():                                    # the calculations, up close from the start; then the validation box
        r.click(p.locator('a[data-jump="sec-calcs"]'), dur=0.5)
        vib = p.locator('details[data-k="g:vibration"] > summary')
        r.reveal_top(vib, offset=190, wait=0.6)
        r.zoom([p.locator('#sec-calcs .calc-head'), vib], smax=2.1, spot=True, ms=800)
        r.click(vib, dur=0.5)
        item = p.locator('details[data-k="i:vibration:peak_acceleration"]')
        r.reveal(item, 'center', 0.6)
        r.click(item.locator('> summary'), dur=0.5)
        time.sleep(0.3)
        r.zoom([item], smax=2.2, spot=True, ms=800)
        r.hover(item.locator('> summary'), dur=0.5, hold=0.5, dx=120)
        r.at(10.6)
        ck = item.locator('.ok-ic').filter(visible=True).first
        if ck.count():
            r.hover(ck, dur=0.6, hold=0.2)
        r.at(13.4)
        r.unzoom(ms=500)
        r.click(p.locator('a[data-jump="sec-valid"]'), dur=0.4)
        r.reveal_top(p.locator('#sec-valid'), wait=0.5)
        r.zoom([p.locator('#sec-valid')], smax=2.2, spot=True, ms=700)
        time.sleep(1.5)

    def s8():                                    # the report: stop on each figure, then the print buttons
        r.unzoom(ms=500)
        r.click(p.locator('#repBtn'), dur=0.6)
        p.locator('#reportView iframe').wait_for(state='visible')
        fr = None
        for _ in range(100):
            fr = next((f for f in p.frames if f.url == 'about:srcdoc' and f.query_selector('svg.fig')), None)
            if fr:
                break
            time.sleep(0.1)
        time.sleep(0.4)
        labs = ['Framing plan', 'Infill beam', 'Infill .*composite section', 'Utilisation', 'DG 11']
        idx = fr.evaluate("""(labs) => { const a = [...document.querySelectorAll('svg.fig')].map(e => e.getAttribute('aria-label') || '');
            return labs.map(l => a.findIndex(x => new RegExp('^' + l).test(x))); }""", labs)
        show = lambda i: fr.evaluate("(i) => document.querySelectorAll('svg.fig')[i].scrollIntoView({behavior: 'auto', block: 'center'})", i)
        show(idx[0])
        col = fr.evaluate("() => { const r = document.querySelector('.page').getBoundingClientRect(); return [r.left, r.width]; }")
        ifr = p.locator('#reportView iframe').bounding_box()
        s = min(1.75, 0.94 * W / col[1])
        hv = H / s
        cy = ifr['y'] + ifr['height'] / 2
        x0 = ifr['x'] + col[0]
        r.zoom(target='#reportView', rect=(x0, cy - hv / 2, x0 + col[1], cy + hv / 2), smax=1.75, pad=0.94, ms=800)
        r.move(W * 0.62, H * 0.6, 0.3)
        # stops in document order, cut (not scrolled through the calc pages), each ~1.9 s, starting just before
        # "the framing plan"; the print buttons when "click Print" is said (times from the voiced audio)
        last = time.time()
        for i, t in zip(idx[1:], (4.3, 6.2, 8.1, 10.0)):
            if i < 0:
                continue
            r.at(t)
            time.sleep(max(0.0, last + 1.9 - time.time()))      # every figure stays up at least 1.9 s
            show(i)
            last = time.time()
        r.at(SAY_AT(8, "It's stamped") + 0.4)
        r.unzoom('#reportView', ms=500)
        r.zoom([p.locator('#rvPrint'), p.locator('#rvClose')], target='#reportView', smax=1.35, ms=600)
        r.at(SAY_AT(8, 'click Print') - 0.7)
        r.hover(p.locator('#rvPrint'), dur=0.6, hold=0.1)
        r.at(SAY_AT(8, 'or open it') - 0.5)
        r.hover(p.locator('#rvTab'), dur=0.4, hold=0.1)
        r.at(SAY_AT(8, None))
        r.unzoom('#reportView', ms=400)

    def s9():                                    # your own design: pick the infill, read the verdict
        r.click(p.locator('#rvClose'), dur=0.6)
        time.sleep(0.3)
        r.click(p.locator('#modeCards button[data-v="check"]'), dur=0.6)
        time.sleep(0.7)
        inp = p.locator('#isPick input')
        r.reveal(inp, 'center', 0.5)
        r.zoom([p.locator('#isPick'), p.locator('#gsPick')], smax=2.0, ms=700)
        r.click(inp, dur=0.5)
        p.keyboard.press('Control+A')
        r.type('W18X35', delay=0.07)
        r.click(p.locator('#isPick .shape-list > div').first, dur=0.35)
        r.wait_done()
        r.unzoom(ms=500)
        r.reveal_top(p.locator('#sec-result'))
        r.zoom([p.locator('#sec-result .v-top'), p.locator('#sec-result .kpis')], smax=2.1, spot=True)
        r.hover(p.locator('#sec-result .v-top .pill'), dur=0.5, hold=2.4)

    def s10():                                   # what-if: damping 3 %, and the label that says so
        r.unzoom(ms=400)
        sm = p.locator('#whatif > summary')
        r.reveal(sm, 'start', 0.4)
        r.click(sm, dur=0.45)
        r.click(p.locator('#dmpN'), dur=0.45)
        r.type('3', delay=0.05)
        p.keyboard.press('Tab')
        r.zoom([p.locator('#whatif')], smax=1.8, ms=600, spot=True)
        r.wait_done()
        note = p.locator('#sec-result').get_by_text('Set by you', exact=False).filter(visible=True).first
        r.reveal_top(p.locator('#sec-result'), wait=0.5)
        time.sleep(0.4)
        r.zoom([note, p.locator('#sec-result .kpis')], smax=2.0, ms=700)
        r.hover(note, dur=0.5, hold=0.2)
        r.at(8.4)

    def s11():                                   # the whole study: both systems
        r.unzoom(ms=400)
        r.click(p.locator('.tabs a[data-route="explore"]'), dur=0.5)
        time.sleep(2.0)
        nc = p.locator('#view-explore button').filter(has_text=re.compile(r'Non.?composite')).filter(visible=True).first
        r.hover(p.locator('#view-explore svg, #view-explore canvas').filter(visible=True).first, dur=0.8, hold=1.6)
        r.click(nc, dur=0.7)
        time.sleep(0.8)
        r.zoom([p.locator('#view-explore svg, #view-explore canvas').filter(visible=True).first], smax=1.3, ms=1600)
        time.sleep(1.0)

    return [s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11]


def run_scenes(meta, acts, args, timeline, t_video):
    for s, act in zip(meta, acts):
        if args.only and s['n'] > args.only:
            break
        lead = LEAD.get(s['n'], 0.3)
        t0 = time.time()
        REC[0].t0, REC[0].lead = t0, lead
        timeline.append({'n': s['n'], 'start': round(t0 - t_video, 3), 'lead': lead, 'audio': s['duration']})
        print(f"scene {s['n']:2d} {s['title']} …", flush=True)
        act()
        left = lead + s['duration'] + 0.5 - (time.time() - t0)
        if left > 0:
            time.sleep(left)
        timeline[-1]['end'] = round(time.time() - t_video, 3)
        print(f"   {timeline[-1]['end'] - timeline[-1]['start']:.1f} s on screen for {lead:.1f} + {s['duration']:.1f} s", flush=True)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:8765')
    ap.add_argument('--only', type=int, default=0, help='run up to this scene (for testing)')
    args = ap.parse_args()
    meta = json.load(open(os.path.join(OUT, 'audio', 'scenes.json'), encoding='utf-8'))
    vdir = os.path.join(OUT, 'raw')
    shutil.rmtree(vdir, ignore_errors=True)
    timeline = []
    with sync_playwright() as pw:
        # Edge (installed with Windows) on the GPU: headless Chromium falls back to software WebGL, ~7 fps at 1080p
        browser = pw.chromium.launch(channel='msedge', args=['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'])
        ctx = browser.new_context(viewport={'width': W, 'height': H}, record_video_dir=vdir,
                                  record_video_size={'width': W, 'height': H}, color_scheme='light')
        ctx.add_init_script(CURSOR_JS)
        page = ctx.new_page()
        page.set_default_timeout(20000)
        t_video = time.time()
        page.goto(args.url + '/' + START)
        r = Rec(page)
        REC[0] = r
        page.locator('#intro').wait_for(state='visible', timeout=60000)
        r.wait_done(120)
        page.evaluate("() => document.fonts && document.fonts.ready")
        time.sleep(2.0)
        r._draw()
        acts = scenes_actions(r)
        try:
            run_scenes(meta, acts, args, timeline, t_video)
        except Exception:
            page.screenshot(path=os.path.join(OUT, 'fail.png'))
            raise
        time.sleep(1.0)
        video = page.video.path()
        ctx.close()
        browser.close()
    shutil.move(video, os.path.join(OUT, 'screen.webm'))
    json.dump(timeline, open(os.path.join(OUT, 'timeline.json'), 'w'), indent=1)
    print('wrote', os.path.join(OUT, 'screen.webm'))


if __name__ == '__main__':
    main()
