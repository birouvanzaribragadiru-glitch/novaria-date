"""Clipul zilnic al Sofiei, făcut de sarcina programată Claude (vezi SARCINA_ZILNICA.md), pas cu pas:

  python3 zilnic.py pregatire          -> unelte, fonturi, sunete și cadrele Sofiei din pachet/sofia_zilnic.tar
  python3 zilnic.py tinta              -> zilele de făcut (mâine..peste 3 zile, fără zile/<data>.livrat) și ce s-a promis
  python3 zilnic.py valideaza <data>   -> verifică zile/<data>.json (structură, numere, ancore, lungimi, ton)
  python3 zilnic.py cuvinte <data> <words.json de la Scribe>  -> audio_zile/<data>/words.json
  python3 zilnic.py randeaza <data>    -> out/sofia_<data>.mp4 + verificări + out/foaie_<data>.png (cadre de privit)
  python3 zilnic.py livreaza <data>    -> manifestul și bucățile (<25 MB) în /mnt/user-data/outputs/de_postat/<data>/
  python3 zilnic.py compara <data> <clip de pe Mini, adus înapoi>  -> același video și audio decodat?
  python3 zilnic.py marcheaza <data>   -> zile/<data>.livrat (ziua nu mai e făcută a doua oară)
  python3 zilnic.py publica <data>     -> release-ul GitHub „sofia-<data>” (clipul + manifestul); Mac mini-ul îl ia de acolo

Numerele zilei le calculează codul (zi.numere), nu AI-ul; validatorul le compară cu ce scrie în text.
"""
import datetime, glob, hashlib, json, os, re, shutil, subprocess, sys, tarfile
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
FUS = ZoneInfo("Europe/Bucharest")
PACHET = os.path.join(ROOT, "pachet", "sofia_zilnic.tar")
PACHET_SHA256 = "50ee28ca863051c524bcecc89a99fcc27c31a23fcf213c3e524c5c31d2f45274"
IESIRE = "/mnt/user-data/outputs/de_postat"
BUCATA = 24_000_000                          # puntea spre Mac mini primește cel mult 25 MB pe fișier
ORA_POSTARII = 20                            # ora României, în ziua dinaintea datei clipului
VOCE = dict(voice_id="ZeAKNwnCUSUXxwxcIW97", model_id="eleven_v4")   # Lamashtu, aceeași voce în fiecare zi


def zi_mod():
    sys.path.insert(0, ROOT)
    import zi
    return zi


FORMAT_NOU = 4                               # formatul zilelor noi: 4 (~62 s, două tempouri, zi4.py), aprobat de Lucian pe 8 dec. 2026


def sablon(z):
    """Șablonul după care se face ziua: formatul 4 (zi4.py) sau cel vechi (zi.py), după câmpul „format” din text."""
    sys.path.insert(0, ROOT)
    if z.get("format") == 4:
        import zi4
        return zi4
    return zi_mod()


# ------------------------------------------------------------ pregătirea mediului (sesiune nouă, de la zero)
def pregatire():
    lipsa = [u for u in ("rsvg-convert", "ffmpeg", "ffprobe") if not shutil.which(u)]
    if lipsa:
        sys.exit(f"lipsesc uneltele: {', '.join(lipsa)}")
    for mod, pip in (("PIL", "pillow"), ("numpy", "numpy"), ("scipy", "scipy")):
        try:
            __import__(mod)
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", pip], check=True)
    fonturi = os.path.expanduser("~/.fonts")
    os.makedirs(fonturi, exist_ok=True)
    nou = False
    for f in glob.glob(os.path.join(ROOT, "assets", "fonts", "*.ttf")):
        if not os.path.exists(os.path.join(fonturi, os.path.basename(f))):
            shutil.copy(f, fonturi)
            nou = True
    if nou:
        subprocess.run(["fc-cache", "-f"], check=False, capture_output=True)
    if not all(os.path.exists(os.path.join(ROOT, *p)) for p in (("build", "sofia", "bg.png"), ("sunete", "music_0.mp3"), ("sunete", "music_puls.mp3"))):
        h = hashlib.sha256(open(PACHET, "rb").read()).hexdigest()
        if h != PACHET_SHA256:
            sys.exit(f"pachetul are alt SHA-256 ({h}); nu-l despachetez")
        with tarfile.open(PACHET) as t:
            for m in t.getmembers():
                p = os.path.normpath(m.name)
                if p.startswith("..") or os.path.isabs(p) or not (m.isfile() or m.isdir()) or not p.split(os.sep)[0] in ("build", "sunete", "."):
                    sys.exit(f"membru suspect în pachet: {m.name}")
            t.extractall(ROOT)
    for mp3 in glob.glob(os.path.join(ROOT, "sunete", "*.mp3")):
        wav = mp3[:-4] + ".wav"
        if not os.path.exists(wav):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ar", "48000", "-ac", "2", "-acodec", "pcm_s16le", wav], check=True)
    zi_mod()
    print("pregătire: ok")


# ------------------------------------------------------------ ce zi facem
def azi():
    return datetime.datetime.now(FUS).date()


def zile_de_facut():
    """Zilele de mâine până peste 3 zile fără .livrat, cu numerele lor și promisiunea din teaserul de ieri."""
    zi = zi_mod()
    de_facut = []
    for k in (1, 2, 3):
        d = (azi() + datetime.timedelta(days=k)).isoformat()
        if os.path.exists(os.path.join(ROOT, "zile", f"{d}.livrat")):
            continue
        n = zi.numere(d)
        ieri = os.path.join(ROOT, "zile", f"{(n['data'] - datetime.timedelta(days=1)).isoformat()}.json")
        promis = json.load(open(ieri, encoding="utf-8"))["text"]["teaser"] if os.path.exists(ieri) else None
        de_facut.append(dict(data=d, numere={k_: n[k_] for k_ in ("zi", "luna", "an", "maine")},
                             nume={k_: zi.NUME[n[k_]] for k_ in ("zi", "luna", "an", "maine")},
                             articol=zi.articol(n["zi"]), text_scris=os.path.exists(os.path.join(ROOT, "zile", f"{d}.json")),
                             promis_ieri=promis))
    return de_facut


def tinta():
    print(json.dumps(dict(azi=azi().isoformat(), de_facut=zile_de_facut()), ensure_ascii=False, indent=1))


# ------------------------------------------------------------ validatorul textului
CAMPURI_TEXT = {"hook": str, "calcul": str, "trio": list, "esenta": str, "intro_miscari": str, "miscari": list, "recap": str,
                "cheie": str, "soapta": str, "follow": str, "munca": str, "cuplu": str, "single": str, "greseala": str,
                "exemple": list, "umbra": str, "teaser": str}
LIMITE = dict(trio=15, miscare=15, recap=20, munca=18, cuplu=16, single=16, sub=14, exemplu=12, umbra=13, teaser=14, eticheta=10)
INTERZISE = ["subscribe", "subscription", "link in bio", "dm me", "guarantee", "100%", "doctor", "diagnos", "medication",
             "crypto", "lottery", "pregnan", "cancer", "death"]
NUMARATOARE = ["One.", "Two.", "Three.", "Four.", "Five."]
LUNI = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
ORDINALE = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth",
            10: "tenth", 11: "eleventh", 12: "twelfth", 13: "thirteenth", 14: "fourteenth", 15: "fifteenth", 16: "sixteenth",
            17: "seventeenth", 18: "eighteenth", 19: "nineteenth", 20: "twentieth", 21: "twenty-first", 22: "twenty-second",
            23: "twenty-third", 24: "twenty-fourth", 25: "twenty-fifth", 26: "twenty-sixth", 27: "twenty-seventh",
            28: "twenty-eighth", 29: "twenty-ninth", 30: "thirtieth", 31: "thirty-first"}


def data_rostita(d):
    return f"{LUNI[d.month - 1]} {ORDINALE[d.day]}"


def erori_text(z, data):
    if z.get("format") == 4:
        return erori_text4(z, data)
    zi = zi_mod()
    e = []
    if z.get("data") != data:
        return [f"„data” e {z.get('data')}, trebuie {data}"]
    n = zi.numere(data)
    for k in ("zi", "luna", "an", "maine"):
        if z.get("numere", {}).get(k) != n[k]:
            e.append(f"numere.{k} = {z.get('numere', {}).get(k)}, calculat {n[k]}")
    t, ec = z.get("text", {}), z.get("ecran", {})
    for k, tip in CAMPURI_TEXT.items():
        if not isinstance(t.get(k), tip) or not t.get(k):
            e.append(f"text.{k} lipsește sau nu e {tip.__name__}")
    if e:
        return e
    for k, cate in (("trio", 3), ("miscari", 5), ("exemple", 3)):
        if len(t[k]) != cate:
            e.append(f"text.{k} trebuie să aibă {cate} elemente")
    N = lambda x: zi.NUME[x]
    A = zi.articol(n["zi"])
    toks = lambda s: [zi.norm(w) for w in s.split()]
    jos = lambda s: s.lower().replace("’", "'")
    # numerele și datele, spuse corect
    h = jos(t["hook"])
    if not h.startswith("tomorrow, " + jos(data_rostita(n["data"]))) or "in numerology" not in h or f"{A} {N(n['zi'])} day" not in h:
        e.append(f"hook: trebuie să înceapă cu „Tomorrow, {data_rostita(n['data'])}, is {A} {N(n['zi'])} day in numerology.”")
    c = jos(t["calcul"])
    if N(n["zi"]) not in c or f"{N(n['luna'])} month" not in c or f"{N(n['an'])} year" not in c:
        e.append(f"calcul: trebuie să spună {N(n['zi'])}, „{N(n['luna'])} month” și „{N(n['an'])} year”")
    for i, x in enumerate((n["an"], n["luna"], n["zi"])):
        if len(t["trio"]) == 3 and not jos(t["trio"][i]).startswith(N(x)):
            e.append(f"trio[{i}] trebuie să înceapă cu „{N(x).capitalize()}” (anul, luna, ziua)")
    for i, p in enumerate(t["miscari"][:5]):
        if not p.startswith(NUMARATOARE[i] + " "):
            e.append(f"miscari[{i}] trebuie să înceapă cu „{NUMARATOARE[i]} ”")
    sare = ec.get("sare")
    if sare not in (1, 2, 3, 4, 5):
        e.append("ecran.sare trebuie să fie 1–5")
    else:
        if f"number {N(sare)} is the one people skip" not in jos(t["intro_miscari"]):
            e.append(f"intro_miscari trebuie să conțină „Number {N(sare)} is the one people skip”")
        if not jos(t["cheie"]).startswith(f"number {N(sare)} matters most"):
            e.append(f"cheie trebuie să înceapă cu „Number {N(sare)} matters most.”")
    if f"{A} {N(n['zi'])}" not in jos(t["greseala"]) or "mistake" not in jos(t["greseala"]):
        e.append(f"greseala: „And the mistake almost everyone makes on {A} {N(n['zi'])}:”")
    m = n["data"] + datetime.timedelta(days=1)
    te = jos(t["teaser"])
    if not te.startswith("and tomorrow?") or jos(data_rostita(m)) not in te or f"{zi.articol(n['maine'])} {N(n['maine'])}" not in te:
        e.append(f"teaser: „And tomorrow? {data_rostita(m)} is {zi.articol(n['maine'])} {N(n['maine'])}. …”")
    if "comment" not in jos(t["recap"]):
        e.append("recap: trebuie să ceară comentariul (numărul)")
    if not jos(t["follow"]).startswith("follow"):
        e.append("follow: trebuie să înceapă cu „Follow”")
    # ce apare pe ecran: forme, lungimi, iconițe, ancore (cuvintele la care apar elementele trebuie să fie rostite)
    icon = lambda x, unde: e.append(f"{unde}: iconița „{x}” nu există ({', '.join(sorted(zi.C.ICONS))})") if x not in zi.C.ICONS else None
    lung = lambda linii, lim, unde: [e.append(f"{unde}: „{x}” are {len(x)} caractere (max {lim})") for x in linii if len(x) > lim]
    ancora = lambda cuv, txt, unde: e.append(f"{unde}: ancora „{cuv}” nu e un cuvânt din textul rostit „{txt}”") if zi.norm(cuv) not in toks(txt) else None
    try:
        for i, x in enumerate(ec["trio"]):
            lung(x["titlu"], LIMITE["trio"], f"ecran.trio[{i}]")
            if "icon" in x:
                icon(x["icon"], f"ecran.trio[{i}]")
        es = ec["esenta"]
        if len(es["etichete"]) != 4 or len(es["ancore"]) != 4:
            e.append("ecran.esenta: 4 etichete și 4 ancore")
        lung(es["etichete"], LIMITE["eticheta"], "ecran.esenta")
        for a in es["ancore"]:
            ancora(a, t["esenta"], "ecran.esenta")
        if len(ec["miscari"]) != 5:
            e.append("ecran.miscari: 5 elemente")
        for i, x in enumerate(ec["miscari"]):
            icon(x["icon"], f"ecran.miscari[{i}]")
            lung(x["titlu"], LIMITE["miscare"], f"ecran.miscari[{i}]")
            lung([x["recap"]], LIMITE["recap"], f"ecran.miscari[{i}].recap")
        mu = ec["munca"]
        if not (len(mu["randuri"]) == len(mu["ancore"]) == len(mu["bife"]) == 3):
            e.append("ecran.munca: 3 rânduri, 3 ancore, 3 bife")
        lung(mu["randuri"], LIMITE["munca"], "ecran.munca")
        for a in mu["ancore"] + mu["bife"]:
            ancora(a, t["munca"], "ecran.munca")
        icon(ec["cuplu"]["icon"], "ecran.cuplu")
        lung(ec["cuplu"]["titlu"], LIMITE["cuplu"], "ecran.cuplu")
        si = ec["single"]
        icon(si["icon"], "ecran.single")
        lung(si["titlu"], LIMITE["single"], "ecran.single")
        lung([si["sub"]], LIMITE["sub"], "ecran.single.sub")
        ancora(si["ancora"], t["single"], "ecran.single")
        for i, x in enumerate(ec["exemple"]):
            icon(x["icon"], f"ecran.exemple[{i}]")
            lung(x["titlu"], LIMITE["exemplu"], f"ecran.exemple[{i}]")
            if i < len(t["exemple"]):
                ancora(x["x"], t["exemple"][i], f"ecran.exemple[{i}]")
        um = ec["umbra"]
        if len(um["cuvinte"]) != 3 or len(um["ancore"]) != 3:
            e.append("ecran.umbra: 3 cuvinte și 3 ancore")
        lung(um["cuvinte"], LIMITE["umbra"], "ecran.umbra")
        for a in um["ancore"]:
            ancora(a, t["umbra"], "ecran.umbra")
        lung(ec["teaser"]["titlu"], LIMITE["teaser"], "ecran.teaser")
    except (KeyError, TypeError) as x:
        e.append(f"ecran: lipsește {x}")
    # lungimea și tonul
    voce = zi.text_voce(z)
    cuv = len(voce.split())
    if not 225 <= cuv <= 275:
        e.append(f"textul rostit are {cuv} cuvinte (între 225 și 275, ~100 s)")
    for k, v in t.items():
        for s in (v if isinstance(v, list) else [v]):
            for r in INTERZISE:
                if r in jos(s):
                    e.append(f"text.{k}: fără „{r}” ({s})")
    return e


CAMPURI4 = {"carlig": str, "interactiv": str, "intro": str, "miscari": list, "greseala": str, "exemple": list,
            "umbra": str, "soapta": str, "aplicat": str, "cta": str, "teaser": str}
LIMITE4 = dict(carlig=14, miscare=15, recap=20, exemplu=12, umbra=13, aplicat=18, teaser=14)


def erori_text4(z, data):
    """Formatul 4 (~62 s, două tempouri): formele fixe care țin structura, ancorele, lungimile, tonul."""
    zi = zi_mod()
    zi4 = sablon(z)
    if z.get("data") != data:
        return [f"„data” e {z.get('data')}, trebuie {data}"]
    e = []
    n = zi.numere(data)
    for k in ("zi", "luna", "an", "maine"):
        if z.get("numere", {}).get(k) != n[k]:
            e.append(f"numere.{k} = {z.get('numere', {}).get(k)}, calculat {n[k]}")
    t, ec = z.get("text", {}), z.get("ecran", {})
    for k, tip in CAMPURI4.items():
        if not isinstance(t.get(k), tip) or not t.get(k):
            e.append(f"text.{k} lipsește sau nu e {tip.__name__}")
    if e:
        return e
    N = lambda x: zi.NUME[x]
    A = zi.articol(n["zi"])
    jos = lambda s: s.lower().replace("’", "'")
    nr = lambda s: len(s.split())
    toks = lambda s: [zi.norm(w) for w in s.split()]
    if not jos(t["carlig"]).startswith(f"tomorrow is {A} {N(n['zi'])} day in numerology") or "mistake" not in jos(t["carlig"]):
        e.append(f"carlig: „Tomorrow is {A} {N(n['zi'])} day in numerology, and …mistake…” (miza, nu lista)")
    if nr(t["carlig"]) > 17:
        e.append("carlig: cel mult 17 cuvinte (se rostește în primele ~4 s)")
    if "born" not in jos(t["interactiv"]) or nr(t["interactiv"]) > 15:
        e.append("interactiv: întrebarea „Born on the …?” cu zilele care dau cifra zilei, cel mult 15 cuvinte")
    sare = ec.get("sare")
    if sare not in (1, 2, 3, 4, 5):
        e.append("ecran.sare trebuie să fie 1–5")
    elif jos(t["intro"]).rstrip(".") != f"five moves. number {N(sare)} is the one people skip":
        e.append(f"intro: exact „Five moves. Number {N(sare)} is the one people skip.”")
    if len(t["miscari"]) != 5:
        e.append("text.miscari: 5 mișcări")
    for i, p in enumerate(t["miscari"][:5]):
        if not p.startswith(NUMARATOARE[i] + " "):
            e.append(f"miscari[{i}] trebuie să înceapă cu „{NUMARATOARE[i]} ”")
        if nr(p) > 10:
            e.append(f"miscari[{i}]: cel mult 10 cuvinte, cu tot cu număr ({p})")
    if not jos(t["greseala"]).startswith(f"but the mistake almost everyone makes on {A} {N(n['zi'])}"):
        e.append(f"greseala: exact „But the mistake almost everyone makes on {A} {N(n['zi'])}?” (schimbarea de tempo)")
    if len(t["exemple"]) != 3 or any(nr(x) > 8 for x in t["exemple"]):
        e.append("text.exemple: 3 fragmente de cel mult 8 cuvinte")
    if "dressed up as" not in jos(t["umbra"]):
        e.append("umbra: „That's X, dressed up as Y.”")
    if nr(t["soapta"]) > 8:
        e.append("soapta: cel mult 8 cuvinte")
    if not all(c in jos(t["aplicat"]) for c in ("work", "love", "single")) or nr(t["aplicat"]) > 17:
        e.append("aplicat: o propoziție scurtă pentru work, love și single, cel mult 17 cuvinte")
    if "comment" not in jos(t["cta"]):
        e.append("cta: cere comentariul (numărul)")
    m = n["data"] + datetime.timedelta(days=1)
    te = jos(t["teaser"])
    if not te.startswith("and tomorrow?") or jos(data_rostita(m)) not in te or f"{zi.articol(n['maine'])} {N(n['maine'])}" not in te \
            or "follow" not in te:
        e.append(f"teaser: „And tomorrow? {data_rostita(m)} is {zi.articol(n['maine'])} {N(n['maine'])}. Follow, …”")
    icon = lambda x, unde: e.append(f"{unde}: iconița „{x}” nu există") if x not in zi.C.ICONS else None
    lung = lambda linii, lim, unde: [e.append(f"{unde}: „{x}” are {len(x)} caractere (max {lim})") for x in linii if len(x) > lim]
    ancora = lambda cuv, txt, unde: e.append(f"{unde}: ancora „{cuv}” nu e un cuvânt din „{txt}”") if zi.norm(cuv) not in toks(txt) else None
    try:
        if len(ec["carlig"]["titlu"]) != 2:
            e.append("ecran.carlig.titlu: 2 rânduri (cârligul care se citește fără sunet)")
        lung(ec["carlig"]["titlu"], LIMITE4["carlig"], "ecran.carlig")
        if len(ec["miscari"]) != 5:
            e.append("ecran.miscari: 5 elemente")
        for i, x in enumerate(ec["miscari"]):
            icon(x["icon"], f"ecran.miscari[{i}]")
            lung(x["titlu"], LIMITE4["miscare"], f"ecran.miscari[{i}]")
            lung([x["recap"]], LIMITE4["recap"], f"ecran.miscari[{i}].recap")
        for i, x in enumerate(ec["exemple"]):
            icon(x["icon"], f"ecran.exemple[{i}]")
            lung(x["titlu"], LIMITE4["exemplu"], f"ecran.exemple[{i}]")
            if i < len(t["exemple"]):
                ancora(x["x"], t["exemple"][i], f"ecran.exemple[{i}]")
        um = ec["umbra"]
        if len(um["cuvinte"]) != 3 or len(um["ancore"]) != 3:
            e.append("ecran.umbra: 3 cuvinte și 3 ancore")
        lung(um["cuvinte"], LIMITE4["umbra"], "ecran.umbra")
        for a in um["ancore"]:
            ancora(a, t["umbra"], "ecran.umbra")
        ap = ec["aplicat"]
        if len(ap["randuri"]) != 3 or len(ap["ancore"]) != 3:
            e.append("ecran.aplicat: 3 rânduri și 3 ancore")
        lung(ap["randuri"], LIMITE4["aplicat"], "ecran.aplicat")
        for a in ap["ancore"]:
            ancora(a, t["aplicat"], "ecran.aplicat")
        lung(ec["teaser"]["titlu"], LIMITE4["teaser"], "ecran.teaser")
    except (KeyError, TypeError) as x:
        e.append(f"ecran: lipsește {x}")
    cuv = len(zi4.text_voce(z).split())
    if not 140 <= cuv <= 160:
        e.append(f"textul rostit are {cuv} cuvinte (între 140 și 160: clipul trebuie să treacă de 60 s și să rămână ~62 s)")
    for k, v in t.items():
        for s_ in (v if isinstance(v, list) else [v]):
            for r in INTERZISE:
                if r in jos(s_):
                    e.append(f"text.{k}: fără „{r}” ({s_})")
    return e


def valideaza(data):
    z = json.load(open(os.path.join(ROOT, "zile", f"{data}.json"), encoding="utf-8"))
    e = erori_text(z, data)
    if e:
        print("NU e bun:\n- " + "\n- ".join(e))
        sys.exit(1)
    zi = sablon(z)
    print(f"bun: {len(zi.text_voce(z).split())} cuvinte rostite\n\nTEXTUL PENTRU VOCE (exact așa, la ElevenLabs, {VOCE}):\n")
    print(zi.text_voce(z))


# ------------------------------------------------------------ vocea: cuvintele Scribe
def cuvinte(data, sursa):
    r = json.load(open(sursa, encoding="utf-8"))
    w = r["words"] if isinstance(r, dict) else r
    if not w or "start" not in w[0]:
        sys.exit("fișierul nu are cuvinte cu timpi (start/end)")
    aud = os.path.join(ROOT, "audio_zile", data)
    os.makedirs(aud, exist_ok=True)
    json.dump({"words": w}, open(os.path.join(aud, "words.json"), "w"), ensure_ascii=False)
    z = json.load(open(os.path.join(ROOT, "zile", f"{data}.json"), encoding="utf-8"))
    _, _, pot = sablon(z).cuvinte(z, w)
    print(f"cuvinte: {len(w)}; potrivite exact cu textul: {pot:.0%}")
    if pot < 0.85:
        sys.exit("vocea nu spune textul (sub 85% potrivire): refă vocea")


# ------------------------------------------------------------ randarea și verificarea ei
def masoara(cale):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cale], capture_output=True, text=True)
    durata = float(p.stdout.strip())
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", cale, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)[-1])
    return durata, lufs


def randeaza(data):
    z = json.load(open(os.path.join(ROOT, "zile", f"{data}.json"), encoding="utf-8"))
    zi = sablon(z)
    aud = os.path.join(ROOT, "audio_zile", data)
    if not (os.path.exists(os.path.join(aud, "voice_raw.mp3")) and os.path.exists(os.path.join(aud, "words.json"))):
        sys.exit(f"lipsesc {aud}/voice_raw.mp3 sau words.json")
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)   # pe o mașină curată (GitHub) dosarul nu există
    out = zi.clip(os.path.join(ROOT, "zile", f"{data}.json"))
    durata, lufs = masoara(out)
    foaie = os.path.join(ROOT, "out", f"foaie_{data}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"fps=12/{durata:.2f},scale=270:-1,tile=6x2", "-frames:v", "1", foaie], check=True)
    print(f"clip: {out}\ndurată {durata:.1f} s, {lufs:.1f} LUFS, {os.path.getsize(out) / 1e6:.1f} MB\nfoaie de cadre: {foaie}")
    lim = (60.5, 72) if z.get("format") == 4 else (85, 120)       # formatul 4: peste 1 minut (programul de plată TikTok)
    if not (lim[0] <= durata <= lim[1]) or not (-15.5 <= lufs <= -12.5):
        sys.exit(f"durata ({lim[0]}–{lim[1]} s) sau volumul (-14 LUFS) e în afara limitelor")


# ------------------------------------------------------------ livrarea pe Mac mini
def manifest_zi(data):
    """Manifestul cozii de pe Mini: ora postării (20:00 România, în ziua dinainte), descrierea și titlul YouTube."""
    zi = zi_mod()
    z = json.load(open(os.path.join(ROOT, "zile", f"{data}.json"), encoding="utf-8"))
    d = datetime.date.fromisoformat(data) - datetime.timedelta(days=1)
    la = datetime.datetime(d.year, d.month, d.day, ORA_POSTARII, 0, tzinfo=FUS)
    if la.timestamp() < datetime.datetime.now(FUS).timestamp() + 30 * 60:
        sys.exit(f"ora postării ({la:%Y-%m-%d %H:%M}) e trecută sau prea aproape; nu-l livrez")
    n = zi.numere(data)
    titlu_youtube = (f"{LUNI[n['data'].month - 1]} {n['data'].day}, {n['data'].year} Numerology: {zi.articol(n['zi']).capitalize()} "
                     f"{n['zi']} Universal Day | 5 Moves & 1 Mistake")[:100]
    return dict(data_clip=data, fisier=f"{data}.mp4", posteaza_la=la.strftime("%Y-%m-%dT%H:%M:%S"), fus="Europe/Bucharest",
                utc=int(la.timestamp()), descriere=zi.descriere(z), titlu_youtube=titlu_youtube, stare="nou")


def livreaza(data):
    clip = os.path.join(ROOT, "out", f"sofia_{data}.mp4")
    manifest = manifest_zi(data)
    dir_ = os.path.join(IESIRE, data)
    os.makedirs(dir_, exist_ok=True)
    json.dump(manifest, open(os.path.join(dir_, f"{data}.json"), "w"), ensure_ascii=False, indent=1)
    parti = []
    with open(clip, "rb") as f:
        while True:
            b = f.read(BUCATA)
            if not b:
                break
            p = os.path.join(dir_, f"sofia.mp4.parte{len(parti)}")      # aceleași nume în fiecare zi: se suprascriu, nu se adună
            open(p, "wb").write(b)
            parti.append(p)
    nume = " ".join(f"primite/{os.path.basename(p)}" for p in parti)
    print(json.dumps(dict(
        pas1_device_commit_files=[dict(stagedPath=p, devicePath=f"~/SofiaStudio/primite/{os.path.basename(p)}") for p in parti],
        pas2_device_bash=(f'cd "$HOME/mnt/SofiaStudio" && mkdir -p de_postat && cat {nume} > de_postat/{data}.mp4.tmp'
                          f' && mv de_postat/{data}.mp4.tmp de_postat/{data}.mp4 && ls -la de_postat/{data}.mp4'),
        pas3_device_stage_files=f"~/SofiaStudio/de_postat/{data}.mp4",
        pas4_compara=f"python3 zilnic.py compara {data} /mnt/user-data/uploads/SofiaStudio/de_postat/{data}.mp4",
        pas5_device_commit_files=dict(stagedPath=os.path.join(dir_, f"{data}.json"), devicePath=f"~/SofiaStudio/de_postat/{data}.json"),
        posteaza_la=manifest["posteaza_la"]), ensure_ascii=False, indent=1))


def md5_flux(cale, flux):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", cale, "-map", f"0:{flux}", "-f", "md5", "-"], capture_output=True, text=True, check=True)
    return p.stdout.strip()


def compara(data, adus):
    clip = os.path.join(ROOT, "out", f"sofia_{data}.mp4")
    for flux in ("v", "a"):
        if md5_flux(clip, flux) != md5_flux(adus, flux):
            sys.exit(f"clipul de pe Mini diferă ({'video' if flux == 'v' else 'audio'}): NU livra manifestul; refă pașii 1–3")
    print("identic: video și audio decodat la fel ca clipul randat")


DEPOZIT = os.environ.get("GITHUB_REPOSITORY", "birouvanzaribragadiru-glitch/novaria-date")


def gh(*args):
    """gh (pe GitHub Actions merge cu GITHUB_TOKEN). Întoarce rezultatul; codul îl verifică cine îl cheamă."""
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def publica(data):
    """Release-ul „sofia-<data>” cu clipul și manifestul (cu amprenta clipului). Clipul se urcă primul, manifestul ultimul:
    Mini-ul ia doar ce are manifest, deci nu vede niciodată un clip pe jumătate. Republicarea înlocuiește fișierele."""
    clip = os.path.join(ROOT, "out", f"sofia_{data}.mp4")
    man = manifest_zi(data)
    man.update(sha256=hashlib.sha256(open(clip, "rb").read()).hexdigest(), octeti=os.path.getsize(clip))
    dir_ = os.path.join(ROOT, "out", "livrare", data)
    os.makedirs(dir_, exist_ok=True)
    video, cale_man = os.path.join(dir_, f"{data}.mp4"), os.path.join(dir_, f"{data}.json")
    if os.path.exists(video):
        os.remove(video)
    os.link(clip, video)                                  # numele fișierului devine numele din release
    json.dump(man, open(cale_man, "w"), ensure_ascii=False, indent=1)
    tag = f"sofia-{data}"
    if gh("api", f"repos/{DEPOZIT}/releases/tags/{tag}").returncode != 0:
        r = gh("api", f"repos/{DEPOZIT}/releases", "-X", "POST", "-f", f"tag_name={tag}", "-f", f"name=Sofia {data}",
               "-f", "make_latest=false", "-f", f"body=Clipul Sofiei pentru {data}. Se postează pe {man['posteaza_la'][:10]} la 20:00, ora României.")
        if r.returncode != 0:
            sys.exit(f"release-ul {tag} nu s-a creat: {(r.stdout + r.stderr).strip()[:300]}")
    for f in (video, cale_man):
        r = gh("release", "upload", tag, f, "--clobber", "--repo", DEPOZIT)
        if r.returncode != 0:
            sys.exit(f"{os.path.basename(f)} nu s-a urcat în {tag}: {(r.stdout + r.stderr).strip()[:300]}")
    print(f"publicat: {tag} ({man['octeti'] / 1e6:.1f} MB), se postează pe {man['posteaza_la']}")


def marcheaza(data):
    open(os.path.join(ROOT, "zile", f"{data}.livrat"), "w").write(datetime.datetime.now(FUS).isoformat(timespec="minutes") + "\n")
    print(f"marcat: zile/{data}.livrat")


if __name__ == "__main__":
    a = sys.argv[1:]
    comenzi = dict(pregatire=pregatire, tinta=tinta, valideaza=valideaza, cuvinte=cuvinte, randeaza=randeaza,
                   livreaza=livreaza, compara=compara, marcheaza=marcheaza, publica=publica)
    if not a or a[0] not in comenzi:
        sys.exit(__doc__)
    comenzi[a[0]](*a[1:])
