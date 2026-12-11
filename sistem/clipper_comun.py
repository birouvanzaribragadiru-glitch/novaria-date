#!/usr/bin/env python3
# Clipperul TikTok — piese comune: căi, setări, jurnal, Telegram, disc, ffmpeg, starea sesiunilor.
# Codul stă în ~/SistemAI (se actualizează singur cu Sistemul AI); tot ce e local și privat stă în afara depozitului:
#   ~/ClipperTikTok/            mediul Python, ffmpeg, recorderul open-source, config.json (conturile urmărite), jurnalul
#   ~/Movies/ClipperTikTok/     înregistrările și clipurile (se șterg singure)
# Tokenul botului se citește din ~/SistemAI/config.json; nu se copiază nicăieri.
import json, os, re, shutil, subprocess, sys, time
from datetime import datetime

SISTEM = os.path.expanduser(os.environ.get('SISTEM_ACASA', '~/SistemAI'))
ACASA = os.path.expanduser(os.environ.get('CLIPPER_ACASA', '~/ClipperTikTok'))
DATE = os.path.expanduser(os.environ.get('CLIPPER_DATE', '~/Movies/ClipperTikTok'))
LIVE = os.path.join(DATE, 'live')                   # un folder pe live: <data>_<cont>/
DECIZII = os.path.join(DATE, 'decizii')             # butoanele din Telegram (le scrie sistem.py)
JURNAL = os.path.join(ACASA, 'clipper.log')
STARE = os.path.join(DATE, 'stare_clipper.json')    # o citește și sistem.py pentru /clipper
ACTIVITATE = os.path.join(DATE, 'activitate.jsonl') # ce s-a întâmplat, pe scurt, pentru /acum
PROGRES = os.path.join(DATE, 'progres.json')        # ce face acum lucrul greu (transcriere / editare), pentru /acum
PROGRES_FFMPEG = os.path.join(DATE, 'progres_ffmpeg.txt')
FFMPEG = os.path.join(ACASA, 'bin', 'ffmpeg')
PYTHON = os.path.join(ACASA, 'env', 'bin', 'python')
RECORDER = os.path.join(ACASA, 'vendor', 'tiktok-live-recorder', 'src')

IMPLICIT = {
    'conturi': [],                 # conturile creatorului, fără @
    'interval_secunde': 90,        # cât de des verifică dacă a intrat live
    'prag_disc_gb': 30,            # sub atât nu pornește înregistrări noi și trimite alertă
    'prag_oprire_gb': 12,          # sub atât oprește înregistrarea în curs (ca să nu sufoce celelalte sisteme)
    'pastrare_zile': 3,            # înregistrarea brută se șterge cel târziu după atâtea zile
    'pauza_reluare_minute': 10,    # dacă live-ul cade și revine în atâtea minute, e aceeași sesiune
    'durata_minima_minute': 3,     # live-urile mai scurte se aruncă
    'subtitrari': False,           # subtitrările cuvânt cu cuvânt (Lucian le-a oprit pe 30 nov.: „slabe”)
    'postare_automata': False,     # True: clipurile se postează singure imediat după tăiere (cu buton „Nu-l posta” pe Telegram)
    # ce face clipul al paginii, nu doar un live tăiat (Lucian, 1 dec. 2026): zoom pe vârf, card de final, efecte sonore
    'zoom_varf': True,
    'card_final': True,
}


def cfg():
    c = dict(IMPLICIT)
    try:
        c.update(json.load(open(os.path.join(ACASA, 'config.json'), encoding='utf-8')))
    except (OSError, ValueError):
        pass
    if c.get('creatori'):                                # mai mulți creatori: se urmăresc conturile celor activi
        c['conturi'] = [x for p in c['creatori'] if p.get('activ', True) is not False for x in p.get('conturi', [])]
    c['conturi'] = list(dict.fromkeys(x.strip().lstrip('@').lower() for x in c.get('conturi', []) if x.strip()))
    return c


def creatori(c=None):
    """Profilurile creatorilor: {id, nume, conturi, cont_postare, tiktok, format, seo}. O configurație veche, cu un singur
    creator (conturi / cont_postare / tiktok direct în config), devine profilul „mioara”."""
    c = c or cfg()
    lista = c.get('creatori') or [{'id': 'mioara', 'nume': 'Mioara', 'conturi': c.get('conturi', []), 'acord': True,
                                   'cont_postare': c.get('cont_postare'), 'tiktok': c.get('tiktok') or {}}]
    rez = []
    for p in lista:
        p = dict(p)
        p['id'] = re.sub(r'[^a-z0-9_]', '', str(p.get('id') or p.get('nume') or 'creator').lower()) or 'creator'
        p.setdefault('nume', p['id'])
        p['conturi'] = [x.strip().lstrip('@').lower() for x in p.get('conturi', []) if x.strip()]
        p.setdefault('tiktok', {})
        p.setdefault('seo', os.path.join(ACASA, 'seo_tiktok.md' if p['id'] == 'mioara' else f"seo_{p['id']}.md"))
        rez.append(p)
    return rez


def creator_al(cont=None, ident=None, c=None):
    """Profilul creatorului după id sau după unul dintre conturile lui (implicit: primul profil)."""
    lista = creatori(c)
    for p in lista:
        if (ident and p['id'] == ident) or (cont and cont.lstrip('@').lower() in p['conturi']):
            return p
    return lista[0] if lista else {}


def cfg_sistem():
    try:
        return json.load(open(os.path.join(SISTEM, 'config.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def jurnal(mesaj, cale=None):
    cale = cale or JURNAL
    try:
        os.makedirs(os.path.dirname(cale), exist_ok=True)
        if os.path.exists(cale) and os.path.getsize(cale) > 2_000_000:
            os.replace(cale, cale + '.1')
        with open(cale, 'a', encoding='utf-8') as f:
            f.write(f'{datetime.now():%Y-%m-%d %H:%M:%S} {mesaj}\n')
    except OSError:
        pass


def eveniment(text):
    """Un rând scurt în istoricul pe care îl arată /acum pe Telegram (păstrează ultimele ~200)."""
    try:
        os.makedirs(DATE, exist_ok=True)
        with open(ACTIVITATE, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'w': round(time.time()), 'text': text}, ensure_ascii=False) + '\n')
        if os.path.getsize(ACTIVITATE) > 60_000:
            linii = open(ACTIVITATE, encoding='utf-8').read().splitlines()[-200:]
            open(ACTIVITATE, 'w', encoding='utf-8').write('\n'.join(linii) + '\n')
    except OSError:
        pass


def progres(banda=None, **x):
    """Ce face lucrul greu chiar acum (fel, text, pas, din, total...), pe banda lui (audio: transcriere; video: editare).
    Fără argumente: s-a terminat."""
    banda = banda or ('audio' if str(x.get('fel', '')).startswith('transcriere') else os.environ.get('CLIPPER_BANDA', 'video'))
    cale = PROGRES.replace('.json', f'_{banda}.json')
    try:
        if x:
            scrie_json(cale, dict(x, la=time.time()))
        elif os.path.exists(cale):
            os.remove(cale)
    except OSError:
        pass


def citeste_json(cale, implicit=None):
    try:
        return json.load(open(cale, encoding='utf-8'))
    except (OSError, ValueError):
        return {} if implicit is None else implicit


def scrie_json(cale, date):
    cale = os.path.abspath(cale)
    os.makedirs(os.path.dirname(cale), exist_ok=True)
    tmp = cale + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(date, f, ensure_ascii=False, indent=1)
    os.replace(tmp, cale)


# ------------------------------------------------------------------ disc
def gb_liberi(cale=None):
    cale = cale or DATE
    while not os.path.exists(cale):
        cale = os.path.dirname(cale)
    return shutil.disk_usage(cale).free / 1e9


# ------------------------------------------------------------------ Telegram (curl: tokenul nu apare în lista de procese)
def _curl_telegram(metoda, campuri, fisiere=None, timeout=60):
    c = cfg_sistem()
    token, chat = c.get('telegram_token'), c.get('telegram_chat_id')
    if not token or not chat:
        return None
    args = ['/usr/bin/curl', '-s', '-m', str(timeout), '-K', '-']
    campuri = dict(campuri)
    campuri.setdefault('chat_id', chat)
    for k, v in campuri.items():
        args += ['--form-string', f'{k}={v}'] if fisiere else ['--data-urlencode', f'{k}={v}']
    for k, cale in (fisiere or {}).items():
        args += ['-F', f'{k}=@{cale}']
    try:
        r = subprocess.run(args, input=f'url = "https://api.telegram.org/bot{token}/{metoda}"\n',
                           capture_output=True, text=True, timeout=timeout + 10)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def retrage_mesaj(mesaj_id, motiv='nu mai e valabil'):
    """Scoate de pe Telegram mesajul unui clip care nu mai e valabil (înlocuit, pierdut, expirat), ca să nu poată fi
    postat din greșeală. Dacă Telegram nu-l mai lasă șters (mai vechi de 48 h), îi ia butoanele."""
    if not mesaj_id:
        return False
    r = _curl_telegram('deleteMessage', {'message_id': str(mesaj_id)})
    if r and r.get('ok'):
        return True
    r = _curl_telegram('editMessageReplyMarkup', {'message_id': str(mesaj_id), 'reply_markup': json.dumps(
        {'inline_keyboard': [[{'text': f'⚠️ {motiv}', 'callback_data': 'clip:x:-'}]]}, ensure_ascii=False)})
    return bool(r and r.get('ok'))


def liniste():
    a, b = cfg_sistem().get('liniste', [23, 7])
    h = datetime.now().hour
    return h >= a or h < b


def trimite(text, sunet=False, butoane=None):
    """Mesaj pe botul Sistemului AI. butoane: [[(text, callback_data), ...], ...]"""
    campuri = {'text': text, 'disable_notification': 'false' if (sunet and not liniste()) else 'true'}
    if butoane:
        campuri['reply_markup'] = json.dumps({'inline_keyboard': [[{'text': t, 'callback_data': d} for t, d in rand] for rand in butoane]})
    r = _curl_telegram('sendMessage', campuri)
    if not (r and r.get('ok')):
        jurnal('Telegram n-a primit mesajul: ' + text.splitlines()[0] + ' — ' + str((r or {}).get('description', 'fără răspuns')))
        return None
    return r['result']


def trimite_video(cale, text, butoane=None, coperta=None, sunet=True):
    """Clipul pe Telegram, cu dimensiunile și o miniatură verticală: fără ele, Telegram îl arată turtit, ca pătrat."""
    campuri = {'caption': text[:1024], 'supports_streaming': 'true',
               'disable_notification': 'false' if (sunet and not liniste()) else 'true'}
    if butoane:
        campuri['reply_markup'] = json.dumps({'inline_keyboard': [[{'text': t, 'callback_data': d} for t, d in rand] for rand in butoane]})
    dim, lung = info_video(cale), durata(cale)
    mic = None
    if os.path.getsize(cale) > 48 * 1024 ** 2 and lung:  # botul primește cel mult 50 MB: o copie mai mică, doar de văzut
        mic = cale + '.mic.mp4'
        kbps = max(110, int(44 * 8192 / lung) - 64)
        try:
            subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', cale, '-vf', f"scale=-2:{640 if kbps < 700 else 960}",
                            '-c:v', 'h264_videotoolbox', '-b:v', f'{kbps}k', '-maxrate', f'{int(kbps * 1.2)}k', '-c:a', 'aac', '-b:a', '64k',
                            '-movflags', '+faststart', mic], capture_output=True, timeout=3600)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if os.path.exists(mic) and os.path.getsize(mic) < 49 * 1024 ** 2:
            cale, dim = mic, info_video(mic)
            text = text + '\n\n(Previzualizare la calitate mică, ca să încapă pe Telegram; pe TikTok pleacă la calitate maximă.)'
            campuri['caption'] = text[:1024]
    if dim:
        campuri.update(width=str(dim[0]), height=str(dim[1]))
    if lung:
        campuri['duration'] = str(int(round(lung)))
    fis = {'video': cale}
    mini = cale + '.mini.jpg'                             # miniatura cerută de Telegram: JPEG ≤ 320 px, ≤ 200 kB
    try:
        subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-ss', '1', '-i', cale, '-frames:v', '1',
                        '-vf', 'scale=-2:320', '-q:v', '5', mini], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if os.path.exists(mini):
        fis['thumbnail'] = mini
    try:
        r = _curl_telegram('sendVideo', campuri, fis, timeout=600)
    finally:
        for x in (mini, mic):
            if x and os.path.exists(x):
                os.remove(x)
    if not (r and r.get('ok')):
        jurnal(f'Telegram n-a primit clipul {os.path.basename(cale)} — ' + str((r or {}).get('description', 'fără răspuns')))
        return None
    return r['result']


# ------------------------------------------------------------------ ffmpeg
def este_flv(cale):
    try:
        with open(cale, 'rb') as f:
            return f.read(3) == b'FLV'
    except OSError:
        return False


def _parametri_avc(date):
    """Din antetul AVC al unui tag video FLV (AVCDecoderConfigurationRecord): (mărimea lungimilor NAL, [SPS..., PPS...])."""
    c = date[5:]                                          # după octetul cadrului, tipul pachetului și timpul compoziției
    lung, nal, p = (c[4] & 3) + 1, [], 6
    for _ in range(c[5] & 0x1F):                          # SPS
        n = int.from_bytes(c[p:p + 2], 'big'); nal.append(bytes(c[p + 2:p + 2 + n])); p += 2 + n
    nr_pps, p = c[p], p + 1
    for _ in range(nr_pps):                               # PPS
        n = int.from_bytes(c[p:p + 2], 'big'); nal.append(bytes(c[p + 2:p + 2 + n])); p += 2 + n
    return lung, nal


def _e_antet(tip, d2):
    """Tag FLV cu antet (parametrii AVC sau AAC), nu cu un cadru: ffmpeg nu-l numără la timpul fișierului."""
    return len(d2) == 2 and ((tip == 9 and (d2[0] & 0x0F) == 7) or (tip == 8 and (d2[0] >> 4) == 10)) and d2[1] == 0


def flv_cu_parametri(sursa, tinta, de_la=None, pana_la=None):
    """Copiază un FLV de la TikTok punând parametrii video curenți (SPS/PPS) în fața fiecărui cadru-cheie.
    TikTok schimbă rezoluția în timpul live-ului (432×864 ↔ 640×1280) și scrie parametrii noi o singură dată, în locul
    schimbării; o tăiere care sare peste locul acela decodează cu cei vechi și iese cu dungi colorate (Lucian, 10 dec.).
    Cu `de_la`/`pana_la` (secunde ca la ffmpeg: de la primul cadru, nu de la antete) scrie doar felia de la ultimul
    cadru-cheie de dinainte de `de_la` până după `pana_la`, cu timpul pornind de la 0, și întoarce secunda la care începe
    felia; None dacă felia nu se poate face sigur (ceasul sare în fișier sau felia iese prea scurtă), iar atunci tăierea
    se face din fișierul întreg. Fără `de_la`, copiază tot cu timpii neschimbați și întoarce 0."""
    felie = de_la is not None
    with open(sursa, 'rb') as f:
        cap = f.read(9)
        inceput_date = int.from_bytes(cap[5:9], 'big') + 4
        f.seek(inceput_date)
        antet_v = antet_a = None
        lung, nal, start_ts, k_ms, inceput = 4, [], None, None, inceput_date
        if felie:                                         # ultimul cadru-cheie de dinainte de de_la, fără să copieze
            cur_v, cur_nal, cur_lung = None, [], 4
            while True:
                poz = f.tell()
                h = f.read(11)
                if len(h) < 11:
                    break
                n = int.from_bytes(h[1:4], 'big')
                ts = int.from_bytes(h[4:7], 'big') | (h[7] << 24)
                if h[0] in (8, 9):
                    d2 = f.read(2)
                    if _e_antet(h[0], d2):
                        f.seek(poz)
                        tag = f.read(11 + n)
                        if h[0] == 9:
                            cur_v = tag
                            cur_lung, cur_nal = _parametri_avc(tag[11:])
                        else:
                            antet_a = tag
                    else:
                        if start_ts is None:
                            start_ts = ts
                        if h[0] == 9 and len(d2) == 2 and (d2[0] >> 4) == 1:
                            if (ts - start_ts) / 1000 > de_la:
                                break
                            inceput, k_ms, antet_v, nal, lung = poz, ts, cur_v, list(cur_nal), cur_lung
                f.seek(poz + 11 + n + 4)
            if k_ms is None or antet_v is None:
                return None
        f.seek(inceput)
        sus, bun, ultim = 0, True, None                   # cel mai mare timp scris în felie; ceasul n-a sărit
        with open(tinta, 'wb') as o:
            o.write(b'FLV\x01\x05' + (9).to_bytes(4, 'big') + bytes(4))

            def scrie(tag, ts):
                tag = bytearray(tag)
                tag[4:7] = (ts & 0xFFFFFF).to_bytes(3, 'big')
                tag[7] = (ts >> 24) & 0xFF
                o.write(tag)
                o.write(len(tag).to_bytes(4, 'big'))
            if felie:
                for t in (antet_v, antet_a):
                    if t:
                        scrie(t, 0)
            while True:
                h = f.read(11)
                if len(h) < 11:
                    break
                n = int.from_bytes(h[1:4], 'big')
                date = f.read(n)
                if len(date) < n or len(f.read(4)) < 4:  # fișierul încă se scrie: ultimul tag e neterminat
                    break
                ts = int.from_bytes(h[4:7], 'big') | (h[7] << 24)
                if felie:
                    if h[0] == 18:
                        continue                          # metadatele vechi (rezoluția de la început) nu ajută
                    if h[0] in (8, 9) and not _e_antet(h[0], date[:2]):
                        if (ultim is not None and (ts < ultim - 1000 or ts > ultim + 60000)) or ts < k_ms - 1000:
                            bun = False                   # ceasul sare: felia n-ar mai corespunde cu timpul lui ffmpeg
                            break
                        ultim = ts
                        if (ts - start_ts) / 1000 > pana_la + 2:
                            break
                    ts = max(0, ts - k_ms)
                    sus = max(sus, ts)
                if h[0] == 9 and len(date) > 5 and (date[0] & 0x0F) == 7:
                    if date[1] == 0:
                        lung, nal = _parametri_avc(date)
                    elif date[1] == 1 and (date[0] >> 4) == 1 and nal and len(date) > 5 + lung and date[5 + lung] & 0x1F != 7:
                        date = date[:5] + b''.join(len(x).to_bytes(lung, 'big') + x for x in nal) + date[5:]   # cadru-cheie
                scrie(h[:1] + len(date).to_bytes(3, 'big') + h[4:11] + date, ts)
    if not felie:
        return 0.0
    k = (k_ms - start_ts) / 1000
    if not bun or sus / 1000 < 0.8 * (pana_la - k):       # felia n-a ieșit cât trebuia: mai bine fișierul întreg
        return None
    return round(k, 3)


def durata(cale):
    """Durata în secunde a unui fișier video (din antetul citit de ffmpeg), sau None."""
    try:
        r = subprocess.run([FFMPEG, '-hide_banner', '-i', cale], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def verifica_fisier(cale):
    """None dacă videoul se decodează curat (început și sfârșit), altfel eroarea. Prinde și fișierele în care au scris
    două procese deodată sau care s-au oprit la jumătate."""
    for poz in (['-t', '3'], ['-sseof', '-3']):
        try:
            r = subprocess.run([FFMPEG, '-hide_banner', '-v', 'error'] + (poz if poz[0] == '-sseof' else []) + ['-i', cale]
                               + (poz if poz[0] == '-t' else []) + ['-f', 'null', '-'], capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        err = (r.stderr or '').strip()
        if r.returncode != 0 or err:
            return err[-300:] or f'ffmpeg a ieșit cu {r.returncode}'
    return None


def info_video(cale):
    """(lățime, înălțime, fps) din primul flux video, sau None."""
    try:
        r = subprocess.run([FFMPEG, '-hide_banner', '-i', cale], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'Video: .*?, (\d{2,5})x(\d{2,5})[ ,\[].*?(?:(\d+(?:\.\d+)?) fps|(\d+(?:\.\d+)?) tbr)', r.stderr)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), float(m.group(3) or m.group(4) or 30)


def ore_minute(sec):
    h, m = divmod(int(round((sec or 0) / 60)), 60)
    return f'{h} h {m:02d} min' if h else f'{m} min'


def jos_prioritate():
    """Argumente care pornesc munca grea (transcriere, montaj) puțin sub prioritatea normală: folosește și nucleele de performanță,
    dar când se întâlnește cu Colectorul (Chrome), Colectorul trece înainte. Până la v1.29 era taskpolicy -b + nice 15,
    adică doar cele 4 nuclee eficiente și I/O lent; Lucian a cerut viteză maximă (1 dec. 2026)."""
    return ['/usr/bin/nice', '-n', '5']


def scoate_din_fundal(pid):
    """Un job launchd cu ProcessType Background își trece frâna (doar nucleele eficiente, I/O lent) și copiilor.
    O scoatem de pe procesul de muncă grea: setpriority(PRIO_DARWIN_PROCESS, pid, 0). Pe alt sistem decât macOS nu face nimic."""
    if sys.platform != 'darwin':
        return False
    try:
        import ctypes
        return ctypes.CDLL(None, use_errno=True).setpriority(4, int(pid), 0) == 0
    except Exception:
        return False


def permite_fisiere_din_cloud():
    """macOS: folderele Google Drive care stau doar în cloud („dataless”, ex. „Biți - rețete”, făcut din Drive) se aduc
    local la cerere, dar clipperul (pornit de launchd) primea EDEADLK, „Resource deadlock avoided” (11 dec.), până nu
    cere asta: setiopolicy_np(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES=3, IOPOL_SCOPE_PROCESS=0, ON=2)."""
    if sys.platform != 'darwin':
        return False
    try:
        import ctypes
        return ctypes.CDLL(None, use_errno=True).setiopolicy_np(3, 0, 2) == 0
    except Exception:
        return False


def stare_prioritate():
    """Pentru jurnal: nice-ul supraveghetorului și dacă rulează ca proces de fundal (frâna macOS)."""
    try:
        nice = os.getpriority(os.PRIO_PROCESS, 0)
    except (AttributeError, OSError):
        nice = '?'
    fundal = '?'
    if sys.platform == 'darwin':
        try:
            import ctypes
            r = ctypes.CDLL(None).getpriority(4, 0)
            fundal = 'da' if r > 0 else 'nu' if r == 0 else '?'
        except Exception:
            pass
    return f'nice {nice}, fundal {fundal}'
