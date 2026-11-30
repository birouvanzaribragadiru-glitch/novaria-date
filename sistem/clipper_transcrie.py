#!/usr/bin/env python3
# Transcriere locală în română (Whisper pe Apple Silicon, prin MLX), cu momentul fiecărui cuvânt.
# Rulează cu prioritate mică (o pornește supraveghetorul prin taskpolicy -b + nice), pe bucăți de 10 minute,
# ca să nu țină în memorie un live întreg de câteva ore (Mac mini-ul are 8 GB și Colectorul are nevoie de ei).
# Folosire: clipper_transcrie.py <folderul sesiunii | fișier video> [model]
# Scrie transcriere.json lângă video: {model, durata, segmente: [{start, end, text, cuvinte: [{w, s, e, p}]}]}
import json, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import FFMPEG, durata, jurnal, scrie_json  # noqa: E402

MODEL = 'mlx-community/whisper-large-v3-turbo'
BUCATA = 600                     # secunde
MEMORIE_GB = 2.5                 # plafonul de memorie pentru MLX
SUPRAPUNERE = 8                  # secunde comune între bucăți; cuvintele duble se aleg după mijlocul suprapunerii
PROMPT = 'Alo, bună seara! Sunt eu, Mioara. Te-am găsit pe site-ul de matrimoniale. Ce faci, dragă? Cum te cheamă?'
HALUCINATII = re.compile(r'(mulțumim pentru vizionare|mulțumesc pentru vizionare|abonează-te|subtitrare|subtitrarea|'
                         r'nu uitați să|thanks for watching|amara\.org)', re.I)


def audio(cale, de_la, cat):
    """Bucata [de_la, de_la+cat) ca semnal mono 16 kHz float32."""
    import numpy as np
    r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-ss', str(de_la), '-t', str(cat), '-i', cale,
                        '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0


def curata_segment(seg):
    t = (seg.get('text') or '').strip()
    if not t or HALUCINATII.search(t):
        return False
    cuv = [w['word'].strip().lower() for w in seg.get('words', [])]
    if len(cuv) >= 8 and len(set(cuv)) <= 2:            # „da da da da da da da da” repetat la nesfârșit
        return False
    return True


def limiteaza_memoria():
    """MLX ține implicit o rezervă mare de memorie GPU; pe 8 GB o strângem ca să nu împingă Colectorul în swap."""
    import mlx.core as mx
    for f, v in (('set_cache_limit', 128 * 1024 ** 2), ('set_memory_limit', int(MEMORIE_GB * 1024 ** 3))):
        try:
            getattr(mx, f)(v)
        except (AttributeError, TypeError, ValueError):
            pass


def transcrie(cale, model=MODEL):
    import mlx_whisper
    limiteaza_memoria()
    total = durata(cale) or 0
    segmente, de_la, t0 = [], 0.0, time.time()
    while de_la < total:
        cat = min(BUCATA + SUPRAPUNERE, total - de_la)
        a = audio(cale, de_la, cat)
        if len(a) < 16000:
            break
        r = mlx_whisper.transcribe(a, path_or_hf_repo=model, language='ro', word_timestamps=True, verbose=None,
                                   condition_on_previous_text=False, initial_prompt=PROMPT,
                                   hallucination_silence_threshold=2.0, no_speech_threshold=0.6)
        inceput_valid = 0 if de_la == 0 else SUPRAPUNERE / 2
        sfarsit_valid = cat if de_la + cat >= total else BUCATA + SUPRAPUNERE / 2
        for seg in r.get('segments', []):
            if not curata_segment(seg):
                continue
            cuvinte = [{'w': w['word'].strip(), 's': round(de_la + w['start'], 2), 'e': round(de_la + w['end'], 2),
                        'p': round(w.get('probability', 0), 2)}
                       for w in seg.get('words', []) if inceput_valid <= (w['start'] + w['end']) / 2 < sfarsit_valid]
            if cuvinte:
                segmente.append({'start': cuvinte[0]['s'], 'end': cuvinte[-1]['e'],
                                  'text': ' '.join(w['w'] for w in cuvinte), 'cuvinte': cuvinte})
        de_la += BUCATA
        print(f'{min(de_la, total):.0f}/{total:.0f} s transcrise în {time.time() - t0:.0f} s', flush=True)
    return {'model': model, 'durata': total, 'secunde_lucru': round(time.time() - t0), 'segmente': segmente}


def main():
    tinta = sys.argv[1]
    model = sys.argv[2] if len(sys.argv) > 2 else MODEL
    if os.path.isdir(tinta):
        video, iesire = os.path.join(tinta, 'brut.mp4'), os.path.join(tinta, 'transcriere.json')
    else:
        video, iesire = tinta, os.path.splitext(tinta)[0] + '.transcriere.json'
    rez = transcrie(video, model)
    scrie_json(iesire, rez)
    jurnal(f'transcris {video}: {len(rez["segmente"])} segmente, {rez["durata"]:.0f} s audio în {rez["secunde_lucru"]} s')


if __name__ == '__main__':
    main()
