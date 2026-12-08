#!/usr/bin/env python3
# Clipperul TikTok — panoul „ce face Mac mini-ul acum”, pentru /acum în Telegram (îl citește sistem.py).
# Doar biblioteca standard (merge și cu Python 3.9 din sistem). Citește direct fișierele, deci e la zi la secundă:
# înregistrarea în curs, transcrierea live, analiza, editarea (cu procent), coada de postare, ultimele întâmplări.
#
#   clipper_panou.py                 tipărește panoul
#   clipper_panou.py --de-lucru      pentru sarcina Claude: ce are de analizat / postat (și notează că a verificat)
#   clipper_panou.py --incep "text"  sarcina Claude anunță ce face acum (apare în panou)
#   clipper_panou.py --gata "text"   sarcina Claude a terminat (rezumatul apare în panou)
import glob, json, os, random, re, subprocess, sys, time

DATE = os.path.expanduser(os.environ.get('CLIPPER_DATE', '~/Movies/ClipperTikTok'))
ACASA = os.path.expanduser(os.environ.get('CLIPPER_ACASA', '~/ClipperTikTok'))
LIVE = os.path.join(DATE, 'live')
PARTE = re.compile(r'^TK_.+_(\d{4})\.(\d\d)\.(\d\d)_(\d\d)-(\d\d)-(\d\d)(_flv)?\.mp4$')
ETAPE = {'pauza': 'live-ul a căzut, aștept o eventuală reluare', 'inregistrat': 'urmează transcrierea finală',
         'transcriere': 'transcriu restul live-ului', 'asteapta_analiza': 'aștept analiza lui Claude (rulează la 10 min)',
         'analizat': 'urmează tăierea', 'taiere': 'tai clipurile de după live', 'trimis': 'clipurile așteaptă decizia ta',
         'eroare': 'a dat eroare (vezi jurnalul)'}


def j(cale):
    try:
        return json.load(open(cale, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def scrie(cale, date):
    tmp = cale + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(date, f, ensure_ascii=False, indent=1)
    os.replace(tmp, cale)


# -------------------------------------------------------------- când se postează (Lucian, 1 dec. 2026)
# Ziua (11:00–23:00) ce aprobi pleacă pe loc. Ce aprobi noaptea așteaptă: de la 10:00 se împarte egal între 11:00 și 23:00
# și primește „publica_la”; sarcina Claude îl programează în vidIQ la ora lui. Părțile aceluiași apel pleacă una după alta.
# Programul zilei (Lucian, 1 dec. 2026): 15 locuri, la orele când TikTok are cel mai mult public, cele mai multe seara
# (studiile mari pe 2026 pun vârful de vizualizări seara, ~18–21; urmează prânzul și dimineața devreme). Ordinea de mai
# jos e de la cel mai bun loc la cel mai slab: cel mai bun clip al zilei ia primul loc. Se poate schimba din config
# (`postare_sloturi`).
SLOTURI = ('20:15', '21:00', '19:30', '21:45', '18:45', '22:30', '18:00', '23:15',
           '13:00', '17:15', '12:15', '13:45', '16:30', '08:45', '08:00')
ORA_IMPARTIRE = 7          # topul zilei se face dimineața, înaintea primului loc
INAINTE = 75 * 60          # un clip programat ajunge la sarcină cu atât înainte (sarcina de zi rulează din oră în oră)
PAUZA = 11 * 60            # între două postări pe același cont trec mereu cel puțin atâtea secunde (Lucian, 1 dec.)
MAX_ZI = 15                # TikTok: ~15 postări prin aplicații în 24 de ore pe cont (spam_risk_too_many_posts la a 16-a)
ZI = 24 * 3600
MARJA = 15 * 60            # la limita pe 24 de ore: postarea apare pe TikTok la câteva minute după ora ei
ABATERE = 10 * 60          # cât se poate muta un loc ca să respecte pauza sau limita
DECALAJ = 5 * 60           # al doilea cont de postare: cu atât înaintea primului, nu în același minut


def pauza_postari():
    return int(float(j(os.path.join(ACASA, 'config.json')).get('postare_pauza_minute') or PAUZA / 60) * 60)


def max_pe_zi():
    return int(j(os.path.join(ACASA, 'config.json')).get('postare_max_zi') or MAX_ZI)


def sloturi():
    return list(j(os.path.join(ACASA, 'config.json')).get('postare_sloturi') or SLOTURI)


def impartirea():
    """(conturile între care se împart clipurile, creatorii care rămân pe contul lor). Lucian, 8 dec. 2026: Mioara și
    episoadele rămân pe @borduratv, celelalte momente se împart cu @romanianlegends, câte 15 pe zi pe fiecare cont.
    Contează doar conturile conectate în Zernio (lista o ține banda în postare_zernio.json)."""
    c = j(os.path.join(ACASA, 'config.json'))
    gata = set(j(os.path.join(DATE, 'postare_zernio.json')).get('conectate') or [])
    conturi = [x for x in (str(y).lstrip('@').lower() for y in c.get('conturi_impartire') or []) if x in gata]
    return conturi, {p.get('id') for p in c.get('creatori') or [] if p.get('cont_fix')}


def la_ora(acum, ora, minut=0):
    t = time.localtime(acum)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, ora, minut, 0, 0, 0, -1))


def locurile_zilei(acum):
    """Momentele locurilor din ziua lui `acum`, de la cel mai bun la cel mai slab."""
    return [la_ora(acum, int(x[:2]), int(x[3:5])) for x in sloturi()]


def cand_pleaca(acum=None):
    """Pentru mesajul de la aprobare: gol ziua (ia primul loc liber din program), altfel când pleacă."""
    acum = acum or time.time()
    loc = locurile_zilei(acum)
    if la_ora(acum, ORA_IMPARTIRE) <= acum < max(loc):
        return ''
    return f"{'azi' if acum < la_ora(acum, ORA_IMPARTIRE) else 'mâine'}, într-unul din cele 15 locuri ale zilei (cele mai multe seara)"


def planifica_postarile(acum=None):
    """Dosarele din coada de postare pe care sarcina le ia acum (pe loc sau programate la „publica_la”).
    Postările merg doar în cele 15 locuri ale zilei (SLOTURI). La 07:00 se face topul: din ce așteaptă, cele mai bune
    după scor iau cele mai bune locuri, restul ies din coadă; ce se aprobă după aceea ia primul loc liber de azi.
    Mereu: cel puțin `pauza_postari()` între postări și cel mult `max_pe_zi()` în orice 24 de ore pe același cont."""
    acum = acum or time.time()
    locuri = locurile_zilei(acum)
    final = max(locuri) + 60
    impartire = la_ora(acum, ORA_IMPARTIRE)
    pauza, cap = pauza_postari(), max_pe_zi()
    ocupat, de_dat, de_pus, amanate = {}, [], [], []
    for cale in sorted(glob.glob(os.path.join(DATE, 'de_publicat', '*', 'info.json'))):
        i = j(cale)
        # ora reală, nu cea din top: pe 4 dec. cinci clipuri de 18:45–21:45 au plecat abia la 22:42–23:03, iar a doua zi
        # TikTok a refuzat a 16-a postare din 24 de ore, deși topul le număra la orele lor (Lucian, 6 dec.)
        t = {'postat': i.get('postat_la'), 'programat': i.get('programat_pentru')}.get(i.get('stare')) or i.get('publica_la')
        if t:
            ocupat.setdefault(i.get('cont'), []).append(t)
        if i.get('stare') != 'aprobat':
            continue
        if i.get('publica_la'):
            if i['publica_la'] <= acum + INAINTE:
                de_dat.append(os.path.dirname(cale))
        elif (i.get('aprobat_la') or 0) >= impartire:
            de_pus.append((cale, i))                  # aprobat după topul de azi: primul loc liber
        else:
            amanate.append((cale, i))                 # intră în topul de dimineață

    def incape(cont, t):
        """Nicio fereastră de 24 de ore care conține t nu are deja `cap` postări ale contului."""
        fer = ZI + MARJA                          # TikTok numără de la ora apariției, cu câteva minute după ora programată
        pts = sorted(x for x in ocupat.get(cont, []) if abs(x - t) < fer)
        inceputuri = [p for p in pts if p <= t] + [q - fer + 1e-3 for q in pts if q > t] + [t]
        return all(sum(1 for p in pts if w <= p < w + fer) < cap for w in inceputuri)

    def loc(cont, t):
        """Primul moment de la t încolo la cel puțin `pauza` de orice altă postare a contului și sub limita pe 24 de ore."""
        while True:
            prea_aproape = [o for o in ocupat.get(cont, []) if abs(t - o) < pauza]
            if prea_aproape:
                t = max(prea_aproape) + pauza
            elif t < final and not incape(cont, t):
                t += 60
            else:
                return t

    def rezerva(g, t0, cont):
        """Orele pentru părțile unui grup pe `cont`, începând de la locul t0, sau None dacă nu încap acolo."""
        ore, t = [], t0
        for cale, i in g:
            t = loc(cont, t)
            if t - t0 > ABATERE * (len(ore) + 1) + pauza * len(ore) or t >= final:
                for o in ore:
                    ocupat[cont].remove(o)
                return None
            ore.append(t)
            ocupat.setdefault(cont, []).append(t)
            t += pauza                                # părțile aceluiași apel, una după alta
        return ore

    impartite, fixi = impartirea()
    libere = {}                                       # fiecare cont are cele 15 locuri ale lui, în ordinea calității

    def locuri_cont(cont):
        """Locurile rămase azi pe cont. Al doilea cont postează cu DECALAJ mai devreme (Bordură la 20:15, celălalt la
        20:10): Lucian, 8 dec., „să nu fie exact în același minut”."""
        if cont not in libere:
            d = DECALAJ * impartite.index(cont) if cont in impartite else 0
            libere[cont] = [t - d for t in locuri if t - d > acum]
        return libere[cont]

    def fix(g):
        return len(impartite) < 2 or g[0][1].get('cont') not in impartite \
            or any(i.get('episod') or i.get('creator') in fixi for _, i in g)

    rezervat = {}                                     # clipurile cu cont fix (Mioara) care își așteaptă locul în topul de azi

    def conturi_pentru(g):
        """Episoadele și creatorii cu cont fix (Mioara) rămân pe contul lor. Celelalte momente merg unde e loc: pe contul
        cu mai puține postări, numărând și ce are Mioara de pus azi (la egalitate, la întâmplare). Lucian, 8 dec.: „să se
        împartă în funcție de cum e nevoie”: o zi cu 7 clipuri ale Mioarei lasă 8 locuri de momente pe Bordură."""
        if fix(g):
            cont = g[0][1].get('cont')
            if cont in impartite and any(i.get('creator') in fixi for _, i in g):
                return [cont] + [c for c in impartite if c != cont]   # Mioara: ce nu încape pe Bordură merge pe celălalt cont
            return [cont]
        return sorted(impartite, key=lambda c: (sum(1 for x in ocupat.get(c, []) if abs(x - acum) < ZI) + rezervat.get(c, 0),
                                                random.random()))

    def pune(g, ordonat=False):
        """Primul loc liber pe primul cont care îl are: (ore) și contul trecut în info, sau None."""
        if fix(g) and rezervat.get(g[0][1].get('cont')):
            rezervat[g[0][1].get('cont')] -= 1
        for cont in conturi_pentru(g):
            if not fix(g) and len(locuri_cont(cont)) <= rezervat.get(cont, 0):
                continue                              # locurile rămase pe cont sunt ale Mioarei
            for t0 in (sorted if ordonat else list)(locuri_cont(cont)):
                ore = rezerva(g, t0, cont)
                if ore:
                    locuri_cont(cont).remove(t0)
                    for _, i in g:
                        i['cont'] = cont
                    return ore
        return None

    def scrie_ora(cale, i, t):
        i['publica_la'] = round(t)
        scrie(cale, i)
        if i['publica_la'] <= acum + INAINTE:
            de_dat.append(os.path.dirname(cale))

    def parti(g):
        return sorted(g, key=lambda x: (x[1].get('parte') or [0])[0])

    def cu_juriu(i):
        return i.get('scor_juriu') is not None

    juriu_azi = any(cu_juriu(i) for _, i in amanate)  # juriul de dimineață (clipper_juriu) a notat clipurile de azi

    def cheie(g):
        return (0 if any(i.get('prioritar') for _, i in g) else 1,) + cheie_nota(g)   # live-urile marcate de Lucian intră primele

    def cheie_nota(g):
        if juriu_azi:                                 # notele juriului; ce n-a ajuns la juriu vine după
            return (0 if any(cu_juriu(i) for _, i in g) else 1, -max(i.get('scor_juriu') or 0 for _, i in g),
                    min((i.get('juriu') or {}).get('loc') or 999 for _, i in g), min(i.get('aprobat_la') or 0 for _, i in g))
        # fără juriu (sarcina n-a rulat): întâi nota de pe imagine, care vede clipul; apoi scorul din analiză, care citește doar textul
        return (0, -max((i.get('scor_imagine') or 0) for _, i in g), -max((i.get('scor') or 0) for _, i in g),
                min(i.get('aprobat_la') or 0 for _, i in g))

    def juriul_lucreaza():
        try:
            import clipper_juriu
            return clipper_juriu.asteapta(acum)
        except Exception:                             # juriul nu poate opri topul
            return False

    if amanate and impartire <= acum < final and not juriul_lucreaza():
        grupe = {}
        for cale, i in amanate:                       # un apel împărțit în părți = un singur loc în program
            grupe.setdefault((i.get('creator'), i['episod']) if i.get('episod') else cale, []).append((cale, i))
        clasate = sorted(grupe.values(), key=cheie)
        for g in clasate:
            if fix(g) and g[0][1].get('cont') in impartite:
                rezervat[g[0][1].get('cont')] = rezervat.get(g[0][1].get('cont'), 0) + 1
        puse, restul = [], []
        for g in clasate:
            g = parti(g)
            ore = pune(g)
            if ore:
                puse.append((g, ore))
            else:
                restul.append(g)
        # episoadele aceluiași creator pleacă în ordinea numerelor: își schimbă între ele orele primite
        pe_creator = {}
        for k, (g, ore) in enumerate(puse):
            if g[0][1].get('episod') and len(g) == 1:
                pe_creator.setdefault((g[0][1].get('creator'), g[0][1].get('cont')), []).append(k)   # orele rămân pe contul lor
        for idx in pe_creator.values():
            ore_sortate = sorted(puse[k][1][0] for k in idx)
            for k, t in zip(sorted(idx, key=lambda k: puse[k][0][0][1]['episod']), ore_sortate):
                puse[k] = (puse[k][0], [t])
        for g, ore in puse:
            for (cale, i), t in zip(g, ore):
                scrie_ora(cale, i, t)
        for g in restul:
            for cale, i in g:
                i.update(stare='expirat', expirat_la=round(acum), motiv_expirat=f'n-a intrat în cele mai bune {cap} ale zilei')
                i.pop('publica_la', None)
                scrie(cale, i)
    for cale, i in sorted(de_pus, key=lambda x: x[1].get('aprobat_la') or 0):
        ore = pune([(cale, i)], ordonat=True)         # aprobat ziua: primul loc liber, în ordinea orelor
        if ore:
            scrie_ora(cale, i, ore[0])
    return de_dat


def ora(ts, sec=False):
    return time.strftime('%H:%M:%S' if sec else '%H:%M', time.localtime(ts)) if ts else '—'


def hm(sec):
    sec = int(max(0, sec or 0))
    return f'{sec // 3600}:{sec % 3600 // 60:02d}'


def durata_text(sec):
    m = int(round(max(0, sec or 0) / 60))
    return f'{m // 60} h {m % 60:02d} min' if m >= 60 else f'{m} min'


def mii(n):
    return f'{int(n):,}'.replace(',', '.')


# ------------------------------------------------------------------ bucăți de informație
def inregistrare(folder, s, acum):
    """Rândurile despre un live în curs (sau căzut de curând)."""
    parti = []
    for f in sorted(os.listdir(folder)):
        m = PARTE.match(f)
        if m:
            parti.append((time.mktime(time.strptime('-'.join(m.groups()[:6]), '%Y-%m-%d-%H-%M-%S')), f))
    gb = sum(os.path.getsize(os.path.join(folder, f)) for _t, f in parti) / 1e9
    start = parti[0][0] if parti else s.get('creat', acum)
    cont = s.get('cont', '?')
    linii = []
    if s.get('etapa') == 'inregistrare':
        cine = f'{s["creator_nume"]} (@{cont})' if s.get('creator_nume') else f'@{cont}'
        linii.append(f'🔴 Înregistrez {cine} din {ora(start)} ({durata_text(acum - start)}) · ' + f'{gb:.1f} GB'.replace('.', ','))
    else:
        linii.append(f'⏸ Live-ul @{cont} s-a oprit la {ora(s.get("oprit"))}; aștept 10 min o reluare · ' + f'{gb:.1f} GB'.replace('.', ','))
    # chatul: comentarii, diamante, privitori (doar numere)
    com = diam = priv = 0
    try:
        for l in open(os.path.join(folder, 'chat.jsonl'), encoding='utf-8'):
            if '"com"' in l:
                com += 1
            elif '"cadou"' in l or '"privitori"' in l:
                e = json.loads(l)
                if e.get('tip') == 'cadou':
                    diam += e.get('diamante', 0)
                elif e.get('tip') == 'privitori':
                    priv = e.get('n', priv)
    except (OSError, ValueError):
        pass
    if com or diam or priv:
        linii.append(f'   💬 {mii(com)} comentarii · 💎 {mii(diam)} diamante' + (f' · 👀 {mii(priv)} acum' if priv else ''))
    tl = j(os.path.join(folder, 'transcriere_live.json')).get('parti') or {}
    transcris = sum(p.get('pana_la', 0) for p in tl.values())
    if transcris:
        ultima = parti[-1] if parti else None
        in_urma = (acum - ultima[0]) - (tl.get(re.sub(r'(_flv)?\.mp4$', '', ultima[1])) or {}).get('pana_la', 0) if ultima else 0
        linii.append(f'📝 Transcris live: {durata_text(transcris)}' + (f' (în urmă cu ~{durata_text(in_urma)})' if in_urma > 90 else ''))
    L = j(os.path.join(folder, 'live_stare.json'))
    if L.get('cerere'):
        c = L['cerere']
        linii.append(f'🧠 Analiză live #{c.get("nr")}: cerută la {ora(c.get("la"))} (până la {hm(c.get("pana_la"))}), '
                     'o face Claude la următoarea rulare')
    elif L.get('runde'):
        linii.append(f'🧠 Analizat live până la {hm(L.get("gata_pana_la"))} ({L["runde"]} runde)')
    taiate = len(L.get('apeluri', []))
    if taiate or L.get('de_taiat'):
        linii.append(f'✂️ Apeluri găsite în live-ul ăsta: {taiate}' + (f' · de tăiat încă: {len(L["de_taiat"])}' if L.get('de_taiat') else ''))
    return linii


def rand_compact(folder, s, acum):
    """Un singur rând pe live, când sunt multe deodată."""
    parti = [f for f in os.listdir(folder) if PARTE.match(f)]
    start = min([time.mktime(time.strptime('-'.join(PARTE.match(f).groups()[:6]), '%Y-%m-%d-%H-%M-%S')) for f in parti] or [acum])
    com = 0
    try:
        com = sum(1 for l in open(os.path.join(folder, 'chat.jsonl'), encoding='utf-8') if '"com"' in l)
    except OSError:
        pass
    L = j(os.path.join(folder, 'live_stare.json'))
    nume = s.get('creator_nume') or '@' + str(s.get('cont'))
    semn = '🔴' if s.get('etapa') == 'inregistrare' else '⏸'
    return (f'{semn} {nume[:18]} · {durata_text(acum - start)} · 💬 {mii(com)}'
            + (f' · ✂️ {len(L.get("apeluri", [])) + L.get("momente", 0)}' if L.get('runde') else ''))


def lucru_acum(st, acum):
    """Ce face acum fiecare bandă: audio (transcriere) și video (editare), cu procent unde se poate."""
    linii = [lucru_banda(st, acum, b) for b in ('video', 'audio')]
    linii = [x for x in linii if x]
    return '\n'.join(linii) if linii else '💤 Acum: nimic greu (aștept)'


def lucru_banda(st, acum, banda):
    p = j(os.path.join(DATE, f'progres_{banda}.json'))
    lucru = next((x for x in st.get('lucrari') or [] if x.get('banda') == banda), None) or {}
    proaspat = p and acum - p.get('la', 0) < 1800
    if proaspat and p.get('fel') == 'editare':
        procent = ''
        try:
            text = open(os.path.join(DATE, 'progres_ffmpeg.txt'), encoding='utf-8').read()
            us = [int(x) for x in re.findall(r'out_time_us=(\d+)', text)]
            if us and p.get('total'):
                procent = f' · {min(99, int(us[-1] / 1e6 / p["total"] * 100))}%'
        except (OSError, ValueError):
            pass
        nume = (f'Ep. {p["episod"]} ' if p.get('episod') else '') + f'„{p.get("text", "")}”'
        return f'⚙️ Acum: editez {nume}{procent}'
    if proaspat and p.get('fel', '').startswith('transcriere'):
        if p['fel'] == 'transcriere_live':
            return f'⚙️ Acum: transcriu live bucata {hm(p.get("de_la"))}–{hm(p.get("pana_la"))}'
        return f'⚙️ Acum: transcriu după live, {hm(p.get("de_la"))} din {hm(p.get("total"))}'
    if lucru.get('fel') and acum - st.get('actualizat', 0) < 300:
        fel = {'transcriere_live': 'transcriere live', 'taiere_live': 'editare', 'taiere': 'editare după live',
               'rerandare': 'refac un clip cu numărul corect'}.get(lucru['fel'], lucru['fel'])
        return f'⚙️ Acum: {fel} {lucru.get("text", "")}'.rstrip() + f' (de la {ora(lucru.get("de_la"))})'
    return None


def postare(acum):
    linii = []
    coada, postate, erori, programate = [], [], [], []
    for cale in glob.glob(os.path.join(DATE, 'de_publicat', '*', 'info.json')):
        i = j(cale)
        nume = (f'Ep. {i["episod"]}' if i.get('episod') else '') or f'„{(i.get("titlu") or "?")[:28]}”'
        if i.get('parte'):
            nume += f' ({i["parte"][0]}/{i["parte"][1]})'
        if i.get('stare') == 'aprobat':
            coada.append((i.get('episod') or 10 ** 6, i.get('aprobat_la', 0), nume))
        elif i.get('stare') == 'postat':
            postate.append((i.get('postat_la') or i.get('anuntat') or 0, nume))
        elif i.get('stare') == 'eroare':
            erori.append((i.get('anuntat') or 0, nume, i.get('eroare', '')))
        elif i.get('stare') == 'programat':
            programate.append((i.get('programat_pentru') or 0, nume))
    sarcina = j(os.path.join(DATE, 'sarcina.json'))
    if coada:
        linii.append(f'📤 De postat: {len(coada)} (' + ', '.join(x[2] for x in sorted(coada)) + ')')
    if programate:
        linii.append('🕒 Programate pe TikTok: ' + ', '.join(f'{n} la {ora(t)}' for t, n in sorted(programate)))
    azi = [x for x in postate if time.localtime(x[0])[:3] == time.localtime(acum)[:3]]
    if postate:
        ultima = max(postate)
        linii.append(f'✅ Postate azi: {len(azi)} · ultimul {ultima[1]} la {ora(ultima[0])}')
    for _t, n, e in sorted(erori)[-2:]:
        linii.append(f'⚠️ Postarea {n} n-a mers: {e[:80]}')
    if sarcina.get('lucreaza') and acum - sarcina.get('din', 0) < 1800 and not sarcina.get('terminat', 0) > sarcina.get('din', 0):
        linii.append(f'🤖 Claude lucrează acum: {sarcina["lucreaza"][:90]}')
    elif sarcina.get('verificat'):
        linii.append(f'🤖 Claude a verificat ultima dată la {ora(sarcina["verificat"])}'
                     + (f' · {sarcina["rezumat"][:80]}' if sarcina.get('rezumat') and acum - sarcina.get('terminat', 0) < 3600 else ''))
    return linii


def sistem():
    parti = []
    try:
        st = os.statvfs(DATE)
        parti.append(f'💾 {st.f_bavail * st.f_frsize / 1e9:.0f} GB liberi')
    except OSError:
        pass
    try:
        r = subprocess.run(['/usr/bin/memory_pressure', '-Q'], capture_output=True, text=True, timeout=5)
        m = re.search(r'(\d+)%', r.stdout)
        if m:
            parti.append(f'RAM liber {m.group(1)}%')
    except (OSError, subprocess.TimeoutExpired):
        pass
    parti.append(f'încărcare {os.getloadavg()[0]:.1f}'.replace('.', ','))
    return ' · '.join(parti)


def text_panou(acum=None):
    acum = acum or time.time()
    st = j(os.path.join(DATE, 'stare_clipper.json'))
    linii = [f'🖥 Mac mini acum · {ora(acum, True)}', '']
    live, dupa = [], []
    try:
        foldere = sorted(os.listdir(LIVE))
    except OSError:
        foldere = []
    for f in foldere:
        folder = os.path.join(LIVE, f)
        s = j(os.path.join(folder, 'sesiune.json'))
        if s.get('etapa') in ('inregistrare', 'pauza'):
            live.append((folder, s))
        elif s.get('etapa') and s.get('etapa') != 'gata':
            dupa.append(f'• @{s.get("cont")} din {f[8:10]}.{f[5:7]}: {ETAPE.get(s["etapa"], s["etapa"])}')
    if len(live) > 4:                                     # multe live-uri: un rând fiecare, ca să încapă într-un mesaj
        linii.append(f'🎥 {len(live)} live-uri înregistrate acum:')
        linii += [rand_compact(folder, s, acum) for folder, s in live]
    elif live:
        for folder, s in live:
            linii += inregistrare(folder, s, acum)
    else:
        offline = [c for c, v in (st.get('conturi') or {}).items() if not v.get('eroare')]
        cu_eroare = [c for c, v in (st.get('conturi') or {}).items() if v.get('eroare')]
        linii.append('⚪️ Niciun live acum' + (f' (verific @{", @".join(offline)} la 90 s)' if offline else ''))
        if cu_eroare:
            linii.append(f'⚠️ Nu pot verifica: @{", @".join(cu_eroare)}')
    linii.append(lucru_acum(st, acum))
    if dupa:
        linii += ['', 'După live:'] + dupa
    pst = postare(acum)
    if pst:
        linii += [''] + pst
    if st.get('actualizat') and acum - st['actualizat'] > 600:
        linii += ['', f'⚠️ Clipperul nu și-a mai scris starea din {ora(st["actualizat"])}: poate s-a oprit.']
    linii += ['', sistem()]
    try:
        ev = [json.loads(l) for l in open(os.path.join(DATE, 'activitate.jsonl'), encoding='utf-8').read().splitlines()[-8:] if l.strip()]
    except (OSError, ValueError):
        ev = []
    if ev:
        linii += ['', 'Ultimele:'] + [f'{ora(e["w"])} {e["text"]}' for e in reversed(ev)]
    return '\n'.join(linii)[:3900]


# ------------------------------------------------------------------ pentru sarcina Claude
def la_api(cerere):
    """Cererea o face API-ul de pe Mini (`analiza_prin: api`): sarcina n-o mai ia, decât dacă API-ul renunță."""
    try:
        import clipper_api
        return clipper_api.la_api(cerere)
    except Exception:                                     # fără API: totul rămâne sarcinii
        return False


def posteaza_mini():
    """Postarea o face Mini-ul prin Zernio (config `postare_prin: zernio` și contul găsit acolo); altfel, sarcina, prin vidIQ."""
    return j(os.path.join(ACASA, 'config.json')).get('postare_prin') == 'zernio' \
        and j(os.path.join(DATE, 'postare_zernio.json')).get('ok') is True


def de_lucru():
    live, finale, postat = [], [], []
    for cale in sorted(glob.glob(os.path.join(LIVE, '*', 'sesiune.json'))):
        folder = os.path.dirname(cale)
        s = j(cale)
        if os.path.exists(os.path.join(folder, 'cerere_live.md')) and not os.path.exists(os.path.join(folder, 'analiza_live.json')) \
                and not os.path.exists(os.path.join(folder, 'cerere_analiza.md')) and not la_api(os.path.join(folder, 'cerere_live.md')):
            live.append(folder)
        if s.get('etapa') == 'asteapta_analiza' and os.path.exists(os.path.join(folder, 'cerere_analiza.md')) \
                and not os.path.exists(os.path.join(folder, 'analiza.json')) and not la_api(os.path.join(folder, 'cerere_analiza.md')):
            finale.append(folder)
    # Lucian, 7 dec. 2026: renunțăm complet la juriu, învățare, evaluare (cu propunerile) și la verificarea programărilor.
    # Sarcina Claude (din abonament) rămâne doar rezerva analizei și a verificării pe imagine, când API-ul cade.
    verificat, juriu, invatare, evaluare, propuneri = [], [], False, [], []
    postat = planifica_postarile()
    if posteaza_mini():                                   # postează Mini-ul, prin Zernio (Lucian, 4 dec.): sarcina nu mai are treabă
        postat = []
    sarcina = j(os.path.join(DATE, 'sarcina.json'))
    sarcina['verificat'] = time.time()
    try:
        scrie(os.path.join(DATE, 'sarcina.json'), sarcina)
    except OSError:
        pass
    print('ANALIZA_LIVE', live)
    print('ANALIZA_FINALA', finale)
    print('DE_POSTAT', postat)
    print('DE_VERIFICAT', verificat)
    print('INVATARE', ['da'] if invatare else [])
    print('JURIU', juriu)
    vizual = [c for c in sorted(glob.glob(os.path.join(DATE, 'vizual', '*.json'))) if 'ok' not in j(c) and not j(c).get('expirat_la')
              and not (la_api(c) and not j(c).get('api_esuat'))]   # Lucian, 4 dec.; pe API o face Mini-ul
    print('VIZUAL', vizual)
    print('EVALUARE', evaluare)
    print('PROPUNERI_APROBATE', propuneri)
    if not (live or finale or postat or verificat or invatare or evaluare or propuneri or juriu or vizual):
        print('NIMIC')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--de-lucru':
        de_lucru()
    elif len(sys.argv) > 2 and sys.argv[1] in ('--incep', '--gata'):
        x = j(os.path.join(DATE, 'sarcina.json'))
        if sys.argv[1] == '--incep':
            x.update(lucreaza=sys.argv[2][:200], din=time.time())
        else:
            x.update(rezumat=sys.argv[2][:200], terminat=time.time(), verificat=time.time())
        scrie(os.path.join(DATE, 'sarcina.json'), x)
    else:
        print(text_panou())
