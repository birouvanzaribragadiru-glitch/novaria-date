# Teste pentru felia 1 (panou + alarme). Rulează pe Linux cu launchctl/sysctl/pgrep falși și Telegram simulat.
# Comportamentul verificat: ce mesaje primește Lucian și ce arată panoul, nu detaliile interne.
import ast, importlib.util, json, os, shutil, sys, tempfile, threading, time, urllib.request, urllib.error

AICI = os.path.dirname(os.path.abspath(__file__))
COD = os.path.join(AICI, '..', 'sistem.py')
FAKE = tempfile.mkdtemp()
ACASA = tempfile.mkdtemp()
CLIP = tempfile.mkdtemp()                                    # datele Clipperului TikTok (în loc de ~/Movies/ClipperTikTok)
os.environ['FAKE'] = FAKE
os.environ['SISTEM_ACASA'] = ACASA
os.environ['PATH'] = os.path.join(AICI, 'bin') + ':' + os.environ['PATH']

ast.parse(open(COD).read(), feature_version=(3, 9))          # merge pe Python-ul de pe Mac (3.9)

joburi = {'ro.lucian.cryptoradar': {'pid': 101}, 'ro.novaria.studio': {'pid': 102}, 'ro.novaria.colector': {'exit': 0}}
def seteaza(**schimbari):
    for k, v in schimbari.items():
        if v is None: joburi.pop(k, None)
        else: joburi[k] = v
    json.dump(joburi, open(os.path.join(FAKE, 'joburi.json'), 'w'))
seteaza()
open(os.path.join(FAKE, 'boot.txt'), 'w').write('1764140000')
open(os.path.join(FAKE, 'procese.txt'), 'w').write('Google Chrome\n')
json.dump({'telegram_token': 'x', 'telegram_chat_id': '42', 'port': 18790, 'clipper_date': CLIP, 'adresa': '127.0.0.1', 'prag_disc_gb': 1, 'liniste': [23, 7],
           'verificari': [
               {'id': 'cr', 'nume': 'CryptoRadar', 'fel': 'launchd', 'eticheta': 'ro.lucian.cryptoradar', 'permanent': True},
               {'id': 'st', 'nume': 'Novaria Studio', 'fel': 'launchd', 'eticheta': 'ro.novaria.studio', 'permanent': True},
               {'id': 'co', 'nume': 'Colectorul Novaria', 'fel': 'launchd', 'eticheta': 'ro.novaria.colector', 'permanent': False},
               {'id': 'chrome', 'nume': 'Chrome (pentru colector)', 'fel': 'proces', 'proces': 'Google Chrome'},
               {'id': 'disc', 'nume': 'Spațiu pe disc', 'fel': 'disc'}]},
          open(os.path.join(ACASA, 'config.json'), 'w'))

spec = importlib.util.spec_from_file_location('sistem', COD)
s = importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
trimise = []
def tg_fals(metoda, campuri, timeout=30):
    trimise.append((metoda, dict(campuri)))
    return {'ok': True, 'result': []}
s.telegram = tg_fals
def mesaje(): return [c['text'] for m, c in trimise if m == 'sendMessage']

reusite = 0
def verifica(conditie, ce):
    global reusite
    if not conditie:
        print('PICAT:', ce); print('  mesaje:', mesaje()); sys.exit(1)
    reusite += 1; print('ok  ', ce)

T0 = 1764150000.0
# 1. totul merge → nicio alarmă
verifica(s.tura(T0) == [], 'când totul merge, nu primește niciun mesaj')
# 2. CryptoRadar cade → o alarmă
seteaza(**{'ro.lucian.cryptoradar': {'exit': 1}})
m = s.tura(T0 + 300)
verifica(len(m) == 1 and m[0].startswith('🔴 CryptoRadar') and 's-a oprit' in m[0], 'CryptoRadar oprit → o singură alarmă 🔴 cu motivul')
# 3. tot căzut, după 5 minute → liniște
verifica(s.tura(T0 + 600) == [], 'tot oprit după 5 minute → nu mai repetă alarma')
# 4. după 3 ore → reamintire
m = s.tura(T0 + 300 + 3 * 3600)
verifica(len(m) == 1 and m[0].startswith('⏰ Tot stricat: CryptoRadar'), 'tot oprit după 3 ore → o reamintire ⏰')
# 5. își revine → mesaj verde
seteaza(**{'ro.lucian.cryptoradar': {'pid': 111}})
m = s.tura(T0 + 4 * 3600)
verifica(len(m) == 1 and m[0].startswith('🟢 CryptoRadar și-a revenit'), 'CryptoRadar repornit → mesaj 🟢 „și-a revenit”')
# 6. Studio descărcat complet din launchd
seteaza(**{'ro.novaria.studio': None})
m = s.tura(T0 + 5 * 3600)
verifica(len(m) == 1 and 'Novaria Studio' in m[0] and 'nu e pornit deloc' in m[0], 'Novaria Studio scos din launchd → alarmă „nu e pornit deloc”')
seteaza(**{'ro.novaria.studio': {'pid': 102}}); s.tura(T0 + 5 * 3600 + 60)
# 7. job periodic: fără PID e normal; codul de ieșire ≠ 0 e problemă
verifica(s.citeste_stare()['verificari']['co']['ok'], 'colectorul periodic fără PID dar cu ieșire 0 → considerat OK')
seteaza(**{'ro.novaria.colector': {'exit': 78}})
m = s.tura(T0 + 6 * 3600)
verifica(len(m) == 1 and 'Colectorul Novaria' in m[0] and 'cod 78' in m[0], 'colectorul periodic cu eroare → alarmă cu codul')
seteaza(**{'ro.novaria.colector': {'exit': 0}}); s.tura(T0 + 6 * 3600 + 60)
# 8. Chrome închis
open(os.path.join(FAKE, 'procese.txt'), 'w').write('')
m = s.tura(T0 + 7 * 3600)
verifica(len(m) == 1 and 'Chrome' in m[0] and 'nu e deschis' in m[0], 'Chrome închis → alarmă')
open(os.path.join(FAKE, 'procese.txt'), 'w').write('Google Chrome\n'); s.tura(T0 + 7 * 3600 + 60)
# 9. disc aproape plin
s.PRAG_DISC_GB = 10 ** 9
m = s.tura(T0 + 8 * 3600)
verifica(len(m) == 1 and 'Spațiu pe disc' in m[0] and 'sub pragul' in m[0], 'disc sub prag → alarmă cu GB liberi')
s.PRAG_DISC_GB = 1; s.tura(T0 + 8 * 3600 + 60)
# 10. repornire
open(os.path.join(FAKE, 'boot.txt'), 'w').write('1764190000')
m = s.tura(T0 + 9 * 3600)
verifica(len(m) == 1 and m[0].startswith('🔄 Mac mini-ul a repornit'), 'Mac mini repornit → mesaj 🔄')
# 11. o verificare care aruncă eroare nu le oprește pe celelalte
vechi = s.FEL['disc']; s.FEL['disc'] = lambda v: 1 / 0
m = s.tura(T0 + 10 * 3600)
st = s.citeste_stare()['verificari']
verifica(len(m) == 1 and 'verificarea a dat eroare' in m[0] and st['cr']['ok'], 'verificare stricată → alarmă clară, restul merg')
s.FEL['disc'] = vechi; s.tura(T0 + 10 * 3600 + 60)
# 12. sunet: noaptea mesajele vin fără sunet, ziua cu sunet
trimise.clear(); s.LINISTE = [0, 24]; s.trimite('noapte')
verifica(trimise[-1][1]['disable_notification'] == 'true', 'în orele de liniște, alarma vine fără sunet')
s.LINISTE = [24, 0]; s.trimite('zi')
verifica(trimise[-1][1]['disable_notification'] == 'false', 'ziua, alarma vine cu sunet')
# 13. /stare: răspunde doar lui Lucian
raspunsuri = iter([{'ok': True, 'result': [
    {'update_id': 1, 'message': {'chat': {'id': 999}, 'text': '/stare'}},
    {'update_id': 2, 'message': {'chat': {'id': 42}, 'text': '/stare'}}]}])
def tg_ascultare(metoda, campuri, timeout=30):
    if metoda == 'getUpdates':
        try: return next(raspunsuri)
        except StopIteration: raise SystemExit
    return tg_fals(metoda, campuri, timeout)
trimise.clear(); s.telegram = tg_ascultare
try: s.asculta()
except SystemExit: pass
s.telegram = tg_fals
txt = [c for m, c in trimise if m == 'sendMessage']
verifica(len(txt) == 1 and txt[0]['chat_id'] == '42' and txt[0]['text'].startswith('✅ Totul merge') and 'CryptoRadar' in txt[0]['text'],
         '/stare → rezumat doar pentru chatul lui Lucian, străinii sunt ignorați')
# 13b. Clipperul TikTok: butoanele Postează / Aruncă și /clipper
def asculta_cu(actualizari):
    global raspunsuri
    raspunsuri = iter([{'ok': True, 'result': actualizari}])
    trimise.clear(); s.telegram = tg_ascultare
    try: s.asculta()
    except SystemExit: pass
    s.telegram = tg_fals
def cb(uid, chat, data, mid=77): return {'update_id': uid, 'callback_query': {'id': f'q{uid}', 'data': data, 'message': {'message_id': mid, 'chat': {'id': chat}}}}
dec = os.path.join(CLIP, 'decizii')
asculta_cu([cb(10, 999, 'clip:p:ep01abc')])
verifica(not os.path.exists(os.path.join(dec, 'ep01abc.json')) and not trimise, 'buton apăsat din alt chat → ignorat, nicio decizie')
asculta_cu([cb(11, 42, 'clip:p:ep01abc'), cb(12, 42, 'clip:a:mom02xyz', 78)])
d1, d2 = json.load(open(os.path.join(dec, 'ep01abc.json'))), json.load(open(os.path.join(dec, 'mom02xyz.json')))
verifica(d1['decizie'] == 'posteaza' and d1['mesaj_id'] == 77 and d2['decizie'] == 'arunca', 'Postează / Aruncă → decizia scrisă pentru clipper, cu mesajul')
ed = [c for m, c in trimise if m == 'editMessageReplyMarkup']
verifica(len(ed) == 2 and '✅ Aprobat' in ed[0]['reply_markup'] and '🗑 Aruncat' in ed[1]['reply_markup']
         and any(m == 'answerCallbackQuery' and c.get('text') == '✅ Aprobat: se postează' for m, c in trimise),
         'după apăsare, butoanele se înlocuiesc cu „✅ Aprobat” / „🗑 Aruncat” și Telegram confirmă')
asculta_cu([cb(13, 42, 'clip:p:../../config'), cb(14, 42, 'clip:x:ep01abc')])
verifica(sorted(os.listdir(dec)) == ['ep01abc.json', 'mom02xyz.json'] and not [1 for m, c in trimise if m == 'editMessageReplyMarkup'],
         'id ciudat sau buton deja folosit → nicio decizie nouă, niciun fișier în afara folderului')
asculta_cu([{'update_id': 15, 'message': {'chat': {'id': 42}, 'text': '/clipper'}}])
verifica('nu rulează' in mesaje()[-1], '/clipper fără clipper pornit → spune clar că nu rulează')
json.dump({'versiune': '0.1', 'actualizat': T0, 'gb_liberi': 95.2, 'inregistrari': {'cont_a': {'de_la': T0, 'gb': 1.2, 'transcris_min': 40}},
           'conturi': {'cont_a': {'live': True}, 'cont_b': {'live': False, 'eroare': None}, 'cont_c': {'eroare': 'TikRec indisponibil'}},
           'sesiuni': [{'folder': '2026-11-30_21-00_cont_a', 'etapa': 'inregistrare'}, {'folder': '2026-11-29_22-10_cont_b', 'etapa': 'trimis'}]},
          open(os.path.join(CLIP, 'stare_clipper.json'), 'w'))
asculta_cu([{'update_id': 16, 'message': {'chat': {'id': 42}, 'text': '/clipper'}}])
t = mesaje()[-1]
verifica('🔴 înregistrez @cont_a' in t and 'transcris live 40 min' in t and '⚪️ @cont_b: offline' in t and '⚠️ @cont_c: TikRec' in t and 'așteaptă decizia ta' in t and '95.2 GB' in t,
         '/clipper → ce înregistrează acum, conturile offline/cu eroare și ce așteaptă decizia')
# 13c. /acum: panoul clipperului într-un mesaj care se actualizează singur; „Nu-l posta” la postarea automată
shutil.copy(os.path.join(AICI, '..', 'clipper_panou.py'), ACASA)
asculta_cu([{'update_id': 17, 'message': {'chat': {'id': 42}, 'text': '/acum'}}])
pan = [c for m, c in trimise if m == 'sendMessage'][-1]
verifica(pan['text'].startswith('🖥 Mac mini acum') and 'Se actualizează singur până la' in pan['text'] and 'panou:r' in pan['reply_markup']
         and pan['disable_notification'] == 'true', '/acum → panoul clipperului, fără sunet, cu buton 🔄 și actualizare automată')
s.PANOU.update(id=500, ultima=0.0, text='vechi'); trimise.clear(); s.actualizeaza_panou()
ed = [c for m, c in trimise if m == 'editMessageText']
verifica(len(ed) == 1 and ed[0]['message_id'] == 500, 'cât e viu, panoul se editează singur când se schimbă ceva')
trimise.clear(); s.actualizeaza_panou()
verifica(not trimise, 'dar nu mai des de o dată la câteva secunde')
s.PANOU.update(pana_la=time.time() - 1, ultima=0.0); s.actualizeaza_panou()
verifica('Nu se mai actualizează singur' in [c for m, c in trimise if m == 'editMessageText'][-1]['text'], 'după 15 minute se oprește și spune asta')
trimise.clear(); s.PANOU['ultima'] = 0.0; s.actualizeaza_panou()
verifica(not trimise, 'oprit = nu mai editează nimic')
asculta_cu([cb(18, 42, 'panou:r', 500)])
verifica(any(m == 'answerCallbackQuery' and c.get('text') == 'Actualizat' for m, c in trimise) and s.PANOU['pana_la'] > time.time() + 800
         and any(m == 'editMessageText' for m, c in trimise), '🔄 → actualizare pe loc și încă 15 minute de actualizare automată')
coada = os.path.join(CLIP, 'de_publicat')
for ident, stare in (('20261130-apel01', 'aprobat'), ('20261130-apel02', 'postat')):
    os.makedirs(os.path.join(coada, ident))
    json.dump({'id': ident, 'stare': stare, 'titlu': 'x'}, open(os.path.join(coada, ident, 'info.json'), 'w'))
asculta_cu([cb(19, 999, 'clip:n:20261130-apel01')])
verifica(json.load(open(os.path.join(coada, '20261130-apel01', 'info.json')))['stare'] == 'aprobat', '„Nu-l posta” din alt chat → ignorat')
asculta_cu([cb(20, 42, 'clip:n:20261130-apel01', 80), cb(21, 42, 'clip:n:20261130-apel02', 81)])
i1, i2 = (json.load(open(os.path.join(coada, x, 'info.json'))) for x in ('20261130-apel01', '20261130-apel02'))
raspunsuri_cb = [c.get('text', '') for m, c in trimise if m == 'answerCallbackQuery']
verifica(i1['stare'] == 'anulat' and i2['stare'] == 'postat' and '🚫 Anulat' in [c for m, c in trimise if m == 'editMessageReplyMarkup'][0]['reply_markup']
         and any('deja postat' in r for r in raspunsuri_cb), '„Nu-l posta” scoate clipul din coadă; dacă e deja postat, spune cum îl ștergi')
# 13d. întrebări cu variante pe Telegram: butonul scrie răspunsul; un al doilea apăsat nu-l schimbă; propunerile la fel
os.makedirs(os.path.join(CLIP, 'intrebari'), exist_ok=True); os.makedirs(os.path.join(CLIP, 'propuneri'), exist_ok=True)
json.dump({'intrebare': 'Cum postăm?', 'variante': ['Hibrid', 'Automat', 'Aprobare'], 'stare': 'trimisa'}, open(os.path.join(CLIP, 'intrebari', 'postare.json'), 'w'))
json.dump({'titlu': 'x', 'stare': 'trimisa'}, open(os.path.join(CLIP, 'propuneri', '2026-12-01-1.json'), 'w'))
asculta_cu([cb(30, 999, 'q:postare:1'), cb(31, 42, 'q:postare:0', 90), cb(32, 42, 'q:postare:2', 90), cb(33, 42, 'prop:d:2026-12-01-1', 91), cb(34, 42, 'q:../x:0')])
qq = json.load(open(os.path.join(CLIP, 'intrebari', 'postare.json'))); pp = json.load(open(os.path.join(CLIP, 'propuneri', '2026-12-01-1.json')))
verifica(qq['stare'] == 'raspunsa' and qq['raspuns'] == 'Hibrid' and qq['raspuns_index'] == 0 and pp['stare'] == 'aprobata'
         and any('✔️ Hibrid' in c.get('reply_markup', '') for m_, c in trimise if m_ == 'editMessageReplyMarkup'),
         'butonul unei întrebări scrie răspunsul (doar din chatul lui Lucian, o singură dată); „Fă-o” aprobă propunerea')
# 13e. un buton apăsat pentru un clip deja decis / pierdut nu mai face nimic (nu se postează de două ori) și mesajul iese
json.dump({'vechi-1': {'stare': 'postat'}, 'pierdut-1': {'stare': 'pierdut'}, 'nou-1': {'stare': 'trimis'}}, open(os.path.join(CLIP, 'clipuri.json'), 'w'))
asculta_cu([cb(40, 42, 'clip:p:vechi-1', 120), cb(41, 42, 'clip:p:pierdut-1', 121), cb(42, 42, 'clip:p:nou-1', 122)])
verifica(not os.path.exists(os.path.join(dec, 'vechi-1.json')) and not os.path.exists(os.path.join(dec, 'pierdut-1.json'))
         and os.path.exists(os.path.join(dec, 'nou-1.json'))
         and any(m_ == 'deleteMessage' and str(c.get('message_id')) == '121' for m_, c in trimise)
         and any(m_ == 'answerCallbackQuery' and 'deja postat' in c.get('text', '') for m_, c in trimise),
         'buton pe un clip deja postat sau pierdut: nicio decizie nouă, „e deja postat”, mesajul pierdut se șterge')
os.remove(os.path.join(CLIP, 'clipuri.json'))
# 14. panoul
threading.Thread(target=lambda: s.ThreadingHTTPServer(('127.0.0.1', 18790), s.Panou).serve_forever(), daemon=True).start(); time.sleep(0.3)
seteaza(**{'ro.lucian.cryptoradar': {'exit': 1}}); s.tura(T0 + 11 * 3600)
pag = urllib.request.urlopen('http://127.0.0.1:18790/').read().decode()
verifica('1 din 5 au probleme' in pag and 'CryptoRadar' in pag and 'Spațiu pe disc' in pag and "class='card r'" in pag, 'panoul arată 5 sisteme, CryptoRadar marcat cu roșu')
js = json.loads(urllib.request.urlopen('http://127.0.0.1:18790/api/stare').read())
verifica(js['verificari']['cr']['ok'] is False and 'telegram_token' not in json.dumps(js), '/api/stare dă starea, fără token')
try: urllib.request.urlopen('http://127.0.0.1:18790/config.json'); verifica(False, '404')
except urllib.error.HTTPError as e: verifica(e.code == 404, 'config.json nu se poate citi din panou (404)')
# 15. alarmele nu ajung (chat ID greșit) → panoul o spune clar; când ajung din nou, avertismentul dispare
s.telegram = lambda m, c, timeout=30: {'ok': False, 'error_code': 400, 'description': 'Bad Request: chat not found'}
verifica(s.trimite('probă') is False, 'trimite() raportează eșecul')
pag = urllib.request.urlopen('http://127.0.0.1:18790/').read().decode()
verifica('Alarmele pe Telegram nu ajung: Bad Request: chat not found' in pag, 'panoul arată că alarmele nu ajung și de ce')
s.telegram = tg_fals; s.trimite('probă')
pag = urllib.request.urlopen('http://127.0.0.1:18790/').read().decode()
verifica('nu ajung' not in pag, 'după un mesaj reușit, avertismentul dispare')
verifica('verificari' in s.citeste_stare() and s.citeste_stare()['verificari']['cr']['nume'] == 'CryptoRadar', 'starea verificărilor rămâne întreagă după ce trimite() scrie')
# 16. raportul de dimineață: o dată pe zi, după 07:30, cu ce s-a întâmplat noaptea
from datetime import datetime as _dt
def la(zi, h, m): return _dt(2026, 11, zi, h, m).timestamp()
st = s.citeste_stare(); st.update({'ultimul_raport_zi': '2026-11-28', 'ultimul_raport_la': la(28, 7, 31), 'evenimente': []}); s.scrie_stare(st)
seteaza(**{'ro.lucian.cryptoradar': {'pid': 101}}); s.tura(la(28, 7, 0))
trimise.clear()
verifica(s.verifica_raport(la(29, 7, 10)) is False and not mesaje(), 'înainte de 07:30 nu trimite raportul')
open(os.path.join(FAKE, 'procese.txt'), 'w').write(''); s.tura(la(29, 2, 14))
open(os.path.join(FAKE, 'procese.txt'), 'w').write('Google Chrome\n'); s.tura(la(29, 2, 19))
trimise.clear()
verifica(s.verifica_raport(la(29, 7, 32)) is True, 'la 07:32 trimite raportul')
r = mesaje()[-1]
verifica(r.startswith('☀️ Noaptea pe Mac mini — duminică 29.11'), 'raportul începe cu ziua și data')
verifica('02:14 🔴 Chrome' in r and '02:19 🟢 Chrome' in r, 'raportul listează ce s-a stricat și ce și-a revenit noaptea, cu ora')
verifica('07:00' not in r and '✅ Totul merge' in r, 'nu repetă ce a fost înainte de raportul trecut; arată starea de acum')
verifica([c for m, c in trimise if m == 'sendMessage'][-1]['disable_notification'] == 'true', 'raportul vine fără sunet')
trimise.clear()
verifica(s.verifica_raport(la(29, 7, 37)) is False and not mesaje(), 'nu-l trimite a doua oară în aceeași zi')
verifica(s.verifica_raport(la(30, 7, 31)) is True and 'Liniște: nicio problemă' in mesaje()[-1], 'a doua zi, noapte liniștită → „Liniște”')
# 17. actualizarea automată (server local în loc de GitHub)
import hashlib, subprocess, functools, http.server
os.environ['NO_PROXY'] = os.environ['no_proxy'] = '127.0.0.1,localhost'
DEP = tempfile.mkdtemp()
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 18799), functools.partial(http.server.SimpleHTTPRequestHandler, directory=DEP)).serve_forever, daemon=True).start()
s.SURSA = 'http://127.0.0.1:18799/'
s.VERSIUNE = '1.3'                                    # testele de actualizare pornesc de la o versiune fixă
open(os.path.join(ACASA, 'sistem.py'), 'w').write('# versiunea instalata\n')
def publica(versiune, fisiere, sha_gresit=False, noutati='Raport mai clar.'):
    man = {'versiune': versiune, 'noutati': noutati, 'fisiere': []}
    for n, cod in fisiere.items():
        open(os.path.join(DEP, n), 'w').write(cod)
        man['fisiere'].append({'nume': n, 'sha256': '0' * 64 if sha_gresit else hashlib.sha256(cod.encode()).hexdigest()})
    json.dump(man, open(os.path.join(DEP, 'versiune.json'), 'w'))
instalat = lambda: open(os.path.join(ACASA, 'sistem.py')).read()
publica('1.3', {'sistem.py': 'x = 1\n'})
verifica(s.cauta_actualizare() is None, 'aceeași versiune → nu face nimic')
publica('1.4', {'sistem.py': 'x = 2\n'}, sha_gresit=True)
verifica(s.cauta_actualizare() is None and instalat() == '# versiunea instalata\n', 'fișier descărcat cu alt SHA-256 → refuzat, nimic schimbat')
publica('1.4', {'sistem.py': 'def f(:\n'})
verifica(s.cauta_actualizare() is None and instalat() == '# versiunea instalata\n', 'cod cu greșeală de scriere → refuzat, nimic schimbat')
publica('1.4', {'config.json': '{}'})
verifica(s.cauta_actualizare() is None, 'un fișier care nu e cod (config.json) → refuzat')
publica('1.4', {'porneste.py': 'x = 1\n'})
verifica(s.cauta_actualizare() is None, 'lansatorul nu poate fi înlocuit de o actualizare')
publica('1.4', {'sistem.py': 'x = 4\n'})
verifica(s.cauta_actualizare() == '1.4' and instalat() == 'x = 4\n' and open(os.path.join(ACASA, 'sistem.py.vechi')).read() == '# versiunea instalata\n',
         'versiune nouă bună → instalată, cea veche păstrată ca .vechi')
pr = json.load(open(os.path.join(ACASA, 'proba.json')))
verifica(pr['versiune'] == '1.4' and pr['de_la'] == '1.3' and pr['fisiere'] == ['sistem.py'], 'lasă proba.json pentru lansator')
trimise.clear(); s.VERSIUNE = '1.4'; s.confirma_pornirea(); s.VERSIUNE = '1.3'
verifica(not os.path.exists(os.path.join(ACASA, 'proba.json')) and mesaje() and mesaje()[-1].startswith('⬆️ Sistemul AI s-a actualizat singur: v1.3 → v1.4') and 'Raport mai clar.' in mesaje()[-1],
         'după pornire: anunță pe Telegram actualizarea, cu noutățile')
json.dump({'versiune': '1.5', 'de_la': '1.4'}, open(os.path.join(ACASA, 'revenit.json'), 'w'))
trimise.clear(); s.confirma_pornirea()
verifica('⚠️ Versiunea 1.5 n-a pornit' in mesaje()[-1] and s.citeste_stare().get('versiune_refuzata') == '1.5', 'după o revenire: anunță și ține minte versiunea refuzată')
publica('1.5', {'sistem.py': 'x = 5\n'})
verifica(s.cauta_actualizare() is None, 'nu mai încearcă versiunea refuzată')
# lansatorul, cu procese reale: versiunea nouă cade la pornire → după 3 încercări revine la cea veche
L = tempfile.mkdtemp(); env = dict(os.environ, SISTEM_ACASA=L)
shutil.copy(os.path.join(AICI, '..', 'porneste.py'), L)
open(os.path.join(L, 'sistem.py'), 'w').write('raise SystemExit(3)\n')
open(os.path.join(L, 'sistem.py.vechi'), 'w').write('import os\nopen(os.path.join(os.environ["SISTEM_ACASA"], "a_pornit"), "w").write("vechi")\n')
json.dump({'versiune': '2.0', 'de_la': '1.9', 'fisiere': ['sistem.py'], 'incercari': 0}, open(os.path.join(L, 'proba.json'), 'w'))
coduri = [subprocess.run([sys.executable, os.path.join(L, 'porneste.py')], env=env).returncode for _ in range(4)]
verifica(coduri[:3] == [3, 3, 3], 'versiunea stricată cade de 3 ori (launchd o tot repornește)')
verifica(coduri[3] == 0 and open(os.path.join(L, 'a_pornit')).read() == 'vechi' and json.load(open(os.path.join(L, 'revenit.json')))['versiune'] == '2.0'
         and not os.path.exists(os.path.join(L, 'proba.json')), 'a patra oară lansatorul pune la loc versiunea veche și notează revenirea')
# testul studioului Sofiei: o singură dată de la sine; /sofia îl repornește; o eroare nu oprește sistemul
import types
rulari = []
falsa = types.ModuleType('sofia')
falsa.test_si_raport = lambda: rulari.append(1) or {'secunde': 250}
sys.modules['sofia'] = falsa
s.test_sofia(); s.test_sofia()
verifica(len(rulari) == 1 and s.citeste_stare()['sofia_test']['secunde'] == 250, 'testul Sofiei rulează o singură dată de la sine și își ține minte rezultatul')
s.test_sofia(True)
verifica(len(rulari) == 2, '/sofia îl rulează din nou')
def cade(): raise RuntimeError('ffmpeg lipsește')
falsa.test_si_raport = cade; trimise.clear()
s.test_sofia(True)
verifica('ffmpeg lipsește' in s.citeste_stare()['sofia_test']['eroare'] and 'Testul studioului Sofiei a dat eroare' in mesaje()[-1],
         'testul care cade → mesaj cu eroarea, sistemul merge mai departe')
# /zernio <cheie>: cheia se salvează cu literele ei, mesajul cu cheia se șterge, apoi pornește testul; străinii sunt ignorați
salvate, testate = [], []
fz = types.ModuleType('postare')
fz.salveaza_cheie = salvate.append
fz.verifica_si_ciorna = lambda clip, trimite: testate.append(clip)
sys.modules['postare'] = fz; falsa.CLIP = '/clip/v3.mp4'
asculta_cu([{'update_id': 30, 'message': {'message_id': 501, 'chat': {'id': 999}, 'text': '/zernio CheiaStraina'}},
            {'update_id': 31, 'message': {'message_id': 502, 'chat': {'id': 42}, 'text': '/zernio AbC-Cheie_123'}}])
time.sleep(0.5)
verifica(salvate == ['AbC-Cheie_123'] and testate == ['/clip/v3.mp4'], '/zernio: cheia lui Lucian se salvează exact (majuscule păstrate) și pornește testul')
verifica([c.get('message_id') for m, c in trimise if m == 'deleteMessage'] == [502], 'mesajul cu cheia se șterge din Telegram; străinul e ignorat')
# /opreste <data>: anulează postarea din ziua aceea; fără dată, îi arată cum se scrie; străinii sunt ignorați
oprite = []
fz.opreste = lambda zi, trimite: oprite.append(zi)
trimise.clear()
asculta_cu([{'update_id': 40, 'message': {'message_id': 601, 'chat': {'id': 999}, 'text': '/opreste 2026-12-03'}},
            {'update_id': 41, 'message': {'message_id': 602, 'chat': {'id': 42}, 'text': '/opreste 2026-12-03'}},
            {'update_id': 42, 'message': {'message_id': 603, 'chat': {'id': 42}, 'text': '/opreste'}}])
time.sleep(0.5)
verifica(oprite == ['2026-12-03'] and 'Scrie /opreste urmat de data clipului' in mesaje()[-1], '/opreste: anulează doar la cererea lui Lucian, cu data dată')
# coada Sofiei: o eroare în postare ajunge în jurnal, nu oprește tura; auto-actualizarea așteaptă o postare în curs
def cade_coada(trimite, video=None): raise ValueError('json stricat')
fz.coada = cade_coada
s.coada_sofia()
verifica('coada Sofiei a dat eroare: ValueError: json stricat' in open(s.JURNAL).read(), 'eroarea din coadă se notează în jurnal')
import threading as _t
fz.BLOC = _t.Lock(); fz.BLOC.acquire()
cautate = []
s.cauta_actualizare = lambda: cautate.append(1) or False
s.actualizeaza_si_reporneste()
fz.BLOC.release(); s.actualizeaza_si_reporneste()
verifica(cautate == [1], 'cât timp o postare e în curs, sistemul nu se repornește pentru actualizare')
print(f'\n{reusite} verificări trecute')
shutil.rmtree(FAKE); shutil.rmtree(ACASA)
