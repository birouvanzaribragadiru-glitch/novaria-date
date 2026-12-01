"""Cadrele v2: cărți cu iconițe, numere, liste, formula — desenate în cod.

Fiecare carte are straturi separate (fundal, medalion, iconiță, titlu, ...) ca
motorul să le anime pe rând: iconița „pocnește”, titlul urcă, X-ul se desenează.
"""
import math, os, random, subprocess
from sofia_art import GOLD, GOLD_LT

W, H = 1080, 1920
SCALE = 1.15
CAP = "Cinzel"
NUM = "Cormorant Garamond"
LINE = "#f1d99a"
ROSE = "#e9918f"

PALETTES = {
    "violet": ("#3b2366", "#1b1236", "#0a0817"),
    "teal":   ("#14445a", "#0b2133", "#04080e"),
    "plum":   ("#4c1f4a", "#22102b", "#0a0610"),
    "blue":   ("#22307a", "#111836", "#06070f"),
    "amber":  ("#61391c", "#2a1631", "#0a0612"),
    "ember":  ("#521624", "#220a1a", "#08040a"),
}


def svg(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<defs>{defs}'
            '<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="16"/></filter>'
            '<filter id="glow6" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>'
            f'</defs>{body}</svg>')


def render(text, out_png):
    p = out_png[:-4] + ".svg"
    open(p, "w", encoding="utf-8").write(text)
    subprocess.run(["rsvg-convert", "-w", str(int(W * SCALE)), "-o", out_png, p], check=True)


def sky(pal, seed, cy=820):
    top, mid, bot = PALETTES[pal]
    rnd = random.Random(seed)
    st = "".join(f'<circle cx="{rnd.uniform(0,W):.0f}" cy="{rnd.uniform(0,H):.0f}" r="{rnd.choice([0.8,1,1.3,1.8,2.4])}" '
                 f'fill="#fff6e0" opacity="{rnd.uniform(0.15,0.85):.2f}"/>' for _ in range(190))
    d = (f'<radialGradient id="sk" cx="540" cy="{cy}" r="1300" gradientUnits="userSpaceOnUse">'
         f'<stop offset="0" stop-color="{top}"/><stop offset="0.45" stop-color="{mid}"/><stop offset="1" stop-color="{bot}"/></radialGradient>')
    return d, f'<rect width="{W}" height="{H}" fill="url(#sk)"/>{st}'


def medallion(cx=540, cy=800, r=235):
    ticks = "".join(
        f'<line x1="{cx+(r+8)*math.cos(a):.1f}" y1="{cy+(r+8)*math.sin(a):.1f}" x2="{cx+(r+(20 if k%6==0 else 14))*math.cos(a):.1f}" '
        f'y2="{cy+(r+(20 if k%6==0 else 14))*math.sin(a):.1f}" stroke="{GOLD}" stroke-width="1.4" opacity="0.5"/>'
        for k in range(54) for a in [k * 2 * math.pi / 54])
    return (f'<circle cx="{cx}" cy="{cy}" r="{r+60}" fill="{GOLD}" opacity="0.07" filter="url(#glow)"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#000" opacity="0.18"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GOLD}" stroke-width="2.2" opacity="0.7"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r-22}" fill="none" stroke="{GOLD}" stroke-width="1" opacity="0.35" stroke-dasharray="2 9"/>'
            + ticks)


def glow_text(x, y, txt, size, font=CAP, weight=600, fill=GOLD_LT, gop=0.6, ls=4, anchor="middle"):
    a = (f'x="{x}" y="{y}" text-anchor="{anchor}" font-family="{font}" font-weight="{weight}" '
         f'font-size="{size}" letter-spacing="{ls}"')
    return (f'<text {a} fill="{GOLD}" opacity="{gop}" filter="url(#glow6)">{txt}</text>'
            f'<text {a} fill="{fill}">{txt}</text>')


# ------------------------------------------------------------ iconițe (linie aurie, cutie ~300 px)

def _g(paths, sw=11, col=LINE):
    return (f'<g fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">'
            f'{paths}</g>')

ICONS = {
    "house_fix": _g('<path d="M -120 0 L 0 -100 L 120 0"/><path d="M -88 -24 L -88 105 L 88 105 L 88 -24"/>'
                    '<path d="M -24 105 L -24 45 L 24 45 L 24 105"/>'
                    '<g transform="translate(78 62) rotate(45)"><path d="M 0 -18 L 0 70"/>'
                    '<path d="M -20 -40 A 24 24 0 1 0 20 -40 L 9 -24 L -9 -24 Z" stroke-width="9"/></g>'),
    "bowl": _g('<path d="M -125 10 L 125 10 C 120 90 60 125 0 125 C -60 125 -120 90 -125 10 Z"/>'
               '<path d="M -45 135 L 45 135"/>'
               '<path d="M -50 -25 C -75 -55 -25 -75 -50 -110"/><path d="M 0 -25 C -25 -55 25 -75 0 -110"/>'
               '<path d="M 50 -25 C 25 -55 75 -75 50 -110"/>'),
    "calendar": _g('<rect x="-118" y="-92" width="236" height="210" rx="22"/><path d="M -118 -38 L 118 -38"/>'
                   '<path d="M -60 -120 L -60 -70"/><path d="M 60 -120 L 60 -70"/>'
                   '<path d="M -52 38 L -12 78 L 62 2" stroke-width="14"/>'),
    "talk": _g('<path d="M -130 -100 L 20 -100 Q 50 -100 50 -70 L 50 -10 Q 50 20 20 20 L -60 20 L -100 55 L -95 20 L -130 20 '
               'Q -160 20 -160 -10 L -160 -70 Q -160 -100 -130 -100 Z"/>'
               '<path d="M 0 40 L 130 40 Q 160 40 160 70 L 160 120 Q 160 150 130 150 L 115 150 L 120 185 L 80 150 '
               'L 0 150 Q -30 150 -30 120 L -30 70 Q -30 40 0 40 Z"/>'
               '<path d="M -110 -42 L -10 -42 M 20 95 L 110 95" stroke-width="8"/>'),
    "rings": _g('<circle cx="-42" cy="10" r="72"/><circle cx="42" cy="10" r="72"/>'
                '<path d="M -42 -62 L -54 -92 L -30 -92 Z" stroke-width="7"/>'),
    "book": _g('<path d="M 0 -60 C -40 -92 -100 -92 -130 -72 L -130 90 C -100 70 -40 70 0 100 '
               'C 40 70 100 70 130 90 L 130 -72 C 100 -92 40 -92 0 -60 Z"/><path d="M 0 -60 L 0 100"/>'
               '<path d="M -100 -30 L -30 -20 M -100 10 L -30 18 M 30 -20 L 100 -30 M 30 18 L 100 10" stroke-width="7"/>'),
    "bricks": _g('<rect x="-130" y="40" width="125" height="70" rx="6"/><rect x="5" y="40" width="125" height="70" rx="6"/>'
                 '<rect x="-68" y="-40" width="125" height="70" rx="6"/>'
                 '<path d="M 80 -40 L 80 -110 M 50 -75 L 110 -75" stroke-width="9"/>'),
    "shield": _g('<path d="M 0 -130 L 110 -88 L 110 10 C 110 85 55 122 0 140 C -55 122 -110 85 -110 10 L -110 -88 Z"/>'
                 '<path d="M -55 25 L 0 -22 L 55 25 M -38 12 L -38 70 L 38 70 L 38 12"/>'),
    "briefcase": _g('<rect x="-130" y="-55" width="260" height="170" rx="20"/>'
                    '<path d="M -45 -55 L -45 -92 Q -45 -100 -37 -100 L 37 -100 Q 45 -100 45 -92 L 45 -55"/>'
                    '<path d="M -130 15 L 130 15"/><rect x="-18" y="2" width="36" height="28" rx="5" stroke-width="7"/>'),
    "heart": _g('<path d="M 0 115 C -160 10 -120 -115 0 -48 C 120 -115 160 10 0 115 Z"/>'),
    "people": _g('<circle cx="0" cy="-55" r="38"/><path d="M -75 80 C -75 10 75 10 75 80"/>'
                 '<circle cx="-105" cy="-25" r="28"/><path d="M -160 85 C -160 30 -110 20 -82 38"/>'
                 '<circle cx="105" cy="-25" r="28"/><path d="M 160 85 C 160 30 110 20 82 38"/>'),
    "wrench": _g('<g transform="rotate(45)"><path d="M 0 -30 L 0 120"/>'
                 '<path d="M -34 -66 A 40 40 0 1 0 34 -66 L 16 -40 L -16 -40 Z" stroke-width="10"/></g>'),
    "coins": _g('<ellipse cx="-30" cy="70" rx="85" ry="28"/><path d="M -115 70 L -115 40 M 55 70 L 55 40"/>'
                '<ellipse cx="-30" cy="40" rx="85" ry="28"/><path d="M -115 40 L -115 10 M 55 40 L 55 10"/>'
                '<ellipse cx="-30" cy="10" rx="85" ry="28"/>'
                '<circle cx="75" cy="-60" r="55"/><path d="M 75 -88 L 75 -32 M 58 -75 Q 75 -90 92 -75 Q 58 -60 92 -45 Q 75 -30 58 -45" stroke-width="7"/>'),
    "yes": f'<text x="0" y="45" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="150" '
           f'fill="none" stroke="{LINE}" stroke-width="5" letter-spacing="6">YES</text>',
    "eye": _g('<path d="M -140 0 C -80 -80 80 -80 140 0 C 80 80 -80 80 -140 0 Z"/><circle r="42"/><circle r="12" fill="#f1d99a"/>'),
}


def x_mark(cx=540, cy=800, r=150):
    return (f'<g stroke="{ROSE}" stroke-width="18" stroke-linecap="round" opacity="0.95">'
            f'<path d="M {cx-r} {cy-r} L {cx+r} {cy+r}"/><path d="M {cx+r} {cy-r} L {cx-r} {cy+r}"/></g>'
            f'<g stroke="{ROSE}" stroke-width="40" stroke-linecap="round" opacity="0.25" filter="url(#glow6)">'
            f'<path d="M {cx-r} {cy-r} L {cx+r} {cy+r}"/><path d="M {cx+r} {cy-r} L {cx-r} {cy+r}"/></g>')


def card(out, pal, seed, icon=None, numeral=None, kicker=None, title=(), counter=None, cross=False, sub=()):
    """Cartea standard: medalion sus, titlu dedesubt. Straturi: bg, icon, title, kicker, x, sub0.."""
    os.makedirs(out, exist_ok=True)
    d, b = sky(pal, seed)
    render(svg(b + medallion(), d), f"{out}/bg.png")
    if icon:
        g = ICONS[icon]
        body = (f'<g transform="translate(540 800) scale(1.05)">'
                f'<g opacity="0.55" filter="url(#glow6)">{g}</g>{g}</g>')
        render(svg(body), f"{out}/icon.png")
    if numeral:
        render(svg(glow_text(540, 890, numeral, 250, font=CAP, weight=500, gop=0.8, ls=0, fill="#fff1c9")), f"{out}/icon.png")
    if title:
        y0 = 1150 if len(title) == 1 else 1120
        body = "".join(glow_text(540, y0 + i * 84, t, 66 if len(t) <= 14 else 56) for i, t in enumerate(title))
        render(svg(body), f"{out}/title.png")
    if kicker:
        body = (f'<text x="540" y="460" text-anchor="middle" font-family="{CAP}" font-weight="500" font-size="40" '
                f'letter-spacing="12" fill="{GOLD}" opacity="0.9">{kicker}</text>'
                f'<line x1="430" y1="490" x2="650" y2="490" stroke="{GOLD}" stroke-width="1.5" opacity="0.5"/>')
        render(svg(body), f"{out}/kicker.png")
    if counter:
        render(svg(f'<text x="540" y="1330" text-anchor="middle" font-family="{CAP}" font-size="34" letter-spacing="8" '
                   f'fill="{GOLD}" opacity="0.7">{counter}</text>'), f"{out}/counter.png")
    if cross:
        render(svg(x_mark()), f"{out}/x.png")
    for i, s in enumerate(sub):
        render(svg(glow_text(540, 1262 + i * 60, s, 40, gop=0.4, fill="#fff6e0")), f"{out}/sub{i}.png")


def checklist(out, pal, seed, kicker, items):
    os.makedirs(out, exist_ok=True)
    d, b = sky(pal, seed)
    head = (f'<text x="540" y="560" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="58" '
            f'letter-spacing="8" fill="{GOLD_LT}">{kicker}</text>'
            f'<line x1="300" y1="600" x2="780" y2="600" stroke="{GOLD}" stroke-width="1.5" opacity="0.5"/>')
    render(svg(b + head, d), f"{out}/bg.png")
    for i, it in enumerate(items):
        y = 760 + i * 170
        box = (f'<rect x="150" y="{y-52}" width="76" height="76" rx="14" fill="none" stroke="{GOLD}" stroke-width="4"/>'
               + glow_text(270, y + 4, it, 48, gop=0.35, anchor="start", ls=2))
        render(svg(box), f"{out}/row{i}.png")
        chk = (f'<path d="M 166 {y-14} L 186 {y+8} L 214 {y-40}" fill="none" stroke="{GOLD_LT}" stroke-width="10" '
               f'stroke-linecap="round" stroke-linejoin="round"/>')
        render(svg(chk), f"{out}/chk{i}.png")


def layers(out, pal, seed):
    """An 1 / lună 4 / zi 6, cu calculul mic pe ecran."""
    os.makedirs(out, exist_ok=True)
    d, b = sky(pal, seed)
    render(svg(b, d), f"{out}/bg.png")
    rows = [("DAY", "DEC 2", "4 + 2", "6", 1180), ("MONTH", "DECEMBER", "1 + 12 → 1 + 3", "4", 880), ("YEAR", "2026", "2 + 0 + 2 + 6 = 10 → 1", "1", 580)]
    for i, (lab, name, calc, num, y) in enumerate(rows):
        body = (f'<rect x="120" y="{y-130}" width="840" height="230" rx="26" fill="#000" opacity="0.22"/>'
                f'<rect x="120" y="{y-130}" width="840" height="230" rx="26" fill="none" stroke="{GOLD}" stroke-width="2" opacity="0.55"/>'
                f'<text x="170" y="{y-60}" font-family="{CAP}" font-size="34" letter-spacing="10" fill="{GOLD}" opacity="0.85">{lab}</text>'
                + glow_text(170, y + 10, name, 60, anchor="start", gop=0.3, ls=4, fill="#fff6e0")
                + f'<text x="170" y="{y+70}" font-family="{CAP}" font-size="34" letter-spacing="3" fill="{GOLD}" opacity="0.7">{calc}</text>'
                + glow_text(860, y + 55, num, 170, font=CAP, weight=500, gop=0.8, ls=0, fill="#fff1c9"))
        render(svg(body), f"{out}/r{i}.png")


def formula(out, pal, seed):
    os.makedirs(out, exist_ok=True)
    d, b = sky(pal, seed)
    head = (f'<text x="540" y="470" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="52" '
            f'letter-spacing="8" fill="{GOLD_LT}">YOUR PERSONAL DAY</text>'
            f'<line x1="300" y1="510" x2="780" y2="510" stroke="{GOLD}" stroke-width="1.5" opacity="0.5"/>')
    render(svg(b + head, d), f"{out}/bg.png")
    render(svg(glow_text(540, 680, "BIRTH DAY + BIRTH MONTH + 6", 46, gop=0.45)), f"{out}/f0.png")
    render(svg(glow_text(540, 760, "reduce to one digit", 40, font=NUM, weight=500, gop=0.2, ls=1, fill="#fff6e0")), f"{out}/f1.png")
    ex = (f'<rect x="150" y="860" width="780" height="330" rx="28" fill="#000" opacity="0.22"/>'
          f'<rect x="150" y="860" width="780" height="330" rx="28" fill="none" stroke="{GOLD}" stroke-width="2" opacity="0.5"/>'
          f'<text x="540" y="935" text-anchor="middle" font-family="{CAP}" font-size="36" letter-spacing="8" fill="{GOLD}" opacity="0.85">EXAMPLE · BORN MARCH 14</text>'
          + glow_text(540, 1030, "1 + 4 + 3 + 6 = 14", 62, gop=0.35, fill="#fff6e0")
          + glow_text(540, 1130, "1 + 4 = 5", 62, gop=0.5))
    render(svg(ex), f"{out}/f2.png")
    render(svg(glow_text(540, 1300, "COMMENT YOUR NUMBER", 50, gop=0.6)), f"{out}/f3.png")


def words_card(out, pal, seed, lines, kicker=None):
    """Carte doar cu text mare (ex. CARE > PUSH, CONTROL / DRESSED AS / CARE)."""
    os.makedirs(out, exist_ok=True)
    d, b = sky(pal, seed)
    render(svg(b + medallion(r=300), d), f"{out}/bg.png")
    n = len(lines)
    for i, (t, size) in enumerate(lines):
        y = 800 - (n - 1) * 70 + i * 140 + size * 0.3
        render(svg(glow_text(540, y, t, size, gop=0.7)), f"{out}/w{i}.png")
    if kicker:
        render(svg(f'<text x="540" y="400" text-anchor="middle" font-family="{CAP}" font-size="40" letter-spacing="12" '
                   f'fill="{GOLD}" opacity="0.9">{kicker}</text>'), f"{out}/kicker.png")


def hook(out, l1, l2):
    os.makedirs(out, exist_ok=True)
    body = (f'<text x="540" y="250" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="58" '
            f'letter-spacing="8" fill="#000" opacity="0.55" filter="url(#glow6)">{l1}</text>'
            f'<text x="540" y="250" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="58" '
            f'letter-spacing="8" fill="#fff6e0">{l1}</text>' + glow_text(540, 400, l2, 140, gop=0.7, ls=6))
    render(svg(body), f"{out}/hook.png")


if __name__ == "__main__":
    import sys
    R = sys.argv[1] if len(sys.argv) > 1 else "build/v2"
    layers(f"{R}/layers", "blue", 2)
    card(f"{R}/n1", "violet", 3, numeral="1", title=("NEW CHAPTERS",), kicker="THE YEAR")
    card(f"{R}/n4", "teal", 4, numeral="4", title=("BUILD",), kicker="THE MONTH")
    card(f"{R}/n6", "plum", 5, icon="shield", title=("PROTECT", "WHAT YOU BUILT"), kicker="THE DAY · 6")
    acts = [("house_fix", ("FIX ONE THING", "AT HOME")), ("bowl", ("COOK FOR SOMEONE", "YOU LOVE")),
            ("calendar", ("BOOK THE", "APPOINTMENT")), ("talk", ("HAVE THE", "HONEST TALK")), ("rings", ("KEEP ONE", "OLD PROMISE"))]
    pals = ["violet", "teal", "blue", "plum", "violet"]
    for i, (ic, t) in enumerate(acts):
        card(f"{R}/act{i}", pals[i], 10 + i, icon=ic, title=t, kicker="BEST FOR TOMORROW", counter=f"{i+1} / 5")
    card(f"{R}/work", "teal", 20, icon="briefcase", title=("AT WORK", "SERVICE WINS"))
    checklist(f"{R}/worklist", "teal", 21, "AT WORK", ["ANSWER THE CLIENT", "FOLLOW UP", "FIX THE COMPLAINT"])
    words_card(f"{R}/carepush", "blue", 22, [("CARE", 150), ("NOT", 56), ("PUSHING", 96)], kicker="AT WORK TOMORROW")
    card(f"{R}/love", "amber", 23, icon="heart", title=("IN LOVE", "COMMITMENT"))
    card(f"{R}/couple", "amber", 24, icon="rings", title=("COUPLES", "TALK FUTURE, NOT PAST"))
    card(f"{R}/single", "amber", 25, icon="people", title=("SINGLE", "FRIENDS &amp; FAMILY"), sub=("NOT APPS",))
    card(f"{R}/avoid", "ember", 30, icon="eye", title=("AVOID", "3 THINGS"))
    av = [("wrench", ("UNASKED", "FIXING")), ("yes", ("A YES", "FROM GUILT")), ("coins", ("SPENDING", "TO PLEASE"))]
    for i, (ic, t) in enumerate(av):
        card(f"{R}/av{i}", "ember", 31 + i, icon=ic, title=t, cross=True, counter=f"{i+1} / 3")
    words_card(f"{R}/shadowtxt", "plum", 40, [("CONTROL", 120), ("DRESSED UP AS", 52), ("CARE", 150)], kicker="THE SHADOW OF 6")
    formula(f"{R}/formula", "violet", 50)
    hook(f"{R}/hook", "DECEMBER 2 IS A", "6 DAY")
    print("gata")
