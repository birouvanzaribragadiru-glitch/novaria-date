#!/usr/bin/env python3
# Postarea prin Zernio (API oficial; Zernio are aprobarea TikTok, deci nu ne trebuie aplicație proprie la TikTok).
# Cheia stă doar pe Mac mini, în ~/SistemAI/chei.json (chmod 600): n-apare în jurnale, în mesaje sau în depozit.
# Lucian o trimite botului cu /zernio <cheie>; botul îi șterge mesajul, o salvează și verifică conturile conectate.
# Ciornele TikTok ajung în inbox-ul din aplicația TikTok: nu se publică nimic până nu apasă Lucian „Postează” acolo.
# Coada Sofiei (~/SofiaStudio/de_postat): fiecare clip vine cu un .json (descriere, ora postării); Mini-ul îl programează
# prin Zernio, care îl publică singur la ora lui; după oră, Mini-ul verifică dacă a apărut și anunță pe Telegram.
import datetime, glob, json, os, subprocess, tempfile, threading, time

ACASA = os.path.expanduser(os.environ.get('SISTEM_ACASA', '~/SistemAI'))
CHEI = os.path.join(ACASA, 'chei.json')
API = os.environ.get('ZERNIO_API', 'https://zernio.com/api/v1')
CURL = os.environ.get('POSTARE_CURL', '/usr/bin/curl')
COADA = os.path.join(os.path.expanduser(os.environ.get('SOFIA_ACASA', '~/SofiaStudio')), 'de_postat')


def citeste_chei():
    try:
        return json.load(open(CHEI, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def salveaza_cheie(cheie):
    chei = citeste_chei()
    chei['zernio'] = cheie.strip()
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
    tiktok = [c for c in lista if c.get('platform') == 'tiktok']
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


def programeaza(clip, cand, fus, text, cont, coperta_ms=1500):
    """Urcă clipul și îl programează public pe TikTok (cand=None: îl publică acum). Întoarce ID-ul postării."""
    corp = {'content': text, 'mediaItems': [{'type': 'video', 'url': incarca(clip)}],
            'platforms': [{'platform': 'tiktok', 'accountId': cont}],
            'tiktokSettings': {'privacy_level': 'PUBLIC_TO_EVERYONE', 'allow_comment': True, 'allow_duet': False, 'allow_stitch': False,
                               'content_preview_confirmed': True, 'express_consent_given': True, 'video_cover_timestamp_ms': coperta_ms}}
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
        _coada(trimite, acum, video)
        _lipsa(trimite, acum)
    finally:
        BLOC.release()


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
        trimite(f'⚠️ Lipsește clipul Sofiei pentru {", ".join(lipsa)}: sarcina zilnică nu l-a livrat pe Mini. '
                f'Primul trebuie să plece la 20:00 în ziua dinainte.')


def _coada(trimite, acum, video):
    tiktok = None
    for cale in sorted(glob.glob(os.path.join(COADA, '*.json'))):
        d = json.load(open(cale, encoding='utf-8'))
        stare, zi, ora = d.get('stare', 'nou'), d['data_clip'], d['posteaza_la'][11:16]
        if d.get('descriere_noua'):
            if stare == 'programat' and acum < d['utc'] - 60:
                cod, r = cere('PUT', f"/posts/{d['post_id']}", {'content': d['descriere_noua']})
                if cod != 200:
                    if not d.get('alerta_descriere'):
                        d['alerta_descriere'] = True
                        _scrie(cale, d)
                        trimite(f'⚠️ Descrierea nouă a clipului pentru {zi} n-a ajuns la Zernio ({cod}): {eroare(r)}. Reîncerc.', sunet=False)
                    continue
                trimite(f'✏️ Descrierea clipului pentru {zi} e actualizată la Zernio.', sunet=False)
            if stare in ('nou', 'programat') and (stare == 'nou' or acum < d['utc'] - 60):
                d['descriere'] = d['descriere_noua']
            d.pop('descriere_noua'); d.pop('alerta_descriere', None)
            _scrie(cale, d)
        if stare == 'nou':
            if acum > d['utc'] + 6 * 3600:                # Mini-ul a fost oprit mult după ora postării: nu mai are rost
                d['stare'] = 'expirat'
                trimite(f'⚠️ Clipul Sofiei pentru {zi} n-a plecat la ora lui și a trecut prea mult; nu-l mai postez.')
            else:
                try:
                    if tiktok is None:
                        tiktok = [c for c in conturi() if c.get('platform') == 'tiktok']
                    if len(tiktok) != 1:
                        raise RuntimeError(f'în Zernio trebuie să fie conectat exact un cont TikTok (acum: {len(tiktok)})')
                    intarziat = acum >= d['utc'] - 120
                    d['post_id'] = programeaza(os.path.join(COADA, d['fisier']), None if intarziat else d['posteaza_la'],
                                               d['fus'], d['descriere'], tiktok[0]['accountId'])
                    d['stare'] = 'programat'
                    cont = tiktok[0].get('username') or tiktok[0].get('displayName')
                    if intarziat:
                        text = f'📤 Clipul Sofiei pentru {zi} a plecat acum spre TikTok (@{cont}); ora lui, {ora}, trecuse.'
                    else:
                        text = (f'📅 Clipul Sofiei pentru {zi} e programat pe TikTok (@{cont}) la {ora}, ora României, pe '
                                f'{d["posteaza_la"][:10]}. Se publică singur. Ca să-l anulezi: /opreste {zi}')
                    if not (video and video(os.path.join(COADA, d['fisier']), text)):
                        trimite(text, sunet=False)
                except RuntimeError as e:                 # încerc din nou la tura următoare; anunț o singură dată
                    if d.get('alerta'):
                        continue
                    d['alerta'] = True
                    trimite(f'⚠️ Clipul Sofiei pentru {zi} nu s-a putut programa încă: {e}. Reîncerc singur la 5 minute.', sunet=False)
            _scrie(cale, d)
        elif stare == 'programat' and acum > d['utc'] + 15 * 60:
            cod, r = cere('GET', f"/posts/{d['post_id']}")
            if cod != 200:
                continue
            st, gres = stare_post(r, cod)
            if st == 'published':
                d['stare'] = 'publicat'
                clip = os.path.join(COADA, d['fisier'])
                if os.path.exists(clip):                  # Lucian: clipurile postate se șterg imediat de pe Mini
                    os.remove(clip)
                trimite(f'✅ Clipul Sofiei pentru {zi} a apărut pe TikTok; fișierul de pe Mini e șters.', sunet=False)
            elif st in ('failed', 'cancelled') or gres:
                d.update(stare='esuat', eroare=gres or st)
                trimite(f'⚠️ Clipul Sofiei pentru {zi} NU a apărut pe TikTok ({st}): {gres}')
            elif acum > d['utc'] + 2 * 3600 and not d.get('alerta_verificare'):
                d['alerta_verificare'] = True
                trimite(f'⏳ Clipul Sofiei pentru {zi} tot nu e confirmat de TikTok, la 2 ore după ora lui (Zernio: {st}).', sunet=False)
            else:
                continue
            _scrie(cale, d)


def opreste(zi, trimite):
    """/opreste <data>: anulează postarea programată a clipului din ziua aceea."""
    with BLOC:
        for cale in glob.glob(os.path.join(COADA, '*.json')):
            d = json.load(open(cale, encoding='utf-8'))
            if d['data_clip'] != zi:
                continue
            if d.get('stare', 'nou') == 'programat':           # încă nepublicat: îl scot din Zernio cu totul
                cod, r = cere('DELETE', f"/posts/{d['post_id']}")
                if cod == 400 and 'invalid_resource_state' in json.dumps(r):
                    trimite(f'Clipul pentru {zi} e deja publicat pe TikTok; Zernio nu-l poate scoate de acolo, '
                            f'se șterge doar din aplicația TikTok.', sunet=False)
                    return
                if cod not in (200, 204):
                    trimite(f'⚠️ N-am putut anula clipul pentru {zi} ({cod}): {eroare(r)}', sunet=False)
                    return
            elif d.get('stare', 'nou') != 'nou':
                trimite(f'Clipul pentru {zi} e deja „{d["stare"]}”; nu mai am ce anula.', sunet=False)
                return
            d['stare'] = 'anulat'
            _scrie(cale, d)
            trimite(f'🛑 Clipul Sofiei pentru {zi} e anulat: nu se mai postează.', sunet=False)
            return
        trimite(f'N-am găsit în coadă niciun clip pentru {zi}.', sunet=False)
