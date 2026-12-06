#!/usr/bin/env python3
# Sistemul AI al lui Lucian — felia 1: panou + alarme, pe Mac mini.
# La fiecare 5 minute verifică sistemele care rulează pe Mac mini (CryptoRadar, Novaria Studio, colectorul, Chrome,
# spațiul pe disc, repornirile) și scrie pe Telegram doar când ceva se strică, când își revine și, cât timp e stricat,
# o dată la 3 ore. Panoul se deschide din rețeaua de acasă/birou; de oriunde, /stare în Telegram.
# Doar biblioteca standard Python (3.9+). Pornește singur la boot și se repornește dacă cade (launchd).
#
# Configurare: ~/SistemAI/config.json (o scrie Instalare.command; tokenul nu apare nicăieri altundeva)
import hashlib, html, json, os, plistlib, re, shutil, subprocess, sys, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACASA = os.path.expanduser(os.environ.get('SISTEM_ACASA', '~/SistemAI'))
CFG = json.load(open(os.path.join(ACASA, 'config.json'), encoding='utf-8'))
STARE_CALE = os.path.join(ACASA, 'stare.json')
JURNAL = os.path.join(ACASA, 'sistem.log')
INTERVAL = int(CFG.get('interval_secunde', 300))
REAMINTIRE = int(CFG.get('reamintire_ore', 3)) * 3600
PRAG_DISC_GB = float(CFG.get('prag_disc_gb', 15))
LINISTE = CFG.get('liniste', [23, 7])          # între orele astea, mesajele vin fără sunet
blocaj = threading.Lock()
VERSIUNE = '1.66'
CLIPPER = os.path.expanduser(CFG.get('clipper_date', '~/Movies/ClipperTikTok'))   # datele Clipperului TikTok
SURSA = CFG.get('actualizari_url', 'https://raw.githubusercontent.com/birouvanzaribragadiru-glitch/novaria-date/main/sistem/')


def jurnal(mesaj):
    try:
        if os.path.exists(JURNAL) and os.path.getsize(JURNAL) > 1_000_000:
            os.replace(JURNAL, JURNAL + '.1')
        with open(JURNAL, 'a', encoding='utf-8') as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {mesaj}\n")
    except OSError:
        pass


def ruleaza(cmd, intrare=None, timeout=30):
    try:
        r = subprocess.run(cmd, input=intrare, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return -1, ''


# ------------------------------------------------------------------ Telegram (prin curl: tokenul nu apare în lista de procese)
def telegram(metoda, campuri, timeout=30):
    token = CFG.get('telegram_token')
    if not token:
        return None
    args = ['/usr/bin/curl', '-s', '-m', str(timeout), '-K', '-']
    for k, v in campuri.items():
        args += ['--data-urlencode', f'{k}={v}']
    cod, iesire = ruleaza(args, intrare=f'url = "https://api.telegram.org/bot{token}/{metoda}"\n', timeout=timeout + 5)
    try:
        return json.loads(iesire) if cod == 0 else None
    except ValueError:
        return None


def trimite(text, sunet=True):
    acum = datetime.now().hour
    a, b = LINISTE
    noaptea = acum >= a or acum < b
    r = telegram('sendMessage', {'chat_id': CFG.get('telegram_chat_id', ''), 'text': text,
                                 'disable_notification': 'true' if (noaptea or not sunet) else 'false'})
    ok = bool(r and r.get('ok'))
    if not ok:
        jurnal('Telegram n-a primit mesajul: ' + text.splitlines()[0] + ' — ' + str((r or {}).get('description', 'fără răspuns')))
    with blocaj:                                          # panoul arată dacă alarmele chiar ajung
        st = citeste_stare()
        st['telegram'] = {'ok': ok, 'la': time.time(), 'eroare': None if ok else (r or {}).get('description', 'fără răspuns de la Telegram')}
        scrie_stare(st)
    return ok


# ------------------------------------------------------------------ verificările
def job_launchd(eticheta):
    """(rulează_acum, ultimul_cod_de_ieșire) pentru un job launchd al utilizatorului; None dacă nu e încărcat."""
    cod, iesire = ruleaza(['launchctl', 'list', eticheta])
    if cod != 0:
        return None
    pid = re.search(r'"PID"\s*=\s*(\d+)', iesire)
    ies = re.search(r'"LastExitStatus"\s*=\s*(-?\d+)', iesire)
    return bool(pid), int(ies.group(1)) if ies else 0


def verifica_job(v):
    st = job_launchd(v['eticheta'])
    if st is None:
        return False, 'nu e pornit deloc (launchd nu-l are încărcat)'
    ruleaza_acum, ies = st
    if v.get('permanent', True):
        return (True, 'rulează') if ruleaza_acum else (False, f's-a oprit (ultimul cod: {ies}); launchd încearcă să-l repornească')
    return (True, 'ultima rulare a mers') if ies == 0 else (False, f'ultima rulare a dat eroare (cod {ies})')


def verifica_proces(v):
    cod, _ = ruleaza(['pgrep', '-x', v['proces']])
    return (True, 'deschis') if cod == 0 else (False, 'nu e deschis')


def verifica_disc(_v):
    t, _, liber = shutil.disk_usage(CFG.get('disc', os.path.expanduser('~')))
    gb, total = liber / 1e9, t / 1e9
    text = f'{gb:.0f} GB liberi din {total:.0f} GB'
    return (gb >= PRAG_DISC_GB, text if gb >= PRAG_DISC_GB else text + f' (sub pragul de {PRAG_DISC_GB:.0f} GB)')


FEL = {'launchd': verifica_job, 'proces': verifica_proces, 'disc': verifica_disc}


def pornit_la():
    cod, iesire = ruleaza(['sysctl', '-n', 'kern.boottime'])
    m = re.search(r'sec = (\d+)', iesire) if cod == 0 else None
    return int(m.group(1)) if m else None


def citeste_stare():
    try:
        return json.load(open(STARE_CALE, encoding='utf-8'))
    except (OSError, ValueError):
        return {'verificari': {}}


def scrie_stare(st):
    tmp = STARE_CALE + '.tmp'
    json.dump(st, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, STARE_CALE)


def ora(ts):
    return datetime.fromtimestamp(ts).strftime('%d.%m %H:%M') if ts else '—'


def tura(acum=None):
    """O tură de verificări. Întoarce mesajele trimise (pentru teste)."""
    acum = acum or time.time()
    mesaje = []
    with blocaj:
        st = citeste_stare()
        vechi = st.get('verificari', {})
        noi = {}
        for v in CFG.get('verificari', []):
            try:
                ok, detaliu = FEL[v['fel']](v)
            except Exception as e:                       # o verificare stricată nu oprește celelalte
                ok, detaliu = False, f'verificarea a dat eroare: {e}'
            p = vechi.get(v['id'], {})
            r = {'nume': v['nume'], 'ok': ok, 'detaliu': detaliu,
                 'din': p.get('din', acum) if p.get('ok') == ok else acum,
                 'anuntat': p.get('anuntat') if p.get('ok') == ok else None}
            if not ok and (p.get('ok') is not False or acum - (p.get('anuntat') or 0) >= REAMINTIRE):
                prima = p.get('ok') is not False
                mesaje.append(('🔴 ' if prima else '⏰ Tot stricat: ') + f"{v['nume']} — {detaliu}"
                              + ('' if prima else f" (din {ora(r['din'])})"))
                r['anuntat'] = acum
            elif ok and p.get('ok') is False:
                mesaje.append(f"🟢 {v['nume']} și-a revenit (a fost stricat din {ora(p.get('din'))})")
            noi[v['id']] = r
        boot = pornit_la()
        if boot and st.get('pornit_la') and boot != st['pornit_la']:
            mesaje.append(f'🔄 Mac mini-ul a repornit la {ora(boot)} (pană de curent sau actualizare?)')
        st.update({'verificari': noi, 'pornit_la': boot or st.get('pornit_la'), 'ultima_tura': acum,
                   'evenimente': (st.get('evenimente', []) + [{'la': acum, 'text': m} for m in mesaje])[-200:]})
        scrie_stare(st)
    for m in mesaje:
        jurnal(m)
        trimite(m)
    return mesaje


def rezumat():
    st = citeste_stare()
    v = st.get('verificari', {})
    if not v:
        return 'Încă n-am făcut prima verificare.'
    rau = [x for x in v.values() if not x['ok']]
    cap = '✅ Totul merge' if not rau else f'⚠️ {len(rau)} cu probleme'
    linii = [f"{'🟢' if x['ok'] else '🔴'} {x['nume']}: {x['detaliu']}" for x in sorted(v.values(), key=lambda x: x['ok'])]
    return f"{cap} — verificat la {ora(st.get('ultima_tura'))}\n" + '\n'.join(linii)


ZILE = ['luni', 'marți', 'miercuri', 'joi', 'vineri', 'sâmbătă', 'duminică']


def raport(acum=None):
    """Ce s-a întâmplat pe Mac mini de la raportul trecut (sau din ultimele 24 de ore) și cum stă acum."""
    acum = acum or time.time()
    st = citeste_stare()
    de_la = st.get('ultimul_raport_la') or acum - 86400
    ev = [e for e in st.get('evenimente', []) if e['la'] > de_la]
    zi = datetime.fromtimestamp(acum)
    linii = [f"☀️ Noaptea pe Mac mini — {ZILE[zi.weekday()]} {zi:%d.%m}", '', rezumat()]
    linii += ['', 'De la raportul trecut:'] + [f"• {datetime.fromtimestamp(e['la']):%H:%M} {e['text']}" for e in ev] if ev \
        else ['', 'Liniște: nicio problemă de la raportul trecut.']
    linii += ['', f"Mac mini-ul e pornit din {ora(st.get('pornit_la'))}.",
              'Ziua de ieri, ce a rămas deschis, ideile și ziarul zilei (AI + imobiliare) vin de la Claude, în aplicația Claude.']
    return '\n'.join(linii)


def verifica_raport(acum=None):
    """Trimite raportul o dată pe zi, după ora din config (implicit 07:30). Întoarce True dacă l-a trimis."""
    acum = acum or time.time()
    h, m = map(int, CFG.get('raport_ora', '07:30').split(':'))
    t = datetime.fromtimestamp(acum)
    azi = t.strftime('%Y-%m-%d')
    with blocaj:
        st = citeste_stare()
        if (t.hour, t.minute) < (h, m) or st.get('ultimul_raport_zi') == azi:
            return False
    text = raport(acum)
    with blocaj:
        st = citeste_stare()
        st.update({'ultimul_raport_zi': azi, 'ultimul_raport_la': acum})
        scrie_stare(st)
    trimite(text, sunet=False)
    return True


# ------------------------------------------------------------------ actualizare automată
# Versiunile noi stau în depozitul public novaria-date, folderul sistem/: versiune.json + fișierele.
# Se iau doar fișierele din listă, fiecare verificat cu SHA-256; .py trebuie să compileze.
# Lansatorul (porneste.py) pune la loc versiunea veche dacă cea nouă nu pornește.
NUME_PERMIS = re.compile(r'^[a-z0-9_]+\.(py|md)$')
NEATINSE = {'porneste.py'}


def descarca(url, timeout=60):
    try:
        r = subprocess.run(['/usr/bin/curl', '-fsSL', '-m', str(timeout), url], capture_output=True, timeout=timeout + 10)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def nr_versiune(v):
    return tuple(int(x) for x in re.findall(r'\d+', str(v)))


def cauta_actualizare():
    """Instalează versiunea nouă dacă există. Întoarce versiunea instalată sau None. Nu repornește singură."""
    brut = descarca(SURSA + 'versiune.json', timeout=30)
    try:
        man = json.loads(brut) if brut else None
    except ValueError:
        man = None
    if not man or not isinstance(man.get('fisiere'), list):
        return None
    noua = str(man.get('versiune', ''))
    if nr_versiune(noua) <= nr_versiune(VERSIUNE) or noua == citeste_stare().get('versiune_refuzata'):
        return None
    fisiere = {}
    for f in man['fisiere']:
        n = f.get('nume', '')
        if not NUME_PERMIS.match(n) or n in NEATINSE:
            jurnal(f'actualizarea {noua} refuzată: fișier nepermis {n!r}')
            return None
        b = descarca(SURSA + n)
        if b is None or hashlib.sha256(b).hexdigest() != f.get('sha256'):
            jurnal(f'actualizarea {noua} refuzată: {n} nu s-a descărcat întreg (SHA-256 diferit)')
            return None
        if n.endswith('.py'):
            try:
                compile(b, n, 'exec')
            except SyntaxError as e:
                jurnal(f'actualizarea {noua} refuzată: {n} are o greșeală de scriere ({e})')
                return None
        fisiere[n] = b
    for n, b in fisiere.items():
        open(os.path.join(ACASA, n + '.nou'), 'wb').write(b)
    for n in fisiere:
        tinta = os.path.join(ACASA, n)
        if os.path.exists(tinta):
            shutil.copy2(tinta, tinta + '.vechi')
        os.replace(tinta + '.nou', tinta)
    json.dump({'versiune': noua, 'de_la': VERSIUNE, 'noutati': man.get('noutati', ''), 'fisiere': list(fisiere), 'incercari': 0},
              open(os.path.join(ACASA, 'proba.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    jurnal(f'actualizat la {noua}; repornesc')
    return noua


def confirma_pornirea():
    """După prima tură reușită: anunță actualizarea făcută sau revenirea la versiunea veche."""
    p_cale, r_cale = os.path.join(ACASA, 'proba.json'), os.path.join(ACASA, 'revenit.json')
    try:
        p = json.load(open(p_cale, encoding='utf-8'))
        os.remove(p_cale)
        trimite(f"⬆️ Sistemul AI s-a actualizat singur: v{p.get('de_la')} → v{VERSIUNE}" + (f"\n{p['noutati']}" if p.get('noutati') else ''), sunet=False)
    except (OSError, ValueError):
        pass
    try:
        r = json.load(open(r_cale, encoding='utf-8'))
        os.remove(r_cale)
        with blocaj:
            st = citeste_stare()
            st['versiune_refuzata'] = r.get('versiune')
            scrie_stare(st)
        trimite(f"⚠️ Versiunea {r.get('versiune')} n-a pornit pe Mac mini, așa că am revenit singur la v{VERSIUNE}. "
                'Alarmele merg ca înainte; spune-i lui Claude să repare versiunea nouă.')
    except (OSError, ValueError):
        pass


def actualizeaza_si_reporneste():
    postare = sys.modules.get('postare')
    if SOFIA.locked() or (postare and postare.BLOC.locked()):   # nu repornesc în mijlocul unei randări sau al unei postări
        return
    if cauta_actualizare():
        os._exit(0)                                       # launchd îl pornește din nou, prin porneste.py, cu versiunea nouă


# ------------------------------------------------------------------ Clipperul TikTok: butoanele și /clipper
# Clipperul (clipper.py, job separat) trimite clipurile cu butoanele Postează / Aruncă. Botul are un singur cititor
# (agentul ăsta), așa că apăsarea se primește aici și se scrie ca fișier în ~/Movies/ClipperTikTok/decizii/<id>.json.
ID_CLIP = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
ETAPE = {'pauza': 'live-ul a căzut, aștept o eventuală reluare', 'inregistrat': 'aștept transcrierea',
         'transcriere': 'se transcrie', 'asteapta_analiza': 'aștept analiza (sarcina Claude, la 10 minute)',
         'analizat': 'se taie clipurile', 'taiere': 'se taie clipurile', 'trimis': 'clipurile așteaptă decizia ta',
         'eroare': 'a dat eroare (vezi jurnalul)', 'gata': 'gata'}


def anuleaza_clip(cb, ident):
    """„🚫 Nu-l posta” sub un clip care se postează singur: îl scoate din coadă dacă n-a plecat încă."""
    m = cb.get('message') or {}
    cale = os.path.join(CLIPPER, 'de_publicat', ident, 'info.json')
    try:
        info = json.load(open(cale, encoding='utf-8'))
    except (OSError, ValueError):
        info = None
    anulat = False
    if not info:
        raspuns = 'Nu mai găsesc clipul în coada de postare.'
    elif info.get('stare') == 'aprobat':
        info.update(stare='anulat', anulat_la=time.time())
        json.dump(info, open(cale + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(cale + '.tmp', cale)
        raspuns, anulat = '🚫 Anulat: nu se mai postează', True
    elif info.get('stare') == 'postat':
        raspuns = 'E deja postat pe TikTok. Îl poți șterge din aplicația TikTok.'
    else:
        raspuns = f"Clipul e în starea „{info.get('stare')}”."
    telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': raspuns, 'show_alert': 'false' if anulat else 'true'})
    if anulat:
        telegram('editMessageReplyMarkup', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', ''),
                                            'reply_markup': json.dumps({'inline_keyboard': [[{'text': '🚫 Anulat', 'callback_data': 'clip:x:' + ident}]]}, ensure_ascii=False)})
    jurnal(f'clip {ident}: nu-l posta -> {raspuns}')
    return 'anulat' if anulat else None


INTREBARE = re.compile(r'^[a-z0-9_-]{1,40}$')


def scrie_json_atomic(cale, date):
    json.dump(date, open(cale + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(cale + '.tmp', cale)


def raspuns_intrebare(cb):
    """Un buton al unei întrebări („q:<id>:<k>”) sau al unei propuneri de îmbunătățire („prop:d|n:<id>”).
    Răspunsul se scrie în fișierul întrebării; cine a întrebat (clipperul, sarcina Claude) îl citește de acolo."""
    m = cb.get('message') or {}
    if str((m.get('chat') or {}).get('id')) != str(CFG.get('telegram_chat_id')):
        return None
    parti = (cb.get('data') or '').split(':')
    if parti[0] == 'q' and len(parti) == 3 and INTREBARE.match(parti[1]) and parti[2].isdigit():
        cale = os.path.join(CLIPPER, 'intrebari', parti[1] + '.json')
        try:
            q = json.load(open(cale, encoding='utf-8'))
            ales = q['variante'][int(parti[2])]
        except (OSError, ValueError, KeyError, IndexError):
            telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': 'Întrebarea nu mai e valabilă.'})
            return None
        if q.get('stare') == 'raspunsa':
            telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': f"Ai răspuns deja: {q.get('raspuns')}"})
            return None
        q.update(stare='raspunsa', raspuns=ales, raspuns_index=int(parti[2]), raspuns_la=time.time())
        scrie_json_atomic(cale, q)
    elif parti[0] == 'prop' and len(parti) == 3 and parti[1] in ('d', 'n') and INTREBARE.match(parti[2]):
        cale = os.path.join(CLIPPER, 'propuneri', parti[2] + '.json')
        try:
            q = json.load(open(cale, encoding='utf-8'))
        except (OSError, ValueError):
            telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': 'Propunerea nu mai e valabilă.'})
            return None
        if q.get('stare') not in ('trimisa', 'noua'):
            telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': f"Deja: {q.get('stare')}"})
            return None
        ales = '✅ Fă-o' if parti[1] == 'd' else '✖️ Nu'
        q.update(stare='aprobata' if parti[1] == 'd' else 'respinsa', decis_la=time.time())
        scrie_json_atomic(cale, q)
    else:
        return None
    telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': f'Ales: {ales}'})
    telegram('editMessageReplyMarkup', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', ''),
                                        'reply_markup': json.dumps({'inline_keyboard': [[{'text': '✔️ ' + ales, 'callback_data': 'q:x'}]]}, ensure_ascii=False)})
    jurnal(f'răspuns pe Telegram: {cb.get("data")} -> {ales}')
    return ales


def decizie_clip(cb):
    """Un buton apăsat sub un clip. Întoarce 'posteaza' / 'arunca' / 'anulat' sau None (buton străin sau deja folosit)."""
    m = cb.get('message') or {}
    if str((m.get('chat') or {}).get('id')) != str(CFG.get('telegram_chat_id')):
        return None                                       # doar Lucian decide
    parti = (cb.get('data') or '').split(':')
    if len(parti) == 3 and parti[0] == 'clip' and parti[1] == 'n' and ID_CLIP.match(parti[2]):
        return anuleaza_clip(cb, parti[2])
    if len(parti) != 3 or parti[0] != 'clip' or parti[1] not in ('p', 'a') or not ID_CLIP.match(parti[2]):
        telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', '')})
        return None
    decizie = 'posteaza' if parti[1] == 'p' else 'arunca'
    try:
        r = json.load(open(os.path.join(CLIPPER, 'clipuri.json'), encoding='utf-8')).get(parti[2]) or {}
    except (OSError, ValueError):
        r = {'stare': 'trimis'}                           # registrul nu se poate citi: lasă clipperul să decidă
    if r.get('stare') != 'trimis':                        # decis deja, înlocuit, pierdut sau expirat
        stare = {'aprobat': 'e deja aprobat', 'postat': 'e deja postat', 'programat': 'se publică deja',
                 'aruncat': 'a fost aruncat'}.get(r.get('stare'), 'nu mai e valabil')
        telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': f'Clipul {stare}.', 'show_alert': 'true'})
        if r.get('stare') not in ('aprobat', 'postat', 'programat'):
            telegram('deleteMessage', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', '')})
        return None
    dosar = os.path.join(CLIPPER, 'decizii')
    os.makedirs(dosar, exist_ok=True)
    tmp = os.path.join(dosar, parti[2] + '.tmp')
    json.dump({'decizie': decizie, 'la': time.time(), 'mesaj_id': m.get('message_id')}, open(tmp, 'w', encoding='utf-8'))
    os.replace(tmp, os.path.join(dosar, parti[2] + '.json'))
    eticheta = '✅ Aprobat: se postează' if decizie == 'posteaza' else '🗑 Aruncat'
    if decizie == 'posteaza':
        try:                                              # noaptea nu se postează: spune când pleacă
            import clipper_panou
            cand = clipper_panou.cand_pleaca()
            if cand:
                eticheta = f'✅ Aprobat: pleacă {cand}'
        except Exception:
            pass
    telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': eticheta})
    telegram('editMessageReplyMarkup', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', ''),
                                        'reply_markup': json.dumps({'inline_keyboard': [[{'text': eticheta, 'callback_data': 'clip:x:' + parti[2]}]]}, ensure_ascii=False)})
    jurnal(f'clip {parti[2]}: {decizie}')
    return decizie


def rezumat_clipper():
    try:
        st = json.load(open(os.path.join(CLIPPER, 'stare_clipper.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return 'Clipperul TikTok nu rulează pe Mac mini (nu-i găsesc starea).'
    inreg = st.get('inregistrari') or {}
    linii = [f"🎬 Clipper TikTok v{st.get('versiune', '?')} — verificat la {ora(st.get('actualizat'))}, {st.get('gb_liberi', '?')} GB liberi"]
    for c, r in sorted(inreg.items()):
        linii.append(f"🔴 înregistrez @{c} din {ora(r.get('de_la'))} ({r.get('gb', 0)} GB până acum"
                     + (f", transcris live {r['transcris_min']} min)" if r.get('transcris_min') else ')'))
    for c, v in sorted((st.get('conturi') or {}).items()):
        if c not in inreg:
            linii.append(f"⚠️ @{c}: {str(v['eroare'])[:90]}" if v.get('eroare') else f"⚪️ @{c}: offline")
    ses = [x for x in st.get('sesiuni', []) if x.get('etapa') not in ('inregistrare', 'gata')]
    if ses:
        linii += ['', 'În lucru:'] + [f"• {x.get('folder')}: {ETAPE.get(x.get('etapa'), x.get('etapa'))}" for x in ses]
    return '\n'.join(linii)


# ------------------------------------------------------------------ Studioul Sofiei: instalarea și testul de randare (sofia.py)
SOFIA = threading.Lock()                                  # un singur test odată


def test_sofia(fortat=False):
    """O dată după instalare (sau la /sofia): randează clipul v3 pe Mac mini și trimite timpul, memoria și o previzualizare."""
    with blocaj:
        st = citeste_stare()
        if st.get('sofia_test') and not fortat:
            return
        st['sofia_test'] = {'pornit': time.time()}
        scrie_stare(st)
    if not SOFIA.acquire(blocking=False):
        trimite('Testul studioului Sofiei rulează deja.', sunet=False)
        return
    try:
        import sofia
        r = sofia.test_si_raport()
    except Exception as e:                                # testul nu oprește alarmele
        r = {'eroare': f'{type(e).__name__}: {e}'}
        trimite(f"⚠️ Testul studioului Sofiei a dat eroare: {r['eroare']}", sunet=False)
    finally:
        SOFIA.release()
    jurnal(f'testul studioului Sofiei: {r}')
    with blocaj:
        st = citeste_stare()
        st['sofia_test'] = dict(r, la=time.time())
        scrie_stare(st)


def coada_sofia():
    """La fiecare tură: programează clipurile noi ale Sofiei și verifică postările trecute (în fundal, fără să țină tura)."""
    try:
        import postare
        try:
            import clipper_comun as cc
            video = lambda cale, text: cc.trimite_video(cale, text, sunet=False)
        except Exception:                                 # fără previzualizare, doar textul
            video = None
        postare.coada(trimite, video=video)
    except Exception as e:                                # coada nu oprește alarmele
        jurnal(f'coada Sofiei a dat eroare: {type(e).__name__}: {e}')


def test_claude_api():
    """După /claudeapi: încearcă cheia și spune pe Telegram dacă merge; apoi, o singură dată, testul Haiku / Sonnet."""
    try:
        import claude_api
        if claude_api.verifica(trimite):
            test_api_o_data()
    except Exception as e:                                # testul nu oprește botul
        jurnal(f'testul API Claude a dat eroare: {type(e).__name__}: {e}')
        trimite(f'⚠️ Testul cheii API Claude a dat eroare: {type(e).__name__}: {e}', sunet=False)


TEST_API = threading.Lock()


def test_api_o_data():
    """O singură dată, cu cheia API salvată: Haiku 5.5 față de Sonnet 5.5 pe cererile reale ale clipperului (clipper_api)."""
    if not TEST_API.acquire(blocking=False):
        return
    try:
        import clipper_api, postare
        if postare.citeste_chei().get('anthropic') and not os.path.exists(clipper_api.TEST_GATA):
            clipper_api.test(trimite)
    except Exception as e:                                # testul nu oprește botul
        jurnal(f'testul Haiku / Sonnet a dat eroare: {type(e).__name__}: {e}')
        trimite(f'⚠️ Testul Haiku / Sonnet a dat eroare: {type(e).__name__}: {e}', sunet=False)
    finally:
        TEST_API.release()


def test_zernio():
    """După /zernio: verifică cheia, arată conturile conectate și pune clipul Sofiei ca ciornă în TikTok (nu publică)."""
    try:
        import postare, sofia
        postare.verifica_si_ciorna(sofia.CLIP, trimite)
    except Exception as e:                                # testul nu oprește botul
        jurnal(f'testul Zernio a dat eroare: {type(e).__name__}: {e}')
        trimite(f'⚠️ Testul Zernio a dat eroare: {type(e).__name__}: {e}', sunet=False)


# ------------------------------------------------------------------ /acum: ce face Mac mini-ul, într-un mesaj care se actualizează singur
PANOU = {'id': None, 'pana_la': 0.0, 'text': '', 'ultima': 0.0}
PANOU_VIU = 15 * 60                                       # cât timp se actualizează singur după /acum sau 🔄
PANOU_PAS = 8                                             # secunde între actualizări


def text_acum():
    try:
        if ACASA not in sys.path:
            sys.path.insert(0, ACASA)
        import clipper_panou
        clipper_panou.DATE, clipper_panou.LIVE = CLIPPER, os.path.join(CLIPPER, 'live')
        return clipper_panou.text_panou()
    except Exception as e:                                # panoul nu oprește botul
        return f'Nu pot citi ce face clipperul acum: {type(e).__name__}: {e}'


def tastatura_panou():
    return json.dumps({'inline_keyboard': [[{'text': '🔄 Actualizează', 'callback_data': 'panou:r'}]]}, ensure_ascii=False)


def corp_panou(acum):
    viu = acum < PANOU['pana_la']
    subsol = (f"\n\n🔄 Se actualizează singur până la {datetime.fromtimestamp(PANOU['pana_la']):%H:%M}." if viu
              else '\n\n⏸ Nu se mai actualizează singur. Apasă 🔄 sau scrie /acum.')
    return text_acum() + subsol


def trimite_panou():
    acum = time.time()
    PANOU['pana_la'] = acum + PANOU_VIU
    text = corp_panou(acum)
    r = telegram('sendMessage', {'chat_id': CFG.get('telegram_chat_id', ''), 'text': text, 'disable_notification': 'true',
                                 'reply_markup': tastatura_panou()})
    if r and r.get('ok') and isinstance(r.get('result'), dict):
        PANOU.update(id=r['result'].get('message_id'), text=text, ultima=acum)


def actualizeaza_panou(fortat=False):
    """Editează mesajul panoului dacă s-a schimbat ceva (cât e „viu”, plus o ultimă dată când se oprește)."""
    acum = time.time()
    if not PANOU['id'] or (not fortat and acum - PANOU['ultima'] < PANOU_PAS):
        return
    if not fortat and acum >= PANOU['pana_la'] and PANOU['text'].endswith('/acum.'):
        return                                            # oprit deja
    text = corp_panou(acum)
    PANOU['ultima'] = acum
    if text == PANOU['text']:
        return
    r = telegram('editMessageText', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': PANOU['id'], 'text': text,
                                     'reply_markup': tastatura_panou()})
    if r and r.get('ok'):
        PANOU['text'] = text
    elif r and 'not found' in str(r.get('description', '')):
        PANOU['id'] = None                                # mesajul a fost șters


def buton_panou(cb):
    m = cb.get('message') or {}
    if str((m.get('chat') or {}).get('id')) != str(CFG.get('telegram_chat_id')):
        return
    telegram('answerCallbackQuery', {'callback_query_id': cb.get('id', ''), 'text': 'Actualizat'})
    if m.get('message_id') != PANOU['id']:                # un panou mai vechi: devine el cel viu
        PANOU.update(id=m.get('message_id'), text='')
    PANOU['pana_la'] = time.time() + PANOU_VIU
    actualizeaza_panou(fortat=True)


# ------------------------------------------------------------------ Telegram: /stare de oriunde
def asculta():
    deplasare = 0
    while True:
        viu = PANOU['id'] and time.time() < PANOU['pana_la']
        r = telegram('getUpdates', {'timeout': PANOU_PAS if viu else 25, 'offset': deplasare,
                                    'allowed_updates': '["message","callback_query"]'}, timeout=35)
        try:
            actualizeaza_panou()
        except Exception as e:
            jurnal(f'panoul /acum a dat eroare: {e}')
        if not r or not r.get('ok'):
            time.sleep(20)
            continue
        for u in r.get('result', []):
            deplasare = u['update_id'] + 1
            if u.get('callback_query'):
                try:
                    date_cb = u['callback_query'].get('data') or ''
                    if date_cb == 'panou:r':
                        buton_panou(u['callback_query'])
                    elif date_cb.startswith('q:') or date_cb.startswith('prop:'):
                        raspuns_intrebare(u['callback_query'])
                    else:
                        decizie_clip(u['callback_query'])
                except Exception as e:                    # un buton stricat nu oprește ascultarea
                    jurnal(f'butonul clipului a dat eroare: {e}')
                continue
            m = u.get('message') or {}
            if str((m.get('chat') or {}).get('id')) != str(CFG.get('telegram_chat_id')):
                continue                                  # răspunde doar lui Lucian
            text = (m.get('text') or '').strip().lower()
            if text.startswith('/stare') or text.startswith('/start'):
                trimite(rezumat(), sunet=False)
            elif text.startswith('/verifica'):
                tura()
                trimite(rezumat(), sunet=False)
            elif text.startswith('/raport'):
                trimite(raport(), sunet=False)
            elif text.startswith('/versiune'):
                trimite(f'Sistemul AI v{VERSIUNE}. Caut actualizări…', sunet=False)
                actualizeaza_si_reporneste()
                trimite('Nu e nimic nou.', sunet=False)
            elif text.startswith('/acum') or text.startswith('/live'):
                trimite_panou()
            elif text.startswith('/clipper'):
                trimite(rezumat_clipper(), sunet=False)
            elif text.startswith('/sofia'):
                trimite('🎬 Pornesc testul studioului Sofiei: randez clipul v3 (câteva minute) și îți trimit timpul și clipul.', sunet=False)
                threading.Thread(target=test_sofia, args=(True,), daemon=True).start()
            elif text.startswith('/opreste'):
                parti = text.split()
                if len(parti) == 2:
                    import postare
                    threading.Thread(target=postare.opreste, args=(parti[1], trimite), daemon=True).start()
                else:
                    trimite('Scrie /opreste urmat de data clipului, de exemplu: /opreste 2026-12-03', sunet=False)
            elif text.startswith('/zernio'):
                parti = (m.get('text') or '').strip().split(maxsplit=1)   # cheia, cu literele ei (text e cu litere mici)
                if len(parti) == 2:
                    import postare
                    postare.salveaza_cheie(parti[1])
                    telegram('deleteMessage', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', '')})
                threading.Thread(target=test_zernio, daemon=True).start()
            elif text.startswith('/claudeapi'):
                parti = (m.get('text') or '').strip().split(maxsplit=1)   # cheia, cu literele ei
                if len(parti) == 2:
                    import postare
                    postare.salveaza_cheie(parti[1], 'anthropic')
                    telegram('deleteMessage', {'chat_id': CFG.get('telegram_chat_id', ''), 'message_id': m.get('message_id', '')})
                    threading.Thread(target=test_claude_api, daemon=True).start()
                else:
                    trimite('Trimite cheia așa: /claudeapi <cheie>. O salvez doar pe Mac mini și îți șterg mesajul.', sunet=False)
            elif text.startswith('/test'):
                trimite('🔔 Test: așa arată o alarmă. Dacă ai auzit-o, alarmele merg.')
            elif text.startswith('/'):
                trimite('/stare — cum stau sistemele\n/raport — raportul de noapte, acum\n/versiune — versiunea și caută actualizări\n/verifica — verifică acum\n/acum — ce face Mac mini-ul acum (clipperul: înregistrare, editare, postare), se actualizează singur\n/clipper — clipperul TikTok: live-uri, înregistrări, clipuri\n/sofia — testul studioului Sofiei: randează clipul v3 și măsoară timpul\n/opreste <data> — anulează postarea programată a clipului Sofiei din ziua aceea (ex. /opreste 2026-12-03)\n/zernio <cheie> — salvează cheia Zernio (mesajul se șterge) și trimite o ciornă de test în TikTok-ul Sofiei\n/claudeapi <cheie> — salvează cheia API Claude (mesajul se șterge) și o încearcă\n/test — trimite o alarmă de probă', sunet=False)


# ------------------------------------------------------------------ panoul (rețeaua locală, doar citire)
PAGINA = """<!doctype html><html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="60"><title>Sistemul AI</title><style>
:root{color-scheme:dark}body{margin:0;font:16px/1.45 -apple-system,system-ui,sans-serif;background:#0d1117;color:#e6edf3}
main{max-width:760px;margin:0 auto;padding:24px 16px}h1{font-size:26px;margin:0}.sub{color:#8b949e;margin:4px 0 20px}
.cap{padding:14px 16px;border-radius:14px;font-weight:600;margin-bottom:16px}.bun{background:#12261a;color:#7ee2a0}.rau{background:#2d1517;color:#ff9b9b}
.grila{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
.card{background:#161b22;border:1px solid #262c36;border-radius:14px;padding:14px 16px}.card.r{border-color:#7a2a2f}
.nume{font-weight:600}.det{color:#c9d1d9;font-size:14px;margin-top:4px}.din{color:#8b949e;font-size:12px;margin-top:8px}
.punct{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;background:#3fb950}.card.r .punct{background:#f85149}
footer{color:#8b949e;font-size:13px;margin-top:20px}</style></head><body><main>
<h1>Sistemul AI</h1><div class="sub">Mac mini · v{versiune} · verificat la {ultima} · pornit din {pornit}</div>
{telegram}<div class="cap {clasa}">{cap}</div><div class="grila">{carduri}</div>
<footer>Se reîmprospătează singur la un minut. De oriunde: /stare în Telegram.</footer></main></body></html>"""


def pagina():
    st = citeste_stare()
    v = sorted(st.get('verificari', {}).values(), key=lambda x: x['ok'])      # ce e stricat, primul
    rau = [x for x in v if not x['ok']]
    carduri = ''.join(
        f"<div class='card{'' if x['ok'] else ' r'}'><div class='nume'><span class='punct'></span>{html.escape(x['nume'])}</div>"
        f"<div class='det'>{html.escape(x['detaliu'])}</div><div class='din'>{'merge' if x['ok'] else 'stricat'} din {ora(x.get('din'))}</div></div>"
        for x in v)
    valori = {'{versiune}': VERSIUNE, '{ultima}': ora(st.get('ultima_tura')), '{pornit}': ora(st.get('pornit_la')), '{clasa}': 'rau' if rau else 'bun',
              '{cap}': (f'{len(rau)} din {len(v)} au probleme' if rau else f'Toate cele {len(v)} merg') if v else 'Prima verificare e în curs…',
              '{carduri}': carduri,
              '{telegram}': '' if (st.get('telegram') or {}).get('ok', True) else
                  f"<div class='cap rau'>Alarmele pe Telegram nu ajung: {html.escape(str(st['telegram'].get('eroare')))}. Rulează din nou instalarea.</div>"}
    pag = PAGINA
    for k, x in valori.items():                          # nu .format(): CSS-ul are acolade
        pag = pag.replace(k, x)
    return pag


class Panou(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] == '/api/stare':
            corp, tip = json.dumps(citeste_stare(), ensure_ascii=False).encode(), 'application/json; charset=utf-8'
        elif self.path.split('?')[0] == '/':
            corp, tip = pagina().encode(), 'text/html; charset=utf-8'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', tip)
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(corp)

    def log_message(self, *a):
        pass


def main():
    port = int(CFG.get('port', 8790))
    srv = ThreadingHTTPServer((CFG.get('adresa', '0.0.0.0'), port), Panou)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if CFG.get('telegram_token'):
        threading.Thread(target=asculta, daemon=True).start()
    jurnal(f'pornit; panoul pe portul {port}')
    boot = pornit_la()
    if boot and time.time() - boot < 600:
        time.sleep(180)                                   # imediat după repornire, celelalte sisteme încă pornesc: fără alarme false
    prima = not os.path.exists(STARE_CALE)
    tura()
    confirma_pornirea()
    actualizeaza_si_reporneste()
    if prima:
        trimite('✅ Sistemul AI a pornit pe Mac mini.\n\n' + rezumat() + '\n\nScrie /stare oricând vrei să vezi cum stau.')
    threading.Thread(target=test_sofia, daemon=True).start()       # o singură dată: testul studioului Sofiei
    threading.Thread(target=test_api_o_data, daemon=True).start()  # o singură dată, dacă e cheia API: Haiku / Sonnet
    with blocaj:
        st = citeste_stare()
        if 'ultimul_raport_zi' not in st:                 # primul raport vine mâine dimineață, nu imediat după instalare
            st.update({'ultimul_raport_zi': datetime.now().strftime('%Y-%m-%d'), 'ultimul_raport_la': time.time()})
            scrie_stare(st)
    ture = 0
    while True:
        time.sleep(INTERVAL)
        ture += 1
        try:
            tura()
            verifica_raport()
            threading.Thread(target=coada_sofia, daemon=True).start()
            if ture % max(1, 3600 // INTERVAL) == 0:      # o dată pe oră
                actualizeaza_si_reporneste()
        except Exception as e:
            jurnal(f'tura a dat eroare: {e}')


if __name__ == '__main__':
    main()
