#!/usr/bin/env python3
# Clipperul TikTok — felia 3: tăierea și editarea clipurilor din plan_taiere.json.
#   • un clip pe apel, cu tot arcul; primele ~3 s sunt momentul tare (hook) cu titlul și numărul episodului
#   • 1–3 clipuri scurte de moment
#   • vertical 9:16 (1080×1920), pauzele moarte scoase, bip peste datele private (ies și din subtitrări)
#   • subtitrări mari, cuvânt cu cuvânt (dacă sunt pornite în config), copertă JPG și o copie mică pentru Telegram
# Rulează puțin sub prioritatea normală (nice 5, pe toate nucleele). Encodare hardware Apple (h264_videotoolbox).
# Folosire: clipper_taie.py <folder> --de-la N                     după live: tot plan_taiere.json
#          clipper_taie.py <folder> <id_clip> <nr_episod>           un singur clip, renumerotat
#          clipper_taie.py <folder> --plan <plan_live_K.json> <id_clip> [<nr_episod>]
#                                     în timpul live-ului: un clip din bucata care încă se înregistrează
import json, math, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_analiza import cronologie_live, cuvinte, norm  # noqa: E402
from clipper_dans import TIPURI as SE_VAD  # noqa: E402
from clipper_comun import (ACASA, FFMPEG, PROGRES_FFMPEG, cfg, citeste_json, creator_al, durata, este_flv, flv_cu_parametri,  # noqa: E402
                           gb_liberi, jurnal, progres, scrie_json, verifica_fisier)

L, H = 1080, 1920
PAUZA_MAX = 1.4          # pauzele mai lungi de atât se scurtează la PAUZA_RAMASA
PAUZA_RAMASA = 0.35
MAX_BUCATI = 60          # cel mult atâtea bucăți păstrate într-un clip (limita practică a expresiei select din ffmpeg)
LINISTE_DEZVALUIRE = 5   # în jurul dezvăluirii nu se taie nimic (reacția e vizuală)
TELEGRAM_MB = 45         # botul primește clipuri de cel mult 50 MB
FONT_TITLU = '/System/Library/Fonts/Supplemental/Arial Black.ttf'
FONT_EMOJI = '/System/Library/Fonts/Apple Color Emoji.ttc'
FONTURI = os.path.join(ACASA, 'fonturi')


# ------------------------------------------------------------------ titlul (PNG transparent, peste primele secunde)
def e_emoji(ch):
    o = ord(ch)
    return o >= 0x1F000 or 0x2600 <= o <= 0x27BF or o in (0xFE0F, 0x200D, 0x2B50, 0x2764)


def bucati(text):
    """Text -> [(fragment, e_emoji)]"""
    rez = []
    for ch in text:
        em = e_emoji(ch)
        if rez and rez[-1][1] == em:
            rez[-1] = (rez[-1][0] + ch, em)
        else:
            rez.append((ch, em))
    return rez


def deseneaza_titlu(titlu, eticheta, cale):
    from PIL import Image, ImageDraw, ImageFont
    marime = 78
    font = ImageFont.truetype(FONT_TITLU, marime)
    try:
        font_e = ImageFont.truetype(FONT_EMOJI, 160)
    except OSError:
        font_e = None
    latime_max = L - 160

    def lat(fragment, em):
        if em:
            return int(marime * 1.15) * len([c for c in fragment if ord(c) not in (0xFE0F, 0x200D)]) if font_e else 0
        return font.getlength(fragment)

    # rânduri (împărțire pe cuvinte; emoji-ul rămâne lipit de cuvântul dinainte)
    cuvinte_titlu = []
    for cuv in titlu.split():
        if cuvinte_titlu and all(e_emoji(ch) for ch in cuv):
            cuvinte_titlu[-1] += ' ' + cuv
        else:
            cuvinte_titlu.append(cuv)
    randuri, rand = [], ''
    for cuv in cuvinte_titlu:
        test = (rand + ' ' + cuv).strip()
        if sum(lat(f, e) for f, e in bucati(test)) <= latime_max:
            rand = test
        else:
            randuri.append(rand)
            rand = cuv
    if rand:
        randuri.append(rand)
    inalt_rand = int(marime * 1.22)
    pad = 34
    lat_cutie = int(max(sum(lat(f, e) for f, e in bucati(r)) for r in randuri)) + 2 * pad
    inalt_cutie = inalt_rand * len(randuri) + 2 * pad
    img = Image.new('RGBA', (L, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0, y0 = (L - lat_cutie) // 2, 300
    d.rounded_rectangle([x0, y0, x0 + lat_cutie, y0 + inalt_cutie], radius=30, fill=(255, 255, 255, 245))
    if eticheta:
        fe = ImageFont.truetype(FONT_TITLU, 44)
        le = int(fe.getlength(eticheta)) + 44
        d.rounded_rectangle([x0 + 20, y0 - 38, x0 + 20 + le, y0 + 30], radius=22, fill=(235, 30, 70, 255))
        d.text((x0 + 42, y0 - 32), eticheta, font=fe, fill=(255, 255, 255, 255))
    y = y0 + pad
    for r in randuri:
        x = (L - sum(lat(f, e) for f, e in bucati(r))) / 2
        for f, em in bucati(r):
            if em:
                if not font_e:
                    continue
                for ch in [c for c in f if ord(c) not in (0xFE0F, 0x200D)]:
                    e_img = Image.new('RGBA', (180, 180), (0, 0, 0, 0))
                    ImageDraw.Draw(e_img).text((0, 0), ch, font=font_e, embedded_color=True)
                    e_img = e_img.crop(e_img.getbbox() or (0, 0, 1, 1)).resize((int(marime * 1.05), int(marime * 1.05)))
                    img.alpha_composite(e_img, (int(x + marime * 0.05), int(y + marime * 0.08)))
                    x += marime * 1.15
            else:
                d.text((x, y), f, font=font, fill=(20, 20, 24, 255))
                x += font.getlength(f)
        y += inalt_rand
    img.save(cale)


def deseneaza_marca(text, cale):
    """Semnătura discretă a seriei („MIOARA SHOW”), pe tot clipul: o vede omul și o citește TikTok la căutare."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(FONT_TITLU, 40)
    t = text.upper()
    w = int(font.getlength(t)) + 16
    img = Image.new('RGBA', (w, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((8, 6), t, font=font, fill=(255, 255, 255, 190), stroke_width=3, stroke_fill=(0, 0, 0, 150))
    img.save(cale)


# ------------------------------------------------------------------ ce face clipul al paginii (Lucian, 1 dec. 2026)
# TikTok scoate din „Pentru tine” ce e doar preluat, fără nimic nou: clipul primește un zoom scurt pe vârf cu un accent
# de sunet discret, un card de final și câteva efecte sonore subtile (râsete, huiduieli, „ooo”...) din biblioteca generată
# o singură dată în ElevenLabs (~/ClipperTikTok/sunete). Fără voce și fără comentarii pe ecran (Lucian, 1 dec.).
ZOOM = 1.12
ZOOM_SECUNDE = 1.4
FINAL_SECUNDE = 1.8


def varf_iesire(clip, principal, lung_hook):
    """Secunda din clipul final a vârfului ales de analiză (în corpul clipului, după hook), sau None."""
    t = clip.get('varf')
    if t is None:
        return None
    o = la_iesire(principal)(float(t))
    return None if o is None else lung_hook + o


def text_final(clip, parte):
    if parte and parte[0] < parte[1]:
        return f'👉 PARTEA {parte[0] + 1} E PE PROFIL'
    if clip.get('fel') == 'apel':
        return '👉 URMĂREȘTE PENTRU EPISODUL URMĂTOR'
    return '👉 MAI MULTE MOMENTE PE PROFIL'


SUNETE = os.path.join(ACASA, 'sunete')                  # <fel>_<n>.m4a, normalizate la același nivel
FELURI_SUNET = ('ras', 'ras_mare', 'huiduieli', 'ooo', 'soc', 'aww', 'aplauze', 'greieri', 'tensiune', 'bum',
                'zgarietura', 'whoosh')
SUNETE_MAX = 2
SUNET_VOLUM = 0.5      # biblioteca e la -20 LUFS, vorba după loudnorm la -14: efectele stau ~12 dB sub vorbă (Lucian, 2 dec.: un pic sub voce)
SUNET_SUB_VOCE = 'threshold=0.02:ratio=6:attack=5:release=300'   # cât se vorbește, efectul coboară și mai mult: vocea rămâne clară


def pastreaza_eroarea(nume, cmd, graf_cale, stderr):
    """Tot ce trebuie ca să se înțeleagă un montaj eșuat (comanda, graful, mesajele ffmpeg), în ~/ClipperTikTok/erori_montaj:
    sesiunea se poate șterge între timp. Întoarce primul rând de eroare din ffmpeg, pentru jurnal."""
    d = os.path.join(ACASA, 'erori_montaj')
    os.makedirs(d, exist_ok=True)
    try:
        graf = open(graf_cale, encoding='utf-8').read()
    except OSError:
        graf = ''
    cale = os.path.join(d, time.strftime('%Y%m%d-%H%M%S_') + nume + '.txt')
    open(cale, 'w', encoding='utf-8').write(' '.join(cmd) + '\n\n' + graf + '\n\n' + stderr[-12000:])
    linii = [l.strip() for l in stderr.splitlines() if re.search(r'error|invalid|failed|cannot|no such', l, re.I)]
    return (linii[0] if linii else stderr.strip()[-200:])[:240] + f' (detalii: erori_montaj/{os.path.basename(cale)})'


def fara_hwaccel(cmd):
    """Aceeași comandă ffmpeg, dar cu decodarea pe procesor (fără „-hwaccel videotoolbox”)."""
    rez, i = [], 0
    while i < len(cmd):
        if cmd[i] == '-hwaccel':
            i += 2
            continue
        rez.append(cmd[i])
        i += 1
    return rez


def ruleaza_montaj(cmd, iesiri, nume, limita=1800):
    """Montajul, verificat prin decodare. Dacă pică din cauza decodării hardware sau fișierul iese stricat,
    a doua (și ultima) încercare decodează pe procesor. Întoarce (rezultatul ffmpeg, motivul pentru care e stricat).
    Un montaj care trece de `limita` secunde se oprește (11 dec.: unul blocat a ținut pe loc coada aproape o oră)."""
    for incercare in (1, 2):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=limita)
        except subprocess.TimeoutExpired:
            jurnal(f'{nume}: montajul a trecut de limita de {limita} s; îl opresc')
            return subprocess.CompletedProcess(cmd, -9, '', f'oprit: a trecut de limita de {limita} s'), None
        if r.returncode != 0:
            err = r.stderr or ''
            if incercare == 1 and ('hardware accelerator failed' in err or 'Invalid argument' in err):
                jurnal(f'{nume}: decodarea hardware a picat; reîncerc cu decodare pe procesor')
                cmd = fara_hwaccel(cmd)
                continue
            return r, None
        stricat = next((s for s in (verifica_fisier(f) for f in iesiri) if s), None)
        if not stricat:
            break
        jurnal(f'{nume}: fișierul a ieșit stricat ({stricat[:120]}); încercarea {incercare}')
        cmd = fara_hwaccel(cmd)
    return r, stricat


def efecte_sonore(clip, principal, lung_hook, total):
    """[(secunda din clip, fișierul)]: efectele alese de analiză (`sunete`: [{t, fel}]), la secunda lor din clipul final;
    cel mult SUNETE_MAX, la cel puțin 1,5 s unul de altul, nu peste cardul de final, doar ce există în bibliotecă.
    Varianta unui efect se alege după clip, ca două clipuri la rând să nu sune la fel."""
    la, ales = la_iesire(principal), []
    for s in sorted(clip.get('sunete') or [], key=lambda x: float(x.get('t') or 0)):
        fel = s.get('fel')
        o = la(float(s.get('t') or 0)) if fel in FELURI_SUNET else None
        if o is None:
            continue
        o += lung_hook
        variante = sorted(f for f in (os.listdir(SUNETE) if os.path.isdir(SUNETE) else [])
                          if f.startswith(fel + '_') and f[len(fel) + 1:].split('.')[0].isdigit())
        if not variante or o > total - FINAL_SECUNDE - 0.5 or (ales and o - ales[-1][0] < 1.5):
            continue
        ales.append((o, os.path.join(SUNETE, variante[(int(clip.get('nr') or 0) + len(ales)) % len(variante)])))
        if len(ales) == SUNETE_MAX:
            break
    return ales


def scrie_rand(img, x, y, text, marime, culoare):
    """Un rând de text cu emoji colorate (ca la titlu). Întoarce lățimea."""
    from PIL import ImageDraw, ImageFont, Image
    font = ImageFont.truetype(FONT_TITLU, marime)
    try:
        font_e = ImageFont.truetype(FONT_EMOJI, 160)
    except OSError:
        font_e = None
    d = ImageDraw.Draw(img)
    x0 = x
    for f, em in bucati(text):
        if em:
            if not font_e:
                continue
            for ch in [c for c in f if ord(c) not in (0xFE0F, 0x200D)]:
                if img is not None:
                    e_img = Image.new('RGBA', (180, 180), (0, 0, 0, 0))
                    ImageDraw.Draw(e_img).text((0, 0), ch, font=font_e, embedded_color=True)
                    e_img = e_img.crop(e_img.getbbox() or (0, 0, 1, 1)).resize((int(marime * 1.05), int(marime * 1.05)))
                    img.alpha_composite(e_img, (int(x + marime * 0.05), int(y + marime * 0.1)))
                x += marime * 1.15
        else:
            d.text((x, y), f, font=font, fill=culoare)
            x += font.getlength(f)
    return x - x0


def latime_rand(text, marime):
    from PIL import ImageFont
    font = ImageFont.truetype(FONT_TITLU, marime)
    return sum(marime * 1.15 * len([c for c in f if ord(c) not in (0xFE0F, 0x200D)]) if em else font.getlength(f)
               for f, em in bucati(text))


def deseneaza_final(text, cale):
    """Cardul de final, pe treimea de jos (nu acoperă reacția de la sfârșit)."""
    from PIL import Image, ImageDraw
    m, pad = 50, 30
    w = min(L - 60, int(latime_rand(text, m)) + 2 * pad)
    img = Image.new('RGBA', (w, m + 2 * pad + 10), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w - 1, m + 2 * pad + 9], radius=34, fill=(235, 30, 70, 240))
    scrie_rand(img, (w - latime_rand(text, m)) / 2, pad - 4, text, m, (255, 255, 255, 255))
    img.save(cale)


def fps_sursa(cale):
    """Cadrele pe secundă ale fluxului (live-urile TikTok au 25): le păstrăm, ca mișcarea să nu sacadeze."""
    try:
        r = subprocess.run([FFMPEG, '-hide_banner', '-i', cale], capture_output=True, text=True, timeout=60)
        m = re.search(r'Video:.*?(\d+(?:\.\d+)?) tbr', r.stderr)
        f = float(m.group(1)) if m else 30
    except (OSError, subprocess.TimeoutExpired, ValueError):
        f = 30
    return int(round(f)) if 23 <= f <= 31 else 30


# ------------------------------------------------------------------ ce păstrăm din sursă
def intervale_pastrate(lista, start, end, protejat=()):
    """Bucățile cu vorbă din [start, end], cu pauzele lungi scurtate; zonele protejate rămân întregi."""
    cuv = [c for c in lista if start <= c['s'] and c['e'] <= end]
    if not cuv:
        return [[start, end]]
    insule = [[max(start, cuv[0]['s'] - 0.25), cuv[0]['e'] + 0.3]]
    for c in cuv[1:]:
        if c['s'] - insule[-1][1] <= PAUZA_MAX:
            insule[-1][1] = c['e'] + 0.3
        else:
            insule[-1][1] += PAUZA_RAMASA / 2
            insule.append([c['s'] - 0.25 - PAUZA_RAMASA / 2, c['e'] + 0.3])
    insule[-1][1] = min(end, insule[-1][1])
    for a, b in protejat:                                 # zona dezvăluirii: nicio tăietură
        insule.append([max(start, a), min(end, b)])
    insule.sort()
    unite = [insule[0][:]]
    for a, b in insule[1:]:
        if a <= unite[-1][1] + 0.05:
            unite[-1][1] = max(unite[-1][1], b)
        else:
            unite.append([a, b])
    unite = [[a, b] for a, b in unite if b - a > 0.2]
    # ffmpeg nu poate selecta sute de bucăți într-o singură expresie (apelurile de 30 de minute cădeau):
    # peste MAX_BUCATI, pauzele cele mai scurte rămân în clip, până încape
    while len(unite) > MAX_BUCATI:
        i = min(range(len(unite) - 1), key=lambda k: unite[k + 1][0] - unite[k][1])
        unite[i:i + 2] = [[unite[i][0], unite[i + 1][1]]]
    return [[round(a, 3), round(b, 3)] for a, b in unite]


def imparte(intervale, max_s):
    """Bucățile unui apel prea lung pentru TikTok, în părți cât mai egale, fiecare de cel mult max_s secunde.
    Tăietura cade între insulele de vorbă (adică într-o pauză); o insulă mai lungă decât încape se taie la limită."""
    total = sum(b - a for a, b in intervale)
    if total <= max_s:
        return [intervale]
    n = math.ceil(total / max_s)
    tinta = total / n
    parti, cur, acum = [], [], 0.0
    for a, b in intervale:
        while b - a > 0.05:
            loc = max_s - acum
            if b - a > loc:
                cur.append([round(a, 3), round(a + loc, 3)])
                a += loc
                parti.append(cur)
                cur, acum = [], 0.0
                continue
            cur.append([a, b])
            acum += b - a
            a = b
        if acum >= tinta and len(parti) < n - 1:
            parti.append(cur)
            cur, acum = [], 0.0
    if cur:
        parti.append(cur)
    return parti


def la_iesire(segmente):
    """Funcție: secunda din sursă -> secunda din clipul final (None dacă a fost tăiată)."""
    def f(t):
        acum = 0.0
        for a, b in segmente:
            if a <= t <= b:
                return acum + (t - a)
            acum += b - a
        return None
    return f


# ------------------------------------------------------------------ subtitrări ASS, cuvânt cu cuvânt
def ass_timp(t):
    t = max(0.0, t)
    return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'


def scrie_subtitrari(lista, segmente, bipuri, cale, ascunde_cifre=True):
    conv = la_iesire(segmente)
    lin = []
    for c in lista:
        if not any(a - 0.05 <= c['s'] and c['e'] <= b + 0.05 for a, b in segmente):
            continue
        s, e = conv(c['s']), conv(c['e'])
        if s is None or e is None:
            continue
        w = c['w']
        if any(x <= (c['s'] + c['e']) / 2 <= y for x, y in bipuri):
            w = '[bip]'
        elif ascunde_cifre and re.sub(r'\D', '', w) and len(re.sub(r'\D', '', w)) >= 3:
            w = '[bip]'                                    # în apeluri, cifrele rămase nu apar în scris (pot fi date private)
        lin.append({'w': w, 's': s, 'e': max(e, s + 0.12)})
    # comasează [bip]-urile consecutive
    curat = []
    for c in lin:
        if curat and c['w'] == '[bip]' and curat[-1]['w'] == '[bip]':
            curat[-1]['e'] = c['e']
        else:
            curat.append(c)
    # grupuri de cel mult 3 cuvinte / 20 de caractere, fără să treacă peste o pauză
    grupuri, g = [], []
    for c in curat:
        if g and (len(g) >= 3 or len(' '.join(x['w'] for x in g + [c])) > 17 or c['s'] - g[-1]['e'] > 0.7
                  or g[-1]['w'][-1:] in '.?!'):
            grupuri.append(g)
            g = []
        g.append(c)
    if g:
        grupuri.append(g)
    ev = []
    for k, g in enumerate(grupuri):
        urm = grupuri[k + 1][0]['s'] if k + 1 < len(grupuri) else 1e9
        for i, c in enumerate(g):
            fin = g[i + 1]['s'] if i + 1 < len(g) else min(c['e'] + 0.25, urm)   # niciodată două rânduri deodată
            text = ' '.join((r'{\c&H00E5FF&}' + x['w'].replace('{', '(').replace('}', ')') + r'{\c&HFFFFFF&}')
                            if j == i else x['w'].replace('{', '(').replace('}', ')') for j, x in enumerate(g))
            ev.append(f'Dialogue: 0,{ass_timp(c["s"])},{ass_timp(fin)},Sub,,0,0,0,,{text}')
    antet = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {L}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Arial Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,3,2,80,150,540,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(cale, 'w', encoding='utf-8').write(antet + '\n'.join(ev) + '\n')


# ------------------------------------------------------------------ randarea unui clip
def expr_intre(intervale, decalaj):
    return '+'.join(f'between(t,{a - decalaj:.3f},{b - decalaj:.3f})' for a, b in intervale) or '0'


def sursa_video(folder, clip):
    """(fișierul din care se taie, secunda din live la care începe). În timpul live-ului: bucata înregistrării
    (chiar dacă încă se scrie), sau felia ei reparată (`_felie`, vezi randeaza); după live: brut.mp4, cu aceleași secunde."""
    if clip.get('_felie'):
        return clip['_felie'][0], float(clip['_felie'][1])
    if clip.get('sursa'):
        for f in (clip['sursa'] + '_flv.mp4', clip['sursa'] + '.mp4'):
            if os.path.exists(os.path.join(folder, f)):
                return os.path.join(folder, f), float(clip.get('decalaj') or 0)
    return os.path.join(folder, 'brut.mp4'), 0.0


def sursa_curata(brut, ds, a, b, out_dir, nume):
    """(fișierul din care se taie, decalajul): dintr-o bucată FLV a live-ului, felia [a, b] (secunde din live) cu
    parametrii video buni, ca tăierea să nu iasă cu dungi colorate după o schimbare de rezoluție (Lucian, 10 dec.);
    orice alt fișier rămâne cum e."""
    if not este_flv(brut):
        return brut, ds
    felie = os.path.join(out_dir, nume + '_sursa.flv')
    try:
        k = flv_cu_parametri(brut, felie, de_la=max(0.0, a - ds), pana_la=b - ds)
    except Exception as e:
        jurnal(f'{nume}: felia reparată a dat eroare ({e}); tai din fișierul întreg')
        k = None
    if k is not None:
        return felie, ds + k
    # ceasul sare în fișier: tăiem din tot live-ul, dar tot cu parametrii reparați (24 dec.: 3 clipuri din live-ul de 11 ore al
    # lui Claudiu Kis au ieșit gri, tăiate din fișierul nereparat)
    gb = os.path.getsize(brut) / 1e9
    jurnal(f'{nume}: ceasul live-ului sare, felia nu se poate face; tai din tot fișierul ({gb:.1f} GB), reparat')
    try:
        if gb_liberi() > gb + 20:
            flv_cu_parametri(brut, felie)
            return felie, ds
    except Exception as e:
        jurnal(f'{nume}: nici fișierul întreg nu s-a putut repara ({e}); tai din el așa cum e')
    if os.path.exists(felie):
        os.remove(felie)
    return brut, ds


def capetele(clip):
    """Prima și ultima secundă din live de care are nevoie tăierea: clipul, bucățile unui montaj și hook-ul."""
    pts = [clip['start'], clip['end']]
    for x in (clip.get('segmente') or []) + ([clip['hook']] if clip.get('hook') else []):
        pts += [x[0], x[1]]
    return min(pts), max(pts)


def livrare_drive(folder):
    """Creatorul sesiunii își primește clipurile pe Drive (Biți, 10 dec. 2026): tăieturi simple, pentru el."""
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    return creator_al(cont=s.get('cont'), ident=s.get('creator')).get('livrare') == 'drive'


def bucati_clip(clip, lista, protejat=()):
    """Ce se păstrează din sursă: bucățile alese de analiză la un episod montat (rețetele lui Biți), altfel intervalul
    clipului fără tăcerile lungi."""
    if clip.get('segmente'):
        return [[float(a), float(b)] for a, b in clip['segmente']]
    if clip.get('tip') in SE_VAD:                         # dans: muzica n-are cuvinte, iar „tăcerile” ar fi tocmai dansul
        return [[float(clip['start']), float(clip['end'])]]
    return intervale_pastrate(lista, clip['start'], clip['end'], protejat)


CODARE_SIMPLA = (['-c:v', 'h264_videotoolbox', '-b:v', '6M'] if sys.platform == 'darwin'
                 else ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23'])


def monteaza_simplu(clip, brut, ds, out_dir, nume):
    """Episodul pe Drive (Biți, 10 dec.): fiecare bucată citită direct de la secunda ei, fără să decodeze tot live-ul, adusă
    la 1080×1920, apoi lipite fără recodare. Fără titlu, subtitrări sau efecte: rapid și ieftin (Lucian: calitate-preț-viteză)."""
    bucati = []
    for k, (a, b) in enumerate(clip['segmente']):
        p = os.path.join(out_dir, f'{nume}_b{k:02d}.mp4')
        r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{a - ds:.3f}', '-to', f'{b - ds:.3f}', '-i', brut,
                            '-vf', f'scale={L}:{H}:force_original_aspect_ratio=decrease,pad={L}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30',
                            *CODARE_SIMPLA, '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-ar', '48000', '-ac', '2', p],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(p):
            raise RuntimeError(f'bucata {k} ({a:.0f}–{b:.0f} s): {r.stderr[-400:]}')
        bucati.append(p)
    lista = os.path.join(out_dir, nume + '_bucati.txt')
    with open(lista, 'w') as f:
        f.write(''.join(f"file '{p}'\n" for p in bucati))
    final = os.path.join(out_dir, nume + '.mp4')
    r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lista,
                        '-c', 'copy', '-movflags', '+faststart', final], capture_output=True, text=True)
    for p in bucati + [lista]:
        os.remove(p)
    if r.returncode != 0 or not os.path.exists(final):
        raise RuntimeError(f'lipirea bucăților: {r.stderr[-400:]}')
    lung = durata(final) or sum(b - a for a, b in clip['segmente'])
    return {'fisier': final, 'telegram': final, 'coperta': None, 'durata': round(lung, 1), 'secunda_coperta': 1.0, 'parte': None}


def randeaza_montaj(folder, clip, brut, ds, marca):
    """Un montaj din bucăți scurte (POV-ul de Revelion): întâi bucățile lipite repede, fără să decodeze tot live-ul, apoi clipul
    paginii, obișnuit, din fișierul lipit. Bipurile se mută pe secundele lui."""
    out_dir = os.path.join(folder, 'clipuri')
    m = monteaza_simplu(clip, brut, ds, out_dir, f"{clip['fel']}{clip['nr']:02d}_bucati")
    bipuri, t = [], 0.0
    for a, b in clip['segmente']:
        bipuri += [[t + max(a, x) - a, t + min(b, y) - a] for x, y in clip.get('bipuri', []) if x < b and y > a]
        t += b - a
    try:
        return _randeaza(folder, dict(clip, segmente=None, start=0.0, end=m['durata'], bipuri=bipuri, _felie=[m['fisier'], 0.0]),
                         subtitrari=False, lista=[], marca=marca)
    finally:
        os.remove(m['fisier'])


def randeaza(folder, clip, nr_episod=None, subtitrari=True, lista=None, marca=None, *args, **kw):
    """Tăierea unui clip. Dintr-o bucată FLV a live-ului în curs se taie dintr-o felie cu parametrii video buni."""
    brut, ds = sursa_video(folder, clip)
    if clip.get('_felie') or not este_flv(brut):
        if clip.get('tip') == 'pov' and clip.get('segmente'):
            os.makedirs(os.path.join(folder, 'clipuri'), exist_ok=True)
            return randeaza_montaj(folder, clip, brut, ds, marca)
        return _randeaza(folder, clip, nr_episod, subtitrari, lista, marca, *args, **kw)
    out_dir = os.path.join(folder, 'clipuri')
    os.makedirs(out_dir, exist_ok=True)
    a, b = capetele(clip)
    felie, ds2 = sursa_curata(brut, ds, a - 3, b + 3, out_dir, f"{clip['fel']}{clip['nr']:02d}")
    try:
        return randeaza(folder, dict(clip, _felie=[felie, ds2]), nr_episod, subtitrari, lista, marca, *args, **kw)
    finally:
        if felie != brut and os.path.exists(felie):
            os.remove(felie)


def _randeaza(folder, clip, nr_episod=None, subtitrari=True, lista=None, marca=None, parte=None, adaugiri=True):
    """parte = (k, n, intervale): partea k din n a unui apel prea lung; doar prima are hook.
    adaugiri = zoomul pe vârf, cardul de final și efectele sonore; dacă ffmpeg cade cu ele, clipul se reface o dată fără ele."""
    simplu = livrare_drive(folder)
    if simplu:                                            # tăieturi simple: fără hook, zoom, card de final sau efecte sonore
        clip, adaugiri = dict(clip, hook=None, varf=None, sunete=[]), False
    brut, decalaj_sursa = sursa_video(folder, clip)
    if simplu and clip.get('segmente'):
        os.makedirs(os.path.join(folder, 'clipuri'), exist_ok=True)
        return monteaza_simplu(clip, brut, decalaj_sursa, os.path.join(folder, 'clipuri'), f"{clip['fel']}{clip['nr']:02d}_episod")
    FPS = fps_sursa(brut)
    if lista is None:
        lista = cuvinte(citeste_json(os.path.join(folder, 'transcriere.json')))
    out_dir = os.path.join(folder, 'clipuri')
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(FONTURI, exist_ok=True)
    if not os.path.exists(os.path.join(FONTURI, 'Arial Black.ttf')):
        import shutil
        shutil.copy(FONT_TITLU, FONTURI)
    nume = f"{clip['fel']}{clip['nr']:02d}_{norm(clip.get('prenume') or 'moment').replace(' ', '-')[:20] or 'x'}"
    protejat = []
    if clip.get('dezvaluire'):
        protejat.append([clip['dezvaluire'] - LINISTE_DEZVALUIRE, clip['dezvaluire'] + LINISTE_DEZVALUIRE])
    principal = bucati_clip(clip, lista, protejat)
    if parte:
        principal = parte[2]
        nume += f'_p{parte[0]}'
    hook = clip.get('hook') if not parte or parte[0] == 1 else None
    if hook and not (hook[1] - hook[0] >= 1.2):
        hook = None
    if hook:
        hook = [max(0, hook[0]), min(hook[1], hook[0] + 4.5)]
    segmente = ([hook] if hook else []) + principal          # ordinea din clipul final
    s0 = max(0.0, principal[0][0] - 1)                        # intrarea principală: doar arcul apelului
    s1 = principal[-1][1] + 1
    bipuri = [b for b in clip.get('bipuri', []) if b[1] >= min(s0, hook[0] if hook else s0) and b[0] <= max(s1, hook[1] if hook else s1)]
    lung_hook = (hook[1] - hook[0]) if hook else 0.0
    total = sum(b - a for a, b in segmente)
    c = cfg() if adaugiri else {'zoom_varf': False, 'card_final': False}
    zoom = None                                           # (secunda din sursă, secunda din clip, durata)
    tv = varf_iesire(clip, principal, lung_hook) if c.get('zoom_varf', True) else None
    if tv is not None:
        v = float(clip['varf'])
        capat = next(b for a, b in principal if a <= v <= b)
        dz = min(ZOOM_SECUNDE, capat - v, total - FINAL_SECUNDE - tv)  # doar pe o bucată netăiată, înainte de card
        if dz >= 0.6:
            zoom = (v, tv, dz)

    titlu_png = os.path.join(out_dir, nume + '_titlu.png')
    eticheta = f'EP. {nr_episod}' if (clip['fel'] == 'apel' and nr_episod) else ('MOMENTUL' if clip['fel'] == 'moment' else '')
    if simplu or clip.get('tip') == 'pov':                # Biți: titlul spune singur episodul; POV-ul, la fel
        eticheta = ''
    if parte:
        eticheta = (eticheta + ' · ' if eticheta else '') + f'PARTEA {parte[0]}/{parte[1]}'
    deseneaza_titlu(clip.get('titlu') or clip.get('prenume') or '', eticheta, titlu_png)
    durata_titlu = max(2.8, lung_hook + 0.4) if hook else 2.8
    if clip.get('tip') == 'pov':                          # la POV, textul e gluma: rămâne pe ecran tot clipul
        durata_titlu = total

    ass = os.path.join(out_dir, nume + '.ass')
    if subtitrari:
        scrie_subtitrari(lista, segmente, bipuri, ass, ascunde_cifre=clip.get('fel') == 'apel')

    def sunet(intrare, decalaj, lung, eticheta):
        """Sunetul unei intrări cu bipurile puse: originalul tăcut + un ton de 1 kHz în intervalele private
        (enable se evaluează pe cadre audio, nu pe eșantioane, deci e ieftin)."""
        bip = expr_intre(bipuri, decalaj)
        # async: golurile din fluxul live se umplu cu liniște, ca sunetul să rămână sincron cu imaginea după tăieturi
        return [f"[{intrare}:a]aresample=48000:async=1:min_hard_comp=0.05:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume=0:enable='{bip}'[o{eticheta}]",
                f"sine=frequency=1000:sample_rate=48000:duration={lung + 1:.2f},volume=0.2,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,volume=0:enable='not({bip})'[s{eticheta}]",
                f'[o{eticheta}][s{eticheta}]amix=inputs=2:normalize=0:duration=first[b{eticheta}]']

    # Intrarea 0 = arcul apelului; intrarea 1 = momentul tare, citit separat din același fișier
    # (dacă l-am lua din intrarea 0, ffmpeg ar ține în memorie tot apelul până ajunge la el).
    sel = expr_intre(principal, s0)
    # TikTok schimbă rezoluția în timpul live-ului (432×864 ↔ 640×1280): fiecare intrare se aduce întâi la 1080×1920,
    # ca lipirea hook + apel să aibă mereu aceeași mărime (cu -reinit_filter 0, scale se adaptează singur la schimbare)
    # mărire Lanczos + o ușoară accentuare: fluxul live are doar 640×1280, așa arată cât mai curat la 1080×1920
    vert = f'scale={L}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={L}:{H},setsar=1,unsharp=5:5:0.45:3:3:0'
    graf = [f"[0:v]{vert},fps={FPS},format=yuv420p,select='{sel}',setpts=N/({FPS}*TB)[vm]"] + sunet(0, s0, s1 - s0, 'm') + \
           [f"[bm]aselect='{sel}',asetpts=N/SR/TB[amn]"]
    if hook:
        graf += [f'[1:v]{vert},fps={FPS},format=yuv420p,setpts=PTS-STARTPTS[vh]'] + sunet(1, hook[0], lung_hook, 'h') + \
                ['[bh]asetpts=PTS-STARTPTS[ah]', '[vh][ah][vm][amn]concat=n=2:v=1:a=1[vc][ac]']
    else:
        graf += ['[vm]null[vc]', '[amn]anull[ac]']
    fundal = '[vc]null'
    if subtitrari:
        fundal += f",subtitles='{ass}':fontsdir='{FONTURI}'"
    titlu_in = 2 if hook else 1
    marca_png = os.path.join(out_dir, nume + '_marca.png') if marca else None
    if marca_png:
        deseneaza_marca(marca, marca_png)
    final_png = None
    if c.get('card_final', True) and total >= 12:
        final_png = os.path.join(out_dir, nume + '_final.png')
        deseneaza_final(text_final(clip, parte), final_png)
    sfx = efecte_sonore(clip, principal, lung_hook, total) if adaugiri else []
    # intrările, în ordine: sursa, hook, titlu, semnătură, vârful (pentru zoom), cardul de final, efectele sonore
    urm = titlu_in + 1 + (1 if marca_png else 0)
    zoom_in, final_in, sfx_in = urm, urm + (1 if zoom else 0), urm + (1 if zoom else 0) + (1 if final_png else 0)
    if zoom:                                              # vârful mai aproape: citit separat din sursă, ca la hook
        graf += [f"[{zoom_in}:v]{vert},fps={FPS},format=yuv420p,crop=iw/{ZOOM}:ih/{ZOOM},scale={L}:{H}:flags=bicubic,setsar=1,"
                 f"setpts=PTS-STARTPTS+{zoom[1]:.3f}/TB[vz]", '[vc][vz]overlay=0:0:eof_action=pass[vcz]']
        fundal = fundal.replace('[vc]', '[vcz]', 1)
    graf += [fundal + '[vs]',
             # titlul: o singură imagine, decodată o dată și ținută pe ecran doar primele secunde
             f"[vs][{titlu_in}:v]overlay=0:0:eof_action=repeat:enable='between(t,0,{durata_titlu:.2f})'[vt]"]
    imagine = '[vt]'
    if marca_png:                                         # semnătura seriei, discretă, în stânga, pe tot clipul
        graf += [f'[vt][{titlu_in + 1}:v]overlay=36:600:eof_action=repeat[vsem]']
        imagine = '[vsem]'
    if final_png:                                         # cardul de final, sub subtitrări, în ultimele secunde
        graf += [f"{imagine}[{final_in}:v]overlay=(W-w)/2:1420:eof_action=repeat:enable='gte(t,{total - FINAL_SECUNDE:.2f})'[vfin0]"]
        imagine = '[vfin0]'
    graf += [f'{imagine}null[vout]']
    sunet_final = '[ac]'
    if zoom:                                              # un accent jos și scurt pe vârf, discret, nu efect de joc
        graf += [f"aevalsrc='0.35*sin(2*PI*(48+90*exp(-14*t))*t)*exp(-6*t)':s=48000:d=0.7,"
                 f"aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={int(zoom[1] * 1000)}:all=1[acc]",
                 '[ac][acc]amix=inputs=2:normalize=0:duration=first[aacc]']
        sunet_final = '[aacc]'
    graf += [f'{sunet_final}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aln]']
    sunet_final = '[aln]'
    if sfx:            # efectele sonore după egalizarea vorbei, ca să stea mereu la fel de jos sub ea, oricât de tare e live-ul
        graf += [f'[{sfx_in + k}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={SUNET_VOLUM},'
                 f'adelay={int(o * 1000)}:all=1[sfx{k}]' for k, (o, _) in enumerate(sfx)]
        graf += ['[aln]asplit=2[avoce][acheie]',
                 ''.join(f'[sfx{k}]' for k in range(len(sfx))) + f'amix=inputs={len(sfx)}:normalize=0:duration=longest,apad[sfxm]',
                 f'[sfxm][acheie]sidechaincompress={SUNET_SUB_VOCE}[sfxd]',
                 '[avoce][sfxd]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.84:level=disabled[asfx]']
        sunet_final = '[asfx]'
    graf += [
             f'{sunet_final}asplit=2[aout][apre]',
             # o singură trecere: clipul pentru TikTok și copia mică pentru Telegram ies din aceeași decodare și același filtru
             '[vout]split=2[vfin][vpre0]', '[vpre0]scale=720:1280:flags=bicubic[vpre]']
    graf_cale = os.path.join(out_dir, nume + '.graf')
    open(graf_cale, 'w').write(';\n'.join(graf))

    final = os.path.join(out_dir, nume + '.mp4')
    ds = decalaj_sursa
    intrari = ['-hwaccel', 'videotoolbox', '-reinit_filter', '0', '-ss', f'{s0 - ds:.3f}', '-to', f'{s1 - ds:.3f}', '-i', brut]
    if hook:
        intrari += ['-hwaccel', 'videotoolbox', '-reinit_filter', '0', '-ss', f'{hook[0] - ds:.3f}', '-to', f'{hook[1] - ds:.3f}', '-i', brut]
    progres(fel='editare', text=clip.get('titlu') or clip.get('prenume') or '', total=round(total, 1), episod=nr_episod)
    previzualizare = os.path.join(out_dir, nume + '_telegram.mp4')
    kbps = max(500, int(TELEGRAM_MB * 8000 / max(total, 1)) - 100)
    cmd = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-progress', PROGRES_FFMPEG] + intrari + [
           '-i', titlu_png] + (['-i', marca_png] if marca_png else []) + (
           ['-hwaccel', 'videotoolbox', '-reinit_filter', '0', '-ss', f'{zoom[0] - ds:.3f}', '-t', f'{zoom[2]:.3f}', '-i', brut]
           if zoom else []) + (['-i', final_png] if final_png else []) + [x for _, f in sfx for x in ('-i', f)] + ['-/filter_complex', graf_cale, '-map', '[vfin]', '-map', '[aout]',
           '-t', f'{total:.3f}', '-c:v', 'h264_videotoolbox', '-b:v', '10M', '-maxrate', '14M', '-bufsize', '20M', '-profile:v', 'high',
           '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', final,
           '-map', '[vpre]', '-map', '[apre]', '-t', f'{total:.3f}', '-c:v', 'h264_videotoolbox', '-b:v', f'{min(kbps, 2500)}k',
           '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', previzualizare]
    r, stricat = ruleaza_montaj(cmd, (final, previzualizare), nume, limita=int(300 + 3 * total))
    if r.returncode != 0 and (zoom or final_png or sfx):
        jurnal(f'{nume}: montajul cu zoom/card/efecte a dat eroare: {pastreaza_eroarea(nume, cmd, graf_cale, r.stderr)}; '
               'îl refac fără ele')
        for f in (graf_cale, titlu_png, marca_png, final_png):
            if f and os.path.exists(f):
                os.remove(f)
        return randeaza(folder, clip, nr_episod, subtitrari, lista, marca, parte, adaugiri=False)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg: ' + pastreaza_eroarea(nume, cmd, graf_cale, r.stderr) + ' … ' + r.stderr[-800:])
    if stricat:
        raise RuntimeError(f'fișierul a ieșit stricat de două ori: {stricat}')

    lung = durata(final) or total
    coperta = os.path.join(out_dir, nume + '_coperta.jpg')
    subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-ss', '1.0', '-i', final, '-frames:v', '1',
                    '-q:v', '3', coperta], capture_output=True)
    for f in (graf_cale, titlu_png, marca_png, final_png):
        if f and os.path.exists(f):
            os.remove(f)
    return {'fisier': final, 'telegram': previzualizare, 'coperta': coperta, 'durata': round(lung, 1),
            'durata_sursa': round(clip['end'] - clip['start'], 1), 'bipuri': len(bipuri), 'nr_episod': nr_episod,
            'secunda_coperta': 1.0, 'parte': [parte[0], parte[1]] if parte else None}


def randeaza_tot(folder, clip, cid, nr_episod, subtitrari, lista, marca, rez):
    """Un clip; dacă e un apel mai lung decât primește TikTok (`durata_max_tiktok`), în părți: rez[cid] = {parti: [...]},
    rez[cid + 'p1'], rez[cid + 'p2']... Fiecare parte e un clip de sine stătător (titlu, numărul episodului și „partea k/n”)."""
    max_s = float(cfg().get('durata_max_tiktok') or 595)
    protejat = []
    if clip.get('dezvaluire'):
        protejat.append([clip['dezvaluire'] - LINISTE_DEZVALUIRE, clip['dezvaluire'] + LINISTE_DEZVALUIRE])
    bucati = [None]
    if clip['fel'] == 'apel':
        principal = intervale_pastrate(lista, clip['start'], clip['end'], protejat)
        bucati = imparte(principal, max_s - 8)            # loc și pentru hook (≤ 4,5 s) la începutul primei părți
    if len(bucati) == 1:
        rez[cid] = dict(randeaza(folder, clip, nr_episod, subtitrari, lista, marca), clip=clip)
        return
    chei = []
    for k, sub in enumerate(bucati, 1):
        cheie = f'{cid}p{k}'
        try:
            rez[cheie] = dict(randeaza(folder, clip, nr_episod, subtitrari, lista, marca, (k, len(bucati), sub)), clip=clip)
        except Exception as e:
            rez[cheie] = {'eroare': str(e)[-800:], 'clip': clip, 'parte': [k, len(bucati)]}
            jurnal(f'tăierea {cheie} din {folder} a dat eroare: {str(e)[-300:]}')
        chei.append(cheie)
    rez[cid] = {'parti': chei, 'clip': clip}


def marca_pentru(folder):
    s = citeste_json(os.path.join(folder, 'sesiune.json'))
    p = creator_al(cont=s.get('cont'), ident=s.get('creator'))
    return p.get('marca') or p.get('nume')


def main():
    folder = sys.argv[1]
    marca = marca_pentru(folder)
    if len(sys.argv) > 3 and sys.argv[2] == '--plan':          # în timpul live-ului: un clip, cu cuvintele din transcrierea live
        plan = citeste_json(os.path.join(folder, sys.argv[3]))
        cid = sys.argv[4]
        nr = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() else None
        lista = cuvinte({'segmente': cronologie_live(folder)['segmente']})
        rez_cale = os.path.join(folder, 'clipuri.json')
        os.makedirs(os.path.join(folder, 'clipuri'), exist_ok=True)
        lacat = os.path.join(folder, 'clipuri', cid + '.lacat')   # un singur proces pe un clip: altfel ar scrie amândouă în același fișier
        try:
            fd = os.open(lacat, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
        except FileExistsError:
            try:
                alt = int(open(lacat).read() or 0)
                os.kill(alt, 0)
                print(f'{cid} se editează deja (procesul {alt}); ies')
                return
            except (ValueError, ProcessLookupError, OSError):
                open(lacat, 'w').write(str(os.getpid()))    # lacăt rămas de la un proces oprit: îl iau eu
        for clip in plan.get('clipuri', []):
            if f"{clip['fel']}{clip['nr']:02d}" != cid:
                continue
            rez = citeste_json(rez_cale)
            if clip.get('sari'):
                rez[cid] = {'sarit': clip['sari'], 'clip': clip}
            else:
                try:
                    randeaza_tot(folder, clip, cid, nr if clip['fel'] == 'apel' else None,
                                 cfg().get('subtitrari', True), lista, marca, rez)
                except Exception as e:
                    rez[cid] = {'eroare': str(e)[-800:], 'clip': clip}
                    jurnal(f'tăierea {cid} din {folder} a dat eroare: {str(e)[-300:]}')
                finally:
                    progres()
            scrie_json(rez_cale, rez)
            print(json.dumps({x: rez[cid].get(x) for x in ('fisier', 'durata', 'bipuri', 'sarit', 'eroare')}, ensure_ascii=False))
        if os.path.exists(lacat):
            os.remove(lacat)
        return
    plan = citeste_json(os.path.join(folder, 'plan_taiere.json'))
    # clipper_taie.py <folder> --de-la N      toate clipurile; episoadele primesc provizoriu numerele N, N+1, ...
    # clipper_taie.py <folder> <id_clip> <nr> doar un clip, cu numărul final (după aprobare)
    doar, nr, urmatorul = None, None, citeste_json(os.path.join(ACASA, 'episoade.json')).get('urmatorul', 1)
    if len(sys.argv) > 3 and sys.argv[2] == '--de-la':
        urmatorul = int(sys.argv[3])
    elif len(sys.argv) > 2:
        doar = sys.argv[2]
        nr = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else None
    rez_cale = os.path.join(folder, 'clipuri.json')
    rez = citeste_json(rez_cale)
    for clip in plan.get('clipuri', []):
        cid = f"{clip['fel']}{clip['nr']:02d}"
        if doar and cid != doar:
            continue
        if clip.get('sari'):
            rez[cid] = {'sarit': clip['sari'], 'clip': clip}
            continue
        episod = nr if (doar and nr) else (urmatorul if clip['fel'] == 'apel' else None)
        try:
            randeaza_tot(folder, clip, cid, episod, cfg().get('subtitrari', True),
                         cuvinte(citeste_json(os.path.join(folder, 'transcriere.json'))), marca, rez)
            if clip['fel'] == 'apel' and not doar:
                urmatorul += 1
        except Exception as e:
            rez[cid] = {'eroare': str(e)[-800:], 'clip': clip}
            jurnal(f'tăierea {cid} din {folder} a dat eroare: {str(e)[-300:]}')
        progres()
        scrie_json(rez_cale, rez)
    print(json.dumps({k: {x: v.get(x) for x in ('fisier', 'durata', 'bipuri', 'sarit', 'eroare')} for k, v in rez.items()},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
