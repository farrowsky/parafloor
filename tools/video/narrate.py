"""
Voice the tutorial narration, one WAV per scene.

    tools/video/.venv-cb/Scripts/python tools/video/narrate.py              # Chatterbox, the Michael voice (default)
    tools/video/.venv/Scripts/python tools/video/narrate.py --engine kokoro # Kokoro am_michael

Reads tools/video/script.md (scenes are '## N. Title'; narration lines start with '> ') and writes
tools/video/out/audio/sceneNN.wav plus out/audio/scenes.json (title, text, duration in seconds).

Chatterbox speaks each sentence separately (it is steadier on short inputs), with the timbre taken from a Kokoro
am_michael reference clip (out/voices/ref_michael.wav, a synthetic voice), and the scene is then sped up by TEMPO
without changing pitch. Chatterbox embeds Resemble AI's inaudible Perth watermark in what it generates.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out', 'audio')
REF = os.path.join(HERE, 'out', 'voices', 'ref_michael.wav')
TEMPO = 1.1                      # Chatterbox speed-up (ffmpeg atempo, pitch kept)
KOKORO_VOICE, KOKORO_SPEED = 'am_michael', 1.2

# how the voice should say things it would misread
SAY = [
    (r'\bParaFloor\b', 'Para-Floor'), (r'\b3D\b', 'three-D'), (r"Design Guide 11", 'Design Guide eleven'),
]


def scenes():
    md = open(os.path.join(HERE, 'script.md'), encoding='utf-8').read()
    out = []
    for m in re.finditer(r'^## (\d+)\. (.+?)\s*\(.*?\)\s*$(.*?)(?=^## |^---\s*$\s*^###|\Z)', md, re.M | re.S):
        body = m.group(3)
        text = ' '.join(l[2:].strip() for l in body.splitlines() if l.startswith('> '))
        out.append({'n': int(m.group(1)), 'title': m.group(2), 'text': text})
    return out


def spoken(t):
    for a, b in SAY:
        t = re.sub(a, b, t)
    return t


def duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return round(float(r.stdout.strip()), 3)


def chatterbox_voice():
    import torch
    import torchaudio as ta
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device='cuda' if torch.cuda.is_available() else 'cpu')

    def make(text, path):
        parts = []
        for s in re.split(r'(?<=[.!?:])\s+', text):
            if s.strip():
                torch.manual_seed(7)                       # repeatable takes
                parts += [m.generate(s, audio_prompt_path=REF), torch.zeros(1, int(m.sr * 0.22))]
        raw = path[:-4] + '_raw.wav'
        ta.save(raw, torch.cat(parts, dim=1), m.sr)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-af', f'atempo={TEMPO}', path], check=True)
        os.remove(raw)
    return make


def kokoro_voice():
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(HERE, 'models', 'kokoro-v1.0.onnx'), os.path.join(HERE, 'models', 'voices-v1.0.bin'))

    def make(text, path):
        audio, sr = k.create(text, voice=KOKORO_VOICE, speed=KOKORO_SPEED, lang='en-us')
        sf.write(path, np.asarray(audio, dtype=np.float32), sr)
    return make


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', choices=['chatterbox', 'kokoro'], default='chatterbox')
    ap.add_argument('--only', type=int, nargs='*', help='re-voice just these scenes')
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    make = chatterbox_voice() if args.engine == 'chatterbox' else kokoro_voice()
    old = {}
    if args.only and os.path.exists(os.path.join(OUT, 'scenes.json')):
        old = {s['n']: s for s in json.load(open(os.path.join(OUT, 'scenes.json'), encoding='utf-8'))}
    meta = []
    for s in scenes():
        path = os.path.join(OUT, f"scene{s['n']:02d}.wav")
        if args.only and s['n'] not in args.only and s['n'] in old:
            meta.append(old[s['n']])
            continue
        make(spoken(s['text']), path)
        s['duration'] = duration(path)
        s['wav'] = path
        s['engine'] = args.engine
        meta.append(s)
        print(f"scene {s['n']:2d}  {s['duration']:5.1f} s  {s['title']}", flush=True)
    json.dump(meta, open(os.path.join(OUT, 'scenes.json'), 'w', encoding='utf-8'), indent=1)
    print(f"total {sum(m['duration'] for m in meta):.1f} s")


if __name__ == '__main__':
    main()
