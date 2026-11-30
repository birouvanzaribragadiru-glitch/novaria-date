#!/usr/bin/env python3
# Clipperul TikTok — banda de după live (feliile 2–5), parte din supraveghetor (clipper.py).
# Etapele unei sesiuni (sesiune.json -> etapa):
#   inregistrat -> transcriere -> asteapta_analiza -> analizat -> taiere -> trimis -> gata
#   • transcrierea și tăierea rulează pe rând (una singură odată), cu prioritate mică
#   • analiza o face sarcina programată Claude „Clipper TikTok” (o dată pe oră): scrie analiza.json lângă cerere
#   • clipurile vin pe Telegram cu Postează / Aruncă; decizia o primește sistem.py și o lasă în decizii/<id>.json
#   • aprobat -> de_publicat/<id>/ (clip.mp4 + info.json); sarcina Claude îl postează prin vidIQ și scrie rezultatul
# Fără bază de date cu oamenii: registrul ține doar folderul și clipul, iar transcrierile pleacă odată cu înregistrarea.
import os, re, shutil, subprocess, time

from clipper_analiza import plan, pregateste
from clipper_comun import (ACASA, DATE, DECIZII, LIVE, PYTHON, citeste_json, jos_prioritate, jurnal, ore_minute,
                           scrie_json, trimite, trimite_video)

AICI = os.path.dirname(os.path.abspath(__file__))
REGISTRU = os.path.join(DATE, 'clipuri.json')           # id -> {folder, cid, stare, nr}
PUBLICARE = os.path.join(DATE, 'de_publicat')
EPISOADE = os.path.join(ACASA, 'episoade.json')         # doar contorul: {"urmatorul": N}
ASTEPTARE_ANALIZA = 3 * 3600
INTERVAL_LIVE = 120                                     # cât de des se uită după o bucată nouă de 10 minute, în timpul live-ului
PASTRARE_CLIPURI_ZILE = 7
STARI_FINALE = ('aprobat', 'aruncat', 'postat', 'expirat', 'eroare_publicare')


def text_postare(clip, nr):
    tags = ' '.join(h if h.startswith('#') else '#' + h for h in clip.get('hashtaguri', []) if h.strip('#'))
    prefix = f'Ep. {nr} · ' if nr else ''
    return f"{prefix}{clip.get('titlu', '')}\n\n{clip.get('descriere', '')}\n\n{tags}".strip()


def id_clip(folder, cid):
    return re.sub(r'\D', '', os.path.basename(folder))[:12] + '-' + cid


class Banda:
    greu = None                                           # lucrul greu în curs: {'proc', 'fel', 'folder', ...}
    ultima_live = {}                                      # folder -> ultima rulare a transcrierii live

    # -------------------------------------------------------------- ajutoare
    def sesiuni(self):
        for f in sorted(os.listdir(LIVE)):
            folder = os.path.join(LIVE, f)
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

    def porneste_greu(self, fel, args, folder, **extra):
        env = dict(os.environ, PATH=os.path.join(ACASA, 'bin') + ':/usr/bin:/bin:/usr/sbin:/sbin', PYTHONUNBUFFERED='1',
                   HF_HOME=os.path.join(ACASA, 'modele'), HF_HUB_DISABLE_TELEMETRY='1')
        jur = open(os.path.join(folder, fel + '.log'), 'a')
        p = subprocess.Popen(jos_prioritate() + [PYTHON] + args, stdout=jur, stderr=subprocess.STDOUT, env=env, cwd=folder)
        self.greu = dict(proc=p, fel=fel, folder=folder, de_la=time.time(), **extra)
        jurnal(f'{os.path.basename(folder)}: pornesc {fel}')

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
        reg = citeste_json(REGISTRU)
        for r in reg.values():
            if r.get('stare') == 'rerandare_in_curs':
                r['stare'] = 'rerandare'
        scrie_json(REGISTRU, reg)

    # -------------------------------------------------------------- pasul principal, la fiecare tură
    def banda(self):
        if self.greu and self.greu['proc'].poll() is not None:
            g, self.greu = self.greu, None
            try:
                self.dupa_lucru(g)
            except Exception as e:
                jurnal(f'după {g["fel"]} a dat eroare: {type(e).__name__}: {e}')
        self.decizii()
        self.publicari()
        for f, folder, s in self.sesiuni():
            e = s.get('etapa')
            if e == 'asteapta_analiza':
                if os.path.exists(os.path.join(folder, 'analiza.json')):
                    p, probleme = plan(folder)
                    if probleme:
                        jurnal(f'{f}: analiza are probleme: {probleme}')
                    self.seteaza(folder, etapa='analizat' if p['clipuri'] else 'gata', analizat_la=time.time())
                    if not p['clipuri']:
                        trimite(f'ℹ️ Live-ul @{s.get("cont")} din {f[:10]}: analiza n-a găsit niciun apel de tăiat.')
                elif time.time() - s.get('cerere_la', time.time()) > ASTEPTARE_ANALIZA and not s.get('alerta_analiza'):
                    self.seteaza(folder, alerta_analiza=time.time())
                    trimite(f'⏳ Live-ul @{s.get("cont")} e transcris de peste 3 ore, dar analiza n-a venit. '
                            'E deschisă aplicația Claude pe Mac mini? Sarcina „Clipper TikTok” rulează o dată pe oră.', sunet=True)
        if self.greu:
            return
        reg = citeste_json(REGISTRU)
        for cid, r in reg.items():                        # întâi renumerotările (clipul aprobat așteaptă după ele)
            if r.get('stare') == 'rerandare' and os.path.exists(os.path.join(r['folder'], 'brut.mp4')):
                r['stare'] = 'rerandare_in_curs'
                scrie_json(REGISTRU, reg)
                self.porneste_greu('rerandare', [os.path.join(AICI, 'clipper_taie.py'), r['folder'], r['cid'], str(r['nr'])],
                                   r['folder'], id=cid)
                return
        for f, folder, s in self.sesiuni():
            if s.get('etapa') == 'inregistrat':
                self.seteaza(folder, etapa='transcriere')
                self.porneste_greu('transcriere', [os.path.join(AICI, 'clipper_transcrie.py'), folder], folder)
                return
        for f, folder, s in self.sesiuni():                # în timpul live-ului: bucățile de 10 minute deja înregistrate
            if s.get('etapa') in ('inregistrare', 'pauza') and time.time() - self.ultima_live.get(folder, 0) > INTERVAL_LIVE:
                self.ultima_live[folder] = time.time()
                self.porneste_greu('transcriere_live', [os.path.join(AICI, 'clipper_transcrie.py'), '--live', folder], folder)
                return
        for f, folder, s in self.sesiuni():
            if s.get('etapa') == 'analizat':
                self.seteaza(folder, etapa='taiere')
                self.porneste_greu('taiere', [os.path.join(AICI, 'clipper_taie.py'), folder, '--de-la', str(self.urmatorul_provizoriu())],
                                   folder)
                return

    def urmatorul_provizoriu(self):
        """Numărul pe care îl va primi primul episod nou dacă tot ce așteaptă acum decizia va fi aprobat."""
        urm = citeste_json(EPISOADE).get('urmatorul', 1)
        return urm + sum(1 for r in citeste_json(REGISTRU).values() if r.get('stare') == 'trimis' and r.get('cid', '').startswith('apel'))

    # -------------------------------------------------------------- după transcriere / tăiere / renumerotare
    def dupa_lucru(self, g):
        folder, cod = g['folder'], g['proc'].returncode
        f = os.path.basename(folder)
        s = citeste_json(os.path.join(folder, 'sesiune.json'))
        if g['fel'] == 'transcriere_live':
            if cod != 0:
                jurnal(f'{f}: transcrierea live a dat eroare: {self.ultima_linie(folder, "transcriere_live")}')
            return
        if g['fel'] == 'transcriere':
            tr = citeste_json(os.path.join(folder, 'transcriere.json'))
            if cod != 0 or not tr.get('segmente'):
                self.seteaza(folder, etapa='eroare', eroare='transcrierea a eșuat')
                trimite(f'⚠️ Transcrierea live-ului @{s.get("cont")} ({f}) a eșuat: {self.ultima_linie(folder, "transcriere")}', sunet=True)
                return
            pregateste(folder)
            self.seteaza(folder, etapa='asteapta_analiza', cerere_la=time.time())
            jurnal(f'{f}: transcris ({ore_minute(tr.get("din_live", 0))} deja din timpul live-ului, restul în '
                   f'{ore_minute(time.time() - g["de_la"])}); cererea de analiză e gata')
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

    def trimite_clipurile(self, folder, s, cod):
        f = os.path.basename(folder)
        rez = citeste_json(os.path.join(folder, 'clipuri.json'))
        planul = citeste_json(os.path.join(folder, 'plan_taiere.json')).get('clipuri', [])
        reg = citeste_json(REGISTRU)
        trimise, sarite, erori = 0, [], []
        zi = f[8:10] + '.' + f[5:7]
        for clip in planul:
            cid = f"{clip['fel']}{clip['nr']:02d}"
            r = rez.get(cid) or {}
            eticheta = f"apelul {clip['nr']} ({clip.get('prenume') or '?'})" if clip['fel'] == 'apel' else f"momentul {clip['nr']}"
            if r.get('sarit'):
                sarite.append(f'{eticheta}: {r["sarit"]}')
                continue
            if not r.get('fisier') or r.get('eroare'):
                erori.append(f'{eticheta}: {str(r.get("eroare") or "n-a ieșit nimic")[-160:]}')
                continue
            ident = id_clip(folder, cid)
            nr = r.get('nr_episod')
            cap = (f"🎬 Ep. {nr} · " if clip['fel'] == 'apel' else '⚡ Moment · ') + (clip.get('titlu') or '')
            detalii = f"⏱ {int(r['durata'] // 60)}:{int(r['durata'] % 60):02d} · {eticheta} · live @{s.get('cont')} din {zi}"
            if r.get('bipuri'):
                detalii += f" · 🔇 {r['bipuri']} {'bip' if r['bipuri'] == 1 else 'bipuri'}"
            if r['durata'] > 600:
                detalii += '\n⚠️ Are peste 10 minute: TikTok poate refuza postarea prin aplicație.'
            text = f"{cap}\n{detalii}\n\nDescriere pe TikTok:\n{text_postare(clip, nr if clip['fel'] == 'apel' else None)}"
            m = trimite_video(r['telegram'], text, butoane=[[('✅ Postează', f'clip:p:{ident}'), ('🗑 Aruncă', f'clip:a:{ident}')]])
            if m:
                trimise += 1
                reg[ident] = {'folder': folder, 'cid': cid, 'stare': 'trimis', 'nr': nr, 'trimis_la': time.time(),
                              'mesaj_id': m.get('message_id')}
                scrie_json(REGISTRU, reg)
            else:
                erori.append(f'{eticheta}: Telegram n-a primit clipul')
        rezumat = [f"📦 Live-ul @{s.get('cont')} din {zi} ({ore_minute(s.get('durata'))}): {trimise} clipuri trimise pentru aprobare."]
        if sarite:
            rezumat += ['', '⏭ Sărite (protecția datelor):'] + ['• ' + x for x in sarite]
        if erori:
            rezumat += ['', '⚠️ Cu erori:'] + ['• ' + x for x in erori]
        trimite('\n'.join(rezumat), sunet=False)
        self.seteaza(folder, etapa='trimis' if trimise else 'gata', trimis_la=time.time())

    # -------------------------------------------------------------- deciziile din Telegram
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
                continue
            if r['cid'].startswith('apel'):
                urm = citeste_json(EPISOADE).get('urmatorul', 1)
                if r.get('nr') != urm and os.path.exists(os.path.join(r['folder'], 'brut.mp4')):
                    # numerotarea rămâne la rând chiar dacă ai aruncat ceva înainte: refac clipul cu numărul corect
                    scrie_json(EPISOADE, {'urmatorul': urm + 1})
                    r.update(stare='rerandare', nr=urm)
                    jurnal(f'clip {ident}: aprobat ca Ep. {urm}; îl refac cu numărul corect')
                    continue
                # numărul de pe imagine rămâne (înregistrarea brută nu mai e, deci nu se poate reface)
                r['nr'] = r.get('nr') or urm
                scrie_json(EPISOADE, {'urmatorul': max(urm, r['nr']) + 1})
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

    def muta_la_publicare(self, ident, r):
        rez = citeste_json(os.path.join(r['folder'], 'clipuri.json')).get(r['cid'], {})
        clip = rez.get('clip') or {}
        if not rez.get('fisier') or not os.path.exists(rez['fisier']):
            r['stare'] = 'eroare_publicare'
            trimite(f'⚠️ Nu mai găsesc fișierul clipului „{clip.get("titlu", ident)}”, deci nu-l pot posta.')
            return
        dosar = os.path.join(PUBLICARE, ident)
        os.makedirs(dosar, exist_ok=True)
        shutil.move(rez['fisier'], os.path.join(dosar, 'clip.mp4'))
        nr = r.get('nr') if r['cid'].startswith('apel') else None
        scrie_json(os.path.join(dosar, 'info.json'), {
            'id': ident, 'stare': 'aprobat', 'aprobat_la': time.time(), 'cont': self.c.get('cont_postare'),
            'titlu': clip.get('titlu'), 'episod': nr, 'text': text_postare(clip, nr),
            'secunda_coperta': rez.get('secunda_coperta', 1.0), 'durata': rez.get('durata'),
            'fisier': os.path.join(dosar, 'clip.mp4')})
        for k in ('telegram', 'coperta'):
            if rez.get(k) and os.path.exists(rez[k]):
                os.remove(rez[k])
        r['stare'] = 'aprobat'
        reg = citeste_json(REGISTRU)
        reg[ident] = r
        scrie_json(REGISTRU, reg)
        jurnal(f'clip {ident}: aprobat, în coada de postare')

    # -------------------------------------------------------------- rezultatul postărilor (scris de sarcina Claude)
    def publicari(self):
        if not os.path.isdir(PUBLICARE):
            return
        reg = citeste_json(REGISTRU)
        for ident in os.listdir(PUBLICARE):
            dosar = os.path.join(PUBLICARE, ident)
            info = citeste_json(os.path.join(dosar, 'info.json'))
            if not info:
                continue
            if info.get('stare') == 'postat' and not info.get('anuntat'):
                info['anuntat'] = time.time()
                scrie_json(os.path.join(dosar, 'info.json'), info)
                if ident in reg:
                    reg[ident]['stare'] = 'postat'
                trimite(f"✅ Postat pe TikTok @{info.get('cont')}: {info.get('titlu')}" + (f"\n{info['link']}" if info.get('link') else ''))
            elif info.get('stare') == 'eroare' and not info.get('anuntat'):
                info['anuntat'] = time.time()
                scrie_json(os.path.join(dosar, 'info.json'), info)
                trimite(f"⚠️ N-am putut posta „{info.get('titlu')}”: {info.get('eroare', 'motiv necunoscut')}", sunet=True)
            elif info.get('stare') == 'postat' and time.time() - info.get('anuntat', time.time()) > 2 * 86400:
                shutil.rmtree(dosar, ignore_errors=True)      # postat de 2 zile: fișierul nu mai trebuie
        scrie_json(REGISTRU, reg)

    # -------------------------------------------------------------- curățenie
    def curata(self):
        """Înregistrarea brută (și transcrierea, chatul) pleacă după ce toate clipurile au decizie, oricum după
        `pastrare_zile`. Clipurile fără decizie mai stau până la 7 zile, apoi expiră."""
        acum = time.time()
        reg = citeste_json(REGISTRU)
        for f, folder, s in list(self.sesiuni()):
            if s.get('etapa') in ('inregistrare', 'pauza') or folder in [r['folder'] for r in self.inreg.values()]:
                continue
            if self.greu and self.greu['folder'] == folder:
                continue
            varsta = acum - s.get('creat', acum)
            if s.get('etapa') == 'gata':
                jurnal(f'{f}: toate clipurile au decizie; șterg înregistrarea')
                shutil.rmtree(folder, ignore_errors=True)
            elif varsta > self.c['pastrare_zile'] * 86400 and s.get('etapa') != 'trimis':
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
                scrie_json(REGISTRU, reg)
                jurnal(f'{f}: 7 zile fără decizie; șterg clipurile rămase')
                shutil.rmtree(folder, ignore_errors=True)
        # registrul nu ține nimic mai vechi de 30 de zile
        vechi = [k for k, r in reg.items() if acum - r.get('trimis_la', acum) > 30 * 86400 and r.get('stare') in STARI_FINALE]
        for k in vechi:
            del reg[k]
        if vechi:
            scrie_json(REGISTRU, reg)
