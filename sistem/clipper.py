#!/usr/bin/env python3
# Clipperul TikTok — supraveghetorul (job launchd ro.lucian.clipper, fără ferestre, fără Chrome).
# Felia 1: la fiecare 90 de secunde verifică dacă creatorul a intrat live pe vreunul dintre conturile lui;
# dacă da, înregistrează fluxul video direct (nu ecranul) + chatul ca date, se oprește singur la final,
# lipește bucățile dacă live-ul cade și revine în câteva minute, face remux MP4 fără re-encodare.
# Păzește discul: sub prag nu pornește înregistrări noi și trimite alertă pe Telegram.
# Mai departe (feliile 2–5), fiecare sesiune trece prin etapele benzii; vezi banda().
import os, re, shutil, signal, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipper_dans  # noqa: E402
from clipper_banda import Banda  # noqa: E402
from clipper_comun import (ACASA, DATE, DECIZII, FFMPEG, LIVE, PYTHON, RECORDER, STARE,  # noqa: E402
                           cfg, citeste_json, creator_al, durata, este_flv, eveniment, flv_cu_parametri, gb_liberi, jurnal,
                           ore_minute, scrie_json, stare_prioritate, trimite)

VERSIUNE_CLIPPER = '1.7'
PAS_BANDA = 10                  # banda (tăieri, postări, starea pentru /acum) merge la 10 s; verificarea live-urilor la 90 s
AICI = os.path.dirname(os.path.abspath(__file__))
ALERTA_REPETATA = 6 * 3600
WAF_LA_RAND = 5                 # atâtea conturi la rând cu WAF = TikTok a blocat tot IP-ul, nu un cont
ACTIVE = os.path.join(DATE, 'inregistrari_active.json')   # PID-urile înregistrărilor, ca să le preia supraveghetorul nou


class Adoptat:
    """Un proces pornit de supraveghetorul de dinainte de o repornire (recorder, chat, caffeinate), preluat din mers.
    Seamănă cu subprocess.Popen cât îi trebuie benzii: poll, send_signal, terminate, returncode."""
    def __init__(self, pid):
        self.pid, self.returncode = int(pid), None

    def poll(self):
        if self.returncode is None:
            try:
                os.kill(self.pid, 0)
            except ProcessLookupError:
                self.returncode = 0
            except PermissionError:
                pass
        return self.returncode

    def send_signal(self, sig):
        try:
            os.kill(self.pid, sig)
        except ProcessLookupError:
            pass

    def terminate(self):
        self.send_signal(signal.SIGTERM)


def comanda(pid):
    try:
        return subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''


class Clipper(Banda):
    pauza_waf = 0                       # TikTok a blocat IP-ul: câte secunde stau verificările (se dublează cât ține blocarea)
    pauza_pana = 0.0
    waf_la_rand = 0
    ultima_verificare = 0.0             # conturile se întreabă pe rând, la distanțe egale

    def __init__(self):
        self.c = cfg()
        self.inreg = {}                 # cont -> {'proc', 'chat', 'cafea', 'folder', 'de_la'}
        self.conturi = {}               # cont -> {'live', 'verificat', 'eroare'}
        self.stare = citeste_json(STARE)
        self.api = None
        self.erori_din = None           # de când nu reușim să verificăm nimic
        self.benzi = {}                 # transcrierea (banda audio) și tăierea (banda video), în paralel
        self.camere = {}                # cont -> camera live verificată acum (o primește recorderul, ca să nu mai întrebe TikRec)
        self.esuat = {}                 # cont -> când a picat recorderul imediat (live privat, cere cont logat): pauză 30 min
        self.cod_la_pornire = self.amprenta_cod()
        os.makedirs(LIVE, exist_ok=True)
        os.makedirs(DECIZII, exist_ok=True)

    # -------------------------------------------------------------- verificarea live
    _fir = threading.local()

    def tiktok(self):
        """Clientul TikTok al firului curent (verificările merg în paralel, iar o sesiune HTTP nu se împarte între fire)."""
        if getattr(self._fir, 'api', None) is None:
            if RECORDER not in sys.path:
                sys.path.insert(0, RECORDER)
            from core.tiktok_api import TikTokAPI
            self._fir.api = TikTokAPI(proxy=None, cookies={'sessionid_ss': '', 'tt-target-idc': 'useast2a'})
        return self._fir.api

    @staticmethod
    def camera_direct(cont):
        """Camera live aflată direct de la TikTok (prin TikTokLive), în ~0,5 s. TikRec, serviciul recorderului, pică des."""
        import asyncio
        from TikTokLive.client.web.web_client import TikTokWebClient

        async def afla():
            w = TikTokWebClient()
            try:
                return await w.fetch_room_id_from_api(cont)
            finally:
                await w.close()
        return asyncio.run(afla())

    def e_live(self, cont):
        api = self.tiktok()
        try:
            room = self.camera_direct(cont)
        except Exception as e:                            # rezerva: TikRec, prin recorder
            jurnal(f'@{cont}: TikTok direct n-a răspuns ({type(e).__name__}); încerc prin TikRec')
            room = api.get_room_id_from_user(cont)
        live = bool(room) and api.is_room_alive(room)
        self.camere[cont] = str(room) if live else None
        return live

    def verifica_unul(self, cont):
        try:
            return cont, self.e_live(cont), None
        except Exception as e:
            self._fir.api = None                          # sesiune HTTP nouă la următoarea încercare
            return cont, False, f'{type(e).__name__}: {str(e)[:160]}'

    def verifica_conturile(self):
        """La fiecare trecere, cel mult un cont: cel verificat cel mai demult, ca toate să fie întrebate o dată pe interval, la
        distanțe egale (15 conturi în 300 s = unul la 20 s). Până pe 24 dec. le întrebam pe toate deodată: TikTok răspundea
        primelor ~7, iar cele de la coada listei picau aproape la fiecare tur (1.142 de eșecuri la ultimul, 11 la al doilea),
        rezerva TikRec lua WAF, iar live-urile lor se pierdeau."""
        acum = time.time()
        if acum < self.pauza_pana:
            return                                        # IP blocat de TikTok: fiecare cerere în plus lungește blocarea
        interval = self.c['interval_secunde']
        de_verificat = [c for c in self.c['conturi'] if c not in self.inreg and acum - self.esuat.get(c, 0) >= 1800]

        def vechi(c):
            return self.conturi.get(c, {}).get('verificat') or 0
        scadente = sorted((c for c in de_verificat if acum - vechi(c) >= interval), key=vechi)   # la egalitate, ordinea din config
        if not scadente or acum - self.ultima_verificare < 0.9 * interval / len(de_verificat):
            return
        self.ultima_verificare = acum
        cont, live, err = self.verifica_unul(scadente[0])
        self.conturi[cont] = {'live': live, 'verificat': acum, 'eroare': err}
        if err:
            jurnal(f'verificarea @{cont} a dat eroare: {err}')
            self.waf_la_rand = self.waf_la_rand + 1 if 'WAF' in err else 0
            if 'WAF' in err and (self.pauza_waf or self.waf_la_rand >= min(WAF_LA_RAND, len(de_verificat))):
                self.pauza_waf = min(self.pauza_waf * 2, 7200) if self.pauza_waf else 900   # nu un cont: tot IP-ul
                self.pauza_pana = time.time() + self.pauza_waf
                self.waf_la_rand = 0
                jurnal(f'TikTok a blocat IP-ul (WAF): opresc verificările {self.pauza_waf // 60} min; înregistrările în curs merg mai departe')
                if self.alerta('waf'):
                    trimite(f'⚠️ TikTok a blocat temporar IP-ul Mac mini-ului: clipperul nu mai vede live-urile noi.\n'
                            f'Opresc verificările {self.pauza_waf // 60} min (insistența lungește blocarea), apoi încerc din nou. '
                            'Înregistrările deja pornite merg mai departe.', sunet=True)
            self.erori_din = self.erori_din or acum
            if acum - self.erori_din > 1800 and self.alerta('verificare'):
                trimite(f'⚠️ Clipperul TikTok nu mai poate verifica live-urile de peste 30 de minute.\nUltima eroare: {err}', sunet=True)
            return
        self.pauza_waf = self.waf_la_rand = 0
        if self.erori_din and acum - self.erori_din > 1800:
            trimite('🟢 Clipperul TikTok verifică din nou live-urile.')
        self.erori_din = None
        self.stare.pop('alerta_verificare', None)
        if live and len(self.inreg) >= int(self.c.get('max_inregistrari') or 6):
            if self.alerta(f'plin_{cont}'):
                jurnal(f'@{cont} e live, dar înregistrez deja {len(self.inreg)} live-uri (limita din config); îl sar')
        elif live:
            self.porneste_inregistrarea(cont)

    def alerta(self, fel):
        """True dacă e momentul să trimitem alerta de felul ăsta (prima dată, apoi la 6 ore)."""
        cheie = f'alerta_{fel}'
        if time.time() - self.stare.get(cheie, 0) < ALERTA_REPETATA:
            return False
        self.stare[cheie] = time.time()
        return True

    # -------------------------------------------------------------- înregistrarea
    def sesiune_recenta(self, cont):
        """Folderul unei sesiuni a aceluiași cont care s-a oprit de curând (live căzut și reluat), dacă există."""
        limita = time.time() - self.c['pauza_reluare_minute'] * 60
        for f in sorted(os.listdir(LIVE), reverse=True):
            s = citeste_json(os.path.join(LIVE, f, 'sesiune.json'))
            if s.get('cont') == cont and s.get('etapa') == 'pauza' and s.get('oprit', 0) >= limita:
                return os.path.join(LIVE, f)
        return None

    def porneste_inregistrarea(self, cont):
        liber = gb_liberi()
        if liber < self.c['prag_disc_gb']:
            jurnal(f'@{cont} e live, dar am doar {liber:.0f} GB liberi: nu înregistrez')
            if self.alerta('disc'):
                trimite(f'⚠️ Clipper: @{cont} e live, dar sunt doar {liber:.0f} GB liberi (prag {self.c["prag_disc_gb"]} GB). '
                        'Nu pornesc înregistrări noi până nu se face loc.', sunet=True)
            return
        folder = self.sesiune_recenta(cont)
        reluare = folder is not None
        if not folder:
            folder = os.path.join(LIVE, time.strftime('%Y-%m-%d_%H-%M_') + cont)
            os.makedirs(folder, exist_ok=True)
        cr = creator_al(cont, c=self.c)
        s = citeste_json(os.path.join(folder, 'sesiune.json')) or {'cont': cont, 'creat': time.time()}
        s.update({'etapa': 'inregistrare', 'oprit': None, 'anuntat': True, 'creator': cr.get('id'), 'creator_nume': cr.get('nume')})
        scrie_json(os.path.join(folder, 'sesiune.json'), s)
        import clipper_analiza
        clipper_analiza.prioritar_din_profil(folder, cr)
        jur = open(os.path.join(folder, 'inregistrare.log'), 'a')
        env = dict(os.environ, PATH=os.path.join(ACASA, 'bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', PYTHONUNBUFFERED='1')
        # în sesiunea lor proprie: dacă supraveghetorul se repornește (cod nou), înregistrarea merge mai departe
        proc = subprocess.Popen([PYTHON, os.path.join(AICI, 'clipper_inregistreaza.py'), cont, folder] + ([self.camere[cont]] if self.camere.get(cont) else []),
                                stdout=jur, stderr=subprocess.STDOUT, cwd=folder, env=env, start_new_session=True)
        chat = subprocess.Popen([PYTHON, os.path.join(AICI, 'clipper_chat.py'), cont, folder],
                                stdout=subprocess.DEVNULL, stderr=open(os.path.join(folder, 'chat.log'), 'a'),
                                cwd=folder, env=env, start_new_session=True)
        cafea = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(proc.pid)], start_new_session=True)   # Mac-ul nu adoarme
        self.inreg[cont] = {'proc': proc, 'chat': chat, 'cafea': cafea, 'folder': folder, 'de_la': time.time()}
        self.salveaza_active()
        jurnal(f'@{cont} e live: {"reiau" if reluare else "pornesc"} înregistrarea în {folder}')
        eveniment(f'🔴 @{cont} {"a revenit live: reiau" if reluare else "e live: pornesc"} înregistrarea')
        if not reluare:
            trimite(f'🔴 {cr.get("nume") or "Creatorul"} e live pe @{cont}. Înregistrez fluxul curat (fără chat pe imagine).'
                    + (' Clipurile apelurilor încheiate vin pe parcurs, cât merge live-ul.' if self.c.get('postare_automata') else ''))

    def opreste(self, cont, motiv):
        r = self.inreg.get(cont)
        if r and r['proc'].poll() is None:
            jurnal(f'opresc înregistrarea @{cont}: {motiv}')
            try:
                r['proc'].send_signal(signal.SIGINT)       # recorderul se oprește curat și face remux MP4
            except OSError:
                pass

    def verifica_inregistrarile(self):
        liber = gb_liberi()
        for cont, r in list(self.inreg.items()):
            if r['proc'].poll() is None:
                if liber < self.c['prag_oprire_gb']:
                    self.opreste(cont, f'doar {liber:.0f} GB liberi')
                    if self.alerta('disc_oprit'):
                        trimite(f'⚠️ Clipper: am oprit înregistrarea @{cont}, au rămas doar {liber:.0f} GB liberi pe Mac mini.', sunet=True)
                continue
            for p in ('chat', 'cafea'):                    # live-ul s-a terminat (sau recorderul a căzut)
                if r[p].poll() is None:
                    r[p].terminate()
            del self.inreg[cont]
            self.salveaza_active()
            if time.time() - r['de_la'] < 90 and r['proc'].returncode != 0:
                self.esuat[cont] = time.time()            # a picat imediat: nu-l mai pornim în buclă
                cauza = ''
                try:                                          # cauza reală: ultimul rând din jurnalul recorderului
                    rest = [x.strip() for x in open(os.path.join(r['folder'], 'inregistrare.log'), encoding='utf-8', errors='replace').read().splitlines() if x.strip()]
                    cauza = rest[-1][:200] if rest else ''
                except OSError:
                    pass
                jurnal(f'@{cont}: recorderul a picat imediat (cod {r["proc"].returncode}; {cauza or "fără mesaj în jurnal"}); reîncerc peste 30 min')
            s_cale = os.path.join(r['folder'], 'sesiune.json')
            s = citeste_json(s_cale)
            s.update({'etapa': 'pauza', 'oprit': time.time()})
            scrie_json(s_cale, s)
            jurnal(f'@{cont}: recorderul s-a oprit (cod {r["proc"].returncode}); aștept {self.c["pauza_reluare_minute"]} min o eventuală reluare')
            eveniment(f'⏸ live-ul @{cont} s-a oprit; aștept {self.c["pauza_reluare_minute"]} min o reluare')

    # -------------------------------------------------------------- încheierea sesiunii: bucăți -> brut.mp4
    def parti(self, folder):
        """Bucățile înregistrate, în ordine; repară bucățile rămase nefinalizate (remux fără re-encodare)."""
        for f in sorted(os.listdir(folder)):
            if f.endswith('_flv.mp4') or f.endswith('_hls.ts'):
                sursa = os.path.join(folder, f)
                tinta = re.sub(r'_(flv\.mp4|hls\.ts)$', '.mp4', sursa)
                intrare = sursa
                if este_flv(sursa):                       # parametrii video în fața fiecărui cadru-cheie: altfel MP4-ul
                    intrare = sursa + '.reparat.flv'      # iese cu dungi colorate după o schimbare de rezoluție (10 dec.)
                    try:
                        flv_cu_parametri(sursa, intrare)
                    except Exception as e:
                        jurnal(f'repararea FLV {f} a dat eroare, remux direct: {e}')
                        intrare = sursa
                r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', intrare, '-c', 'copy', tinta],
                                   capture_output=True, text=True)
                if intrare != sursa and os.path.exists(intrare):
                    os.remove(intrare)
                if r.returncode == 0 and (durata(tinta) or 0) > 0:
                    os.remove(sursa)
                else:
                    jurnal(f'remux eșuat pentru {sursa}: {r.stderr[-300:]}')
        rez = []
        for f in sorted(os.listdir(folder)):
            m = re.match(r'TK_.+_(\d{4})\.(\d\d)\.(\d\d)_(\d\d)-(\d\d)-(\d\d)\.mp4$', f)
            if m:
                start = time.mktime(time.strptime('-'.join(m.groups()), '%Y-%m-%d-%H-%M-%S'))
                d = durata(os.path.join(folder, f)) or 0
                if d > 0:
                    rez.append({'fisier': f, 'start': start, 'durata': round(d, 2)})
                else:
                    os.remove(os.path.join(folder, f))
        return rez

    def incheie_sesiunile(self):
        limita = time.time() - self.c['pauza_reluare_minute'] * 60
        for f in sorted(os.listdir(LIVE)):
            folder = os.path.join(LIVE, f)
            s_cale = os.path.join(folder, 'sesiune.json')
            s = citeste_json(s_cale)
            if s.get('etapa') != 'pauza' or (s.get('oprit') or 0) > limita:
                continue
            parti = self.parti(folder)
            total = sum(p['durata'] for p in parti)
            if total < self.c['durata_minima_minute'] * 60:
                jurnal(f'{f}: doar {total:.0f} s înregistrate, arunc sesiunea')
                if s.get('anuntat'):
                    ultima = ''
                    try:
                        ultima = [x for x in open(os.path.join(folder, 'inregistrare.log'), encoding='utf-8', errors='replace')
                                  .read().splitlines() if x.strip()][-1][-200:]
                    except (OSError, IndexError):
                        pass
                    trimite(f'⚠️ Live-ul de pe @{s.get("cont")} s-a terminat, dar am prins doar {total:.0f} s; nu fac clipuri din el.'
                            + (f'\nUltimul mesaj al recorderului: {ultima}' if ultima else ''))
                shutil.rmtree(folder, ignore_errors=True)
                continue
            brut = os.path.join(folder, 'brut.mp4')
            if len(parti) == 1:
                os.replace(os.path.join(folder, parti[0]['fisier']), brut)
            else:
                lista = os.path.join(folder, 'parti.txt')
                open(lista, 'w').write(''.join(f"file '{p['fisier']}'\n" for p in parti))
                r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0',
                                    '-i', lista, '-c', 'copy', brut], capture_output=True, text=True, cwd=folder)
                if r.returncode == 0 and abs((durata(brut) or 0) - total) < 30:
                    for p in parti:
                        os.remove(os.path.join(folder, p['fisier']))
                    os.remove(lista)
                else:                                     # bucăți incompatibile: păstrăm cea mai lungă
                    jurnal(f'{f}: lipirea bucăților a eșuat ({r.stderr[-200:]}); păstrez cea mai lungă')
                    cea_mai = max(parti, key=lambda p: p['durata'])
                    for p in parti:
                        if p is not cea_mai:
                            os.remove(os.path.join(folder, p['fisier']))
                    os.replace(os.path.join(folder, cea_mai['fisier']), brut)
                    parti, total = [cea_mai], cea_mai['durata']
            gb = os.path.getsize(brut) / 1e9
            s.update({'etapa': 'inregistrat', 'parti': parti, 'durata': round(total, 1), 'gb': round(gb, 2), 'inregistrat_la': time.time()})
            scrie_json(s_cale, s)
            jurnal(f'{f}: sesiune încheiată, {ore_minute(total)}, {gb:.1f} GB')
            eveniment(f'⏹ live încheiat @{s.get("cont")}: {ore_minute(total)}, {gb:.1f} GB')
            gata_live = len(citeste_json(os.path.join(folder, 'live_stare.json')).get('apeluri', []))
            trimite(f'⏹ Live-ul de pe @{s.get("cont")} s-a terminat: {ore_minute(total)} înregistrate ({gb:.1f} GB).\n'
                    + (f'{gata_live} apeluri sunt deja tăiate din timpul live-ului. ' if gata_live else '')
                    + ('Urmează restul: transcriere, tăiere, postare automată.' if self.c.get('postare_automata')
                       else 'Urmează transcrierea și tăierea; clipurile vin aici, cu butoane, pentru aprobare.'))

    # -------------------------------------------------------------- starea pentru /clipper și panou
    def scrie_starea(self):
        sesiuni = []
        for f in sorted(os.listdir(LIVE)):
            s = citeste_json(os.path.join(LIVE, f, 'sesiune.json'))
            if s:
                sesiuni.append({'folder': f, 'cont': s.get('cont'), 'etapa': s.get('etapa'), 'durata': s.get('durata'), 'gb': s.get('gb')})
        self.stare.update({
            'versiune': VERSIUNE_CLIPPER, 'actualizat': time.time(), 'gb_liberi': round(gb_liberi(), 1),
            'lucru': {'fel': self.greu['fel'], 'folder': os.path.basename(self.greu['folder']), 'de_la': self.greu['de_la'],
                      'text': self.greu.get('text', '')} if self.greu else None,
            'lucrari': [{'banda': b, 'fel': g['fel'], 'folder': os.path.basename(g['folder']), 'de_la': g['de_la'], 'text': g.get('text', '')}
                        for b, g in self.benzi.items() if g],
            'postare_automata': bool(self.c.get('postare_automata')),
            'conturi': self.conturi, 'sesiuni': sesiuni,
            'inregistrari': {c: {'folder': os.path.basename(r['folder']), 'de_la': r['de_la'],
                                 'transcris_min': round(sum(p.get('pana_la', 0) for p in citeste_json(os.path.join(r['folder'], 'transcriere_live.json'))
                                                            .get('parti', {}).values()) / 60),
                                 'gb': round(sum(os.path.getsize(os.path.join(r['folder'], x)) for x in os.listdir(r['folder'])
                                                 if x.startswith('TK_')) / 1e9, 2)}
                             for c, r in self.inreg.items()}})
        scrie_json(STARE, self.stare)

    # -------------------------------------------------------------- înregistrările care supraviețuiesc unei reporniri
    def salveaza_active(self):
        scrie_json(ACTIVE, {c: {'rec': r['proc'].pid, 'chat': r['chat'].pid, 'cafea': r['cafea'].pid,
                                'folder': r['folder'], 'de_la': r['de_la']} for c, r in self.inreg.items()})

    def preia_active(self):
        """După o repornire: înregistrările încă vii (pornite de supraveghetorul de dinainte) se preiau, nu se opresc."""
        for cont, x in citeste_json(ACTIVE).items():
            if 'clipper_inregistreaza.py' in comanda(x.get('rec', 0)) and cont in comanda(x['rec']):
                self.inreg[cont] = {'proc': Adoptat(x['rec']), 'chat': Adoptat(x['chat']), 'cafea': Adoptat(x['cafea']),
                                    'folder': x['folder'], 'de_la': x.get('de_la', time.time())}
                jurnal(f'@{cont}: preiau înregistrarea în curs (pornită înainte de repornire)')
        self.salveaza_active()

    # -------------------------------------------------------------- repornire după actualizare
    def amprenta_cod(self):
        return {f: os.path.getmtime(os.path.join(AICI, f)) for f in os.listdir(AICI) if f.startswith('clipper') and f.endswith('.py')}

    def liber_de_treaba(self):
        """Se poate reporni pentru cod nou: nimic greu în lucru. Înregistrările merg mai departe și le preia cel nou."""
        return not self.greu

    def evaluare_zilnica(self):
        """O dată pe zi, după 09:00: evaluarea zilei trecute și reglajul automat (gratis, pe Mac)."""
        zi = time.strftime('%Y-%m-%d', time.localtime(time.time() - 3600))
        if time.localtime().tm_hour < 9 or self.stare.get('evaluat_zi') == zi:
            return
        self.stare['evaluat_zi'] = zi
        try:
            import clipper_evaluare
            clipper_evaluare.evalueaza()
            self.c = cfg()                                # reglajul poate schimba pragurile și ordinea creatorilor
        except Exception as e:
            jurnal(f'evaluarea zilnică a dat eroare: {type(e).__name__}: {e}')

    def tura(self, completa=True):
        self.c = cfg()
        self.verifica_inregistrarile()
        self.verifica_conturile()                         # câte un cont la fiecare trecere, nu toate deodată
        if completa:
            self.incheie_sesiunile()
        self.banda()
        if completa:
            self.curata()
            self.evaluare_zilnica()
        self.scrie_starea()

    def ruleaza(self):
        jurnal(f'clipper v{VERSIUNE_CLIPPER} pornit ({stare_prioritate()}); urmăresc: ' + ', '.join('@' + c for c in self.c['conturi']))
        self.preia_active()
        preluate = {os.path.basename(r['folder']) for r in self.inreg.values()}
        for f in os.listdir(LIVE):                        # o înregistrare întreruptă de o repornire trece la încheiere
            s_cale = os.path.join(LIVE, f, 'sesiune.json')
            s = citeste_json(s_cale)
            if s.get('etapa') == 'inregistrare' and f not in preluate:
                s.update({'etapa': 'pauza', 'oprit': time.time()})
                scrie_json(s_cale, s)
        self.reia_intrerupte()
        try:
            clipper_dans.porneste()                       # o singură dată (1 ian. 2027)
        except Exception as e:
            jurnal(f'pornirea căutării dansului a dat eroare: {type(e).__name__}: {e}')
        ultima_completa = 0.0
        while True:
            completa = time.time() - ultima_completa >= self.c['interval_secunde']
            if completa:
                ultima_completa = time.time()
            cod_nou = self.amprenta_cod() != self.cod_la_pornire
            if cod_nou and not self.fara_lucru_nou:
                jurnal('cod nou (actualizare automată): termin lucrul greu în curs, nu pornesc altul, apoi repornesc')
            self.fara_lucru_nou = cod_nou                 # cu live-uri multe, coada nu se golește niciodată singură
            try:
                self.tura(completa)
            except Exception as e:
                jurnal(f'tura a dat eroare: {type(e).__name__}: {e}')
            if cod_nou and self.liber_de_treaba():
                jurnal('cod nou (actualizare automată): repornesc; înregistrările în curs merg mai departe'
                       + (f' ({", ".join("@" + c for c in self.inreg)})' if self.inreg else ''))
                self.salveaza_active()
                sys.exit(0)                               # launchd mă pornește din nou cu codul nou
            time.sleep(PAS_BANDA)


def opreste_tot(clipper):
    def h(_sig, _frm):
        for cont in list(clipper.inreg):
            clipper.opreste(cont, 'clipperul se oprește')
        deadline = time.time() + 120
        while any(r['proc'].poll() is None for r in clipper.inreg.values()) and time.time() < deadline:
            time.sleep(1)
        sys.exit(0)
    return h


if __name__ == '__main__':
    cl = Clipper()
    signal.signal(signal.SIGTERM, opreste_tot(cl))
    cl.ruleaza()
