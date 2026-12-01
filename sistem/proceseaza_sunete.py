# Biblioteca de efecte a clipperului: tăiere, fade, același nivel (gain liniar, fără compresie), AAC stereo 48 kHz.
# Folosire: python3 proceseaza_sunete.py <folder cu mp3-urile brute> <folder biblioteca>
import os
import re
import subprocess
import sys

BRUT, OUT = sys.argv[1], sys.argv[2]
TINTA, VARF_MAX = -20.0, -2.0
MAX = {'ras': 3.5, 'ras_mare': 3.5, 'aplauze': 3.5, 'greieri': 3.0, 'tensiune': 3.0, 'bum': 2.5}


def masoara(cale):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', cale, '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    i = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1])
    p = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r)[-1])
    return i, p


os.makedirs(OUT, exist_ok=True)
for f in sorted(os.listdir(BRUT)):
    if not f.endswith('.mp3'):
        continue
    n = f[:-4]
    fel = n.rsplit('_', 1)[0]
    lung = MAX.get(fel, 2.2)
    tmp = os.path.join(OUT, n + '.tmp.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(BRUT, f), '-af',
                    f'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.01,atrim=0:{lung},'
                    'aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo', tmp], check=True)
    d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', tmp],
                             capture_output=True, text=True).stdout)
    i, p = masoara(tmp)
    g = min(TINTA - i, VARF_MAX - p)                  # la nivelul țintă, fără să depășească vârful
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af',
                    f'volume={g:.2f}dB,afade=t=in:d=0.015,afade=t=out:st={max(0, d - 0.35):.2f}:d=0.35',
                    '-c:a', 'aac', '-b:a', '160k', os.path.join(OUT, n + '.m4a')], check=True)
    os.remove(tmp)
    i2, p2 = masoara(os.path.join(OUT, n + '.m4a'))
    print(f'{n:14s} {d:4.2f}s  {i:6.1f} -> {i2:6.1f} LUFS, vârf {p2:5.1f} dBFS')
