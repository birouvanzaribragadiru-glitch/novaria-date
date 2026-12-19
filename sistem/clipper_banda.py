#!/usr/bin/env python3
# Clipperul TikTok — banda (feliile 2–5), parte din supraveghetor (clipper.py).
#
# În timpul live-ului (etapa „inregistrare” / „pauza”):
#   transcriere live la fiecare 5 minute înregistrate -> cerere_live.md (de la ultimul apel tăiat până unde e transcris)
#   -> sarcina Claude (la 10 minute) scrie analiza_live.json cu apelurile deja încheiate
#   -> fiecare apel se taie din bucata care încă se înregistrează, unul câte unul, și pleacă imediat:
#      • postare automată (config „postare_automata”): direct în coada de postare + pe Telegram cu „🚫 Nu-l posta”
#      • altfel: pe Telegram cu „✅ Postează / 🗑 Aruncă”
# După live: inregistrat -> transcriere (refolosește ce s-a transcris live) -> asteapta_analiza (doar restul live-ului)
#   -> analizat -> taiere -> trimis -> gata
#   • transcrierea și tăierea rulează pe rând (una singură odată), cu prioritate mică
#   • coada de postare: de_publicat/<id>/ (clip.mp4 + info.json); sarcina Claude postează prin vidIQ și scrie rezultatul
# Fără bază de date cu oamenii: registrul ține doar folderul și clipul, iar transcrierile pleacă odată cu înregistrarea.
import datetime, glob, json, os, re, shutil, subprocess, threading, time

from clipper_analiza import cronologie_live, plan, plan_live, pregateste, pregateste_live
from clipper_comun import (ACASA, DATE, DECIZII, LIVE, PYTHON, cfg, citeste_json, creator_al, creatori, durata, eveniment, permite_fisiere_din_cloud, retrage_mesaj, verifica_fisier,
                           jos_prioritate, jurnal, ore_minute, scoate_din_fundal, scrie_json, trimite, trimite_video)

AICI = os.path.dirname(os.path.abspath(__file__))
REGISTRU = os.path.join(DATE, 'clipuri.json')           # id -> {folder, cid, stare, nr}
PUBLICARE = os.path.join(DATE, 'de_publicat')
EPISOADE = os.path.join(ACASA, 'episoade.json')         # doar contoarele: {"urmatorul": N (primul creator), "pe_creator": {id: N}}
ASTEPTARE_ANALIZA = 3 * 3600
ASTEPTARE_LIVE_LA_FINAL = 30 * 60                       # după live, o cerere live fără răspuns se mai așteaptă atât
INTERVAL_LIVE = 60                                      # cât de des se uită după o bucată nouă de 5 minute, în timpul live-ului
PASTRARE_CLIPURI_ZILE = 7
LIMITA_ZILNICA = re.compile(r'spam_risk_too_many_posts|limita zilnic|too many posts', re.I)   # vidIQ / Zernio (TikTok 40000)
STARI_FINALE = ('aprobat', 'aruncat', 'postat', 'programat', 'expirat', 'eroare_publicare', 'anulat', 'pierdut', 'respins_imagine',
                'pe_drive')
DRIVE_LOCAL = os.path.join(DATE, 'pentru_drive')        # clipurile pentru Drive așteaptă aici până apare Google Drive pe Mac
VIZUAL = os.path.join(DATE, 'vizual')                  # momentele tăiate așteaptă aici verificarea pe imagine (o face sarcina Claude)
ZERNIO_STARE = os.path.join(DATE, 'postare_zernio.json')  # merge postarea de pe Mini? (panoul ține sarcina deoparte doar atunci)
ASTEPTARE_VIZUAL = 3 * 3600                            # fără verdict în atâta timp, clipul pleacă oricum, marcat „neverificat”
ETAPE_LIVE = ('inregistrare', 'pauza')


def text_postare(clip, nr, marca=None, parte=None):
    """Textul de pe TikTok. Numele seriei (de ex. „Mioara Show”) apare mereu în descriere și ca hashtag: e cuvântul cheie
    pe care nu-l ocupă nimeni (cercetarea SEO din 30 nov.)."""
    taguri = [h if h.startswith('#') else '#' + h for h in clip.get('hashtaguri', []) if h.strip('#')]
    descriere = clip.get('descriere', '')
    if marca:
        if marca.lower() not in (descriere + clip.get('titlu', '')).lower():
            descriere = f'{marca} 📞 {descriere}'.strip()
        tag = '#' + re.sub(r'[^a-z0-9]', '', marca.lower())
        if tag not in [t.lower() for t in taguri]:
            taguri.insert(1 if taguri else 0, tag)
    prefix = (f'Ep. {nr} · ' if nr else '') + (f'partea {parte[0]}/{parte[1]} · ' if parte else '')
    return f"{prefix}{clip.get('titlu', '')}\n\n{descriere}\n\n{' '.join(taguri)}".strip()


def parti_rezultat(rez_toate, cid):
    """(cheie, rezultat) pentru clipul cid: el însuși sau, dacă a fost împărțit, fiecare parte."""
    r = rez_toate.get(cid) or {}
    if r.get('parti'):
        return [(k, rez_toate.get(k) or {}) for k in r['parti']]
    return [(cid, r)]


def baza(cid):
    return re.sub(r'p\d+$', '', cid)


def radacina_drive():
    """„My Drive” din Google Drive for desktop (~/Library/CloudStorage/GoogleDrive-<cont>/), sau None dacă nu e instalat."""
    for cont in sorted(glob.glob(os.path.expanduser('~/Library/CloudStorage/GoogleDrive-*'))):
        for nume in ('My Drive', 'Drive-ul meu'):
            if os.path.isdir(os.path.join(cont, nume)):
                return os.path.join(cont, nume)
    return None


def id_clip(folder, cid):
    return re.sub(r'\D', '', os.path.basename(folder))[:12] + '-' + cid


def eticheta_clip(clip, nr=None):
    if clip['fel'] == 'apel':
        return (f'Ep. {nr} ' if nr else '') + f"„{clip.get('titlu') or clip.get('prenume') or '?'}”"
    return f"momentul „{clip.get('titlu') or '?'}”"


def plansa_clip(clip, iesire, durata_s):
    """Planșa cu 4 cadre a clipului, aceeași ca la juriu."""
    from clipper_juriu import plansa                      # importat aici: juriul aduce după el panoul
    plansa(clip, iesire, durata_s)


def text_clip(folder, clip):
    """Ce se spune în clip: din transcrierea de după live sau, în timpul live-ului, din cea live."""
    segmente = citeste_json(os.path.join(folder, 'transcriere.json')).get('segmente')
    if not segmente:
        try:
            segmente = cronologie_live(folder)['segmente']
        except Exception:
            segmente = []
    a, b = clip.get('start', 0), clip.get('end', 0)
    return ' '.join(x['text'].strip() for x in segmente if a - 1 <= x['start'] < b)[:1500]


def ora_postarii(cale, i, acum, pauza):
    """Ora din top (`publica_la`). Un clip rămas în urmă (Mini oprit, Zernio căzut) pleacă cât mai curând, dar tot la
    cel puțin o pauză de celelalte postări ale contului, nu toate odată."""
    alte = []
    for c in glob.glob(os.path.join(PUBLICARE, '*', 'info.json')):
        x = citeste_json(c)
        if os.path.abspath(c) == os.path.abspath(cale) or x.get('cont') != i.get('cont'):
            continue
        t = {'programat': x.get('programat_pentru'), 'postat': x.get('postat_la'),
             'aprobat': x.get('publica_la'), 'se_posteaza': x.get('publica_la')}.get(x.get('stare'))
        if t:
            alte.append(t)
    t = max(i.get('publica_la') or acum, acum + 60)
    while True:
        aproape = [o for o in alte if abs(t - o) < pauza]
        if not aproape:
            return t
        t = max(aproape) + pauza


class Banda:
    benzi = None                                          # lucrul greu în curs, pe bandă: {'audio': {...}, 'video': {...}}
    BANDA = {'transcriere': 'audio', 'transcriere_live': 'audio', 'taiere': 'video', 'taiere_live': 'video', 'rerandare': 'video'}

    @property
    def greu(self):
        """Un lucru greu în curs, oricare (pentru stare și curățenie). Benzile: audio (Whisper, pe GPU) și video (ffmpeg,
        pe procesor și encoderul video) merg în paralel: nu se încurcă una pe alta, iar memoria ajunge pentru amândouă."""
        return next((g for g in (self.benzi or {}).values() if g), None)
    ultima_live = {}                                      # folder -> ultima rulare a transcrierii live
    doar_folder = None                                    # ajutorul temporar: doar pașii din timpul live-ului, doar aici
    fara_lucru_nou = False                                # cod nou așteaptă: termin ce e în curs, nu pornesc altceva, apoi repornesc

    # -------------------------------------------------------------- ajutoare
    def sesiuni(self):
        for f in sorted(os.listdir(LIVE)):
            folder = os.path.join(LIVE, f)
            if self.doar_folder and folder != self.doar_folder:
                continue
            s = citeste_json(os.path.join(folder, 'sesiune.json'))
            if s:
                yield f, folder, s

    @staticmethod
    def seteaza(folder, **x):
        cale = os.path.join(folder, 'sesiune.json')
        s = citeste_json(cale)
        s.update(x)
        scrie_json(cale, s)
        return s

    @staticmethod
    def stare_live(folder, **x):
        cale = os.path.join(folder, 'live_stare.json')
        L = citeste_json(cale)
        if x:
            L.update(x)
            scrie_json(cale, L)
        return L

    def automat(self):
        """Totul automat (episoadele se numerotează la tăiere). „hibrid” nu e asta: acolo apelurile așteaptă aprobarea."""
        return self.c.get('postare_automata') is True

    def porneste_greu(self, fel, args, folder, text='', **extra):
        env = dict(os.environ, PATH=os.path.join(ACASA, 'bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', PYTHONUNBUFFERED='1',
                   HF_HOME=os.path.join(ACASA, 'modele'), HF_HUB_DISABLE_TELEMETRY='1')
        jur = open(os.path.join(folder, fel + '.log'), 'a')
        p = subprocess.Popen(jos_prioritate() + [PYTHON] + args, stdout=jur, stderr=subprocess.STDOUT, env=env, cwd=folder)
        scoate_din_fundal(p.pid)
        if self.benzi is None:
            self.benzi = {}
        self.benzi[self.BANDA.get(fel, 'video')] = dict(proc=p, fel=fel, folder=folder, de_la=time.time(), text=text, **extra)
        jurnal(f'{os.path.basename(folder)}: pornesc {fel} {text}'.rstrip())

    @staticmethod
    def ultima_linie(folder, fel):
        try:
            linii = [x for x in open(os.path.join(folder, fel + '.log'), encoding='utf-8', errors='replace').read().splitlines() if x.strip()]
            return linii[-1][-300:] if linii else ''
        except OSError:
            return ''

    def reia_intrerupte(self):
        """După o repornire: ce era la jumătate se reia de la etapa de dinainte."""
        for _f, folder, s in self.sesiuni():
            if s.get('etapa') == 'transcriere':
                self.seteaza(folder, etapa='inregistrat')
            elif s.get('etapa') == 'taiere':
                self.seteaza(folder, etapa='analizat')
            elif s.get('etapa') == 'asteapta_analiza' and not os.path.exists(os.path.join(folder, 'analiza.json')) \
                    and os.path.exists(os.path.join(folder, 'cerere_analiza.md')):
                pregateste(folder)                        # cererea scrisă de o versiune mai veche: doar ce n-a fost tăiat live
            L = self.stare_live(folder)
            if L.get('in_lucru'):                         # clipul tăiat live când s-a oprit supraveghetorul
                self.stare_live(folder, de_taiat=[L['in_lucru']] + L.get('de_taiat', []), in_lucru=None)
        reg = citeste_json(REGISTRU)
        for r in reg.values():
            if r.get('stare') == 'rerandare_in_curs':
                r['stare'] = 'rerandare'
        scrie_json(REGISTRU, reg)

    # -------------------------------------------------------------- pasul principal, la fiecare tură
    def banda(self):
        if self.benzi is None:
            self.benzi = {}
        for b, g in list(self.benzi.items()):
            if g and g['proc'].poll() is not None:
                self.benzi[b] = None
                try:
                    self.dupa_lucru(g)
                except Exception as e:
                    jurnal(f'după {g["fel"]} a dat eroare: {type(e).__name__}: {e}')
        if not self.doar_folder:
            self.clipuri_pierdute()
            self.verificari_imagine()
            self.lives_pe_drive()
            if glob.glob(os.path.join(DRIVE_LOCAL, '**', '*.mp4'), recursive=True):
                self.muta_pe_drive()                      # Google Drive a apărut între timp pe Mac
            self.curata_drive()
            self.postari_zernio()
            self.lucru_api()
            self.decizii()
            self.intrebari()
            self.propuneri()
        self.publicari()
        for f, folder, s in self.sesiuni():
            e = s.get('etapa')
            if os.path.exists(os.path.join(folder, 'analiza_live.json')):
                if os.path.exists(os.path.join(folder, 'cerere_analiza.md')):     # a venit după cererea finală: o cuprinde aceea
                    os.replace(os.path.join(folder, 'analiza_live.json'), os.path.join(folder, 'analiza_live_tarzie.json'))
                else:
                    self.aplica_analiza_live(folder, s)
            if e != 'asteapta_analiza' or self.doar_folder:
                continue
            if not os.path.exists(os.path.join(folder, 'cerere_analiza.md')):
                L = self.stare_live(folder)
                if L.get('cerere') and time.time() - L['cerere'].get('la', 0) < ASTEPTARE_LIVE_LA_FINAL:
                    continue                              # încă așteptăm analiza live: cererea finală începe după ea
                if L.get('cerere'):
                    self.stare_live(folder, cerere=None)
                    if os.path.exists(os.path.join(folder, 'cerere_live.md')):
                        os.remove(os.path.join(folder, 'cerere_live.md'))
                pregateste(folder)
                self.seteaza(folder, cerere_la=time.time())
                eveniment(f'🧠 am cerut analiza de după live (@{s.get("cont")})')
            elif os.path.exists(os.path.join(folder, 'analiza.json')):
                p, probleme = plan(folder)
                if probleme:
                    jurnal(f'{f}: analiza are probleme: {probleme}')
                self.seteaza(folder, etapa='analizat' if p['clipuri'] else ('trimis' if self.asteapta_decizii(folder) else 'gata'),
                             analizat_la=time.time())
                eveniment(f'🧠 analiza de după live: {len([c for c in p["clipuri"] if c["fel"] == "apel"])} apeluri de tăiat')
                if not p['clipuri'] and not self.stare_live(folder).get('apeluri'):
                    trimite(f'ℹ️ Live-ul @{s.get("cont")} din {f[:10]}: analiza n-a găsit niciun apel de tăiat.')
            elif time.time() - s.get('cerere_la', time.time()) > ASTEPTARE_ANALIZA and not s.get('alerta_analiza'):
                self.seteaza(folder, alerta_analiza=time.time())
                trimite(f'⏳ Live-ul @{s.get("cont")} e transcris de peste 3 ore, dar analiza n-a venit. '
                        'E deschisă aplicația Claude pe Mac mini? Sarcina „Clipper TikTok” rulează la 10 minute.', sunet=True)
        if self.fara_lucru_nou:
            return
        if not self.benzi.get('video'):
            self.porneste_video()
        if not self.benzi.get('audio'):
            self.porneste_audio()

    def porneste_video(self):
        """Banda video (ffmpeg): renumerotări, apoi clipurile găsite live, apoi tăierea de după live."""
        reg = citeste_json(REGISTRU)
        for cid, r in reg.items():                        # întâi renumerotările (clipul aprobat așteaptă după ele)
            if self.doar_folder:
                break
            if r.get('stare') == 'rerandare' and os.path.exists(os.path.join(r['folder'], 'brut.mp4')):
                r['stare'] = 'rerandare_in_curs'
                scrie_json(REGISTRU, reg)
                self.porneste_greu('rerandare', [os.path.join(AICI, 'clipper_taie.py'), r['folder'], r['cid'], str(r['nr'])],
                                   r['folder'], id=cid, text=f"Ep. {r['nr']}")
                return
        for f, folder, s in self.sesiuni():                # clipurile găsite în timpul live-ului, unul câte unul
            if self.taie_urmatorul_live(folder):
                return
        for f, folder, s in self.sesiuni():
            if s.get('etapa') == 'analizat' and not self.doar_folder:
                self.seteaza(folder, etapa='taiere')
                self.porneste_greu('taiere', [os.path.join(AICI, 'clipper_taie.py'), folder, '--de-la', str(self.numar_episod(rezerva=False, folder=folder))],
                                   folder)
                return

    def porneste_audio(self):
        """Banda audio (Whisper): transcrierea de după live, apoi transcrierea live, cu rândul la live-ul așteptat cel mai mult."""
        for f, folder, s in self.sesiuni():
            if s.get('etapa') == 'inregistrat' and not self.doar_folder:
                self.seteaza(folder, etapa='transcriere')
                self.porneste_greu('transcriere', [os.path.join(AICI, 'clipper_transcrie.py'), folder], folder)
                return
        gata = [(self.ultima_live.get(folder, 0), folder) for f, folder, s in self.sesiuni()
                if s.get('etapa') in ETAPE_LIVE and time.time() - self.ultima_live.get(folder, 0) > INTERVAL_LIVE]
        if gata:                                          # cu multe live-uri deodată, fiecare își primește rândul
            folder = min(gata)[1]
            self.ultima_live[folder] = time.time()
            self.porneste_greu('transcriere_live', [os.path.join(AICI, 'clipper_transcrie.py'), '--live', folder], folder)

    # -------------------------------------------------------------- creatorul și numerotarea episoadelor (fiecare creator are seria lui)
    @staticmethod
    def creator(folder):
        s = citeste_json(os.path.join(folder, 'sesiune.json'))
        return creator_al(cont=s.get('cont'), ident=s.get('creator'))

    @staticmethod
    def implicit():
        return (creatori() or [{'id': 'mioara'}])[0]['id']

    def urmatorul(self, cr):
        e = citeste_json(EPISOADE)
        return e.get('urmatorul', 1) if cr == self.implicit() else (e.get('pe_creator') or {}).get(cr, 1)

    def seteaza_urmatorul(self, cr, n):
        e = citeste_json(EPISOADE)
        if cr == self.implicit():
            e['urmatorul'] = n
        else:
            e.setdefault('pe_creator', {})[cr] = n
        scrie_json(EPISOADE, e)

    def numar_episod(self, rezerva=True, folder=None):
        """Numărul următorului episod al creatorului. Cu postare automată se rezervă pe loc (clipul pleacă singur);
        altfel e provizoriu: ce așteaptă decizia ta e numărat ca și cum ar fi aprobat."""
        cr = self.creator(folder)['id'] if folder else self.implicit()
        urm = self.urmatorul(cr)
        if self.automat():
            if rezerva:
                self.seteaza_urmatorul(cr, urm + 1)
            return urm
        return urm + len({(r.get('folder'), baza(r.get('cid', ''))) for r in citeste_json(REGISTRU).values()
                          if r.get('stare') == 'trimis' and r.get('cid', '').startswith('apel') and r.get('creator', self.implicit()) == cr})

    def elibereaza_numar(self, nr, cr=None):
        """Un episod rezervat care n-a mai ieșit (eroare, anulat): dacă e ultimul dat, numărul se refolosește."""
        cr = cr or self.implicit()
        if nr and self.urmatorul(cr) == nr + 1:
            self.seteaza_urmatorul(cr, nr)

    # -------------------------------------------------------------- în timpul live-ului
    def aplica_analiza_live(self, folder, s):
        cale, clipuri, probleme = plan_live(folder)
        if probleme:
            jurnal(f'{os.path.basename(folder)}: analiza live: {probleme}')
        L = self.stare_live(folder)
        apeluri = [c for c in clipuri if c['fel'] == 'apel']
        eveniment(f'🧠 analiza live #{L.get("runde")}: {len(apeluri)} apeluri încheiate'
                  + (f', {len(clipuri) - len(apeluri)} momente' if len(clipuri) > len(apeluri) else '')
                  + f' (până la {int(L.get("gata_pana_la", 0) // 3600)}:{int(L.get("gata_pana_la", 0) % 3600 // 60):02d})')
        de_taiat = list(L.get('de_taiat', []))
        for c in clipuri:
            cid = f"{c['fel']}{c['nr']:02d}"
            if c.get('sari'):
                trimite(f"⏭ Am sărit {'apelul cu ' + (c.get('prenume') or '?') if c['fel'] == 'apel' else 'un moment'} "
                        f"(live @{s.get('cont')}): {c['sari']}")
                eveniment(f"⏭ sărit {c.get('prenume') or c.get('titlu') or cid}: {c['sari'][:60]}")
            else:
                de_taiat.append({'plan': os.path.basename(cale), 'cid': cid})
        self.stare_live(folder, de_taiat=de_taiat)

    def taie_urmatorul_live(self, folder):
        L = self.stare_live(folder)
        live = citeste_json(os.path.join(folder, 'sesiune.json')).get('etapa') in ETAPE_LIVE
        coada = L.get('de_taiat') or []
        k = next((k for k, x in enumerate(coada) if not (x.get('dupa_live') and live)), None)   # reîncercările: abia după live
        if k is None:
            return False
        x, rest = coada[k], coada[:k] + coada[k + 1:]
        clip = next((c for c in citeste_json(os.path.join(folder, x['plan'])).get('clipuri', [])
                     if f"{c['fel']}{c['nr']:02d}" == x['cid']), None)
        if not clip:
            self.stare_live(folder, de_taiat=rest)
            return False
        nr = (x.get('nr') or self.numar_episod(folder=folder)) if clip['fel'] == 'apel' else None
        x = dict(x, nr=nr)
        self.stare_live(folder, de_taiat=rest, in_lucru=x)
        self.porneste_greu('taiere_live', [os.path.join(AICI, 'clipper_taie.py'), folder, '--plan', x['plan'], x['cid'], str(nr or '')],
                           folder, text=eticheta_clip(clip, nr), cid=x['cid'], plan=x['plan'], nr=nr,
                           reincercat=bool(x.get('reincercat')))
        return True

    # -------------------------------------------------------------- după transcriere / tăiere / renumerotare
    def dupa_lucru(self, g):
        folder, cod = g['folder'], g['proc'].returncode
        f = os.path.basename(folder)
        s = citeste_json(os.path.join(folder, 'sesiune.json'))
        if g['fel'] == 'transcriere_live':
            if cod != 0:
                jurnal(f'{f}: transcrierea live a dat eroare: {self.ultima_linie(folder, "transcriere_live")}')
            elif pregateste_live(folder):
                L = self.stare_live(folder)
                c = L.get('cerere') or {}
                eveniment(f'🧠 cerere de analiză live #{c.get("nr")} (până la {int(c.get("pana_la", 0) // 3600)}:'
                          f'{int(c.get("pana_la", 0) % 3600 // 60):02d}); o ia Claude la următoarea rulare')
            return
        if g['fel'] == 'transcriere':
            tr = citeste_json(os.path.join(folder, 'transcriere.json'))
            if cod != 0 or not tr.get('segmente'):
                self.seteaza(folder, etapa='eroare', eroare='transcrierea a eșuat')
                trimite(f'⚠️ Transcrierea live-ului @{s.get("cont")} ({f}) a eșuat: {self.ultima_linie(folder, "transcriere")}', sunet=True)
                return
            self.seteaza(folder, etapa='asteapta_analiza')      # cererea o scrie banda, după ultima analiză live
            jurnal(f'{f}: transcris ({ore_minute(tr.get("din_live", 0))} deja din timpul live-ului, restul în '
                   f'{ore_minute(time.time() - g["de_la"])})')
            eveniment(f'📝 transcris tot live-ul @{s.get("cont")} ({ore_minute(tr.get("durata", 0))})')
        elif g['fel'] == 'taiere_live':
            self.stare_live(folder, in_lucru=None)
            planul = citeste_json(os.path.join(folder, g['plan'])).get('clipuri', [])
            clip = next((c for c in planul if f"{c['fel']}{c['nr']:02d}" == g['cid']), None)
            rez_toate = citeste_json(os.path.join(folder, 'clipuri.json'))
            if clip:
                sarite, erori = [], []
                ok = False
                for cheie, rez in parti_rezultat(rez_toate, g['cid']):
                    ok = self.livreaza(folder, s, clip, cheie, rez, sarite, erori) or ok
                if not ok and self.automat():
                    self.elibereaza_numar(g.get('nr'), self.creator(folder)['id'])
                if erori and not ok and not g.get('reincercat'):
                    # o eroare la editare în timpul live-ului nu pierde clipul: se mai încearcă o dată, din înregistrarea completă
                    self.stare_live(folder, de_taiat=self.stare_live(folder).get('de_taiat', []) + [
                        {'plan': g['plan'], 'cid': g['cid'], 'dupa_live': True, 'reincercat': True}])
                    trimite(f'⚠️ {eticheta_clip(clip, None)} a dat eroare la editare; îl mai încerc o dată după ce se termină live-ul.')
                    eveniment(f'🔁 {eticheta_clip(clip, None)}: reîncerc editarea după live')
                    erori = []
                for x in sarite:
                    trimite(f'⏭ Sărit (protecția datelor): {x}')
                for x in erori:
                    trimite(f'⚠️ Un clip n-a ieșit: {x}', sunet=True)
                if ok and clip['fel'] == 'apel':          # numărul episodului, pentru cererea de după live
                    L = self.stare_live(folder)
                    for a in L.get('apeluri', []):
                        if a.get('nr') == clip['nr']:
                            a['episod'] = g.get('nr')
                    self.stare_live(folder, apeluri=L.get('apeluri', []))
        elif g['fel'] == 'taiere':
            self.trimite_clipurile(folder, s, cod)
        elif g['fel'] == 'rerandare':
            reg = citeste_json(REGISTRU)
            r = reg.get(g['id'])
            if r:
                rez = citeste_json(os.path.join(folder, 'clipuri.json')).get(r['cid'], {})
                r['stare'] = 'rerandare_esuata' if (cod != 0 or rez.get('eroare')) else 'trimis'
                scrie_json(REGISTRU, reg)
                self.muta_la_publicare(g['id'], r)

    def livreaza(self, folder, s, clip, cid, r, sarite, erori):
        """Un clip tăiat pleacă mai departe: în coada de postare (automat) sau pe Telegram pentru decizie. True dacă a plecat."""
        f = os.path.basename(folder)
        eticheta = f"apelul {clip['nr']} ({clip.get('prenume') or '?'})" if clip['fel'] == 'apel' else f"momentul {clip['nr']}"
        if r.get('parte'):
            eticheta += f", partea {r['parte'][0]}/{r['parte'][1]}"
        if r.get('sarit'):
            sarite.append(f'{eticheta}: {r["sarit"]}')
            eveniment(f'⏭ sărit {eticheta}: {r["sarit"][:60]}')
            return False
        if not r.get('fisier') or r.get('eroare'):
            jurnal(f'{f}: {eticheta} n-a ieșit: {str(r.get("eroare") or "fără fișier")[-400:]}')
            erori.append(f'{eticheta} („{clip.get("titlu") or "?"}”): editarea a dat greș, nu s-a postat nimic. '
                         'Detaliile tehnice sunt în jurnalul de pe Mac.')
            eveniment(f'⚠️ {eticheta} n-a ieșit la editare')
            return False
        ident = id_clip(folder, cid)
        if citeste_json(REGISTRU).get(ident, {}).get('stare') in ('trimis',) + STARI_FINALE:
            jurnal(f'{ident}: e deja trimis / decis ({citeste_json(REGISTRU)[ident]["stare"]}); nu-l mai trimit o dată')
            return True                                   # o tăiere dublată (repornire) nu trimite clipul a doua oară
        nr = r.get('nr_episod')
        cr = self.creator(folder)
        if cr.get('livrare') == 'drive':                  # Biți: clipurile sunt pentru el, nu le postăm noi
            return self.pune_pe_drive(folder, clip, cid, r, ident, cr)
        if clip['fel'] == 'moment' and cr.get('acord') and not clip.get('prioritar'):   # live prioritar: le judecă Lucian
            oprit = self.poarta_imagine(folder, clip, cid, r, ident, cr, eticheta)
            if oprit:
                return 'vizual' if oprit == 'vizual' else False
        zi = f[8:10] + '.' + f[5:7]
        cap = (f"🎬 Ep. {nr} · " if clip['fel'] == 'apel' else '⚡ Moment · ') + \
            (f"partea {r['parte'][0]}/{r['parte'][1]} · " if r.get('parte') else '') + (clip.get('titlu') or '')
        detalii = f"⏱ {int(r['durata'] // 60)}:{int(r['durata'] % 60):02d} · {eticheta} · {cr.get('nume')}, live @{s.get('cont')} din {zi}"
        if r.get('bipuri'):
            detalii += f" · 🔇 {r['bipuri']} {'bip' if r['bipuri'] == 1 else 'bipuri'}"
        if r['durata'] > float(self.c.get('durata_max_tiktok') or 595):
            detalii += '\n⚠️ E mai lung decât primește TikTok prin aplicații; s-ar putea să fie refuzat.'
        v = citeste_json(os.path.join(VIZUAL, ident + '.json')) if clip['fel'] == 'moment' else {}
        if v.get('ok'):
            detalii += f"\n👁 Pe imagine: {v.get('scor', '?')}/10 · {v.get('motiv') or ''}"
        elif v:
            detalii += '\n👁 Neverificat pe imagine (sarcina n-a răspuns în 3 ore)'
        if clip.get('avertisment'):
            cap += f"\n⚠️ De verificat înainte să postezi: {clip['avertisment']}"
        text_tiktok = text_postare(clip, nr if clip['fel'] == 'apel' else None, cr.get('marca') or cr.get('nume'), r.get('parte'))
        reg = citeste_json(REGISTRU)
        if self.postez_singur(cr, clip):                  # un clip cu avertisment așteaptă mereu decizia ta
            text = (f"{cap}\n{detalii}\n\n🚀 Se postează singur pe @{cr.get('cont_postare')} la următoarea rulare "
                    f"(cel mult ~10 min). Dacă nu vrei, apasă „Nu-l posta” până atunci.\n\nDescriere pe TikTok:\n{text_tiktok}")
            m = trimite_video(r['telegram'], text, butoane=[[('🚫 Nu-l posta', f'clip:n:{ident}')]], sunet=False)
            reg[ident] = {'folder': folder, 'cid': cid, 'stare': 'trimis', 'nr': nr, 'trimis_la': time.time(),
                          'mesaj_id': (m or {}).get('message_id'), 'creator': cr['id'], 'parte': r.get('parte'), 'tip': clip.get('tip') or clip['fel']}
            scrie_json(REGISTRU, reg)
            self.muta_la_publicare(ident, reg[ident], automat=True)
            eveniment(f'✂️ gata {eticheta_clip(clip, nr)} → în coada de postare')
            return True
        text = f"{cap}\n{detalii}\n\nDescriere pe TikTok:\n{text_tiktok}"
        butoane = [[('✅ Postează', f'clip:p:{ident}'), ('🗑 Aruncă', f'clip:a:{ident}')]]
        if not cr.get('acord'):                           # fără acordul creatorului: îl vezi, dar nu se poate posta
            text = (f"{cap}\n{detalii}\n\n🔒 {cr.get('nume')} n-a dat încă acordul pentru postare: clipul nu se poate posta. "
                    f"Când îți zice „da”, spune-mi și deblochez postarea.\n\nDescriere pe TikTok:\n{text_tiktok}")
            butoane = [[('🗑 Aruncă', f'clip:a:{ident}')]]
        m = trimite_video(r['telegram'], text, butoane=butoane)
        if not m:
            erori.append(f'{eticheta}: Telegram n-a primit clipul')
            return False
        reg[ident] = {'folder': folder, 'cid': cid, 'stare': 'trimis', 'nr': nr, 'trimis_la': time.time(),
                      'mesaj_id': m.get('message_id'), 'creator': cr['id'], 'parte': r.get('parte'), 'tip': clip.get('tip') or clip['fel']}
        scrie_json(REGISTRU, reg)
        for k in ('telegram', 'coperta'):                 # copia mică a ajuns pe Telegram: nu mai ocupă loc
            if r.get(k) and os.path.exists(r[k]):
                os.remove(r[k])
        eveniment(f'✂️ gata {eticheta_clip(clip, nr)} → pe Telegram, așteaptă decizia ta')
        return True

    def pune_pe_drive(self, folder, clip, cid, r, ident, cr):
        """Clipul merge în folderul creatorului din Google Drive (`drive_folder`/<ziua live-ului>), de unde îl descarcă el;
        numele începe cu minutul din live, ca etapele să stea în ordine. Lui Lucian îi scrie pe scurt, fără sunet."""
        f = os.path.basename(folder)
        titlu = re.sub(r'[\\/:*?"<>|]', '', clip.get('titlu') or 'etapa').strip()[:80] or 'etapa'
        sub = os.path.join(cr.get('drive_folder') or cr.get('nume') or cr['id'], f[:10])   # un folder pe zi, cu data (11 dec.)
        nume = f'{titlu}.mp4' if clip.get('segmente') else f"{int(float(clip.get('start') or 0) // 60):03d} min - {titlu}.mp4"
        rad = radacina_drive()
        if any(os.path.exists(os.path.join(x, sub, nume)) for x in (DRIVE_LOCAL, rad) if x):
            nume = f'{nume[:-4]} ({f[11:16]}).mp4'          # al doilea live din aceeași zi: ora live-ului în nume
        os.makedirs(os.path.join(DRIVE_LOCAL, sub), exist_ok=True)
        shutil.copy2(r['fisier'], os.path.join(DRIVE_LOCAL, sub, nume))
        reg = citeste_json(REGISTRU)
        reg[ident] = {'folder': folder, 'cid': cid, 'stare': 'pe_drive', 'trimis_la': time.time(), 'creator': cr['id'],
                      'tip': clip.get('tip') or clip['fel'], 'drive': os.path.join(sub, nume)}
        scrie_json(REGISTRU, reg)
        pe_drive = self.muta_pe_drive()
        trimite(f"🍳 {cr.get('nume')} · {titlu} ({int(r['durata'] // 60)}:{int(r['durata'] % 60):02d}) → "
                + (f'pus pe Drive, în „{sub}”' if pe_drive else
                   'așteaptă pe Mac mini: Google Drive nu e încă instalat acolo (îl mut singur când apare)'), sunet=False)
        eveniment(f'🍳 {eticheta_clip(clip, None)} → pe Drive ({cr.get("nume")})')
        return True

    def muta_pe_drive(self):
        """Mută în Google Drive ce așteaptă în DRIVE_LOCAL. True dacă Google Drive e pe Mac."""
        rad = radacina_drive()
        if not rad:
            return False
        permite_fisiere_din_cloud()
        try:
            for cale in glob.glob(os.path.join(DRIVE_LOCAL, '**', '*.mp4'), recursive=True):
                dest = os.path.join(rad, os.path.relpath(cale, DRIVE_LOCAL))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.move(cale, dest)
        except OSError as e:                              # macOS poate refuza accesul la Google Drive: restul benzii merge
            if str(e) != getattr(self, 'eroare_drive', None):
                self.eroare_drive = str(e)
                jurnal(f'mutarea pe Google Drive a dat eroare (clipurile rămân în {DRIVE_LOCAL}): {e}')
            return False
        return True

    def lives_pe_drive(self, acum=None):
        """Lucian, 19 dec.: live-urile întregi ale creatorilor cu `drive_live` (Mioara) merg pe Drive, în `drive_folder`/<ziua
        live-ului>, ca episoadele lui Biți, și se șterg la fel după `drive_zile` zile. Clipurile lor se postează ca până acum."""
        cu_live = {cr['id']: cr for cr in creatori() if cr.get('drive_live') and cr.get('drive_folder')}
        if not cu_live:
            return
        azi = datetime.date.fromtimestamp(acum or time.time())
        for f, folder, s in self.sesiuni():
            cr = cu_live.get(s.get('creator'))
            brut, semn = os.path.join(folder, 'brut.mp4'), os.path.join(folder, 'live_pe_drive.txt')
            if not cr or s.get('etapa') in ('inregistrare', 'pauza') or not os.path.exists(brut) or os.path.exists(semn):
                continue
            try:
                if (azi - datetime.date.fromisoformat(f[:10])).days >= int(cr.get('drive_zile') or 3):
                    continue                              # s-ar șterge oricum de pe Drive
            except ValueError:
                continue
            m = int((s.get('durata') or durata(brut) or 0) // 60)
            sub = os.path.join(cr['drive_folder'], f[:10])
            nume = f"Live {f[11:16]} ({f'{m // 60} h {m % 60:02d} min' if m >= 60 else f'{m} min'}).mp4"
            tinta = os.path.join(DRIVE_LOCAL, sub, nume)
            try:
                os.makedirs(os.path.dirname(tinta), exist_ok=True)
                shutil.copy2(brut, tinta + '.partial')    # cât se copiază, mutarea pe Drive nu-l vede (nu e .mp4)
                os.replace(tinta + '.partial', tinta)
            except OSError as e:
                jurnal(f'{f}: copia live-ului pentru Drive a dat eroare: {e}')
                continue
            open(semn, 'w').write(os.path.join(sub, nume))
            pe_drive = self.muta_pe_drive()
            trimite(f"🎥 Live-ul {cr.get('nume')} de la {f[11:16].replace('-', ':')} ({nume[len('Live 00-00 ('):-5]}) → "
                    + (f'pus pe Drive, în „{sub}”' if pe_drive else 'așteaptă pe Mac mini să apară Google Drive'), sunet=False)

    def curata_drive(self, acum=None):
        """Lucian, 11 dec.: episoadele de pe Drive se șterg singure după `drive_zile` zile. Se șterg doar folderele zilelor
        (AAAA-LL-ZZ) din folderul creatorului (`drive_folder`); nimic altceva din Drive. Merge cel mult o dată pe oră."""
        acum = acum or time.time()
        if acum - getattr(self, 'curatat_drive', 0) < 3600 or not radacina_drive():
            return
        self.curatat_drive = acum
        permite_fisiere_din_cloud()
        azi = datetime.date.fromtimestamp(acum)
        for cr in creatori():
            zile, nume = cr.get('drive_zile'), cr.get('drive_folder')
            if not (cr.get('livrare') == 'drive' or cr.get('drive_live')) or not zile or not nume:
                continue
            baza = os.path.join(radacina_drive(), nume)
            try:
                zilele = os.listdir(baza) if os.path.isdir(baza) else []
                for z in zilele:
                    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', z) and (azi - datetime.date.fromisoformat(z)).days >= int(zile):
                        shutil.rmtree(os.path.join(baza, z))
                        jurnal(f'Drive: am șters „{nume}/{z}” (mai vechi de {zile} zile)')
            except (OSError, ValueError) as e:
                jurnal(f'curățenia de pe Drive a dat eroare: {e}')

    def trimite_clipurile(self, folder, s, cod):
        f = os.path.basename(folder)
        rez = citeste_json(os.path.join(folder, 'clipuri.json'))
        planul = citeste_json(os.path.join(folder, 'plan_taiere.json')).get('clipuri', [])
        trimise, la_imagine, sarite, erori = 0, 0, [], []
        zi = f[8:10] + '.' + f[5:7]
        nr_max = 0
        for clip in planul:
            cid = f"{clip['fel']}{clip['nr']:02d}"
            for cheie, r in parti_rezultat(rez, cid):
                plecat = self.livreaza(folder, s, clip, cheie, r, sarite, erori)
                if plecat:
                    trimise += 1
                    la_imagine += plecat == 'vizual'
                    nr_max = max(nr_max, r.get('nr_episod') or 0)
        if self.automat() and nr_max:                     # numerele folosite la tăiere sunt acum definitive
            cr = self.creator(folder)['id']
            self.seteaza_urmatorul(cr, max(self.urmatorul(cr), nr_max + 1))
        live = len(self.stare_live(folder).get('apeluri', []))
        ce = 'în coada de postare' if self.automat() else 'trimise pentru aprobare'
        rezumat = [f"📦 Live-ul @{s.get('cont')} din {zi} ({ore_minute(s.get('durata'))}): {trimise} clipuri {ce} după live"
                   + (f" (plus {live} apeluri tăiate deja în timpul live-ului)." if live else '.')
                   + (f" {la_imagine} trec întâi prin verificarea pe imagine: le primești doar dacă creatorul e în cadru "
                      "și se întâmplă ceva." if la_imagine else '')]
        if sarite:
            rezumat += ['', '⏭ Sărite (protecția datelor):'] + ['• ' + x for x in sarite]
        if erori:
            rezumat += ['', '⚠️ Cu erori:'] + ['• ' + x for x in erori]
        trimite('\n'.join(rezumat), sunet=False)
        self.seteaza(folder, etapa='trimis' if trimise else 'gata', trimis_la=time.time())
        self.sterge_brut_dupa_taiere(folder)

    @staticmethod
    def asteapta_decizii(folder):
        """Clipurile sesiunii care încă așteaptă butonul tău (fișierele lor stau în folderul sesiunii)."""
        return [k for k, r in citeste_json(REGISTRU).items()
                if r.get('folder') == folder and r.get('stare') in ('trimis', 'rerandare', 'de_vazut')]

    def sterge_brut_dupa_taiere(self, folder):
        """La creatorii cu momente, înregistrarea brută nu mai trebuie după tăierea de după live (clipurile sunt
        fișiere separate, iar momentele nu se renumerotează): se șterge imediat, ca să nu se adune zeci de GB pe seară."""
        if self.creator(folder).get('tip') != 'momente' or self.stare_live(folder).get('de_taiat'):
            return
        eliberat = 0
        for f in os.listdir(folder):
            if f == 'brut.mp4' or (f.startswith('TK_') and f.endswith('.mp4')):
                eliberat += os.path.getsize(os.path.join(folder, f))
                os.remove(os.path.join(folder, f))
        if eliberat:
            self.seteaza(folder, brut_sters=time.time())
            jurnal(f'{os.path.basename(folder)}: clipurile sunt tăiate; am șters înregistrarea brută ({eliberat / 1e9:.1f} GB)')

    # -------------------------------------------------------------- deciziile din Telegram (când postarea nu e automată)
    def decizii(self):
        reg = citeste_json(REGISTRU)
        schimbat = False
        for nume in sorted(os.listdir(DECIZII)):
            if not nume.endswith('.json'):
                continue
            ident = nume[:-5]
            d = citeste_json(os.path.join(DECIZII, nume))
            os.remove(os.path.join(DECIZII, nume))
            r = reg.get(ident)
            if not r or r.get('stare') != 'trimis':
                if r and r.get('stare') == 'expirat':
                    trimite('Clipul ăsta a expirat (au trecut 7 zile) și a fost șters; nu-l mai pot posta.')
                continue
            schimbat = True
            if d.get('decizie') == 'arunca':
                r['stare'] = 'aruncat'
                self.sterge_clip(r)
                jurnal(f'clip {ident}: aruncat')
                eveniment(f'🗑 aruncat clipul {ident}')
                continue
            if r['cid'].startswith('apel') and (r.get('parte') or re.search(r'p\d+$', r['cid'])):
                cr = r.get('creator') or self.implicit()      # o parte: păstrează numărul episodului ei
                self.seteaza_urmatorul(cr, max(self.urmatorul(cr), (r.get('nr') or 0) + 1))
            elif r['cid'].startswith('apel'):
                cr = r.get('creator') or self.implicit()
                urm = self.urmatorul(cr)
                if r.get('nr') != urm and os.path.exists(os.path.join(r['folder'], 'brut.mp4')):
                    # numerotarea rămâne la rând chiar dacă ai aruncat ceva înainte: refac clipul cu numărul corect
                    self.seteaza_urmatorul(cr, urm + 1)
                    r.update(stare='rerandare', nr=urm)
                    jurnal(f'clip {ident}: aprobat ca Ep. {urm}; îl refac cu numărul corect')
                    continue
                # numărul de pe imagine rămâne (înregistrarea brută nu mai e, deci nu se poate reface)
                r['nr'] = r.get('nr') or urm
                self.seteaza_urmatorul(cr, max(urm, r['nr']) + 1)
            self.muta_la_publicare(ident, r)
        if schimbat:
            scrie_json(REGISTRU, reg)
        # sesiunile în care totul are decizie s-au terminat
        for _f, folder, s in self.sesiuni():
            if s.get('etapa') == 'trimis':
                ale_ei = [r for r in reg.values() if r.get('folder') == folder]
                if ale_ei and all(r.get('stare') in STARI_FINALE for r in ale_ei):
                    self.seteaza(folder, etapa='gata')

    @staticmethod
    def sterge_clip(r):
        rez = citeste_json(os.path.join(r['folder'], 'clipuri.json')).get(r['cid'], {})
        for k in ('fisier', 'telegram', 'coperta'):
            if rez.get(k) and os.path.exists(rez[k]):
                os.remove(rez[k])

    def muta_la_publicare(self, ident, r, automat=False):
        rez = citeste_json(os.path.join(r['folder'], 'clipuri.json')).get(r['cid'], {})
        clip = rez.get('clip') or {}
        if not rez.get('fisier') or not os.path.exists(rez['fisier']):
            r['stare'] = 'eroare_publicare'
            trimite(f'⚠️ Nu mai găsesc fișierul clipului „{clip.get("titlu", ident)}”, deci nu-l pot posta.')
            return
        if not durata(rez['fisier']) or verifica_fisier(rez['fisier']):   # neterminat sau stricat: nu-l postăm
            r['stare'] = 'eroare_publicare'
            jurnal(f'clip {ident}: fișierul nu e întreg ({rez["fisier"]}); nu intră în coada de postare')
            trimite(f'⚠️ Fișierul clipului „{clip.get("titlu", ident)}” nu e întreg, deci nu l-am pus la postare. Îl refac și ți-l trimit din nou.')
            return
        nr = r.get('nr') if r['cid'].startswith('apel') else None
        cr = creator_al(ident=r.get('creator')) if r.get('creator') else self.creator(r['folder'])
        if not cr.get('acord'):
            r['stare'] = 'eroare_publicare'
            trimite(f'🔒 Nu postez clipuri de la {cr.get("nume")} până nu-ți dă acordul. Spune-mi când l-ai primit.')
            return
        dosar = os.path.join(PUBLICARE, ident)
        os.makedirs(dosar, exist_ok=True)
        shutil.move(rez['fisier'], os.path.join(dosar, 'clip.mp4'))
        scrie_json(os.path.join(dosar, 'info.json'), {
            'id': ident, 'stare': 'aprobat', 'aprobat_la': time.time(),
            'aprobat_de': 'automat (postare automată cerută de Lucian)' if automat else 'Lucian, cu butonul din Telegram',
            'creator': cr.get('id'), 'cont': cr.get('cont_postare') or self.c.get('cont_postare'),
            'titlu': clip.get('titlu'), 'episod': nr, 'parte': rez.get('parte'), 'tip': clip.get('tip') or clip.get('fel'), 'test': bool(clip.get('test')),
            'scor': clip.get('scor'),                     # pentru topul zilei (clipper_panou)
            'scor_imagine': citeste_json(os.path.join(VIZUAL, ident + '.json')).get('scor'),   # nota de la verificarea pe imagine
            'prioritar': bool(clip.get('prioritar')),     # live marcat de Lucian: intră primul în top
            'text': text_postare(clip, nr, cr.get('marca') or cr.get('nume'), rez.get('parte')),
            'secunda_coperta': rez.get('secunda_coperta', 1.0), 'durata': rez.get('durata'),
            'fisier': os.path.join(dosar, 'clip.mp4')})
        for k in ('telegram', 'coperta'):
            if rez.get(k) and os.path.exists(rez[k]):
                os.remove(rez[k])
        r['stare'] = 'aprobat'
        reg = citeste_json(REGISTRU)
        reg[ident] = r
        scrie_json(REGISTRU, reg)
        jurnal(f'clip {ident}: {"automat" if automat else "aprobat"}, în coada de postare')

    # -------------------------------------------------------------- analiza și verificarea pe imagine prin API-ul Claude (Lucian, 4 dec. 2026)
    fire_api = {}

    def lucru_api(self):
        """Cu `analiza_prin: api`: cererile de analiză și momentele de verificat pe imagine pleacă la API (în fire, câte cel mult
        LUCRU_MAX odată), iar rezultatul ajunge în aceleași fișiere pe care le scria sarcina. Ce refuză API-ul rămâne sarcinii."""
        import clipper_api
        if not clipper_api.activ():
            return
        self.fire_api = {k: t for k, t in self.fire_api.items() if t.is_alive()}
        de_facut = []
        for f, folder, s in self.sesiuni():
            final = os.path.join(folder, 'cerere_analiza.md')
            if s.get('etapa') == 'asteapta_analiza' and os.path.exists(final) and not os.path.exists(os.path.join(folder, 'analiza.json')):
                de_facut.append((clipper_api.analizeaza_cererea, final, os.path.join(folder, 'analiza.json')))
            live = os.path.join(folder, 'cerere_live.md')
            if os.path.exists(live) and not os.path.exists(final) and not os.path.exists(os.path.join(folder, 'analiza_live.json')):
                de_facut.append((clipper_api.analizeaza_cererea, live, os.path.join(folder, 'analiza_live.json')))
        for cale in sorted(glob.glob(os.path.join(VIZUAL, '*.json'))):
            v = citeste_json(cale)
            if 'ok' not in v and not v.get('expirat_la') and not v.get('api_esuat'):
                de_facut.append((clipper_api.verifica_imaginea, cale))
        for lucru in de_facut:
            cheie = lucru[1]
            if len(self.fire_api) >= clipper_api.LUCRU_MAX:
                break
            if cheie in self.fire_api or (lucru[0] is clipper_api.analizeaza_cererea and not clipper_api.de_luat(cheie)):
                continue
            self.fire_api[cheie] = threading.Thread(target=lucru[0], args=lucru[1:], daemon=True)
            self.fire_api[cheie].start()

    # -------------------------------------------------------------- postarea prin Zernio, direct de pe Mini (Lucian, 4 dec. 2026)
    ultima_zernio = 0
    zernio_conturi = (0, None)

    def postari_zernio(self, acum=None):
        """Cu `postare_prin: zernio` în config, Mini-ul programează singur în Zernio clipurile din coadă, la ora lor din top,
        și verifică după oră dacă au apărut pe TikTok. Postarea nu mai depinde de sarcina Claude și de creditele ei.
        Dacă Zernio nu răspunde sau contul nu e conectat acolo, postează sarcina, ca înainte (panoul i le dă din nou)."""
        acum = acum or time.time()
        if cfg().get('postare_prin') != 'zernio' or acum - self.ultima_zernio < 30:
            return
        self.ultima_zernio = acum
        try:
            self._postari_zernio(acum)
        except RuntimeError as e:
            self.stare_zernio(False, str(e))

    def cont_zernio(self, nume, acum):
        la, lista = self.zernio_conturi
        if lista is None or acum - la > 1800:             # lista conturilor: o dată la 30 de minute
            import postare
            lista = postare.conturi()
            self.zernio_conturi = (acum, lista)
        nume = str(nume or '').lstrip('@').lower()
        return next((c for c in lista if c.get('platform') == 'tiktok'
                     and str(c.get('username') or '').lstrip('@').lower() == nume), None)

    def conturi_impartite(self, acum):
        """Din `conturi_impartire` (config), cele conectate în Zernio: doar pe ele împarte topul clipurile (Lucian, 8 dec.).
        Lucian află pe Telegram când împărțirea pornește sau când un cont lipsește din Zernio."""
        vrea = [str(x).lstrip('@').lower() for x in cfg().get('conturi_impartire') or []]
        gata = [x for x in vrea if self.cont_zernio(x, acum)]
        st = citeste_json(ZERNIO_STARE)
        if st.get('conectate') == gata:
            return
        scrie_json(ZERNIO_STARE, dict(st, conectate=gata))
        lipsa = [x for x in vrea if x not in gata]
        if len(gata) >= 2:
            trimite(f"✅ Clipurile se împart acum pe @{', @'.join(gata)}: până la 15 pe zi pe fiecare cont. "
                    'Mioara și episoadele rămân pe contul lor.', sunet=False)
        elif lipsa:
            trimite(f"📌 @{', @'.join(lipsa)} nu e conectat în Zernio: până îl conectezi, clipurile pleacă doar pe contul lor obișnuit.",
                    sunet=False)

    def stare_zernio(self, ok, motiv):
        st = citeste_json(ZERNIO_STARE)
        if st.get('ok') == ok and st.get('motiv') == motiv:
            return
        scrie_json(ZERNIO_STARE, dict(st, ok=ok, motiv=motiv, la=time.time()))
        if ok:
            trimite('✅ Clipurile se postează acum de pe Mac mini, prin Zernio, la ora lor: nu mai depind de Claude.', sunet=False)
        elif st.get('ok') is not False:
            trimite(f'⚠️ Postarea prin Zernio nu merge: {motiv}. Până se rezolvă, postează sarcina Claude, ca înainte.')

    def _postari_zernio(self, acum):
        import postare
        from clipper_panou import pauza_postari, planifica_postarile
        conturi = sorted({p.get('cont_postare') for p in creatori() if p.get('activ', True) and p.get('cont_postare')})
        lipsa = [c for c in conturi if not self.cont_zernio(c, acum)]
        self.stare_zernio(not lipsa, f"@{', @'.join(lipsa)} nu e conectat în Zernio" if lipsa else '')
        if lipsa:
            return
        self.conturi_impartite(acum)
        # 1. după ora lor: au apărut pe TikTok?
        for cale in sorted(glob.glob(os.path.join(PUBLICARE, '*', 'info.json'))):
            i = citeste_json(cale)
            if i.get('prin') != 'zernio':
                continue
            if i.get('stare') == 'se_posteaza' and acum - i.get('se_posteaza_la', acum) > 1800:
                i.update(stare='eroare', eroare='postarea s-a întrerupt la încărcare; verifică în Zernio dacă a plecat')
                scrie_json(cale, i)
            if i.get('stare') != 'programat' or acum < (i.get('programat_pentru') or 0) + 120:
                continue
            cod, r = postare.cere('GET', f"/posts/{i['postId']}")
            if cod != 200:
                continue
            st, gres = postare.stare_post(r, cod)
            if st == 'published':
                plat = ((r.get('post') or {}).get('platforms') or [{}])[0]
                i.update(stare='postat', postat_la=i['programat_pentru'],
                         link=plat.get('platformPostUrl') or plat.get('postUrl') or i.get('link'))
                scrie_json(cale, i)
            elif st in ('failed', 'cancelled') or gres:
                i.update(stare='eroare', eroare=gres or st)
                scrie_json(cale, i)
        # 2. ce vine la rând (cel mult unul pe tură: încărcarea ține banda pe loc câteva secunde)
        for folder in sorted(planifica_postarile(acum),
                             key=lambda f: citeste_json(os.path.join(f, 'info.json')).get('publica_la') or 0):
            cale = os.path.join(folder, 'info.json')
            i = citeste_json(cale)
            if i.get('stare') != 'aprobat':
                continue
            if not creator_al(ident=i.get('creator')).get('acord'):
                i.update(stare='eroare', eroare='lipsește acordul creatorului')
                scrie_json(cale, i)
                continue
            cont = self.cont_zernio(i.get('cont'), acum)
            if not cont:
                i.update(stare='eroare', eroare=f"@{i.get('cont')} nu e conectat în Zernio")
                scrie_json(cale, i)
                continue
            t = ora_postarii(cale, i, acum, pauza_postari())
            i.update(stare='se_posteaza', se_posteaza_la=acum, prin='zernio')
            scrie_json(cale, i)
            try:
                pid = postare.programeaza(i['fisier'], time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(t)) if t > acum + 120 else None,
                                          'Europe/Bucharest', i.get('text') or '', 'tiktok', cont['accountId'])
            except RuntimeError as e:
                if LIMITA_ZILNICA.search(str(e)):          # TikTok: prea multe postări în 24 de ore; clipul trece în coadă
                    i.update(stare='eroare', eroare=str(e))
                    i.pop('se_posteaza_la', None)
                    scrie_json(cale, i)
                    return
                n = i.get('incercari_zernio', 0) + 1
                i.update(stare='aprobat' if n < 3 else 'eroare', incercari_zernio=n, ultima_eroare=str(e))
                if n >= 3:
                    i['eroare'] = str(e)
                i.pop('se_posteaza_la', None)
                scrie_json(cale, i)
                return
            i.update(stare='programat', programat_pentru=round(t), publica_la=round(t), postId=pid)
            i.pop('se_posteaza_la', None)
            scrie_json(cale, i)
            return

    # -------------------------------------------------------------- rezultatul postărilor (scris de sarcina Claude sau de Zernio)
    def publicari(self):
        if not os.path.isdir(PUBLICARE):
            return
        reg = citeste_json(REGISTRU)
        amanate, iesite = {}, []
        for ident in os.listdir(PUBLICARE):
            dosar = os.path.join(PUBLICARE, ident)
            info = citeste_json(os.path.join(dosar, 'info.json'))
            if not info:
                continue
            nume = (f"Ep. {info['episod']} " if info.get('episod') else '') + \
                (f"partea {info['parte'][0]}/{info['parte'][1]} " if info.get('parte') else '') + f"„{info.get('titlu')}”"
            if info.get('stare') == 'postat' and not info.get('anuntat'):
                info['anuntat'] = time.time()
                scrie_json(os.path.join(dosar, 'info.json'), info)
                if ident in reg:
                    reg[ident]['stare'] = 'postat'
                trimite(f"✅ Postat pe TikTok @{info.get('cont')}: {nume}" + (f"\n{info['link']}" if info.get('link') else ''))
                eveniment(f'✅ postat {nume}')
                if os.path.exists(os.path.join(dosar, 'clip.mp4')):   # e pe TikTok: fișierul nu mai trebuie
                    os.remove(os.path.join(dosar, 'clip.mp4'))
                try:                                          # pentru învățarea săptămânală: ce s-a postat, ce fel, cât de lung
                    with open(os.path.join(ACASA, 'postari.jsonl'), 'a', encoding='utf-8') as fp:
                        fp.write(json.dumps({k: info.get(k) for k in ('postat_la', 'postId', 'link', 'creator', 'tip', 'test', 'titlu',
                                                                       'durata', 'episod', 'parte')}, ensure_ascii=False) + '\n')
                except OSError:
                    pass
            elif info.get('stare') == 'programat' and not info.get('anuntat_programat'):
                info['anuntat_programat'] = time.time()
                scrie_json(os.path.join(dosar, 'info.json'), info)
                if ident in reg:
                    reg[ident]['stare'] = 'programat'
                cand = time.strftime('%H:%M', time.localtime(info.get('programat_pentru') or time.time()))
                if (info.get('programat_pentru') or 0) <= time.time() + 120:   # se publică acum (urcarea durează câteva minute)
                    trimite(f"⏳ {nume} se publică acum pe TikTok @{info.get('cont')}. Îți scriu când apare.", sunet=False)
                    eveniment(f'⏳ se publică {nume}')
                else:
                    trimite(f"🕒 {nume} e programat pe TikTok @{info.get('cont')} la {cand}. Îți scriu când apare.", sunet=False)
                    eveniment(f'🕒 programat {nume} la {cand}')
            elif info.get('stare') == 'eroare' and LIMITA_ZILNICA.search(str(info.get('eroare') or '')):
                # TikTok nu mai primește azi postări prin aplicații pe cont: clipul nu e pierdut, se întoarce în coadă
                for k in ('publica_la', 'postId', 'revision', 'programat_pentru', 'eroare', 'anuntat', 'anuntat_programat'):
                    info.pop(k, None)
                for k in ('prin', 'incercari_zernio', 'ultima_eroare', 'se_posteaza_la'):
                    info.pop(k, None)
                # aprobat de acum: ia un loc liber azi doar dacă limita îl lasă, altfel intră în topul de mâine (nu expiră)
                info.update(stare='aprobat', amanat_la=time.time(), aprobat_la=time.time())
                scrie_json(os.path.join(dosar, 'info.json'), info)
                amanate.setdefault(info.get('cont'), []).append(nume)
            elif info.get('stare') == 'eroare' and not info.get('anuntat'):
                info['anuntat'] = time.time()
                scrie_json(os.path.join(dosar, 'info.json'), info)
                trimite(f"⚠️ N-am putut posta {nume}: {info.get('eroare', 'motiv necunoscut')}", sunet=True)
                eveniment(f'⚠️ n-a mers postarea {nume}')
            elif info.get('stare') == 'expirat':         # n-a intrat în topul zilei (clipper_panou)
                if ident in reg:
                    reg[ident]['stare'] = 'expirat'
                self.elibereaza_numar(info.get('episod'), info.get('creator'))
                shutil.rmtree(dosar, ignore_errors=True)
                iesite.append(nume)
                jurnal(f'clip {ident}: scos din coadă ({info.get("motiv_expirat", "expirat")})')
            elif info.get('stare') == 'anulat':          # „Nu-l posta” din Telegram (îl scrie sistem.py)
                if ident in reg:
                    reg[ident]['stare'] = 'anulat'
                self.elibereaza_numar(info.get('episod'), info.get('creator'))
                shutil.rmtree(dosar, ignore_errors=True)
                jurnal(f'clip {ident}: anulat din Telegram')
                eveniment(f'🚫 anulat {nume}')
            elif info.get('stare') == 'postat' and time.time() - info.get('anuntat', time.time()) > 2 * 86400:
                shutil.rmtree(dosar, ignore_errors=True)      # postat de 2 zile: fișierul nu mai trebuie
        if iesite:
            from clipper_panou import max_pe_zi
            trimite(f"🗂 Topul zilei: au rămas doar cele mai bune {max_pe_zi()} clipuri. {len(iesite)} "
                    f"{'n-a intrat și a fost scos' if len(iesite) == 1 else 'n-au intrat și au fost scoase'} din coadă: "
                    + ', '.join(iesite[:5]) + (' …' if len(iesite) > 5 else ''), sunet=False)
            eveniment(f'🗂 topul zilei: {len(iesite)} clipuri scoase din coadă')
        for cont, nume_lista in amanate.items():
            trimite(f"⏳ TikTok nu mai primește acum postări prin aplicații pe @{cont} (limita lor e 15 în 24 de ore). "
                    f"{len(nume_lista)} {'clip se întoarce' if len(nume_lista) == 1 else 'clipuri se întorc'} în coadă (un loc liber azi, altfel topul de mâine): "
                    + ', '.join(nume_lista[:5]) + (' …' if len(nume_lista) > 5 else ''), sunet=False)
            eveniment(f'⏳ limita zilnică TikTok: {len(nume_lista)} clipuri trec pe mâine')
        scrie_json(REGISTRU, reg)

    def clipuri_pierdute(self):
        """Un clip care așteaptă decizia, dar al cărui fișier nu mai există: mesajul lui iese de pe Telegram."""
        reg = citeste_json(REGISTRU)
        pierdute = []
        for ident, r in reg.items():
            if r.get('stare') != 'trimis':
                continue
            rez = citeste_json(os.path.join(r.get('folder', ''), 'clipuri.json')).get(r.get('cid'), {})
            if not os.path.isdir(r.get('folder', '')) or not rez.get('fisier') or not os.path.exists(rez['fisier']):
                r['stare'] = 'pierdut'
                retrage_mesaj(r.get('mesaj_id'), 'Nu mai e valabil')
                pierdute.append(ident)
        if pierdute:
            scrie_json(REGISTRU, reg)
            jurnal(f'clipuri fără fișier, scoase de pe Telegram: {pierdute}')

    # -------------------------------------------------------------- întrebări pentru Lucian, cu variante (butoane pe Telegram)
    def intrebari(self):
        """intrebari/<id>.json {intrebare, variante: [...], stare: noua}: pleacă pe Telegram cu un buton pe variantă;
        răspunsul îl scrie sistem.py (stare: raspunsa). Unele întrebări au efect direct aici (de ex. postarea automată)."""
        dosar = os.path.join(DATE, 'intrebari')
        if not os.path.isdir(dosar):
            return
        for nume in sorted(os.listdir(dosar)):
            if not nume.endswith('.json'):
                continue
            cale, ident = os.path.join(dosar, nume), nume[:-5]
            q = citeste_json(cale)
            if q.get('stare') == 'noua':
                butoane = [[(v[:60], f'q:{ident}:{k}')] for k, v in enumerate(q.get('variante', []))]
                if trimite('❓ ' + q.get('intrebare', ''), butoane=butoane, sunet=True):
                    q['stare'] = 'trimisa'
                    scrie_json(cale, q)
            elif q.get('stare') == 'raspunsa' and not q.get('aplicat'):
                q['aplicat'] = time.time()
                scrie_json(cale, q)
                self.aplica_raspuns(ident, q)

    def aplica_raspuns(self, ident, q):
        if ident == 'postare_automata':                   # 0: hibrid · 1: tot automat · 2: tot cu aprobare
            mod = {0: 'hibrid', 1: True, 2: False}.get(q.get('raspuns_index'))
            cale = os.path.join(ACASA, 'config.json')
            c = citeste_json(cale)
            c['postare_automata'] = mod
            c['postare_automata_ceruta'] = f"{time.strftime('%Y-%m-%d %H:%M')} — Lucian a ales pe Telegram: {q.get('raspuns')}"
            scrie_json(cale, c)
            os.chmod(cale, 0o600)
            self.c = cfg()                                # cu valorile implicite, nu doar ce scrie în fișier
            trimite(f"👍 Am trecut pe: {q.get('raspuns')}. Se aplică de la următorul clip.", sunet=False)
            jurnal(f'postare automată: {mod}')

    # -------------------------------------------------------------- verificarea pe imagine (Lucian, 4 dec. 2026)
    def poarta_imagine(self, folder, clip, cid, r, ident, cr, eticheta):
        """Momentele în care creatorul nu e în cadru sau e plictiseală nu-i mai vin lui Lucian. Înainte să plece, sarcina
        Claude se uită la 4 cadre din clip și citește ce se spune (secțiunea 6 din clipper_sarcina.md).
        None: pleacă mai departe; 'vizual': așteaptă verdictul; 'respins': nu pleacă."""
        cale = os.path.join(VIZUAL, ident + '.json')
        v = citeste_json(cale)
        if not v:
            os.makedirs(VIZUAL, exist_ok=True)
            imagine = os.path.join(VIZUAL, ident + '.jpg')
            try:
                plansa_clip(r['fisier'], imagine, r.get('durata') or 30)
            except Exception as e:
                jurnal(f'{ident}: planșa pentru verificarea pe imagine n-a ieșit ({e}); clipul pleacă neverificat')
                return None
            scrie_json(cale, {'id': ident, 'plansa': imagine, 'creator': cr.get('nume'), 'titlu': clip.get('titlu'),
                              'tip': clip.get('tip'), 'scor_analiza': clip.get('scor'), 'durata': r.get('durata'),
                              'text': text_clip(folder, clip), 'cerut_la': time.time()})
            reg = citeste_json(REGISTRU)
            reg[ident] = {'folder': folder, 'cid': cid, 'stare': 'de_vazut', 'trimis_la': time.time(), 'creator': cr.get('id'),
                          'parte': r.get('parte'), 'tip': clip.get('tip') or clip['fel']}
            scrie_json(REGISTRU, reg)
            eveniment(f'👁 {eticheta}: la verificarea pe imagine')
            return 'vizual'
        if v.get('ok') is False:
            reg = citeste_json(REGISTRU)
            reg[ident] = dict(reg.get(ident) or {'folder': folder, 'cid': cid, 'trimis_la': time.time(), 'creator': cr.get('id')},
                              stare='respins_imagine', motiv=v.get('motiv'))
            scrie_json(REGISTRU, reg)
            jurnal(f'{ident}: oprit la verificarea pe imagine: {v.get("motiv")}')
            eveniment(f'🙈 nu-ți trimit {eticheta}: {str(v.get("motiv") or "")[:60]}')
            return 'respins'
        if v.get('ok') is None and time.time() - v.get('cerut_la', 0) < ASTEPTARE_VIZUAL:
            return 'vizual'
        if v.get('ok') is None:                           # a așteptat prea mult: pleacă neverificat, iar sarcina nu-l mai ia
            scrie_json(cale, dict(v, expirat_la=time.time()))
        return None

    def verificari_imagine(self):
        """Momentele cu verdictul primit (sau care l-au așteptat peste 3 ore) pleacă mai departe sau se opresc."""
        for ident, x in citeste_json(REGISTRU).items():
            if x.get('stare') != 'de_vazut':
                continue
            v = citeste_json(os.path.join(VIZUAL, ident + '.json'))
            if v.get('ok') is None and time.time() - v.get('cerut_la', 0) < ASTEPTARE_VIZUAL:
                continue
            r = citeste_json(os.path.join(x['folder'], 'clipuri.json')).get(x['cid']) or {}
            if not r.get('clip'):
                reg = citeste_json(REGISTRU)
                reg[ident]['stare'] = 'pierdut'
                scrie_json(REGISTRU, reg)
                jurnal(f'{ident}: nu mai găsesc clipul după verificarea pe imagine')
                continue
            erori = []
            self.livreaza(x['folder'], citeste_json(os.path.join(x['folder'], 'sesiune.json')), r['clip'], x['cid'], r, [], erori)
            for e in erori:
                trimite(f'⚠️ Un clip n-a ieșit: {e}', sunet=True)

    def postez_singur(self, cr, clip):
        """Cu postarea automată „hibrid”: pleacă singure doar momentele sigure (fără avertisment, scor ≥ 8, nu de test,
        de la un creator cu acord); apelurile, testele și clipurile cu ceva de verificat așteaptă butonul tău."""
        mod = self.c.get('postare_automata')
        if not mod or clip.get('avertisment') or not cr.get('acord') or clip.get('prioritar'):   # prioritar: le aprobă Lucian
            return False
        if mod == 'hibrid':
            return clip.get('fel') == 'moment' and (clip.get('scor') or 0) >= 8 and not clip.get('test')
        return True

    # -------------------------------------------------------------- îmbunătățirile propuse de evaluarea zilnică
    def propuneri(self):
        """Propunerile scrise de sarcina Claude în propuneri/<id>.json: cele noi pleacă pe Telegram cu „Fă-o / Nu”;
        rezultatul implementării (făcut / n-a mers) se anunță o dată."""
        dosar = os.path.join(DATE, 'propuneri')
        if not os.path.isdir(dosar):
            return
        for nume in sorted(os.listdir(dosar)):
            if not nume.endswith('.json'):
                continue
            cale = os.path.join(dosar, nume)
            p = citeste_json(cale)
            ident = nume[:-5]
            if p.get('stare') == 'noua':
                text = (f"💡 Propunere de îmbunătățire: {p.get('titlu', '?')}\n\nDe ce: {p.get('de_ce', '')}\n"
                        f"Ce schimb: {p.get('ce_schimb', '')}\nRisc: {p.get('risc', 'mic')}\n\n"
                        "Dacă zici „Fă-o”, Claude o implementează la rularea următoare și o publică doar dacă trec toate testele.")
                if trimite(text, butoane=[[('✅ Fă-o', f'prop:d:{ident}'), ('✖️ Nu', f'prop:n:{ident}')]]):
                    p['stare'] = 'trimisa'
                    scrie_json(cale, p)
            elif p.get('stare') in ('facuta', 'esuata') and not p.get('anuntata'):
                p['anuntata'] = time.time()
                scrie_json(cale, p)
                trimite(('✅ Am făcut îmbunătățirea: ' if p['stare'] == 'facuta' else '⚠️ N-am putut face îmbunătățirea: ')
                        + f"{p.get('titlu', '?')}" + (f"\n{p.get('rezultat')}" if p.get('rezultat') else ''), sunet=False)

    # -------------------------------------------------------------- curățenie
    def curata(self):
        """Înregistrarea brută (și transcrierea, chatul) pleacă după ce toate clipurile au decizie, oricum după
        `pastrare_zile`. Clipurile fără decizie mai stau până la 7 zile, apoi expiră."""
        acum = time.time()
        reg = citeste_json(REGISTRU)
        for f, folder, s in list(self.sesiuni()):
            if s.get('etapa') in ETAPE_LIVE or folder in [r['folder'] for r in self.inreg.values()]:
                continue
            if any(g and g['folder'] == folder for g in (self.benzi or {}).values()):
                continue
            if self.stare_live(folder).get('de_taiat'):
                continue
            varsta = acum - s.get('creat', acum)
            if s.get('etapa') == 'gata' and self.asteapta_decizii(folder):   # plasă de siguranță: nu ștergem clipuri nedecise
                self.seteaza(folder, etapa='trimis')
                jurnal(f'{f}: marcată „gata”, dar are clipuri care așteaptă decizia; o păstrez')
            elif s.get('etapa') == 'gata':
                jurnal(f'{f}: toate clipurile au decizie; șterg înregistrarea')
                shutil.rmtree(folder, ignore_errors=True)
            elif varsta > self.c['pastrare_zile'] * 86400 and s.get('etapa') != 'trimis' and not self.asteapta_decizii(folder):
                jurnal(f'{f}: a depășit {self.c["pastrare_zile"]} zile fără clipuri trimise; o șterg')
                shutil.rmtree(folder, ignore_errors=True)
            elif varsta > self.c['pastrare_zile'] * 86400 and not s.get('brut_sters'):
                for x in ('brut.mp4', 'chat.jsonl', 'transcriere.json', 'cerere_analiza.md', 'analiza.json'):
                    if os.path.exists(os.path.join(folder, x)):
                        os.remove(os.path.join(folder, x))
                self.seteaza(folder, brut_sters=acum)
                jurnal(f'{f}: {self.c["pastrare_zile"]} zile: am șters înregistrarea brută; clipurile mai așteaptă decizia')
            elif varsta > PASTRARE_CLIPURI_ZILE * 86400:
                for r in reg.values():
                    if r.get('folder') == folder and r.get('stare') == 'trimis':
                        r['stare'] = 'expirat'
                        retrage_mesaj(r.get('mesaj_id'), 'Expirat (7 zile)')
                scrie_json(REGISTRU, reg)
                jurnal(f'{f}: 7 zile fără decizie; șterg clipurile rămase')
                shutil.rmtree(folder, ignore_errors=True)
        for nume in (os.listdir(VIZUAL) if os.path.isdir(VIZUAL) else []):   # verificările pe imagine: 3 zile
            if acum - os.path.getmtime(os.path.join(VIZUAL, nume)) > 3 * 86400:
                os.remove(os.path.join(VIZUAL, nume))
        # registrul nu ține nimic mai vechi de 30 de zile
        vechi = [k for k, r in reg.items() if acum - r.get('trimis_la', acum) > 30 * 86400 and r.get('stare') in STARI_FINALE]
        for k in vechi:
            del reg[k]
        if vechi:
            scrie_json(REGISTRU, reg)
