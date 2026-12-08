"""Formatul 4 al clipului (din 8 dec. 2026): ~62 s, două tempouri, făcut pentru reținere.

Tempoul 1 (până la „But the mistake…”): rapid, cadru nou la 1–2 s, muzică cu puls.
  cârlig cu mișcare din primul cadru (cifra izbește ecranul, raze, flash) → „născut pe…” (interactiv)
  → Sofia cu tăieturi („5 moves, #k e cea sărită”) → cele 5 mișcări, fiecare cu tăietură la mijloc, bară de progres.
Tempoul 2: trecere prin negru, muzica se schimbă (ambientală), cadre lungi, lente:
  greșeala → 3 exemple cu X → umbra → Sofia în prim-plan (șoapta) → muncă/dragoste/singur → comentariul
  → „And tomorrow?” → cadrul de final, făcut ca primul (bucla).

Refolosește din zi.py numerele, cadrele de bază, vocea, mixajul și descrierea.

  python3 zi4.py zile4/<data>.json text    -> textul pentru voce
  python3 zi4.py zile4/<data>.json cadre   -> doar cadrele (de verificat înainte de voce)
  python3 zi4.py zile4/<data>.json clip    -> clipul (cere audio_zile/<data>/voice_raw.mp3 și words.json)
"""
import datetime, difflib, json, math, os, sys, wave
import numpy as np
from PIL import Image, ImageDraw
import zi as Z
from zi import C, C3, R, R2, NUME, LUNI, LUNI_SCURT, articol, norm, numere, e, fit

ROOT = Z.ROOT
FORMAT = 4
ORDINE = ["carlig", "interactiv", "intro", "miscari", "greseala", "exemple", "umbra", "soapta", "aplicat", "cta", "teaser"]
MUZICA_RAPIDA = "music_puls"          # sunete/music_puls.wav: puls 124 BPM pentru tempoul 1
MUZICA_LENTA = "music_0"              # ambientala de până acum, pentru tempoul 2
GOLD = C.GOLD
GOLD_LT = C.GOLD_LT


def ordinal(n):
    s = "TH" if 10 <= n % 100 <= 20 else {1: "ST", 2: "ND", 3: "RD"}.get(n % 10, "TH")
    return f"{n}{s}"


def zile_nastere(zi):
    """Zilele lunii (1–31) care se reduc la cifra zilei: „născut pe 5, 14 sau 23?”."""
    return [d for d in range(1, 32) if Z.reduce(sum(int(c) for c in str(d))) == zi]


# ------------------------------------------------------------ textul pentru voce și cuvintele lui
def bucati(z):
    t = z["text"]
    out = []
    for k in ORDINE:
        v = t[k]
        out += [(f"{k}{i}", s) for i, s in enumerate(v)] if isinstance(v, list) else [(k, v)]
    return out


def text_voce(z):
    parti = []
    for k, s in bucati(z):
        if k == "soapta":
            parti.append(f"{Z.ETICHETA_SOAPTA} {s}")
        elif k == "aplicat":
            parti.append(f"{Z.ETICHETA_INAPOI} {s}")
        else:
            parti.append(s)
    return " ".join(parti)


def cuvinte(z, scribe):
    """Ca zi.cuvinte, pe secțiunile formatului 4."""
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
            for k in range(i2 - i1):
                tok[i1 + k]["start"] = s0 + (s1 - s0) * k / (i2 - i1)
                tok[i1 + k]["end"] = s0 + (s1 - s0) * (k + 1) / (i2 - i1)
    fara = [i for i, t in enumerate(tok) if "start" not in t]
    if fara:
        raise RuntimeError(f"cuvinte fără timp: {[tok[i]['text'] for i in fara][:10]}")
    return tok, sect, sum(1 for x, y in zip(a, b) if x == y) / max(1, len(a))


# ------------------------------------------------------------ cadre
def burst(out, pal, seed, numeral, chip, linii):
    """Cadrul-explozie (primul și ultimul): raze care se rotesc, cifra uriașă, eticheta cu data, două rânduri de cârlig."""
    os.makedirs(out, exist_ok=True)
    d, b = C.sky(pal, seed, cy=900)
    C.render(C.svg(b, d), f"{out}/bg.png")
    raze = "".join(
        f'<path d="M 540 900 L {540 + 1900 * math.cos(a - 0.045):.0f} {900 + 1900 * math.sin(a - 0.045):.0f} '
        f'L {540 + 1900 * math.cos(a + 0.045):.0f} {900 + 1900 * math.sin(a + 0.045):.0f} Z" fill="url(#rz)" '
        f'opacity="{0.55 if k % 2 else 0.3}"/>'
        for k in range(24) for a in [k * 2 * math.pi / 24])
    dr = ('<radialGradient id="rz" cx="540" cy="900" r="1100" gradientUnits="userSpaceOnUse">'
          f'<stop offset="0" stop-color="{GOLD_LT}" stop-opacity="0.75"/><stop offset="0.5" stop-color="{GOLD}" stop-opacity="0.18"/>'
          f'<stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>')
    C.render(C.svg(raze + f'<circle cx="540" cy="900" r="330" fill="{GOLD}" opacity="0.16" filter="url(#glow)"/>', dr), f"{out}/rays.png")
    C.render(C.svg(C.glow_text(540, 1030, numeral, 500 if len(numeral) == 1 else 380, font=C.CAP, weight=600, gop=0.95, ls=0,
                               fill="#fff4d6")), f"{out}/num.png")
    C.render(C.svg(C3.pill(540, 330, chip, size=40, pad=44, fill="#2a1650", op=0.88)), f"{out}/chip.png")
    for i, ln in enumerate(linii):
        C.render(C.svg(C.glow_text(540, 1196 + i * 92, e(ln), fit(ln, 80, 980), gop=0.8, ls=4, fill="#fff6e0")), f"{out}/t{i}.png")


def cadre(z, n, out):
    ec = z["ecran"]
    d, zi, maine = n["data"], n["zi"], n["maine"]
    os.makedirs(out, exist_ok=True)
    A = articol(zi).upper()
    burst(f"{out}/burst", "plum", 81, str(zi), f"{LUNI_SCURT[d.month-1]} {d.day} · NUMEROLOGY", ec["carlig"]["titlu"])
    m2 = d + datetime.timedelta(days=1)
    burst(f"{out}/burst_maine", "violet", 82, str(maine), f"TOMORROW · {LUNI_SCURT[m2.month-1]} {m2.day}", ec["teaser"]["titlu"])
    # „născut pe…”
    o = f"{out}/born"; os.makedirs(o, exist_ok=True)
    dd, b = C.sky("teal", 83)
    C.render(C.svg(b + C.medallion(cy=860, r=300), dd), f"{o}/bg.png")
    C.render(C.svg(f'<text x="540" y="560" text-anchor="middle" font-family="{C.CAP}" font-weight="600" font-size="60" '
                   f'letter-spacing="10" fill="{GOLD_LT}">BORN ON THE</text>'), f"{o}/l0.png")
    zile = " · ".join(ordinal(x) for x in zile_nastere(zi))
    C.render(C.svg(C.glow_text(540, 900, zile, fit(zile, 120, 960), gop=0.8, ls=2, fill="#fff4d6")), f"{o}/l1.png")
    C.render(C.svg(C3.pill(540, 1160, "THIS ONE IS ABOUT YOU", size=40, pad=48, fill="#14445a", op=0.92)), f"{o}/l2.png")
    # cele 5 mișcări
    sare = ec["sare"]
    pals = ["violet", "teal", "blue", "plum", "violet"]
    for k, m in enumerate(ec["miscari"]):
        C.card(f"{out}/act{k}", pals[k], 10 + k, icon=m["icon"], title=tuple(e(t) for t in m["titlu"]),
               kicker=f"MOVE {k+1} OF 5", sub=("★  THE ONE PEOPLE SKIP",) if k + 1 == sare else ())
    # tempoul 2
    C.words_card(f"{out}/mistake", "ember", 68, [("THE", 64), ("MISTAKE", 132)], kicker=f"ON {A} {zi} DAY")
    for k, x in enumerate(ec["exemple"]):
        C.card(f"{out}/av{k}", "ember", 31 + k, icon=x["icon"], title=tuple(e(t) for t in x["titlu"]), cross=True, counter=f"{k+1} / 3")
    u = ec["umbra"]["cuvinte"]
    C.words_card(f"{out}/shadow", "plum", 40, [(e(u[0]), fit(u[0], 120)), (e(u[1]), 52), (e(u[2]), fit(u[2], 150))],
                 kicker=f"THE SHADOW OF {zi}")
    C.checklist(f"{out}/aplicat", "amber", 21, "TOMORROW, IN 3 LINES", [e(x) for x in ec["aplicat"]["randuri"]])
    C3.recap(f"{out}/recap", [e(m["recap"]) for m in ec["miscari"]])
    o = f"{out}/chips"; os.makedirs(o, exist_ok=True)
    C.render(C.svg(C3.pill(540, 300, f"5 MOVES · #{sare} IS THE ONE PEOPLE SKIP", size=36, pad=40, fill="#3a2366", op=0.9)),
             f"{o}/intro.png")
    C.render(C.svg(C3.pill(540, 1690, "FOLLOW FOR TOMORROW", size=40, pad=50, fill="#3a2366", op=0.9)), f"{o}/follow.png")


class Burst(R2.Card):
    """Cardul-explozie: razele se rotesc continuu sub cifră (mișcare din primul cadru)."""
    def __init__(self, folder, events, cam, viteza=9.0):
        super().__init__(folder, events, cam)
        self.bg0 = self.bg
        self.rays = R.load(f"{folder}/rays.png")
        self.viteza = viteza

    def frame(self, t, lt, dur):
        k = self.bg0.size[0] / R.W
        r = self.rays.rotate(-self.viteza * t, resample=Image.BICUBIC, center=(540 * k, 900 * k))
        self.bg = Image.alpha_composite(self.bg0, r)
        return super().frame(t, lt, dur)


class Progres:
    """Bara de progres a celor 5 mișcări, sus: se umple la fiecare mișcare."""
    def __init__(self, porniri, t_on, t_off):
        self.p, self.on, self.off = porniri, t_on, t_off

    def __call__(self, fr, t):
        if not (self.on <= t < self.off + 0.3):
            return fr
        a = min(1.0, (t - self.on) / 0.25) * (1 - min(1.0, max(0.0, (t - self.off) / 0.3)))
        lay = Image.new("RGBA", (R.W, 60), (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay)
        x0, gap, w = 150, 14, (780 - 4 * 14) / 5
        for k in range(5):
            x = x0 + k * (w + gap)
            dr.rounded_rectangle((x, 22, x + w, 34), 6, fill=(255, 246, 224, int(70 * a)))
            f = 0.0 if t < self.p[k] else min(1.0, (t - self.p[k]) / 0.3)
            if f > 0:
                dr.rounded_rectangle((x, 22, x + w * f, 34), 6, fill=(232, 196, 120, int(255 * a)))
        fr.alpha_composite(lay, (0, 130))
        return fr


def flash_start(fr, t):
    if t < 0.3:
        alb = Image.new("RGBA", fr.size, (255, 244, 225, int(255 * 0.75 * (1 - t / 0.3))))
        fr = Image.alpha_composite(fr, alb)
    return fr


# ------------------------------------------------------------ planul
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

    zi, maine, sare = n["zi"], n["maine"], ec["sare"]
    total = E_(len(tok) - 1) + 1.8
    sofia = f"{ROOT}/build/sofia"
    IC = (540, 800)
    SEG = []

    def add(t, scene, trans="xfade", d=0.4):
        SEG.append(dict(start=t, scene=scene, trans=trans, tdur=d))

    def card_ev(t0, kicker=True, counter=False, extra=()):
        ev = [("icon", t0 + 0.04, None, "pop", *IC), ("title", t0 + 0.1, None, "rise")]
        if kicker: ev.append(("kicker", t0 + 0.02, None, "fade"))
        if counter: ev.append(("counter", t0 + 0.2, None, "fade"))
        return ev + list(extra)

    # ---------------- tempoul 1
    i_mist = w("carlig", "mistake")
    bev = [("num", 0.0, None, "stamp", 540, 900), ("chip", 0.12, None, "rise"), ("t0", 0.3, None, "rise"), ("t1", 0.45, None, "rise")]
    add(0.0, Burst(f"{build}/burst", bev, (1.24, 1.0, (540, 960), (540, 900))))
    add(S_(i_mist) - 0.03, Burst(f"{build}/burst", bev, (1.13, 1.2, (540, 1180), (540, 1160))), "cut", 0.001)
    t_b = cut(st("interactiv"))
    born = [("l0", t_b + 0.05, None, "rise"), ("l1", t_b + 0.3, None, "stamp", 540, 880),
            ("l2", S_(w("interactiv", "about")) - 0.05, None, "pop", 540, 1160)]
    add(t_b, R2.Card(f"{build}/born", born, (1.0, 1.1, (540, 880), (540, 860))), "whip", 0.22)
    t_i = cut(st("intro")); i_nr = w("intro", "number")
    add(t_i, R2.Sofia2(sofia, mouth, 1, [(0.0, 1.02, 1.07, (540, 860)), (S_(i_nr) - t_i - 0.03, 1.26, 1.32, (540, 800))]), "flash", 0.14)
    porniri = []
    for k in range(5):
        t = cut(st(f"miscari{k}")); porniri.append(t)
        i0, i1 = sect[f"miscari{k}"]
        i_p = min(i0 + 3, i1 - 1)                          # tăietura de la mijloc, pe al 4-lea cuvânt
        extra = [("sub0", S_(i_p), None, "pop", 540, 1262)] if k + 1 == sare else []
        evk = card_ev(t, counter=False, extra=extra)
        add(t, R2.Card(f"{build}/act{k}", evk, (1.0, 1.05, (540, 880), (540, 860))), "whip", 0.2)
        add(S_(i_p) - 0.02, R2.Card(f"{build}/act{k}", evk, (1.1, 1.13, (540, 760), (540, 750))), "cut", 0.001)
    # ---------------- tempoul 2
    t_g = cut(st("greseala")); i_m = w("greseala", "mistake")
    add(t_g, R2.Card(f"{build}/mistake", [("kicker", t_g + 0.3, None, "slow"), ("w0", t_g + 0.35, None, "slow"),
                                          ("w1", S_(i_m) - 0.05, None, "stamp", 540, 830)], (1.0, 1.12, (540, 840), (540, 840))),
        "dip", 0.55)
    xs = []
    for k, x in enumerate(ec["exemple"]):
        t = cut(st(f"exemple{k}")); xt = S_(w(f"exemple{k}", x["x"])); xs.append(xt)
        add(t, R2.Card(f"{build}/av{k}", card_ev(t, kicker=False, counter=True, extra=[("x", xt, None, "stamp", *IC)]),
                       (1.0, 1.06, (540, 860), (540, 820))), "xfade", 0.45)
    t_u = cut(st("umbra")); ua = [S_(w("umbra", x)) for x in ec["umbra"]["ancore"]]
    add(t_u, R2.Card(f"{build}/shadow", [("kicker", t_u + 0.1, None, "slow"), ("w0", ua[0] - 0.04, None, "slow"),
                                         ("w1", ua[1] - 0.04, None, "rise"), ("w2", ua[2] - 0.04, None, "pop", 540, 960)],
                     (1.06, 1.0, (540, 820), (540, 820))), "xfade", 0.5)
    t_s = cut(st("soapta"))
    add(t_s, R2.Sofia2(sofia, mouth, 2, [(0.0, 1.2, 1.34, (540, 800))]), "xfade", 0.5)
    t_a = cut(st("aplicat")); ap = ec["aplicat"]
    rows = [S_(w("aplicat", x)) for x in ap["ancore"]]
    ape = [(f"row{k}", x - 0.05, None, "rise") for k, x in enumerate(rows)] + \
          [(f"chk{k}", x + 0.55, None, "pop", 190, 760 + 170 * k) for k, x in enumerate(rows)]
    add(t_a, R2.Card(f"{build}/aplicat", ape, (1.0, 1.05, (540, 930), (540, 930))), "xfade", 0.45)
    t_c = cut(st("cta")); i_com = w("cta", "comment")
    add(t_c, R2.Card(f"{build}/recap", [(f"r{k}", t_c + 0.08 + 0.12 * k, None, "rise") for k in range(5)]
                     + [("pill", S_(i_com) - 0.05, None, "pulse")], (1.0, 1.04, (540, 900), (540, 900))), "push", 0.4)
    t_t = cut(st("teaser"))
    add(t_t, R2.Sofia2(sofia, mouth, 3, [(0.0, 1.06, 1.12, (540, 850))]), "xfade", 0.4)
    m2 = n["data"] + datetime.timedelta(days=1)
    i_dec = w("teaser", LUNI[m2.month - 1].lower()); i_mn = w("teaser", NUME[maine], i_dec)
    t_f = cut(i_dec)
    fev = [("chip", t_f + 0.05, None, "rise"), ("num", S_(i_mn) - 0.03, None, "stamp", 540, 900),
           ("t0", E_(i_mn) + 0.1, None, "rise"), ("t1", E_(i_mn) + 0.25, None, "rise")]
    add(t_f, Burst(f"{build}/burst_maine", fev, (1.0, 1.1, (540, 900), (540, 900)), viteza=5.0), "whip", 0.3)
    for k, s in enumerate(SEG):
        s["end"] = SEG[k + 1]["start"] if k + 1 < len(SEG) else total

    # subtitrări: cifre în loc de cuvinte unde e un număr
    num = {"*": {NUME[zi]: str(zi)}}
    num[w("intro", "five")] = {"five": "5"}
    num[i_nr + 1] = {NUME[sare]: str(sare)}
    for k in range(5):
        num[st(f"miscari{k}")] = {NUME[k + 1]: str(k + 1)}
    num[i_mn] = {NUME[maine]: str(maine)}
    caps = R.Captions(tok, numerals=num, y=1480)

    def ov(path):
        return Image.open(path).convert("RGBA").resize((R.W, R.H), Image.LANCZOS)
    i_fol = w("teaser", "follow")
    overlays = [dict(img=ov(f"{build}/chips/intro.png"), on=t_i + 0.1, off=porniri[0] - 0.2),
                dict(img=ov(f"{build}/chips/follow.png"), on=S_(i_fol) - 0.05, off=total)]
    plan = dict(total=total, segments=SEG, captions=caps, overlays=overlays,
                dyn=[flash_start, Progres(porniri, t_i + 0.1, t_g - 0.25)])

    # ---------------- sunetul
    ev = []
    wh = ["whoosh_0", "whoosh_3", "whoosh_2", "whoosh_1"]
    for k, s in enumerate(SEG[1:]):
        if s["trans"] == "cut":
            ev += [(s["start"], "tick_2", -9, 0.2, "on"), (s["start"], "pop_2", -13, -0.2, "on")]
        elif s["trans"] in ("whip", "push"):
            ev.append((s["start"], wh[k % 4], -7, -0.45 if k % 2 else 0.45, "peak"))
        elif s["trans"] == "flash":
            ev += [(s["start"], "sparkle_2", -14, 0.0, "on"), (s["start"], "tick_2", -11, 0.0, "on")]
    ev += [(0.0, "boom_3", -6, 0.0, "on"), (0.0, "sparkle_1", -11, 0.2, "on"), (0.02, "card_3", -3, 0.0, "on"),
           (0.3, "tick_0", -12, -0.3, "on"), (0.45, "tick_1", -12, 0.3, "on")]
    ev += [(t_b + 0.3, "pop_1", -7, 0.0, "on"), (born[2][1], "sparkle_0", -11, 0.0, "on"), (born[2][1], "pop_0", -9, 0.0, "on")]
    for k, t in enumerate(porniri):
        ev += [(t + 0.04, "pop_1", -8, 0.0, "on"), (t + 0.1, "card_3", -5, 0.25, "on"), (t + 0.02, f"tick_{k % 4}", -10, -0.4 + 0.2 * k, "on")]
    ev.append((porniri[sare - 1] + 0.3, "sparkle_2", -12, 0.0, "on"))
    ev += [(t_g, "revswell_0", -10, 0.0, "end"), (t_g + 0.3, "boom_0", -9, 0.0, "on"), (t_g + 0.3, "drone_1", -12, 0.0, "on"),
           (S_(i_m), "boom_2", -14, 0.0, "on")]
    for xt in xs:
        ev += [(xt, "boom_1", -14, 0.0, "on"), (xt, "tick_3", -8, 0.0, "on")]
    ev += [(ua[0], "boom_2", -15, 0.0, "on"), (ua[2], "sparkle_2", -13, 0.0, "on"), (t_s, "bowl_1", -14, 0.0, "on")]
    ev += [(x - 0.05, "tick_1", -11, -0.3, "on") for x in rows] + [(x + 0.55, "pop_0", -12, -0.3, "on") for x in rows]
    ev += [(t_c + 0.08 + 0.12 * k, "tick_0", -12, -0.4 + 0.2 * k, "on") for k in range(5)]
    ev += [(S_(i_com), "pop_0", -6, 0.0, "on"), (S_(i_com) + 0.02, "sparkle_0", -12, 0.0, "on")]
    ev += [(S_(i_mn), "riser_0", -14, 0.0, "end"), (S_(i_mn), "boom_3", -9, 0.0, "on"), (E_(len(tok) - 1) + 0.15, "bowl_0", -8, 0.0, "on")]
    i_s0, i_s1 = sect["soapta"]
    dips = [(S_(i_s0) - 0.1, E_(i_s1 - 1) + 0.15, -9)]
    return plan, ev, dips, total, t_g


# ------------------------------------------------------------ muzica în două tempouri
def muzica(out_wav, total, t_sw):
    """Pulsul până la t_sw (oprit brusc, pe trecerea prin negru), apoi ambientala, intrată ușor după 0,4 s."""
    import sunet2
    sr = sunet2.SR
    n = int(total * sr)
    a = sunet2.rd(f"{ROOT}/sunete/{MUZICA_RAPIDA}.wav")
    b = sunet2.rd(f"{ROOT}/sunete/{MUZICA_LENTA}.wav")[int(20 * sr):]
    i = int(t_sw * sr)
    x = np.zeros((n, 2), dtype=np.float32)
    seg = a[: min(i, len(a))]
    x[: len(seg)] = seg / (np.sqrt((seg ** 2).mean()) + 1e-9)
    f = int(0.06 * sr)
    x[max(0, i - f): i] *= np.linspace(1, 0, min(f, i))[:, None]
    j = i + int(0.4 * sr)
    rest = b[: n - j] / (np.sqrt((b[: n - j] ** 2).mean()) + 1e-9) * 0.7
    x[j: j + len(rest)] = rest
    x[j: j + int(1.5 * sr)] *= np.linspace(0, 1, min(int(1.5 * sr), n - j))[:, None]
    sunet2.wr(out_wav, x * 0.25)


def clip(cale_json, encoder="libx264", preview_every=None):
    import sunet2
    z = json.load(open(cale_json, encoding="utf-8"))
    n = numere(z["data"])
    for k in ("zi", "luna", "an", "maine"):
        if z["numere"][k] != n[k]:
            raise ValueError(f"numărul „{k}” din fișier ({z['numere'][k]}) nu e cel calculat ({n[k]})")
    aud = f"{ROOT}/audio_zile/{z['data']}"
    build = f"{ROOT}/build/zile/{z['data']}"
    os.makedirs(f"{ROOT}/out", exist_ok=True)
    out = f"{ROOT}/out/sofia_{z['data']}.mp4"
    if not os.path.exists(f"{aud}/voice.wav"):
        Z.pregateste_voce(f"{aud}/voice_raw.mp3", f"{aud}/voice.wav")
    tok, sect, pot = cuvinte(z, json.load(open(f"{aud}/words.json"))["words"])
    print(f"aliniere: {pot:.0%} din cuvinte potrivite exact")
    cadre(z, n, build)
    with wave.open(f"{aud}/voice.wav") as wv:
        v = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    rms = np.sqrt(np.convolve(v ** 2, np.ones(1440) / 1440, mode="same"))[::480]
    rms /= rms.max()
    mouth = R.viseme_track(tok, lambda t: float(rms[min(len(rms) - 1, max(0, int(t * 100)))]))
    plan, ev, dips, total, t_sw = plan_zi(z, n, tok, sect, build, mouth)
    muzica(f"{aud}/muzica.wav", total, t_sw)
    lib = sunet2.Lib(f"{ROOT}/sunete")
    sunet2.mix(f"{aud}/voice.wav", f"{aud}/muzica.wav", f"{aud}/mix.wav", total, ev, lib, music_db=-10.0, duck_db=-8.0, dips=dips)
    Z.loudnorm(f"{aud}/mix.wav", f"{aud}/mix_norm.wav")
    print(f"plan: {total:.1f} s, {len(plan['segments'])} cadre, {len(ev)} efecte, tempoul 2 de la {t_sw:.1f} s")
    R2.render(plan, out, f"{aud}/mix_norm.wav", encoder=encoder, preview_every=preview_every)
    return out


if __name__ == "__main__":
    z = json.load(open(sys.argv[1], encoding="utf-8"))
    if sys.argv[2] == "text":
        t = text_voce(z)
        print(t)
        print(f"\n{len(t.split())} cuvinte", file=sys.stderr)
    elif sys.argv[2] == "cadre":
        cadre(z, numere(z["data"]), f"{ROOT}/build/zile/{z['data']}")
    else:
        clip(sys.argv[1], preview_every=int(sys.argv[3]) if len(sys.argv) > 3 else None)
