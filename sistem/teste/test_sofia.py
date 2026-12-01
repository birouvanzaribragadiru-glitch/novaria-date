# Teste pentru studioul Sofiei (sofia.py): instalarea pachetului și testul de randare, cu un Python și un ffmpeg falși.
# Comportamentul verificat: ce se despachetează (sau nu), ce mesaj primește Lucian și cu ce clip.
import ast, hashlib, importlib, io, json, os, shutil, stat, sys, tarfile, tempfile

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AICI, '..'))
ast.parse(open(os.path.join(AICI, '..', 'sofia.py')).read(), feature_version=(3, 9))   # merge pe Python-ul de pe Mac (3.9)

TMP = tempfile.mkdtemp()
STUDIO, CLIPPER, DATE, SISTEM = (os.path.join(TMP, x) for x in ('studio', 'clipper', 'date', 'sistem'))
for d in (CLIPPER + '/env/bin', CLIPPER + '/bin', DATE, SISTEM):
    os.makedirs(d)
json.dump({'telegram_token': 'x', 'telegram_chat_id': '42'}, open(os.path.join(SISTEM, 'config.json'), 'w'))
json.dump({'inregistrari': {'mioara': {'de_la': 1}}}, open(os.path.join(DATE, 'stare_clipper.json'), 'w'))


def script(cale, cod):
    open(cale, 'w').write('#!/bin/sh\n' + cod)
    os.chmod(cale, os.stat(cale).st_mode | stat.S_IEXEC)


# Python-ul fals al Clipperului: „randează” scriind clipul (sau cade, dacă există fișierul cade.txt)
script(CLIPPER + '/env/bin/python', 'if [ -f cade.txt ]; then echo "Traceback: PIL lipsește"; exit 1; fi\n'
       'echo "$@" > argumente.txt; echo "$FFMPEG" > ffmpeg.txt; mkdir -p out; echo video > out/sofia_2dec_v3.mp4\n')
# ffmpeg fals: „-i fișier” fără ieșire → antetul (durata, dimensiunea); altfel scrie ultimul argument
script(CLIPPER + '/bin/ffmpeg', 'for a; do prev="$last"; last="$a"; done\n'
       'if [ "$prev" = "-i" ]; then echo "  Duration: 00:01:56.70, bitrate: 1 kb/s" >&2;'
       ' echo "  Stream #0:0: Video: h264, yuv420p, 1080x1920, 30 fps" >&2; exit 1; fi\necho x > "$last"\n')

def pachet(nume, fisiere):
    cale = os.path.join(TMP, nume)
    with tarfile.open(cale, 'w') as t:
        for n, cod in fisiere.items():
            i = tarfile.TarInfo(n); i.size = len(cod); t.addfile(i, io.BytesIO(cod))
    return cale, hashlib.sha256(open(cale, 'rb').read()).hexdigest()

def incarca(url, sha):
    os.environ.update(SOFIA_ACASA=STUDIO, SOFIA_PACHET_URL='file://' + url, SOFIA_PACHET_SHA256=sha,
                      CLIPPER_ACASA=CLIPPER, CLIPPER_DATE=DATE, SISTEM_ACASA=SISTEM)
    import clipper_comun, sofia
    importlib.reload(clipper_comun); importlib.reload(sofia)
    trimise = []
    sofia.cc._curl_telegram = lambda metoda, campuri, fisiere=None, timeout=60: (trimise.append((metoda, campuri, fisiere)) or {'ok': True, 'result': {'message_id': 7}})
    return sofia, trimise

reusite = 0
def verifica(conditie, ce):
    global reusite
    if not conditie:
        print('PICAT:', ce); sys.exit(1)
    reusite += 1; print('ok  ', ce)

bun, sha_bun = pachet('bun.tar', {'clip_2dec_v3.py': b'# randarea\n', 'build/sofia/bg.png': b'png', 'audio_v3/voice.flac': b'flac'})

# 1. pachet cu altă amprentă → nimic despachetat
sofia, trimise = incarca(bun, '0' * 64)
verifica('SHA-256' in sofia.instaleaza() and not os.path.exists(os.path.join(STUDIO, 'clip_2dec_v3.py')), 'pachet cu alt SHA-256 → refuzat, nimic despachetat')
# 2. pachet cu o cale care iese din folder → refuzat
rau, sha_rau = pachet('rau.tar', {'../afara.py': b'x'})
sofia, trimise = incarca(rau, sha_rau)
verifica('nepermisă' in sofia.instaleaza() and not os.path.exists(os.path.join(TMP, 'afara.py')), 'pachet cu „../” → refuzat, nimic scris în afara studioului')
# 3. pachetul bun → despachetat o singură dată
sofia, trimise = incarca(bun, sha_bun)
verifica(sofia.instaleaza() is None and open(os.path.join(STUDIO, 'build/sofia/bg.png')).read() == 'png'
         and os.path.exists(os.path.join(STUDIO, 'audio_v3/voice.wav')), 'pachetul bun → despachetat în studio, sunetul FLAC făcut WAV')
os.remove(bun)
verifica(sofia.instaleaza() is None, 'deja instalat → nu-l mai descarcă')
# 4. randarea merge → raport cu timpul, memoria și clipul, pe Telegram ca video
r = sofia.test_si_raport()
verifica(r.get('secunde') is not None and r['durata_clip'] == 116.7 and r['clipper'] == 'înregistra @mioara', 'randarea reușită → timp, durata clipului, ce făcea clipperul')
arg = open(os.path.join(STUDIO, 'argumente.txt')).read().split()
verifica(arg == ['clip_2dec_v3.py', '--fara-sunet', '--videotoolbox'] and open(os.path.join(STUDIO, 'ffmpeg.txt')).read().strip() == CLIPPER + '/bin/ffmpeg',
         'randează cu mixajul din pachet, encodare hardware și ffmpeg-ul clipperului')
verifica(len(trimise) == 1 and trimise[0][0] == 'sendVideo' and trimise[0][2]['video'].endswith('previzualizare.mp4'), 'trimite un singur mesaj: previzualizarea clipului')
text = trimise[0][1]['caption']
verifica('s-a randat în' in text and '1 min 57 s' in text and 'Nu s-a postat nimic' in text and 'GB' in text, 'mesajul spune timpul, durata, memoria și că nu s-a postat nimic')
# 5. randarea cade → un mesaj cu eroarea, fără video
open(os.path.join(STUDIO, 'cade.txt'), 'w').write('1')
trimise.clear()
r = sofia.test_si_raport()
verifica('PIL lipsește' in r.get('eroare', '') and len(trimise) == 1 and trimise[0][0] == 'sendMessage' and 'n-a mers' in trimise[0][1]['text'],
         'randarea căzută → un singur mesaj cu motivul (ultimele rânduri din jurnal)')

print(f'\n{reusite} verificări trecute')
shutil.rmtree(TMP)
