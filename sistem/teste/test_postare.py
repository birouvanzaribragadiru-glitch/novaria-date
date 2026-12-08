# Teste pentru postarea prin Zernio (postare.py), cu un curl fals care joacă rolul API-ului Zernio și al stocării.
# Comportamentul verificat: unde stă cheia, ce primește Lucian pe Telegram și ce cerere pleacă spre TikTok (ciornă, nu postare).
import ast, glob, importlib, json, os, shutil, stat, sys, tempfile, time

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AICI, '..'))
ast.parse(open(os.path.join(AICI, '..', 'postare.py')).read(), feature_version=(3, 9))   # merge pe Python-ul de pe Mac (3.9)

TMP = tempfile.mkdtemp()
APELURI = os.path.join(TMP, 'apeluri.jsonl')
CURL = os.path.join(TMP, 'curl')
open(CURL, 'w').write(f'''#!{sys.executable}
import json, os, sys
a = sys.argv[1:]; intrare = sys.stdin.read() if '-K' in a else ''
corp = None
if '--data-binary' in a:
    corp = json.load(open(a[a.index('--data-binary') + 1][1:]))
open({APELURI!r}, 'a').write(json.dumps({{'args': a, 'stdin': intrare, 'corp': corp}}) + '\\n')
url = a[-1]
def raspunde(cod, date):
    sys.stdout.write(json.dumps(date) + '\\n' + str(cod)); sys.exit(0)
if '-T' in a:
    sys.exit(0 if os.path.getsize(a[a.index('-T') + 1]) > 0 else 22)
if url.endswith('/v1/messages'):
    if 'x-api-key: cheie-claude' not in intrare:
        raspunde(401, {{'type': 'error', 'error': {{'type': 'authentication_error', 'message': 'invalid x-api-key'}}}})
    if os.environ.get('FAKE_CLAUDE_EROARE'):
        raspunde(400, {{'type': 'error', 'error': {{'type': 'invalid_request_error', 'message': os.environ['FAKE_CLAUDE_EROARE']}}}})
    raspunde(200, {{'content': [{{'type': 'text', 'text': 'ok'}}], 'usage': {{'input_tokens': 9, 'output_tokens': 1}}}})
if '/releases/download/' in url:
    sursa = os.path.join(os.environ.get('FAKE_LIVRARE', '/nu-exista'), *url.split('/releases/download/')[1].split('/'))
    if not os.path.exists(sursa):
        sys.exit(22)
    open(a[a.index('-o') + 1], 'wb').write(open(sursa, 'rb').read()); sys.exit(0)
if 'Bearer cheia-buna' not in intrare:
    raspunde(401, {{'error': 'Unauthorized'}})
if url.endswith('/accounts/health'):
    raspunde(200, {{'accounts': json.loads(os.environ.get('FAKE_CONTURI', '[]'))}})
if url.endswith('/media/presign'):
    raspunde(200, {{'uploadUrl': 'https://stocare.test/sus?sig=1', 'publicUrl': 'https://media.test/clip.mp4', 'expiresIn': 3600}})
if '/posts/' in url and a[a.index('-X') + 1] in ('DELETE', 'PUT'):
    raspunde(int(os.environ.get('FAKE_COD_ID', '200')), json.loads(os.environ.get('FAKE_RASP_ID', '{{"message": "ok"}}')))
if url.endswith('/posts/pyt') and os.environ.get('FAKE_GET_PYT'):
    raspunde(200, {{'post': {{'status': 'failed', 'platforms': [{{'platform': 'youtube', 'status': 'failed', 'errorMessage': 'Daily limit'}}]}}}})
if '/posts/' in url:
    raspunde(200, json.loads(os.environ.get('FAKE_GET',
             '{{"post": {{"_id": "p1", "status": "published", "platforms": [{{"platform": "tiktok", "status": "published"}}]}}}}')))
if url.endswith('/posts'):
    raspunde(int(os.environ.get('FAKE_COD', '200')), json.loads(os.environ.get('FAKE_POST',
             '{{"post": {{"_id": "p1", "status": "publishing", "platforms": [{{"platform": "tiktok", "status": "uploading"}}]}}}}')))
raspunde(404, {{'error': 'necunoscut'}})
''')
os.chmod(CURL, os.stat(CURL).st_mode | stat.S_IEXEC)
os.environ.update(TZ='Europe/Bucharest', SISTEM_ACASA=TMP, SOFIA_ACASA=TMP, POSTARE_CURL=CURL, ZERNIO_API='https://zernio.test/api/v1')
time.tzset()
import postare
importlib.reload(postare)
postare.time.sleep = lambda s: None

CLIP = os.path.join(TMP, 'clip.mp4')
open(CLIP, 'wb').write(b'\0' * 1000)
SOFIA = [{'accountId': 'tt1', 'platform': 'tiktok', 'username': 'contul_de_test'}]
mesaje = []
def trimite(text, sunet=True):
    mesaje.append(text)
def apeluri():
    return [json.loads(x) for x in open(APELURI)] if os.path.exists(APELURI) else []
def zernio():                                                  # doar apelurile spre Zernio (fără descărcările de pe GitHub)
    return [x for x in apeluri() if '/releases/download/' not in x['args'][-1]]
def curat():
    mesaje.clear()
    if os.path.exists(APELURI): os.remove(APELURI)

reusite = 0
def verifica(conditie, ce):
    global reusite
    if not conditie:
        print('PICAT:', ce); print('  mesaje:', mesaje); sys.exit(1)
    reusite += 1; print('ok  ', ce)

# 1. cheia se salvează doar pentru proprietar și nu apare în argumentele lui curl
postare.salveaza_cheie('  cheia-buna  ')
verifica(stat.S_IMODE(os.stat(postare.CHEI).st_mode) == 0o600 and postare.citeste_chei()['zernio'] == 'cheia-buna',
         'cheia stă în chei.json, citibilă doar de proprietar, fără spații')
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA)
postare.verifica_si_ciorna(CLIP, trimite)
toate = apeluri()
verifica(all('cheia-buna' not in ' '.join(x['args']) for x in toate) and any('cheia-buna' in x['stdin'] for x in toate),
         'cheia ajunge la curl prin stdin, niciodată în linia de comandă')
# 2. un cont TikTok + clipul randat → ciornă, nu postare
corp = [x['corp'] for x in toate if x['corp'] and 'platforms' in x['corp']][0]
verifica(corp['tiktokSettings']['draft'] is True and corp['tiktokSettings']['privacy_level'] == 'SELF_ONLY' and corp['publishNow'] is True
         and corp['platforms'] == [{'platform': 'tiktok', 'accountId': 'tt1'}] and corp['mediaItems'][0]['url'] == 'https://media.test/clip.mp4',
         'cererea spre TikTok e ciornă (inbox), privată, cu clipul urcat și contul conectat')
verifica(any('-T' in x['args'] and CLIP in x['args'] for x in toate), 'clipul se urcă întreg la adresa presemnată')
verifica('merge' in mesaje[0] and '@contul_de_test' in mesaje[0] and mesaje[-1].startswith('📥 TikTok a primit ciorna în inbox-ul @contul_de_test'),
         'Lucian vede conturile conectate, apoi confirmarea ciornei abia după ce TikTok o acceptă (nu la „uploading”)')
verifica(any(x['args'][-1].endswith('/posts/p1') for x in toate), 'starea ciornei se urmărește după ID-ul postării')
# 2b. TikTok nu confirmă în 20 de minute → spune asta, nu „a ajuns”
curat(); os.environ['FAKE_GET'] = json.dumps({'post': {'status': 'publishing', 'platforms': [{'platform': 'tiktok', 'status': 'uploading'}]}})
postare.verifica_si_ciorna(CLIP, trimite)
verifica(mesaje[-1].startswith('⏳ Ciorna pentru @contul_de_test tot nu e confirmată') and len([x for x in apeluri() if x['args'][-1].endswith('/posts/p1')]) == 40,
         'fără confirmare de la TikTok în 20 de minute → mesaj „neconfirmată”, cu 40 de verificări la 30 s')
del os.environ['FAKE_GET']
# 3. cheie greșită → mesaj clar, nicio ciornă
curat(); postare.salveaza_cheie('cheia-rea')
postare.verifica_si_ciorna(CLIP, trimite)
verifica(len(mesaje) == 1 and 'n-a mers' in mesaje[0] and '401' in mesaje[0] and not any(x['corp'] for x in apeluri()),
         'cheie respinsă → un mesaj cu motivul, nimic trimis spre TikTok')
# 4. două conturi TikTok → nu ghicește în care pune ciorna
curat(); postare.salveaza_cheie('cheia-buna')
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA + [{'accountId': 'tt2', 'platform': 'tiktok', 'username': 'altul'}])
postare.verifica_si_ciorna(CLIP, trimite)
verifica(len(mesaje) == 1 and 'exact un cont TikTok' in mesaje[0] and not any(x['corp'] for x in apeluri()), 'mai multe conturi TikTok → nicio ciornă')
# 5. clipul încă nerandat → îi spune ce să facă
curat(); os.environ['FAKE_CONTURI'] = json.dumps(SOFIA)
postare.verifica_si_ciorna(CLIP + '.lipsa', trimite)
verifica(len(mesaje) == 1 and '/sofia' in mesaje[0], 'clip lipsă → îi spune să ruleze întâi /sofia')
# 6. TikTok refuză → mesaj cu eroarea de la platformă
curat()
os.environ.update(FAKE_COD='207', FAKE_POST=json.dumps({'post': {'status': 'failed', 'platforms': [
    {'platform': 'tiktok', 'status': 'failed', 'errorMessage': 'Daily draft limit reached'}]}}))
postare.verifica_si_ciorna(CLIP, trimite)
verifica(mesaje[-1].startswith('⚠️ Ciorna pentru @contul_de_test n-a mers (failed)') and 'Daily draft limit' in mesaje[-1],
         'ciornă refuzată de TikTok → mesaj cu motivul')

# 7. coada Sofiei: un clip nou se programează public, la ora din manifest, și Lucian primește cum îl anulează
for k in ('FAKE_COD', 'FAKE_POST', 'FAKE_GET'):
    os.environ.pop(k, None)
os.makedirs(postare.COADA)
ORA = 1_796_234_400                                              # 2 dec. 2026, 20:00 ora României
def manifest(zi, **alte):
    d = dict(data_clip=zi, fisier=f'{zi}.mp4', posteaza_la=f'{zi[:8]}0{int(zi[-1]) - 1}T20:00:00', fus='Europe/Bucharest',
             utc=ORA, descriere=f'text {zi}', stare='nou', **alte)
    open(os.path.join(postare.COADA, f'{zi}.mp4'), 'wb').write(b'\0' * 1000)
    json.dump(d, open(os.path.join(postare.COADA, f'{zi}.json'), 'w'))
def citeste(zi):
    return json.load(open(os.path.join(postare.COADA, f'{zi}.json')))
open(os.path.join(postare.COADA, '.alarma_lipsa'), 'w').write('2026-12-02')   # alarma de lipsă se testează separat (14)
curat(); manifest('2026-12-03')
postare.coada(trimite, acum=ORA - 15 * 3600)
corp = [x['corp'] for x in apeluri() if x['corp'] and 'platforms' in x['corp']][0]
ts = corp['tiktokSettings']
verifica(corp['scheduledFor'] == '2026-12-02T20:00:00' and corp['timezone'] == 'Europe/Bucharest' and 'publishNow' not in corp
         and ts['privacy_level'] == 'PUBLIC_TO_EVERYONE' and 'draft' not in ts and corp['content'] == 'text 2026-12-03',
         'clipul nou se programează public la 20:00 ora României, cu descrierea din manifest')
verifica(citeste('2026-12-03')['stare'] == 'programat' and citeste('2026-12-03')['post_id'] == 'p1'
         and mesaje[-1].startswith('📅 Clipul Sofiei pentru 2026-12-03 e programat') and '/opreste 2026-12-03' in mesaje[-1],
         'după programare: starea și ID-ul se salvează, Lucian primește ora și comanda de anulare')
# 8. până la ora postării nu se mai întâmplă nimic; după oră, „a apărut”
curat(); postare.coada(trimite, acum=ORA)
verifica(not zernio() and not mesaje, 'clip deja programat, înainte de oră → niciun apel, niciun mesaj')
postare.coada(trimite, acum=ORA + 20 * 60)
verifica(citeste('2026-12-03')['stare'] == 'publicat' and mesaje == ['✅ Clipul Sofiei pentru 2026-12-03 a apărut pe TikTok; fișierul de pe Mini e șters.']
         and not os.path.exists(os.path.join(postare.COADA, '2026-12-03.mp4')),
         'după oră, TikTok confirmă → „a apărut” o singură dată, iar clipul de pe Mini se șterge')
curat(); postare.coada(trimite, acum=ORA + 3600)
verifica(not zernio() and not mesaje, 'clip publicat → nu mai e verificat a doua oară')
# 9. TikTok îl refuză → alarmă cu motivul
curat(); manifest('2026-12-04')
postare.coada(trimite, acum=ORA - 3600)
os.environ['FAKE_GET'] = json.dumps({'post': {'status': 'failed', 'platforms': [{'platform': 'tiktok', 'status': 'failed', 'errorMessage': 'Spam risk'}]}})
postare.coada(trimite, acum=ORA + 20 * 60)
verifica(citeste('2026-12-04')['stare'] == 'esuat' and mesaje[-1].startswith('⚠️ Clipul Sofiei pentru 2026-12-04 NU a apărut') and 'Spam risk' in mesaje[-1],
         'TikTok refuză postarea → alarmă cu motivul platformei')
verifica(os.path.exists(os.path.join(postare.COADA, '2026-12-04.mp4')), 'clipul refuzat rămâne pe Mini (se poate posta de mână)')
del os.environ['FAKE_GET']
# 10. /opreste anulează postarea programată prin Zernio
curat(); os.remove(os.path.join(postare.COADA, '2026-12-04.json')); manifest('2026-12-04')
postare.coada(trimite, acum=ORA - 3600)
curat(); postare.opreste('2026-12-04', trimite)
verifica(any(x['args'][-1].endswith('/posts/p1') and 'DELETE' in x['args'] for x in apeluri()) and citeste('2026-12-04')['stare'] == 'anulat'
         and mesaje == ['🛑 Clipul Sofiei pentru 2026-12-04 e anulat pe TikTok: nu se mai postează acolo.'], '/opreste <data> anulează postarea programată')
curat(); postare.coada(trimite, acum=ORA + 3600)
verifica(not zernio(), 'clip anulat → coada nu-l mai atinge')
# 10b. /opreste pe un clip deja publicat → Zernio refuză ștergerea; Lucian află că se scoate doar din TikTok
curat(); os.remove(os.path.join(postare.COADA, '2026-12-04.json')); manifest('2026-12-04'); postare.coada(trimite, acum=ORA - 3600)
os.environ.update(FAKE_COD_ID='400', FAKE_RASP_ID=json.dumps({'error': 'Published posts cannot be deleted', 'code': 'invalid_resource_state'}))
curat(); postare.opreste('2026-12-04', trimite)
verifica(citeste('2026-12-04')['stare'] == 'programat' and 'deja publicat' in mesaje[-1], '/opreste pe un clip publicat → explică, nu marchează anulat')
os.environ.pop('FAKE_COD_ID'); os.environ.pop('FAKE_RASP_ID')
curat(); postare.opreste('2026-12-09', trimite)
verifica(mesaje == ['N-am găsit în coadă niciun clip pentru 2026-12-09.'], '/opreste cu o dată necunoscută → spune că nu există')
# 11. Zernio refuză programarea → o singură alarmă, apoi reîncearcă singur
for f in glob.glob(os.path.join(postare.COADA, '*.json')): os.remove(f)
curat(); manifest('2026-12-05'); os.environ['FAKE_COD'] = '400'
os.environ['FAKE_POST'] = json.dumps({'error': 'scheduledFor invalid'})
postare.coada(trimite, acum=ORA - 3600); postare.coada(trimite, acum=ORA - 3000)
verifica(len(mesaje) == 1 and 'nu s-a putut programa pe TikTok încă' in mesaje[0] and 'scheduledFor invalid' in mesaje[0]
         and citeste('2026-12-05')['stare'] == 'nou', 'programare refuzată → o alarmă, clipul rămâne în coadă')
os.environ.pop('FAKE_COD'); os.environ.pop('FAKE_POST')
curat(); postare.coada(trimite, acum=ORA - 2400)
verifica(citeste('2026-12-05')['stare'] == 'programat' and mesaje[-1].startswith('📅'), 'la tura următoare reușește singur')
# 12. Mini-ul pornește după ora postării → îl trimite imediat; mult prea târziu → îl lasă deoparte
for f in glob.glob(os.path.join(postare.COADA, '*.json')): os.remove(f)
curat(); manifest('2026-12-06'); postare.coada(trimite, acum=ORA + 3600)
corp = [x['corp'] for x in apeluri() if x['corp'] and 'platforms' in x['corp']][0]
verifica(corp.get('publishNow') is True and 'scheduledFor' not in corp and mesaje[-1].startswith('📤'),
         'ora a trecut de puțin → clipul pleacă imediat')
curat(); manifest('2026-12-07'); postare.coada(trimite, acum=ORA + 7 * 3600)
verifica(citeste('2026-12-07')['stare'] == 'expirat' and not [x for x in apeluri() if x['corp'] and 'platforms' in x['corp']],
         'la peste 6 ore după oră → nu-l mai postează și anunță')

# 12b. descriere schimbată după programare → PUT la Zernio înainte de oră, apoi manifestul o păstrează
for f in glob.glob(os.path.join(postare.COADA, '*.json')): os.remove(f)
curat(); manifest('2026-12-10'); postare.coada(trimite, acum=ORA - 5 * 3600)
d = citeste('2026-12-10'); d['descriere_noua'] = 'text nou 🎙️ AI voice'
json.dump(d, open(os.path.join(postare.COADA, '2026-12-10.json'), 'w'))
curat(); postare.coada(trimite, acum=ORA - 4 * 3600)
put = [x for x in apeluri() if 'PUT' in x['args']]
verifica(len(put) == 1 and put[0]['args'][-1].endswith('/posts/p1') and put[0]['corp'] == {'content': 'text nou 🎙️ AI voice'}
         and citeste('2026-12-10')['descriere'] == 'text nou 🎙️ AI voice' and 'descriere_noua' not in citeste('2026-12-10')
         and mesaje == ['✏️ Descrierea clipului pentru 2026-12-10 e actualizată la Zernio.'], 'descrierea nouă ajunge la Zernio o singură dată')
curat(); manifest('2026-12-11'); d = citeste('2026-12-11'); d['descriere_noua'] = 'alt text'
json.dump(d, open(os.path.join(postare.COADA, '2026-12-11.json'), 'w'))
postare.coada(trimite, acum=ORA - 5 * 3600)
corp = [x['corp'] for x in apeluri() if x['corp'] and 'platforms' in x['corp']][0]
verifica(corp['content'] == 'alt text' and not [x for x in apeluri() if 'PUT' in x['args']], 'clip încă neprogramat → pleacă direct cu descrierea nouă')

# 12c. YouTube conectat: același clip, aceeași oră, ca Short public; un singur mesaj pentru amândouă
YT = [{'accountId': 'yt1', 'platform': 'youtube', 'displayName': "Sofia's Spiritual Journey"}]
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA + YT)
for f in glob.glob(os.path.join(postare.COADA, '*.json')): os.remove(f)
curat(); manifest('2026-12-12'); postare.coada(trimite, acum=ORA - 5 * 3600)
corpuri = [x['corp'] for x in apeluri() if x['corp'] and 'platforms' in x['corp']]
yt = [c for c in corpuri if c['platforms'][0]['platform'] == 'youtube']
verifica(len(corpuri) == 2 and len(yt) == 1 and yt[0]['scheduledFor'] == corpuri[0]['scheduledFor'] == citeste('2026-12-12')['posteaza_la']
         and yt[0]['content'] == 'text 2026-12-12' and yt[0]['platforms'][0]['platformSpecificData'] == {'title': 'text 2026-12-12', 'visibility': 'public', 'madeForKids': False}
         and citeste('2026-12-12')['yt']['stare'] == 'programat',
         'YouTube: aceeași oră, aceeași descriere, public, nu pentru copii, titlul din primul rând')
verifica(len(mesaje) == 1 and 'TikTok (@' in mesaje[0] and "YouTube (@Sofia's Spiritual Journey)" in mesaje[0] and '/opreste 2026-12-12' in mesaje[0],
         'un singur mesaj „📅” pentru TikTok și YouTube')
os.environ['FAKE_GET'] = json.dumps({'post': {'status': 'published', 'platforms': [{'platform': 'tiktok', 'status': 'published'}]}})
curat(); postare.coada(trimite, acum=ORA + 20 * 60)
d = citeste('2026-12-12')
verifica(d['stare'] == 'publicat' and d['yt']['stare'] == 'publicat' and not os.path.exists(os.path.join(postare.COADA, '2026-12-12.mp4'))
         and mesaje == ['✅ Clipul Sofiei pentru 2026-12-12 a apărut pe TikTok și YouTube; fișierul de pe Mini e șters.'],
         'apărut pe amândouă → un mesaj „✅” și clipul de pe Mini șters')
# YouTube refuză: clipul rămâne pe Mini, alarmă doar pentru YouTube
curat(); manifest('2026-12-13'); postare.coada(trimite, acum=ORA - 5 * 3600)
d = citeste('2026-12-13'); d['yt']['post_id'] = 'pyt'; json.dump(d, open(os.path.join(postare.COADA, '2026-12-13.json'), 'w'))
os.environ['FAKE_GET_PYT'] = '1'
del os.environ['FAKE_GET']
curat(); postare.coada(trimite, acum=ORA + 20 * 60)
d = citeste('2026-12-13')
verifica(d['stare'] == 'publicat' and d['yt']['stare'] == 'esuat' and os.path.exists(os.path.join(postare.COADA, '2026-12-13.mp4'))
         and any('NU a apărut pe YouTube' in m and 'Daily limit' in m for m in mesaje) and any(m.endswith('a apărut pe TikTok.') for m in mesaje),
         'YouTube refuză → alarmă pentru YouTube, clipul rămâne pe Mini pentru postare de mână')
os.environ.pop('FAKE_GET_PYT')
# /opreste anulează pe amândouă
curat(); manifest('2026-12-14'); postare.coada(trimite, acum=ORA - 5 * 3600)
curat(); postare.opreste('2026-12-14', trimite)
sterse = [x for x in apeluri() if 'DELETE' in x['args']]
verifica(len(sterse) == 2 and citeste('2026-12-14')['yt']['stare'] == 'anulat'
         and mesaje == ['🛑 Clipul Sofiei pentru 2026-12-14 e anulat pe TikTok și YouTube: nu se mai postează acolo.'], '/opreste anulează pe TikTok și pe YouTube')
# un clip programat doar pe TikTok, dinainte de YouTube, primește și pista YouTube, la aceeași oră
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA)
curat(); manifest('2026-12-15'); postare.coada(trimite, acum=ORA - 5 * 3600)
verifica(citeste('2026-12-15')['yt'] == {'stare': 'fara_cont'}, 'fără cont YouTube → doar TikTok, ca înainte')
d = citeste('2026-12-15'); d.pop('yt'); json.dump(d, open(os.path.join(postare.COADA, '2026-12-15.json'), 'w'))
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA + YT)
curat(); postare.coada(trimite, acum=ORA - 4 * 3600)
corpuri = [x['corp'] for x in apeluri() if x['corp'] and 'platforms' in x['corp']]
verifica(len(corpuri) == 1 and corpuri[0]['platforms'][0]['platform'] == 'youtube' and corpuri[0]['scheduledFor'] == citeste('2026-12-15')['posteaza_la']
         and citeste('2026-12-15')['stare'] == 'programat' and mesaje and "YouTube (@Sofia's Spiritual Journey)" in mesaje[0] and 'TikTok' not in mesaje[0],
         'clip deja programat pe TikTok → se adaugă doar YouTube, la aceeași oră')
os.environ['FAKE_CONTURI'] = json.dumps(SOFIA)

# 13. previzualizarea: clipul programat vine pe Telegram cu mesajul ca descriere; dacă nu merge, doar textul
for f in glob.glob(os.path.join(postare.COADA, '*.json')): os.remove(f)
vazute = []
curat(); manifest('2026-12-08'); postare.coada(trimite, acum=ORA - 3600, video=lambda c, t: vazute.append((c, t)) or True)
verifica(len(vazute) == 1 and vazute[0][0].endswith('2026-12-08.mp4') and vazute[0][1].startswith('📅') and not mesaje,
         'clipul programat vine pe Telegram ca video, cu mesajul de programare')
curat(); manifest('2026-12-09'); postare.coada(trimite, acum=ORA - 3600, video=lambda c, t: False)
verifica(mesaje and mesaje[-1].startswith('📅 Clipul Sofiei pentru 2026-12-09'), 'video netrimis → vine măcar textul')
# 14. alarma de lipsă: după 12:00, dacă lipsește clipul de mâine sau de poimâine, o dată pe zi
for f in glob.glob(os.path.join(postare.COADA, '*.json')) + [os.path.join(postare.COADA, '.alarma_lipsa')]: os.remove(f)
curat(); manifest('2026-12-03')
postare.coada(trimite, acum=ORA - 9 * 3600)                     # 2 dec., 11:00 → încă nu
verifica(not [m for m in mesaje if 'Lipsește' in m], 'înainte de 12:00 nu se dă alarma de lipsă')
curat(); postare.coada(trimite, acum=ORA - 7 * 3600); postare.coada(trimite, acum=ORA - 6 * 3600)
verifica([m for m in mesaje if 'Lipsește' in m] == [m for m in mesaje if 'Lipsește clipul Sofiei pentru 2026-12-04:' in m] and len([m for m in mesaje if 'Lipsește' in m]) == 1,
         'la 13:00 lipsește clipul de poimâine (4 dec.) → o singură alarmă pe zi')
curat(); manifest('2026-12-04'); manifest('2026-12-05'); postare.coada(trimite, acum=ORA + 18 * 3600)   # 3 dec., 14:00
verifica(not [m for m in mesaje if 'Lipsește' in m], 'cu mâine și poimâine în coadă → nicio alarmă')

# 15. @borduratv (clipperul) conectat în același Zernio (4 dec.): clipurile Sofiei rămân pe contul Sofiei
postare.CLIPPER_CFG = os.path.join(TMP, 'config_clipper.json')
json.dump({'creatori': [{'id': 'adelin', 'cont_postare': 'borduratv'}]}, open(postare.CLIPPER_CFG, 'w'))
os.environ['FAKE_CONTURI'] = json.dumps([{'accountId': 'tt9', 'platform': 'tiktok', 'username': 'borduratv'}] + SOFIA)
for f in glob.glob(os.path.join(postare.COADA, '*')):
    os.remove(f)
open(os.path.join(postare.COADA, '.alarma_lipsa'), 'w').write('2099-01-01')
curat(); manifest('2026-12-08'); postare.coada(trimite, acum=ORA - 15 * 3600)
tinte = [x['corp']['platforms'][0]['accountId'] for x in apeluri() if x['corp'] and x['corp'].get('platforms')
         and x['corp']['platforms'][0]['platform'] == 'tiktok']
verifica(tinte == ['tt1'] and citeste('2026-12-08')['stare'] == 'programat' and not [m for m in mesaje if '⚠️' in m],
         'cu @borduratv conectat și el, clipul Sofiei se programează tot pe contul Sofiei, fără alarmă')

# 16. cheia API Claude (Lucian, 4 dec.): stă lângă cea Zernio, nu apare în comandă, iar /claudeapi spune dacă merge
import claude_api  # noqa: E402
os.environ['CLAUDE_API'] = 'https://api.test/v1/messages'
importlib.reload(claude_api)
postare.salveaza_cheie('cheia-buna')
postare.salveaza_cheie('cheie-claude', 'anthropic')
chei = json.load(open(postare.CHEI))
verifica(chei == {'zernio': 'cheia-buna', 'anthropic': 'cheie-claude'} and stat.S_IMODE(os.stat(postare.CHEI).st_mode) == 0o600,
         'cheia API Claude se salvează lângă cea Zernio, doar pentru utilizatorul Mini-ului')
curat()
text, uz = claude_api.intreaba(claude_api.HAIKU, 'salut', sistem='instrucțiuni lungi', max_tokens=7)
a = apeluri()[-1]
verifica(text == 'ok' and a['corp']['model'] == 'claude-haiku-5-5' and a['corp']['max_tokens'] == 7
         and a['corp']['system'][0]['cache_control'] == {'type': 'ephemeral', 'ttl': '1h'} and 'cheie-claude' not in ' '.join(a['args'])
         and 'x-api-key: cheie-claude' in a['stdin'],
         'apelul merge cu modelul cerut, instrucțiunile în cache, iar cheia nu apare în lista de procese')
curat(); claude_api.intreaba(claude_api.SONNET, 'salut', efort='low')
verifica(apeluri()[-1]['corp'].get('output_config') == {'effort': 'low'}, 'efortul mic ajunge la API (output_config.effort), ca să gândească puțin')
curat(); verifica(claude_api.verifica(trimite) and 'merge' in mesaje[-1], '/claudeapi: Lucian află că cheia merge')
os.environ['FAKE_CLAUDE_EROARE'] = 'Your credit balance is too low to access the Anthropic API.'
curat(); verifica(not claude_api.verifica(trimite) and 'credit balance is too low' in mesaje[-1] and 'Claude Console' in mesaje[-1],
                  'fără credit pe API: Lucian află motivul și ce are de făcut')
os.environ.pop('FAKE_CLAUDE_EROARE')

# 17. fluxul zilnic de pe GitHub (Lucian, 6 dec.): Mini-ul ia clipul din release-ul „sofia-<data>” și îl pune în coadă
import hashlib  # noqa: E402
os.environ['SOFIA_LIVRARE'] = 'https://github.test/x/releases/download'
os.environ['FAKE_LIVRARE'] = LIV = os.path.join(TMP, 'livrare')
importlib.reload(postare)
for f in glob.glob(os.path.join(postare.COADA, '*')):
    os.remove(f)
open(os.path.join(postare.COADA, '.alarma_lipsa'), 'w').write('2099-01-01')
def release(zi, continut=b'video-' * 500, **schimbat):
    os.makedirs(os.path.join(LIV, f'sofia-{zi}'), exist_ok=True)
    open(os.path.join(LIV, f'sofia-{zi}', f'{zi}.mp4'), 'wb').write(continut)
    d = dict(data_clip=zi, fisier=f'{zi}.mp4', posteaza_la=f'{zi}T20:00:00', fus='Europe/Bucharest', utc=ORA + 10 * 86400,
             descriere=f'text {zi}', stare='nou', sha256=hashlib.sha256(b'video-' * 500).hexdigest(), octeti=3000)
    d.update(schimbat)
    json.dump(d, open(os.path.join(LIV, f'sofia-{zi}', f'{zi}.json'), 'w'))
ACUM = 1_796_588_400                                             # 6 dec. 2026, 22:20 ora României
release('2026-12-08'); release('2026-12-11')
curat(); postare.coada(trimite, acum=ACUM)
verifica(open(os.path.join(postare.COADA, '2026-12-08.mp4'), 'rb').read() == b'video-' * 500 and citeste('2026-12-08')['descriere'] == 'text 2026-12-08',
         'clipul de mâine-poimâine din GitHub ajunge în coadă: întâi clipul, întreg, apoi manifestul')
verifica(not os.path.exists(os.path.join(postare.COADA, '2026-12-11.json')), 'zilele de peste mai mult de 3 zile nu se aduc încă')
verifica(sorted(os.listdir(postare.COADA)) == ['.alarma_lipsa', '2026-12-08.json', '2026-12-08.mp4'],
         'nu rămân fișiere pe jumătate în coadă')
curat(); postare.coada(trimite, acum=ACUM + 300)
verifica(not [x for x in apeluri() if '2026-12-08' in x['args'][-1] and '/releases/' in x['args'][-1]],
         'un clip deja în coadă (sau deja postat: manifestul rămâne) nu se mai descarcă')
release('2026-12-09', continut=b'stricat')
curat(); postare.coada(trimite, acum=ACUM)
verifica(not os.path.exists(os.path.join(postare.COADA, '2026-12-09.json')) and not os.path.exists(os.path.join(postare.COADA, '2026-12-09.mp4')),
         'un clip care nu se potrivește cu amprenta din manifest nu intră în coadă (se reîncearcă la tura următoare)')
release('2026-12-09', fisier='../alt.mp4')
curat(); postare.coada(trimite, acum=ACUM)
# 16. al doilea cont al clipperului (@romanianlegends, 8 dec.): nici pe el nu postează Sofia
postare.CLIPPER_CFG = os.path.join(TMP, 'config_clipper.json')
json.dump({'creatori': [{'id': 'adelin', 'cont_postare': 'borduratv'}], 'conturi_impartire': ['borduratv', '@RomanianLegends']},
          open(postare.CLIPPER_CFG, 'w'))
verifica(postare.conturi_clipper() == {'borduratv', 'romanianlegends'}
         and postare.al_clipperului({'username': 'romanianlegends'}) and not postare.al_clipperului(SOFIA[0]),
         'contul cu care clipperul își împarte clipurile e și el al clipperului; Sofia rămâne pe contul ei')

verifica(not os.path.exists(os.path.join(postare.COADA, '2026-12-09.json')) and not os.path.exists(os.path.join(TMP, 'alt.mp4')),
         'un manifest cu alt nume de fișier decât ziua lui e refuzat')

print(f'\n{reusite} verificări trecute')
shutil.rmtree(TMP)
