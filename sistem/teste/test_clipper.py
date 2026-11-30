# Teste pentru Clipperul TikTok: partea care nu are nevoie de ffmpeg, Whisper sau TikTok.
# Verifică ce contează pentru oameni: datele private ajung la bip (și ies din subtitrări), apelurile nesigure se sar,
# deciziile din Telegram duc clipul unde trebuie, episoadele rămân numerotate la rând.
# Rulare: python3 teste/test_clipper.py (Python 3.9+, doar biblioteca standard)
import json, os, sys, tempfile, time

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AICI, '..'))
DATE, ACASA = tempfile.mkdtemp(), tempfile.mkdtemp()
os.environ.update(CLIPPER_DATE=DATE, CLIPPER_ACASA=ACASA, SISTEM_ACASA=tempfile.mkdtemp())

import clipper_analiza as an  # noqa: E402
import clipper_banda as banda  # noqa: E402
import clipper_comun as comun  # noqa: E402
import clipper_taie as taie  # noqa: E402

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

# 4. planul: bipuri unde trebuie, apelul nesigur se sare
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
verifica(c[('apel', 2)]['sari'] and 'nu găsesc' in c[('apel', 2)]['sari'], 'Vasile: locul de muncă nu se regăsește exact → apelul se sare (nu riscăm)')
verifica(c[('apel', 3)]['sari'] == 'pare minor', 'apel marcat nesigur de analiză → se sare, cu motivul')
verifica(c[('moment', 1)]['bipuri'] == [] or all(b[0] >= 38 for b in c[('moment', 1)]['bipuri']), 'momentul din apelul lui Dorel moștenește doar bipurile din intervalul lui')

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

# 7. textul postării și identificatorul butoanelor
verifica(banda.text_postare({'titlu': 'Dorel îi cere mâna 💍', 'descriere': 'Ce a urmat…', 'hashtaguri': ['mioara', '#farsa']}, 12)
         == 'Ep. 12 · Dorel îi cere mâna 💍\n\nCe a urmat…\n\n#mioara #farsa', 'textul TikTok: numărul episodului, titlul, descrierea, hashtagurile')
i = banda.id_clip('/x/live/2026-11-30_21-04_contul_creatorului', 'apel03')
verifica(i == '202611302104-apel03' and len(f'clip:p:{i}') <= 64, 'id-ul clipului încape în butonul Telegram (≤ 64 de octeți)')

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
comun.scrie_json(os.path.join(comun.DECIZII, IM + '.json'), {'decizie': 'posteaza'})
b.decizii()
info = comun.citeste_json(os.path.join(banda.PUBLICARE, IM, 'info.json'))
verifica(info['stare'] == 'aprobat' and info['cont'] == 'mioarashowfp' and info['episod'] is None and os.path.exists(info['fisier']),
         'momentul aprobat intră în coada de postare, pe contul nou, fără număr de episod')
comun.scrie_json(os.path.join(comun.DECIZII, I1 + '.json'), {'decizie': 'posteaza'})
b.decizii()
verifica(comun.citeste_json(banda.REGISTRU)[I1]['stare'] == 'aruncat', 'un buton apăsat după decizie nu mai schimbă nimic')

# 9. rezultatul postării ajunge pe Telegram o singură dată
info.update(stare='postat', link='https://www.tiktok.com/@mioarashowfp/video/9')
comun.scrie_json(os.path.join(banda.PUBLICARE, IM, 'info.json'), info)
b.publicari()
b.publicari()
verifica(len([m for m in mesaje if m.startswith('✅ Postat')]) == 1 and 'video/9' in mesaje[-1], 'postarea reușită se anunță o dată, cu linkul')

print(f'\n{reusite} verificări trecute')
