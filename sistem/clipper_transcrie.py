#!/usr/bin/env python3
# Transcriere locală în română (Whisper pe Apple Silicon, prin MLX), cu momentul fiecărui cuvânt.
# Rulează puțin sub prioritatea normală (o pornește supraveghetorul prin nice 5, pe toate nucleele), pe bucăți de 10 minute,
# ca să nu țină în memorie un live întreg (Mac mini-ul are 8 GB și Colectorul are nevoie de ei).
#
#   clipper_transcrie.py --live <folder>   în timpul live-ului: transcrie fiecare bucată de 5 minute deja înregistrată
#                                          (din fișierul care încă se scrie) și o ține în transcriere_live.json;
#                                          se oprește la prima bucată încă neterminată. Întârziere: ~6–10 minute.
#   clipper_transcrie.py <folder>          după live: ia ce s-a transcris live și transcrie doar restul din brut.mp4
#                                          -> transcriere.json
#   clipper_transcrie.py <fișier video>    un fișier oarecare -> <fișier>.transcriere.json
#
# transcriere.json: {model, durata, din_live, segmente: [{start, end, text, cuvinte: [{w, s, e, p}]}]}
import os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipper_dans  # noqa: E402
from clipper_comun import FFMPEG, citeste_json, durata, eveniment, jurnal, progres, scrie_json  # noqa: E402

MODEL = 'mlx-community/whisper-large-v3-turbo'
BUCATA = 600                     # secunde
BUCATA_LIVE = 300                # în timpul live-ului: bucăți de 5 minute, ca analiza să vină mai repede
CONTEXT = 4                      # secunde ascultate în plus de o parte și de alta, ca să nu se taie cuvinte la granițe
MEMORIE_GB = 2.5                 # plafonul de memorie pentru MLX
PROMPT = 'Alo, bună seara! Sunt eu, Mioara. Te-am găsit pe site-ul de matrimoniale. Ce faci, dragă? Cum te cheamă?'
HALUCINATII = re.compile(r'(mulțumim pentru vizionare|mulțumesc pentru vizionare|abonează-te|subtitrare|subtitrarea|'
                         r'nu uitați să|thanks for watching|amara\.org)', re.I)
PARTE = re.compile(r'^(TK_.+?)(_flv)?\.mp4$')      # bucățile recorderului: în curs (_flv.mp4) sau terminate (.mp4)


def audio(cale, de_la, cat):
    """Bucata [de_la, de_la+cat) ca semnal mono 16 kHz float32 (mai scurtă dacă fișierul nu are încă atât).
    Golurile din fluxul live (TikTok mai sare câteva secunde) se umplu cu liniște după timpi; altfel, după un gol,
    toți timpii cuvintelor ar fi decalați față de video, iar bipurile ar cădea lângă cuvinte."""
    import numpy as np
    r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-ss', f'{de_la:.3f}', '-t', f'{cat:.3f}', '-i', cale,
                        '-vn', '-af', 'aresample=async=1:min_hard_comp=0.05:first_pts=0', '-ac', '1', '-ar', '16000',
                        '-f', 's16le', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0


def curata_segment(seg):
    t = (seg.get('text') or '').strip()
    if not t or HALUCINATII.search(t):
        return False
    cuv = [w['word'].strip().lower() for w in seg.get('words', [])]
    if len(cuv) >= 8 and len(set(cuv)) <= 2:            # „da da da da da da da da” repetat la nesfârșit
        return False
    return True


_model_gata = []


def whisper(a, model):
    import mlx_whisper
    if not _model_gata:                                   # plafonul de memorie, o singură dată, doar dacă chiar transcriem
        import mlx.core as mx
        for f, v in (('set_cache_limit', 128 * 1024 ** 2), ('set_memory_limit', int(MEMORIE_GB * 1024 ** 3))):
            try:
                getattr(mx, f)(v)
            except (AttributeError, TypeError, ValueError):
                pass
        _model_gata.append(1)
    return mlx_whisper.transcribe(a, path_or_hf_repo=model, language='ro', word_timestamps=True, verbose=None,
                                  condition_on_previous_text=False, initial_prompt=PROMPT,
                                  hallucination_silence_threshold=2.0, no_speech_threshold=0.6)


def transcrie_interval(cale, de_la, pana_la=None, model=MODEL, doar_complete=False, dupa_bucata=None, bucata=BUCATA):
    """Transcrie [de_la, pana_la) din fișier, pe bucăți de BUCATA secunde. Fiecare bucată ascultă CONTEXT secunde
    în plus de o parte și de alta, dar păstrează doar cuvintele cu mijlocul în ea (fără cuvinte tăiate sau dublate).
    doar_complete: se oprește la prima bucată care nu e încă înregistrată de tot (live în curs).
    dupa_bucata(segmente_noi, pana_unde) e chemată după fiecare bucată. Întoarce (segmente, până_unde)."""
    segmente, t = [], de_la
    while pana_la is None or t < pana_la - 0.5:
        sf = t + bucata if pana_la is None else min(t + bucata, pana_la)
        a0 = max(0.0, t - CONTEXT)
        cerut = sf + CONTEXT - a0
        a = audio(cale, a0, cerut)
        if doar_complete and len(a) < (cerut - 0.5) * 16000:
            break                                         # bucata încă se înregistrează
        if len(a) < 16000:
            break
        progres(fel='transcriere_live' if doar_complete else 'transcriere', de_la=round(t), pana_la=round(sf),
                total=round(pana_la) if pana_la else None)
        noi = []
        liniste = float(abs(a).max()) < 0.003            # gol în flux (TikTok a sărit timpul): nimic de transcris
        for seg in ([] if liniste else whisper(a, model).get('segments', [])):
            if not curata_segment(seg):
                continue
            cuv = [{'w': w['word'].strip(), 's': round(a0 + w['start'], 2), 'e': round(a0 + w['end'], 2),
                    'p': round(w.get('probability', 0), 2)}
                   for w in seg.get('words', []) if t <= a0 + (w['start'] + w['end']) / 2 < sf and w['word'].strip()]
            if cuv:
                noi.append({'start': cuv[0]['s'], 'end': cuv[-1]['e'], 'text': ' '.join(w['w'] for w in cuv), 'cuvinte': cuv})
        segmente += noi
        t = sf
        print(f'{t:.0f} s transcrise', flush=True)
        if dupa_bucata:
            dupa_bucata(noi, t)
    return segmente, t


def decaleaza(segmente, cu):
    return [dict(s, start=round(s['start'] + cu, 2), end=round(s['end'] + cu, 2),
                 cuvinte=[dict(c, s=round(c['s'] + cu, 2), e=round(c['e'] + cu, 2)) for c in s['cuvinte']]) for s in segmente]


FERESTRE_PE_10_MIN = 2          # la creatorii cu momente: câte ferestre fierbinți se transcriu din fiecare 10 minute de live


def e_momente(folder):
    from clipper_analiza import doar_momente
    return doar_momente(citeste_json(os.path.join(folder, 'sesiune.json')))


def varfuri_sunet(cale, de_la, pana_la, decalaj=0.0):
    """Pe minut (secundele live-ului): cât de mult iese în evidență cel mai tare moment (țipăt, râs, ceartă) față de restul."""
    import numpy as np
    rez, t = {}, de_la
    while t < pana_la - 30:                               # pe bucăți de 10 minute, ca memoria să rămână mică
        cat = min(600.0, pana_la - t)
        a = audio(cale, t, cat)
        if len(a) >= 16000 * 30:
            sec = a[:len(a) // 16000 * 16000].reshape(-1, 16000)
            db = 20 * np.log10(np.sqrt((sec ** 2).mean(axis=1)) + 1e-6)
            viu = db[db > -60]                            # fără golurile de liniște; sunetul live e comprimat, deci
            if len(viu) < 30:                             # măsura e robustă (mediană și abatere mediană)
                t += cat
                continue
            med = float(np.median(viu))
            mad = float(np.median(abs(viu - med))) * 1.4826 or 1.0
            for k in range(0, len(db), 60):
                rez[int((decalaj + t + k) // 60)] = max(0.0, (float(np.percentile(db[k:k + 60], 95)) - med) / mad - 1.2)
        t += cat
    return rez


def ferestre(folder, parti, de_la, pana_la, sunet=None):
    """Ferestrele fierbinți din [de_la, pana_la), pe secundele live-ului: unde reacționează publicul și unde se aude ceva."""
    from clipper_analiza import ferestre_interes
    n = max(1, int((pana_la - de_la) / 600 * FERESTRE_PE_10_MIN + 0.5))
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    return ferestre_interes(folder, s, [], de_la, pana_la, {'parti': parti}, max_ferestre=n, extra=sunet)


def transcrie_ferestre(cale, folder, parti, decalaj, de_la, pana_la, model=MODEL):
    """Transcrie doar ferestrele fierbinți din [de_la, pana_la) ale fișierului (secunde locale ale lui)."""
    segmente = []
    try:
        sunet = varfuri_sunet(cale, de_la, pana_la, decalaj)
    except Exception:                                     # fără sunet: rămâne doar chatul
        sunet = {}
    for a, b in ferestre(folder, parti, decalaj + de_la, decalaj + pana_la, sunet):
        noi, _ = transcrie_interval(cale, max(de_la, a - decalaj), min(pana_la, b - decalaj), model, bucata=BUCATA_LIVE)
        segmente += noi
    return segmente


def transcrie_live(folder, model=MODEL):
    """Transcrie bucățile de 10 minute gata înregistrate ale live-ului în curs. Ține progresul în transcriere_live.json.
    La creatorii cu momente transcrie doar ferestrele fierbinți (după chat și cadouri): Whisper are de 5–10 ori mai puțin de lucru."""
    cale_stare = os.path.join(folder, 'transcriere_live.json')
    stare = citeste_json(cale_stare) or {'parti': {}}
    if e_momente(folder):
        from clipper_analiza import parti_live
        for p in parti_live(folder):
            st = stare['parti'].setdefault(p['stem'], {'pana_la': 0.0, 'segmente': []})
            margine = p['durata'] - (20 if p['in_curs'] else 0)
            if margine - st['pana_la'] < (300 if p['in_curs'] else 1):
                continue
            st['segmente'] += transcrie_ferestre(os.path.join(folder, p['fisier']), folder, parti_live(folder), p['decalaj'],
                                                 st['pana_la'], margine, model)
            st['pana_la'] = margine
            stare['actualizat'] = time.time()
            scrie_json(cale_stare, stare)
        return stare
    fisiere = {}
    for f in sorted(os.listdir(folder)):
        m = PARTE.match(f)
        if m and (m.group(2) or m.group(1) not in fisiere):   # bucata în curs (_flv) are întâietate
            fisiere[m.group(1)] = f
    for stem, f in fisiere.items():
        p = stare['parti'].setdefault(stem, {'pana_la': 0.0, 'segmente': []})

        def salveaza(noi, t, p=p):
            p['segmente'] += noi
            p['pana_la'] = t
            stare['actualizat'] = time.time()
            scrie_json(cale_stare, stare)
        cale = os.path.join(folder, f)
        if f.endswith('_flv.mp4'):                        # bucata care încă se înregistrează: doar bucățile complete
            transcrie_interval(cale, p['pana_la'], None, model, doar_complete=True, dupa_bucata=salveaza, bucata=BUCATA_LIVE)
        else:                                             # bucată încheiată (live căzut și reluat): până la capăt
            total = durata(cale) or 0
            if total - p['pana_la'] > 1:
                transcrie_interval(cale, p['pana_la'], total, model, dupa_bucata=salveaza, bucata=BUCATA_LIVE)
    return stare


def transcrie_sesiune(folder, model=MODEL, transcrie=transcrie_interval):
    """După live: refolosește ce s-a transcris live (pe bucăți ale recorderului) și transcrie doar restul din brut.mp4."""
    brut = os.path.join(folder, 'brut.mp4')
    total = durata(brut) or 0
    parti = citeste_json(os.path.join(folder, 'sesiune.json')).get('parti') or [{'fisier': 'brut.mp4', 'durata': total}]
    live = citeste_json(os.path.join(folder, 'transcriere_live.json')).get('parti', {})
    segmente, decalaj, din_live = [], 0.0, 0.0
    for p in parti:
        st = live.get(re.sub(r'(_flv)?\.mp4$', '', p['fisier'])) or {}
        gata = min(float(st.get('pana_la', 0.0)), p['durata'])
        segmente += decaleaza([s for s in st.get('segmente', []) if s['end'] <= gata + CONTEXT], decalaj)
        din_live += gata
        if e_momente(folder) and transcrie is transcrie_interval:   # creator cu momente: doar ferestrele fierbinți din rest
            rest = transcrie_ferestre(brut, folder, [dict(x, decalaj=sum(y['durata'] for y in parti[:k])) for k, x in enumerate(parti)],
                                      0.0, decalaj + gata, decalaj + p['durata'], model)
        else:
            rest, _ = transcrie(brut, decalaj + gata, decalaj + p['durata'], model)
        segmente += rest
        decalaj += p['durata']
    segmente.sort(key=lambda s: s['start'])
    return {'model': model, 'durata': total or decalaj, 'din_live': round(din_live, 1), 'segmente': segmente}


def main():
    t0 = time.time()
    if sys.argv[1] == '--live':
        inainte = sum(p['pana_la'] for p in (citeste_json(os.path.join(sys.argv[2], 'transcriere_live.json')).get('parti') or {}).values())
        try:
            stare = transcrie_live(sys.argv[2])
            clipper_dans.fara_sa_cada(clipper_dans.cauta_live, sys.argv[2])
        finally:
            progres(banda="audio")
        gata = sum(p['pana_la'] for p in stare['parti'].values())
        if gata > inainte:
            eveniment(f'📝 transcris live până la {int(gata // 3600)}:{int(gata % 3600 // 60):02d}')
        print(f'live: {gata / 60:.0f} min transcrise', flush=True)
        return
    tinta = sys.argv[1]
    model = sys.argv[2] if len(sys.argv) > 2 else MODEL
    if os.path.isdir(tinta):
        rez, iesire, video = transcrie_sesiune(tinta, model), os.path.join(tinta, 'transcriere.json'), os.path.join(tinta, 'brut.mp4')
        clipper_dans.fara_sa_cada(clipper_dans.cauta_final, tinta)
    else:
        segmente, _ = transcrie_interval(tinta, 0.0, durata(tinta) or 0, model)
        rez = {'model': model, 'durata': durata(tinta) or 0, 'din_live': 0, 'segmente': segmente}
        iesire, video = os.path.splitext(tinta)[0] + '.transcriere.json', tinta
    progres(banda="audio")
    rez['secunde_lucru'] = round(time.time() - t0)
    scrie_json(iesire, rez)
    jurnal(f'transcris {video}: {len(rez["segmente"])} segmente, {rez["durata"]:.0f} s audio '
           f'({rez.get("din_live", 0):.0f} s deja din live) în {rez["secunde_lucru"]} s')


if __name__ == '__main__':
    main()
