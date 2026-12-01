#!/usr/bin/env python3
# Clipperul TikTok — juriul de dimineață (Lucian, 2 dec. 2026: „să le dăm note serios, să știm ce urcă în cele 15”).
# Înainte de topul de la 07:00, sarcina Claude notează împreună toate clipurile care așteaptă, pe 5 criterii,
# comparându-le între ele și cu ce a mers deja pe pagină. Topul ia ordinea notelor juriului, nu scorul din analiză
# (care se dă pe bucăți, în timpul live-ului, fiecare clip singur).
#
#   clipper_juriu.py --pregateste     o planșă cu 4 cadre și transcrierea fiecărui clip + ce a mers la noi
#                                     -> ~/Movies/ClipperTikTok/juriu/<zi>/cerere.json (tipărește calea)
#                                     (rulează cu ~/ClipperTikTok/env/bin/python, care are Whisper)
#   clipper_juriu.py --note [fișier]  verifică notele scrise de sarcină și le pune în info.json (scor_juriu, juriu)
import glob, json, os, re, statistics, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import ACASA, DATE, FFMPEG, citeste_json, creator_al, eveniment, jurnal, scrie_json, trimite  # noqa: E402
from clipper_panou import ORA_IMPARTIRE, la_ora, max_pe_zi  # noqa: E402

ORA_JURIU = 6                       # de la 06:00 sarcina poate face juriul zilei
ASTEPTARE = 45 * 60                 # topul așteaptă notele cel mult până la 07:45, apoi merge pe scorul din analiză
CRITERII = {                        # ponderile notei finale
    'carlig': 0.25,                 # primele 2 secunde opresc scroll-ul
    'poveste': 0.15,                # se înțelege fără context și are final
    'emotie': 0.20,                 # cât de tare e râsul, șocul, cearta, dezvăluirea
    'nume': 0.20,                   # cât de cunoscut e creatorul și cum i-au mers clipurile la noi
    'subiect': 0.20,                # dezvăluiri, declarații tăioase, conflicte reale > battle-uri, cadouri, glume interne
}
PERFORMANTA = os.path.join(ACASA, 'performanta.json')   # statisticile reale ale postărilor (le scrie sarcina, din vidIQ)
POSTARI = os.path.join(ACASA, 'postari.jsonl')
PIATA = os.path.join(ACASA, 'piata.json')               # clipurile care au spart mediana paginilor lor în România (vidIQ, săptămânal)


def zi(acum):
    return time.strftime('%Y-%m-%d', time.localtime(acum))


def dosar(acum):
    return os.path.join(DATE, 'juriu', zi(acum))


def cerere_cale(acum):
    return os.path.join(dosar(acum), 'cerere.json')


def note_cale(acum):
    return os.path.join(dosar(acum), 'note.json')


def candidati(acum):
    """Clipurile care intră în topul de azi: aprobate înainte de 07:00 și încă fără oră de postare."""
    impartire = la_ora(acum, ORA_IMPARTIRE)
    rez = []
    for cale in sorted(glob.glob(os.path.join(DATE, 'de_publicat', '*', 'info.json'))):
        i = citeste_json(cale)
        if i.get('stare') == 'aprobat' and not i.get('publica_la') and (i.get('aprobat_la') or 0) < impartire:
            rez.append((os.path.dirname(cale), i))
    return rez


def de_facut(acum=None):
    """Juriul de azi e de făcut acum: între 06:00 și 07:45, sunt clipuri în așteptare și nu există încă note aplicate."""
    acum = acum or time.time()
    if not la_ora(acum, ORA_JURIU) <= acum < la_ora(acum, ORA_IMPARTIRE) + ASTEPTARE:
        return False
    return not citeste_json(note_cale(acum)).get('aplicat_la') and bool(candidati(acum))


def asteapta(acum=None):
    """Topul de azi mai așteaptă: juriul a început (există cererea), dar notele nu sunt încă aplicate, și nu e trecut de 07:45."""
    acum = acum or time.time()
    return acum < la_ora(acum, ORA_IMPARTIRE) + ASTEPTARE and os.path.exists(cerere_cale(acum)) \
        and not citeste_json(note_cale(acum)).get('aplicat_la')


# ------------------------------------------------------------------ ce a mers la noi (vizualizări reale)
def id_video(link):
    m = re.search(r'/video/(\d+)', link or '')
    return m.group(1) if m else None


def ce_a_mers(acum=None):
    """Vizualizările reale ale postărilor noastre, pe creator și pe tip, plus cele mai bune și cele mai slabe."""
    acum = acum or time.time()
    perf = {str(p.get('id')): p for p in (citeste_json(PERFORMANTA).get('postari') or [])}
    randuri = []
    try:
        linii = open(POSTARI, encoding='utf-8').read().splitlines()
    except OSError:
        linii = []
    for linie in linii:
        try:
            p = json.loads(linie)
        except ValueError:
            continue
        s = perf.get(id_video(p.get('link')) or '')
        if not s or acum - (p.get('postat_la') or acum) < 6 * 3600:      # în primele ore cifrele încă nu spun nimic
            continue
        randuri.append({'creator': p.get('creator'), 'tip': p.get('tip'), 'titlu': p.get('titlu'), 'durata': p.get('durata'),
                        'vizualizari': int(s.get('view_count') or 0), 'distribuiri': int(s.get('share_count') or 0),
                        'aprecieri': int(s.get('like_count') or 0)})

    def pe(cheie):
        g = {}
        for r in randuri:
            g.setdefault(r[cheie] or '?', []).append(r['vizualizari'])
        return sorted(({cheie: k, 'postari': len(v), 'mediana_vizualizari': int(statistics.median(v))} for k, v in g.items()),
                      key=lambda x: -x['mediana_vizualizari'])

    ordonate = sorted(randuri, key=lambda r: -r['vizualizari'])
    return {'postari_masurate': len(randuri), 'actualizat': citeste_json(PERFORMANTA).get('la'),
            'pe_creator': pe('creator'), 'pe_tip': pe('tip'), 'cele_mai_bune': ordonate[:5], 'cele_mai_slabe': ordonate[-5:][::-1]}


# ------------------------------------------------------------------ dosarul juriului
def plansa(clip, iesire, durata):
    """4 cadre într-o imagine: 0,4 s și 1,5 s (cârligul), mijlocul și finalul (înainte de cardul de final)."""
    momente = [0.4, 1.5, max(2.0, durata * 0.5), max(2.5, durata - 2.6)]
    cmd = [FFMPEG, '-y', '-loglevel', 'error']
    for t in momente:
        cmd += ['-ss', f'{t:.2f}', '-i', clip]
    graf = ''.join(f'[{k}:v]scale=270:-2,setsar=1[c{k}];' for k in range(4)) + '[c0][c1][c2][c3]hstack=inputs=4[o]'
    cmd += ['-filter_complex', graf, '-map', '[o]', '-frames:v', '1', '-q:v', '4', iesire]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode or not os.path.exists(iesire):
        raise RuntimeError((r.stderr or 'ffmpeg n-a scris planșa').strip().splitlines()[-1])


def transcriere(clip):
    """Textul clipului (Whisper local). Gol dacă Whisper nu e disponibil."""
    from clipper_transcrie import transcrie_interval
    segmente, _ = transcrie_interval(clip, 0)
    return ' '.join(s['text'] for s in segmente).strip()


def pregateste(acum=None, fa_plansa=plansa, transcrie=transcriere):
    acum = acum or time.time()
    d = dosar(acum)
    os.makedirs(d, exist_ok=True)
    clipuri, probleme = [], []
    for folder, i in candidati(acum):
        ident = os.path.basename(folder)
        clip = os.path.join(folder, 'clip.mp4')
        p = os.path.join(d, ident + '.jpg')
        if not os.path.exists(p):
            try:
                fa_plansa(clip, p, float(i.get('durata') or 30))
            except Exception as e:                           # fără planșă, juriul are doar textul: se notează oricum
                probleme.append(f'{ident}: planșa n-a ieșit ({e})')
                p = None
        if i.get('transcriere_clip') is None:
            try:
                i['transcriere_clip'] = transcrie(clip)
                scrie_json(os.path.join(folder, 'info.json'), i)
            except Exception as e:
                probleme.append(f'{ident}: transcrierea n-a mers ({type(e).__name__})')
        cr = creator_al(ident=i.get('creator')) if i.get('creator') else {}
        clipuri.append({'id': ident, 'creator': i.get('creator'), 'nume_creator': cr.get('nume') or i.get('creator'),
                        'tip': i.get('tip'), 'titlu': i.get('titlu'), 'text_postare': i.get('text'),
                        'durata': i.get('durata'), 'scor_analiza': i.get('scor'), 'episod': i.get('episod'),
                        'parte': i.get('parte'), 'plansa': p, 'transcriere': i.get('transcriere_clip') or ''})
    piata = citeste_json(PIATA)
    cerere = {'zi': zi(acum), 'facut_la': round(acum), 'locuri': max_pe_zi(), 'note': note_cale(acum),
              'criterii': CRITERII, 'ce_merge_in_piata': {'actualizat': piata.get('la'), 'clipuri': (piata.get('clipuri') or [])[:60]},
              'ce_a_mers': ce_a_mers(acum), 'clipuri': clipuri, 'probleme': probleme}
    scrie_json(cerere_cale(acum), cerere)
    return cerere_cale(acum)


# ------------------------------------------------------------------ notele
def nota(n):
    return round(sum(float(n[c]) * w for c, w in CRITERII.items()), 2)


def verifica_note(date, ids):
    """Lista greșelilor din fișierul de note (goală = bun)."""
    greseli, vazute, locuri = [], set(), []
    note = date.get('note') if isinstance(date, dict) else None
    if not isinstance(note, list):
        return ['lipsește lista "note"']
    for n in note:
        ident = n.get('id')
        if ident not in ids:
            greseli.append(f'{ident}: nu e printre clipurile din cerere')
            continue
        if ident in vazute:
            greseli.append(f'{ident}: notat de două ori')
        vazute.add(ident)
        for c in CRITERII:
            v = n.get(c)
            if not isinstance(v, (int, float)) or not 1 <= v <= 10:
                greseli.append(f'{ident}: „{c}” trebuie să fie un număr între 1 și 10')
        if not isinstance(n.get('loc'), int):
            greseli.append(f'{ident}: „loc” trebuie să fie un număr întreg')
        else:
            locuri.append(n['loc'])
        if not str(n.get('motiv') or '').strip():
            greseli.append(f'{ident}: lipsește „motiv”')
    for ident in sorted(set(ids) - vazute):
        greseli.append(f'{ident}: nu are note (fiecare clip din cerere trebuie notat)')
    if sorted(locuri) != list(range(1, len(locuri) + 1)):
        greseli.append('„loc” trebuie să fie 1, 2, 3… fără goluri și fără repetări')
    return greseli


def aplica(cale=None, acum=None, cu_telegram=True):
    """Pune notele în info.json. Întoarce lista greșelilor (goală = aplicate)."""
    acum = acum or time.time()
    cale = cale or note_cale(acum)
    date = citeste_json(cale)
    if date.get('aplicat_la'):
        return []
    din_cerere = {c['id'] for c in citeste_json(cerere_cale(acum)).get('clipuri') or []}
    greseli = verifica_note(date, din_cerere)
    if greseli:
        return greseli
    cand = {os.path.basename(f): (f, i) for f, i in candidati(acum)}
    date['note'] = [n for n in date['note'] if n['id'] in cand]   # între timp anulate sau postate: nu mai contează
    for n in date['note']:
        folder, i = cand[n['id']]
        i['juriu'] = {**{c: n[c] for c in CRITERII}, 'nota': nota(n), 'loc': n['loc'], 'motiv': str(n['motiv']).strip(), 'zi': zi(acum)}
        i['scor_juriu'] = i['juriu']['nota']
        scrie_json(os.path.join(folder, 'info.json'), i)
    date['aplicat_la'] = round(acum)
    scrie_json(note_cale(acum), date)
    ordonate = sorted(date['note'], key=lambda n: (-nota(n), n['loc']))
    jurnal(f'juriul zilei: {len(ordonate)} clipuri notate')
    eveniment(f'🧑‍⚖️ juriul zilei: {len(ordonate)} clipuri notate')
    if cu_telegram:
        cap = max_pe_zi()
        linii = [f'🧑‍⚖️ Juriul zilei a notat {len(ordonate)} clipuri. Intră primele {min(cap, len(ordonate))}:']
        for k, n in enumerate(ordonate, 1):
            if k == cap + 1:
                linii.append(f'— ies din coadă ({len(ordonate) - cap}):')
            i = cand[n['id']][1]
            linii.append(f"{k}. {str(nota(n)).replace('.', ',')} · {i.get('titlu') or n['id']} — {n['motiv']}")
        trimite('\n'.join(linii)[:3900], sunet=False)
    return []


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--pregateste':
        print(pregateste())
    elif len(sys.argv) > 1 and sys.argv[1] == '--note':
        greseli = aplica(sys.argv[2] if len(sys.argv) > 2 else None)
        print('\n'.join(['GREȘELI:'] + greseli) if greseli else 'APLICAT')
        sys.exit(1 if greseli else 0)
    else:
        print(__doc__ or 'folosire: clipper_juriu.py --pregateste | --note [fișier]')


if __name__ == '__main__':
    main()
