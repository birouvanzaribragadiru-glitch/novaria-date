"""Cadrele poveștii pentru clipul „energia zilei” (desenate în cod, fără AI).

Fiecare cadru = un fundal + straturi separate (PNG cu transparență), ca
motorul de randare să le poată aprinde exact când sunt rostite.
"""
import math, os, random, subprocess
from sofia_art import GOLD, GOLD_LT

W, H = 1080, 1920
SCALE = 1.15          # randăm mai mare, ca zoom-ul să rămână clar
FONT_NUM = "Cormorant Garamond"
FONT_CAP = "Cinzel"


def svg(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<defs>{defs}'
            '<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="18"/></filter>'
            '<filter id="glow6" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>'
            f'</defs>{body}</svg>')


def sky(seed, top="#2b1a52", mid="#170f33", bot="#07060f", cy=760, n=200):
    rnd = random.Random(seed)
    st = "".join(f'<circle cx="{rnd.uniform(0,W):.0f}" cy="{rnd.uniform(0,H):.0f}" r="{rnd.choice([0.8,1,1.3,1.8,2.4])}" '
                 f'fill="#fff6e0" opacity="{rnd.uniform(0.2,0.9):.2f}"/>' for _ in range(n))
    return (f'<radialGradient id="sk{seed}" cx="540" cy="{cy}" r="1300" gradientUnits="userSpaceOnUse">'
            f'<stop offset="0" stop-color="{top}"/><stop offset="0.45" stop-color="{mid}"/><stop offset="1" stop-color="{bot}"/></radialGradient>',
            f'<rect width="{W}" height="{H}" fill="url(#sk{seed})"/>{st}')


def render(svg_text, out_png):
    p = out_png[:-4] + ".svg"
    open(p, "w", encoding="utf-8").write(svg_text)
    subprocess.run(["rsvg-convert", "-w", str(int(W * SCALE)), "-o", out_png, p], check=True)


def glow_text(x, y, txt, size, font=FONT_NUM, weight=600, fill=GOLD_LT, glow=GOLD, gop=0.8, anchor="middle", extra=""):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{font}" font-weight="{weight}" font-size="{size}" '
            f'fill="{glow}" opacity="{gop}" filter="url(#glow)" {extra}>{txt}</text>'
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{font}" font-weight="{weight}" font-size="{size}" '
            f'fill="{fill}" {extra}>{txt}</text>')


# ------------------------------------------------------------ cadrul 1: calculul

def frame_math(out, date_label, digits, total, result):
    os.makedirs(out, exist_ok=True)
    d, b = sky(11)
    geo = (f'<circle cx="540" cy="1180" r="300" fill="none" stroke="{GOLD}" stroke-width="1.5" opacity="0.25"/>'
           f'<circle cx="540" cy="1180" r="250" fill="none" stroke="{GOLD}" stroke-width="1" opacity="0.18" stroke-dasharray="2 10"/>')
    title = (f'<text x="540" y="430" text-anchor="middle" font-family="{FONT_CAP}" font-weight="500" font-size="44" '
             f'letter-spacing="10" fill="{GOLD}" opacity="0.9">{date_label}</text>'
             f'<line x1="380" y1="470" x2="700" y2="470" stroke="{GOLD}" stroke-width="1.5" opacity="0.5"/>')
    render(svg(b + geo + title, d), f"{out}/bg.png")
    n = len(digits)
    gap = 118
    x0 = 540 - gap * (n - 1) / 2
    for i, dg in enumerate(digits):
        x = x0 + i * gap
        body = glow_text(x, 690, dg, 120, font=FONT_CAP, weight=500, gop=0.55)
        if i < n - 1:
            body += (f'<text x="{x+gap/2:.0f}" y="672" text-anchor="middle" font-family="{FONT_NUM}" font-size="54" '
                     f'fill="{GOLD}" opacity="0.55">+</text>')
        render(svg(body), f"{out}/d{i}.png")
    render(svg(glow_text(540, 850, f"= {total}", 100, font=FONT_CAP, weight=500, gop=0.5)), f"{out}/total.png")
    arrow = (f'<text x="540" y="950" text-anchor="middle" font-family="{FONT_CAP}" font-size="52" letter-spacing="4" fill="{GOLD}" opacity="0.75">'
             f'{" + ".join(str(total))}</text>')
    render(svg(arrow), f"{out}/reduce.png")
    big = (f'<circle cx="540" cy="1180" r="190" fill="{GOLD}" opacity="0.10" filter="url(#glow)"/>'
           + glow_text(540, 1310, result, 360, gop=0.95, fill="#fff1c9"))
    render(svg(big), f"{out}/result.png")


# ------------------------------------------------------------ cadrul 2: sămânța vieții

def frame_seed(out, labels):
    os.makedirs(out, exist_ok=True)
    d, b = sky(22, top="#3a1f55", mid="#1b1034")
    cx, cy, r = 540, 900, 175
    render(svg(b + f'<circle cx="{cx}" cy="{cy}" r="{2*r+40}" fill="none" stroke="{GOLD}" stroke-width="1.2" opacity="0.3"/>', d),
           f"{out}/bg.png")
    centers = [(cx, cy)] + [(cx + r * math.cos(math.radians(-90 + 60 * k)), cy + r * math.sin(math.radians(-90 + 60 * k))) for k in range(6)]
    for i, (x, y) in enumerate(centers):
        body = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="none" stroke="{GOLD}" stroke-width="10" opacity="0.35" filter="url(#glow6)"/>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="none" stroke="{GOLD_LT}" stroke-width="3"/>')
        render(svg(body), f"{out}/c{i}.png")
    six = glow_text(cx, cy + 62, "6", 180, gop=0.9, fill="#fff1c9")
    render(svg(six), f"{out}/six.png")
    for i, lab in enumerate(labels):
        body = glow_text(cx, cy - 2 * r - 90, lab, 76, font=FONT_CAP, weight=600, fill=GOLD_LT, gop=0.6,
                         extra='letter-spacing="10"')
        render(svg(body), f"{out}/l{i}.png")


# ------------------------------------------------------------ cadrul 3: casa noaptea

def frame_house(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky(33, top="#2c2a66", mid="#151133", bot="#06050d", cy=500)
    moon = (f'<circle cx="752" cy="468" r="105" fill="#ffe9b0" opacity="0.16" filter="url(#glow)"/>'
            f'<path d="M 790 380 A 90 90 0 1 0 850 540 A 72 72 0 1 1 790 380 Z" fill="#fbe7b5"/>')
    hills = ('<path d="M 0 1330 C 200 1250 380 1290 540 1280 C 720 1270 880 1220 1080 1260 L 1080 1920 L 0 1920 Z" fill="#100b22"/>'
             '<path d="M 0 1460 C 260 1390 520 1430 760 1400 C 900 1384 1000 1400 1080 1420 L 1080 1920 L 0 1920 Z" fill="#0a0716"/>')
    house = (
        '<rect x="400" y="1070" width="280" height="225" fill="#241a40"/>'
        f'<rect x="400" y="1070" width="280" height="225" fill="none" stroke="{GOLD}" stroke-width="1.5" opacity="0.3"/>'
        '<path d="M 372 1084 L 540 948 L 708 1084 Z" fill="#221838"/>'
        f'<path d="M 372 1084 L 540 948 L 708 1084" fill="none" stroke="{GOLD}" stroke-width="2.5" opacity="0.6"/>'
        '<rect x="600" y="972" width="38" height="70" fill="#1d1532"/>'
        '<rect x="470" y="1190" width="58" height="105" fill="#120c22"/>'
    )
    win_glow = (f'<rect x="556" y="1112" width="78" height="72" fill="#ffc46b" opacity="0.55" filter="url(#glow)"/>'
                '<rect x="560" y="1116" width="70" height="64" rx="3" fill="#ffd486"/>'
                '<path d="M 595 1116 L 595 1180 M 560 1148 L 630 1148" stroke="#3a2a1e" stroke-width="5"/>')
    T = 'transform="translate(540 1290) scale(1.45) translate(-540 -1220)"'
    render(svg(b + moon + hills + f'<g {T}>{house}</g>', d), f"{out}/bg.png")
    render(svg(f'<g {T}>{win_glow}</g>'), f"{out}/window.png")


# ------------------------------------------------------------ cadrul 4: umbra lui 6

def frame_shadow(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky(44, top="#24163f", mid="#120c26")
    cx, cy, R = 540, 900, 300
    lines = "".join(f'<line x1="{cx}" y1="{cy}" x2="{cx+R*math.cos(math.radians(-90+60*k)):.1f}" '
                    f'y2="{cy+R*math.sin(math.radians(-90+60*k)):.1f}" stroke="{GOLD}" stroke-width="2" opacity="0.35"/>'
                    for k in range(6))
    hexa = " ".join(f"{cx+R*math.cos(math.radians(-90+60*k)):.1f},{cy+R*math.sin(math.radians(-90+60*k)):.1f}" for k in range(6))
    render(svg(b + lines + f'<polygon points="{hexa}" fill="none" stroke="{GOLD}" stroke-width="1.5" opacity="0.3"/>', d),
           f"{out}/bg.png")
    for k in range(6):
        x, y = cx + R * math.cos(math.radians(-90 + 60 * k)), cy + R * math.sin(math.radians(-90 + 60 * k))
        body = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="70" fill="#ffd27a" opacity="0.5" filter="url(#glow)"/>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="40" fill="#fff0c4"/>')
        render(svg(body), f"{out}/o{k}.png")
    render(svg(f'<circle cx="{cx}" cy="{cy}" r="46" fill="#2a1f45" stroke="{GOLD}" stroke-width="2" opacity="0.9"/>'),
           f"{out}/center_dim.png")
    render(svg(f'<circle cx="{cx}" cy="{cy}" r="90" fill="#ffd27a" opacity="0.55" filter="url(#glow)"/>'
               f'<circle cx="{cx}" cy="{cy}" r="46" fill="#fff0c4"/>'), f"{out}/center_lit.png")


# ------------------------------------------------------------ titlul de deschidere

def hook_title(out, line1, line2):
    os.makedirs(out, exist_ok=True)
    body = (f'<text x="540" y="250" text-anchor="middle" font-family="{FONT_CAP}" font-weight="600" font-size="60" '
            f'letter-spacing="8" fill="#000" opacity="0.55" filter="url(#glow6)">{line1}</text>'
            f'<text x="540" y="250" text-anchor="middle" font-family="{FONT_CAP}" font-weight="600" font-size="60" '
            f'letter-spacing="8" fill="#fff6e0">{line1}</text>'
            + glow_text(540, 400, line2, 150, font=FONT_CAP, weight=600, gop=0.7, extra='letter-spacing="6"'))
    render(svg(body), f"{out}/hook.png")


if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else "build/frames"
    frame_math(f"{root}/math", "DECEMBER 2 · 2026", list("1222026"), 15, "6")
    frame_seed(f"{root}/seed", ["HOME", "LOVE", "CARE", "PROMISES"])
    frame_house(f"{root}/house")
    frame_shadow(f"{root}/shadow")
    hook_title(f"{root}/hook", "DECEMBER 2 IS A", "6 DAY")
    print("gata")
