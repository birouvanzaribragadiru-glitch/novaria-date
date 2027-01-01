#!/usr/bin/env python3
# Clipperul TikTok — felia 2: din transcriere + chat se face cererea de analiză, iar răspunsul (scris de sarcina
# programată Claude „Clipper TikTok”) se verifică și devine planul de tăiere.
#
# În timpul live-ului (la fiecare ~5 minute transcrise):
#   pregateste_live(folder) -> cerere_live.md      transcrierea de la ultimul apel tăiat până la cât e transcris acum
#   plan_live(folder)       -> plan_live_<n>.json  apelurile deja încheiate, tăiate din bucata care încă se înregistrează
#   Progresul stă în live_stare.json: până unde s-a analizat (gata_pana_la), cererea în așteptare, ce s-a tăiat.
# După live:
#   pregateste(folder)  -> cerere_analiza.md   doar ce n-a fost analizat în timpul live-ului (+ chatul pe minut)
#   plan(folder)        -> plan_taiere.json    apelurile și momentele rămase, cu intervalele exacte de bip
#
# Protecția celor sunați: prenumele și orașul rămân; numele de familie, telefonul, adresa exactă și locul de muncă
# primesc bip și ies din subtitrări. Fiecare dată semnalată de analiză trebuie regăsită în cuvintele transcrierii;
# dacă una nu se regăsește sigur (sau analiza nu e sigură), clipul se face oricum, dar cu un avertisment, și decide
# Lucian pe Telegram (alegerea lui din 30 nov.: „lasă-le toate, decid eu”). Orice șir lung de cifre e bipuit automat.
import difflib, json, os, re, sys, time, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipper_dans  # noqa: E402
from clipper_comun import cfg, citeste_json, creator_al, durata, scrie_json  # noqa: E402

PARTE = re.compile(r'^TK_.+_(\d{4})\.(\d\d)\.(\d\d)_(\d\d)-(\d\d)-(\d\d)(_flv)?\.mp4$')
MOMENTE_MAX = 3
SCOR_MOMENT_LIVE = 8          # în timpul live-ului se taie doar momentele foarte tari (scor 8–10)
SCOR_PRIORITAR = 6            # live marcat „prioritar” de Lucian: se taie de la 6 în sus (le aprobă el), iar analiza finală reia tot live-ul
MOMENTE_PRIORITAR = 20        # Lucian, 8 dec. (Mioara cu Gabriela de la Insula Iubirii): „scoate cât mai multe momente, le aprob eu”
SCOR_MINIM = 8                # Lucian, 2 dec.: 9–10 sunt prima alegere, 8 sunt rezervele cu care se umple topul dacă nu ajung (sub 8 nu se taie; config: scor_minim)
CERERE_LIVE_MINIM = 240       # o cerere nouă de analiză după cel puțin atâtea secunde transcrise în plus
FERESTRE_MAX = 8              # la creatorii cu momente: câte ferestre de interes primește analiza dintr-o cerere
# ce scrie publicul când se întâmplă ceva: râs, șoc, ceartă (cadourile și like-urile NU spun dacă un moment e viral)
REACTII_CHAT = re.compile(r'(😂|🤣|😭|😱|😳|🤯|💀|🤬|😡|haha|hah|=\)\)|lol|ce\?!|ce ai|ce a zis|nu pot|nu se poate|minte|mincinos|'
                          r'mincinoasa|rusine|ceart|bataie|ba |taci|jign|prost|penibil|fake|frate|wtf|omg|doamne)', re.I)
CHAT_PAS = 10                 # secunde: pasul pe care se caută exploziile din chat
CERE_TAP = re.compile(r'(\btap|dati like|dati inim|inimioar|apasati pe ecran|bateti in ecran|like-uri)')
FEREASTRA = 150               # secunde pe fereastră (± 75 în jurul minutului cu cel mai mult interes)
# cuvinte care anunță ceartă, minciună, emoție, șoc, cadouri: triajul local, gratis, înainte de analiza lui Claude
SEMNALE = re.compile(r'(mint|minciun|mincinos|cearta|certat|nu e adevarat|ba da|ba nu|scuze|iarta|plang|lacrim|nu mai pot|'
                     r'nu se poate|ce ai zis|rusine|jign|prost|idiot|nesimtit|taci|pleaca|blochez|raport|ban|tradat|'
                     r'divort|despart|gelos|gelozie|bani|datorie|leu|univers|balena|cadou|multumesc|doamne|incredibil|socat)')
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


def evenimente_chat(folder, sesiune, de_la=0.0, pana_la=1e12):
    """(secunda din brut.mp4, eveniment) pentru tot ce a venit din chat în [de_la, pana_la)."""
    conv = ora_la_video(sesiune)
    try:
        linii = open(os.path.join(folder, 'chat.jsonl'), encoding='utf-8').read().splitlines()
    except OSError:
        return
    for l in linii:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        t = conv(e.get('w', 0))
        if t is not None and de_la <= t < pana_la:
            yield t, e


def e_reactie(text):
    return bool(REACTII_CHAT.search(fara_diacritice(text) + ' ' + text))


def explozii_chat(folder, sesiune, de_la=0.0, pana_la=1e12, segmente=()):
    """Unde explodează chatul (pe câte CHAT_PAS secunde): val de reacții (râs, șoc, ceartă), val de comentarii sau ploaie de
    inimioare. Publicul reacționează la câteva secunde după ce s-a întâmplat ceva, deci momentul e în secundele dinainte.
    Inimioarele cerute de creator („dați tap”, în transcriere cu cel mult 45 s înainte) nu se pun. Comentariile nu apar pe ecran."""
    pas = {}
    for t, e in evenimente_chat(folder, sesiune, de_la, pana_la):
        b = pas.setdefault(int(t // CHAT_PAS), {'r': 0, 'c': 0, 'l': 0, 'ex': []})
        if e.get('tip') == 'com':
            text = ' '.join(str(e.get('text') or '').split())
            b['c'] += 1
            if e_reactie(text):
                b['r'] += 1
                if len(b['ex']) < 3 and len(text) <= 40:
                    b['ex'].append(text.replace('|', '/'))
        elif e.get('tip') == 'like':
            b['l'] += int(e.get('n') or 0)
    if not pas:
        return []
    toate = range(int(de_la // CHAT_PAS), max(pas) + 1)

    def mediana(k):
        v = sorted(pas.get(i, {}).get(k, 0) for i in toate)
        return v[len(v) // 2]
    mr, mc, ml = mediana('r'), mediana('c'), mediana('l')
    cerut = [x['start'] for x in segmente if CERE_TAP.search(norm(x.get('text', '')))]
    rez = []
    for i in sorted(pas):
        b, t = pas[i], i * CHAT_PAS
        if b['r'] >= max(4, 3 * mr + 2):
            ce, fel = f'val de reacții ({b["r"]} în {CHAT_PAS} s)', 'reactii'
        elif b['c'] >= max(8, 3 * mc + 3):
            ce, fel = f'val de comentarii ({b["c"]} în {CHAT_PAS} s)', 'comentarii'
        elif b['l'] >= max(50, 5 * ml) and not any(t - 45 <= c <= t + CHAT_PAS for c in cerut):
            ce, fel = f'ploaie de inimioare (×{b["l"] / max(ml, 1):.0f} față de restul live-ului)', 'inimioare'
        else:
            continue
        if rez and t - rez[-1]['secunda'] <= CHAT_PAS * rez[-1]['pasi'] and rez[-1]['fel'] == fel:
            rez[-1]['pasi'] += 1                          # același val, încă 10 s
            continue
        rez.append({'secunda': float(t), 'fel': fel, 'ce': ce, 'exemple': b['ex'], 'pasi': 1})
    return rez


def marcaj_chat(x):
    ex = f' („{"”, „".join(x["exemple"])}”)' if x['exemple'] else ''
    return f'>>> {x["secunda"]:.0f} | CHAT: {x["ce"]}{ex} — s-a întâmplat ceva în ~3–20 s dinainte'


def chat_pe_minut(folder, sesiune, de_la=0.0, pana_la=1e12):
    minute = {}
    for t, e in evenimente_chat(folder, sesiune, de_la, pana_la):
        m = minute.setdefault(int(t // 60), {'com': 0, 'reactii': 0, 'diamante': 0, 'like': 0, 'privitori': 0, 'exemple': []})
        if e['tip'] == 'com':
            m['com'] += 1
            m['reactii'] += len(REACTII_CHAT.findall(fara_diacritice(e.get('text', '')) + ' ' + e.get('text', '')))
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
def scor_minim():
    return float(cfg().get('scor_minim') or SCOR_MINIM)


def profil(s):
    return creator_al(cont=s.get('cont'), ident=s.get('creator'))


def momente_max(s):
    return int(profil(s).get('momente_max') or MOMENTE_MAX)


def momente_limita(s, folder):
    """Câte momente se taie dintr-un live: din profil, sau MOMENTE_PRIORITAR la un live marcat prioritar."""
    return MOMENTE_PRIORITAR if prioritar(folder) else momente_max(s)


def momente_ramase(s, folder, L):
    """(momente obișnuite, momente care se văd) încă permise la live-ul ăsta; `momente` din live_stare le numără pe toate."""
    vazute = L.get('vazute', 0)
    return (max(0, momente_limita(s, folder) - (L.get('momente', 0) - vazute)), max(0, clipper_dans.limita(s, folder) - vazute))


def ce_cauta_lucian(folder):
    """Ce urmărește Lucian la un live prioritar (textul din fișierul `prioritar`, după primul rând), pus în cererea de analiză."""
    try:
        text = open(os.path.join(folder, 'prioritar'), encoding='utf-8').read().split('\n', 1)[1].strip()
    except (OSError, IndexError):
        return []
    return [f'**Ce urmărește Lucian la live-ul ăsta (mai important decât regulile obișnuite):** {text}', ''] if text else []


def prioritar(folder):
    """Live marcat de Lucian ca foarte bun (fișierul `prioritar` în dosarul sesiunii): atenție sporită și prioritate la postare."""
    return os.path.exists(os.path.join(folder, 'prioritar'))


def prioritar_din_profil(folder, cr):
    """Creator cu „prioritar” în profil (textul = ce urmărește Lucian): fiecare live al lui pornește prioritar.
    Un fișier `prioritar` deja pus în sesiune nu se atinge."""
    cale = os.path.join(folder, 'prioritar')
    if cr.get('prioritar') and not os.path.exists(cale):
        text = cr['prioritar'] if isinstance(cr['prioritar'], str) else ''
        with open(cale, 'w', encoding='utf-8') as f:
            f.write(f'{time.strftime("%Y-%m-%d %H:%M")} — din profilul {cr.get("nume")}: creator prioritar\n{text}\n')


MAX_EPISOD_RETETA = 180       # Lucian, 10 dec.: tot live-ul de gătit al lui Biți montat în cel mult 3 minute


def reteta(s):
    """Creator cu `reteta` în profil (Biți, 10 dec. 2026): live-urile în care gătește se taie pe etapele rețetei, din toată
    transcrierea, nu din ferestrele cu cel mai mult interes."""
    return bool(profil(s).get('reteta'))


RETETA = ('**Live de gătit (Lucian, 10 dec.): aici NU cauți momente virale; asta e mai important decât regulile obișnuite.** '
          'Din tot live-ul faci cel mult 2 `momente`, care sunt episoade montate din mai multe bucăți scurte. '
          '**Episodul 1** = gătitul, de la început până fix înainte să fie gata mâncarea, înainte să se pună la masă: se '
          'termină cu suspans, ca lumea să vrea episodul 2. Pui pe scurt fiecare etapă: ce prepară, ce ingrediente pune, cum '
          f'taie, amestecă, coace sau prăjește. Cel mult {MAX_EPISOD_RETETA} s în total. '
          '**Episodul 2** = masa: mâncarea gata, cum gustă și ce spune el atunci. Mai scurt decât episodul 1, cel mult 120 s. '
          'Biți spune des lucruri doar ca să atragă publicul (vorbă cu chatul, promisiuni, glume): nu te lua după ele, urmărește '
          'ce gătește și ce mănâncă. Fiecare episod are `segmente`: lista bucăților păstrate, `[[început, sfârșit], ...]` în '
          'secunde, în ordine, fiecare de 4–30 s; `start` = începutul primei bucăți, `end` = sfârșitul ultimei; `titlu` începe '
          'cu „Episodul 1 –” sau „Episodul 2 –” și spune ce gătește; `tip` „episod_reteta”; `scor` 8; fără `hook` și fără '
          '`sunete`. Dacă nu gătește deloc în live, nu pune niciun episod. Ai primit toată transcrierea.')


def doar_momente(s):
    """Creatorii fără apeluri (cântăreți, conversații): analiza caută doar momente, pe ferestre triate local."""
    return profil(s).get('tip') == 'momente'


def ferestre_interes(folder, s, segmente, de_la, pana_la, sesiune_chat=None, max_ferestre=None, extra=None):
    """Triajul local, gratis: scor pe minut din cât reacționează publicul (val de comentarii, comentarii cu râs / șoc /
    ceartă), din exploziile din chat (și ploile de inimioare necerute, ca semnal mai slab), din vârfurile de sunet (`extra`:
    țipete, râsete) și din cuvintele-semnal din transcriere. Cadourile nu contează: arată cât dă publicul, nu dacă s-a
    întâmplat ceva de văzut. Întoarce cel mult FERESTRE_MAX intervale."""
    if segmente or pana_la > 1e9:
        pana_la = min(pana_la, max([x.get('end', x['start']) for x in segmente] or [de_la]) + 1)
    chat = {m['minut']: m for m in chat_pe_minut(folder, sesiune_chat or s, de_la, pana_la)}
    minute = range(int(de_la // 60), int(pana_la // 60) + 1)
    vorbe = {}
    for seg in segmente:
        if de_la <= seg['start'] < pana_la:
            m = int(seg['start'] // 60)
            vorbe[m] = vorbe.get(m, 0) + len(SEMNALE.findall(norm(seg['text'])))

    def z(cheie):
        v = [chat.get(m, {}).get(cheie, 0) for m in minute]
        med = sorted(v)[len(v) // 2] if v else 0
        dev = (sum((x - med) ** 2 for x in v) / len(v)) ** 0.5 if v else 0
        return {m: (chat.get(m, {}).get(cheie, 0) - med) / (dev or 1) for m in minute}
    zc, zr = z('com'), z('reactii')
    scor = {m: zc[m] + 1.5 * zr[m] + (extra or {}).get(m, 0) + 1.5 * vorbe.get(m, 0) for m in minute}
    for x in explozii_chat(folder, sesiune_chat or s, de_la, pana_la, segmente):
        m = int(x['secunda'] // 60)
        if m in scor:
            scor[m] += 1.0 if x['fel'] == 'inimioare' else 2.0
    alese = []
    for m in sorted(scor, key=lambda k: -scor[k]):
        if len(alese) >= (max_ferestre or FERESTRE_MAX) or scor[m] <= 0:
            break
        a, b = max(de_la, m * 60 + 30 - FEREASTRA / 2), min(pana_la, m * 60 + 30 + FEREASTRA / 2)
        if all(b <= x or a >= y for x, y in alese):
            alese.append((a, b))
    return sorted(alese)


def despre_creator(s):
    """Rândurile din capul cererii care îi spun analizei despre ce creator și ce format e vorba."""
    p = creator_al(cont=s.get('cont'), ident=s.get('creator'))
    linii = [f"Creator: {p.get('nume')} (id `{p.get('id')}`) · clipurile se postează pe @{p.get('cont_postare')} · "
             f"ghidul SEO: `{p.get('seo')}`"]
    if p.get('format'):
        linii.append(f"Formatul lui: {p['format']}")
    if reteta(s):
        linii.append(f"Caută DOAR `momente` (niciun apel/episod), cel mult {momente_max(s)} pe tot live-ul. {RETETA}")
    elif doar_momente(s):
        linii.append(f"Caută DOAR `momente` (niciun apel/episod), cel mult {momente_max(s)} pe tot live-ul. Ți-am trimis doar "
                     "ferestrele cu cel mai mult interes (triate local după chat, cadouri și cuvinte-cheie), nu tot live-ul.")
    return linii + ['']


def linii_transcriere(folder, s, segmente, de_la, pana_la, sesiune_chat=None):
    """Rândurile de transcriere pentru cerere: tot intervalul (Mioara, apeluri) sau doar ferestrele de interes. Exploziile din
    chat apar printre rânduri (`>>> secunda | CHAT: ...`), după replica la care a reacționat publicul."""
    explozii = explozii_chat(folder, sesiune_chat or s, max(0.0, de_la - 60), pana_la, segmente)

    def bucata(a, b):
        r = [(x['start'], f'{x["start"]:.1f} | ' + re.sub(r' -(?=\w)', '-', x['text'])) for x in segmente if a <= x['start'] < b]
        r += [(x['secunda'] + 0.01, marcaj_chat(x)) for x in explozii if a <= x['secunda'] < b]
        return [l for _, l in sorted(r, key=lambda p: p[0])]
    if not doar_momente(s) or reteta(s):                # rețetele: toată transcrierea, ca să nu scape nicio etapă
        return bucata(de_la - 1, pana_la)
    linii = []
    for k, (a, b) in enumerate(ferestre_interes(folder, s, segmente, de_la, pana_la, sesiune_chat), 1):
        linii.append(f'--- fereastra {k}: secundele {a:.0f}–{b:.0f} ---')
        linii += bucata(a, b)
    return linii


def deja_live(folder):
    """(de unde începe analiza de după live, rândurile despre ce s-a tăiat deja în timpul live-ului, momente rămase)"""
    L = citeste_json(os.path.join(folder, 'live_stare.json'))
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    if not L.get('runde'):
        return 0.0, [], momente_limita(s, folder)
    intact = len(s.get('parti') or []) == L.get('nr_parti', 1)     # lipirea bucăților a mers: aceleași secunde
    de_la = L.get('gata_pana_la', 0.0) if intact and not prioritar(folder) else 0.0   # prioritar: se recitește tot
    linii = [f'- Ep. {a.get("episod") or "?"}: {a.get("prenume") or "?"} (secundele {a["start"]:.0f}–{a["end"]:.0f})'
             for a in L.get('apeluri', [])]
    return de_la, linii, momente_ramase(s, folder, L)[0]


def pregateste(folder):
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    tr = citeste_json(os.path.join(folder, 'transcriere.json'))
    de_la, facute, momente = deja_live(folder)
    linii = [f'# Live @{s.get("cont")} — {timp(tr.get("durata", 0))} înregistrate', ''] + despre_creator(s)
    if prioritar(folder):
        linii += [f'**Lucian: live-ul ăsta e foarte bun și trebuie postat — atenție sporită.** Citește-l cu grijă de la început '
                  f'până la sfârșit, inclusiv partea analizată în timpul live-ului. Ia toate apelurile încheiate cu o reacție sau o '
                  f'replică bună (scor ≥ {SCOR_PRIORITAR}). Lucian vrea cât mai multe momente (le aprobă el, pe rând): ia orice '
                  f'moment cu o reacție, o replică sau o poantă bună (scor ≥ {SCOR_PRIORITAR}), până la {momente}.', '']
        linii += ce_cauta_lucian(folder)
    if facute:
        linii += [f'În timpul live-ului s-au tăiat deja apelurile de mai jos. NU le mai pune în analiză. '
                  f'Transcrierea de aici începe la secunda {de_la:.0f}, de unde n-a mai fost analizată. '
                  f'Momente scurte: cel mult {momente} (restul s-au tăiat deja).', ''] + facute + ['']
    linii += ['Transcriere automată (Whisper, română; are greșeli de auz). Fiecare rând: secunda de început | text.', '']
    linii += linii_transcriere(folder, s, tr.get('segmente', []), de_la, 1e12)
    linii += clipper_dans.cerere(folder, s, 1e12, momente_ramase(s, folder, citeste_json(os.path.join(folder, 'live_stare.json')))[1], final=True)
    chat = [] if doar_momente(s) else chat_pe_minut(folder, s, max(0.0, de_la - 60))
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


SUMA = re.compile(r'^(\d{1,3})?([.,]\d{3})+[.,!?;:]?$')  # „2.000”, „120.000” (Whisper scrie uneori „2” „.000”): sume, nu telefoane
UNITATI = {'lei', 'leu', 'euro', 'eur', 'dolari', 'dolar', 'puncte', 'punct', 'mii', 'mie', 'milioane', 'milion', 'ani',
           'an', 'kg', 'km', 'minute', 'ore', 'zile', 'luni', 'procente', 'la', 'suta', 'sute', 'diamante', 'like', 'likeuri'}


def siruri_de_cifre(lista, de_la, pana_la):
    """Șiruri care arată a număr de telefon (cel puțin 6 cifre spuse la rând) în [de_la, pana_la]: se bipuiesc automat.
    Sumele („2.000”, „120.000 de dolari”) și numerele urmate de o unitate (lei, ani, puncte…) nu sunt telefoane (2 dec.:
    bipul acoperea „Am 2.000 pe live!”)."""
    rez, run = [], []
    for k, c in enumerate(lista):
        if not (de_la <= c['s'] <= pana_la):
            continue
        n = norm(c['w'])
        e_numar = bool(n) and all(p.isdigit() or p in NUMERE for p in n.split())
        if e_numar:
            run.append((k, c))
            continue
        if run:
            rez.append(run)
        run = []
    if run:
        rez.append(run)
    iesire = []
    for r in rez:
        cuv = [c for _, c in r]
        urm = norm(lista[r[-1][0] + 1]['w']) if r[-1][0] + 1 < len(lista) else ''
        urm2 = norm(lista[r[-1][0] + 2]['w']) if r[-1][0] + 2 < len(lista) else ''
        if any(SUMA.match(c['w'].strip()) for c in cuv) or urm in UNITATI or (urm == 'de' and urm2 in UNITATI):
            continue
        cifre = sum(len(re.sub(r'\D', '', c['w'])) or 1 for c in cuv)
        if cifre >= 6 and cuv[-1]['e'] - cuv[0]['s'] < 20:
            iesire.append([cuv[0]['s'], cuv[-1]['e']])
    return iesire


# ------------------------------------------------------------------ verificarea răspunsului -> planul de tăiere
def interval_ok(x, durata):
    return isinstance(x, (int, float)) and 0 <= x <= durata + 1


def segmente_ok(seg, durata):
    """Bucățile unui episod montat (rețetele lui Biți): valide, în ordine, lipite unde se suprapun, cel mult
    MAX_EPISOD_RETETA s în total (dacă trec, fiecare bucată se scurtează în aceeași proporție). None dacă nu e un montaj."""
    if not isinstance(seg, list):
        return None
    b = sorted([float(x[0]), float(x[1])] for x in seg if isinstance(x, (list, tuple)) and len(x) == 2
               and interval_ok(x[0], durata) and interval_ok(x[1], durata) and x[1] - x[0] >= 1)
    lipite = []
    for x, y in b:
        if lipite and x <= lipite[-1][1]:
            lipite[-1][1] = max(lipite[-1][1], y)
        else:
            lipite.append([x, y])
    total = sum(y - x for x, y in lipite)
    if total > MAX_EPISOD_RETETA:
        f = MAX_EPISOD_RETETA / total
        lipite = [[x, round(x + (y - x) * f, 2)] for x, y in lipite]
    return lipite or None


def planifica(tr, an, nr_apel=1, nr_moment=1, momente_max=MOMENTE_MAX, de_la=0.0, prag=None, vazute_max=0):
    """Verifică o analiză față de transcriere: (clipuri, probleme). Numerotarea apelurilor începe la nr_apel;
    apelurile care încep înainte de `de_la` (deja tăiate în timpul live-ului) se lasă deoparte. `vazute_max`: câte momente alese
    pe imagine (dans, atmosferă, acțiune) se taie, pe lângă cele `momente_max` obișnuite."""
    durata = tr.get('durata', 0)
    lista = cuvinte(tr)
    probleme, clipuri = [], []
    apeluri = [a for a in an.get('apeluri', []) if not (isinstance(a.get('start'), (int, float)) and a['start'] < de_la - 30)]
    if len(apeluri) < len(an.get('apeluri', [])):
        probleme.append(f'{len(an["apeluri"]) - len(apeluri)} apeluri erau deja tăiate în timpul live-ului; le-am sărit')
    prag = prag if prag is not None else scor_minim()
    slabe = [x for x in apeluri + an.get('momente', []) if isinstance(x.get('scor'), (int, float)) and x['scor'] < prag]
    if slabe:
        probleme.append(f'{len(slabe)} clipuri sub scorul minim {prag:g}; nu le tai')
    apeluri = [a for a in apeluri if a not in slabe]
    momente = [m for m in an.get('momente', []) if m not in slabe]
    for i, a in enumerate(apeluri, nr_apel):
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
                        'oras': a.get('oras'), 'actiune': a.get('actiune', ''), 'titlu': a.get('titlu', ''), 'scor': a.get('scor'),
                        'hook': hook, 'dezvaluire': a.get('dezvaluire'), 'replici': a.get('replici', []),
                        'bipuri': sorted(bipuri), 'sari': None, 'avertisment': sar, 'descriere': a.get('descriere', ''),
                        'hashtaguri': a.get('hashtaguri', []), 'varf': a.get('varf'), 'sunete': a.get('sunete') or []})
    if vazute_max:
        vazute = [m for m in momente if m.get('tip') in clipper_dans.TIPURI]
        momente = [m for m in momente if m not in vazute][:momente_max] + vazute[:vazute_max]
    for j, m in enumerate(momente[:momente_max + vazute_max], nr_moment):
        seg = segmente_ok(m.get('segmente'), durata)
        if seg:                                       # episod montat din bucăți (Biți): de la prima la ultima bucată
            m = dict(m, start=seg[0][0], end=seg[-1][1])
        elif not (interval_ok(m.get('start'), durata) and interval_ok(m.get('end'), durata) and 8 <= m['end'] - m['start'] <= 90):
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
                if c.get('avertisment'):
                    sar = sar or c['avertisment']
        clipuri.append({'fel': 'moment', 'nr': j, 'start': m['start'], 'end': m['end'], 'prenume': m.get('prenume', ''),
                        'tip': m.get('tip'), 'scor': m.get('scor'), 'test': bool(m.get('test')),
                        'titlu': m.get('titlu', ''), 'hook': None, 'bipuri': sorted(bipuri), 'sari': None, 'avertisment': sar,
                        'descriere': m.get('descriere', ''), 'hashtaguri': m.get('hashtaguri', []), 'varf': m.get('varf'),
                        'sunete': m.get('sunete') or [], 'segmente': seg})
        if m.get('tip') in clipper_dans.TIPURI:       # se vede, nu se aude: fără zoom și efecte peste muzica din live
            clipuri[-1].update(varf=None, sunete=[], ce_se_vede=str(m.get('ce_se_vede') or '')[:160])
    return clipuri, probleme


def plan(folder):
    """Citește analiza.json (de după live), o verifică și scrie plan_taiere.json. Întoarce (plan, probleme)."""
    tr = citeste_json(os.path.join(folder, 'transcriere.json'))
    an = citeste_json(os.path.join(folder, 'analiza.json'))
    L = citeste_json(os.path.join(folder, 'live_stare.json'))
    de_la, _f, momente = deja_live(folder)
    vazute = momente_ramase(citeste_json(os.path.join(folder, 'sesiune.json')), folder, L)[1]
    pr = prioritar(folder)
    clipuri, probleme = planifica(tr, an, len(L.get('apeluri', [])) + 1, L.get('momente', 0) + 1, momente, de_la,
                                  prag=SCOR_PRIORITAR if pr else None, vazute_max=vazute)
    for c in clipuri if pr else []:
        c['prioritar'] = True
    p = {'clipuri': clipuri, 'probleme': probleme}
    scrie_json(os.path.join(folder, 'plan_taiere.json'), p)
    return p, probleme


# ------------------------------------------------------------------ în timpul live-ului
def parti_live(folder):
    """Bucățile înregistrate până acum, în ordine: [{stem, fisier, start, decalaj, durata, in_curs}].
    `decalaj` = secunda din live (și din viitorul brut.mp4) la care începe bucata."""
    fis = {}
    for f in sorted(os.listdir(folder)):
        m = PARTE.match(f)
        if m:
            stem = re.sub(r'(_flv)?\.mp4$', '', f)
            if m.group(7) or stem not in fis:                 # bucata care încă se scrie (_flv) are întâietate
                fis[stem] = (f, m)
    rez, decalaj = [], 0.0
    stems = sorted(fis)
    for i, stem in enumerate(stems):
        f, m = fis[stem]
        start = time.mktime(time.strptime('-'.join(m.groups()[:6]), '%Y-%m-%d-%H-%M-%S'))
        in_curs = bool(m.group(7)) and i == len(stems) - 1
        d = None if in_curs else durata(os.path.join(folder, f))
        if d is None:
            d = max(0.0, time.time() - start)
        rez.append({'stem': stem, 'fisier': f, 'start': start, 'decalaj': round(decalaj, 2), 'durata': round(d, 2), 'in_curs': in_curs})
        decalaj += d
    if not rez:                                           # după live bucățile sunt lipite în brut.mp4: le ia din sesiune
        for p in citeste_json(os.path.join(folder, 'sesiune.json')).get('parti') or []:
            rez.append({'stem': re.sub(r'(_flv)?\.mp4$', '', p['fisier']), 'fisier': 'brut.mp4', 'start': p.get('start', 0),
                        'decalaj': round(decalaj, 2), 'durata': p['durata'], 'in_curs': False})
            decalaj += p['durata']
    return rez


def cronologie_live(folder):
    """Transcrierea live, pe secundele live-ului întreg: {parti, segmente, transcris_pana_la}."""
    parti = parti_live(folder)
    tl = citeste_json(os.path.join(folder, 'transcriere_live.json')).get('parti') or {}
    segmente, pana = [], 0.0
    for p in parti:
        st = tl.get(p['stem']) or {}
        cu = p['decalaj']
        for x in st.get('segmente', []):
            segmente.append(dict(x, start=round(x['start'] + cu, 2), end=round(x['end'] + cu, 2),
                                 cuvinte=[dict(c, s=round(c['s'] + cu, 2), e=round(c['e'] + cu, 2)) for c in x['cuvinte']]))
        if st.get('pana_la'):
            if p['in_curs']:                              # durata bucății în curs e doar estimată după ceas
                p['durata'] = max(p['durata'], float(st['pana_la']))
            pana = cu + min(float(st['pana_la']), p['durata'])
    segmente.sort(key=lambda x: x['start'])
    return {'parti': parti, 'segmente': segmente, 'transcris_pana_la': round(pana, 1)}


def sursa_pentru(parti, a, b):
    """Bucata care conține tot intervalul [a, b] din live, sau None dacă intervalul trece peste o cădere."""
    for p in parti:
        if p['decalaj'] - 0.5 <= a and b <= p['decalaj'] + p['durata'] + 0.5:
            return p
    return None


def pregateste_live(folder, minim=None):
    """Dacă s-au transcris destule secunde noi și nu așteptăm deja un răspuns: scrie cerere_live.md. Întoarce calea sau None."""
    cale_L = os.path.join(folder, 'live_stare.json')
    L = citeste_json(cale_L)
    if L.get('cerere') or os.path.exists(os.path.join(folder, 'cerere_analiza.md')):
        return None
    if reteta(citeste_json(os.path.join(folder, 'sesiune.json'))):
        return None                                   # rețetele: episoadele se montează din tot live-ul, la final
    cr = cronologie_live(folder)
    de_la, pana = L.get('gata_pana_la', 0.0), cr['transcris_pana_la']
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    minim = minim or (CERERE_LIVE_MINIM if prioritar(folder) else float(profil(s).get('interval_analiza') or CERERE_LIVE_MINIM))
    if pana - de_la < minim:
        return None
    nr = L.get('runde', 0) + 1
    linii = [f'# Live @{s.get("cont")} ÎN CURS — cererea {nr}', ''] + despre_creator(s) + [
             f'Live-ul încă merge. E transcris până la secunda {pana:.0f} ({timp(pana)}). Rândurile de mai jos încep la '
             f'secunda {de_la:.0f}, unde s-a terminat analiza de data trecută.',
             f'Pune în `apeluri` DOAR apelurile care s-au încheiat sigur înainte de secunda {pana:.0f} (după ele urmează vorbă cu '
             'chatul sau alt apel). Un apel care încă merge la final NU intră: îl primești întreg data viitoare.',
             f'`gata_pana_la` = secunda până la care ai terminat: începutul apelului neterminat de la final, altfel ~{pana:.0f}.',
             f'Momente scurte (`momente`, cu `scor` 1–10 și `tip`): doar cele foarte tari, cel mult {momente_ramase(s, folder, L)[0]}.']
    if prioritar(folder):
        linii += [f'**Lucian: live-ul ăsta e foarte bun și trebuie postat — atenție sporită:** ia toate apelurile încheiate cu o reacție '
                  f'sau o replică bună (scor ≥ {SCOR_PRIORITAR}). La momente, Lucian vrea cât mai multe (le aprobă el, pe rând): ia orice '
                  f'moment cu o reacție, o replică sau o poantă bună, de la scorul {SCOR_PRIORITAR} în sus, nu doar pe cele foarte tari.', '']
        linii += ce_cauta_lucian(folder)
    if L.get('apeluri'):
        linii += ['', 'Deja tăiate în cererile trecute (nu le repeta):'] + [
            f'- {a.get("prenume") or "?"} (secundele {a["start"]:.0f}–{a["end"]:.0f})' for a in L['apeluri']]
    linii += ['', 'Transcriere automată (Whisper, română; are greșeli de auz). Fiecare rând: secunda de început | text.', '']
    noi = linii_transcriere(folder, s, cr['segmente'], de_la, pana, {'parti': cr['parti']})
    linii += noi
    n = len([x for x in noi if not x.startswith('---')])
    vazute = clipper_dans.cerere(folder, s, pana, momente_ramase(s, folder, L)[1])
    linii += vazute
    if not n and not vazute:
        L['gata_pana_la'] = pana                          # doar liniște: nu deranjăm analiza
        scrie_json(cale_L, L)
        return None
    chat = [] if doar_momente(s) else chat_pe_minut(folder, {'parti': cr['parti']}, de_la, pana)
    if chat:
        linii += ['', '# Chat și cadouri pe minut (date, nu apar pe imagine)', '',
                  'minut | comentarii | diamante | like-uri | privitori | exemple de comentarii']
        linii += [f'{m["minut"]} | {m["com"]} | {m["diamante"]} | {m["like"]} | {m["privitori"]} | '
                  + ' ¦ '.join(x.replace('|', '/') for x in m['exemple']) for m in chat]
    cale = os.path.join(folder, 'cerere_live.md')
    open(cale + '.tmp', 'w', encoding='utf-8').write('\n'.join(linii) + '\n')
    os.replace(cale + '.tmp', cale)
    L.update(cerere={'nr': nr, 'de_la': de_la, 'pana_la': pana, 'la': time.time()}, nr_parti=len(cr['parti']))
    scrie_json(cale_L, L)
    return cale


def plan_live(folder):
    """Aplică analiza_live.json: (calea planului sau None, clipuri, probleme). Avansează gata_pana_la."""
    cale_L = os.path.join(folder, 'live_stare.json')
    L = citeste_json(cale_L)
    cerere = L.get('cerere') or {}
    an = citeste_json(os.path.join(folder, 'analiza_live.json'))
    nr = cerere.get('nr') or L.get('runde', 0) + 1
    for x in ('analiza_live.json', 'cerere_live.md'):       # păstrate pentru verificare, pleacă odată cu înregistrarea
        if os.path.exists(os.path.join(folder, x)):
            os.replace(os.path.join(folder, x), os.path.join(folder, x.replace('live', f'live_{nr}')))
    de_la, pana = cerere.get('de_la', L.get('gata_pana_la', 0.0)), cerere.get('pana_la', 0.0)
    cr = cronologie_live(folder)
    tr = {'durata': cr['transcris_pana_la'], 'segmente': cr['segmente']}
    apeluri = [a for a in an.get('apeluri', []) if isinstance(a.get('end'), (int, float)) and a['end'] <= pana + 5]
    gata = an.get('gata_pana_la')
    if not isinstance(gata, (int, float)) or not (de_la <= gata <= pana + 1):
        gata = max([de_la] + [a['end'] for a in apeluri])
    # un apel care trece peste o cădere a live-ului se taie după live, din brut.mp4
    for a in sorted(apeluri, key=lambda a: a.get('start', 0)):
        if isinstance(a.get('start'), (int, float)) and not sursa_pentru(cr['parti'], a['start'] - 1, a['end'] + 1):
            gata = min(gata, a['start'] - 1)
    apeluri = [a for a in apeluri if isinstance(a.get('start'), (int, float)) and a['end'] <= gata + 1]
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    prag = max(float(profil(s).get('scor_minim') or SCOR_MOMENT_LIVE), scor_minim())
    if prioritar(folder):
        prag = SCOR_PRIORITAR
    momente = sorted([m for m in an.get('momente', []) if (m.get('scor') or 0) >= prag
                      and isinstance(m.get('end'), (int, float)) and m['end'] <= gata + 1], key=lambda m: -(m.get('scor') or 0))
    raman, raman_vazute = momente_ramase(s, folder, L)
    clipuri, probleme = planifica(tr, {'apeluri': apeluri, 'momente': momente}, len(L.get('apeluri', [])) + 1,
                                  L.get('momente', 0) + 1, raman, de_la, prag=SCOR_PRIORITAR if prioritar(folder) else None,
                                  vazute_max=raman_vazute)
    for c in clipuri if prioritar(folder) else []:
        c['prioritar'] = True
    for c in clipuri:
        capete = [c['start'], c['end']] + list(c.get('hook') or [])
        p = sursa_pentru(cr['parti'], min(capete) - 1, max(capete) + 1)
        if p:
            c.update(sursa=p['stem'], decalaj=p['decalaj'])
        else:
            c['sari'] = c.get('sari') or 'trece peste o cădere a live-ului'
    L.setdefault('apeluri', [])
    L['apeluri'] += [{'nr': c['nr'], 'prenume': c.get('prenume', ''), 'start': c['start'], 'end': c['end']}
                     for c in clipuri if c['fel'] == 'apel']
    L['momente'] = L.get('momente', 0) + sum(1 for c in clipuri if c['fel'] == 'moment')
    L['vazute'] = L.get('vazute', 0) + sum(1 for c in clipuri if clipper_dans.limita(s, folder) and c.get('tip') in clipper_dans.TIPURI)
    L.update(gata_pana_la=round(max(de_la, gata), 1), cerere=None, runde=nr, nr_parti=len(cr['parti']))
    scrie_json(cale_L, L)
    if not clipuri:
        return None, [], probleme
    cale = os.path.join(folder, f'plan_live_{nr}.json')
    scrie_json(cale, {'clipuri': clipuri, 'probleme': probleme, 'live': True})
    return cale, clipuri, probleme


if __name__ == '__main__':
    comanda, folder = sys.argv[1], sys.argv[2]
    if comanda == 'pregateste':
        print(pregateste(folder))
    elif comanda == 'plan':
        print(json.dumps(plan(folder), ensure_ascii=False, indent=1))
