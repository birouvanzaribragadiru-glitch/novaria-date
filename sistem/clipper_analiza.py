#!/usr/bin/env python3
# Clipperul TikTok — felia 2: din transcriere + chat se face cererea de analiză, iar răspunsul (analiza.json,
# scris de sarcina programată Claude „Clipper TikTok”) se verifică și devine planul de tăiere.
#
#   pregateste(folder)  -> cerere_analiza.md   (transcrierea compactă, cu secunde, + activitatea din chat pe minut)
#   plan(folder)        -> plan_taiere.json    (apelurile și momentele de tăiat, cu intervalele exacte de bip)
#
# Protecția celor sunați: prenumele și orașul rămân; numele de familie, telefonul, adresa exactă și locul de muncă
# primesc bip și ies din subtitrări. Fiecare dată semnalată de analiză trebuie regăsită în cuvintele transcrierii;
# dacă una nu se regăsește sigur, apelul întreg se sare. Peste asta, orice șir lung de cifre e bipuit automat.
import difflib, json, os, re, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import citeste_json, scrie_json  # noqa: E402

FELURI_PRIVATE = {'nume de familie', 'telefon', 'adresa', 'loc de munca', 'alt identificator'}


# ------------------------------------------------------------------ cuvintele transcrierii
def cuvinte(transcriere):
    """Lista plată de cuvinte {w, s, e}; lipește cratimele dezlipite de Whisper („Spune” + „-mi” -> „Spune-mi”)."""
    rez = []
    for seg in transcriere.get('segmente', []):
        for c in seg.get('cuvinte', []):
            w = c['w'].strip()
            if not w:
                continue
            if rez and (w.startswith('-') or rez[-1]['w'].endswith('-')) and c['s'] - rez[-1]['e'] < 0.6:
                rez[-1] = {'w': rez[-1]['w'] + w, 's': rez[-1]['s'], 'e': c['e']}
            else:
                rez.append({'w': w, 's': c['s'], 'e': c['e']})
    return rez


def fara_diacritice(t):
    t = unicodedata.normalize('NFKD', t.lower())
    return ''.join(ch for ch in t if not unicodedata.combining(ch))


def norm(t):
    return re.sub(r'[^a-z0-9]+', ' ', fara_diacritice(t)).strip()


def timp(sec):
    sec = int(sec)
    return f'{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}'


# ------------------------------------------------------------------ chatul, pe minut, în timpul video-ului
def ora_la_video(sesiune):
    """Funcție: ora exactă (unix) -> secunda din brut.mp4, ținând cont de bucățile lipite (live căzut și reluat)."""
    parti = sesiune.get('parti') or []

    def f(w):
        inainte = 0.0
        for p in parti:
            if p['start'] <= w < p['start'] + p['durata']:
                return inainte + (w - p['start'])
            inainte += p['durata']
        return None
    return f


def chat_pe_minut(folder, sesiune):
    conv = ora_la_video(sesiune)
    minute = {}
    try:
        linii = open(os.path.join(folder, 'chat.jsonl'), encoding='utf-8').read().splitlines()
    except OSError:
        return []
    for l in linii:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        t = conv(e.get('w', 0))
        if t is None:
            continue
        m = minute.setdefault(int(t // 60), {'com': 0, 'diamante': 0, 'like': 0, 'privitori': 0, 'exemple': []})
        if e['tip'] == 'com':
            m['com'] += 1
            if len(m['exemple']) < 6 and len(e.get('text', '')) <= 60:
                m['exemple'].append(e['text'])
        elif e['tip'] == 'cadou':
            m['diamante'] += e.get('diamante', 0)
        elif e['tip'] == 'like':
            m['like'] += e.get('n', 0)
        elif e['tip'] == 'privitori':
            m['privitori'] = max(m['privitori'], e.get('n', 0))
    return [dict(minut=k, **v) for k, v in sorted(minute.items())]


# ------------------------------------------------------------------ cererea de analiză
def pregateste(folder):
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    tr = citeste_json(os.path.join(folder, 'transcriere.json'))
    linii = [f'# Live @{s.get("cont")} — {timp(tr.get("durata", 0))} înregistrate', '',
             'Transcriere automată (Whisper, română; are greșeli de auz). Fiecare rând: secunda de început | text.', '']
    for seg in tr.get('segmente', []):
        text = re.sub(r' -(?=\w)', '-', seg['text'])
        linii.append(f'{seg["start"]:.1f} | {text}')
    chat = chat_pe_minut(folder, s)
    if chat:
        linii += ['', '# Chat și cadouri pe minut (date, nu apar pe imagine)', '',
                  'minut | comentarii | diamante | like-uri | privitori | exemple de comentarii']
        for m in chat:
            linii.append(f'{m["minut"]} | {m["com"]} | {m["diamante"]} | {m["like"]} | {m["privitori"]} | '
                         + ' ¦ '.join(x.replace('|', '/') for x in m['exemple']))
    open(os.path.join(folder, 'cerere_analiza.md'), 'w', encoding='utf-8').write('\n'.join(linii) + '\n')
    return os.path.join(folder, 'cerere_analiza.md')


# ------------------------------------------------------------------ regăsirea datelor private în cuvinte
def gaseste(lista, text, t, fereastra=12.0):
    """Intervalul [s, e] al cuvintelor care spun `text` în jurul secundei t, sau None dacă nu se regăsește sigur."""
    tinta = norm(text).split()
    if not tinta:
        return None
    cand = [i for i, c in enumerate(lista) if abs(c['s'] - t) <= fereastra]
    if not cand:
        return None
    best, scor = None, 0.0
    for i in cand:
        for lung in range(max(1, len(tinta) - 2), len(tinta) + 3):
            bucata = lista[i:i + lung]
            if not bucata:
                continue
            r = difflib.SequenceMatcher(None, ' '.join(tinta), norm(' '.join(c['w'] for c in bucata))).ratio()
            if r > scor:
                best, scor = (bucata[0]['s'], bucata[-1]['e']), r
    return best if scor >= 0.72 else None


NUMERE = set('zero unu una un doi doua trei patru cinci sase sapte opt noua zece unsprezece doisprezece treisprezece '
             'paisprezece cincisprezece saisprezece saptesprezece optsprezece nouasprezece douazeci treizeci '
             'patruzeci cincizeci saizeci saptezeci optzeci nouazeci suta sute'.split())


def siruri_de_cifre(lista, de_la, pana_la):
    """Șiruri care arată a număr de telefon (≥ 6 cifre sau numere spuse la rând) în [de_la, pana_la]: se bipuiesc automat."""
    rez, run = [], []
    for c in lista:
        if not (de_la <= c['s'] <= pana_la):
            continue
        n = norm(c['w'])
        e_numar = bool(n) and all(p.isdigit() or p in NUMERE for p in n.split())
        if e_numar:
            run.append(c)
            continue
        if run:
            rez.append(run)
        run = []
    if run:
        rez.append(run)
    iesire = []
    for r in rez:
        cifre = sum(len(re.sub(r'\D', '', c['w'])) or 1 for c in r)
        if cifre >= 6 and r[-1]['e'] - r[0]['s'] < 20:
            iesire.append([r[0]['s'], r[-1]['e']])
    return iesire


# ------------------------------------------------------------------ verificarea răspunsului -> planul de tăiere
def interval_ok(x, durata):
    return isinstance(x, (int, float)) and 0 <= x <= durata + 1


def plan(folder):
    """Citește analiza.json, o verifică și scrie plan_taiere.json. Întoarce (plan, probleme)."""
    tr = citeste_json(os.path.join(folder, 'transcriere.json'))
    an = citeste_json(os.path.join(folder, 'analiza.json'))
    durata = tr.get('durata', 0)
    lista = cuvinte(tr)
    probleme, clipuri = [], []
    for i, a in enumerate(an.get('apeluri', []), 1):
        eticheta = f'apelul {i} ({a.get("prenume", "?")})'
        if not (interval_ok(a.get('start'), durata) and interval_ok(a.get('end'), durata) and a['end'] - a['start'] >= 20):
            probleme.append(f'{eticheta}: interval greșit')
            continue
        bipuri, sar = [], None
        if a.get('sigur') is False:
            sar = a.get('motiv_nesigur') or 'analiza nu e sigură că poate ascunde datele private'
        for d in a.get('date_personale', []):
            if norm(d.get('fel', '')) not in {norm(x) for x in FELURI_PRIVATE}:
                continue
            g = gaseste(lista, d.get('text', ''), float(d.get('t', a['start'])))
            if g is None:
                sar = sar or f'nu găsesc exact unde se spune „{d.get("fel")}”, deci nu pot pune bipul sigur'
            else:
                bipuri.append([round(g[0] - 0.12, 2), round(g[1] + 0.12, 2)])
        bipuri += [[round(x - 0.12, 2), round(y + 0.12, 2)] for x, y in siruri_de_cifre(lista, a['start'], a['end'])]
        hook = a.get('hook') or [a.get('varf', a['start']), a.get('varf', a['start']) + 3]
        clipuri.append({'fel': 'apel', 'nr': i, 'start': a['start'], 'end': a['end'], 'prenume': a.get('prenume', ''),
                        'oras': a.get('oras'), 'actiune': a.get('actiune', ''), 'titlu': a.get('titlu', ''),
                        'hook': hook, 'dezvaluire': a.get('dezvaluire'), 'replici': a.get('replici', []),
                        'bipuri': sorted(bipuri), 'sari': sar, 'descriere': a.get('descriere', ''),
                        'hashtaguri': a.get('hashtaguri', [])})
    for j, m in enumerate(an.get('momente', [])[:3], 1):
        if not (interval_ok(m.get('start'), durata) and interval_ok(m.get('end'), durata) and 8 <= m['end'] - m['start'] <= 90):
            probleme.append(f'momentul {j}: interval greșit')
            continue
        bipuri, sar = [], None
        for d in m.get('date_personale', []):
            g = gaseste(lista, d.get('text', ''), float(d.get('t', m['start'])))
            if g is None:
                sar = 'o dată privată nu se poate bipui sigur'
            else:
                bipuri.append([round(g[0] - 0.12, 2), round(g[1] + 0.12, 2)])
        # un moment din interiorul unui apel moștenește bipurile apelului
        for c in clipuri:
            if c['fel'] == 'apel' and c['start'] <= m['start'] <= c['end']:
                bipuri += [b for b in c['bipuri'] if b[1] >= m['start'] and b[0] <= m['end']]
                if c['sari']:
                    sar = sar or c['sari']
        bipuri += [[round(x - 0.12, 2), round(y + 0.12, 2)] for x, y in siruri_de_cifre(lista, m['start'], m['end'])]
        clipuri.append({'fel': 'moment', 'nr': j, 'start': m['start'], 'end': m['end'], 'prenume': m.get('prenume', ''),
                        'titlu': m.get('titlu', ''), 'hook': None, 'bipuri': sorted(bipuri), 'sari': sar,
                        'descriere': m.get('descriere', ''), 'hashtaguri': m.get('hashtaguri', [])})
    p = {'clipuri': clipuri, 'probleme': probleme}
    scrie_json(os.path.join(folder, 'plan_taiere.json'), p)
    return p, probleme


if __name__ == '__main__':
    comanda, folder = sys.argv[1], sys.argv[2]
    if comanda == 'pregateste':
        print(pregateste(folder))
    elif comanda == 'plan':
        print(json.dumps(plan(folder), ensure_ascii=False, indent=1))
