#!/usr/bin/env python3
# Studioul Sofiei (clipurile de numerologie „Sofia's Spiritual Journey”) pe Mac mini: instalarea și testul de randare.
# Pachetul (codul de randare, cadrele desenate, vocea și mixajul clipului v3) stă în depozitul novaria-date,
# în sofia/pachet/ (în afara folderului sistem/, deci actualizarea automată nu-l atinge). Amprenta lui SHA-256 e fixată
# aici: un pachet cu altă amprentă nu se despachetează.
# Randarea folosește mediul Python al Clipperului (Pillow, numpy) și ffmpeg-ul lui (encodare hardware Apple), cu
# prioritatea Sistemului AI (nice 10, sub clipper), dar fără frâna de fundal. Nu postează nimic: clipul rămâne în
# ~/SofiaStudio/out, iar pe Telegram vine o previzualizare.
import hashlib, json, os, re, subprocess, tarfile, time

import clipper_comun as cc

STUDIO = os.path.expanduser(os.environ.get('SOFIA_ACASA', '~/SofiaStudio'))
PACHET_URL = os.environ.get('SOFIA_PACHET_URL', 'https://raw.githubusercontent.com/birouvanzaribragadiru-glitch/novaria-date/main/'
                                                'sofia/pachet/sofia_studio_v3.tar')
PACHET_SHA256 = os.environ.get('SOFIA_PACHET_SHA256', 'aac783edf7994226148c9d683a90625555f6542628c69015e26a64ffb8697664')
CLIP = os.path.join(STUDIO, 'out', 'sofia_2dec_v3.mp4')
COMANDA = ['clip_2dec_v3.py', '--fara-sunet', '--videotoolbox']   # mixajul e deja făcut, în pachet


def instaleaza():
    """Descarcă și despachetează pachetul, o singură dată. Întoarce None când e instalat, altfel motivul."""
    semn = os.path.join(STUDIO, '.pachet')
    if os.path.exists(semn) and open(semn).read().strip() == PACHET_SHA256:
        return None
    os.makedirs(STUDIO, exist_ok=True)
    tmp = os.path.join(STUDIO, '.pachet.tar')
    try:
        r = subprocess.run(['curl', '-fsSL', '-m', '900', '-o', tmp, PACHET_URL], capture_output=True, timeout=960)
    except (OSError, subprocess.TimeoutExpired):
        r = None
    if not r or r.returncode != 0 or not os.path.exists(tmp):
        return 'nu s-a putut descărca pachetul studioului'
    h = hashlib.sha256()
    with open(tmp, 'rb') as f:
        for bucata in iter(lambda: f.read(1 << 20), b''):
            h.update(bucata)
    if h.hexdigest() != PACHET_SHA256:
        os.remove(tmp)
        return 'pachetul descărcat nu e cel așteptat (SHA-256 diferit); nu l-am despachetat'
    with tarfile.open(tmp) as t:
        membri = t.getmembers()
        for m in membri:
            if m.name.startswith('/') or '..' in m.name.split('/') or not (m.isfile() or m.isdir()):
                os.remove(tmp)
                return f'pachetul conține o cale nepermisă ({m.name}); nu l-am despachetat'
        t.extractall(STUDIO, members=membri)
    os.remove(tmp)
    for m in membri:                                      # sunetul vine comprimat fără pierderi (FLAC); randarea citește WAV
        if m.isfile() and m.name.endswith('.flac'):
            f = os.path.join(STUDIO, m.name)
            try:
                r = subprocess.run([cc.FFMPEG, '-v', 'error', '-y', '-i', f, '-c:a', 'pcm_s16le', f[:-5] + '.wav'],
                                   capture_output=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired):
                r = None
            if not r or r.returncode != 0:
                return f'nu am putut pregăti sunetul {m.name}'
    open(semn, 'w').write(PACHET_SHA256)
    return None


def rss_arbore_mb(pid):
    """Memoria (RSS) a procesului și a copiilor lui (randarea + ffmpeg), în MB."""
    try:
        out = subprocess.run(['ps', '-axo', 'pid=,ppid=,rss='], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    copii, rss = {}, {}
    for rand in out.splitlines():
        p = rand.split()
        if len(p) == 3 and all(x.isdigit() for x in p):
            copii.setdefault(int(p[1]), []).append(int(p[0]))
            rss[int(p[0])] = int(p[2])
    total, coada = 0, [pid]
    while coada:
        x = coada.pop()
        total += rss.get(x, 0)
        coada += copii.get(x, [])
    return total // 1024


def swap_mb():
    """Swap folosit acum pe Mac (0 dacă nu se poate citi)."""
    try:
        out = subprocess.run(['sysctl', '-n', 'vm.swapusage'], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r'used = ([\d.]+)M', out)
        return float(m.group(1)) if m else 0.0
    except (OSError, subprocess.TimeoutExpired):
        return 0.0


def ce_face_clipperul():
    try:
        st = json.load(open(cc.STARE, encoding='utf-8'))
    except (OSError, ValueError):
        return 'nu i-am găsit starea'
    inreg = sorted((st.get('inregistrari') or {}).keys())
    return ('înregistra ' + ', '.join('@' + c for c in inreg)) if inreg else 'nu înregistra niciun live'


def ruleaza_test(pas=2.0):
    """Randează clipul v3 o dată și măsoară timpul, memoria și swap-ul."""
    for x in (cc.PYTHON, cc.FFMPEG):
        if not os.path.exists(x):
            return {'eroare': f'lipsește {x} (mediul Clipperului)'}
    motiv = instaleaza()
    if motiv:
        return {'eroare': motiv}
    if os.path.exists(CLIP):
        os.remove(CLIP)
    clipper = ce_face_clipperul()
    swap0 = swap_mb()
    varf, swap_varf = 0, swap0
    t0 = time.time()
    with open(os.path.join(STUDIO, 'test_randare.log'), 'w') as jurnal:
        p = subprocess.Popen([cc.PYTHON] + COMANDA, cwd=STUDIO, stdout=jurnal, stderr=subprocess.STDOUT,
                             env=dict(os.environ, FFMPEG=cc.FFMPEG))
        cc.scoate_din_fundal(p.pid)                       # păstrează nice 10 de la Sistemul AI (sub clipper), dar fără frâna de
                                                          # fundal a jobului launchd (doar nucleele eficiente), ca timpul să fie real
        while p.poll() is None:
            varf, swap_varf = max(varf, rss_arbore_mb(p.pid)), max(swap_varf, swap_mb())
            time.sleep(pas)
    secunde = time.time() - t0
    if p.returncode != 0 or not os.path.exists(CLIP):
        coada = open(os.path.join(STUDIO, 'test_randare.log'), encoding='utf-8', errors='replace').read()[-400:]
        return {'eroare': f'randarea a ieșit cu {p.returncode}: {coada}'}
    return {'secunde': round(secunde), 'durata_clip': cc.durata(CLIP), 'ram_mb': varf, 'swap_mb': round(swap_varf - swap0),
            'mb': round(os.path.getsize(CLIP) / 1024 ** 2), 'clipper': clipper}


def mm_ss(s):
    s = int(round(s or 0))
    return f'{s // 60} min {s % 60:02d} s'


def zec(x):
    return f'{x:.1f}'.replace('.', ',')


def mesaj(r):
    if r.get('eroare'):
        return f"⚠️ Testul studioului Sofiei n-a mers: {r['eroare']}"
    clip = r.get('durata_clip') or 0
    return (f"🎬 Studioul Sofiei pe Mac mini: clipul v3 ({mm_ss(clip)}, 1080×1920) s-a randat în {mm_ss(r['secunde'])}"
            + (f" ({zec(r['secunde'] / clip)}× durata clipului)" if clip else '') + '.\n'
            f"Memorie: vârf {zec(r['ram_mb'] / 1024)} GB (randare + ffmpeg); swap {r['swap_mb']:+d} MB.\n"
            f"Clipperul, la pornirea testului: {r['clipper']}.\n"
            f"Fișierul: ~/SofiaStudio/out/sofia_2dec_v3.mp4 ({r['mb']} MB). Nu s-a postat nimic.")


def test_si_raport():
    """Testul complet: randare, apoi raportul pe Telegram, cu o previzualizare a clipului."""
    r = ruleaza_test()
    text = mesaj(r)
    if r.get('eroare'):
        cc.trimite(text)
        return r
    mic = os.path.join(STUDIO, 'out', 'previzualizare.mp4')      # sub 50 MB, cât primește botul
    try:
        subprocess.run([cc.FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-i', CLIP, '-vf', 'scale=720:1280',
                        '-c:v', 'h264_videotoolbox', '-b:v', '2200k', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', mic],
                       capture_output=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if not (os.path.exists(mic) and cc.trimite_video(mic, text + '\n(Previzualizare 720p.)', sunet=False)):
        cc.trimite(text)
    return r
