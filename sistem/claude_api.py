#!/usr/bin/env python3
# Apeluri la API-ul Claude de pe Mac mini, plătite din creditul API, nu din creditele de chat ale lui Lucian
# (Lucian, 4 dec. 2026: automatizarea clipperului consuma prea mult prin sarcina Claude).
# Cheia stă doar pe Mini, în ~/SistemAI/chei.json (chmod 600), sub „anthropic”: n-apare în jurnale, în mesaje sau în depozit.
# Lucian o trimite botului cu /claudeapi <cheie>; botul îi șterge mesajul, o salvează și o încearcă.
import base64, json, os, subprocess, tempfile

import postare                                            # unde stau cheile (citeste_chei / salveaza_cheie)

API = os.environ.get('CLAUDE_API', 'https://api.anthropic.com/v1/messages')
CURL = os.environ.get('POSTARE_CURL', '/usr/bin/curl')
HAIKU = 'claude-haiku-5-5'
SONNET = 'claude-sonnet-5-5'


def intreaba(model, continut, sistem='', max_tokens=4000, timeout=300, efort=None):
    """Un mesaj la Claude. `continut`: text sau listă de blocuri (text / imagine). Întoarce (textul răspunsului, uz).
    Ridică RuntimeError cu motivul dat de API (cheie greșită, credit terminat, model indisponibil)."""
    cheie = postare.citeste_chei().get('anthropic')
    if not cheie:
        raise RuntimeError('nu e salvată nicio cheie API Claude (trimite-o botului cu /claudeapi <cheie>)')
    corp = {'model': model, 'max_tokens': max_tokens, 'messages': [{'role': 'user', 'content': continut}]}
    if efort:                                             # „low”: gândește puțin sau deloc; gândirea era cea mai mare parte din cost
        corp['output_config'] = {'effort': efort}
    if sistem:                                            # instrucțiunile se repetă la fiecare cerere: le ține o oră în cache
        corp['system'] = [{'type': 'text', 'text': sistem, 'cache_control': {'type': 'ephemeral', 'ttl': '1h'}}]   # cererile vin la ~5–30 min
    fd, tmp = tempfile.mkstemp(dir=postare.ACASA, suffix='.json')
    with os.fdopen(fd, 'w') as f:
        json.dump(corp, f)
    cheie = cheie.replace('\\', '\\\\').replace('"', '\\"')
    try:
        r = subprocess.run([CURL, '-sS', '-m', str(timeout), '-X', 'POST', '-K', '-', '-w', '\n%{http_code}',
                            '-H', 'content-type: application/json', '-H', 'anthropic-version: 2023-06-01',
                            '--data-binary', '@' + tmp, API],
                           input=f'header = "x-api-key: {cheie}"\n', capture_output=True, text=True, timeout=timeout + 15)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f'fără răspuns de la API-ul Claude ({type(e).__name__})')
    finally:
        os.remove(tmp)
    text, _, cod = r.stdout.rpartition('\n')
    try:
        date = json.loads(text) if text.strip() else {}
    except ValueError:
        date = {'error': {'message': text.strip()[:200]}}
    if not cod.startswith('2') or date.get('type') == 'error' or 'error' in date:
        e = date.get('error') or {}
        raise RuntimeError(f"API-ul Claude a răspuns {cod}: {e.get('message') or e}"[:300])
    text = ''.join(b.get('text', '') for b in date.get('content') or [] if b.get('type') == 'text')
    if date.get('stop_reason') == 'max_tokens':           # gândirea și răspunsul au depășit `max_tokens`: JSON-ul e tăiat sau lipsește
        raise RuntimeError(f'răspunsul s-a tăiat la {max_tokens} de tokeni')
    return text, date.get('usage') or {}


def imagine(cale):
    """Un bloc de imagine (JPEG) pentru `intreaba`."""
    return {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                        'data': base64.b64encode(open(cale, 'rb').read()).decode()}}


def verifica(trimite):
    """După /claudeapi: încearcă cheia cu cel mai ieftin model și spune pe Telegram dacă merge."""
    try:
        intreaba(HAIKU, 'Răspunde doar cu: ok', max_tokens=5, timeout=60)
    except RuntimeError as e:
        trimite(f'⚠️ Cheia API Claude e salvată pe Mac mini, dar n-a mers: {e}\n'
                'Dacă scrie de credit, pune credit în Claude Console; altfel trimite cheia din nou cu /claudeapi <cheie>.', sunet=False)
        return False
    trimite('🔑 Cheia API Claude e salvată pe Mac mini și merge.', sunet=False)
    return True
