# Teste pentru Clipperul TikTok: partea care nu are nevoie de ffmpeg, Whisper sau TikTok.
# Verifică ce contează pentru oameni: datele private ajung la bip (și ies din subtitrări), apelurile nesigure se sar,
# deciziile din Telegram duc clipul unde trebuie, episoadele rămân numerotate la rând.
# Rulare: python3 teste/test_clipper.py (Python 3.9+, doar biblioteca standard)
import glob, json, os, sys, tempfile, time

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AICI, '..'))
DATE, ACASA = tempfile.mkdtemp(), tempfile.mkdtemp()
os.environ.update(CLIPPER_DATE=DATE, CLIPPER_ACASA=ACASA, SISTEM_ACASA=tempfile.mkdtemp())

import clipper_analiza as an  # noqa: E402
import clipper_banda as banda  # noqa: E402
import clipper_comun as comun  # noqa: E402
import clipper_taie as taie  # noqa: E402

banda.durata = lambda c: 100.0 if os.path.getsize(c) else None    # fișierele de probă sunt „întregi” dacă nu-s goale
banda.verifica_fisier = lambda c: None                             # fișierele de probă nu sunt video adevărate
reusite = 0


def verifica(conditie, ce):
    global reusite
    if not conditie:
        print('PICAT:', ce)
        sys.exit(1)
    reusite += 1
    print('ok  ', ce)


def tr(*fraze):
    """O transcriere falsă: fiecare frază = (secunda, text); cuvintele durează 0.4 s."""
    seg = []
    for t, text in fraze:
        cuv = [{'w': w, 's': round(t + i * 0.4, 2), 'e': round(t + i * 0.4 + 0.35, 2), 'p': 0.9} for i, w in enumerate(text.split())]
        seg.append({'start': t, 'end': cuv[-1]['e'], 'text': text, 'cuvinte': cuv})
    return {'durata': 600, 'segmente': seg}


# 1. cuvintele: cratimele dezlipite de Whisper se lipesc la loc
l = an.cuvinte({'segmente': [{'cuvinte': [{'w': 'Spune', 's': 1, 'e': 1.3}, {'w': '-mi', 's': 1.3, 'e': 1.5}, {'w': 'ceva', 's': 1.6, 'e': 2}]}]})
verifica([c['w'] for c in l] == ['Spune-mi', 'ceva'] and l[0]['e'] == 1.5, '„Spune -mi” devine „Spune-mi”, cu timpul corect')

# 2. regăsirea datelor private în cuvinte (fără diacritice, cu greșeli mici de auz)
T = tr((100.0, 'mă cheamă Dorel Popescu și lucrez la Dacia Pitești'), (130.0, 'stau pe strada Mărășești numărul 12'))
L = an.cuvinte(T)
g = an.gaseste(L, 'Popescu', 101)
verifica(g and 101.2 <= g[0] <= 101.3 and g[1] <= 101.6, 'numele de familie e găsit exact, nu și prenumele')
g = an.gaseste(L, 'strada Marasesti numarul 12', 131)
verifica(g and g[0] == 130.8 and g[1] >= 132.35, 'adresa e găsită cap-coadă, chiar scrisă fără diacritice')
verifica(an.gaseste(L, 'Ionescu', 101) is None, 'un nume care nu apare în transcriere nu e „găsit” la întâmplare')

# 3. cifrele care arată a telefon se bipuiesc automat, chiar dacă analiza le-a scăpat
T2 = tr((200.0, 'numărul meu e zero șapte doi doi trei patru cinci șase'), (220.0, 'am 45 de ani'))
s = an.siruri_de_cifre(an.cuvinte(T2), 190, 240)
verifica(len(s) == 1 and s[0][0] == 201.2, 'un număr de telefon spus pe cifre → bipuit automat; „45 de ani” rămâne')
T3 = tr((300.0, 'am 2 .000, 2 .000 pe live'), (310.0, 'am dat 120.000 de dolari'), (320.0, 'trei sute patruzeci mii de puncte'))
verifica(an.siruri_de_cifre(an.cuvinte(T3), 290, 340) == [],
         'sumele („2.000”, „120.000 de dolari”, „… mii de puncte”) nu primesc bip ca un telefon (2 dec.: bipul acoperea „Am 2.000 pe live!”)')

# 4. planul: bipuri unde trebuie; apelul nesigur NU se sare, vine cu avertisment și decide Lucian
f = tempfile.mkdtemp()
comun.scrie_json(os.path.join(f, 'transcriere.json'), tr((10.0, 'alo bună sunt Mioara'), (14.0, 'mă cheamă Dorel Popescu'),
                                                         (40.0, 'vrei să fii soția mea'), (300.0, 'alo cine e'), (320.0, 'eu sunt Vasile de la primăria Brăila')))
comun.scrie_json(os.path.join(f, 'analiza.json'), {'apeluri': [
    {'start': 9, 'end': 60, 'prenume': 'Dorel', 'titlu': 'Dorel îi cere mâna 💍', 'hook': [40, 43],
     'date_personale': [{'fel': 'nume de familie', 'text': 'Popescu', 't': 14}], 'sigur': True},
    {'start': 299, 'end': 340, 'prenume': 'Vasile', 'titlu': 'Vasile',
     'date_personale': [{'fel': 'loc de munca', 'text': 'Spitalul Județean', 't': 320}], 'sigur': True},
    {'start': 400, 'end': 450, 'prenume': 'X', 'titlu': 'X', 'sigur': False, 'motiv_nesigur': 'pare minor'}],
    'momente': [{'start': 38, 'end': 55, 'titlu': 'Cererea 💍', 'date_personale': []}]})
p, probleme = an.plan(f)
c = {(x['fel'], x['nr']): x for x in p['clipuri']}
verifica(c[('apel', 1)]['bipuri'] and not c[('apel', 1)]['sari'], 'Dorel: numele de familie primește bip, apelul merge mai departe')
verifica(not c[('apel', 2)]['sari'] and 'nu găsesc' in c[('apel', 2)]['avertisment'], 'Vasile: locul de muncă nu se regăsește exact → clipul se face, cu avertisment')
verifica(not c[('apel', 3)]['sari'] and c[('apel', 3)]['avertisment'] == 'pare minor', 'apel marcat nesigur de analiză → se face, cu motivul ca avertisment')
verifica(c[('moment', 1)]['bipuri'] == [] or all(b[0] >= 38 for b in c[('moment', 1)]['bipuri']), 'momentul din apelul lui Dorel moștenește doar bipurile din intervalul lui')

# 4b. doar clipuri bune (Lucian, 1–2 dec.): sub scorul minim (8) nu se taie nimic; 8 sunt rezervele pentru top
T4B = comun.citeste_json(os.path.join(f, 'transcriere.json'))
cl_s, _ = an.planifica(comun.citeste_json(os.path.join(f, 'transcriere.json')), {'apeluri': [
    {'start': 9, 'end': 60, 'prenume': 'Dorel', 'titlu': 'A', 'scor': 7, 'sigur': True},
    {'start': 299, 'end': 340, 'prenume': 'Vasile', 'titlu': 'B', 'scor': 10, 'sigur': True},
    {'start': 400, 'end': 450, 'prenume': 'X', 'titlu': 'C', 'sigur': True}],
    'momente': [{'start': 38, 'end': 55, 'titlu': 'M8', 'scor': 8}, {'start': 300, 'end': 320, 'titlu': 'M9', 'scor': 9}]})
verifica(sorted(x['titlu'] for x in cl_s) == ['B', 'C', 'M8', 'M9'] and all(x.get('scor') in (None, 8, 9, 10) for x in cl_s),
         'sub scorul 8 nu se taie nimic; 8 rămân ca rezerve, iar scorul merge mai departe cu clipul (pentru topul zilei)')

# 5. subtitrările: cuvintele bipuite și cifrele nu apar scrise
ass = os.path.join(f, 's.ass')
L5 = an.cuvinte(comun.citeste_json(os.path.join(f, 'transcriere.json')))
taie.scrie_subtitrari(L5, [[9, 60]], c[('apel', 1)]['bipuri'], ass)
text = open(ass, encoding='utf-8').read()
verifica('Popescu' not in text and '[bip]' in text and 'Dorel' in text, 'în subtitrări numele de familie devine [bip], prenumele rămâne')

# 6. pauzele lungi se scurtează, dar zona dezvăluirii rămâne întreagă
L6 = an.cuvinte(tr((0.0, 'unu doi'), (10.0, 'trei patru'), (30.0, 'cinci')))
iv = taie.intervale_pastrate(L6, 0, 40)
verifica(len(iv) == 3 and sum(b - a for a, b in iv) < 6, 'pauzele moarte de 9–19 s dispar din clip')
iv = taie.intervale_pastrate(L6, 0, 40, protejat=[[8, 25]])
verifica(any(a <= 8 and b >= 25 for a, b in iv), 'în jurul dezvăluirii nu se taie nimic (reacția e vizuală)')
multe = [{'w': 'da', 's': k * 3.0, 'e': k * 3.0 + 0.4} for k in range(600)]          # un apel lung, cu 600 de pauze
iv_l = taie.intervale_pastrate(multe, 0, 1800)
verifica(len(iv_l) <= taie.MAX_BUCATI and iv_l[0][0] <= 0.1 and iv_l[-1][1] >= 1797,
         'un apel de 30 de minute cu sute de pauze rămâne sub limita de bucăți a lui ffmpeg, cap-coadă')

# 6b. transcrierea live + restul după live: timpii se potrivesc pe bucăți lipite, fără cuvinte dublate
import clipper_transcrie as ct  # noqa: E402
fs = tempfile.mkdtemp()
comun.scrie_json(os.path.join(fs, 'sesiune.json'), {'parti': [{'fisier': 'TK_a_1.mp4', 'durata': 1500.0}, {'fisier': 'TK_a_2.mp4', 'durata': 700.0}]})
def seg(t, w): return {'start': t, 'end': t + 0.5, 'text': w, 'cuvinte': [{'w': w, 's': t, 'e': t + 0.5, 'p': 1}]}
comun.scrie_json(os.path.join(fs, 'transcriere_live.json'), {'parti': {'TK_a_1': {'pana_la': 1200.0, 'segmente': [seg(10, 'unu'), seg(1190, 'doi')]},
                                                                       'TK_a_2': {'pana_la': 600.0, 'segmente': [seg(5, 'trei')]}}})
cerute = []
def fals(cale, de_la, pana_la, model):
    cerute.append((round(de_la), round(pana_la)))
    return [seg(de_la + 1, 'rest')], pana_la
ct.durata = lambda c: 2200.0
r = ct.transcrie_sesiune(fs, transcrie=fals)
verifica(cerute == [(1200, 1500), (2100, 2200)], 'după live se transcrie doar ce n-a apucat live-ul: restul fiecărei bucăți, la locul ei')
verifica([(s['start'], s['text']) for s in r['segmente']] == [(10, 'unu'), (1190, 'doi'), (1201, 'rest'), (1505, 'trei'), (2101, 'rest')]
         and r['din_live'] == 1800, 'transcrierea live se mută la timpul din înregistrarea finală (a doua bucată începe la 1500 s)')

# 6c. un apel prea lung pentru TikTok se împarte în părți egale, tăiate în pauze, fiecare sub limită
insule = [[k * 20.0, k * 20.0 + 15.0] for k in range(100)]                  # 100 de insule de câte 15 s = 25 min
pt = taie.imparte(insule, 590)
lung = [sum(b - a for a, b in x) for x in pt]
verifica(len(pt) == 3 and max(lung) <= 590 and min(lung) >= 400 and sum(lung) == 1500
         and all(x[-1][1] <= y[0][0] for x, y in zip(pt, pt[1:])), '25 de minute → 3 părți de ~8 min, fără să piardă sau să dubleze ceva')
verifica(taie.imparte(insule[:10], 590) == [insule[:10]], 'un apel care încape rămâne un singur clip')
verifica(max(sum(b - a for a, b in x) for x in taie.imparte([[0, 1300]], 590)) <= 590, 'o vorbire continuă mai lungă decât limita se taie la limită')

# 7. textul postării și identificatorul butoanelor
verifica(banda.text_postare({'titlu': 'Dorel îi cere mâna 💍', 'descriere': 'Ce a urmat…', 'hashtaguri': ['mioara', '#farsa']}, 12)
         == 'Ep. 12 · Dorel îi cere mâna 💍\n\nCe a urmat…\n\n#mioara #farsa', 'textul TikTok: numărul episodului, titlul, descrierea, hashtagurile')
tm = banda.text_postare({'titlu': 'Dorel îi cere mâna 💍', 'descriere': 'Farsă la telefon.', 'hashtaguri': ['#mioara', '#farsa']}, 3, 'Mioara Show')
verifica(tm == 'Ep. 3 · Dorel îi cere mâna 💍\n\nMioara Show 📞 Farsă la telefon.\n\n#mioara #mioarashow #farsa',
         'numele seriei apare mereu în descriere și ca hashtag (#mioarashow), fără să se dubleze')
verifica('Mioara Show 📞 Mioara' not in banda.text_postare({'titlu': 'x', 'descriere': 'În Mioara Show, Dorel...', 'hashtaguri': ['#mioarashow']}, 1, 'Mioara Show')
         and banda.text_postare({'titlu': 'x', 'descriere': 'În Mioara Show', 'hashtaguri': ['#mioarashow']}, 1, 'Mioara Show').count('#mioarashow') == 1,
         'dacă descrierea are deja „Mioara Show” și hashtagul, nu se mai adaugă')
i = banda.id_clip('/x/live/2026-11-30_21-04_contul_creatorului', 'apel03')
verifica(i == '202611302104-apel03' and len(f'clip:p:{i}') <= 64, 'id-ul clipului încape în butonul Telegram (≤ 64 de octeți)')

verifica(banda.text_postare({'titlu': 'Florin', 'descriere': 'd', 'hashtaguri': []}, 2, None, [2, 3]).startswith('Ep. 2 · partea 2/3 · Florin'),
         'textul unei părți: „Ep. 2 · partea 2/3 · …”')
verifica([k for k, _ in banda.parti_rezultat({'apel03': {'parti': ['apel03p1', 'apel03p2']}, 'apel03p1': {}, 'apel03p2': {}}, 'apel03')] == ['apel03p1', 'apel03p2'],
         'un apel împărțit se trimite parte cu parte')

# 8. deciziile: Aruncă șterge, Postează pune în coadă; episoadele rămân la rând
mesaje = []
banda.trimite = lambda t, **k: mesaje.append(t)
for d in (comun.LIVE, comun.DECIZII):
    os.makedirs(d, exist_ok=True)
fol = os.path.join(comun.LIVE, '2026-11-30_21-04_x')
os.makedirs(os.path.join(fol, 'clipuri'))
comun.scrie_json(os.path.join(fol, 'sesiune.json'), {'etapa': 'trimis', 'creat': time.time()})
open(os.path.join(fol, 'brut.mp4'), 'wb').write(b'x')                    # înregistrarea brută încă există
rez = {}
for cid, nr in (('apel01', 1), ('apel02', 2), ('moment01', None)):
    cale = os.path.join(fol, 'clipuri', cid + '.mp4')
    open(cale, 'wb').write(b'x')
    rez[cid] = {'fisier': cale, 'nr_episod': nr, 'durata': 100, 'clip': {'fel': cid[:-2], 'titlu': cid, 'hashtaguri': ['#mioara']}}
comun.scrie_json(os.path.join(fol, 'clipuri.json'), rez)
comun.scrie_json(banda.REGISTRU, {banda.id_clip(fol, c): {'folder': fol, 'cid': c, 'stare': 'trimis', 'nr': rez[c]['nr_episod'], 'trimis_la': time.time()}
                                  for c in rez})


class B(banda.Banda):
    c = {'cont_postare': 'mioarashowfp', 'pastrare_zile': 3}
    inreg = {}


b = B()
I1, I2, IM = (banda.id_clip(fol, x) for x in ('apel01', 'apel02', 'moment01'))
comun.scrie_json(os.path.join(comun.DECIZII, I1 + '.json'), {'decizie': 'arunca'})
comun.scrie_json(os.path.join(comun.DECIZII, I2 + '.json'), {'decizie': 'posteaza'})
b.decizii()
reg = comun.citeste_json(banda.REGISTRU)
verifica(reg[I1]['stare'] == 'aruncat' and not os.path.exists(rez['apel01']['fisier']), 'Aruncă → clipul se șterge')
verifica(reg[I2]['stare'] == 'rerandare' and reg[I2]['nr'] == 1, 'ep. 1 aruncat, ep. 2 aprobat → devine Ep. 1 și se refac numărul pe imagine')
verifica(comun.citeste_json(banda.EPISOADE)['urmatorul'] == 2, 'contorul de episoade crește doar la aprobare')
# fără înregistrarea brută (ștearsă după 3 zile) numărul de pe imagine rămâne, iar contorul sare după el
fol2 = os.path.join(comun.LIVE, '2026-11-29_22-00_y'); os.makedirs(os.path.join(fol2, 'clipuri'))
comun.scrie_json(os.path.join(fol2, 'sesiune.json'), {'etapa': 'trimis', 'creat': time.time()})
open(os.path.join(fol2, 'clipuri', 'apel01.mp4'), 'wb').write(b'x')
comun.scrie_json(os.path.join(fol2, 'clipuri.json'), {'apel01': {'fisier': os.path.join(fol2, 'clipuri', 'apel01.mp4'), 'nr_episod': 5,
                                                                  'clip': {'fel': 'apel', 'titlu': 'Ionel', 'hashtaguri': []}}})
I5 = banda.id_clip(fol2, 'apel01'); reg = comun.citeste_json(banda.REGISTRU)
reg[I5] = {'folder': fol2, 'cid': 'apel01', 'stare': 'trimis', 'nr': 5, 'trimis_la': time.time()}; comun.scrie_json(banda.REGISTRU, reg)
comun.scrie_json(os.path.join(comun.DECIZII, I5 + '.json'), {'decizie': 'posteaza'}); b.decizii()
verifica(comun.citeste_json(os.path.join(banda.PUBLICARE, I5, 'info.json'))['text'].startswith('Ep. 5 ·')
         and comun.citeste_json(banda.EPISOADE)['urmatorul'] == 6, 'fără înregistrare brută: textul păstrează numărul de pe imagine, contorul trece după el')
# părțile unui episod păstrează numărul lui, oricare ar fi aprobată prima
for k in (1, 2):
    cale_p = os.path.join(fol, 'clipuri', f'apel09p{k}.mp4'); open(cale_p, 'wb').write(b'x')
rez_p = comun.citeste_json(os.path.join(fol, 'clipuri.json'))
for k in (1, 2):
    rez_p[f'apel09p{k}'] = {'fisier': os.path.join(fol, 'clipuri', f'apel09p{k}.mp4'), 'nr_episod': 2, 'parte': [k, 2], 'clip': {'fel': 'apel', 'titlu': 'Florin', 'hashtaguri': []}}
comun.scrie_json(os.path.join(fol, 'clipuri.json'), rez_p)
reg = comun.citeste_json(banda.REGISTRU)
for k in (1, 2):
    reg[banda.id_clip(fol, f'apel09p{k}')] = {'folder': fol, 'cid': f'apel09p{k}', 'stare': 'trimis', 'nr': 2, 'parte': [k, 2], 'trimis_la': time.time()}
comun.scrie_json(banda.REGISTRU, reg)
for k in (2, 1):
    comun.scrie_json(os.path.join(comun.DECIZII, banda.id_clip(fol, f'apel09p{k}') + '.json'), {'decizie': 'posteaza'})
b.decizii()
ip1, ip2 = (comun.citeste_json(os.path.join(banda.PUBLICARE, banda.id_clip(fol, f'apel09p{k}'), 'info.json')) for k in (1, 2))
verifica(ip1.get('text', '').startswith('Ep. 2 · partea 1/2') and ip2.get('text', '').startswith('Ep. 2 · partea 2/2') and ip2.get('stare') == 'aprobat',
         'părțile unui episod se aprobă oricum, fără renumerotare: Ep. 2 partea 1/2 și 2/2')
comun.scrie_json(os.path.join(comun.DECIZII, IM + '.json'), {'decizie': 'posteaza'})
b.decizii()
info = comun.citeste_json(os.path.join(banda.PUBLICARE, IM, 'info.json'))
verifica(info['stare'] == 'aprobat' and info['cont'] == 'mioarashowfp' and info['episod'] is None and os.path.exists(info['fisier']),
         'momentul aprobat intră în coada de postare, pe contul nou, fără număr de episod')
comun.scrie_json(os.path.join(comun.DECIZII, I1 + '.json'), {'decizie': 'posteaza'})
b.decizii()
verifica(comun.citeste_json(banda.REGISTRU)[I1]['stare'] == 'aruncat', 'un buton apăsat după decizie nu mai schimbă nimic')

# 8b. un fișier neterminat (gol aici) nu intră în coada de postare
fol3 = os.path.join(comun.LIVE, '2026-11-28_22-00_z'); os.makedirs(os.path.join(fol3, 'clipuri'))
open(os.path.join(fol3, 'clipuri', 'apel01.mp4'), 'wb').close()
comun.scrie_json(os.path.join(fol3, 'clipuri.json'), {'apel01': {'fisier': os.path.join(fol3, 'clipuri', 'apel01.mp4'), 'clip': {'fel': 'apel', 'titlu': 'Gol'}}})
r3 = {'folder': fol3, 'cid': 'apel01', 'nr': 9}
b.muta_la_publicare(banda.id_clip(fol3, 'apel01'), r3)
verifica(r3['stare'] == 'eroare_publicare' and not os.path.exists(os.path.join(banda.PUBLICARE, banda.id_clip(fol3, 'apel01'))),
         'un fișier video neterminat nu intră în coada de postare')

# 9. rezultatul postării ajunge pe Telegram o singură dată
info.update(stare='postat', link='https://www.tiktok.com/@mioarashowfp/video/9')
comun.scrie_json(os.path.join(banda.PUBLICARE, IM, 'info.json'), info)
b.publicari()
b.publicari()
verifica(len([m for m in mesaje if m.startswith('✅ Postat')]) == 1 and 'video/9' in mesaje[-1], 'postarea reușită se anunță o dată, cu linkul')

# 10. în timpul live-ului: bucățile pe secundele live-ului întreg, transcrierea live mutată la locul ei
fl = os.path.join(comun.LIVE, '2026-12-01_21-00_z'); os.makedirs(fl)
comun.scrie_json(os.path.join(fl, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'contul_creatorului', 'creat': time.time()})
for nume in ('TK_z_2026.12.01_21-00-00.mp4', 'TK_z_2026.12.01_21-30-00_flv.mp4'):     # o bucată încheiată + una care se scrie
    open(os.path.join(fl, nume), 'wb').write(b'x')
an.durata = lambda c: 1000.0
cr0 = an.parti_live(fl)
verifica([(p['stem'][-8:], p['decalaj'], p['in_curs']) for p in cr0] == [('21-00-00', 0.0, False), ('21-30-00', 1000.0, True)],
         'bucățile live: a doua începe la secunda 1000 din live, ultima e cea care încă se înregistrează')
fr = tr((20, 'Alo bună seara sunt Mioara'), (40, 'Mă numesc Gigel Popescu din Pitești'), (300, 'Pa pa'))['segmente']
fr2 = tr((10, 'Alo cine e'), (100, 'Sunt Viorel'), (350, 'gata vorbim'))['segmente']
comun.scrie_json(os.path.join(fl, 'transcriere_live.json'), {'parti': {'TK_z_2026.12.01_21-00-00': {'pana_la': 1000.0, 'segmente': fr},
                                                                       'TK_z_2026.12.01_21-30-00': {'pana_la': 600.0, 'segmente': fr2}}})
cr = an.cronologie_live(fl)
verifica(cr['transcris_pana_la'] == 1600.0 and [s['start'] for s in cr['segmente']] == [20, 40, 300, 1010, 1100, 1350]
         and cr['segmente'][3]['cuvinte'][0]['s'] == 1010.0, 'transcrierea live e pe secundele live-ului întreg (a doua bucată +1000 s)')
verifica(an.sursa_pentru(cr['parti'], 1005, 1400)['decalaj'] == 1000.0 and an.sursa_pentru(cr['parti'], 900, 1100) is None,
         'un apel se taie din bucata lui; unul care trece peste căderea live-ului nu se taie live')

# 11. cererea de analiză live: doar după destule minute noi, una singură în așteptare
cale = an.pregateste_live(fl)
cer = open(cale, encoding='utf-8').read()
L = comun.citeste_json(os.path.join(fl, 'live_stare.json'))
verifica('ÎN CURS' in cer and '1100.0 | Sunt Viorel' in cer and L['cerere']['pana_la'] == 1600.0 and L['cerere']['nr'] == 1,
         'cererea live are transcrierea până unde e transcris, cu secundele live-ului')
verifica(an.pregateste_live(fl) is None, 'cât așteptăm răspunsul lui Claude nu se face altă cerere')

# 12. analiza live: doar apelurile încheiate, bipuri, sursa = bucata; gata_pana_la avansează; numerotarea continuă
comun.scrie_json(os.path.join(fl, 'analiza_live.json'), {
    'apeluri': [{'start': 20, 'end': 310, 'prenume': 'Gigel', 'titlu': 'Gigel', 'hook': [300, 302], 'sigur': True,
                 'date_personale': [{'fel': 'nume de familie', 'text': 'Popescu', 't': 40}]},
                {'start': 1010, 'end': 1700, 'prenume': 'Viorel', 'titlu': 'Viorel'}],          # încă merge: nu intră
    'momente': [{'start': 290, 'end': 305, 'titlu': 'Tare', 'scor': 9}, {'start': 30, 'end': 45, 'titlu': 'Slab', 'scor': 5}],
    'gata_pana_la': 1005})
cale_plan, clipuri, _p = an.plan_live(fl)
L = comun.citeste_json(os.path.join(fl, 'live_stare.json'))
g = [c for c in clipuri if c['fel'] == 'apel']
verifica(len(g) == 1 and g[0]['prenume'] == 'Gigel' and g[0]['sursa'] == 'TK_z_2026.12.01_21-00-00' and g[0]['decalaj'] == 0.0
         and any(a <= 41.6 <= b for a, b in g[0]['bipuri']), 'apelul încheiat intră, cu bip pe numele de familie, tăiat din prima bucată')
verifica([c['titlu'] for c in clipuri if c['fel'] == 'moment'] == ['Tare'], 'în timpul live-ului doar momentele foarte tari (scor ≥ 8)')
verifica(L['gata_pana_la'] == 1005 and L['cerere'] is None and L['runde'] == 1 and len(L['apeluri']) == 1
         and not os.path.exists(os.path.join(fl, 'analiza_live.json')), 'analiza aplicată: următoarea cerere începe la 1005')
comun.scrie_json(os.path.join(fl, 'transcriere_live.json'), {'parti': {'TK_z_2026.12.01_21-00-00': {'pana_la': 1000.0, 'segmente': fr},
                 'TK_z_2026.12.01_21-30-00': {'pana_la': 900.0, 'segmente': fr2 + tr((700, 'pa Viorel'), (800, 'alo din nou'))['segmente']}}})
cer2 = open(an.pregateste_live(fl), encoding='utf-8').read()
verifica('20.0 | Alo bună seara' not in cer2 and '1100.0 | Sunt Viorel' in cer2 and 'Gigel (secundele 20–310)' in cer2,
         'a doua cerere începe după ultimul apel tăiat și spune ce s-a tăiat deja')
comun.scrie_json(os.path.join(fl, 'analiza_live.json'), {'apeluri': [{'start': 1010, 'end': 1705, 'prenume': 'Viorel', 'titlu': 'Viorel'}],
                                                         'gata_pana_la': 1760})
_c, cl2, _p = an.plan_live(fl)
verifica(cl2[0]['nr'] == 2 and cl2[0]['decalaj'] == 1000.0, 'al doilea apel din live e apel02, tăiat din a doua bucată')

# 13. după live: cererea finală are doar restul; apelurile deja tăiate nu se repetă
comun.scrie_json(os.path.join(fl, 'sesiune.json'), {'etapa': 'asteapta_analiza', 'cont': 'contul_creatorului', 'creat': time.time(),
                 'parti': [{'fisier': 'a.mp4'}, {'fisier': 'b.mp4'}]})
comun.scrie_json(os.path.join(fl, 'transcriere.json'), {'durata': 2000, 'segmente': cr['segmente'] + tr((1800, 'alo cine e'), (1900, 'sunt Marian'))['segmente']})
cf = open(an.pregateste(fl), encoding='utf-8').read()
verifica('1900.0 | sunt Marian' in cf and '1100.0 | Sunt Viorel' not in cf and 'NU le mai pune' in cf and 'cel mult 2' in cf,
         'cererea de după live începe unde s-a oprit analiza live și spune câte momente mai sunt')
comun.scrie_json(os.path.join(fl, 'analiza.json'), {'apeluri': [{'start': 1010, 'end': 1705, 'prenume': 'Viorel'},
                                                                {'start': 1800, 'end': 1950, 'prenume': 'Marian', 'titlu': 'Marian'}]})
pf, _pr = an.plan(fl)
verifica([(c['prenume'], c['nr']) for c in pf['clipuri']] == [('Marian', 3)], 'după live: Viorel (tăiat live) se sare, Marian devine apel03')

# 14. postarea automată: numărul se rezervă la tăiere, clipul intră direct în coadă, „Nu-l posta” îl scoate
pornite, video = [], []
banda.trimite_video = lambda cale, text, butoane=None, **k: video.append((text, butoane)) or {'message_id': 7}


class BA(banda.Banda):
    c = {'cont_postare': 'mioarashowfp', 'pastrare_zile': 3, 'postare_automata': True}
    inreg = {}

    def porneste_greu(self, fel, args, folder, text='', **extra):
        pornite.append((fel, args, text))


ba = BA()
comun.scrie_json(banda.EPISOADE, {'urmatorul': 10})
L = comun.citeste_json(os.path.join(fl, 'live_stare.json'))
comun.scrie_json(os.path.join(fl, 'live_stare.json'), dict(L, de_taiat=[{'plan': 'plan_live_1.json', 'cid': 'apel01'}]))
verifica(ba.taie_urmatorul_live(fl) and pornite[-1][1][-1] == '10' and comun.citeste_json(banda.EPISOADE)['urmatorul'] == 11
         and comun.citeste_json(os.path.join(fl, 'live_stare.json'))['in_lucru']['cid'] == 'apel01',
         'postare automată: clipul din live primește Ep. 10 pe loc, contorul trece la 11')
os.makedirs(os.path.join(fl, 'clipuri'), exist_ok=True)
for x in ('apel01.mp4', 'apel01_t.mp4'):
    open(os.path.join(fl, 'clipuri', x), 'wb').write(b'x')
gclip = next(c for c in comun.citeste_json(cale_plan)['clipuri'] if c['fel'] == 'apel')
comun.scrie_json(os.path.join(fl, 'clipuri.json'), {'apel01': {'fisier': os.path.join(fl, 'clipuri', 'apel01.mp4'), 'telegram': os.path.join(fl, 'clipuri', 'apel01_t.mp4'),
                                                               'durata': 200, 'bipuri': 1, 'nr_episod': 10, 'clip': gclip}})


class P:
    returncode = 0
    def poll(self): return 0


ba.benzi = {'video': {'proc': P(), 'fel': 'taiere_live', 'folder': fl, 'de_la': time.time(), 'cid': 'apel01', 'plan': 'plan_live_1.json', 'nr': 10}}
ba.banda()
IA = banda.id_clip(fl, 'apel01')
info = comun.citeste_json(os.path.join(banda.PUBLICARE, IA, 'info.json'))
verifica(info.get('stare') == 'aprobat' and 'automat' in info['aprobat_de'] and info['text'].startswith('Ep. 10 ·')
         and video[-1][1] == [[('🚫 Nu-l posta', 'clip:n:' + IA)]] and 'Se postează singur' in video[-1][0],
         'clipul tăiat intră direct în coada de postare; pe Telegram vine cu „Nu-l posta”')
verifica(comun.citeste_json(os.path.join(fl, 'live_stare.json'))['apeluri'][0].get('episod') == 10, 'live_stare ține minte episodul tăiat')
verifica('scor' in info and info['scor'] == gclip.get('scor'), 'scorul clipului ajunge în coada de postare (pentru topul zilei)')
info['stare'] = 'anulat'
comun.scrie_json(os.path.join(banda.PUBLICARE, IA, 'info.json'), info)
ba.publicari()
verifica(not os.path.exists(os.path.join(banda.PUBLICARE, IA)) and comun.citeste_json(banda.EPISOADE)['urmatorul'] == 10,
         '„Nu-l posta”: clipul iese din coadă, iar Ep. 10 se refolosește')
# TikTok refuză postarea pentru limita zilnică: clipul nu e pierdut, ci trece înapoi în coadă (cu o oră nouă, mâine)
lim = os.path.join(banda.PUBLICARE, 'lim1'); os.makedirs(lim, exist_ok=True)
comun.scrie_json(os.path.join(lim, 'info.json'), {'id': 'lim1', 'stare': 'eroare', 'cont': 'borduratv', 'titlu': 'X', 'publica_la': 1,
                                                  'postId': 'p1', 'eroare': 'TikTok: s-a atins limita zilnică de postări prin aplicații (spam_risk_too_many_posts)'})
mesaje.clear()
ba.publicari()
il = comun.citeste_json(os.path.join(lim, 'info.json'))
verifica(il.get('stare') == 'aprobat' and 'publica_la' not in il and 'postId' not in il and il.get('amanat_la')
         and len(mesaje) == 1 and 'mâine' in mesaje[0] and 'N-am putut posta' not in mesaje[0],
         'limita zilnică TikTok: clipul se întoarce în coadă pentru mâine, cu un singur mesaj, nu cu eroare')
__import__('shutil').rmtree(lim)
exp = os.path.join(banda.PUBLICARE, 'exp1'); os.makedirs(exp, exist_ok=True)
comun.scrie_json(os.path.join(exp, 'info.json'), {'id': 'exp1', 'stare': 'expirat', 'cont': 'borduratv', 'titlu': 'Y', 'scor': 9,
                                                  'motiv_expirat': 'n-a intrat în cele mai bune 15 ale zilei'})
mesaje.clear()
ba.publicari()
verifica(not os.path.exists(exp) and len(mesaje) == 1 and '15' in mesaje[0],
         'clipurile care n-au intrat în topul zilei ies din coadă, cu un singur mesaj')

# un clip tăiat în timpul live-ului care dă eroare nu se pierde: se mai încearcă o dată, după ce se termină live-ul
ses_fl = comun.citeste_json(os.path.join(fl, 'sesiune.json'))
comun.scrie_json(os.path.join(fl, 'sesiune.json'), dict(ses_fl, etapa='inregistrare'))
comun.scrie_json(os.path.join(fl, 'live_stare.json'), dict(comun.citeste_json(os.path.join(fl, 'live_stare.json')), de_taiat=[], in_lucru=None))
comun.scrie_json(os.path.join(fl, 'clipuri.json'), {'apel01': {'eroare': 'ffmpeg: Terminating thread with return code -22', 'clip': gclip}})
mesaje.clear(); pornite.clear()
ba.benzi = {'video': {'proc': P(), 'fel': 'taiere_live', 'folder': fl, 'de_la': time.time(), 'cid': 'apel01', 'plan': 'plan_live_1.json', 'nr': 10}}
ba.banda()
coada_fl = comun.citeste_json(os.path.join(fl, 'live_stare.json')).get('de_taiat', [])
verifica([x['cid'] for x in coada_fl] == ['apel01'] and coada_fl[0].get('dupa_live') and not any(p[0] == 'taiere_live' for p in pornite)
         and any('după ce se termină live-ul' in m for m in mesaje),
         'tăierea live dă eroare: clipul se pune deoparte și se reîncearcă după live (nu în timpul lui)')
comun.scrie_json(os.path.join(fl, 'sesiune.json'), dict(ses_fl, etapa='inregistrat'))
verifica(ba.taie_urmatorul_live(fl) and pornite[-1][0] == 'taiere_live' and pornite[-1][1][-2] == 'apel01',
         'după ce s-a terminat live-ul, clipul se taie din nou, din înregistrarea completă')
mesaje.clear()
ba.benzi = {'video': {'proc': P(), 'fel': 'taiere_live', 'folder': fl, 'de_la': time.time(), 'cid': 'apel01', 'plan': 'plan_live_1.json',
                      'nr': 10, 'reincercat': True}}
ba.banda()
verifica(not comun.citeste_json(os.path.join(fl, 'live_stare.json')).get('de_taiat') and any('n-a ieșit' in m for m in mesaje),
         'a doua oară nu se mai reîncearcă: vine mesajul că n-a ieșit')
comun.scrie_json(os.path.join(fl, 'sesiune.json'), ses_fl)

sar, err = [], []
ok = ba.livreaza(fl, {'cont': 'x'}, gclip, 'apel01', {'eroare': 'ffmpeg: [in#0/flv @ 0x1] Packet mismatch -45077 [Parsed_concat_26] Input link in0:v0'}, sar, err)
video.clear()
cw = dict(gclip, avertisment='pare minor')
cale_w = os.path.join(fl, 'clipuri', 'w.mp4'); open(cale_w, 'wb').write(b'x'); open(cale_w + '.t', 'wb').write(b'x')
comun.scrie_json(os.path.join(fl, 'clipuri.json'), {'apel05': {'fisier': cale_w, 'telegram': cale_w + '.t', 'durata': 60, 'nr_episod': 30, 'clip': cw}})
ba.livreaza(fl, {'cont': 'x'}, cw, 'apel05', comun.citeste_json(os.path.join(fl, 'clipuri.json'))['apel05'], [], [])
verifica('⚠️ De verificat' in video[-1][0] and video[-1][1][0][0][1].startswith('clip:p:')
         and not os.path.exists(os.path.join(banda.PUBLICARE, banda.id_clip(fl, 'apel05'))),
         'clipul cu avertisment vine cu „De verificat” și Postează / Aruncă, chiar cu postare automată: nu pleacă singur')
verifica(not ok and err and 'ffmpeg' not in err[0] and 'Parsed_concat' not in err[0] and 'nu s-a postat nimic' in err[0],
         'pe Telegram, o editare eșuată se explică pe înțeles, fără textul tehnic al lui ffmpeg')

# 14b. o postare programată de vidIQ (pacing) nu e „postată”: se anunță ca programată, iar după oră se verifică
IP = 'programat-test'; os.makedirs(os.path.join(banda.PUBLICARE, IP), exist_ok=True)
comun.scrie_json(os.path.join(banda.PUBLICARE, IP, 'info.json'), {'id': IP, 'stare': 'programat', 'episod': 7, 'titlu': 'Ionel',
                 'cont': 'mioarashowfp', 'programat_pentru': time.time() + 3600, 'postId': 'p1'})
mesaje.clear(); ba.publicari(); ba.publicari()
verifica(len([m for m in mesaje if m.startswith('🕒 Ep. 7')]) == 1 and not [m for m in mesaje if m.startswith('✅')],
         'programat → un singur mesaj „🕒 programat la …”, nu „✅ Postat”')

# 15. panoul /acum: înregistrarea, editarea cu procent, coada de postare, ce face Claude
import clipper_panou as panou  # noqa: E402
panou.DATE, panou.LIVE = DATE, comun.LIVE
comun.scrie_json(os.path.join(fl, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'contul_creatorului', 'creat': time.time()})
comun.scrie_json(comun.PROGRES.replace('.json', '_video.json'), {'fel': 'editare', 'text': 'Gigel', 'episod': 11, 'total': 100.0, 'la': time.time()})
open(comun.PROGRES_FFMPEG, 'w').write('out_time_us=10000000\nprogress=continue\nout_time_us=45000000\n')
open(os.path.join(fl, 'chat.jsonl'), 'w').write('{"w": 1, "tip": "com", "text": "hai"}\n{"w": 2, "tip": "cadou", "diamante": 99}\n')
comun.eveniment('✂️ gata Ep. 11')
t = panou.text_panou()
verifica('🔴 Înregistrez @contul_creatorului' in t and 'editez Ep. 11 „Gigel” · 45%' in t and '💎 99 diamante' in t and '✂️ gata Ep. 11' in t,
         'panoul /acum: live-ul înregistrat, editarea cu procent, chatul în cifre, ultimele întâmplări')
os.makedirs(os.path.join(banda.PUBLICARE, 'x1'), exist_ok=True)
comun.scrie_json(os.path.join(banda.PUBLICARE, 'x1', 'info.json'), {'stare': 'aprobat', 'episod': 12, 'titlu': 'Ionel',
                                                                             'publica_la': time.time() - 60})  # programat, i-a venit ora
import io, contextlib  # noqa: E402
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    panou.de_lucru()
verifica("DE_POSTAT ['" in buf.getvalue() and 'NIMIC' not in buf.getvalue() and comun.citeste_json(os.path.join(DATE, 'sarcina.json')).get('verificat'),
         'sarcina Claude vede ce e de postat, iar panoul știe când a verificat ultima dată')
ip = comun.citeste_json(os.path.join(banda.PUBLICARE, IP, 'info.json'))
verifica('🕒 Programate pe TikTok: Ep. 7' in panou.text_panou() and "DE_VERIFICAT []" in buf.getvalue(), 'panoul arată programarea; înainte de oră nu e nimic de verificat')
comun.scrie_json(os.path.join(banda.PUBLICARE, IP, 'info.json'), dict(ip, programat_pentru=time.time() - 600))
buf2 = io.StringIO()
with contextlib.redirect_stdout(buf2):
    panou.de_lucru()
verifica('DE_VERIFICAT []' in buf2.getvalue() and IP not in buf2.getvalue(),
         'după ora programată, sarcina Claude nu mai verifică programările (Lucian, 7 dec.: renunțăm, abonamentul nu mai plătește asta)')
for f, c in ((os.path.join(ACASA, 'invatare.json'), {'la': 0, 'postari': 0}), (os.path.join(ACASA, 'evaluari', 'z-test.json'), {})):
    os.makedirs(os.path.dirname(f), exist_ok=True); comun.scrie_json(f, c)
open(os.path.join(ACASA, 'postari.jsonl'), 'a', encoding='utf-8').write(''.join('{}\n' for _ in range(6)))
os.makedirs(os.path.join(DATE, 'propuneri'), exist_ok=True)
comun.scrie_json(os.path.join(DATE, 'propuneri', 'z-test.json'), {'stare': 'aprobata'})
buf2b = io.StringIO()
with contextlib.redirect_stdout(buf2b):
    panou.de_lucru()
verifica(all(f'{k} []' in buf2b.getvalue() for k in ('INVATARE', 'JURIU', 'EVALUARE', 'PROPUNERI_APROBATE')),
         'juriul, învățarea, evaluarea și propunerile nu mai ajung la sarcina Claude, nici când ar fi de făcut (Lucian, 7 dec.)')
for f in (os.path.join(ACASA, 'evaluari', 'z-test.json'), os.path.join(DATE, 'propuneri', 'z-test.json')):
    os.remove(f)
verifica('📤 De postat: 4 (Ep. 2 (1/2), Ep. 2 (2/2), Ep. 5, Ep. 12)' in panou.text_panou() and '🤖 Claude a verificat' in panou.text_panou(), 'panoul arată coada de postare și pe Claude')

# 16. mai mulți creatori: conturile tuturor se urmăresc, fiecare are seria lui de episoade și contul lui de postare
verifica(comun.creatori()[0]['id'] == 'mioara', 'configurație veche, fără „creatori” → un singur profil, „mioara”')
comun.scrie_json(os.path.join(ACASA, 'config.json'), {'creatori': [
    {'id': 'mioara', 'nume': 'Mioara', 'conturi': ['@Cont_A'], 'cont_postare': 'fan_a', 'tiktok': {'platformAccountId': 'A1'}},
    {'id': 'gelu', 'nume': 'Gelu', 'conturi': ['cont_b', 'cont_c'], 'cont_postare': 'fan_b', 'format': 'Gelu răspunde la provocări din chat.', 'acord': 'da'},
    {'id': 'vio', 'nume': 'Vio', 'conturi': ['cont_v'], 'cont_postare': 'fan_b', 'tip': 'momente', 'momente_max': 5}]})
verifica(comun.cfg()['conturi'] == ['cont_a', 'cont_b', 'cont_c', 'cont_v'] and comun.creator_al('cont_c')['id'] == 'gelu'
         and comun.creator_al('necunoscut')['id'] == 'mioara', 'se urmăresc conturile tuturor creatorilor; fiecare cont știe al cui e')
fg = os.path.join(comun.LIVE, '2026-12-02_20-00_cont_b'); os.makedirs(os.path.join(fg, 'clipuri'))
comun.scrie_json(os.path.join(fg, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'cont_b', 'creat': time.time()})
comun.scrie_json(banda.EPISOADE, {'urmatorul': 20})
verifica(ba.numar_episod(folder=fg) == 1 and ba.numar_episod(folder=fl) == 20 and ba.numar_episod(folder=fg) == 2
         and comun.citeste_json(banda.EPISOADE) == {'urmatorul': 21, 'pe_creator': {'gelu': 3}},
         'fiecare creator are numerotarea lui (Gelu Ep. 1, 2; Mioara continuă de la 20)')
cale_g = os.path.join(fg, 'clipuri', 'apel01.mp4'); open(cale_g, 'wb').write(b'x')
comun.scrie_json(os.path.join(fg, 'clipuri.json'), {'apel01': {'fisier': cale_g, 'nr_episod': 1, 'durata': 90, 'clip': {'fel': 'apel', 'titlu': 'Gelu', 'hashtaguri': []}}})
IG = banda.id_clip(fg, 'apel01')
ba.muta_la_publicare(IG, {'folder': fg, 'cid': 'apel01', 'nr': 1, 'creator': 'gelu'})
ig = comun.citeste_json(os.path.join(banda.PUBLICARE, IG, 'info.json'))
verifica(ig['creator'] == 'gelu' and ig['cont'] == 'fan_b', 'clipul lui Gelu merge pe contul de fan al lui Gelu, nu pe al Mioarei')
comun.scrie_json(os.path.join(fg, 'transcriere.json'), {'durata': 100, 'segmente': tr((5, 'salut chat'))['segmente']})
verifica('Creator: Gelu' in open(an.pregateste(fg), encoding='utf-8').read() and 'provocări din chat' in open(os.path.join(fg, 'cerere_analiza.md'), encoding='utf-8').read(),
         'cererea de analiză spune al cui e live-ul și ce format are')

# 17. creatorii cu momente: triaj local (doar ferestrele de interes ajung la Claude) și postare doar cu acordul lor
fv = os.path.join(comun.LIVE, '2026-12-03_21-00_cont_v'); os.makedirs(os.path.join(fv, 'clipuri'))
comun.scrie_json(os.path.join(fv, 'sesiune.json'), {'etapa': 'asteapta_analiza', 'cont': 'cont_v', 'creat': time.time(),
                                                    'parti': [{'fisier': 'a.mp4', 'start': 1000.0, 'durata': 1800.0}]})
fraze = [(t, 'vorbim liniștit despre vreme') for t in range(0, 1800, 20)]
fraze[30] = (600, 'nu e adevărat, minți, ești un mincinos')               # minutul 10: cuvinte-semnal
comun.scrie_json(os.path.join(fv, 'transcriere.json'), {'durata': 1800, 'segmente': tr(*fraze)['segmente']})
open(os.path.join(fv, 'chat.jsonl'), 'w').write(''.join(json.dumps({'w': 1000 + 1200 + k, 'tip': 'com', 'text': 'wow'}) + '\n' for k in range(40)))
cv = open(an.pregateste(fv), encoding='utf-8').read()
verifica('fereastra 1' in cv and '600.0 | nu e adevărat' in cv and not any(l.startswith('0.0 |') for l in cv.splitlines()) and 'cel mult 5' in cv
         and len([l for l in cv.splitlines() if ' | ' in l]) < 40,
         'creator cu momente: Claude primește doar ferestrele cu cuvinte-semnal și vârf în chat, nu tot live-ul (mai ieftin)')
cale_v = os.path.join(fv, 'clipuri', 'moment01.mp4'); open(cale_v, 'wb').write(b'x'); open(cale_v + '.t', 'wb').write(b'x')
comun.scrie_json(os.path.join(fv, 'clipuri.json'), {'moment01': {'fisier': cale_v, 'telegram': cale_v + '.t', 'durata': 30, 'clip': {'fel': 'moment', 'nr': 1, 'titlu': 'Vio minte'}}})
video.clear()
ba.c = dict(ba.c, postare_automata=False)
ba.livreaza(fv, {'cont': 'cont_v'}, {'fel': 'moment', 'nr': 1, 'titlu': 'Vio minte'}, 'moment01',
            comun.citeste_json(os.path.join(fv, 'clipuri.json'))['moment01'], [], [])
verifica('🔒' in video[-1][0] and [b_[1][:6] for b_ in video[-1][1][0]] == ['clip:a'],
         'fără acordul creatorului: clipul vine pe Telegram doar cu „Aruncă”, cu explicația')
rv = {'folder': fv, 'cid': 'moment01', 'creator': 'vio'}
ba.muta_la_publicare(banda.id_clip(fv, 'moment01'), rv)
verifica(rv['stare'] == 'eroare_publicare' and not os.path.exists(os.path.join(banda.PUBLICARE, banda.id_clip(fv, 'moment01'))),
         'și dacă ar ajunge cumva la coadă, fără acord nu se postează')

# 17a. cadourile singure nu fac o fereastră; un val de comentarii cu râs / ceartă face
fq = os.path.join(comun.LIVE, '2026-12-05_21-00_cont_v'); os.makedirs(fq)
comun.scrie_json(os.path.join(fq, 'sesiune.json'), {'cont': 'cont_v', 'parti': [{'fisier': 'a.mp4', 'start': 5000.0, 'durata': 1800.0}]})
ev = [{'w': 5000 + 300 + k, 'tip': 'cadou', 'diamante': 5000} for k in range(30)]                      # minutul 5: doar cadouri
ev += [{'w': 5000 + 900 + k, 'tip': 'com', 'text': 'hahaha 😂 ce mincinos'} for k in range(30)]       # minutul 15: râs și ceartă
open(os.path.join(fq, 'chat.jsonl'), 'w').write(''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in ev))
fe = an.ferestre_interes(fq, comun.citeste_json(os.path.join(fq, 'sesiune.json')), [], 0, 1800, max_ferestre=2)
verifica(any(a <= 930 <= b for a, b in fe) and not any(a <= 330 <= b for a, b in fe),
         'triajul alege valul de comentarii cu râs și ceartă, nu minutul cu cadouri mari')

# 17b. la creatorii cu momente, Whisper transcrie doar ferestrele fierbinți (după chat), nu tot live-ul
fw = os.path.join(comun.LIVE, '2026-12-04_21-00_cont_v'); os.makedirs(fw)
comun.scrie_json(os.path.join(fw, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'cont_v', 'creat': time.time()})
open(os.path.join(fw, 'TK_v_2026.12.04_21-00-00.mp4'), 'wb').write(b'x')
t0 = time.mktime(time.strptime('2026-12-04-21-00-00', '%Y-%m-%d-%H-%M-%S'))
open(os.path.join(fw, 'chat.jsonl'), 'w').write(''.join(json.dumps({'w': t0 + 600 + k % 50, 'tip': 'com', 'text': 'ce?!'}) + '\n' for k in range(60)))
an.durata = lambda c: 1200.0
cerute.clear()
def fals2(cale, de_la, pana_la, model=None, **k):
    cerute.append((round(de_la), round(pana_la)))
    return [seg(de_la + 1, 'ceva')], pana_la
ct.transcrie_interval = fals2
st = ct.transcrie_live(fw)
verifica(cerute and all(b - a <= 160 for a, b in cerute) and any(a <= 620 <= b for a, b in cerute) and sum(b - a for a, b in cerute) < 400
         and st['parti']['TK_v_2026.12.04_21-00-00']['pana_la'] == 1200.0,
         'creator cu momente: din 20 de minute se transcriu doar ferestrele cu vârf în chat (minutul 10), apoi live-ul e considerat parcurs')

# 18. o repornire a supraveghetorului (cod nou) nu oprește înregistrările: le preia din mers
import subprocess, signal  # noqa: E402
import clipper  # noqa: E402
dorm = subprocess.Popen(['/bin/sleep', '30'], start_new_session=True)
ad = clipper.Adoptat(dorm.pid)
verifica(ad.poll() is None and os.getpgid(dorm.pid) != os.getpgid(0), 'înregistrarea are sesiunea ei (launchd n-o oprește odată cu supraveghetorul) și e văzută vie')
ad.terminate(); dorm.wait()
verifica(ad.poll() == 0, 'când procesul preluat se termină, supraveghetorul vede asta')
cl = clipper.Clipper.__new__(clipper.Clipper)
cl.inreg, cl.benzi = {'x': {}}, {}
verifica(cl.liber_de_treaba(), 'cu înregistrări în curs, dar nimic greu în lucru, se poate reporni pentru cod nou')

# 18b. (24 dec.) verificarea live-urilor: câte un cont pe rând, la distanțe egale. Întrebate toate deodată, TikTok răspundea
# primelor ~7, iar cele de la coada listei picau la aproape fiecare tur, zile întregi, și live-urile lor se pierdeau.
def _cw(conturi):
    w = clipper.Clipper.__new__(clipper.Clipper)
    w.c = {'conturi': conturi, 'max_inregistrari': 20, 'interval_secunde': 300}
    w.inreg, w.esuat, w.conturi, w.stare, w.erori_din, w.camere = {}, {}, {}, {}, None, {}
    w.intrebate, w.pornite = [], []
    w.porneste_inregistrarea = w.pornite.append
    return w
_ceas, _timp = [1_800_000_000.0], clipper.time.time
def _ruleaza(w, secunde):
    """Trecerile benzii, una la 10 s, pe ceasul de test."""
    for _ in range(int(secunde // 10)):
        w.verifica_conturile(); _ceas[0] += 10
clipper.time.time = lambda: _ceas[0]
try:
    cw = _cw([f'c{i:02d}' for i in range(15)])
    cw.verifica_unul = lambda cont: (cw.intrebate.append((cont, _ceas[0])) or cont, cont == 'c14', None)
    _ruleaza(cw, 600)
    ore18 = [t for _, t in cw.intrebate]
    verifica(all(y - x >= 20 for x, y in zip(ore18, ore18[1:])) and [c for c, _ in cw.intrebate[:15]] == cw.c['conturi']
             and all(sum(1 for c, _ in cw.intrebate if c == x) == 2 for x in cw.c['conturi']),
             'conturile se verifică unul câte unul, la 20 s, în ordinea din config; în 5 minute trece pe la toate 15')
    verifica(cw.pornite == ['c14', 'c14'], 'live-ul ultimului cont din listă pornește înregistrarea ca al oricui')
    # un singur cont blocat (Val Biți) nu oprește și nu amână nimic la celelalte
    cw = _cw(['a', 'b', 'c', 'd', 'e', 'f'])
    WAF = 'UserLiveError: Your IP is blocked by TikTok WAF. Please change your IP address.'
    cw.verifica_unul = lambda cont: (cw.intrebate.append(cont) or cont, False, WAF if cont == 'a' else None)
    _ruleaza(cw, 1500)
    verifica(cw.pauza_waf == 0 and cw.pauza_pana == 0 and cw.intrebate.count('b') == 5 and cw.intrebate.count('a') == 5
             and cw.conturi['c']['eroare'] is None, 'un cont blocat nu oprește verificarea celorlalte și e reîncercat la turul lui')
    # tot IP-ul blocat: după 5 conturi la rând verificările stau, iar pauza se dublează cât ține blocarea
    cw = _cw([f'c{i}' for i in range(10)])
    cw.verifica_unul = lambda cont: (cw.intrebate.append(cont) or cont, False, WAF)
    _ruleaza(cw, 600)
    verifica(len(cw.intrebate) == 5 and cw.pauza_waf == 900 and cw.pauza_pana > _ceas[0],
             'dacă 5 conturi la rând sunt blocate, e blocat tot IP-ul: verificările stau 15 minute')
    _ceas[0] = cw.pauza_pana + 1; cw.verifica_conturile()
    verifica(len(cw.intrebate) == 6 and cw.pauza_waf == 1800, 'dacă blocarea continuă, pauza se dublează după o singură încercare')
    _ceas[0] = cw.pauza_pana + 1
    cw.verifica_unul = lambda cont: (cont, False, None)
    cw.verifica_conturile()
    verifica(cw.pauza_waf == 0, 'când TikTok răspunde din nou, verificările revin la ritmul normal')
finally:
    clipper.time.time = _timp

# 19. două benzi: transcrierea (audio) și editarea (video) pornesc în paralel; live-urile își iau rândul la transcriere
class BB(banda.Banda):
    c = {'cont_postare': 'x', 'pastrare_zile': 3}
    inreg = {}
    def __init__(self):
        self.pornite = []
        self.ultima_live = {}
    def porneste_greu(self, fel, args, folder, text='', **extra):
        self.pornite.append(fel)
        banda.Banda.porneste_greu.__wrapped__(self, fel, folder) if hasattr(banda.Banda.porneste_greu, '__wrapped__') else None
        self.benzi = dict(self.benzi or {}, **{self.BANDA[fel]: {'proc': type('P', (), {'poll': lambda s_: None})(), 'fel': fel, 'folder': folder, 'de_la': 0}})
bb = BB()
fa = os.path.join(comun.LIVE, '2026-12-06_20-00_cont_v'); os.makedirs(fa)
comun.scrie_json(os.path.join(fa, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'cont_v', 'creat': time.time()})
comun.scrie_json(os.path.join(fa, 'live_stare.json'), {'de_taiat': [{'plan': 'p.json', 'cid': 'moment01'}]})
comun.scrie_json(os.path.join(fa, 'p.json'), {'clipuri': [{'fel': 'moment', 'nr': 1, 'titlu': 'x'}]})
bb.banda()
verifica('taiere_live' in bb.pornite and 'transcriere_live' in bb.pornite and set(bb.benzi) == {'audio', 'video'},
         'transcrierea și editarea pornesc în paralel, pe benzi diferite')
# 19b. cod nou: nu mai pornește lucru greu nou, ca benzile să se golească și supraveghetorul să se repornească pe codul nou
bc = BB(); bc.fara_lucru_nou = True
bc.banda()
verifica(bc.pornite == [], 'cu cod nou așteptând, coada nu mai pornește lucru greu (altfel, cu live-uri multe, nu se repornește niciodată)')
bc.fara_lucru_nou = False
bc.banda()
verifica('transcriere_live' in bc.pornite, 'fără cod nou, coada merge normal')

# 20. locul pe disc: brutul pleacă imediat după tăiere la creatorii cu momente (nu și la Mioara); clipul postat pleacă imediat
fb = os.path.join(comun.LIVE, '2026-12-07_20-00_cont_v'); os.makedirs(fb)
comun.scrie_json(os.path.join(fb, 'sesiune.json'), {'etapa': 'trimis', 'cont': 'cont_v', 'creat': time.time()})
open(os.path.join(fb, 'brut.mp4'), 'wb').write(b'x' * 1000)
ba.sterge_brut_dupa_taiere(fb)
fm = os.path.join(comun.LIVE, '2026-12-07_20-00_cont_a'); os.makedirs(fm)
comun.scrie_json(os.path.join(fm, 'sesiune.json'), {'etapa': 'trimis', 'cont': 'cont_a', 'creat': time.time()})
open(os.path.join(fm, 'brut.mp4'), 'wb').write(b'x')
ba.sterge_brut_dupa_taiere(fm)
verifica(not os.path.exists(os.path.join(fb, 'brut.mp4')) and os.path.exists(os.path.join(fm, 'brut.mp4')),
         'după tăiere, brutul unui creator cu momente se șterge imediat; al Mioarei rămâne (episoadele se pot renumerota)')
dp = os.path.join(banda.PUBLICARE, 'postat-acum'); os.makedirs(dp)
open(os.path.join(dp, 'clip.mp4'), 'wb').write(b'x')
comun.scrie_json(os.path.join(dp, 'info.json'), {'id': 'postat-acum', 'stare': 'postat', 'titlu': 'x', 'cont': 'c'})
ba.publicari()
verifica(not os.path.exists(os.path.join(dp, 'clip.mp4')) and os.path.exists(os.path.join(dp, 'info.json')),
         'clipul confirmat pe TikTok își pierde fișierul imediat; rămâne doar fișa')

# 21. întrebări pe Telegram cu variante; răspunsul despre postare se aplică singur; „hibrid” postează singur doar ce e sigur
mesaje.clear(); trimise_b = []
banda.trimite = lambda t, butoane=None, **k: trimise_b.append((t, butoane)) or {'message_id': 1}
os.makedirs(os.path.join(DATE, 'intrebari'), exist_ok=True)
comun.scrie_json(os.path.join(DATE, 'intrebari', 'postare_automata.json'),
                 {'intrebare': 'Cum postăm?', 'variante': ['Hibrid', 'Totul automat', 'Aprobare'], 'stare': 'noua'})
ba.intrebari()
verifica(trimise_b and [b[0][1] for b in trimise_b[-1][1]] == ['q:postare_automata:0', 'q:postare_automata:1', 'q:postare_automata:2'],
         'o întrebare pleacă pe Telegram cu câte un buton pentru fiecare variantă')
q = comun.citeste_json(os.path.join(DATE, 'intrebari', 'postare_automata.json'))
comun.scrie_json(os.path.join(DATE, 'intrebari', 'postare_automata.json'), dict(q, stare='raspunsa', raspuns='Hibrid', raspuns_index=0))
ba.intrebari()
verifica(comun.cfg().get('postare_automata') == 'hibrid' and not ba.automat(), 'răspunsul „Hibrid” se aplică singur în config (episoadele rămân cu aprobare)')
crd = {'acord': 'da'}
verifica(ba.postez_singur(crd, {'fel': 'moment', 'scor': 9}) and not ba.postez_singur(crd, {'fel': 'moment', 'scor': 9, 'test': True})
         and not ba.postez_singur(crd, {'fel': 'apel', 'scor': 10}) and not ba.postez_singur(crd, {'fel': 'moment', 'scor': 9, 'avertisment': 'x'})
         and not ba.postez_singur({}, {'fel': 'moment', 'scor': 9}),
         'hibrid: pleacă singur doar momentul sigur (scor ≥ 8, fără avertisment, nu de test, cu acord); restul așteaptă butonul')
banda.trimite = lambda t, **k: mesaje.append(t)

# 22. evaluarea zilnică: numără deciziile pe creator și pe tip și reglează pragurile doar cu destule decizii, în limite
import clipper_evaluare as ev  # noqa: E402
reg = comun.citeste_json(banda.REGISTRU)
for k in range(6):
    reg[f'ev-{k}'] = {'folder': fv, 'cid': f'moment{k:02d}', 'stare': 'aruncat', 'creator': 'vio', 'tip': 'cearta', 'trimis_la': time.time() - 3600}
comun.scrie_json(banda.REGISTRU, reg)
pc, pt = ev.decizii(time.time(), 7)
cfg_cale = os.path.join(ACASA, 'config.json')
vio0 = next(p for p in comun.citeste_json(cfg_cale)['creatori'] if p['id'] == 'vio')
sch = ev.regleaza(cfg_cale, pc)
vio = next(p for p in comun.citeste_json(cfg_cale)['creatori'] if p['id'] == 'vio')
verifica(pc['vio']['aruncat'] == 6 and pt['cearta']['aruncat'] == 6 and vio['scor_minim'] == 8 and vio['momente_max'] == 4
         and any('Vio' in x for x in sch), 'ai aruncat 6 din 6 clipuri de la Vio → devine mai pretențios cu el (scor minim 7→8, momente 5→4)')
for _ in range(5):
    ev.regleaza(cfg_cale, pc)
vio = next(p for p in comun.citeste_json(cfg_cale)['creatori'] if p['id'] == 'vio')
verifica(vio['scor_minim'] == 9 and vio['momente_max'] == 2, 'reglajul nu iese din limite (scor minim cel mult 9, cel puțin 2 momente)')

# 22b. evaluarea păstrează cauza înregistrărilor picate și nu trunchiază erorile la 70 de caractere
acum_t = time.strftime('%Y-%m-%d %H:%M:%S')
open(comun.JURNAL, 'a', encoding='utf-8').write(
    acum_t + ' @cont_p: recorderul a picat imediat (cod 1; User is not live); reîncerc peste 30 min\n'
    + acum_t + ' eroare montaj ' + 'x' * 150 + '\n')
jz = ev.jurnal_zi(time.time())
verifica(jz['inregistrari_picate'] >= 1 and any('cod 1; User is not live' in m for m in jz['motive_picate'])
         and any(len(k) > 100 for k, _n in jz['erori']), 'evaluarea păstrează cauza înregistrării picate și erorile întregi (nu doar 70 de caractere)')

# 23. verificarea prin decodare prinde un fișier stricat (aici: text în loc de video)
stricat = os.path.join(DATE, 'stricat.mp4'); open(stricat, 'wb').write(b'nu e video' * 100)
verifica(comun.verifica_fisier(stricat) is not None, 'un fișier video stricat e prins înainte să plece la postare')

# 24. o sesiune cu clipuri care încă așteaptă decizia nu se șterge, chiar dacă analiza de după live n-a mai găsit nimic
retrase = []
banda.retrage_mesaj = lambda mid, motiv='': retrase.append(mid) or True
fg2 = os.path.join(comun.LIVE, '2026-12-08_20-00_cont_v'); os.makedirs(os.path.join(fg2, 'clipuri'))
comun.scrie_json(os.path.join(fg2, 'sesiune.json'), {'etapa': 'gata', 'cont': 'cont_v', 'creat': time.time()})
cp = os.path.join(fg2, 'clipuri', 'moment01.mp4'); open(cp, 'wb').write(b'x')
comun.scrie_json(os.path.join(fg2, 'clipuri.json'), {'moment01': {'fisier': cp}})
reg = comun.citeste_json(banda.REGISTRU); reg['astept-1'] = {'folder': fg2, 'cid': 'moment01', 'stare': 'trimis', 'mesaj_id': 501}
comun.scrie_json(banda.REGISTRU, reg)
ba.curata()
verifica(os.path.isdir(fg2) and comun.citeste_json(os.path.join(fg2, 'sesiune.json'))['etapa'] == 'trimis',
         'o sesiune „gata” cu un clip care încă așteaptă butonul tău NU se șterge (rămâne „trimis”)')
# 25. un clip care așteaptă, dar al cărui fișier a dispărut, își pierde mesajul de pe Telegram și nu mai poate fi aprobat
os.remove(cp)
ba.clipuri_pierdute()
verifica(comun.citeste_json(banda.REGISTRU)['astept-1']['stare'] == 'pierdut' and 501 in retrase,
         'clipul fără fișier e scos de pe Telegram și nu se mai poate posta')
# 26. viteză maximă: munca grea nu mai e închisă pe nucleele eficiente (taskpolicy -b), doar puțin sub prioritatea normală
arg = comun.jos_prioritate()
verifica('taskpolicy' not in ' '.join(arg) and arg[:2] == ['/usr/bin/nice', '-n'] and 0 < int(arg[2]) <= 5,
         'transcrierea și montajul pornesc pe toate nucleele, cu Colectorul înainte doar când se întâlnesc (nice ≤ 5)')
verifica((sys.platform == 'darwin' or comun.scoate_din_fundal(os.getpid()) is False) and 'nice' in comun.stare_prioritate(),
         'scoaterea frânei de fundal nu strică nimic în afara macOS, iar jurnalul arată prioritatea')

# 27. creatori în pauză („activ”: false): nu se mai verifică live-urile lor, dar clipurile lor deja în lucru rămân ale lor
cale_cfg = os.path.join(comun.ACASA, 'config.json')
comun.scrie_json(cale_cfg, {'creatori': [
    {'id': 'mioara', 'nume': 'Mioara', 'conturi': ['mio1', 'mio2'], 'tip': 'apeluri'},
    {'id': 'activ', 'nume': 'Activ', 'conturi': ['contactiv'], 'tip': 'momente'},
    {'id': 'pauza', 'nume': 'Pauză', 'conturi': ['contpauza'], 'tip': 'momente', 'activ': False}]})
cp_ = comun.cfg()
verifica(cp_['conturi'] == ['mio1', 'mio2', 'contactiv'], 'creatorul pus pe pauză nu mai e verificat (mai puține cereri către TikTok)')
verifica(comun.creator_al(cont='contpauza')['id'] == 'pauza',
         'un clip deja înregistrat de la creatorul pus pe pauză rămâne la seria lui (nu ajunge la Mioara)')
os.remove(cale_cfg)

# 28. postarea (Lucian, 1 dec.): 15 locuri pe zi la orele care prind (seara mai ales); topul zilei se face la 07:00
import shutil as _sh  # noqa: E402
def la(z, h, m=0):
    return time.mktime((2026, 12, z, h, m, 0, 0, 0, -1))
def in_coada(ident, aprobat_la, episod=None, parte=None, scor=None):
    d = os.path.join(comun.DATE, 'de_publicat', ident); os.makedirs(d, exist_ok=True)
    comun.scrie_json(os.path.join(d, 'info.json'), {'id': ident, 'stare': 'aprobat', 'aprobat_la': aprobat_la, 'creator': 'x',
                                                    'episod': episod, 'parte': parte, 'scor': scor})
    return d
def info(d):
    return comun.citeste_json(os.path.join(d, 'info.json'))
def ora_hm(t):
    return time.strftime('%H:%M', time.localtime(t))
LOCURI = panou.SLOTURI
verifica(len(LOCURI) == 15 and sum(1 for x in LOCURI if x >= '18:00') >= 8 and LOCURI[0] >= '19:00',
         'programul zilei: 15 locuri, cele mai multe seara, cel mai bun loc între 19 și 22')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True)
bun, mediu, slab = in_coada('bun', la(2, 1), scor=10), in_coada('mediu', la(2, 2), scor=9), in_coada('slab', la(2, 3))
verifica(panou.planifica_postarile(la(2, 2, 30)) == [], 'noaptea (02:30) nu se programează nimic')
panou.planifica_postarile(la(2, 7, 5))
verifica(ora_hm(info(bun)['publica_la']) == LOCURI[0] and ora_hm(info(mediu)['publica_la']) == LOCURI[1]
         and ora_hm(info(slab)['publica_la']) == LOCURI[2],
         'la 07:00 cel mai bun clip ia cel mai bun loc al zilei, al doilea pe al doilea, și tot așa')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
e13, e12 = in_coada('ep13', la(2, 1), episod=13, scor=10), in_coada('ep12', la(2, 2), episod=12, scor=9)
panou.planifica_postarile(la(2, 7, 5))
verifica(info(e12)['publica_la'] < info(e13)['publica_la'], 'episoadele alese pleacă în ordinea numerelor (Ep. 12 înaintea lui Ep. 13)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
p1 = in_coada('ap7-1', la(2, 1), episod=7, parte=[1, 2], scor=9); p2 = in_coada('ap7-2', la(2, 1), episod=7, parte=[2, 2], scor=9)
panou.planifica_postarile(la(2, 7, 5))
verifica(info(p2)['publica_la'] - info(p1)['publica_la'] >= 660, 'părțile aceluiași apel pleacă una după alta, la cel puțin 11 minute')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
ziua = in_coada('zi1', la(2, 13, 59), scor=9)
panou.planifica_postarile(la(2, 14))
urm = min(t for t in (la(2, int(x[:2]), int(x[3:])) for x in LOCURI) if t > la(2, 14))
verifica(info(ziua)['publica_la'] == urm, 'aprobat ziua: ia primul loc liber din programul de azi')
z2 = in_coada('zi2', la(2, 14, 1), scor=9)
panou.planifica_postarile(la(2, 14, 2))
verifica(info(z2)['publica_la'] > info(ziua)['publica_la'] and info(z2)['publica_la'] - info(ziua)['publica_la'] >= 660,
         'al doilea ia locul următor (cel puțin 11 minute mai târziu)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
tarziu = in_coada('tarziu', la(2, 23, 50), scor=9)
verifica(panou.planifica_postarile(la(2, 23, 55)) == [] and not info(tarziu).get('publica_la'),
         'aprobat după ultimul loc al zilei: așteaptă topul de mâine')
panou.planifica_postarile(la(3, 7, 5))
verifica(ora_hm(info(tarziu)['publica_la']) == LOCURI[0], 'și mâine intră în top la 07:00, pe cel mai bun loc')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
cand = [in_coada(f's{k:02d}', la(2, 1) + k, scor=10 if k % 4 == 0 else 9) for k in range(20)]
vechi_fara_scor = in_coada('vechi', la(1, 20))
dat = panou.planifica_postarile(la(2, 7, 5))
alese = [d for d in cand + [vechi_fara_scor] if info(d).get('publica_la')]
iesite = [d for d in cand + [vechi_fara_scor] if info(d).get('stare') == 'expirat']
ore = sorted(info(d)['publica_la'] for d in alese)
verifica(len(alese) == 15 and len(iesite) == 6 and vechi_fara_scor in iesite and min(b - a for a, b in zip(ore, ore[1:])) >= 660,
         'în fiecare zi pleacă doar cele mai bune 15 (după scor), la cel puțin 11 minute; restul ies din coadă')
verifica(all(info(d).get('publica_la') for d in cand if info(d)['scor'] == 10)
         and all(ora_hm(info(d)['publica_la']) in LOCURI[:5] for d in cand if info(d)['scor'] == 10),
         'clipurile de 10 iau cele mai bune locuri ale zilei')
verifica(sorted(dat) == sorted(d for d in alese if info(d)['publica_la'] <= la(2, 7, 5) + panou.INAINTE),
         'sarcina primește doar ce urmează în ora următoare')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
for k in range(15):
    d = in_coada(f'p{k:02d}', la(2, 6)); i = info(d); i.update(stare='postat', postat_la=la(2, 8) + k * 660)
    comun.scrie_json(os.path.join(d, 'info.json'), i)
ziua = in_coada('ziua', la(2, 14, 30), scor=10)
panou.planifica_postarile(la(2, 14, 31))
verifica(not info(ziua).get('publica_la'), 'după 15 postări în 24 de ore (limita TikTok), un clip aprobat ziua nu se mai programează azi')
verifica('mâine' in panou.cand_pleaca(la(2, 23, 55)) and panou.cand_pleaca(la(3, 12)) == '',
         'mesajul de la aprobare spune când pleacă (ziua: nimic în plus)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))

# 28b. două conturi (Lucian, 8 și 10 dec.): pe @borduratv cele mai bune clipuri, oricine ar fi (Gabi primele); restul pe @romanianlegends, cel mult 15 + 15
cfg28 = os.path.join(comun.ACASA, 'config.json'); vechi28 = comun.citeste_json(cfg28)
zst28 = os.path.join(comun.DATE, 'postare_zernio.json'); zvechi28 = comun.citeste_json(zst28)
comun.scrie_json(cfg28, dict(vechi28, conturi_impartire=['borduratv', 'romanianlegends'],
                             creatori=[{'id': 'mioara'}, {'id': 'x'}]))
def in_coada2(ident, creator, episod=None, scor=9, prioritar=False):
    d = in_coada(ident, la(2, 1), episod=episod, scor=scor); i = info(d); i.update(creator=creator, cont='borduratv')
    if prioritar:
        i['prioritar'] = True
    comun.scrie_json(os.path.join(d, 'info.json'), i); return d
comun.scrie_json(zst28, {'ok': True, 'conectate': ['borduratv']})          # @romanianlegends încă neconectat în Zernio
mom = [in_coada2(f'm{k:02d}', 'x') for k in range(20)]
panou.planifica_postarile(la(2, 7, 5))
verifica(sum(1 for d in mom if info(d).get('publica_la')) == 15 and all(info(d)['cont'] == 'borduratv' for d in mom),
         'cât timp al doilea cont nu e conectat în Zernio, totul pleacă pe @borduratv, ca înainte (15 pe zi)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
comun.scrie_json(zst28, {'ok': True, 'conectate': ['borduratv', 'romanianlegends']})
mio = [in_coada2(f'mio{k}', 'mioara', episod=20 + k, scor=10) for k in range(5)]
mom = [in_coada2(f'm{k:02d}', 'x', scor=9 if k % 2 else 8) for k in range(40)]
ep_x = in_coada2('ep_x', 'x', episod=3, scor=10)
panou.planifica_postarile(la(2, 7, 5))
pe = {}
for d in mio + mom + [ep_x]:
    if info(d).get('publica_la'):
        pe.setdefault(info(d)['cont'], []).append(info(d)['publica_la'])
verifica(len(pe.get('borduratv', [])) == 15 and len(pe.get('romanianlegends', [])) == 15,
         'cu ambele conturi conectate pleacă 30 pe zi: 15 pe @borduratv și 15 pe @romanianlegends')
note28 = {c: [info(d)['scor'] for d in mio + mom + [ep_x] if info(d).get('publica_la') and info(d)['cont'] == c] for c in pe}
verifica(min(note28['borduratv']) >= max(note28['romanianlegends']) and info(ep_x)['cont'] == 'borduratv'
         and all(info(d)['cont'] == 'borduratv' for d in mio),
         'pe Bordură pleacă cele mai bune clipuri, oricine ar fi (aici și episoadele cu nota 10); restul pe celălalt cont')
verifica(all(min(b - a for a, b in zip(sorted(o), sorted(o)[1:])) >= 660 for o in pe.values()),
         'pe fiecare cont, postările rămân la cel puțin 11 minute una de alta')
verifica(not {ora_hm(t) for t in pe['romanianlegends']} & {ora_hm(t) for t in pe['borduratv']}
         and '20:10' in {ora_hm(t) for t in pe['romanianlegends']} and '20:15' in {ora_hm(t) for t in pe['borduratv']},
         'cele două conturi nu postează în același minut: Bordură la 20:15, celălalt la 20:10')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
gabi = [in_coada2(f'g{k:02d}', 'mioara', scor=6, prioritar=True) for k in range(20)]   # Gabi, aprobate de Lucian, note mici
mom = [in_coada2(f'm{k:02d}', 'x', scor=9) for k in range(20)]
panou.planifica_postarile(la(2, 7, 5))
verifica(sum(1 for d in gabi if info(d).get('publica_la') and info(d)['cont'] == 'borduratv') == 15
         and sum(1 for d in mom if info(d).get('publica_la') and info(d)['cont'] == 'romanianlegends') == 15
         and not any(info(d).get('publica_la') and info(d)['cont'] == 'romanianlegends' for d in gabi),
         'clipurile cu Gabi intră primele, dar doar pe Bordură; pe celălalt cont trec cele mai bune după notă (10 dec.)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
mio = [in_coada2(f'mio{k:02d}', 'mioara', episod=60 + k, scor=8) for k in range(22)]   # Lucian, 8 dec.: ce nu încape pe Bordură
panou.planifica_postarile(la(2, 7, 5))
pe = {}
for d in mio:
    if info(d).get('publica_la'):
        pe.setdefault(info(d)['cont'], []).append(info(d)['publica_la'])
verifica(len(pe.get('borduratv', [])) == 15 and len(pe.get('romanianlegends', [])) == 7
         and not [d for d in mio if info(d).get('stare') == 'expirat'],
         '22 de clipuri ale Mioarei: 15 pe Bordură, iar cele 7 care nu mai încap merg pe celălalt cont, nu se șterg')
verifica(all(not {ora_hm(t) for t in pe['romanianlegends']} & {ora_hm(t) for t in pe['borduratv']} for _ in [0])
         and all(min(b - a for a, b in zip(sorted(o), sorted(o)[1:])) >= 660 for o in pe.values()),
         'episoadele Mioarei de pe cele două conturi își păstrează orele contului lor (fără același minut, cu pauza de 11 minute)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
for k in range(15):                                   # @borduratv plin azi: ce se aprobă ziua pleacă pe celălalt cont
    d = in_coada2(f'p{k:02d}', 'x'); i = info(d); i.update(stare='postat', postat_la=la(2, 8) + k * 660)
    comun.scrie_json(os.path.join(d, 'info.json'), i)
ziua2 = in_coada2('ziua2', 'x'); i = info(ziua2); i['aprobat_la'] = la(2, 14, 30); comun.scrie_json(os.path.join(ziua2, 'info.json'), i)
panou.planifica_postarile(la(2, 14, 31))
verifica(info(ziua2).get('publica_la') and info(ziua2)['cont'] == 'romanianlegends',
         'un moment aprobat ziua, cu @borduratv la limită, ia primul loc liber pe @romanianlegends')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))
comun.scrie_json(cfg28, vechi28); comun.scrie_json(zst28, zvechi28)

# 29. chatul arată unde s-a întâmplat ceva (val de reacții, ploaie de inimioare necerută); pe ecran nu apare
fc = os.path.join(comun.LIVE, '2026-12-09_21-00_cont_chat'); os.makedirs(fc)
t0 = 1800000000.0
ses = {'etapa': 'gata', 'cont': 'cont_v', 'parti': [{'start': t0, 'durata': 600}]}
comun.scrie_json(os.path.join(fc, 'sesiune.json'), ses)
ev_chat = [{'w': t0 + t, 'tip': 'com', 'text': 'salut'} for t in range(0, 600, 20)]                 # chat obișnuit
ev_chat += [{'w': t0 + t, 'tip': 'like', 'n': 12} for t in range(0, 600, 10)]                      # inimioare obișnuite
ev_chat += [{'w': t0 + 201 + k, 'tip': 'com', 'text': x} for k, x in
            enumerate(['hahahaha 😂', 'nu pot 🤣', 'ce a zis?? 😱', 'hahah', 'mincinos 😂', 'doamne'])]
ev_chat += [{'w': t0 + 403, 'tip': 'like', 'n': 300}]                                              # ploaie necerută
ev_chat += [{'w': t0 + 503, 'tip': 'like', 'n': 400}]                                              # după „dați tap”
with open(os.path.join(fc, 'chat.jsonl'), 'w', encoding='utf-8') as fp:
    fp.write('\n'.join(json.dumps(e, ensure_ascii=False) for e in sorted(ev_chat, key=lambda e: e['w'])) + '\n')
segs = [{'start': float(t), 'end': t + 5.0, 'text': x} for t, x in
        [(190, 'și atunci i-am zis că am 25 de ani'), (215, 'gata, mergem mai departe'), (390, 'uite ce face'),
         (492, 'hai dați tap tap pe ecran să ajungem la 10 mii'), (520, 'mulțumesc')]]
ex = an.explozii_chat(fc, ses, 0, 600, segs)
verifica([round(x['secunda']) for x in ex] == [200, 400] and ex[0]['fel'] != 'inimioare' and ex[1]['fel'] == 'inimioare',
         'chatul arată valul de reacții și ploaia de inimioare, la secunda lor; inimioarele cerute („dați tap”) nu contează')
lin = an.linii_transcriere(fc, ses, segs, 0, 600)
i = next((k for k, x in enumerate(lin) if x.startswith('>>> 200')), -1)
verifica(i > 0 and lin[i - 1].startswith('190.0 |') and lin[i + 1].startswith('215.0 |') and 'dinainte' in lin[i],
         'analiza vede semnalul din chat chiar în transcriere, după replica la care a reacționat publicul')
verifica('chat_pe_ecran' not in comun.IMPLICIT and not hasattr(taie, 'comentarii_chat'),
         'comentariile din chat nu apar pe ecran (Lucian, 1 dec.)')
verifica(taie.varf_iesire({'varf': 120.0}, [[100.0, 140.0]], 3.0) == 23.0 and taie.varf_iesire({}, [[100.0, 140.0]], 0) is None,
         'zoomul cade exact pe vârful ales de analiză (socotit după hook), iar fără vârf nu se pune')
verifica('PARTEA 2' in taie.text_final({'fel': 'apel'}, (1, 3, [])) and 'EPISODUL' in taie.text_final({'fel': 'apel'}, None)
         and taie.text_final({'fel': 'apel'}, (3, 3, [])).startswith('👉') and 'PROFIL' in taie.text_final({'fel': 'moment'}, None),
         'cardul de final trimite la partea următoare, la episodul următor sau la profil')
os.makedirs(taie.SUNETE, exist_ok=True)
for n in ('ras_1.m4a', 'ras_2.m4a', 'huiduieli_1.m4a'):
    open(os.path.join(taie.SUNETE, n), 'wb').write(b'x')
sfx = taie.efecte_sonore({'nr': 3, 'sunete': [{'t': 120.0, 'fel': 'ras'}, {'t': 120.8, 'fel': 'huiduieli'},
                                             {'t': 200.0, 'fel': 'ras'}, {'t': 130.0, 'fel': 'explozie'},
                                             {'t': 125.0, 'fel': 'aplauze'}, {'t': 132.0, 'fel': 'huiduieli'}]},
                         [[100.0, 140.0]], 3.0, 43.0)
verifica([round(o, 1) for o, _ in sfx] == [23.0, 35.0] and os.path.basename(sfx[0][1]).startswith('ras_')
         and os.path.basename(sfx[1][1]) == 'huiduieli_1.m4a',
         'efectele sonore cad la secunda aleasă de analiză (după hook), cel mult 2, fără suprapuneri, doar din biblioteca generată')
verifica(taie.efecte_sonore({'sunete': [{'t': 139.0, 'fel': 'ras'}]}, [[100.0, 140.0]], 0, 40.0) == [],
         'un efect care ar cădea peste cardul de final nu se pune')
verifica(not hasattr(taie, 'voce_hook') and 'voce_hook' not in comun.IMPLICIT,
         'fără voce: Lucian n-a vrut vocea paginii (1 dec.)')

# 30. Contul de urmărire pentru live-urile care cer login (2 dec.: @claudiukis7 — „Live is private, login required”)
import clipper_inregistreaza as inreg  # noqa: E402
verifica(inreg.cookies() == {'sessionid_ss': '', 'tt-target-idc': 'useast2a'},
         'fără fișierul cu contul, recorderul merge ca până acum, nelogat')
json.dump({'sessionid_ss': 'x1', 'tt-target-idc': 'eu-ttp2'}, open(os.path.join(ACASA, 'cookies_tiktok.json'), 'w'))
verifica(inreg.cookies() == {'sessionid_ss': 'x1', 'tt-target-idc': 'eu-ttp2'},
         'cu ~/ClipperTikTok/cookies_tiktok.json, recorderul intră logat în live')
open(os.path.join(ACASA, 'cookies_tiktok.json'), 'w').write('{stricat')
verifica(inreg.cookies()['sessionid_ss'] == '', 'un fișier stricat nu oprește înregistrarea: merge nelogat')
os.remove(os.path.join(ACASA, 'cookies_tiktok.json'))

# 31. Juriul de dimineață (Lucian, 2 dec.): clipurile care așteaptă se notează împreună pe 5 criterii, topul ia notele lui
import clipper_juriu as juriu  # noqa: E402
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True)
_sh.rmtree(os.path.join(comun.DATE, 'juriu'), ignore_errors=True)
umflat = in_coada('umflat', la(2, 1), scor=10)          # scor mare în analiză, dar slab la juriu
solid = in_coada('solid', la(2, 2), scor=9)
for d in (umflat, solid):
    open(os.path.join(d, 'clip.mp4'), 'wb').write(b'x')
verifica(not juriu.de_facut(la(2, 5, 50)) and juriu.de_facut(la(2, 6, 5)) and not juriu.de_facut(la(2, 7, 50)),
         'juriul se face între 06:00 și 07:45, când sunt clipuri care așteaptă topul')
verifica(not juriu.asteapta(la(2, 7, 5)), 'dacă juriul n-a început deloc (sarcina oprită), topul nu-l așteaptă')
with open(os.path.join(comun.ACASA, 'postari.jsonl'), 'w', encoding='utf-8') as f:
    f.write(json.dumps({'postat_la': la(1, 15), 'link': 'https://www.tiktok.com/@borduratv/video/111', 'creator': 'lorenzo', 'tip': 'dezvaluire', 'titlu': 'L'}) + '\n')
    f.write(json.dumps({'postat_la': la(1, 16), 'link': 'https://www.tiktok.com/@borduratv/video/222', 'creator': 'dana', 'tip': 'battle', 'titlu': 'D'}) + '\n')
comun.scrie_json(os.path.join(comun.ACASA, 'performanta.json'), {'la': la(2, 6), 'postari': [
    {'id': '111', 'view_count': 127707, 'share_count': 142}, {'id': '222', 'view_count': 702, 'share_count': 0}]})
comun.scrie_json(os.path.join(comun.ACASA, 'piata.json'), {'la': la(2, 1), 'clipuri': [
    {'pagina': 'sportulearta', 'text': 'Provocare acceptată de Sonia', 'x_fata_de_mediana': 8.6, 'vizualizari': 903800}]})
cale_cerere = juriu.pregateste(la(2, 6, 5), fa_plansa=lambda c, p, d: open(p, 'wb').write(b'jpg'),
                               transcrie=lambda c: 'replica din clip')
cer = comun.citeste_json(cale_cerere)
verifica(sorted(c['id'] for c in cer['clipuri']) == ['solid', 'umflat'] and all(c['plansa'] and c['transcriere'] for c in cer['clipuri']),
         'dosarul juriului are fiecare clip cu planșa de cadre și transcrierea lui')
verifica(cer['ce_a_mers']['pe_creator'][0]['creator'] == 'lorenzo' and cer['ce_a_mers']['cele_mai_slabe'][0]['vizualizari'] == 702,
         'juriul primește vizualizările reale ale postărilor noastre, pe creator și pe tip')
verifica(cer['ce_merge_in_piata']['clipuri'][0]['x_fata_de_mediana'] == 8.6,
         'și ce a spart mediana paginilor din piață (toate paginile de clipuri din România, nu doar a noastră)')
verifica(juriu.asteapta(la(2, 7, 5)) and panou.planifica_postarile(la(2, 7, 5)) == [] and not info(solid).get('publica_la'),
         'cât lucrează juriul (cerere fără note), topul de la 07:00 așteaptă')
rau = {'note': [{'id': 'umflat', 'carlig': 4, 'poveste': 5, 'emotie': 3, 'nume': 4, 'subiect': 3, 'loc': 2, 'motiv': 'cadou, fără context'}]}
comun.scrie_json(juriu.note_cale(la(2, 7, 6)), rau)
gr = juriu.aplica(acum=la(2, 7, 6), cu_telegram=False)
verifica(any('solid' in g for g in gr) and any('loc' in g for g in gr), 'notele incomplete sunt refuzate, cu motivul (fiecare clip, locuri 1, 2, 3…)')
bun_note = {'note': [{'id': 'umflat', 'carlig': 4, 'poveste': 5, 'emotie': 3, 'nume': 4, 'subiect': 3, 'loc': 2, 'motiv': 'cadou, fără context'},
                     {'id': 'solid', 'carlig': 9, 'poveste': 8, 'emotie': 8, 'nume': 9, 'subiect': 9, 'loc': 1, 'motiv': 'dezvăluire tăioasă'}]}
comun.scrie_json(juriu.note_cale(la(2, 7, 6)), bun_note)
verifica(juriu.aplica(acum=la(2, 7, 6), cu_telegram=False) == [] and info(solid)['scor_juriu'] == 8.65
         and info(umflat)['juriu']['motiv'] == 'cadou, fără context',
         'notele bune se pun pe clipuri: nota finală e media ponderată a celor 5 criterii, cu motivul')
panou.planifica_postarile(la(2, 7, 10))
verifica(ora_hm(info(solid)['publica_la']) == LOCURI[0] and ora_hm(info(umflat)['publica_la']) == LOCURI[1],
         'topul ia ordinea juriului, nu scorul din analiză (10 în analiză, dar slab la juriu → al doilea)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat')); _sh.rmtree(os.path.join(comun.DATE, 'juriu'))
tarziu = in_coada('tarziu', la(2, 1), scor=9)
os.makedirs(juriu.dosar(la(2, 7)), exist_ok=True); comun.scrie_json(juriu.cerere_cale(la(2, 7)), {'clipuri': []})
panou.planifica_postarile(la(2, 7, 50))
verifica(info(tarziu).get('publica_la'), 'dacă juriul nu termină până la 07:45, topul se face pe scorul din analiză')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat')); _sh.rmtree(os.path.join(comun.DATE, 'juriu'))
os.remove(os.path.join(comun.ACASA, 'postari.jsonl')); os.remove(os.path.join(comun.ACASA, 'performanta.json')); os.remove(os.path.join(comun.ACASA, 'piata.json'))

# 32. Lucian, 2 dec.: fără bipuri pe sume; live-ul marcat „prioritar” intră primul și se analizează cu atenție sporită
ass2 = os.path.join(comun.ACASA, 'sub_moment.ass')
L32 = an.cuvinte(tr((10.0, 'am 2000 de lei pe live')))
taie.scrie_subtitrari(L32, [[9, 20]], [], ass2, ascunde_cifre=False)
verifica('2000' in open(ass2, encoding='utf-8').read(), 'în momente, cifrele apar în subtitrări (nu mai devin [bip])')
taie.scrie_subtitrari(L32, [[9, 20]], [], ass2)
verifica('[bip]' in open(ass2, encoding='utf-8').read(), 'în apeluri, cifrele lungi rămân ascunse din subtitrări')
cl32, _ = an.planifica(T4B,
                       {'momente': [{'start': 38, 'end': 55, 'titlu': 'M7', 'scor': 7}]}, prag=an.SCOR_PRIORITAR)
verifica([x['titlu'] for x in cl32] == ['M7'], 'la un live prioritar se taie și momentele de 7')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True); _sh.rmtree(os.path.join(comun.DATE, 'juriu'), ignore_errors=True)
bun32 = in_coada('bun', la(2, 1), scor=10)
mioara32 = in_coada('mioara', la(2, 2), scor=7)
i32 = info(mioara32); i32['prioritar'] = True; comun.scrie_json(os.path.join(mioara32, 'info.json'), i32)
panou.planifica_postarile(la(2, 7, 10))
verifica(ora_hm(info(mioara32)['publica_la']) == LOCURI[0] and ora_hm(info(bun32)['publica_la']) == LOCURI[1],
         'clipul dintr-un live marcat prioritar ia cel mai bun loc, chiar cu scor mai mic')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'))

# montajul care pică la decodarea hardware se reface cu decodare pe procesor
import types
import clipper_taie as _taie
_vechi = (_taie.subprocess.run, _taie.verifica_fisier)
_comenzi = []
def _fals(cmd, **kw):
    _comenzi.append(cmd)
    hw = '-hwaccel' in cmd
    return types.SimpleNamespace(returncode=1 if hw else 0, stderr='hardware accelerator failed to decode picture' if hw else '')
_taie.subprocess.run, _taie.verifica_fisier = _fals, lambda f: None
_r, _stricat = _taie.ruleaza_montaj(['ffmpeg', '-hwaccel', 'videotoolbox', '-i', 'a', '-hwaccel', 'videotoolbox', '-i', 'b', 'o'], ('o',), 't')
_taie.subprocess.run, _taie.verifica_fisier = _vechi
verifica(_r.returncode == 0 and not _stricat and len(_comenzi) == 2 and _comenzi[1] == ['ffmpeg', '-i', 'a', '-i', 'b', 'o'],
         'tăierea care pică la decodarea videotoolbox se reface cu decodare pe procesor, restul comenzii neschimbat')

# 33. verificarea pe imagine (Lucian, 4 dec.): momentele fără creator în cadru sau plictisitoare nu-i mai vin
comun.scrie_json(cale_cfg, {'creatori': [{'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'], 'cont_postare': 'borduratv',
                                          'tip': 'momente', 'acord': 'da'}]})
fz = os.path.join(comun.LIVE, '2026-12-08_20-00_valbiti'); os.makedirs(os.path.join(fz, 'clipuri'))
comun.scrie_json(os.path.join(fz, 'sesiune.json'), {'etapa': 'trimis', 'cont': 'valbiti', 'creat': time.time()})
comun.scrie_json(os.path.join(fz, 'transcriere.json'), tr((100.0, 'sunt la regim și mănânc doar trei borcane'), (500.0, 'altceva')))
planse = []
banda.plansa_clip = lambda clip, iesire, d: planse.append(clip) or open(iesire, 'wb').write(b'jpg')


def moment_z(nr):
    cale = os.path.join(fz, 'clipuri', f'moment{nr:02d}.mp4'); open(cale, 'wb').write(b'x'); open(cale + '.t', 'wb').write(b'x')
    return {'fisier': cale, 'telegram': cale + '.t', 'durata': 30,
            'clip': {'fel': 'moment', 'nr': nr, 'titlu': f'M{nr}', 'scor': 9, 'start': 95, 'end': 130}}


rz = {f'moment0{k}': moment_z(k) for k in (1, 2, 3)}
comun.scrie_json(os.path.join(fz, 'clipuri.json'), rz)
video.clear(); ba.c = dict(ba.c, postare_automata=False)
plecari = [ba.livreaza(fz, {'cont': 'valbiti'}, rz[f'moment0{k}']['clip'], f'moment0{k}', rz[f'moment0{k}'], [], []) for k in (1, 2, 3)]
idz = [banda.id_clip(fz, f'moment0{k}') for k in (1, 2, 3)]
cz = comun.citeste_json(os.path.join(banda.VIZUAL, idz[0] + '.json'))
verifica(plecari == ['vizual'] * 3 and not video and len(planse) == 3 and 'trei borcane' in cz['text'] and cz['scor_analiza'] == 9
         and all(comun.citeste_json(banda.REGISTRU)[i]['stare'] == 'de_vazut' for i in idz) and len(ba.asteapta_decizii(fz)) == 3,
         'un moment tăiat nu pleacă la Lucian până nu trece verificarea pe imagine (planșă + ce se spune); sesiunea îl păstrează')
buf33 = io.StringIO()
with contextlib.redirect_stdout(buf33):
    panou.de_lucru()
verifica('VIZUAL [' in buf33.getvalue() and idz[0] in buf33.getvalue() and 'NIMIC' not in buf33.getvalue(),
         'sarcina primește în listă momentele de verificat pe imagine')
for i, ok, motiv in ((idz[0], True, 'Biți zice că e la regim, cu borcanele în față'), (idz[1], False, 'nu e nimeni în cadru')):
    c_ = comun.citeste_json(os.path.join(banda.VIZUAL, i + '.json'))
    comun.scrie_json(os.path.join(banda.VIZUAL, i + '.json'), dict(c_, ok=ok, scor=8 if ok else 3, motiv=motiv))
ba.verificari_imagine()
reg33 = comun.citeste_json(banda.REGISTRU)
verifica(len(video) == 1 and 'M1' in video[0][0] and '8/10 · Biți zice' in video[0][0] and reg33[idz[0]]['stare'] == 'trimis'
         and reg33[idz[1]]['stare'] == 'respins_imagine' and reg33[idz[2]]['stare'] == 'de_vazut',
         'cu verdictul: clipul bun pleacă (cu motivul), cel fără creator în cadru nu-i mai vine, cel fără verdict mai așteaptă')
c3 = comun.citeste_json(os.path.join(banda.VIZUAL, idz[2] + '.json'))
comun.scrie_json(os.path.join(banda.VIZUAL, idz[2] + '.json'), dict(c3, cerut_la=c3['cerut_la'] - banda.ASTEPTARE_VIZUAL - 60))
ba.verificari_imagine()
verifica(len(video) == 2 and 'Neverificat pe imagine' in video[1][0] and comun.citeste_json(banda.REGISTRU)[idz[2]]['stare'] == 'trimis',
         'fără verdict în 3 ore clipul pleacă oricum, marcat „neverificat” (nu se pierde dacă sarcina n-a rulat)')
verifica(sorted(ba.asteapta_decizii(fz)) == sorted([idz[0], idz[2]]), 'clipul oprit la imagine nu mai ține sesiunea deschisă')
buf33 = io.StringIO()
with contextlib.redirect_stdout(buf33):
    panou.de_lucru()
verifica('VIZUAL []' in buf33.getvalue(), 'după verdicte, nimic nu mai așteaptă verificarea pe imagine')
os.remove(cale_cfg)

# 34. postarea de pe Mini prin Zernio (Lucian, 4 dec.): nu mai depinde de sarcina Claude și de creditele ei
import postare  # noqa: E402
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True)
comun.scrie_json(cale_cfg, {'postare_prin': 'zernio', 'creatori': [{'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'],
                                                                     'cont_postare': 'borduratv', 'tip': 'momente', 'acord': 'da'}]})
CONTURI_Z = [{'accountId': 'tt-sofia', 'platform': 'tiktok', 'username': 'sofia'}, {'accountId': 'tt-b', 'platform': 'tiktok', 'username': 'borduratv'}]
postare.conturi = lambda: list(CONTURI_Z)
programari, raspuns_get = [], {}
def prog_fals(clip, cand, fus, text, platforma, cont, **k):
    programari.append((cand, cont, text))
    return f'z{len(programari)}'
postare.programeaza = prog_fals
postare.cere = lambda metoda, cale, corp=None, timeout=60: (200, raspuns_get.get(cale.rsplit('/', 1)[-1], {}))
def in_coada_z(ident, publica_la):
    d = os.path.join(comun.DATE, 'de_publicat', ident); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'clip.mp4'), 'wb').write(b'x')
    comun.scrie_json(os.path.join(d, 'info.json'), {'id': ident, 'stare': 'aprobat', 'aprobat_la': publica_la - 86400, 'creator': 'biti',
                                                    'cont': 'borduratv', 'fisier': os.path.join(d, 'clip.mp4'), 'text': f'text {ident}',
                                                    'publica_la': publica_la})
    return os.path.join(d, 'info.json')
acum34 = la(10, 20, 0)
z1 = in_coada_z('z-viitor', la(10, 20, 15))
mesaje.clear(); ba.ultima_zernio = 0; ba.zernio_conturi = (0, None)
ba.postari_zernio(acum=acum34)
i1 = comun.citeste_json(z1)
verifica(programari == [(time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(la(10, 20, 15))), 'tt-b', 'text z-viitor')]
         and i1['stare'] == 'programat' and i1['prin'] == 'zernio' and i1['postId'] == 'z1' and i1['programat_pentru'] == la(10, 20, 15),
         'clipul de la 20:15 se programează de Mini în Zernio, pe @borduratv, la ora lui din top')
verifica(any('prin Zernio' in m and 'nu mai depind de Claude' in m for m in mesaje) and panou.posteaza_mini(),
         'Lucian află o singură dată că postarea merge de pe Mini')
in_coada_z('z-tarziu1', la(10, 18, 45)); in_coada_z('z-tarziu2', la(10, 19, 30))
buf34 = io.StringIO()
with contextlib.redirect_stdout(buf34):
    panou.de_lucru()
verifica('DE_POSTAT []' in buf34.getvalue() and 'z-viitor' not in buf34.getvalue(),
         'cât timp postează Mini-ul, sarcina Claude nu mai primește nimic de postat (nici de verificat)')
for _ in range(2):
    ba.ultima_zernio = 0
    ba.postari_zernio(acum=acum34)
orele = sorted([comun.citeste_json(os.path.join(comun.DATE, 'de_publicat', k, 'info.json'))['programat_pentru'] for k in ('z-tarziu1', 'z-tarziu2')]
               + [la(10, 20, 15)])
verifica(len(programari) == 3 and programari[1][0] is None and all(b - a >= panou.PAUZA for a, b in zip(orele, orele[1:])),
         'clipurile rămase în urmă (Mini oprit) nu pleacă toate odată: primul acum, apoi la cel puțin 11 minute unul de altul')
raspuns_get['z1'] = {'post': {'status': 'published', 'platforms': [{'platform': 'tiktok', 'status': 'published',
                                                                    'platformPostUrl': 'https://tiktok.com/@borduratv/video/1'}]}}
ba.ultima_zernio = 0
ba.postari_zernio(acum=la(10, 20, 20))
i1 = comun.citeste_json(z1)
verifica(i1['stare'] == 'postat' and i1['link'].endswith('/video/1') and i1['postat_la'] == la(10, 20, 15),
         'după oră, Mini-ul vede în Zernio că a apărut pe TikTok și îl trece „postat” (cu linkul)')
mesaje.clear(); ba.publicari()
verifica(any('Postat pe TikTok' in m and 'video/1' in m for m in mesaje), 'și Lucian primește „✅ Postat”, ca înainte')
CONTURI_Z[:] = CONTURI_Z[:1]
mesaje.clear(); ba.ultima_zernio = 0; ba.zernio_conturi = (0, None)
z4 = in_coada_z('z-fara-cont', la(10, 20, 50))
ba.postari_zernio(acum=la(10, 20, 30))
verifica(comun.citeste_json(z4)['stare'] == 'aprobat' and any('nu e conectat în Zernio' in m for m in mesaje)
         and not panou.posteaza_mini() and os.path.dirname(z4) in panou.planifica_postarile(la(10, 20, 30)),
         'dacă @borduratv nu mai e în Zernio: alarmă, iar postarea trece înapoi la sarcina Claude (nu rămâne nimic nepostat)')
CONTURI_Z.append({'accountId': 'tt-b', 'platform': 'tiktok', 'username': 'borduratv'})
def prog_cade(*a, **k):
    raise RuntimeError('Zernio n-a primit postarea (500)')
postare.programeaza = prog_cade
for _ in range(3):
    ba.ultima_zernio = 0; ba.zernio_conturi = (0, None)
    ba.postari_zernio(acum=la(10, 20, 31))
i4 = comun.citeste_json(z4)
verifica(i4['stare'] == 'eroare' and i4['incercari_zernio'] == 3 and '500' in i4['eroare'],
         'dacă Zernio refuză clipul de 3 ori, intră la erori (și Lucian află), nu se reîncearcă la nesfârșit')
os.remove(cale_cfg)

# 35. testul analizei prin API (Lucian, 4 dec.): Haiku și Sonnet pe cererile reale, comparate cu ce a ales sarcina
import clipper_api  # noqa: E402
import claude_api  # noqa: E402
clipper_api.LIVE = tempfile.mkdtemp()                   # doar sesiunea testului (celelalte teste lasă și ele cereri)
fa = os.path.join(clipper_api.LIVE, '2026-12-04_21-47_testapi'); os.makedirs(fa, exist_ok=True)
open(os.path.join(fa, 'cerere_live_1.md'), 'w', encoding='utf-8').write(
    '# Live @x ÎN CURS\nCreator: X · ghidul SEO: `/nu/exista.md`\n--- fereastra 1 ---\n100.0 | mă cert cu vecina\n')
comun.scrie_json(os.path.join(fa, 'analiza_live_1.json'), {'gata_pana_la': 300, 'apeluri': [],
                                                           'momente': [{'start': 95, 'end': 130, 'scor': 9}, {'start': 200, 'end': 220, 'scor': 7}]})
intrebari35 = []
def intreaba_fals(model, continut, sistem='', max_tokens=4000, timeout=300, efort=None):
    intrebari35.append((model, sistem, continut))
    if model == claude_api.HAIKU:
        return 'Iată:\n```json\n{"gata_pana_la": 300, "apeluri": [], "momente": [{"start": 100, "end": 128, "scor": 8}, {"start": 400, "end": 420, "scor": 9}]}\n```', \
            {'input_tokens': 1000, 'output_tokens': 200}
    return '{"gata_pana_la": 300, "apeluri": [], "momente": []}', {'input_tokens': 1000, 'output_tokens': 50, 'cache_read_input_tokens': 9000}
claude_api.intreaba = intreaba_fals
clipper_api.TEST_DIR = os.path.join(comun.ACASA, 'test_api'); clipper_api.TEST_GATA = os.path.join(clipper_api.TEST_DIR, 'rezumat.json')
mesaje35 = []
rz35 = clipper_api.test(lambda t, **k: mesaje35.append(t))
h, so = rz35[claude_api.HAIKU], rz35[claude_api.SONNET]
verifica(len(intrebari35) == 2 and '## 1A.' in intrebari35[0][1] and 'Fii sever' in intrebari35[0][1] and 'DOAR cu obiectul JSON' in intrebari35[0][1]
         and 'mă cert cu vecina' in intrebari35[0][2],
         'modelul primește regulile analizei din clipper_sarcina.md și cererea reală, și i se cere doar JSON-ul')
verifica(h['json_bun'] == 1 and h['de_taiat'] == 2 and h['comune'] == 1 and so['json_bun'] == 1 and so['de_taiat'] == 0,
         'comparația: câte clipuri ar tăia fiecare model și câte sunt aceleași cu ale sarcinii (JSON-ul se citește și din ```)')
verifica(abs(h['cost'] - (1000 * 0.10 + 200 * 0.50) / 1e6) < 1e-9 and so['cost'] > h['cost']
         and os.path.exists(clipper_api.TEST_GATA) and len(glob.glob(os.path.join(clipper_api.TEST_DIR, '*claude-haiku*.json'))) == 1,
         'costul se calculează din uzul real, iar răspunsurile rămân pe disc ca să le citească Claude')
verifica(any('Haiku' in m for m in mesaje35) and any('$/lună' in m and 'claude-sonnet-5-5' in m for m in mesaje35),
         'Lucian primește pe Telegram rezumatul: răspunsuri bune, clipuri, potriviri, timp și cost pe lună, pentru fiecare model')

# 36. analiza și verificarea pe imagine prin API (Lucian, 4 dec.): pe Mini, fără sarcina Claude; ce refuză API-ul rămâne sarcinii
comun.scrie_json(cale_cfg, {'analiza_prin': 'api', 'creatori': [{'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'],
                                                                  'cont_postare': 'borduratv', 'tip': 'momente', 'acord': 'da'}]})
clipper_api.STARE = os.path.join(comun.DATE, 'analiza_api.json')
live_vechi, vizual_vechi = banda.LIVE, banda.VIZUAL
banda.LIVE, banda.VIZUAL = tempfile.mkdtemp(), tempfile.mkdtemp()
f36 = os.path.join(banda.LIVE, '2026-12-05_20-00_valbiti'); os.makedirs(f36)
comun.scrie_json(os.path.join(f36, 'sesiune.json'), {'etapa': 'inregistrare', 'cont': 'valbiti', 'creat': time.time()})
cer36 = os.path.join(f36, 'cerere_live.md')
open(cer36, 'w', encoding='utf-8').write('# Live @valbiti ÎN CURS\n100.0 | sunt la regim\n')
raspunsuri36 = []
def intreaba36(model, continut, sistem='', max_tokens=4000, timeout=300, efort=None):
    raspunsuri36.append((model, max_tokens, efort))
    r = raspunsuri36_coada.pop(0)
    if isinstance(r, Exception):
        raise r
    return r, {'input_tokens': 5000, 'output_tokens': 3000}
claude_api.intreaba = intreaba36
raspunsuri36_coada = ['{"gata_pana_la": 300, "apeluri": [], "momente": [{"start": 95, "end": 130, "scor": 9, "titlu": "Biți la regim"}]}']
def asteapta_firele():
    for t_ in list(ba.fire_api.values()):
        t_.join(10)
buf36 = io.StringIO()
with contextlib.redirect_stdout(buf36):
    panou.de_lucru()
verifica(clipper_api.activ() and clipper_api.la_api(cer36) and f36 not in buf36.getvalue(),
         'cu analiza pe API, sarcina nu mai primește cererea live (n-o fac amândouă)')
ba.lucru_api(); asteapta_firele()
an36 = comun.citeste_json(os.path.join(f36, 'analiza_live.json'))
verifica(an36.get('momente', [{}])[0].get('titlu') == 'Biți la regim' and raspunsuri36[0] == (claude_api.SONNET, 32000, 'low')
         and not os.path.exists(cer36 + '.api') and os.path.exists(os.path.join(comun.ACASA, 'api_cost.jsonl')),
         'Mini-ul trimite cererea la Sonnet, cu efort mic (gândire puțină: costul), și scrie singur analiza_live.json, cu costul notat')
os.replace(os.path.join(f36, 'analiza_live.json'), os.path.join(f36, 'analiza_live_1.json'))   # cum face banda după ce o aplică
time.sleep(1.1); open(cer36, 'w', encoding='utf-8').write('# Live @valbiti ÎN CURS — cererea 2\n')
raspunsuri36_coada = [RuntimeError('API-ul Claude a răspuns 529: Overloaded'), RuntimeError('API-ul Claude a răspuns 529: Overloaded')]
ba.lucru_api(); asteapta_firele()
m36 = comun.citeste_json(cer36 + '.api')
verifica(m36.get('incercari') == 1 and 'Overloaded' in m36.get('eroare', '') and clipper_api.la_api(cer36),
         'o eroare trecătoare: API-ul mai încearcă o dată (după un minut), cererea rămâne a lui')
m36['la'] -= 120; comun.scrie_json(cer36 + '.api', m36)
ba.lucru_api(); asteapta_firele()
with contextlib.redirect_stdout(io.StringIO()) as b36:
    panou.de_lucru()
verifica(os.path.exists(cer36 + '.api_esuat') and not clipper_api.la_api(cer36),
         'a doua oară nu: cererea trece la sarcina Claude, ca înainte (nu se pierde nimic)')
verifica(not clipper_api.de_luat(cer36), 'imediat după ce a renunțat, API-ul nu reia cererea (pauză)')
e36 = comun.citeste_json(cer36 + '.api_esuat'); e36['la'] -= 3700; comun.scrie_json(cer36 + '.api_esuat', e36)
verifica(clipper_api.de_luat(cer36), 'după o oră API-ul reia singur cererea căzută: sarcina Claude e oprită (Lucian, 7 dec.)')
time.sleep(1.1); open(cer36, 'w', encoding='utf-8').write('# Live @valbiti ÎN CURS — cererea 3\n')
verifica(clipper_api.de_luat(cer36) and clipper_api.la_api(cer36), 'cererea live următoare (același nume) e din nou a API-ului')
mesaje.clear(); comun.trimite = banda.trimite
clipper_api.trimite = lambda t, **k: mesaje.append(t)
raspunsuri36_coada = [RuntimeError('API-ul Claude a răspuns 400: Your credit balance is too low to access the Anthropic API.')]
ba.lucru_api(); asteapta_firele()
verifica(not clipper_api.activ() and any('credit balance' in m and 'sarcina Claude' in m for m in mesaje) and not clipper_api.la_api(cer36),
         'fără credit pe API: Lucian află, iar analiza trece pe sarcina Claude (reîncerc peste o oră)')
st36 = comun.citeste_json(clipper_api.STARE); comun.scrie_json(clipper_api.STARE, dict(st36, la=st36['la'] - 3700))
verifica(clipper_api.activ(), 'după o oră, API-ul e încercat din nou')
os.remove(clipper_api.STARE)
planse36 = os.path.join(banda.VIZUAL, 'z1.jpg'); open(planse36, 'wb').write(b'\xff\xd8jpg')
comun.scrie_json(os.path.join(banda.VIZUAL, 'z1.json'), {'id': 'z1', 'plansa': planse36, 'titlu': 'M1', 'text': 'nimic', 'cerut_la': time.time()})
comun.scrie_json(os.path.join(banda.VIZUAL, 'z2.json'), {'id': 'z2', 'plansa': planse36, 'titlu': 'M2', 'text': 'regim', 'cerut_la': time.time()})
claude_api.intreaba = lambda model, continut, sistem='', **k: (
    '{"ok": true, "scor": 8, "motiv": "Biți cu borcanele în față"}' if 'regim' in continut[1]['text']
    else '{"ok": true, "scor": 5, "motiv": "stă și vorbește banal"}', {'input_tokens': 2000, 'output_tokens': 300})
ba.fire_api = {}
ba.lucru_api(); asteapta_firele()
v1, v2 = comun.citeste_json(os.path.join(banda.VIZUAL, 'z1.json')), comun.citeste_json(os.path.join(banda.VIZUAL, 'z2.json'))
verifica(v1.get('ok') is False and v2.get('ok') is True and v2.get('prin') == 'api' and v2.get('scor') == 8,
         'verificarea pe imagine merge și ea prin API (planșa + textul), iar sub nota 6 clipul nu trece, orice ar zice modelul')
banda.LIVE, banda.VIZUAL = live_vechi, vizual_vechi
os.remove(cale_cfg)

# 37. fără juriu (sarcina n-a rulat, Lucian fără credite): topul se face întâi pe nota de pe imagine, nu pe scorul din analiză
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True); _sh.rmtree(os.path.join(comun.DATE, 'juriu'), ignore_errors=True)
umflat37 = in_coada('umflat37', la(3, 1), scor=9); solid37 = in_coada('solid37', la(3, 1, 5), scor=8)
for c37, sv in ((umflat37, 5), (solid37, 8)):
    x37 = comun.citeste_json(os.path.join(c37, 'info.json')); x37['scor_imagine'] = sv; comun.scrie_json(os.path.join(c37, 'info.json'), x37)
panou.planifica_postarile(la(3, 7, 50))
verifica(ora_hm(info(solid37)['publica_la']) == LOCURI[0] and ora_hm(info(umflat37)['publica_la']) == LOCURI[1],
         'fără juriu, clipul cu nota mai bună pe imagine ia locul cel mai bun, chiar dacă analiza i-a dat mai puțin')

# 38. limita TikTok de 15 postări în 24 de ore se numără după ora reală (Lucian, 6 dec.: aseară n-a mai plecat nimic după 18:11)
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True); _sh.rmtree(os.path.join(comun.DATE, 'juriu'), ignore_errors=True)
for k in range(15):                                         # în top la 12:15–18:45, plecate (în urmă) abia la 22:00–23:24
    d38 = in_coada(f'vechi{k}', la(9, 1))
    x38 = info(d38); x38.update(stare='postat', publica_la=la(9, 12, 15) + k * 60, postat_la=la(9, 22) + k * 360)
    comun.scrie_json(os.path.join(d38, 'info.json'), x38)
nou38 = in_coada('nou38', la(10, 1), scor=9)
panou.planifica_postarile(la(10, 7, 50))
verifica(info(nou38).get('publica_la') and info(nou38)['publica_la'] >= la(10, 22),
         'un clip nu primește locul de 20:15 dacă în ultimele 24 de ore au plecat deja 15 (numărate la ora la care au apărut)')
_sh.rmtree(os.path.join(comun.DATE, 'de_publicat'), ignore_errors=True)
comun.scrie_json(cale_cfg, {'postare_prin': 'zernio', 'creatori': [{'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'],
                                                                     'cont_postare': 'borduratv', 'tip': 'momente', 'acord': 'da'}]})
z38 = in_coada_z('z-limita', la(10, 20, 15))
def prog_limita(*a, **k):
    raise RuntimeError('Zernio n-a primit postarea (429): TikTok Business API /business/video/publish/ failed (code 40000): '
                       'This TikTok creator has made too many posts via OpenAPI in the last 24 hours')
postare.programeaza = prog_limita
CONTURI_Z[:] = [{'accountId': 'tt-b', 'platform': 'tiktok', 'username': 'borduratv'}]
ba.ultima_zernio = 0; ba.zernio_conturi = (0, None)
ba.postari_zernio(acum=la(10, 20, 0))
i38 = comun.citeste_json(z38)
mesaje.clear(); ba.publicari()
i38b = comun.citeste_json(z38)
verifica(i38['stare'] == 'eroare' and not i38.get('incercari_zernio') and i38b['stare'] == 'aprobat' and not i38b.get('publica_la')
         and not i38b.get('prin') and any('15 în 24 de ore' in m for m in mesaje),
         'când TikTok refuză pentru prea multe postări, Zernio nu mai insistă: clipul se întoarce în coadă, iar Lucian află de ce')
os.remove(cale_cfg)

# 39. efortul pe creator (Lucian, 6 dec.: „Mioara rămâne, dar cu efort normal”); ceilalți, efort mic
comun.scrie_json(cale_cfg, {'analiza_prin': 'api', 'creatori': [
    {'id': 'mioara', 'nume': 'Mioara', 'conturi': ['miomiooo05'], 'tip': 'apeluri', 'acord': 'da', 'efort_api': 'high'},
    {'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'], 'tip': 'momente', 'acord': 'da'}]})
ef39 = {}
for cont39 in ('miomiooo05', 'valbiti'):
    f39 = os.path.join(tempfile.mkdtemp(), f'2026-12-06_20-00_{cont39}'); os.makedirs(f39)
    comun.scrie_json(os.path.join(f39, 'sesiune.json'), {'cont': cont39})
    ef39[cont39] = clipper_api.efort_pentru(os.path.join(f39, 'cerere_live.md'))
verifica(ef39 == {'miomiooo05': 'high', 'valbiti': 'low'}, 'Mioara se analizează cu efort normal, ceilalți cu efort mic')
os.remove(cale_cfg)

# 40. live prioritar (Lucian, 8 dec.: Mioara cu Gabriela de la Insula Iubirii): cât mai multe momente, cereri dese, le aprobă el
fp40 = os.path.join(comun.LIVE, '2026-12-08_20-24_mimishow22'); os.makedirs(fp40, exist_ok=True)
comun.scrie_json(os.path.join(fp40, 'sesiune.json'), {'cont': 'mimishow22', 'etapa': 'inregistrare'})
open(os.path.join(fp40, 'prioritar'), 'w').write('x')
verifica(an.momente_limita({'cont': 'mimishow22'}, fp40) == an.MOMENTE_PRIORITAR >= 20 and an.SCOR_PRIORITAR == 6,
         'la un live prioritar se pot tăia până la 20 de momente, de la nota 6')
cr40 = dict(ba.c)
ba.c = dict(ba.c, postare_automata='hibrid')
verifica(not ba.postez_singur({'acord': 'da'}, {'fel': 'moment', 'scor': 9, 'prioritar': True})
         and ba.postez_singur({'acord': 'da'}, {'fel': 'moment', 'scor': 9}),
         'momentele unui live prioritar nu pleacă singure: le aprobă Lucian, chiar cu nota 9')
ba.c = cr40

open(os.path.join(fp40, 'prioritar'), 'w', encoding='utf-8').write('marcat\nbârfe despre Insula Iubirii și Marco, nu scandal')
verifica(any('bârfe despre Insula Iubirii' in l for l in an.ce_cauta_lucian(fp40)),
         'ce urmărește Lucian la live-ul prioritar (scris în fișier) ajunge în cererea de analiză')

# 41. creator prioritar din profil (Lucian, 8 dec.: Gabriela, live singură): fiecare live al ei pornește prioritar, cu ce urmărește el
fp41 = tempfile.mkdtemp()
an.prioritar_din_profil(fp41, {'nume': 'Gabriela', 'prioritar': 'bârfe și cancan despre Insula Iubirii și Marco'})
verifica(an.prioritar(fp41) and any('Insula Iubirii și Marco' in l for l in an.ce_cauta_lucian(fp41)),
         'un creator marcat prioritar în profil: live-ul pornește prioritar, iar textul ajunge în cerere')
fp41b = tempfile.mkdtemp()
an.prioritar_din_profil(fp41b, {'nume': 'Sonia'})
verifica(not an.prioritar(fp41b), 'un creator obișnuit nu devine prioritar')
an.prioritar_din_profil(fp40, {'nume': 'Mioara', 'prioritar': 'altceva'})
verifica(any('bârfe despre Insula Iubirii' in l for l in an.ce_cauta_lucian(fp40)),
         'fișierul prioritar pus deja în sesiune nu se suprascrie din profil')

# 42. Biți gătește în live (Lucian, 10 dec.): etapele rețetei, tăieturi simple, puse pe Drive pentru el, nepostate de noi
comun.scrie_json(cale_cfg, {'creatori': [{'id': 'biti', 'nume': 'Val Biți', 'conturi': ['valbiti'], 'cont_postare': 'borduratv',
                                          'tip': 'momente', 'reteta': True, 'livrare': 'drive',   # fără `acord`: nu se postează
                                          'drive_folder': 'Biți - rețete'}]})
f42 = os.path.join(comun.LIVE, '2026-12-11_19-05_valbiti'); os.makedirs(os.path.join(f42, 'clipuri'))
s42 = {'etapa': 'live', 'cont': 'valbiti', 'creat': time.time()}
comun.scrie_json(os.path.join(f42, 'sesiune.json'), s42)
segs42 = [{'start': float(t), 'end': t + 5.0, 'text': x} for t, x in
          [(30, 'acum tai ceapa mărunt'), (200, 'pun ceapa la călit în ulei'), (400, 'adaug carnea și amestec'), (590, 'gata')]]
lin42 = an.linii_transcriere(f42, s42, segs42, 0, 600)
verifica(any('Episodul 2' in l and 'segmente' in l for l in an.despre_creator(s42)) and not any('ferestrele' in l for l in an.despre_creator(s42))
         and sum(1 for l in lin42 if ' | ' in l) == 4 and not any(l.startswith('---') for l in lin42),
         'la un live de gătit analiza primește toată transcrierea și cere 2 episoade montate (gătitul, apoi masa), nu momente virale')
comun.scrie_json(os.path.join(f42, 'live_stare.json'), {})
verifica(an.pregateste_live(f42, minim=1) is None and not os.path.exists(os.path.join(f42, 'cerere_live.md')),
         'live-ul de gătit nu se analizează pe bucăți în timp ce merge: episoadele se montează din tot live-ul, la final')
cl42, pr42 = an.planifica(tr((10.0, 'pun ceapa'), (595.0, 'poftă bună')), {'momente': [
    {'titlu': 'Episodul 1 – Tocăniță', 'scor': 8, 'segmente': [[300, 420], [10, 40], [100, 160], [150, 170]]},
    {'titlu': 'Episodul 2 – Masa', 'scor': 8, 'segmente': [[500, 560]]}]}, prag=8)
e1 = cl42[0]['segmente'] if cl42 else []
verifica(len(cl42) == 2 and [round(x) for x, _ in e1] == [10, 100, 300] and abs(sum(b - a for a, b in e1) - 180) < 0.5
         and cl42[0]['start'] == 10 and cl42[0]['end'] == e1[-1][1] and cl42[1]['segmente'] == [[500.0, 560.0]]
         and taie.bucati_clip(cl42[0], []) == e1,
         'un episod e montat din bucățile alese, în ordine, lipite unde se suprapun, cel mult 3 minute (scurtate la fel dacă trec)')
verifica(taie.livrare_drive(f42), 'clipurile lui Biți se taie simplu (fără hook, zoom, card de final sau efecte sonore)')
cale42 = os.path.join(f42, 'clipuri', 'moment01.mp4'); open(cale42, 'wb').write(b'etapa')
r42 = {'fisier': cale42, 'telegram': cale42, 'durata': 45.0,
       'clip': {'fel': 'moment', 'nr': 1, 'titlu': 'Călește ceapa: cu ulei', 'scor': 8, 'start': 195, 'end': 240}}
_drv = tempfile.mkdtemp(); _rad = banda.radacina_drive
banda.DRIVE_LOCAL = os.path.join(_drv, 'asteapta')
banda.radacina_drive = lambda: None                       # Google Drive încă neinstalat pe Mac
video.clear(); mesaje.clear()
p42 = ba.livreaza(f42, s42, r42['clip'], 'moment01', r42, [], [])
cale42e = os.path.join(f42, 'clipuri', 'moment02.mp4'); open(cale42e, 'wb').write(b'ep')
r42e = {'fisier': cale42e, 'telegram': cale42e, 'durata': 175.0, 'clip': dict(cl42[0], nr=2)}
ba.livreaza(f42, s42, r42e['clip'], 'moment02', r42e, [], [])
verifica(os.path.exists(os.path.join(banda.DRIVE_LOCAL, 'Biți - rețete', '2026-12-11', 'Episodul 1 – Tocăniță.mp4')),
         'episodul ajunge pe Drive cu titlul lui („Episodul 1 – ...”), într-un folder cu data zilei (11 dec.)')
id42 = banda.id_clip(f42, 'moment01')
asteapta42 = os.path.join(banda.DRIVE_LOCAL, 'Biți - rețete', '2026-12-11', '003 min - Călește ceapa cu ulei.mp4')
verifica(p42 is True and os.path.exists(asteapta42) and not video and comun.citeste_json(banda.REGISTRU)[id42]['stare'] == 'pe_drive'
         and not os.path.exists(os.path.join(banda.VIZUAL, id42 + '.json')) and 'nu e încă instalat' in mesaje[-1],
         'fără Google Drive pe Mac, etapa așteaptă pe Mac mini; nu trece pe la verificarea pe imagine, nu se postează')
os.makedirs(os.path.join(_drv, 'GoogleDrive-x', 'My Drive'))
banda.radacina_drive = lambda: os.path.join(_drv, 'GoogleDrive-x', 'My Drive')
ba.banda()
verifica(os.path.exists(os.path.join(_drv, 'GoogleDrive-x', 'My Drive', 'Biți - rețete', '2026-12-11',
                                     '003 min - Călește ceapa cu ulei.mp4')) and not os.path.exists(asteapta42),
         'când apare Google Drive, ce aștepta se mută singur în „Biți - rețete/<data zilei>”, în ordinea minutelor')
os.makedirs(os.path.dirname(asteapta42), exist_ok=True); open(asteapta42, 'wb').write(b'etapa')
_mv = banda.shutil.move
def _refuz(*a, **k):
    raise PermissionError(1, 'Operation not permitted')
banda.shutil.move = _refuz                                 # macOS refuză accesul la folderul Google Drive
zernio42 = []; _pz = ba.postari_zernio; ba.postari_zernio = lambda: zernio42.append(1)
try:
    ba.banda(); ok42 = True
except Exception:
    ok42 = False
banda.shutil.move, ba.postari_zernio = _mv, _pz
verifica(ok42 and zernio42 and os.path.exists(asteapta42),
         'dacă macOS refuză accesul la Google Drive, clipul rămâne pe Mac și postarea prin Zernio merge mai departe')
# 42b. (11 dec.) al doilea live în aceeași zi, cu același titlu: nu-l suprascrie pe primul
f42b = os.path.join(comun.LIVE, '2026-12-11_21-30_valbiti'); os.makedirs(os.path.join(f42b, 'clipuri'))
comun.scrie_json(os.path.join(f42b, 'sesiune.json'), s42)
c42b = os.path.join(f42b, 'clipuri', 'moment02.mp4'); open(c42b, 'wb').write(b'alt episod')
rad42 = os.path.join(_drv, 'GoogleDrive-x', 'My Drive')                   # primul episod e deja pe Drive
banda.radacina_drive = lambda: rad42
ba.livreaza(f42b, s42, dict(r42e['clip']), 'moment02', dict(r42e, fisier=c42b), [], [])
zi42 = os.path.join(rad42, 'Biți - rețete', '2026-12-11')
verifica({'Episodul 1 – Tocăniță (21-30).mp4', 'Episodul 1 – Tocăniță.mp4'} <= set(os.listdir(zi42))
         and open(os.path.join(zi42, 'Episodul 1 – Tocăniță.mp4'), 'rb').read() == b'ep'
         and open(os.path.join(zi42, 'Episodul 1 – Tocăniță (21-30).mp4'), 'rb').read() == b'alt episod',
         'al doilea live din aceeași zi intră în același folder, cu ora în nume, fără să-l suprascrie pe primul')
# 42c. (11 dec.) Lucian: „să se șteargă la 3 zile singure”: doar folderele cu dată mai vechi de 3 zile, nimic altceva
for z in ('2026-12-07', '2026-12-08', '2026-12-09', '2026-12-11', 'altceva'):
    os.makedirs(os.path.join(rad42, 'Biți - rețete', z), exist_ok=True)
    open(os.path.join(rad42, 'Biți - rețete', z, 'x.mp4'), 'wb').write(b'x')
os.makedirs(os.path.join(rad42, '2026-12-01'), exist_ok=True)              # alt folder din Drive, cu dată: nu se atinge
banda.radacina_drive = lambda: rad42
comun.scrie_json(cale_cfg, dict(comun.citeste_json(cale_cfg), creatori=[dict(comun.citeste_json(cale_cfg)['creatori'][0], drive_zile=3)]))
ba.curatat_drive = 0                                       # banda a mai trecut pe aici în test
ba.curata_drive(acum=time.mktime((2026, 12, 11, 22, 0, 0, 0, 0, -1)))
verifica(sorted(os.listdir(os.path.join(rad42, 'Biți - rețete'))) == ['2026-12-09', '2026-12-11', 'altceva']
         and os.path.isdir(os.path.join(rad42, '2026-12-01')),
         'pe Drive se șterg singure folderele zilelor de acum 3 zile sau mai vechi (7 și 8 dec. pe 11 dec.); restul rămâne')
banda.radacina_drive = _rad

# 43. eficiență (Lucian, 10 dec.): episodul lui Biți se montează citind doar bucățile, nu tot live-ul; fără titlu sau efecte
import shutil as _shu, subprocess as _sp
if _shu.which('ffmpeg'):
    _fv = taie.FFMPEG
    taie.FFMPEG = _shu.which('ffmpeg')
    for k, (w, h) in enumerate(((640, 1280), (432, 864))):       # TikTok schimbă rezoluția în timpul live-ului
        _sp.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'testsrc=size={w}x{h}:rate=30:duration=15', '-f', 'lavfi',
                 '-i', 'sine=frequency=440:duration=15', '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-shortest',
                 os.path.join(f42, f'_p{k}.mp4')], check=True)
    open(os.path.join(f42, '_p.txt'), 'w').write(''.join(f"file '{os.path.join(f42, f'_p{k}.mp4')}'\n" for k in (0, 1)))
    _sp.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(f42, '_p.txt'), '-c', 'copy',
             os.path.join(f42, 'brut.mp4')], check=True)
    t0 = time.time()
    r43 = taie.randeaza(f42, {'fel': 'moment', 'nr': 3, 'titlu': 'Episodul 1 – Test', 'start': 2.0, 'end': 24.0,
                              'segmente': [[2.0, 5.0], [10.0, 14.0], [20.0, 24.0]]}, lista=[])
    pr = _sp.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0',
                  r43['fisier']], capture_output=True, text=True).stdout.strip()
    au = _sp.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=codec_name', '-of', 'csv=p=0',
                  r43['fisier']], capture_output=True, text=True).stdout.strip()
    verifica(abs(r43['durata'] - 11) < 0.6 and pr == '1080,1920' and au == 'aac' and time.time() - t0 < 60
             and not glob.glob(os.path.join(f42, 'clipuri', '*_b*.mp4')),
             'episodul lui Biți: bucățile lipite (11 s din 3 bucăți, peste o schimbare de rezoluție), 1080×1920, cu sunet, repede')
    taie.FFMPEG = _fv

# 44. cadrele corupte (Lucian, 10 dec.): TikTok schimbă rezoluția în timpul live-ului, iar FLV-ul ține parametrii noi doar
# în locul schimbării. O tăiere care sare peste el decodează cu parametrii vechi (dungi colorate); la fel MP4-ul de după live.
if _shu.which('ffmpeg'):
    d44 = tempfile.mkdtemp()
    for nume, (w, h) in (('a', (640, 1280)), ('b', (432, 864))):
        _sp.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'testsrc2=size={w}x{h}:rate=25:duration=20', '-f', 'lavfi',
                 '-i', 'sine=frequency=440:duration=20', '-c:v', 'libx264', '-preset', 'ultrafast', '-g', '50', '-c:a', 'aac',
                 '-shortest', os.path.join(d44, nume + '.flv')], check=True)

    def _taguri(cale):
        f = open(cale, 'rb').read(); p, out = 13, []
        while p + 11 <= len(f):
            n = int.from_bytes(f[p + 1:p + 4], 'big'); out.append(bytearray(f[p:p + 11 + n])); p += 11 + n + 4
        return f[:13], out
    _h, ta = _taguri(os.path.join(d44, 'a.flv')); _, tb = _taguri(os.path.join(d44, 'b.flv'))
    _fin = max(int.from_bytes(t[4:7], 'big') for t in ta) + 40
    live44 = bytearray(_h)
    for t in ta:
        live44 += t + len(t).to_bytes(4, 'big')
    for t in tb:
        if t[0] == 18:                                       # fără al doilea onMetaData, ca TikTok
            continue
        v = int.from_bytes(t[4:7], 'big') + _fin; t[4:7] = v.to_bytes(3, 'big')
        live44 += t + len(t).to_bytes(4, 'big')
    src44 = os.path.join(d44, 'TK_test_flv.mp4'); open(src44, 'wb').write(live44)       # ca la TikTok: al doilea antet la 20 s

    def erori(cale, ss, t=3):
        r = _sp.run(['ffmpeg', '-v', 'error', '-ss', str(ss), '-i', cale, '-t', str(t), '-an', '-f', 'null', '-'],
                    capture_output=True, text=True)
        return len([l for l in r.stderr.splitlines() if 'error' in l or 'Reference' in l])
    verifica(erori(src44, 5) == 0 and erori(src44, 30) > 20, 'testul reproduce problema: sărind peste schimbare ies cadre stricate')
    rep44 = os.path.join(d44, 'reparat.flv')
    comun.flv_cu_parametri(src44, rep44)
    _sp.run(['ffmpeg', '-v', 'error', '-y', '-i', rep44, '-c', 'copy', os.path.join(d44, 'brut.mp4')], check=True)
    verifica(erori(rep44, 30) == 0 and erori(os.path.join(d44, 'brut.mp4'), 30) == 0
             and erori(os.path.join(d44, 'brut.mp4'), 0, 40) == 0,
             'FLV-ul reparat (parametrii în fața fiecărui cadru-cheie) se taie curat oriunde, iar MP4-ul de după live nu mai are dungi')
    fel44 = os.path.join(d44, 'felie.flv')
    k44 = comun.flv_cu_parametri(src44, fel44, de_la=29.0, pana_la=34.0)
    verifica(27.5 <= k44 <= 29.0 and erori(fel44, 29.0 - k44) == 0 and os.path.getsize(fel44) < os.path.getsize(src44) / 4,
             'în timpul live-ului, tăierea ia doar felia de care are nevoie (cu parametrii buni): curată și mică')
    b44, ds44 = taie.sursa_curata(src44, 0.0, 29.0, 34.0, d44, 'x')
    verifica(b44 != src44 and abs(ds44 - k44) < 0.01 and taie.sursa_curata(os.path.join(d44, 'brut.mp4'), 0.0, 29, 34, d44, 'x')[0]
             == os.path.join(d44, 'brut.mp4'), 'tăierea folosește felia reparată doar pentru FLV; MP4-ul rămâne cum e')
    # după live: bucata FLV devine MP4 prin repararea de mai sus
    s44 = tempfile.mkdtemp()
    _shu.copy(src44, os.path.join(s44, 'TK_test_2026.12.10_23-04-36_flv.mp4'))
    _ff = (clipper.FFMPEG, comun.FFMPEG)
    clipper.FFMPEG = comun.FFMPEG = _shu.which('ffmpeg')
    p44 = cl.parti(s44)
    clipper.FFMPEG, comun.FFMPEG = _ff
    mp44 = os.path.join(s44, 'TK_test_2026.12.10_23-04-36.mp4')
    verifica(len(p44) == 1 and os.path.exists(mp44) and erori(mp44, 30) == 0 and erori(mp44, 0, 40) == 0
             and sorted(os.listdir(s44)) == ['TK_test_2026.12.10_23-04-36.mp4'],
             'la finalul live-ului, bucata FLV devine un MP4 curat peste schimbarea de rezoluție (fără fișiere rămase)')
    # în timpul live-ului: tăierea dintr-o bucată FLV trece prin felia reparată, apoi felia se șterge
    _shu.copy(src44, os.path.join(f42, 'TK_x_flv.mp4'))
    apeluri44, _orig = [], taie.flv_cu_parametri
    taie.flv_cu_parametri = lambda *a, **k: apeluri44.append(k) or _orig(*a, **k)
    taie.FFMPEG = _shu.which('ffmpeg')
    r44 = taie.randeaza(f42, {'fel': 'moment', 'nr': 4, 'titlu': 'Episodul 2 – Masa', 'start': 25.0, 'end': 33.0,
                              'segmente': [[25.0, 28.0], [30.0, 33.0]], 'sursa': 'TK_x', 'decalaj': 0.0}, lista=[])
    taie.flv_cu_parametri, taie.FFMPEG = _orig, _fv
    verifica(apeluri44 and 20 <= apeluri44[0]['de_la'] <= 25 and 33 <= apeluri44[0]['pana_la'] <= 37
             and abs(r44['durata'] - 6) < 0.6 and not glob.glob(os.path.join(f42, 'clipuri', '*_sursa.flv')),
             'în timpul live-ului, tăierea dintr-o bucată FLV ia felia reparată din jurul clipului și o șterge după')

    # 45. (11 dec.) la TikTok antetele au timpul 0, dar cadrele încep la 157,6 s; ffmpeg numără de la primul cadru
    def _flv(taguri, cale):
        out = bytearray(_h)
        for t in taguri:
            out += t + len(t).to_bytes(4, 'big')
        open(cale, 'wb').write(out)

    def _muta(t, d):
        t = bytearray(t); v = (int.from_bytes(t[4:7], 'big') | (t[7] << 24)) + d
        t[4:7] = (v & 0xFFFFFF).to_bytes(3, 'big'); t[7] = v >> 24; return t
    _seq = lambda t: t[0] in (8, 9) and len(t) > 12 and t[12] == 0
    _, ta2 = _taguri(os.path.join(d44, 'a.flv'))
    tarziu = os.path.join(d44, 'tarziu_flv.mp4')
    _flv([t if t[0] == 18 or _seq(t) else _muta(t, 157582) for t in ta2], tarziu)
    fel45 = os.path.join(d44, 'felie45.flv')
    k45 = comun.flv_cu_parametri(tarziu, fel45, de_la=10.0, pana_la=14.0)
    d45 = float(_sp.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', fel45],
                        capture_output=True, text=True).stdout.strip() or 0)
    verifica(k45 is not None and 8.0 <= k45 <= 10.0 and d45 >= 14.0 - k45,
             'felia se numără ca la ffmpeg, de la primul cadru (nu de la antete): la secunda 10 ia secunda 10, nu cu 157 s înainte')
    # ceasul sare înapoi în fișier (TikTok repornește timpul): felia nu se poate face sigur, se taie din fișierul întreg
    resetat = os.path.join(d44, 'resetat_flv.mp4')
    _flv([t for t in ta2] + [_muta(t, 5000) for t in ta2 if not (t[0] == 18 or _seq(t))], resetat)   # la 20 s, înapoi la 5 s
    verifica(comun.flv_cu_parametri(resetat, os.path.join(d44, 'felie_r.flv'), de_la=12.0, pana_la=30.0) is None,
             'dacă ceasul sare în fișier, felia nu se folosește (nu se mai blochează tăierea)')
    # 24 dec.: rezoluția se schimbă la 20 s, iar la 40 s ceasul sare înapoi la 35: felia nu se poate face, iar din fișierul
    # nereparat ies cadre gri (3 clipuri pierdute din live-ul de 11 ore al lui Claudiu Kis)
    _, tb2 = _taguri(os.path.join(d44, 'b.flv'))
    tb2 = [t for t in tb2 if t[0] != 18]
    gri = os.path.join(d44, 'gri_flv.mp4')
    _flv([t for t in ta2] + [_muta(t, 20000) for t in tb2] + [_muta(t, 35000) for t in tb2 if not _seq(t)], gri)
    verifica(comun.flv_cu_parametri(gri, os.path.join(d44, 'felie_g.flv'), de_la=36.0, pana_la=44.0) is None and erori(gri, 36.0) > 20,
             'testul reproduce cadrele gri: felia nu se poate face, iar fișierul nereparat se decodează greșit')
    bg, dg = taie.sursa_curata(gri, 0.0, 36.0, 44.0, d44, 'g')
    verifica(bg != gri and dg == 0.0 and erori(bg, 36.0) == 0,
             'când felia nu se poate face, tăierea merge din tot live-ul, dar cu parametrii reparați: fără cadre gri')
    _gb, taie.gb_liberi = taie.gb_liberi, lambda *a: 1.0
    verifica(taie.sursa_curata(resetat, 0.0, 12.0, 30.0, d44, 'r') == (resetat, 0.0)
             and not os.path.exists(os.path.join(d44, 'r_sursa.flv')), 'fără loc pe disc pentru copie, taie din fișierul întreg, ca înainte')
    taie.gb_liberi = _gb
    t45 = time.time()
    r45, _ = taie.ruleaza_montaj(['sleep', '20'], (), 'test', limita=1)
    verifica(r45.returncode != 0 and 'limita' in r45.stderr and time.time() - t45 < 10,
             'o tăiere care ține mult peste normal se oprește singură și nu mai ține pe loc coada')

# 46. (20 dec.) Lucian: pe Drive, în folderul Mioarei, ce am postat eu din live-urile ei (nu live-urile întregi), pe zile, 3 zile
comun.scrie_json(cale_cfg, {'creatori': [{'id': 'mioara46', 'nume': 'Mioara', 'conturi': ['mimishow22'], 'acord': True,
                                          'drive_postate': True, 'drive_folder': 'Mioara Show', 'drive_zile': 3},
                                         {'id': 'sonia46', 'nume': 'Sonia', 'conturi': ['soniaoficial22'], 'acord': True}]})
_drv46 = tempfile.mkdtemp(); rad46 = os.path.join(_drv46, 'My Drive'); os.makedirs(rad46)
banda.DRIVE_LOCAL = os.path.join(_drv46, 'asteapta'); _rad46 = banda.radacina_drive; banda.radacina_drive = lambda: rad46
postat46 = time.mktime((2026, 12, 20, 21, 15, 0, 0, 0, -1))
for id46, cr46 in (('x46m', 'mioara46'), ('x46s', 'sonia46'), ('x46n', 'necunoscut46')):
    os.makedirs(os.path.join(banda.PUBLICARE, id46))
    open(os.path.join(banda.PUBLICARE, id46, 'clip.mp4'), 'wb').write(b'clip postat ' + id46.encode())
    comun.scrie_json(os.path.join(banda.PUBLICARE, id46, 'info.json'),
                     {'stare': 'postat', 'creator': cr46, 'cont': 'borduratv', 'titlu': 'Gheorghe vede buretele: din sutien',
                      'episod': 93, 'postat_la': postat46})
os.makedirs(os.path.join(banda.PUBLICARE, 'x46p')); open(os.path.join(banda.PUBLICARE, 'x46p', 'clip.mp4'), 'wb').write(b'p')
comun.scrie_json(os.path.join(banda.PUBLICARE, 'x46p', 'info.json'),
                 {'stare': 'programat', 'creator': 'mioara46', 'cont': 'borduratv', 'titlu': 'încă neplecat', 'programat_pentru': postat46})
ba.publicari()
zi46 = os.path.join(rad46, 'Mioara Show', '2026-12-20')
verifica(os.path.isdir(zi46) and os.listdir(zi46) == ['21-15 - Ep. 93 - Gheorghe vede buretele din sutien.mp4']
         and open(os.path.join(zi46, os.listdir(zi46)[0]), 'rb').read() == b'clip postat x46m'
         and not os.path.exists(os.path.join(banda.PUBLICARE, 'x46m', 'clip.mp4'))
         and sorted(os.listdir(rad46)) == ['Mioara Show'],
         'clipul Mioarei, odată postat, ajunge pe Drive în „Mioara Show/<ziua postării>” cu ora și titlul în nume; '
         'clipurile altor creatori și cele încă neplecate nu')
for z in ('2026-12-17', 'Păstrate - nu se șterg'):
    os.makedirs(os.path.join(rad46, 'Mioara Show', z)); open(os.path.join(rad46, 'Mioara Show', z, 'x.mp4'), 'wb').write(b'x')
ba.curatat_drive = 0
ba.curata_drive(acum=postat46)
verifica(sorted(os.listdir(os.path.join(rad46, 'Mioara Show'))) == ['2026-12-20', 'Păstrate - nu se șterg'],
         'clipurile Mioarei se șterg de pe Drive după 3 zile; folderul „Păstrate - nu se șterg” rămâne mereu')
banda.radacina_drive = _rad46

# 47. (1 ian. 2027) Lucian: la Claudiu, și momente care se văd: dans, atmosferă incendiară, acțiune, meciuri cu alții care dansează
import clipper_api as capi  # noqa: E402
import clipper_dans as dans  # noqa: E402
import numpy as _np  # noqa: E402
_m47 = _np.full((120, 2), 0.8); _m47[30:75, 1] = 9.0; _m47[100, :] = 40.0      # vorbă, adversarul dansează 45 s, o tresărire
w47 = dans.ferestre(_m47, lambda i: 0.5, lambda i: False)
verifica(len(w47) == 1 and 25 <= w47[0]['i'] <= 50 and w47[0]['dreapta'] > 5 > w47[0]['stanga'],
         'mișcarea care ține (și doar într-o jumătate a ecranului, la un meci) e găsită; vorba și o singură tresărire nu')
rev47 = time.mktime((2026, 12, 31, 22, 10, 0, 0, 0, -1))
verifica(dans.ocazie({'creat': rev47}) == dans.ocazie({'creat': rev47 + 12 * 3600}) == 'Revelion 2027'
         and dans.ocazie({'creat': rev47 - 86400}) is None and dans.ocazie({'creat': rev47 + 3 * 86400}) is None,
         'un live din noaptea de 31 dec. sau din 1 ian. e „Revelion 2027”; cele dinainte și de după, nu')
cfg47 = {'postare_automata': 'hibrid', 'creatori': [
    {'id': 'claudiu47', 'nume': 'Claudiu Kis', 'conturi': ['claudiukis47', 'claudiukisb'], 'cont_postare': 'pagina', 'acord': True, 'tip': 'momente', 'dans': True},
    {'id': 'alt47', 'nume': 'Alt', 'conturi': ['alt47'], 'cont_postare': 'pagina', 'acord': True, 'tip': 'momente'}]}
comun.scrie_json(cale_cfg, cfg47); ba.c = comun.cfg()


def live47(nume, cont, creator, creat, etapa='inregistrare'):
    """Un live în curs, de 20 de minute, fără nicio vorbă transcrisă (muzică), cu 2 ferestre vii găsite pe imagine."""
    fo = os.path.join(comun.LIVE, nume); os.makedirs(os.path.join(fo, 'dans'))
    stem = 'TK_' + cont + time.strftime('_%Y.%m.%d_%H-%M-%S', time.localtime(creat))
    open(os.path.join(fo, stem + '_flv.mp4'), 'wb').write(b'x')
    comun.scrie_json(os.path.join(fo, 'sesiune.json'), {'cont': cont, 'creator': creator, 'creat': creat, 'etapa': etapa})
    comun.scrie_json(os.path.join(fo, 'transcriere_live.json'), {'parti': {stem: {'pana_la': 1200.0, 'segmente': []}}})
    cand = [{'start': s, 'end': s + 30.0, 'scor': sc, 'miscare': 9.0, 'ritm': 0.6, 'stanga': 8.0, 'dreapta': 9.0, 'chat': True,
             'plansa': f'dans/{int(s):06d}.jpg'} for s, sc in ((300.0, 12.0), (700.0, 15.0))]
    for x in cand:
        open(os.path.join(fo, x['plansa']), 'wb').write(b'JPG' + x['plansa'].encode())
    comun.scrie_json(os.path.join(fo, 'dans.json'), {'pana_la': 1200.0, 'candidati': cand})
    return fo


f47 = live47('2026-12-31_22-10_claudiukis47', 'claudiukis47', 'claudiu47', rev47)
t47 = open(an.pregateste_live(f47), encoding='utf-8').read()
verifica('Planșa 1: `dans/000300.jpg`' in t47 and 'Planșa 2: `dans/000700.jpg`' in t47 and 'Revelion 2027' in t47 and '#revelion2027' in t47
         and 'cel mult 4, peste limita' in t47, 'live doar cu muzică: cererea pleacă oricum, cu planșele și cu „Revelion 2027”')
falt = live47('2026-12-31_22-10_alt47', 'alt47', 'alt47', rev47)
verifica(an.pregateste_live(falt) is None, 'la creatorii fără `dans` în profil nu se schimbă nimic')
cerut47 = []
_intr47, capi.claude_api.intreaba = capi.claude_api.intreaba, lambda model, continut, **k: cerut47.append(continut) or (json.dumps(
    {'apeluri': [], 'gata_pana_la': 1200, 'momente': [
        {'start': 702, 'end': 728, 'tip': 'dans', 'scor': 9, 'titlu': 'Dansează amândoi de Revelion 2027 🔥', 'varf': 710, 'sunete': [{'t': 711, 'fel': 'ras'}],
         'ce_se_vede': 'Claudiu și adversara lui dansează în același timp', 'descriere': 'd', 'hashtaguri': ['#revelion2027']},
        {'start': 300, 'end': 325, 'tip': 'dans', 'scor': 6, 'titlu': 'Se plimbă', 'descriere': 'd', 'hashtaguri': []}]}), {})
capi.analizeaza_cererea(os.path.join(f47, 'cerere_live.md'), os.path.join(f47, 'analiza_live.json'))
capi.claude_api.intreaba = _intr47
bl47 = cerut47[0]
verifica([b['type'] for b in bl47] == ['text', 'image', 'text', 'image', 'text'] and bl47[2]['text'] == 'Planșa 2:' and bl47[4]['text'] == t47,
         'analiza primește planșele ca imagini, numerotate, odată cu cererea')
_c47, cl47, _p47 = an.plan_live(f47)
lis47 = an.cuvinte(tr((703.0, 'hai toată lumea'), (724.0, 'la mulți ani')))      # între ele, 20 s doar cu muzică
verifica([c['titlu'] for c in cl47] == ['Dansează amândoi de Revelion 2027 🔥'] and cl47[0]['varf'] is None and cl47[0]['sunete'] == []
         and taie.bucati_clip(cl47[0], lis47) == [[702.0, 728.0]] and len(taie.bucati_clip(dict(cl47[0], tip='amuzant'), lis47)) > 1,
         'dansul bun se taie dintr-o bucată (fără scos „tăcerile” din muzică), fără zoom și efecte; cel slab nu se taie')
L47 = comun.citeste_json(os.path.join(f47, 'live_stare.json'))
s47 = comun.citeste_json(os.path.join(f47, 'sesiune.json'))
verifica(an.momente_ramase(s47, f47, L47) == (an.momente_max(s47), 3), 'dansul are locurile lui (4 pe live), nu le ia pe ale momentelor obișnuite')
verifica(dans.cerere(f47, s47, 1e12, 3) == [], 'o planșă deja judecată nu se mai trimite')
comun.scrie_json(os.path.join(f47, 'live_stare.json'), dict(L47, runde=0))
verifica(len(dans.planse(f47, '\n'.join(dans.cerere(f47, s47, 1e12, 3)))) == 2, 'o cerere rămasă fără răspuns: planșele ei intră și în următoarea')
comun.scrie_json(os.path.join(f47, 'live_stare.json'), L47)
c47 = os.path.join(f47, 'clip47.mp4'); open(c47, 'wb').write(b'v')
video.clear()
ok47 = ba.livreaza(f47, s47, cl47[0], 'moment01', {'fisier': c47, 'telegram': c47, 'durata': 26.0, 'clip': cl47[0]}, [], [])
id47 = banda.id_clip(f47, 'moment01')
verifica(ok47 is True and len(video) == 1 and 'Ce se vede: Claudiu și adversara' in str(video[0]) and comun.citeste_json(banda.REGISTRU)[id47]['stare'] == 'trimis'
         and not os.path.exists(os.path.join(banda.VIZUAL, id47 + '.json')) and not ba.postez_singur(comun.creator_al(ident='claudiu47'), cl47[0]),
         'dansul vine pe Telegram cu „ce se vede” și așteaptă butonul lui Lucian, chiar și cu postarea hibridă pornită')

# 47a. montajul „POV: tot TikTok-ul de Revelion” (Lucian, 1 ian.): doar la finalul live-ului, din bucăți scurte
verifica('POV: tot TikTok-ul' not in t47 and 'empatizează' in t47, 'în timpul live-ului nu se cere montajul (live-ul nu e întreg), doar tonul')
open(os.path.join(f47, 'prioritar'), 'w', encoding='utf-8').write('x\nRevelion\n')
fin47 = '\n'.join(dans.cerere(f47, s47, 1e12, 10, final=True))
verifica('POV: tot TikTok-ul de Revelion 2027' in fin47 and len(dans.planse(f47, fin47)) == 2,
         'după live, cererea are montajul POV și toate planșele din nou, ca montajul să poată lua din toată noaptea')
pov47, _ = an.planifica(tr((10.0, 'la mulți ani')), {'momente': [{'start': 10, 'end': 500, 'tip': 'pov', 'scor': 9, 'titlu': 'POV: tot TikTok-ul de Revelion 2027 😂',
                        'segmente': [[10, 14], [300, 305], [495, 500]]}]}, prag=8, vazute_max=4)
pov47[0]['bipuri'] = [[301.0, 302.0]]
fac47, _ms, _rn = [], taie.monteaza_simplu, taie._randeaza
mont47 = os.path.join(f47, 'clipuri', 'mont.mp4'); os.makedirs(os.path.dirname(mont47), exist_ok=True); open(mont47, 'wb').write(b'm')
open(os.path.join(f47, 'brut.mp4'), 'wb').write(b'nu e flv')
taie.monteaza_simplu = lambda clip, *a: fac47.append(clip['segmente']) or {'fisier': mont47, 'durata': 14.0}
taie._randeaza = lambda folder, clip, *a, **k: fac47.append((clip, k)) or {'fisier': 'x'}
taie.randeaza(f47, pov47[0], None, True, [], 'Claudiu Kis')
taie.monteaza_simplu, taie._randeaza = _ms, _rn
verifica(fac47[0] == [[10.0, 14.0], [300.0, 305.0], [495.0, 500.0]] and (fac47[1][0]['start'], fac47[1][0]['end']) == (0.0, 14.0)
         and fac47[1][0]['bipuri'] == [[5.0, 6.0]] and fac47[1][1]['marca'] == 'Claudiu Kis' and not os.path.exists(mont47),
         'montajul POV: bucățile se lipesc întâi, apoi clipul paginii se face din ele, cu bipurile mutate la locul lor')

# 47b. pornirea, o singură dată: profilul lui Claudiu și live-ul de Revelion încă pe Mini
for x in (f47, falt):
    _shu.rmtree(x)
del cfg47['creatori'][0]['dans']; comun.scrie_json(cale_cfg, cfg47)
g47 = live47('2026-12-31_23-00_claudiukis47', 'claudiukis47', 'claudiu47', rev47, etapa='trimis')
os.rename(glob.glob(os.path.join(g47, 'TK_*'))[0], os.path.join(g47, 'brut.mp4'))
open(os.path.join(g47, 'analiza.json'), 'w').write('{}'); open(os.path.join(g47, 'cerere_analiza.md'), 'w').write('x')
comun.scrie_json(os.path.join(g47, 'clipuri.json'), {'moment03': {'clip': {'fel': 'moment', 'nr': 3, 'start': 50, 'end': 80}}})
a47 = live47('2026-12-30_20-00_claudiukis47', 'claudiukis47', 'claudiu47', rev47 - 90000, etapa='trimis')
_tr47, mes47 = dans.trimite, []; dans.trimite = lambda t, **k: mes47.append(t)
dans.porneste()
cf47 = comun.citeste_json(cale_cfg)
verifica(cf47['creatori'][0]['dans'] is True and 'dans' not in cf47['creatori'][1] and cf47['postare_automata'] == 'hibrid'
         and glob.glob(cale_cfg + '.inainte-de-dans*'), 'pornirea pune `dans` doar la Claudiu și păstrează o copie a configurației')
Lg47 = comun.citeste_json(os.path.join(g47, 'live_stare.json'))
verifica(comun.citeste_json(os.path.join(g47, 'sesiune.json'))['etapa'] == 'inregistrat' and Lg47['momente'] == 3 and an.prioritar(g47)
         and 'secundele 50–80' in an.ce_cauta_lucian(g47)[0] and not os.path.exists(os.path.join(g47, 'analiza.json'))
         and comun.citeste_json(os.path.join(a47, 'sesiune.json'))['etapa'] == 'trimis' and '31.12, ora 23:00' in mes47[0],
         'live-ul de Revelion încă pe Mini se reia cu căutarea pe imagine (clipurile noi primesc numere noi); celelalte rămân cum sunt')
mes47.clear(); dans.porneste()
verifica(mes47 == [], 'pornirea rulează o singură dată')
os.remove(dans.PORNIT); _shu.rmtree(g47)
comun.jurnal('2026-12-31_23-00_claudiukis47: sesiune încheiată, 3 h 05 min, 2.1 GB', cale=dans.JURNAL)
dans.porneste()
verifica('nu mai e pe Mac mini' in mes47[0] and '31.12, ora 23:00 (3 h 05 min)' in mes47[0] and 'LIVE recordings' in mes47[0],
         'dacă înregistrarea de Revelion s-a șters deja, Lucian află asta și ce poate cere de la Claudiu')
dans.trimite = _tr47
_shu.rmtree(a47)

# 47c. cu ffmpeg adevărat: dintr-un live în curs (FLV), partea în care se mișcă cineva e găsită și primește planșă
if _shu.which('ffmpeg'):
    import clipper_transcrie as ct47  # noqa: E402
    cfg47['creatori'][0]['dans'] = True; comun.scrie_json(cale_cfg, cfg47)
    _ff47 = (dans.FFMPEG, ct47.FFMPEG); dans.FFMPEG = ct47.FFMPEG = _shu.which('ffmpeg')
    f48 = os.path.join(comun.LIVE, '2027-01-01_00-30_claudiukis47'); os.makedirs(f48)
    start48 = time.time() - 120
    sursa48 = os.path.join(f48, 'TK_claudiukis47' + time.strftime('_%Y.%m.%d_%H-%M-%S', time.localtime(start48)) + '_flv.mp4')
    _sp.run([dans.FFMPEG, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=gray:s=144x256:r=15:d=100', '-f', 'lavfi', '-i', 'color=white:s=50x120:r=15:d=100',
             '-f', 'lavfi', '-i', "aevalsrc='0.6*sin(2*PI*60*t)*exp(-9*mod(t,0.5))':s=16000:d=100", '-filter_complex',
             "[0:v][1:v]overlay=x='47+if(between(t,50,90),40*sin(2*PI*t),0)':y='90+if(between(t,50,90),25*abs(sin(4*PI*t)),0)'[v]",
             '-map', '[v]', '-map', '2:a', '-c:v', 'libx264', '-preset', 'ultrafast', '-g', '30', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-f', 'flv', sursa48], check=True)
    comun.scrie_json(os.path.join(f48, 'sesiune.json'), {'cont': 'claudiukis47', 'creator': 'claudiu47', 'creat': start48, 'etapa': 'inregistrare'})
    _min47, dans.BUCATA_LIVE_MIN = dans.BUCATA_LIVE_MIN, 60
    dans.cauta_live(f48)
    D48 = dans.stare(f48)
    verifica(len(D48['candidati']) == 1 and 45 <= D48['candidati'][0]['start'] <= 60 and D48['candidati'][0]['ritm'] > 0.5
             and os.path.getsize(os.path.join(f48, D48['candidati'][0]['plansa'])) > 1000 and not os.path.exists(os.path.join(f48, 'dans', 'felie.flv')),
             'ffmpeg adevărat: din live-ul în curs iese doar fereastra în care se dansează, cu planșa ei')
    nr48 = len(D48['candidati']); dans.cauta_live(f48)
    verifica(len(dans.stare(f48)['candidati']) == nr48, 'ce a fost căutat o dată nu se mai caută')
    dans.BUCATA_LIVE_MIN = _min47; dans.FFMPEG, ct47.FFMPEG = _ff47
    _shu.rmtree(f48)

print(f'\n{reusite} verificări trecute')
