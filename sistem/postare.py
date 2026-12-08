#!/usr/bin/env python3
# Postarea prin Zernio (API oficial; Zernio are aprobarea TikTok, deci nu ne trebuie aplicație proprie la TikTok).
# Cheia stă doar pe Mac mini, în ~/SistemAI/chei.json (chmod 600): n-apare în jurnale, în mesaje sau în depozit.
# Lucian o trimite botului cu /zernio <cheie>; botul îi șterge mesajul, o salvează și verifică conturile conectate.
# Ciornele TikTok ajung în inbox-ul din aplicația TikTok: nu se publică nimic până nu apasă Lucian „Postează” acolo.
# Coada Sofiei (~/SofiaStudio/de_postat): fiecare clip vine cu un .json (descriere, ora postării); Mini-ul îl programează
# prin Zernio, care îl publică singur la ora lui; după oră, Mini-ul verifică dacă a apărut și anunță pe Telegram.
import datetime, glob, hashlib, json, os, re, subprocess, tempfile, threading, time

ACASA = os.path.expanduser(os.environ.get('SISTEM_ACASA', '~/SistemAI'))
CHEI = os.path.join(ACASA, 'chei.json')
API = os.environ.get('ZERNIO_API', 'https://zernio.com/api/v1')
CURL = os.environ.get('POSTARE_CURL', '/usr/bin/curl')
COADA = os.path.join(os.path.expanduser(os.environ.get('SOFIA_ACASA', '~/SofiaStudio')), 'de_postat')
# Clipurile Sofiei le face zilnic fluxul de pe GitHub (sofia/automat.py) și le pune în release-ul „sofia-<data>”
LIVRARE = os.environ.get('SOFIA_LIVRARE', 'https://github.com/birouvanzaribragadiru-glitch/novaria-date/releases/download')
CLIPPER_CFG = os.path.join(os.path.expanduser(os.environ.get('CLIPPER_ACASA', '~/ClipperTikTok')), 'config.json')


def citeste_chei():
    try:
        return json.load(open(CHEI, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def salveaza_cheie(cheie, nume='zernio'):
    chei = citeste_chei()
    chei[nume] = cheie.strip()
    fd = os.open(CHEI + '.nou', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(chei, f)
    os.replace(CHEI + '.nou', CHEI)


def cere(metoda, cale, corp=None, timeout=60):
    """Un apel la API-ul Zernio. Cheia ajunge la curl prin stdin, nu în lista de procese. Întoarce (cod HTTP, JSON)."""
    cheie = citeste_chei().get('zernio')
    if not cheie:
        return 0, {'error': 'nu e salvată nicio cheie Zernio'}
    cheie = cheie.replace('\\', '\\\\').replace('"', '\\"')
    args = [CURL, '-sS', '-m', str(timeout), '-X', metoda, '-K', '-', '-w', '\n%{http_code}']
    tmp = None
    if corp is not None:
        fd, tmp = tempfile.mkstemp(dir=ACASA, suffix='.json')
        with os.fdopen(fd, 'w') as f:
            json.dump(corp, f)
        args += ['-H', 'Content-Type: application/json', '--data-binary', '@' + tmp]
    try:
        r = subprocess.run(args + [API + cale], input=f'header = "Authorization: Bearer {cheie}"\n',
                           capture_output=True, text=True, timeout=timeout + 15)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 0, {'error': f'fără răspuns de la Zernio ({type(e).__name__})'}
    finally:
        if tmp:
            os.remove(tmp)
    corp_r, _, cod = r.stdout.rpartition('\n')
    try:
        date = json.loads(corp_r) if corp_r.strip() else {}
    except ValueError:
        date = {'error': corp_r.strip()[:200]}
    return (int(cod) if cod.isdigit() else 0), (date if isinstance(date, dict) else {'raspuns': date})


def eroare(r):
    return str(r.get('error') or r.get('message') or r)[:300]


def conturi():
    """Conturile conectate în Zernio: [{accountId, platform, username, displayName}], sau ridică o eroare."""
    cod, r = cere('GET', '/accounts/health')
    if cod != 200:
        raise RuntimeError(f'Zernio a răspuns {cod}: {eroare(r)}')
    return r.get('accounts') or []


def conturi_clipper():
    """Conturile pe care postează clipperul (ex. @borduratv). Sofia nu le folosește niciodată."""
    try:
        c = json.load(open(CLIPPER_CFG, encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {str(x or '').lstrip('@').lower() for x in [p.get('cont_postare') for p in c.get('creatori') or []]
            + list(c.get('conturi_impartire') or [])} - {''}


def al_clipperului(cont):
    return str(cont.get('username') or '').lstrip('@').lower() in conturi_clipper()


def incarca(cale):
    """Urcă un video la Zernio printr-o adresă presemnată și întoarce adresa publică a fișierului."""
    cod, r = cere('POST', '/media/presign', {'filename': os.path.basename(cale), 'contentType': 'video/mp4',
                                             'size': os.path.getsize(cale)})
    if cod != 200 or not r.get('uploadUrl') or not r.get('publicUrl'):
        raise RuntimeError(f'Zernio n-a dat adresa de încărcare ({cod}: {eroare(r)})')
    p = subprocess.run([CURL, '-sS', '-f', '-m', '1800', '-H', 'Content-Type: video/mp4', '-T', cale, r['uploadUrl']],
                       capture_output=True, text=True, timeout=1900)
    if p.returncode != 0:
        raise RuntimeError(f'încărcarea clipului a căzut: {p.stderr.strip()[:200]}')
    return r['publicUrl']


def ciorna_tiktok(cale, cont, text=''):
    """Trimite clipul ca ciornă în inbox-ul TikTok al contului. Întoarce (stare, eroare) pentru TikTok."""
    corp = {'content': text, 'mediaItems': [{'type': 'video', 'url': incarca(cale)}],
            'platforms': [{'platform': 'tiktok', 'accountId': cont}],
            'tiktokSettings': {'draft': True, 'privacy_level': 'SELF_ONLY', 'allow_comment': True, 'allow_duet': False,
                               'allow_stitch': False, 'content_preview_confirmed': True, 'express_consent_given': True},
            'publishNow': True}
    cod, r = cere('POST', '/posts', corp, timeout=900)
    stare, gres = stare_post(r, cod)
    return stare, gres, (r.get('post') or {}).get('_id')


def stare_post(r, cod):
    """(stare, eroare) pentru TikTok din răspunsul Zernio la o postare."""
    post = r.get('post') or {}
    plat = (post.get('platforms') or r.get('platformResults') or [{}])[0]
    stare = plat.get('status') or post.get('status') or f'HTTP {cod}'
    gres = plat.get('errorMessage') or plat.get('error') or ('' if cod in (200, 201, 202, 207) else eroare(r))
    return stare, gres


FINALE = ('published', 'failed', 'cancelled')


def urmareste(post_id, minute=20, pas=30):
    """Așteaptă până când TikTok acceptă sau refuză clipul (Zernio: published / failed). Întoarce (stare, eroare)."""
    stare, gres = 'necunoscută', ''
    for _ in range(max(1, int(minute * 60 / pas))):
        cod, r = cere('GET', f'/posts/{post_id}')
        if cod == 200:
            stare, gres = stare_post(r, cod)
            if stare in FINALE or gres:
                break
        time.sleep(pas)
    return stare, gres


def verifica_si_ciorna(clip, trimite):
    """După ce Lucian trimite cheia: arată conturile conectate și pune clipul de test ca ciornă în TikTok."""
    try:
        lista = conturi()
    except RuntimeError as e:
        trimite(f'⚠️ Cheia Zernio e salvată, dar n-a mers: {e}\nTrimite-o din nou cu /zernio <cheie>.', sunet=False)
        return
    linii = '\n'.join(f"• {c.get('platform')}: @{c.get('username') or c.get('displayName')}" for c in lista) or '(niciunul)'
    text = f'🔑 Cheia Zernio e salvată pe Mac mini și merge. Conturi conectate:\n{linii}'
    tiktok = [c for c in lista if c.get('platform') == 'tiktok' and not al_clipperului(c)]
    if len(tiktok) != 1:
        trimite(text + f'\n\nCiorna de test pleacă doar când e conectat exact un cont TikTok (acum: {len(tiktok)}).', sunet=False)
        return
    if not os.path.exists(clip):
        trimite(text + '\n\nClipul de test nu e randat încă: scrie /sofia, apoi /zernio.', sunet=False)
        return
    trimite(text + '\n\n📤 Trimit clipul v3 ca ciornă în TikTok (urcarea durează 1–3 minute)…', sunet=False)
    try:
        stare, gres, post_id = ciorna_tiktok(clip, tiktok[0]['accountId'], 'Test ciornă — nu publica')
        if not gres and stare not in FINALE and post_id:
            stare, gres = urmareste(post_id)              # nu anunț „a ajuns” până nu confirmă TikTok
    except RuntimeError as e:
        stare, gres = 'failed', str(e)
    cont = tiktok[0].get('username') or tiktok[0].get('displayName')
    if gres or stare in ('failed', 'cancelled'):
        trimite(f'⚠️ Ciorna pentru @{cont} n-a mers ({stare}): {gres}', sunet=False)
    elif stare == 'published':
        trimite(f'📥 TikTok a primit ciorna în inbox-ul @{cont}. O găsești în aplicația TikTok, la Inbox (notificări). '
                'N-o publica: e clipul cu oferta abonamentului. Poți s-o ștergi.', sunet=False)
    else:
        trimite(f'⏳ Ciorna pentru @{cont} tot nu e confirmată de TikTok după 20 de minute (Zernio: {stare}). '
                'Verifică postarea în Zernio, la Posts.', sunet=False)


# ------------------------------------------------------------ coada Sofiei: programare, verificare, oprire
BLOC = threading.Lock()          # coada și /opreste nu scriu în același timp în fișierele cozii


def _scrie(cale, d):
    with open(cale + '.nou', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(cale + '.nou', cale)


PLATFORME = (('tiktok', 'TikTok'), ('youtube', 'YouTube'))     # același clip, aceeași oră, pe amândouă
ETICHETE_YOUTUBE = ['numerology', 'numerology reading', 'universal day', 'daily numerology', 'numerology today', 'spiritual']


def programeaza(clip, cand, fus, text, platforma, cont, titlu=None, coperta_ms=1500):
    """Urcă clipul și îl programează public pe platformă (cand=None: îl publică acum). Întoarce ID-ul postării Zernio."""
    corp = {'content': text, 'mediaItems': [{'type': 'video', 'url': incarca(clip)}]}
    if platforma == 'tiktok':
        corp['platforms'] = [{'platform': 'tiktok', 'accountId': cont}]
        corp['tiktokSettings'] = {'privacy_level': 'PUBLIC_TO_EVERYONE', 'allow_comment': True, 'allow_duet': False, 'allow_stitch': False,
                                  'content_preview_confirmed': True, 'express_consent_given': True, 'video_cover_timestamp_ms': coperta_ms}
    else:                                                 # YouTube: clip vertical sub 3 minute → Short, fără alt semnal
        corp['platforms'] = [{'platform': 'youtube', 'accountId': cont,
                              'platformSpecificData': {'title': (titlu or text.split('\n')[0]).strip()[:100],
                                                       'visibility': 'public', 'madeForKids': False}}]
        corp['tags'] = ETICHETE_YOUTUBE
    corp.update({'scheduledFor': cand, 'timezone': fus} if cand else {'publishNow': True})
    cod, r = cere('POST', '/posts', corp, timeout=300)
    pid = (r.get('post') or {}).get('_id')
    if cod not in (200, 201) or not pid:
        raise RuntimeError(f'Zernio n-a primit postarea ({cod}): {eroare(r)}')
    return pid


def coada(trimite, acum=None, video=None):
    """Programează clipurile noi din coadă; după ora lor verifică dacă au apărut pe TikTok și anunță rezultatul.
    video(cale, text) trimite clipul pe Telegram ca previzualizare (întoarce False dacă n-a mers)."""
    if not os.path.isdir(COADA) or not BLOC.acquire(blocking=False):
        return
    try:
        acum = acum or time.time()
        _aduce(acum)
        _coada(trimite, acum, video)
        _lipsa(trimite, acum)
    finally:
        BLOC.release()


def _descarca(url, tinta, timeout):
    """Descarcă url în fișierul tinta. Întoarce True doar dacă a venit întreg (curl -f: o pagină de eroare nu contează)."""
    try:
        r = subprocess.run([CURL, '-fsSL', '-m', str(timeout), '-o', tinta, url], capture_output=True, timeout=timeout + 15)
    except (OSError, subprocess.TimeoutExpired):
        r = None
    if r and r.returncode == 0 and os.path.exists(tinta):
        return True
    if os.path.exists(tinta):
        os.remove(tinta)
    return False


def _sha256(cale):
    h = hashlib.sha256()
    with open(cale, 'rb') as f:
        for bucata in iter(lambda: f.read(1 << 20), b''):
            h.update(bucata)
    return h.hexdigest()


def _aduce(acum):
    """Clipurile de pe GitHub pentru zilele de mâine până peste 3 zile: clipul întâi, verificat cu amprenta din manifest,
    apoi manifestul, ca restul cozii să vadă doar clipuri întregi. Ce nu se potrivește se reîncearcă la tura următoare."""
    azi = datetime.date.fromtimestamp(acum)
    for k in (1, 2, 3):
        zi = (azi + datetime.timedelta(days=k)).isoformat()
        man = os.path.join(COADA, f'{zi}.json')
        if os.path.exists(man):                           # deja în coadă (sau postat: manifestul rămâne)
            continue
        tmp = os.path.join(COADA, f'.{zi}.json.github')
        if not _descarca(f'{LIVRARE}/sofia-{zi}/{zi}.json', tmp, 60):
            continue
        try:
            d = json.load(open(tmp, encoding='utf-8'))
            bun = d.get('data_clip') == zi and d.get('fisier') == f'{zi}.mp4' and re.fullmatch(r'[0-9a-f]{64}', d.get('sha256', ''))
        except (OSError, ValueError, TypeError, AttributeError):
            bun = False
        os.remove(tmp)
        if not bun:
            continue
        clip = os.path.join(COADA, d['fisier'])
        if _descarca(f'{LIVRARE}/sofia-{zi}/{zi}.mp4', clip + '.github', 900):
            if _sha256(clip + '.github') == d['sha256']:
                os.replace(clip + '.github', clip)
                _scrie(man, d)
            else:
                os.remove(clip + '.github')


def _lipsa(trimite, acum):
    """După-amiaza: dacă lipsește clipul de mâine sau de poimâine, o alarmă pe zi (sarcina zilnică n-a livrat)."""
    t = datetime.datetime.fromtimestamp(acum)
    semn = os.path.join(COADA, '.alarma_lipsa')
    azi = t.date().isoformat()
    if t.hour < 12 or (os.path.exists(semn) and open(semn).read().strip() == azi):
        return
    are = {json.load(open(c, encoding='utf-8'))['data_clip'] for c in glob.glob(os.path.join(COADA, '*.json'))}
    lipsa = [z for z in ((t.date() + datetime.timedelta(days=k)).isoformat() for k in (1, 2)) if z not in are]
    if lipsa:
        open(semn, 'w').write(azi)
        trimite(f'⚠️ Lipsește clipul Sofiei pentru {", ".join(lipsa)}: fluxul zilnic de pe GitHub nu l-a livrat pe Mini. '
                f'Primul trebuie să plece la 20:00 în ziua dinainte.')


def _piste(d):
    """Pistele unui clip: (platformă, nume, dicționarul cu starea ei). TikTok își ține starea în manifest, YouTube în d['yt']."""
    for platforma, nume in PLATFORME:
        t = d if platforma == 'tiktok' else d.get('yt')
        if t is not None and t.get('stare', 'nou') != 'fara_cont':
            yield platforma, nume, t


def _coada(trimite, acum, video):
    conturi_z = None

    def cont_pentru(platforma):
        nonlocal conturi_z
        if conturi_z is None:
            conturi_z = conturi()
        gasite = [c for c in conturi_z if c.get('platform') == platforma and not al_clipperului(c)]   # nu @borduratv
        if len(gasite) > 1:
            raise RuntimeError(f'în Zernio sunt {len(gasite)} conturi {platforma}; trebuie să fie unul singur')
        return gasite[0] if gasite else None

    for cale in sorted(glob.glob(os.path.join(COADA, '*.json'))):
        d = json.load(open(cale, encoding='utf-8'))
        zi, ora = d['data_clip'], d['posteaza_la'][11:16]
        inainte = json.dumps(d, sort_keys=True)
        # YouTube s-a adăugat după ce unele clipuri erau deja programate pe TikTok: le dau și lor pista YouTube
        if 'yt' not in d and d.get('stare', 'nou') in ('nou', 'programat') and acum < d['utc'] + 6 * 3600:
            try:
                d['yt'] = {'stare': 'nou' if cont_pentru('youtube') else 'fara_cont'}
            except RuntimeError:
                pass
        # descriere schimbată după programare → o trimit la fiecare postare încă neplecată
        if d.get('descriere_noua'):
            if acum < d['utc'] - 60:
                picat = None
                for _, nume, t in _piste(d):
                    if t.get('stare') == 'programat' and not t.get('descriere_ok'):
                        cod, r = cere('PUT', f"/posts/{t['post_id']}", {'content': d['descriere_noua']})
                        if cod == 200:
                            t['descriere_ok'] = True
                        else:
                            picat = f'{nume} ({cod}): {eroare(r)}'
                if picat:
                    if not d.get('alerta_descriere'):
                        d['alerta_descriere'] = True
                        trimite(f'⚠️ Descrierea nouă a clipului pentru {zi} n-a ajuns la Zernio pe {picat}. Reîncerc.', sunet=False)
                    _scrie(cale, d)
                    continue
                if any(t.get('descriere_ok') for _, _, t in _piste(d)):
                    trimite(f'✏️ Descrierea clipului pentru {zi} e actualizată la Zernio.', sunet=False)
                d['descriere'] = d['descriere_noua']
            d.pop('descriere_noua')
            d.pop('alerta_descriere', None)
            for _, _, t in _piste(d):
                t.pop('descriere_ok', None)
        programate, plecate, aparute = [], [], []
        for platforma, nume, t in _piste(d):
            stare = t.get('stare', 'nou')
            if stare == 'nou':
                if acum > d['utc'] + 6 * 3600:            # Mini-ul a fost oprit mult după ora postării: nu mai are rost
                    t['stare'] = 'expirat'
                    trimite(f'⚠️ Clipul Sofiei pentru {zi} n-a plecat pe {nume} la ora lui și a trecut prea mult; nu-l mai postez acolo.')
                    continue
                try:
                    cont = cont_pentru(platforma)
                    if not cont:
                        raise RuntimeError(f'nu e conectat niciun cont {nume} în Zernio')
                    intarziat = acum >= d['utc'] - 120
                    t['post_id'] = programeaza(os.path.join(COADA, d['fisier']), None if intarziat else d['posteaza_la'], d['fus'],
                                               d['descriere'], platforma, cont['accountId'], titlu=d.get('titlu_youtube'))
                    t['stare'] = 'programat'
                    t.pop('alerta', None)
                    eticheta = f"{nume} (@{cont.get('username') or cont.get('displayName')})"
                    (plecate if intarziat else programate).append((platforma, eticheta))
                except RuntimeError as e:                 # încerc din nou la tura următoare; anunț o singură dată
                    if not t.get('alerta'):
                        t['alerta'] = True
                        trimite(f'⚠️ Clipul Sofiei pentru {zi} nu s-a putut programa pe {nume} încă: {e}. Reîncerc singur la 5 minute.', sunet=False)
            elif stare == 'programat' and acum > d['utc'] + 15 * 60:
                cod, r = cere('GET', f"/posts/{t['post_id']}")
                if cod != 200:
                    continue
                st, gres = stare_post(r, cod)
                if st == 'published':
                    t['stare'] = 'publicat'
                    aparute.append(nume)
                elif st in ('failed', 'cancelled') or gres:
                    t.update(stare='esuat', eroare=gres or st)
                    trimite(f'⚠️ Clipul Sofiei pentru {zi} NU a apărut pe {nume} ({st}): {gres}')
                elif acum > d['utc'] + 2 * 3600 and not t.get('alerta_verificare'):
                    t['alerta_verificare'] = True
                    trimite(f'⏳ Clipul Sofiei pentru {zi} tot nu e confirmat de {nume}, la 2 ore după ora lui (Zernio: {st}).', sunet=False)
        if programate:
            text = (f'📅 Clipul Sofiei pentru {zi} e programat la {ora}, ora României, pe {d["posteaza_la"][:10]}: '
                    f'{" și ".join(e for _, e in programate)}. Se publică singur. Ca să-l anulezi: /opreste {zi}')
            cu_video = any(p == 'tiktok' for p, _ in programate) and video
            if not (cu_video and video(os.path.join(COADA, d['fisier']), text)):
                trimite(text, sunet=False)
        if plecate:
            trimite(f'📤 Clipul Sofiei pentru {zi} a plecat acum spre {" și ".join(e for _, e in plecate)}; ora lui, {ora}, trecuse.', sunet=False)
        if aparute:
            gata = all(t.get('stare') == 'publicat' for _, _, t in _piste(d))
            clip = os.path.join(COADA, d['fisier'])
            if gata and os.path.exists(clip):             # Lucian: clipurile postate se șterg imediat de pe Mini
                os.remove(clip)
            trimite(f'✅ Clipul Sofiei pentru {zi} a apărut pe {" și ".join(aparute)}'
                    + ('; fișierul de pe Mini e șters.' if gata else '.'), sunet=False)
        if json.dumps(d, sort_keys=True) != inainte:
            _scrie(cale, d)


def opreste(zi, trimite):
    """/opreste <data>: anulează postarea programată a clipului din ziua aceea, pe toate platformele."""
    with BLOC:
        for cale in glob.glob(os.path.join(COADA, '*.json')):
            d = json.load(open(cale, encoding='utf-8'))
            if d['data_clip'] != zi:
                continue
            anulate, publicate = [], []
            for _, nume, t in _piste(d):
                st = t.get('stare', 'nou')
                if st == 'programat':                     # încă nepublicat: îl scot din Zernio cu totul
                    cod, r = cere('DELETE', f"/posts/{t['post_id']}")
                    if cod == 400 and 'invalid_resource_state' in json.dumps(r):
                        publicate.append(nume)
                        continue
                    if cod not in (200, 204):
                        trimite(f'⚠️ N-am putut anula clipul pentru {zi} pe {nume} ({cod}): {eroare(r)}', sunet=False)
                        continue
                elif st != 'nou':
                    if st == 'publicat':
                        publicate.append(nume)
                    continue
                t['stare'] = 'anulat'
                anulate.append(nume)
            _scrie(cale, d)
            if anulate:
                trimite(f'🛑 Clipul Sofiei pentru {zi} e anulat pe {" și ".join(anulate)}: nu se mai postează acolo.', sunet=False)
            if publicate:
                trimite(f'Clipul pentru {zi} e deja publicat pe {" și ".join(publicate)}; Zernio nu-l poate scoate de acolo, '
                        f'se șterge doar din aplicație.', sunet=False)
            if not anulate and not publicate:
                trimite(f'Clipul pentru {zi} nu mai are nicio postare de anulat.', sunet=False)
            return
        trimite(f'N-am găsit în coadă niciun clip pentru {zi}.', sunet=False)
