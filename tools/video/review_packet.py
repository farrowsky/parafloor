"""
Build a review packet for the finished tutorial: timestamped contact sheets, a few full-size frames, captions,
chapters, loudness and the script, in tools/video/out/review/.

    tools/video/.venv/Scripts/python tools/video/review_packet.py
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
VID = os.path.join(REPO, 'web', 'assets', 'video')
OUT = os.path.join(HERE, 'out', 'review')
STEP = 2.5


def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True)
    return float(r.stdout)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(OUT, 'frames'))
    mp4 = os.path.join(VID, 'tutorial.mp4')
    T = dur(mp4)
    font = 'C\\:/Windows/Fonts/arialbd.ttf'
    # one frame every STEP seconds, stamped with its time, tiled 3 x 4 per sheet
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', mp4, '-vf',
                    f"fps=1/{STEP},scale=640:-1,drawtext=fontfile='{font}':text='%{{pts\\:hms}}':x=8:y=8:fontsize=22:"
                    "fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=6,tile=3x4",
                    os.path.join(OUT, 'sheet_%02d.png')], check=True)
    # full-size frames at the middle of each chapter
    ch = json.load(open(os.path.join(VID, 'tutorial_chapters.json'), encoding='utf-8'))
    ends = [c['start'] for c in ch[1:]] + [T]
    for c, e in zip(ch, ends):
        t = (c['start'] + e) / 2
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', mp4, '-frames:v', '1', '-vf', 'scale=1600:-1',
                        os.path.join(OUT, 'frames', f"ch{c['n']:02d}_{t:05.1f}s.png")], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1.5', '-i', mp4, '-frames:v', '1', '-vf', 'scale=1600:-1',
                    os.path.join(OUT, 'frames', 'title_card.png')], check=True)
    # loudness of the final mix
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', mp4, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
    summ = r.stderr[r.stderr.rfind('Summary:'):].strip()
    # silence between narration (long gaps = dead air)
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', mp4, '-af', 'silencedetect=noise=-40dB:d=2.0', '-f', 'null', '-'], capture_output=True, text=True)
    gaps = re.findall(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)', r.stderr)
    shutil.copy(os.path.join(VID, 'tutorial.vtt'), OUT)
    shutil.copy(os.path.join(VID, 'tutorial_chapters.json'), OUT)
    shutil.copy(os.path.join(HERE, 'script.md'), OUT)
    with open(os.path.join(OUT, 'facts.txt'), 'w', encoding='utf-8') as f:
        f.write(f'duration {T:.1f} s; 1920x1080, 30 fps, H.264 + AAC; {os.path.getsize(mp4) / 1e6:.1f} MB\n')
        f.write(f'contact sheets: one frame every {STEP} s, 12 per sheet, time stamped top-left\n\n')
        f.write('Loudness (EBU R128):\n' + summ + '\n\n')
        f.write('Gaps of 2 s or more with no narration (end time, length s):\n' + '\n'.join(f'  {float(e) - float(d):6.1f}-{e} s ({float(d):.1f} s)' for e, d in gaps) + '\n')
    print(f'{T:.1f} s; packet in {OUT}')


if __name__ == '__main__':
    main()
