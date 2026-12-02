"""Șablonul zilei: din zile/<data>.json (textul și ce apare pe ecran) + vocea zilei face cadrele, planul,
sunetul și clipul. Structura e a clipului v3b: Sofia de 3 ori, urmărire la mijloc, greșeala zilei, teaserul
pentru mâine. Fără ofertă (oferta intră când e live pagina abonamentului).

  python3 zi.py zile/2026-12-03.json text     -> textul pentru voce (cu etichetele ElevenLabs)
  python3 zi.py zile/2026-12-03.json clip     -> cadre + plan + sunet + clip (cere audio_zile/<data>/voice_raw.mp3 și words.json)
"""
import datetime, difflib, html, json, math, os, re, subprocess, sys, wave
import numpy as np
from PIL import Image
import randare as R
import randare2 as R2
import cadre_v2 as C
import cadre_v3 as C3
import frames_art as F

ROOT = os.path.dirname(os.path.abspath(__file__))
NUME = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
        11: "eleven", 22: "twenty-two"}
LUNI = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]
LUNI_SCURT = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
ETICHETA_OPRIT, ETICHETA_SOAPTA, ETICHETA_INAPOI = None, "[whispers]", "[confidently]"


# ------------------------------------------------------------ numerele zilei (calculate de cod, nu de AI)
def reduce(n):
    while n > 9 and n not in (11, 22):
        n = sum(int(c) for c in str(n))
    return n


def numere(data):
    d = datetime.date.fromisoformat(data)
    cifre = [int(c) for c in f"{d.month}{d.day}{d.year}"]
    total = sum(cifre)
    an = reduce(sum(int(c) for c in str(d.year)))
    luna = reduce(an + reduce(d.month))
    zi = reduce(total)
    maine = reduce(sum(int(c) for c in (lambda x: f"{x.month}{x.day}{x.year}")(d + datetime.timedelta(days=1))))
    return dict(data=d, cifre=cifre, total=total, an=an, luna=luna, zi=zi, maine=maine)


# ------------------------------------------------------------ iconițe noi (în stilul celor din cadre_v2)
g_ = C._g
C.ICONS.update({
    "magnifier": g_('<circle cx="-30" cy="-30" r="78"/><path d="M 28 28 L 118 118" stroke-width="18"/>'),
    "pen": g_('<g transform="rotate(35)"><rect x="-24" y="-130" width="48" height="190" rx="10"/><path d="M -24 60 L 0 118 L 24 60"/>'
              '<path d="M -24 -88 L 24 -88"/></g><path d="M -130 138 L 110 138" stroke-width="8"/>'),
    "phone_off": g_('<rect x="-64" y="-122" width="128" height="244" rx="24"/><path d="M -20 -96 L 20 -96"/><circle cx="0" cy="96" r="7"/>')
                 + f'<path d="M -125 -125 L 125 125" stroke="{C.ROSE}" stroke-width="14" stroke-linecap="round"/>',
    "moon": g_('<path d="M 30 -125 A 128 128 0 1 0 118 52 A 102 102 0 1 1 30 -125 Z"/>'
               '<path d="M 95 -95 L 95 -55 M 75 -75 L 115 -75" stroke-width="7"/><path d="M 130 -10 L 130 14 M 118 2 L 142 2" stroke-width="6"/>'),
    "hourglass": g_('<path d="M -85 -128 L 85 -128 M -85 128 L 85 128"/>'
                    '<path d="M -66 -128 C -66 -40 -12 -22 -12 0 C -12 22 -66 40 -66 128 M 66 -128 C 66 -40 12 -22 12 0 C 12 22 66 40 66 128"/>'
                    '<path d="M -36 100 L 36 100 L 0 62 Z" stroke-width="6"/>'),
    "key": g_('<circle cx="-72" cy="0" r="52"/><circle cx="-72" cy="0" r="16" stroke-width="7"/>'
              '<path d="M -20 0 L 130 0 M 92 0 L 92 42 M 124 0 L 124 30"/>'),
    "candle": g_('<rect x="-42" y="-10" width="84" height="145" rx="10"/><path d="M 0 -10 L 0 -38"/>'
                 '<path d="M 0 -52 C -28 -84 -6 -116 0 -138 C 6 -116 28 -84 0 -52 Z"/>'),
    "star": g_('<path d="M 0 -130 L 34 -42 L 128 -40 L 54 18 L 80 110 L 0 56 L -80 110 L -54 18 L -128 -40 L -34 -42 Z"/>'),
    "door": g_('<rect x="-82" y="-132" width="164" height="264" rx="8"/><circle cx="46" cy="6" r="9"/><path d="M -130 132 L 130 132"/>'),
    "sun": g_('<circle r="58"/>' + "".join(
        f'<path d="M {90*math.cos(a):.0f} {90*math.sin(a):.0f} L {128*math.cos(a):.0f} {128*math.sin(a):.0f}"/>'
        for a in [k * math.pi / 4 for k in range(8)])),
    "plant": g_('<path d="M 0 130 L 0 -40"/><path d="M 0 30 C -70 30 -100 -20 -100 -70 C -50 -70 0 -40 0 30"/>'
                '<path d="M 0 -20 C 60 -20 95 -60 95 -115 C 40 -115 0 -80 0 -20"/><path d="M -70 130 L 70 130"/>'),
})
ICONITE = sorted(C.ICONS)


# ------------------------------------------------------------ cadre
def articol(n):
    return "an" if n in (8, 11, 18) else "a"                 # eight, eleven, eighteen


def e(s):
    return html.escape(s, quote=False)


def fit(text, size, width=900):
    return int(min(size, width / max(1, 0.78 * len(text))))


def cadre(z, n, out):
    """Toate cadrele zilei în out/<nume>/. Textele de pe ecran vin din z['ecran'], numerele din n."""
    ec = z["ecran"]
    d = n["data"]
    zi, luna, an, maine = n["zi"], n["luna"], n["an"], n["maine"]
    os.makedirs(out, exist_ok=True)
    # cârligul (peste Sofia)
    o = f"{out}/hook"; os.makedirs(o, exist_ok=True)
    l1 = f"{LUNI[d.month-1]} {d.day} IS A"
    body = (f'<text x="540" y="240" text-anchor="middle" font-family="{C.CAP}" font-weight="600" font-size="56" '
            f'letter-spacing="8" fill="#000" opacity="0.55" filter="url(#glow6)">{l1}</text>'
            f'<text x="540" y="240" text-anchor="middle" font-family="{C.CAP}" font-weight="600" font-size="56" '
            f'letter-spacing="8" fill="#fff6e0">{l1}</text>' + C.glow_text(540, 385, f"{zi} DAY", 140, gop=0.7, ls=6)
            + C3.pill(540, 480, "5 MOVES · 1 MISTAKE", size=36))
    C.render(C.svg(body), f"{o}/hook.png")
    # calculul și straturile
    F.frame_math(f"{out}/math", f"{LUNI[d.month-1]} {d.day} · {d.year}", [str(c) for c in n["cifre"]], n["total"], str(zi))
    o = f"{out}/layers"; os.makedirs(o, exist_ok=True)
    dd, b = C.sky("blue", 2)
    C.render(C.svg(b, dd), f"{o}/bg.png")
    yd = "+".join(str(d.year)).replace("+", " + ")
    rows = [("DAY", f"{LUNI_SCURT[d.month-1]} {d.day}", f"{luna} + {d.day}", str(zi), 1180),
            ("MONTH", LUNI[d.month - 1], f"{an} + {d.month}" + (f" → {an} + {reduce(d.month)}" if d.month > 9 else ""), str(luna), 880),
            ("YEAR", str(d.year), f"{yd} = {sum(int(c) for c in str(d.year))}" + (f" → {an}" if sum(int(c) for c in str(d.year)) != an else ""), str(an), 580)]
    for i, (lab, name, calc, num, y) in enumerate(rows):
        body = (f'<rect x="120" y="{y-130}" width="840" height="230" rx="26" fill="#000" opacity="0.22"/>'
                f'<rect x="120" y="{y-130}" width="840" height="230" rx="26" fill="none" stroke="{C.GOLD}" stroke-width="2" opacity="0.55"/>'
                f'<text x="170" y="{y-60}" font-family="{C.CAP}" font-size="34" letter-spacing="10" fill="{C.GOLD}" opacity="0.85">{lab}</text>'
                + C.glow_text(170, y + 10, name, 60, anchor="start", gop=0.3, ls=4, fill="#fff6e0")
                + f'<text x="170" y="{y+70}" font-family="{C.CAP}" font-size="34" letter-spacing="3" fill="{C.GOLD}" opacity="0.7">{calc}</text>'
                + C.glow_text(860, y + 55, num, 170, font=C.CAP, weight=500, gop=0.8, ls=0, fill="#fff1c9"))
        C.render(C.svg(body), f"{o}/r{i}.png")
    # tripleta an / lună / zi
    tr = ec["trio"]
    C.card(f"{out}/n_an", "violet", 3, numeral=str(an), title=tuple(e(t) for t in tr[0]["titlu"]), kicker="THE YEAR")
    C.card(f"{out}/n_luna", "teal", 4, numeral=str(luna), title=tuple(e(t) for t in tr[1]["titlu"]), kicker="THE MONTH")
    C.card(f"{out}/n_zi", "plum", 5, icon=tr[2].get("icon"), numeral=None if tr[2].get("icon") else str(zi),
           title=tuple(e(t) for t in tr[2]["titlu"]), kicker=f"THE DAY · {zi}")
    # sămânța: numărul zilei și cele 4 etichete
    o = f"{out}/seed"; os.makedirs(o, exist_ok=True)
    dd, b = F.sky(22, top="#3a1f55", mid="#1b1034")
    cx, cy, r = 540, 900, 175
    F.render(F.svg(b + f'<circle cx="{cx}" cy="{cy}" r="{2*r+40}" fill="none" stroke="{C.GOLD}" stroke-width="1.2" opacity="0.3"/>', dd), f"{o}/bg.png")
    centers = [(cx, cy)] + [(cx + r * math.cos(math.radians(-90 + 60 * k)), cy + r * math.sin(math.radians(-90 + 60 * k))) for k in range(6)]
    for i, (x, y) in enumerate(centers):
        F.render(F.svg(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="none" stroke="{C.GOLD}" stroke-width="10" opacity="0.35" filter="url(#glow6)"/>'
                       f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="none" stroke="{C.GOLD_LT}" stroke-width="3"/>'), f"{o}/c{i}.png")
    F.render(F.svg(F.glow_text(cx, cy + 62, str(zi), 180, gop=0.9, fill="#fff1c9")), f"{o}/num.png")
    for i, lab in enumerate(ec["esenta"]["etichete"]):
        F.render(F.svg(F.glow_text(cx, cy - 2 * r - 90, e(lab), fit(lab, 76, 960), font=F.FONT_CAP, weight=600, fill=C.GOLD_LT,
                                   gop=0.6, extra='letter-spacing="10"')), f"{o}/l{i}.png")
    # cele 5 mișcări
    sare = ec["sare"]
    C.words_card(f"{out}/moves", "teal", 70, [("5", 170), ("MOVES", 96)], kicker=f"#{sare} IS THE ONE PEOPLE SKIP")
    pals = ["violet", "teal", "blue", "plum", "violet"]
    for k, m in enumerate(ec["miscari"]):
        C.card(f"{out}/act{k}", pals[k], 10 + k, icon=m["icon"], title=tuple(e(t) for t in m["titlu"]), kicker="BEST FOR TOMORROW",
               counter=f"{k+1} / 5", sub=("★  THE ONE PEOPLE SKIP",) if k + 1 == sare else ())
    C3.recap(f"{out}/recap", [e(m["recap"]) for m in ec["miscari"]])
    # aplicat: muncă, cuplu, singur
    C.checklist(f"{out}/worklist", "teal", 21, "AT WORK", [e(x) for x in ec["munca"]["randuri"]])
    C.card(f"{out}/couple", "amber", 24, icon=ec["cuplu"]["icon"], title=tuple(e(t) for t in ec["cuplu"]["titlu"]))
    C.card(f"{out}/single", "amber", 25, icon=ec["single"]["icon"], title=tuple(e(t) for t in ec["single"]["titlu"]),
           sub=(e(ec["single"]["sub"]),) if ec["single"].get("sub") else ())
    # greșeala, exemplele, umbra
    C.words_card(f"{out}/mistake", "ember", 68, [("THE", 64), ("MISTAKE", 132)], kicker=f"ON {articol(zi).upper()} {zi} DAY")
    for k, x in enumerate(ec["exemple"]):
        C.card(f"{out}/av{k}", "ember", 31 + k, icon=x["icon"], title=tuple(e(t) for t in x["titlu"]), cross=True, counter=f"{k+1} / 3")
    u = ec["umbra"]["cuvinte"]
    C.words_card(f"{out}/shadow", "plum", 40, [(e(u[0]), fit(u[0], 120)), (e(u[1]), 52), (e(u[2]), fit(u[2], 150))], kicker=f"THE SHADOW OF {zi}")
    # teaserul de mâine și eticheta de urmărire
    m2 = d + datetime.timedelta(days=1)
    C.card(f"{out}/teaser", "plum", 67, numeral=str(maine), title=tuple(e(t) for t in ec["teaser"]["titlu"]),
           kicker=f"TOMORROW · {LUNI[m2.month-1]} {m2.day}")
    o = f"{out}/chips"; os.makedirs(o, exist_ok=True)
    C.render(C.svg(C3.pill(540, 300, "FOLLOW FOR TOMORROW", size=40, pad=50, fill="#3a2366", op=0.9)), f"{o}/follow.png")


# ------------------------------------------------------------ textul pentru voce și cuvintele lui
ORDINE = ["hook", "calcul", "trio", "esenta", "intro_miscari", "miscari", "recap", "cheie", "soapta", "follow",
          "munca", "cuplu", "single", "greseala", "exemple", "umbra", "teaser"]


def bucati(z):
    """[(cheie_secțiune, text)] în ordinea clipului; listele devin secțiuni numerotate (trio0, miscari2...)."""
    t = z["text"]
    out = []
    for k in ORDINE:
        v = t[k]
        if isinstance(v, list):
            out += [(f"{k}{i}", s) for i, s in enumerate(v)]
        else:
            out.append((k, v))
    return out


def text_voce(z):
    parti = []
    for k, s in bucati(z):
        if k == "soapta":
            parti.append(f"{ETICHETA_SOAPTA} {s}")
        elif k == "follow":
            parti.append(f"{ETICHETA_INAPOI} {s}")
        else:
            parti.append(s)
    return " ".join(parti)


norm = lambda s: re.sub(r"[^a-z0-9'\-]", "", s.lower().replace("’", "'")).strip("-'")


def cuvinte(z, scribe):
    """Cuvintele textului (cu punctuația lui) cu timpii din transcrierea Scribe, aliniate prin difflib."""
    tok, sect = [], {}
    for k, s in bucati(z):
        i0 = len(tok)
        tok += [{"text": w, "sect": k} for w in s.split()]
        sect[k] = (i0, len(tok))
    sw = [w for w in scribe if w.get("type", "word") == "word" and not w["text"].startswith("[") and not w["text"].endswith("]")]
    a, b = [norm(t["text"]) for t in tok], [norm(w["text"]) for w in sw]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                tok[i1 + k]["start"], tok[i1 + k]["end"] = sw[j1 + k]["start"], sw[j1 + k]["end"]
        elif tag in ("replace", "delete"):
            if j2 > j1:
                s0, s1 = sw[j1]["start"], sw[j2 - 1]["end"]
            else:
                s0 = sw[j1 - 1]["end"] if j1 > 0 else 0.0
                s1 = sw[j1]["start"] if j1 < len(sw) else s0 + 0.3
            n_ = i2 - i1
            for k in range(n_):
                tok[i1 + k]["start"] = s0 + (s1 - s0) * k / n_
                tok[i1 + k]["end"] = s0 + (s1 - s0) * (k + 1) / n_
    fara = [i for i, t in enumerate(tok) if "start" not in t]
    if fara:
        raise RuntimeError(f"cuvinte fără timp: {[tok[i]['text'] for i in fara][:10]}")
    potrivite = sum(1 for x, y in zip(a, b) if x == y)
    return tok, sect, potrivite / max(1, len(a))


# ------------------------------------------------------------ planul clipului
def plan_zi(z, n, tok, sect, build, mouth):
    ec = z["ecran"]
    S_ = lambda i: tok[i]["start"]
    E_ = lambda i: tok[i]["end"]
    cut = lambda i: (E_(i - 1) + S_(i)) / 2 if i > 0 else 0.0
    st = lambda k: sect[k][0]

    def w(k, cuvant, dupa=None):
        i0, i1 = sect[k]
        for i in range(dupa if dupa is not None else i0, i1):
            if norm(tok[i]["text"]) == norm(cuvant):
                return i
        raise KeyError(f"„{cuvant}” nu e în {k}: {' '.join(t['text'] for t in tok[i0:i1])}")

    zi, luna, an, maine = n["zi"], n["luna"], n["an"], n["maine"]
    total = E_(len(tok) - 1) + 1.8
    sofia = f"{ROOT}/build/sofia"
    IC = (540, 800)

    def card_ev(t0, kicker=True, counter=False, extra=()):
        ev = [("icon", t0 + 0.05, None, "pop", *IC), ("title", t0 + 0.14, None, "rise")]
        if kicker: ev.append(("kicker", t0 + 0.02, None, "fade"))
        if counter: ev.append(("counter", t0 + 0.24, None, "fade"))
        return ev + list(extra)

    cams = [(1.0, 1.07, (540, 880), (540, 860)), (1.08, 1.0, (540, 860), (540, 880)),
            (1.02, 1.09, (540, 900), (540, 820)), (1.07, 1.01, (540, 820), (540, 900))]
    cam = lambda k: cams[k % 4]
    SEG = []

    def add(t, scene, trans="xfade", d=0.4):
        SEG.append(dict(start=t, scene=scene, trans=trans, tdur=d))

    ev, dips = [], []
    # 1. Sofia — cârligul
    add(0.0, R2.Sofia2(sofia, mouth, 1, [(0.0, 1.0, 1.06, (540, 860))]))
    # 2. calculul
    t = cut(st("calcul")); dig = [t + 0.1 + 0.07 * k for k in range(len(n["cifre"]))]
    i_res = w("calcul", NUME[zi])
    math_ev = [(f"d{k}", x, None, "rise") for k, x in enumerate(dig)]
    math_ev += [("total", dig[-1] + 0.15, None, "rise"), ("reduce", dig[-1] + 0.35, None, "rise"), ("result", S_(i_res) - 0.04, None, "pop", 540, 1180)]
    add(t, R2.Card(f"{build}/math", math_ev, cam(0)), "push", 0.38)
    # 3. straturile
    i_in = w("calcul", "inside"); i_l = w("calcul", NUME[luna], i_in); i_a = w("calcul", NUME[an], i_l + 1)
    t = cut(i_in)
    add(t, R2.Card(f"{build}/layers", [("r0", t + 0.05, None, "rise"), ("r1", S_(i_l) - 0.05, None, "rise"), ("r2", S_(i_a) - 0.05, None, "rise")],
                   (1.0, 1.05, (540, 900), (540, 860))), "whip", 0.28)
    # 4. tripleta an / lună / zi
    for k, f in enumerate(["n_an", "n_luna", "n_zi"]):
        t = cut(st(f"trio{k}"))
        add(t, R2.Card(f"{build}/{f}", card_ev(t), cam(k)), "flash", 0.16)
    # 5. sămânța
    t = cut(st("esenta"))
    labs = [S_(w("esenta", x)) for x in ec["esenta"]["ancore"]]
    seed_ev = [("c0", t + 0.05, None, "slow")] + [(f"c{k}", t + 0.15 + 0.1 * k, None, "slow") for k in range(1, 7)] + [("num", t + 0.25, None, "pop", 540, 900)]
    seed_ev += [(f"l{k}", x - 0.05, labs[k + 1] - 0.08 if k + 1 < 4 else None, "rise") for k, x in enumerate(labs)]
    add(t, R2.Card(f"{build}/seed", seed_ev, (1.0, 1.08, (540, 900), (540, 900))), "push", 0.38)
    # 6. bucla: „5 mișcări, #k e cea sărită”
    t = cut(st("intro_miscari")); i_nr = w("intro_miscari", "number")
    add(t, R2.Card(f"{build}/moves", [("kicker", S_(i_nr) - 0.05, None, "rise"), ("w0", t + 0.05, None, "pop", 540, 760), ("w1", t + 0.15, None, "rise")], cam(1)), "whip", 0.26)
    # 7. cele 5 mișcări
    sare = ec["sare"]
    for k in range(5):
        t = cut(st(f"miscari{k}"))
        extra = [("sub0", t + 0.35, None, "pop", 540, 1262)] if k + 1 == sare else []
        add(t, R2.Card(f"{build}/act{k}", card_ev(t, counter=True, extra=extra), cam(k)), "whip", 0.24)
    # 8. recap + comentariu
    t = cut(st("recap")); i_com = w("recap", "comment")
    add(t, R2.Card(f"{build}/recap", [(f"r{k}", t + 0.05 + 0.08 * k, None, "rise") for k in range(5)] + [("pill", S_(i_com) - 0.05, None, "pulse")],
                   (1.0, 1.04, (540, 900), (540, 900))), "push", 0.36)
    # 9. Sofia 2 — după o pauză de liniște; apropiere pe șoaptă și pe „Follow”
    t = cut(st("cheie")); i_s = st("soapta"); i_f = st("follow")
    add(t, R2.Sofia2(sofia, mouth, 2, [(0.0, 1.06, 1.1, (540, 850)), (S_(i_s) - t - 0.05, 1.3, 1.36, (540, 820)),
                                       (S_(i_f) - t - 0.05, 1.08, 1.12, (540, 860))]), "flash", 0.2)
    # 10. muncă
    t = cut(st("munca")); mu = ec["munca"]
    rows = [S_(w("munca", x)) for x in mu["ancore"]]
    chk = [E_(w("munca", x)) for x in mu["bife"]]
    wl = [(f"row{k}", x - 0.05, None, "rise") for k, x in enumerate(rows)] + \
         [(f"chk{k}", x - 0.1, None, "pop", 190, 760 + 170 * k) for k, x in enumerate(chk)]
    add(t, R2.Card(f"{build}/worklist", wl, (1.0, 1.04, (540, 930), (540, 930))), "push", 0.38)
    # 11. dragoste
    t = cut(st("cuplu")); add(t, R2.Card(f"{build}/couple", card_ev(t, kicker=False), cam(2)), "whip", 0.26)
    t = cut(st("single")); i_sub = w("single", ec["single"]["ancora"])
    add(t, R2.Card(f"{build}/single", card_ev(t, kicker=False, extra=[("sub0", S_(i_sub) - 0.05, None, "pop", 540, 1262)]),
                   (1.0, 1.05, (540, 820), (540, 800))), "whip", 0.26)
    # 12. greșeala — ritm încetinit, dronă
    t = cut(st("greseala")); i_m = w("greseala", "mistake")
    add(t, R2.Card(f"{build}/mistake", [("kicker", t + 0.05, None, "fade"), ("w0", t + 0.15, None, "rise"), ("w1", S_(i_m) - 0.05, None, "stamp", 540, 830)],
                   (1.0, 1.1, (540, 840), (540, 840))), "push", 0.4)
    xs = []
    for k, x in enumerate(ec["exemple"]):
        t = cut(st(f"exemple{k}")); xt = S_(w(f"exemple{k}", x["x"])); xs.append(xt)
        add(t, R2.Card(f"{build}/av{k}", card_ev(t, kicker=False, counter=True, extra=[("x", xt, None, "stamp", *IC)]), cam(k + 1)), "whip", 0.26)
    t = cut(st("umbra")); ua = [S_(w("umbra", x)) for x in ec["umbra"]["ancore"]]
    add(t, R2.Card(f"{build}/shadow", [("kicker", t + 0.05, None, "fade"), ("w0", ua[0] - 0.04, None, "stamp", 540, 700),
                                       ("w1", ua[1] - 0.04, None, "rise"), ("w2", ua[2] - 0.04, None, "pop", 540, 960)],
                   (1.06, 1.0, (540, 820), (540, 820))), "flash", 0.2)
    # 13. Sofia 3 — „And tomorrow?”, apoi teaserul
    t = cut(st("teaser")); add(t, R2.Sofia2(sofia, mouth, 3, [(0.0, 1.08, 1.14, (540, 850))]), "push", 0.4)
    i_dec = w("teaser", LUNI[(n["data"] + datetime.timedelta(days=1)).month - 1].lower())
    i_mn = w("teaser", NUME[maine], i_dec)
    t2 = cut(i_dec)
    add(t2, R2.Card(f"{build}/teaser", [("kicker", t2 + 0.05, None, "fade"), ("icon", S_(i_mn) - 0.04, None, "pop", *IC),
                                        ("title", E_(i_mn) + 0.35, None, "rise")], (1.0, 1.09, (540, 840), (540, 820))), "whip", 0.3)
    for k, s in enumerate(SEG):
        s["end"] = SEG[k + 1]["start"] if k + 1 < len(SEG) else total

    # subtitrări: cifre în loc de cuvinte unde e un număr
    num = {"*": {NUME[zi]: str(zi)}}
    num[i_l] = {NUME[luna]: str(luna)}; num[i_a] = {NUME[an]: str(an)}
    for k, x in enumerate([an, luna, zi]):
        num[st(f"trio{k}")] = {NUME[x]: str(x)}
    for k in range(5):
        num[st(f"miscari{k}")] = {NUME[k + 1]: str(k + 1)}
    num[w("intro_miscari", "five")] = {"five": "5"}
    num[i_nr + 1] = {NUME[sare]: str(sare)}
    num[st("cheie") + 1] = {NUME[sare]: str(sare)}
    num[i_mn] = {NUME[maine]: str(maine)}
    caps = R.Captions(tok, numerals=num, y=1450)

    def ov(path):
        return Image.open(path).convert("RGBA").resize((R.W, R.H), Image.LANCZOS)
    overlays = [dict(img=ov(f"{build}/hook/hook.png"), on=0.12, off=cut(st("calcul")) - 0.3),
                dict(img=ov(f"{build}/chips/follow.png"), on=S_(i_f) - 0.05, off=cut(st("munca")) - 0.2)]
    plan = dict(total=total, segments=SEG, captions=caps, overlays=overlays)

    # sound design (aceleași reguli ca în v3)
    wh = ["whoosh_0", "whoosh_3", "whoosh_2", "whoosh_1"]
    for k, s in enumerate(SEG[1:]):
        if s["trans"] == "flash":
            ev += [(s["start"], "sparkle_2", -15, 0.0, "on"), (s["start"], "tick_2", -12, 0.0, "on")]
        else:
            ev.append((s["start"], wh[k % 4], -7 if s["trans"] in ("push", "whip") else -12, -0.45 if k % 2 else 0.45, "peak"))
        if s["trans"] == "push":
            ev.append((s["start"], "boom_1", -20, 0.0, "on"))
    ev += [(0.0, "bowl_2", -9, 0.0, "on"), (0.05, "sparkle_1", -14, 0.2, "on"), (0.12, "card_3", -3, 0.0, "on")]
    ev += [(x, f"tick_{k % 4}", -11, -0.5 + k * 0.16, "on") for k, x in enumerate(dig)]
    ev += [(S_(i_res), "riser_2", -15, 0.0, "end"), (S_(i_res), "boom_3", -13, 0.0, "on")]
    ev += [(S_(i_l), "pop_2", -9, 0.0, "on"), (S_(i_a), "pop_2", -9, 0.0, "on")]
    for k in ["trio0", "trio1", "trio2"] + [f"miscari{k}" for k in range(5)] + ["cuplu", "single"] + [f"exemple{k}" for k in range(3)]:
        ev += [(cut(st(k)) + 0.05, "pop_1", -8, 0.0, "on"), (cut(st(k)) + 0.14, "card_3", -4, 0.25, "on")]
    ev += [(x, "pop_2", -10, -0.3 + 0.2 * k, "on") for k, x in enumerate(labs)]
    ev.append((cut(st("esenta")) + 0.05, "sparkle_3", -10, 0.0, "on"))
    ev += [(cut(st("intro_miscari")) + 0.05, "boom_2", -16, 0.0, "on"), (S_(i_nr), "tick_1", -9, 0.3, "on")]
    ev.append((cut(st(f"miscari{sare-1}")) + 0.35, "sparkle_2", -12, 0.0, "on"))
    ev += [(cut(st("recap")) + 0.05 + 0.08 * k, "tick_0", -12, -0.4 + 0.2 * k, "on") for k in range(5)]
    ev += [(S_(i_com), "pop_0", -6, 0.0, "on"), (S_(i_com) + 0.02, "sparkle_0", -12, 0.0, "on")]
    tk = cut(st("cheie"))
    ev += [(tk, "revswell_0", -11, 0.0, "end"), (tk, "boom_0", -12, 0.0, "on"), (tk + 0.03, "sparkle_0", -11, 0.0, "on"),
           (S_(i_s) - 0.03, "boom_1", -18, 0.0, "on"), (S_(i_f) - 0.05, "pop_0", -8, 0.0, "on"), (S_(i_f), "sparkle_3", -12, 0.0, "on")]
    ev += [(x - 0.1, "tick_1", -9, -0.3, "on") for x in chk] + [(x - 0.08, "pop_0", -12, -0.3, "on") for x in chk]
    ev.append((S_(i_sub), "tick_0", -10, 0.0, "on"))
    tm = cut(st("greseala"))
    ev += [(tm + 0.05, "boom_3", -10, 0.0, "on"), (tm, "drone_1", -11, 0.0, "on"), (cut(st("exemple2")), "drone_2", -13, 0.0, "on"),
           (S_(i_m), "boom_2", -14, 0.0, "on")]
    for xt in xs:
        ev += [(xt, "boom_1", -13, 0.0, "on"), (xt, "tick_3", -7, 0.0, "on")]
    ev += [(ua[0], "boom_2", -14, 0.0, "on"), (ua[2], "sparkle_2", -13, 0.0, "on")]
    ev += [(S_(i_mn), "riser_0", -14, 0.0, "end"), (S_(i_mn), "boom_3", -11, 0.0, "on"), (E_(len(tok) - 1) + 0.15, "bowl_0", -8, 0.0, "on")]
    i_s_end = sect["soapta"][1] - 1
    dips = [(tk - 0.55, tk + 0.05, -40), (S_(i_s) - 0.1, E_(i_s_end) + 0.15, -9), (tm, cut(st("teaser")), -6)]
    return plan, ev, dips, total


# ------------------------------------------------------------ descrierea standard pentru TikTok (SEO + conversie)
HASHTAGURI = "#numerology #numerologyreading #numerology101 #astrologytiktok #spiritualtiktok"
SITE_LIVE = False      # devine True odată cu pagina abonamentului (felia S8 a site-ului): abia atunci apare rândul cu linkul


def descriere(z, site_live=SITE_LIVE):
    """Același tipar în fiecare zi, cu data și numărul zilei în primul rând (ce caută oamenii pe TikTok)."""
    n = numere(z["data"])
    d = n["data"]
    luna = LUNI[d.month - 1].capitalize()
    a = articol(n["zi"])
    r = [f"{luna} {d.day}, {d.year} numerology: {a} {n['zi']} universal day 🔢",
         f"5 moves to make and the 1 mistake almost everyone makes on {a} {n['zi']} day.",
         "Which one are you doing first? Comment the number 👇",
         "Follow for tomorrow's reading."]
    if site_live:
        r.append("Your personal numeroscope (numerology + astrology from your birth date, time & place): link in bio ✨")
    r.append("🎙️ AI voice")                    # vocea e sintetică (ElevenLabs); imaginile sunt desenate din cod
    return "\n".join(r) + "\n\n" + HASHTAGURI


# ------------------------------------------------------------ vocea: curățare și mixaj
def pregateste_voce(mp3, wav):
    """Lanțul vocii: fără bubuit, mai puțin noroi, prezență, sibilante domolite, compresie ușoară; 48 kHz mono."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af",
                    "highpass=f=80,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1.2:g=2,deesser=i=0.35,"
                    "acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2,alimiter=limit=0.9",
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", wav], check=True)


def loudnorm(src, dst):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af",
                    f"loudnorm=I=-14:TP=-1.5:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                    f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
                    "-ar", "48000", "-c:a", "pcm_s16le", dst], check=True)


def clip(cale_json, encoder="libx264", preview_every=None):
    import sunet2
    z = json.load(open(cale_json, encoding="utf-8"))
    n = numere(z["data"])
    for k in ("zi", "luna", "an", "maine"):
        if z["numere"][k] != n[k]:
            raise ValueError(f"numărul „{k}” din fișier ({z['numere'][k]}) nu e cel calculat ({n[k]})")
    aud = f"{ROOT}/audio_zile/{z['data']}"
    build = f"{ROOT}/build/zile/{z['data']}"
    out = f"{ROOT}/out/sofia_{z['data']}.mp4"
    if not os.path.exists(f"{aud}/voice.wav"):
        pregateste_voce(f"{aud}/voice_raw.mp3", f"{aud}/voice.wav")
    tok, sect, pot = cuvinte(z, json.load(open(f"{aud}/words.json"))["words"])
    print(f"aliniere: {pot:.0%} din cuvinte potrivite exact")
    cadre(z, n, build)
    with wave.open(f"{aud}/voice.wav") as wv:
        v = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    rms = np.sqrt(np.convolve(v ** 2, np.ones(1440) / 1440, mode="same"))[::480]
    rms /= rms.max()
    mouth = R.viseme_track(tok, lambda t: float(rms[min(len(rms) - 1, max(0, int(t * 100)))]))
    plan, ev, dips, total = plan_zi(z, n, tok, sect, build, mouth)
    lib = sunet2.Lib(f"{ROOT}/sunete")
    sunet2.mix(f"{aud}/voice.wav", f"{ROOT}/sunete/music_0.wav", f"{aud}/mix.wav", total, ev, lib, music_db=-11.0, duck_db=-8.0, dips=dips)
    loudnorm(f"{aud}/mix.wav", f"{aud}/mix_norm.wav")
    print(f"plan: {total:.1f} s, {len(plan['segments'])} cadre, {len(ev)} efecte")
    R2.render(plan, out, f"{aud}/mix_norm.wav", encoder=encoder, preview_every=preview_every)
    return out


if __name__ == "__main__":
    z = json.load(open(sys.argv[1], encoding="utf-8"))
    if sys.argv[2] == "text":
        t = text_voce(z)
        print(t)
        print(f"\n{len(t.split())} cuvinte", file=sys.stderr)
    elif sys.argv[2] == "descriere":
        print(descriere(z))
    elif sys.argv[2] == "cadre":
        cadre(z, numere(z["data"]), f"{ROOT}/build/zile/{z['data']}")
    else:
        clip(sys.argv[1], preview_every=int(sys.argv[3]) if len(sys.argv) > 3 else None)
