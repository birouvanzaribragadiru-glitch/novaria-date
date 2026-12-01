#!/usr/bin/env python3
# Postarea prin Zernio (API oficial; Zernio are aprobarea TikTok, deci nu ne trebuie aplicație proprie la TikTok).
# Cheia stă doar pe Mac mini, în ~/SistemAI/chei.json (chmod 600): n-apare în jurnale, în mesaje sau în depozit.
# Lucian o trimite botului cu /zernio <cheie>; botul îi șterge mesajul, o salvează și verifică conturile conectate.
# Ciornele TikTok ajung în inbox-ul din aplicația TikTok: nu se publică nimic până nu apasă Lucian „Postează” acolo.
import json, os, subprocess, tempfile, time

ACASA = os.path.expanduser(os.environ.get('SISTEM_ACASA', '~/SistemAI'))
CHEI = os.path.join(ACASA, 'chei.json')
API = os.environ.get('ZERNIO_API', 'https://zernio.com/api/v1')
CURL = os.environ.get('POSTARE_CURL', '/usr/bin/curl')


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
