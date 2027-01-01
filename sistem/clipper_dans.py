#!/usr/bin/env python3
# Clipperul TikTok — momentele care se văd, nu se aud (Lucian, 1 ian. 2027): dans, atmosferă incendiară, acțiune, meciuri în
# care dansează amândoi. Analiza citește transcrierea, deci pe astea nu le vedea deloc.
#
# Doar la creatorii cu `dans: true` în profil (config.json):
#   1. local, gratis: cât se mișcă imaginea pe fiecare secundă (și pe jumătăți: într-un meci, adversarul e în dreapta), cât de
#      regulat e ritmul muzicii și dacă a reacționat chatul -> cele mai vii ferestre de 30 s, fiecare cu o planșă de 8 cadre
#   2. planșele pleacă odată cu cererea de analiză obișnuită, iar Claude alege: `tip` dans / atmosfera / actiune + ce se vede
#      (după un live de Revelion și montajul „POV: tot TikTok-ul de Revelion”)
#   3. clipul se taie dintr-o bucată (fără scos pauze, zoom sau efecte peste muzică) și așteaptă mereu butonul lui Lucian
# Progresul stă în <live>/dans.json: {pana_la, candidati: [...]}; planșele în <live>/dans/.
import os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import (ACASA, FFMPEG, JURNAL, LIVE, citeste_json, creator_al, durata, este_flv, flv_cu_parametri,  # noqa: E402
                           jurnal, scrie_json, trimite)

TIPURI = ('dans', 'atmosfera', 'actiune', 'pov')   # pov = montaj din bucăți scurte, de Revelion
CADRE_PE_S = 4
LAT, INALT = 72, 128          # mișcarea se măsoară pe o imagine mică, alb-negru
FEREASTRA = 30                # secunde pe fereastră (și pe planșă)
PAS = 5
MISCARE_MIN = 2.5             # sub atât stă și vorbește; pragul e jos intenționat: alege Claude, pe planșe
BUCATA = 300                  # pe bucăți de 5 minute, ca memoria să rămână mică (Mini-ul are 8 GB, iar Whisper e încărcat)
FERESTRE_PE_BUCATA = 2
BUCATA_LIVE_MIN = 300         # în timpul live-ului, din 5 în 5 minute, ca transcrierea
PLANSE_CERERE, PLANSE_PRIORITAR = 6, 20
CLIPURI_LIVE, CLIPURI_PRIORITAR = 4, 10
CADRE_PLANSA = 8


def are(s):
    """Creatorul sesiunii are căutarea pe imagine pornită (`dans` în profil)."""
    return bool(creator_al(cont=s.get('cont'), ident=s.get('creator')).get('dans'))


def limita(s, folder):
    """Câte clipuri de felul ăsta se taie dintr-un live, pe lângă momentele obișnuite."""
    from clipper_analiza import prioritar
    return 0 if not are(s) else CLIPURI_PRIORITAR if prioritar(folder) else CLIPURI_LIVE


def stare(folder):
    return citeste_json(os.path.join(folder, 'dans.json')) or {'pana_la': 0.0, 'candidati': []}


def ocazie(s):
    """„Revelion 2027” pentru un live pornit între 31 dec., ora 12, și 2 ian., ora 6; altfel None."""
    t = time.localtime(s.get('creat') or 0)
    if t.tm_mon == 12 and t.tm_mday == 31 and t.tm_hour >= 12:
        return f'Revelion {t.tm_year + 1}'
    if t.tm_mon == 1 and (t.tm_mday == 1 or (t.tm_mday == 2 and t.tm_hour < 6)):
        return f'Revelion {t.tm_year}'
    return None


# ------------------------------------------------------------------ 1. triajul local
def miscare(cale, de_la, pana_la):
    """Cât se mișcă imaginea, pe secundă: [[stânga, dreapta], ...]. Din fiecare cadru se scade luminozitatea medie (luminile care
    pâlpâie nu sunt mișcare), iar pe secundă se ia mediana (o schimbare bruscă de cadru nu e dans)."""
    import numpy as np
    r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-ss', f'{de_la:.3f}', '-t', f'{pana_la - de_la:.3f}', '-i', cale,
                        '-an', '-vf', f'fps={CADRE_PE_S},scale={LAT}:{INALT}:flags=area,format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True)
    x = np.frombuffer(r.stdout, np.uint8)
    sec = len(x) // (LAT * INALT) // CADRE_PE_S
    if not sec:
        return np.zeros((0, 2))
    x = x[:sec * CADRE_PE_S * LAT * INALT].reshape(-1, INALT, LAT).astype(np.float32)
    x -= x.mean(axis=(1, 2), keepdims=True)
    d = abs(np.diff(x, axis=0, prepend=x[:1]))
    jumatati = np.stack([d[:, :, :LAT // 2].mean(axis=(1, 2)), d[:, :, LAT // 2:].mean(axis=(1, 2))], axis=1)
    return np.median(jumatati.reshape(sec, CADRE_PE_S, 2), axis=1)


def ritm(a):
    """Cât de regulat bate sunetul (0–1), între 60 și 180 de bătăi pe minut: muzica de dans iese mult peste vorbă."""
    import numpy as np
    cadre = a[:len(a) // 320 * 320].reshape(-1, 320)      # 50 pe secundă
    if len(cadre) < 250:
        return 0.0
    atac = np.maximum(0, np.diff(np.log10((cadre ** 2).mean(axis=1) + 1e-7)))
    atac -= atac.mean()
    c = np.correlate(atac, atac, 'full')[len(atac) - 1:]
    return float(np.clip(c[16:51].max() / c[0], 0, 1)) if c[0] > 0 else 0.0


def ferestre(m, ritm_la, chat_la):
    """Ferestrele de FEREASTRA secunde în care mișcarea ține (nu o singură tresărire), cele mai vii întâi, fără suprapuneri.
    `m` = miscare(); `ritm_la(i)` și `chat_la(i)` = ritmul și reacția chatului în fereastra care începe la secunda i."""
    import numpy as np
    viu = m.max(axis=1) if len(m) else np.zeros(0)
    toate = []
    for i in range(0, len(viu) - FEREASTRA + 1, PAS):
        w = viu[i:i + FEREASTRA]
        if float(np.percentile(w, 40)) >= MISCARE_MIN:    # în cel puțin 60% din fereastră
            toate.append([float(w.mean()), i])
    toate.sort(key=lambda x: (-x[0], x[1]))
    rez = []
    for v, i in toate:
        if len(rez) >= FERESTRE_PE_BUCATA:
            break
        if all(abs(i - x['i']) >= FEREASTRA for x in rez):
            rez.append({'i': i, 'miscare': v, 'ritm': ritm_la(i), 'chat': chat_la(i),
                        'stanga': float(m[i:i + FEREASTRA, 0].mean()), 'dreapta': float(m[i:i + FEREASTRA, 1].mean())})
    for x in rez:
        x['scor'] = x['miscare'] * (1 + x['ritm']) * (1.25 if x['chat'] else 1)
    return sorted(rez, key=lambda x: x['i'])


def plansa(cale, de_la, iesire):
    """8 cadre din fereastra de FEREASTRA secunde, în ordine, câte 4 pe rând."""
    cmd = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-y']
    for k in range(CADRE_PLANSA):
        cmd += ['-ss', f'{de_la + (k + 0.5) * FEREASTRA / CADRE_PLANSA:.2f}', '-i', cale]
    graf = ''.join(f'[{k}:v]scale=200:356:force_original_aspect_ratio=decrease,pad=200:356:(ow-iw)/2:(oh-ih)/2,setsar=1[c{k}];'
                   for k in range(CADRE_PLANSA))
    graf += '[c0][c1][c2][c3]hstack=inputs=4[r0];[c4][c5][c6][c7]hstack=inputs=4[r1];[r0][r1]vstack[o]'
    r = subprocess.run(cmd + ['-filter_complex', graf, '-map', '[o]', '-frames:v', '1', '-q:v', '4', iesire], capture_output=True, text=True)
    if r.returncode or not os.path.exists(iesire):
        raise RuntimeError((r.stderr or 'ffmpeg n-a scris planșa').strip().splitlines()[-1])


def capat_flv(cale):
    """Secunda până la care e scris un FLV care încă se înregistrează (de la primul cadru), citind doar antetele."""
    prim = ultim = None
    with open(cale, 'rb') as f:
        f.seek(int.from_bytes(f.read(9)[5:9], 'big') + 4)
        while True:
            h = f.read(13)
            if len(h) < 13:
                break
            if h[0] in (8, 9) and h[12] != 0:             # antetele AVC/AAC (al doilea octet 0) au timpul 0
                ultim = int.from_bytes(h[4:7], 'big') | (h[7] << 24)
                prim = ultim if prim is None else prim
            f.seek(int.from_bytes(h[1:4], 'big') + 2, 1)  # restul tagului și mărimea lui
    return (ultim - prim) / 1000 if prim is not None else 0.0


def cauta(folder, cale, decalaj, pana_la, sesiune_chat):
    """Caută ferestrele vii din [unde a rămas, pana_la) (secundele live-ului) în fișierul care începe la `decalaj` și le
    adaugă în dans.json. O bucată FLV a live-ului în curs se citește dintr-o felie cu parametrii video buni."""
    from clipper_analiza import explozii_chat
    from clipper_transcrie import audio
    D = stare(folder)
    os.makedirs(os.path.join(folder, 'dans'), exist_ok=True)
    de_la = max(float(D['pana_la']), decalaj)
    while pana_la - de_la >= FEREASTRA:
        b = min(pana_la, de_la + BUCATA)
        sursa, zero, felie = cale, decalaj, None          # secunda din live = zero + secunda din `sursa`
        if este_flv(cale):
            felie = os.path.join(folder, 'dans', 'felie.flv')
            inceput = max(de_la - decalaj, 5.0)           # la începutul live-ului, primul cadru-cheie vine după primul sunet
            k = flv_cu_parametri(cale, felie, de_la=inceput, pana_la=b - decalaj)
            if k is None:                                 # poate fișierul e doar puțin în urma ceasului: până unde e scris
                scris = decalaj + capat_flv(cale)
                if FEREASTRA <= scris - de_la < b - de_la:
                    pana_la = b = scris
                    k = flv_cu_parametri(cale, felie, de_la=inceput, pana_la=b - decalaj)
            if k is None:                                 # ceasul live-ului sare: restul se caută după live, în brut.mp4
                D['dupa_live'] = True
                scrie_json(os.path.join(folder, 'dans.json'), D)
                break
            sursa, zero = felie, decalaj + k
            de_la = max(de_la, zero)
        try:
            m = miscare(sursa, de_la - zero, b - zero)
            if len(m) < FEREASTRA:
                break
            chat = [x['secunda'] for x in explozii_chat(folder, sesiune_chat, de_la, b)]
            gasite = ferestre(m, lambda i: ritm(audio(sursa, de_la - zero + i, FEREASTRA)),
                              lambda i: any(de_la + i <= t <= de_la + i + FEREASTRA + 15 for t in chat))
            for x in gasite:
                start = de_la + x.pop('i')
                nume = f'dans/{int(start):06d}.jpg'
                try:
                    plansa(sursa, start - zero, os.path.join(folder, nume))
                except RuntimeError as e:
                    jurnal(f'{os.path.basename(folder)}: planșa de la secunda {start:.0f} n-a ieșit: {e}')
                    continue
                D['candidati'].append(dict({k: round(v, 2) if isinstance(v, float) else v for k, v in x.items()},
                                           start=round(start, 1), end=round(start + FEREASTRA, 1), plansa=nume))
        finally:
            if felie and os.path.exists(felie):
                os.remove(felie)
        de_la = b if len(m) >= b - de_la - 5 else de_la + len(m)   # fișierul live poate avea mai puțin decât arată ceasul
        D['pana_la'] = round(de_la, 1)
        scrie_json(os.path.join(folder, 'dans.json'), D)
    return D


def cauta_live(folder):
    """În timpul live-ului, după fiecare rundă de transcriere."""
    from clipper_analiza import parti_live
    if not are(citeste_json(os.path.join(folder, 'sesiune.json'))) or stare(folder).get('dupa_live'):
        return
    parti = parti_live(folder)
    for p in parti:
        sfarsit = p['decalaj'] + p['durata'] - (20 if p['in_curs'] else 0)
        if sfarsit - max(stare(folder)['pana_la'], p['decalaj']) >= (BUCATA_LIVE_MIN if p['in_curs'] else FEREASTRA):
            cauta(folder, os.path.join(folder, p['fisier']), p['decalaj'], sfarsit, {'parti': parti})


def cauta_final(folder):
    """După live: ce n-a fost căutat încă, din brut.mp4."""
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    if not are(s):
        return
    L = citeste_json(os.path.join(folder, 'live_stare.json'))
    if L.get('runde') and len(s.get('parti') or []) != L.get('nr_parti', 1):   # bucățile s-au lipit altfel: alte secunde
        scrie_json(os.path.join(folder, 'dans.json'), {'pana_la': 0.0, 'candidati': []})
    brut = os.path.join(folder, 'brut.mp4')
    cauta(folder, brut, 0.0, durata(brut) or 0, s)


def fara_sa_cada(cautare, folder):
    """Căutarea pe imagine nu are voie să strice transcrierea: o eroare rămâne în jurnal."""
    try:
        cautare(folder)
    except Exception as e:
        jurnal(f'{os.path.basename(folder)}: căutarea dansului a dat eroare: {type(e).__name__}: {e}')


# ------------------------------------------------------------------ 2. ce primește analiza
def cerere(folder, s, pana_la, raman, final=False):
    """Rândurile din cererea de analiză despre ce se vede, cu planșele încă nejudecate (marcate cu runda cererii). O planșă dintr-o
    cerere la care n-a venit răspuns intră și în următoarea; după un live prioritar (`final`) se revăd toate, ca transcrierea."""
    from clipper_analiza import prioritar
    if not are(s) or raman <= 0:
        return []
    runda = citeste_json(os.path.join(folder, 'live_stare.json')).get('runde', 0) + 1
    D = stare(folder)
    toate = final and prioritar(folder)
    noi = [c for c in D['candidati'] if c['end'] <= pana_la + 1 and (toate or c.get('ceruta', runda) >= runda)]
    if not noi:
        return []
    for c in noi:
        c['ceruta'] = runda
    scrie_json(os.path.join(folder, 'dans.json'), D)
    alese = sorted(noi, key=lambda c: -c['scor'])[:PLANSE_PRIORITAR if prioritar(folder) else PLANSE_CERERE]
    linii = ['', '# Momente care se văd (dans, atmosferă, acțiune)', '',
             'Transcrierea nu le arată, așa că ai planșele atașate: fiecare are 8 cadre dintr-o fereastră de 30 s, în ordine, câte 4 pe '
             'rând, alese local după cât se mișcă imaginea și cât de ritmată e muzica. Lucian vrea: creatorul sau cineva de lângă el '
             'dansează bine, o fată care dansează frumos, petrecere cu atmosferă incendiară, un meci în care dansează și adversarul '
             '(ecran împărțit: stânga creatorul, dreapta adversarul), o fază cu acțiune.',
             f'Pentru fiecare planșă care merită pui un element în `momente` (cel mult {raman}, peste limita celorlalte momente), cu: '
             '`tip` = `dans`, `atmosfera` sau `actiune`; `start` și `end` din fereastra planșei (15–30 s, începe direct în mișcare); '
             '`scor`; `titlu`, `descriere`, `hashtaguri`, `prenume` ca la orice moment; `ce_se_vede` = ce e pe imagine, cel mult 15 '
             'cuvinte, concret (Lucian îl citește lângă clip). Fără `varf` și fără `sunete`: rămâne muzica din live.',
             'Scor: 9–10 = dans sau petrecere la care te oprești din scroll; 8 = energie clară și se vede bine cine dansează; sub 8 = '
             'doar se plimbă, tremură camera, gesticulează sau nu se înțelege ce se întâmplă. Nu inventa ce nu se vede în cadre. Nu '
             'intră niciodată: cineva care pare minor, nuditate sau dans sexual, cineva filmat vizibil fără voia lui.']
    o = ocazie(s)
    if o:
        linii.append(f'**Live de {o}:** Lucian vrea de aici cel puțin un clip de {o}. La petrecere, artificii, numărătoarea inversă, '
                     f'urări sau dans, `titlu` și `descriere` spun „{o}”, iar hashtagurile încep cu `#{o.lower().replace(" ", "")}` și '
                     '`#revelion`. Dacă nimic nu arată a petrecere, nu forța. Tonul (Lucian): chestii amuzante, cu care lumea empatizează. '
                     'Cine se uită să se recunoască („și la noi a fost la fel”) și să trimită clipul prietenilor; râdem cu ei, nu de ei.')
        if final:
            linii.append(f'**Montajul „POV: tot TikTok-ul de {o}” (ideea lui Lucian):** pui și un element cu `tip` = `pov`, montat din '
                         '6–12 bucăți de 2–6 s, 20–45 s în total: `segmente` = [[început, sfârșit], ...] în secunde, în ordinea live-ului; '
                         '`start` = prima bucată, `end` = ultima. Ia-le din planșe (doar din secundele ferestrei lor) și din transcriere: '
                         'dansul, adversarii care dansează și ei, urările, numărătoarea, cineva care o dă în bară, o replică amuzantă. '
                         f'Prima bucată e cea mai tare. `titlu` începe cu „POV:” (de ex. „POV: tot TikTok-ul de {o} 😂”) și rămâne pe ecran tot clipul.')
    linii.append('')
    for k, c in enumerate(sorted(alese, key=lambda c: c['start']), 1):
        linii.append(f'Planșa {k}: `{c["plansa"]}` · secundele {c["start"]:.0f}–{c["end"]:.0f} · mișcare stânga {c["stanga"]:.1f}, '
                     f'dreapta {c["dreapta"]:.1f} · ritm {c["ritm"]:.2f}' + (' · a reacționat chatul' if c['chat'] else ''))
    return linii


def planse(folder, text):
    """Planșele numite într-o cerere: [(numărul, calea)], cele care mai există."""
    return [(k, os.path.join(folder, n)) for k, n in re.findall(r'^Planșa (\d+): `(dans/\d+\.jpg)`', text, re.M)
            if os.path.exists(os.path.join(folder, n))]


# ------------------------------------------------------------------ pornirea, o singură dată (1 ian. 2027)
PORNIT = os.path.join(ACASA, 'dans_pornit.json')
CONT = 'claudiukis'


def porneste():
    """Prima pornire cu versiunea asta: `dans: true` în profilul lui Claudiu (cu o copie a configurației) și live-ul de
    Revelion, dacă înregistrarea mai e pe Mini, reluat cu căutarea pe imagine. Lucian află pe Telegram ce s-a găsit."""
    if os.path.exists(PORNIT):
        return
    cale = os.path.join(ACASA, 'config.json')
    c = citeste_json(cale)
    p = next((p for p in c.get('creatori') or [] if any(str(x).strip().lstrip('@').lower().startswith(CONT) for x in p.get('conturi', []))), None)
    scrie_json(PORNIT, {'la': time.time(), 'profil': bool(p)})
    if not p:
        trimite('⚠️ N-am găsit profilul lui Claudiu Kis în setările clipperului, deci n-am pornit căutarea dansului.')
        return
    if 'dans' not in p:
        shutil.copy2(cale, cale + '.inainte-de-dans-20270101')
        p['dans'] = True
        scrie_json(cale, c)
        os.chmod(cale, 0o600)
    cr = creator_al(cont=p['conturi'][0])
    reluate, fara = reia_revelionul(cr)
    text = (f'💃 La {cr.get("nume")} caut de acum și ce se vede: dans, atmosferă, acțiune, meciuri în care dansează amândoi. '
            'Clipurile astea îți vin mereu cu butoane, cu „ce se vede” scris lângă ele.')
    if reluate:
        text += '\n\n🎆 Live-ul de Revelion e încă pe Mac mini, îl reiau acum cu căutarea pe imagine: ' + ', '.join(reluate) + '.'
    elif fara:
        text += ('\n\n🎆 Live-ul de Revelion a fost înregistrat, dar fișierul nu mai e pe Mac mini (se șterge după tăiere): '
                 + ', '.join(fara) + '. Claudiu îl poate descărca din TikTok Studio → LIVE → LIVE recordings; cu fișierul lui fac clipurile.')
    else:
        text += ('\n\n🎆 N-am nicio înregistrare de la el din noaptea de Revelion. Claudiu poate descărca live-ul din '
                 'TikTok Studio → LIVE → LIVE recordings; cu fișierul lui fac clipurile.')
    trimite(text)


def cand(f):
    """„2026-12-31_22-10_cont” -> „31.12, ora 22:10”"""
    return f'{f[8:10]}.{f[5:7]}, ora {f[11:16].replace("-", ":")}'


def reia_revelionul(cr):
    """Live-urile creatorului din 31 dec. – 1 ian.: (cele reluate, cele înregistrate al căror fișier nu mai există)."""
    reluate, cu_brut = [], set()
    for f in sorted(os.listdir(LIVE)):
        folder = os.path.join(LIVE, f)
        s = citeste_json(os.path.join(folder, 'sesiune.json'))
        if s.get('creator') != cr.get('id') or not ocazie(s):
            continue
        if not any(x == 'brut.mp4' or x.startswith('TK_') for x in os.listdir(folder)):
            continue
        cu_brut.add(f)
        reluate.append(cand(f))
        facute = {k: r['clip'] for k, r in citeste_json(os.path.join(folder, 'clipuri.json')).items()
                  if (r.get('clip') or {}).get('fel') == 'moment'}
        if not os.path.exists(os.path.join(folder, 'prioritar')):
            with open(os.path.join(folder, 'prioritar'), 'w', encoding='utf-8') as fp:
                fp.write(f'{time.strftime("%Y-%m-%d %H:%M")} — Lucian: clipuri de la Revelion\n'
                         f'Petrecerea de {ocazie(s)}: dans, atmosferă incendiară, meciurile în care dansează și adversarul, urările de la miezul '
                         'nopții și chestii amuzante cu care lumea empatizează.'
                         + (' Deja tăiate, nu le repeta: ' + '; '.join(f'secundele {x["start"]:.0f}–{x["end"]:.0f}' for x in facute.values())
                            if facute else '') + '\n')
        if s.get('etapa') in ('inregistrare', 'pauza', 'inregistrat'):
            continue                                      # încă pe drumul obișnuit: căutarea vine singură
        for x in ('cerere_analiza.md', 'analiza.json', 'plan_taiere.json', 'cerere_live.md', 'analiza_live.json'):
            if os.path.exists(os.path.join(folder, x)):
                os.replace(os.path.join(folder, x), os.path.join(folder, 'inainte_' + x))
        L = citeste_json(os.path.join(folder, 'live_stare.json'))
        L.update(cerere=None, momente=max([L.get('momente', 0)] + [x['nr'] for x in facute.values()]))   # numerele clipurilor nu se refolosesc
        scrie_json(os.path.join(folder, 'live_stare.json'), L)
        intreg = os.path.exists(os.path.join(folder, 'brut.mp4'))   # altfel bucățile se lipesc întâi, ca după orice live
        scrie_json(os.path.join(folder, 'sesiune.json'), dict(s, etapa='inregistrat') if intreg else dict(s, etapa='pauza', oprit=0))
        jurnal(f'{f}: reiau live-ul de Revelion, cu căutarea pe imagine')
    return reluate, [f'{cand(f)} ({cat})' for f, cat in inregistrate(cr) if f not in cu_brut]


def inregistrate(cr):
    """Din jurnal: live-urile creatorului din noaptea de Revelion care au fost înregistrate până la capăt."""
    rez = []
    for cale in (JURNAL + '.1', JURNAL):
        try:
            text = open(cale, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        for f, cont, cat in re.findall(r'((?:2026-12-31|2027-01-01)_\d\d-\d\d_(\S+)): sesiune încheiată, ([^,]+),', text):
            if cont in cr.get('conturi', []):
                rez.append((f, cat))
    return rez
