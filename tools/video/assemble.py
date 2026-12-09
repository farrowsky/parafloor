"""
Assemble the tutorial: title card + screen recording + narration + end card, captions, chapters and a poster frame.

    tools/video/.venv/Scripts/python tools/video/assemble.py

Inputs (from narrate.py and record.py): out/audio/scenes.json + sceneNN.wav, out/screen.webm, out/timeline.json.
Writes web/assets/video/: tutorial.mp4, tutorial.vtt, tutorial_chapters.json, tutorial_poster.jpg; and
out/tutorial_captioned.mp4 (captions burned in, for sharing where players start muted).
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, 'out')
DEST = os.path.join(REPO, 'web', 'assets', 'video')
CARD = 5.0          # s, title card (the cross-fade into the app takes its last XF)
XF = 0.6            # s, cross-fades
FPS = 30

PAPER = ('Carbon-efficient design strategies for mitigating footfall vibration in steel-framed floor systems',
         'S. D. Farrow, N. Brown, R. Solnosky · Engineering Structures 373 (2027) 124210')

# captions show numbers and symbols the way a reader expects; the narration spells them for the voice
CAPTION = [
    (r'zero point four five percent g', '0.45 %g'), (r'zero point five percent g', '0.5 %g'),
    (r'five point seven hertz', '5.7 Hz'), (r'thirty by thirty foot', '30 × 30 ft'),
    (r'W twenty-one by forty-four', 'W21×44'), (r'W twenty-four by fifty-five', 'W24×55'),
    (r'W eighteen by thirty-five', 'W18×35'), (r'over forty thousand', 'over 40,000'),
    (r'Design Guide eleven', 'Design Guide 11'), (r'\bthree-D\b', '3D'), (r'\bPara-Floor\b', 'ParaFloor'),
]
# phrases a caption must not break inside (joined with non-breaking spaces)
for _p in ('span, slab and system choices', 'Save as PDF', 'same code', 'system choices', 'lightest design', 'heavier infills', 'heavier girders',
           'one printable document', 'runs out of shapes', 'held fixed', 'our paper', 'your browser', 'every line',
           'the next bay', 'hand calculation', 'Design Guide 11'):
    CAPTION.append((re.escape(_p), _p.replace(' ', ' ')))


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-3000:])
        raise SystemExit(f'ffmpeg failed: {" ".join(cmd[:6])} …')
    return r


def card(path, kind):
    from playwright.sync_api import sync_playwright
    if kind == 'title':
        inner = f"""<div style="font-size:30px;letter-spacing:6px;color:#FCAE2E;font-weight:600">TUTORIAL</div>
        <div style="font-size:104px;font-weight:700;margin:18px 0 26px">ParaFloor</div>
        <div style="font-size:34px;line-height:1.35;color:#d6e2ef">Parametric footfall vibration and embodied carbon for steel-framed floors</div>
        <div style="width:120px;height:4px;background:#4178BE;margin:44px auto 40px;border-radius:2px"></div>
        <div style="font-size:27px;line-height:1.45;color:#b9c8d8"><i>{PAPER[0]}</i><br>{PAPER[1]}</div>"""
    else:
        inner = f"""<div style="font-size:30px;letter-spacing:6px;color:#FCAE2E;font-weight:600">TRY IT</div>
        <div style="font-size:84px;font-weight:700;margin:18px 0 10px">farrowsky.github.io/parafloor</div>
        <div style="font-size:30px;color:#d6e2ef">Runs in your browser · nothing to install · source on GitHub</div>
        <div style="width:120px;height:4px;background:#4178BE;margin:44px auto 40px;border-radius:2px"></div>
        <div style="font-size:27px;line-height:1.45;color:#b9c8d8"><i>{PAPER[0]}</i><br>{PAPER[1]}</div>
        <div style="font-size:22px;margin-top:40px;color:#8fa3b8">A research showcase, not a design tool.</div>"""
    html = f"""<html><body style="margin:0;width:1920px;height:1080px;display:flex;align-items:center;justify-content:center;
      background:linear-gradient(135deg,#0f1b29 0%,#1d3550 100%);font-family:'Segoe UI',Roboto,Arial,sans-serif;color:#fff">
      <div style="max-width:1500px;text-align:center">{inner}</div></body></html>"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1920, 'height': 1080})
        pg.set_content(html)
        pg.screenshot(path=path)
        b.close()


def silences(wav):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', wav, '-af', 'silencedetect=noise=-38dB:d=0.16', '-f', 'null', '-'],
                       capture_output=True, text=True)
    s = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', r.stderr)]
    e = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', r.stderr)]
    return list(zip(s, e))


def sentence_times(scene):
    """(text, start, end) per sentence within the scene's audio: from the pauses between sentences when they can be
    matched one to one, otherwise in proportion to length."""
    sents = [x for x in re.split(r'(?<=[.!?:])\s+', scene['text']) if x.strip()]
    dur = scene['duration']
    gaps = [g for g in silences(scene['wav']) if 0.05 < g[0] < dur - 0.3]
    if len(gaps) >= len(sents) - 1 and len(sents) > 1:
        cut = sorted(sorted(gaps, key=lambda g: g[0] - g[1])[:len(sents) - 1])
        bounds = [0.0] + [g[0] for g in cut] + [dur]
        starts = [0.0] + [g[1] for g in cut]
        return [(t, starts[i], bounds[i + 1]) for i, t in enumerate(sents)]
    total = sum(len(t) for t in sents)
    out, t0 = [], 0.0
    for t in sents:
        d = dur * len(t) / total
        out.append((t, t0, t0 + d))
        t0 += d
    return out


def shown(t):
    for a, b in CAPTION:
        t = re.sub(a, b, t)
    return t


JOIN = ('and', 'but', 'so', 'or', 'then', 'because', 'which', 'including', 'with', 'from', 'to', 'like',
        'in', 'into', 'on', 'for', 'of', 'at', 'across', 'against', 'right', 'by', 'over')
GLUE = ('the', 'a', 'an', 'its', 'own', 'every', 'each', 'this', 'that', 'how', 'one', 'all', 'of', 'to', 'its')   # never end a piece on these
PARTICLE = ('out', 'up', 'down', 'off', 'on')                                                                     # never start a piece on these


def break_score(words, i, total):
    """lower is better: balanced, after a comma or colon, or before a conjunction; never stranding a short piece"""
    a, b = ' '.join(words[:i]), ' '.join(words[i:])
    pen = abs(len(a) - len(b)) / total
    if words[i - 1].endswith((',', ';', ':', '.')):
        pen -= 0.6
    elif words[i].lower() in JOIN:
        pen -= 0.3
    if words[i - 1].lower() in GLUE or words[i].lower() in PARTICLE:
        pen += 0.8
    if min(len(a), len(b)) < 16:
        pen += 1.0
    return pen


def split_text(text, maxc=88):
    """split at clause boundaries until every piece fits a two-line cue"""
    if len(text) <= maxc:
        return [text]
    words = text.split(' ')
    cands = [i for i in range(1, len(words)) if len(' '.join(words[:i])) <= maxc + 8]
    # a cue is a full thought: commas in a list ("span, slab and system") are not clause breaks
    i = min(cands, key=lambda i: break_score(words, i, len(text)) + (0.9 if min(len(' '.join(words[:i])), len(' '.join(words[i:]))) < 24 else 0))
    return split_text(' '.join(words[:i]), maxc) + split_text(' '.join(words[i:]), maxc)


def two_lines(text, width=42):
    """one line if it fits, else the best two-line break (balanced, at punctuation where possible)"""
    if len(text) <= width:
        return text
    words = text.split(' ')
    ok = [i for i in range(1, len(words))
          if len(' '.join(words[:i])) <= width + 4 and len(' '.join(words[i:])) <= width + 4]
    if not ok:
        return text
    i = min(ok, key=lambda i: break_score(words, i, len(text)) * 1.2
            + abs(len(' '.join(words[:i])) - len(' '.join(words[i:]))) / len(text))
    return ' '.join(words[:i]) + '\n' + ' '.join(words[i:])


def scene_cues(sentences, maxc=88, minc=28, mind=1.4):
    """caption cues for one scene: sentences split at word boundaries into cues of at most maxc characters (two lines),
    and short pieces merged into a neighbour so nothing flashes by"""
    pieces = []
    for text, a, b in sentences:
        chunks = split_text(shown(text), maxc)
        total = sum(len(c) for c in chunks)
        t = a
        for c in chunks:
            d = (b - a) * len(c) / total
            pieces.append([c, t, t + d])
            t += d
    merged = []
    for c in pieces:
        if merged and ((c[2] - c[1]) < mind or len(c[0]) < minc) and len(merged[-1][0]) + len(c[0]) + 1 <= maxc + 12:
            merged[-1][0] += ' ' + c[0]
            merged[-1][2] = c[2]
        elif merged and ((merged[-1][2] - merged[-1][1]) < mind or len(merged[-1][0]) < minc) and len(merged[-1][0]) + len(c[0]) + 1 <= maxc + 12:
            merged[-1][0] += ' ' + c[0]
            merged[-1][2] = c[2]
        else:
            merged.append(c)
    return [(two_lines(t, 46), a, b) for t, a, b in merged]


def ts(t, sep='.'):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.', sep)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    os.makedirs(DEST, exist_ok=True)
    meta = {s['n']: s for s in json.load(open(os.path.join(OUT, 'audio', 'scenes.json'), encoding='utf-8'))}
    tl = json.load(open(os.path.join(OUT, 'timeline.json')))
    v0, v1 = tl[0]['start'], tl[-1]['end'] + 0.4
    body = v1 - v0
    off = CARD - XF                                    # the recording starts here in the final video
    closing = [meta[n] for n in sorted(meta) if n not in {s['n'] for s in tl}]   # narrated over the end card
    END = max(4.5, sum(c['duration'] + 0.3 for c in closing) + 1.6)
    end0 = off + body - XF                             # the end card starts here
    total = end0 + END

    title, endc = os.path.join(OUT, 'card.png'), os.path.join(OUT, 'endcard.png')
    card(title, 'title')
    card(endc, 'end')

    raw = os.path.join(OUT, 'video_only.mp4')
    run(['ffmpeg', '-v', 'error', '-y',
         '-loop', '1', '-t', f'{CARD:.3f}', '-i', title,
         '-ss', f'{v0:.3f}', '-t', f'{body:.3f}', '-i', os.path.join(OUT, 'screen.webm'),
         '-loop', '1', '-t', f'{END:.3f}', '-i', endc,
         '-filter_complex',
         f'[0:v]scale=1920:1080,fps={FPS},format=yuv420p,fade=t=in:st=0:d=0.6[c];'
         f'[1:v]scale=1920:1080,fps={FPS},format=yuv420p,setpts=PTS-STARTPTS[s];'
         f'[2:v]scale=1920:1080,fps={FPS},format=yuv420p[e];'
         f'[c][s]xfade=transition=fade:duration={XF}:offset={off:.3f}[cs];'
         f'[cs][e]xfade=transition=fade:duration={XF}:offset={off + body - XF:.3f},fade=t=out:st={total - 0.8:.3f}:d=0.8[v]',
         '-map', '[v]', '-c:v', 'libx264', '-preset', 'slow', '-crf', '26', '-tune', 'stillimage', '-pix_fmt', 'yuv420p',
         '-r', str(FPS), raw])

    # narration: each scene's audio at its scene start plus its lead
    ins, fl = [], []
    placed = [(meta[s['n']], off + s['start'] - v0 + s.get('lead', 0.3)) for s in tl]
    t = end0 + 0.6
    for c in closing:
        placed.append((c, t))
        t += c['duration'] + 0.3
    for i, (m, at) in enumerate(placed):
        ins += ['-i', m['wav']]
        ms = int(round(at * 1000))
        fl.append(f'[{i}:a]aresample=48000,adelay={ms}|{ms}[a{i}]')
    mix = ''.join(f'[a{i}]' for i in range(len(placed)))
    audio = os.path.join(OUT, 'narration.m4a')
    run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex',
         ';'.join(fl) + f';{mix}amix=inputs={len(placed)}:normalize=0,apad,atrim=0:{total:.3f},loudnorm=I=-16:TP=-1.5:LRA=11[a]',
         '-map', '[a]', '-c:a', 'aac', '-b:a', '128k', '-ac', '2', audio])

    final = os.path.join(DEST, 'tutorial.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-i', audio, '-map', '0:v', '-map', '1:a', '-c', 'copy',
         '-shortest', '-movflags', '+faststart', final])

    # captions and chapters
    vtt, srt, chapters, k = ['WEBVTT', ''], [], [], 1
    for m, base in placed:
        n = m['n']
        start = next((off + s['start'] - v0 for s in tl if s['n'] == n), end0)
        chapters.append({'n': n, 'title': m['title'], 'start': round(max(0, start), 1)})
        for line, c0, c1 in scene_cues([(t, a + base, b + base) for t, a, b in sentence_times(m)]):
            vtt += [f'{ts(c0)} --> {ts(c1)}', line, '']
            srt += [str(k), f'{ts(c0, ",")} --> {ts(c1, ",")}', line, '']
            k += 1
    chapters[0]['start'] = 0.0
    open(os.path.join(DEST, 'tutorial.vtt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(vtt))
    srt_path = os.path.join(OUT, 'tutorial.srt')
    open(srt_path, 'w', encoding='utf-8', newline='\n').write('\n'.join(srt))
    json.dump(chapters, open(os.path.join(DEST, 'tutorial_chapters.json'), 'w', encoding='utf-8'), indent=1)

    # poster: the mode shape on the best design (scene 4)
    s4 = next(s for s in tl if s['n'] == 4)
    run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{off + s4["start"] - v0 + 3.5:.2f}', '-i', final, '-frames:v', '1',
         '-q:v', '4', os.path.join(DEST, 'tutorial_poster.jpg')])

    # a captioned copy for sharing (players that start muted)
    style = 'FontName=Segoe UI,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,Outline=6,Shadow=0,MarginV=40'
    sub = srt_path.replace('\\', '/').replace(':', '\\:')
    run(['ffmpeg', '-v', 'error', '-y', '-i', final, '-vf', f"subtitles='{sub}':force_style='{style}'",
         '-c:v', 'libx264', '-preset', 'slow', '-crf', '26', '-tune', 'stillimage', '-c:a', 'copy', '-movflags', '+faststart',
         os.path.join(OUT, 'tutorial_captioned.mp4')])

    mb = os.path.getsize(final) / 1e6
    print(f'tutorial.mp4: {total:.1f} s, {mb:.1f} MB; {k - 1} caption cues; {len(chapters)} chapters')


if __name__ == '__main__':
    main()
