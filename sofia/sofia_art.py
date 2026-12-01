"""Sofia - personajul ilustrat, desenat in cod (fara AI).

Genereaza SVG-uri pentru fundal si pentru Sofia cu fiecare forma de gura
(lip sync) si fiecare stare a ochilor (clipit). Le transforma in PNG cu
rsvg-convert. Totul e vectorial: se poate randa la orice rezolutie.
"""
import os, random, subprocess, math

W, H = 1080, 1920

# --- paleta ---
SKIN = "#efc5a9"
SKIN_SH = "#dcae95"
SKIN_DEEP = "#bf8c76"
HAIR = "#d9bd88"
HAIR_HI = "#fcefd2"
HAIR_DK = "#a8824b"
LIP = "#c77a7b"
LIP_DK = "#93505a"
GOLD = "#d8b46a"
GOLD_LT = "#f1d99a"
DRESS = "#efe9de"
DRESS_DK = "#cbc1ae"

# ---------------------------------------------------------------- fundal

def background_svg(seed=6):
    rnd = random.Random(seed)
    stars = []
    for _ in range(170):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        r = rnd.choice([0.8, 1.0, 1.2, 1.6, 2.2])
        o = rnd.uniform(0.25, 0.9)
        stars.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#fff6e0" opacity="{o:.2f}"/>')
    # cercul numerologic din spatele capului
    cx, cy = 540, 800
    ring = []
    for i in range(1, 10):
        a = -math.pi / 2 + (i - 1) * 2 * math.pi / 9
        x, y = cx + 372 * math.cos(a), cy + 372 * math.sin(a)
        ring.append(f'<text x="{x:.1f}" y="{y+12:.1f}" text-anchor="middle" '
                    f'font-family="Cormorant Garamond" font-weight="600" font-size="38" '
                    f'fill="{GOLD}" opacity="0.75">{i}</text>')
    ticks = []
    for k in range(72):
        a = k * 2 * math.pi / 72
        r1, r2 = 330, (342 if k % 8 == 0 else 336)
        ticks.append(f'<line x1="{cx+r1*math.cos(a):.1f}" y1="{cy+r1*math.sin(a):.1f}" '
                     f'x2="{cx+r2*math.cos(a):.1f}" y2="{cy+r2*math.sin(a):.1f}" '
                     f'stroke="{GOLD}" stroke-width="1.4" opacity="0.5"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
 <radialGradient id="sky" cx="540" cy="760" r="1250" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#43286e"/><stop offset="0.38" stop-color="#22163f"/>
  <stop offset="1" stop-color="#0a0817"/></radialGradient>
 <radialGradient id="halo" cx="540" cy="790" r="420" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#ffdca0" stop-opacity="0.32"/>
  <stop offset="0.55" stop-color="#c58cff" stop-opacity="0.10"/>
  <stop offset="1" stop-color="#c58cff" stop-opacity="0"/></radialGradient>
</defs>
<rect width="{W}" height="{H}" fill="url(#sky)"/>
{''.join(stars)}
<circle cx="{cx}" cy="{cy}" r="430" fill="url(#halo)"/>
<circle cx="{cx}" cy="{cy}" r="330" fill="none" stroke="{GOLD}" stroke-width="2" opacity="0.65"/>
<circle cx="{cx}" cy="{cy}" r="402" fill="none" stroke="{GOLD}" stroke-width="1" opacity="0.35"/>
<circle cx="{cx}" cy="{cy}" r="300" fill="none" stroke="{GOLD}" stroke-width="1" opacity="0.25" stroke-dasharray="2 9"/>
{''.join(ticks)}
{''.join(ring)}
</svg>'''

# ---------------------------------------------------------------- gura

# forme de gura (tip Preston Blair / Rhubarb): latime colturi W, latime
# deschidere w0, inaltime deschidere h, dinti sus, limba, rotunjime
VISEMES = {
    "X": dict(W=50, w0=0,  h=0,  teeth=False, tongue=False, rnd=0.5, smile=3),   # repaus
    "A": dict(W=46, w0=0,  h=0,  teeth=False, tongue=False, rnd=0.5, smile=0, press=True),  # M B P
    "B": dict(W=49, w0=31, h=9,  teeth=True,  tongue=False, rnd=0.5, smile=2),   # K S T, E scurt
    "C": dict(W=49, w0=34, h=19, teeth=True,  tongue=False, rnd=0.55, smile=1),  # EH AE
    "D": dict(W=46, w0=33, h=31, teeth=True,  tongue=True,  rnd=0.6, smile=0),   # AA
    "E": dict(W=35, w0=21, h=22, teeth=True,  tongue=False, rnd=0.95, smile=0),  # AO ER
    "F": dict(W=27, w0=11, h=11, teeth=False, tongue=False, rnd=1.0, smile=0, pucker=True),  # OO W
    "G": dict(W=47, w0=28, h=10, teeth=True,  tongue=False, rnd=0.5, smile=1, fv=True),     # F V
}


def mouth_svg(v, cx=540, cy=946):
    p = VISEMES[v]
    Wc, w0, h, r = p["W"], p["w0"], p["h"], p["rnd"]
    sm = p["smile"]
    lift = 0.3 * h
    up = 11 + (3 if p.get("pucker") else 0)       # grosimea buzei de sus
    lo = 16 + (4 if p.get("pucker") else 0) - (4 if p.get("press") else 0)
    t = f'translate({cx},{cy})'
    # conturul de sus al buzei superioare (arcul lui Cupidon)
    upper_outer = (f'M {-Wc} {-sm} C {-Wc*0.62:.1f} {-up-lift:.1f} {-Wc*0.3:.1f} {-up-4-lift:.1f} 0 {-up+1-lift:.1f} '
                   f'C {Wc*0.3:.1f} {-up-4-lift:.1f} {Wc*0.62:.1f} {-up-lift:.1f} {Wc} {-sm}')
    if h == 0:
        line = f'M {-Wc} {-sm} C {-Wc*0.5:.1f} 3 {Wc*0.5:.1f} 3 {Wc} {-sm}'
        upper = upper_outer + f' C {Wc*0.5:.1f} 3 {-Wc*0.5:.1f} 3 {-Wc} {-sm} Z'
        lower = (f'M {-Wc} {-sm} C {-Wc*0.5:.1f} 3 {Wc*0.5:.1f} 3 {Wc} {-sm} '
                 f'C {Wc*0.55:.1f} {lo/0.75:.1f} {-Wc*0.55:.1f} {lo/0.75:.1f} {-Wc} {-sm} Z')
        return f'''<g transform="{t}">
 <path d="{lower}" fill="url(#lipLo)"/>
 <path d="{upper}" fill="url(#lipUp)"/>
 <path d="{line}" fill="none" stroke="{LIP_DK}" stroke-width="3.2" stroke-linecap="round"/>
 <ellipse cx="-5" cy="{lo*0.5:.1f}" rx="{Wc*0.25:.1f}" ry="2.4" fill="#fff" opacity="0.16"/>
 <circle cx="{-Wc}" cy="{-sm}" r="2.2" fill="{SKIN_DEEP}"/><circle cx="{Wc}" cy="{-sm}" r="2.2" fill="{SKIN_DEEP}"/>
</g>'''
    top_c = -h * 0.42
    bot_c = h * 0.95
    cxr = w0 * r
    opening = (f'M {-w0} 0 C {-cxr:.1f} {top_c:.1f} {cxr:.1f} {top_c:.1f} {w0} 0 '
               f'C {cxr:.1f} {bot_c:.1f} {-cxr:.1f} {bot_c:.1f} {-w0} 0 Z')
    upper = (upper_outer + f' L {w0} 0 C {cxr:.1f} {top_c:.1f} {-cxr:.1f} {top_c:.1f} {-w0} 0 Z')
    lb = bot_c + lo / 0.75
    lower = (f'M {-Wc} {-sm} L {-w0} 0 C {-cxr:.1f} {bot_c:.1f} {cxr:.1f} {bot_c:.1f} {w0} 0 L {Wc} {-sm} '
             f'C {Wc*0.55:.1f} {lb:.1f} {-Wc*0.55:.1f} {lb:.1f} {-Wc} {-sm} Z')
    inner = []
    if p["teeth"]:
        th = 9 if not p.get("fv") else h * 0.75 + 4
        inner.append(f'<rect x="{-w0}" y="{-h*0.4:.1f}" width="{2*w0}" height="{th:.1f}" rx="3" fill="#f3ece6"/>')
        inner.append(f'<line x1="0" y1="{-h*0.4:.1f}" x2="0" y2="{-h*0.4+th*0.8:.1f}" stroke="#d8cfc8" stroke-width="1"/>')
    if p["tongue"]:
        inner.append(f'<ellipse cx="0" cy="{h*0.72:.1f}" rx="{w0*0.62:.1f}" ry="{h*0.3:.1f}" fill="#c25f6c"/>')
    return f'''<g transform="{t}">
 <clipPath id="mclip"><path d="{opening}"/></clipPath>
 <path d="{opening}" fill="#3e1018"/>
 <g clip-path="url(#mclip)">{''.join(inner)}</g>
 <path d="{lower}" fill="url(#lipLo)"/>
 <path d="{upper}" fill="url(#lipUp)"/>
 <ellipse cx="-5" cy="{bot_c*0.71+lo*0.5:.1f}" rx="{Wc*0.22:.1f}" ry="2.2" fill="#fff" opacity="0.13"/>
 <circle cx="{-Wc}" cy="{-sm}" r="2.2" fill="{SKIN_DEEP}"/><circle cx="{Wc}" cy="{-sm}" r="2.2" fill="{SKIN_DEEP}"/>
</g>'''

# ---------------------------------------------------------------- ochi

def eye_svg(cx, cy, side, state):
    """side = -1 stanga, +1 dreapta (din perspectiva privitorului)."""
    s = side
    ew = 43
    almond = (f'M {cx-ew} {cy} C {cx-ew*0.6:.1f} {cy-25} {cx+ew*0.55:.1f} {cy-27} {cx+ew} {cy-3} '
              f'C {cx+ew*0.55:.1f} {cy+17} {cx-ew*0.55:.1f} {cy+18} {cx-ew} {cy} Z')
    if s < 0:  # oglindeste pe orizontala in jurul cx ca forma sa fie simetrica
        almond = (f'M {cx+ew} {cy} C {cx+ew*0.6:.1f} {cy-25} {cx-ew*0.55:.1f} {cy-27} {cx-ew} {cy-3} '
                  f'C {cx-ew*0.55:.1f} {cy+17} {cx+ew*0.55:.1f} {cy+18} {cx+ew} {cy} Z')
    outer = cx + s * ew          # coltul exterior
    inner = cx - s * ew
    # linia de sus (eyeliner) cu o mica aripa in exterior
    upper = (f'M {inner} {cy - (0 if s>0 else 3)} C {inner + s*ew*0.45:.1f} {cy-26} {outer - s*ew*0.4:.1f} {cy-27} {outer} {cy - (3 if s>0 else 0)}')
    wing = f'M {outer} {cy-1} Q {outer + s*9} {cy-6} {outer + s*17} {cy-13}'
    crease = (f'M {inner + s*6} {cy-24} C {inner + s*ew*0.6:.1f} {cy-42} {outer - s*ew*0.5:.1f} {cy-43} {outer + s*4} {cy-22}')
    gid = f"iris{'L' if s<0 else 'R'}"
    if state == "open":
        lid = ""
    elif state == "half":
        lid = (f'<path d="M {cx-ew-3} {cy-30} L {cx+ew+3} {cy-30} L {cx+ew+3} {cy-4} '
               f'C {cx+ew*0.5:.1f} {cy-2} {cx-ew*0.5:.1f} {cy-2} {cx-ew-3} {cy-4} Z" fill="{SKIN}"/>'
               f'<path d="M {cx-ew} {cy-3} C {cx-ew*0.5:.1f} {cy-1} {cx+ew*0.5:.1f} {cy-1} {cx+ew} {cy-3}" '
               f'stroke="#3b2a24" stroke-width="4.5" fill="none" stroke-linecap="round"/>')
    else:  # closed
        lid = (f'<path d="M {cx-ew-3} {cy-30} L {cx+ew+3} {cy-30} L {cx+ew+3} {cy+20} L {cx-ew-3} {cy+20} Z" fill="{SKIN}"/>'
               f'<path d="M {cx-ew} {cy-1} C {cx-ew*0.5:.1f} {cy+9} {cx+ew*0.5:.1f} {cy+9} {cx+ew} {cy-1}" '
               f'stroke="#3b2a24" stroke-width="4.5" fill="none" stroke-linecap="round"/>')
        upper = ""; wing = f'M {outer} {cy} L {outer + s*12} {cy-6}'
    ix = cx + s * 2
    lashes = ""
    if state == "open":
        for k, (dx, dy) in enumerate([(0.55, -20), (0.78, -14), (0.95, -7)]):
            x0 = cx + s * ew * dx; y0 = cy + dy
            lashes += f'<path d="M {x0:.1f} {y0:.1f} q {s*6} -4 {s*9} -10" stroke="#3b2a24" stroke-width="2" fill="none" stroke-linecap="round"/>' 
    eye = f'''<clipPath id="ec{gid}"><path d="{almond}"/></clipPath>
 <path d="{almond}" fill="#f4ece6"/>
 <g clip-path="url(#ec{gid})">
  <circle cx="{ix}" cy="{cy-5}" r="21" fill="url(#{gid})"/>
  <circle cx="{ix}" cy="{cy-5}" r="21" fill="none" stroke="#1f3047" stroke-width="2" opacity="0.7"/>
  <circle cx="{ix}" cy="{cy-5}" r="7.5" fill="#100806"/>
  <circle cx="{ix+6}" cy="{cy-12}" r="4.2" fill="#fff" opacity="0.95"/>
  <circle cx="{ix-6}" cy="{cy+2}" r="2" fill="#fff" opacity="0.5"/>
  <path d="M {cx-ew} {cy-30} L {cx+ew} {cy-30} L {cx+ew} {cy-12} C {cx} {cy-20} {cx} {cy-20} {cx-ew} {cy-12} Z" fill="#000" opacity="0.18"/>
 </g>'''
    lines = ""
    if upper:
        lines = (f'<path d="{upper}" stroke="#3b2a24" stroke-width="5" fill="none" stroke-linecap="round"/>'
                 f'<path d="M {cx-ew*0.7:.1f} {cy+12} C {cx-ew*0.2:.1f} {cy+17} {cx+ew*0.3:.1f} {cy+16} {cx+ew*0.75:.1f} {cy+10}" '
                 f'stroke="{SKIN_DEEP}" stroke-width="1.6" fill="none" opacity="0.7"/>')
    return f'''<g>{eye}{lid}{lines}
 <path d="{wing}" stroke="#3b2a24" stroke-width="3.6" fill="none" stroke-linecap="round"/>
 {lashes}
 <path d="{crease}" stroke="{SKIN_DEEP}" stroke-width="2" fill="none" opacity="0.45"/>
</g>'''

# ---------------------------------------------------------------- Sofia

def lacing():
    def lx(y):
        return 466 + (540 - 466) * (y - 1094) / (1340 - 1094)
    ys = [1150, 1186, 1222, 1258, 1292]
    out = []
    for a, b in zip(ys, ys[1:]):
        out.append(f'<path d="M {lx(a)-6:.0f} {a} L {1080-lx(b)+6:.0f} {b} M {1080-lx(a)+6:.0f} {a} L {lx(b)-6:.0f} {b}" '
                   f'stroke="#8c6a48" stroke-width="3" stroke-linecap="round"/>')
    for y in ys:
        for x in (lx(y) - 6, 1080 - lx(y) + 6):
            out.append(f'<circle cx="{x:.0f}" cy="{y}" r="3.6" fill="#7a5a3c"/>')
    out.append(f'<path d="M {lx(1150)-6:.0f} 1150 C 520 1120 500 1112 488 1124 M {1080-lx(1150)+6:.0f} 1150 C 560 1120 580 1112 592 1124" '
               f'stroke="#8c6a48" stroke-width="3" fill="none" stroke-linecap="round"/>')
    return "".join(out)


def dress_stars(seed=9):
    rnd = random.Random(seed); out = []
    for _ in range(46):
        x = rnd.uniform(215, 865); y = rnd.uniform(1260, 1900)
        if abs(x - 540) < (1340 - y) * 0.35 + 20 and y < 1360:
            continue
        r = rnd.choice([2.2, 3, 4.5])
        out.append(f'<path transform="translate({x:.0f},{y:.0f})" d="M 0 {-r*2} L {r*0.5} {-r*0.5} L {r*2} 0 L {r*0.5} {r*0.5} L 0 {r*2} L {-r*0.5} {r*0.5} L {-r*2} 0 L {-r*0.5} {-r*0.5} Z" fill="{GOLD}" opacity="{rnd.uniform(0.25,0.55):.2f}"/>')
    return "".join(out)


def sofia_svg(mouth="X", eyes="open"):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
 <linearGradient id="hairG" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#ead6aa"/><stop offset="0.55" stop-color="{HAIR}"/><stop offset="1" stop-color="#b8925b"/></linearGradient>
 <radialGradient id="faceG" cx="540" cy="780" r="250" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#f6d7c0"/><stop offset="0.7" stop-color="{SKIN}"/>
  <stop offset="1" stop-color="{SKIN_SH}"/></radialGradient>
 <linearGradient id="neckG" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="{SKIN_DEEP}"/><stop offset="0.35" stop-color="{SKIN_SH}"/>
  <stop offset="1" stop-color="{SKIN}"/></linearGradient>
 <linearGradient id="dressG" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="{DRESS}"/><stop offset="1" stop-color="{DRESS_DK}"/></linearGradient>
 <linearGradient id="lipUp" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#b4676c"/><stop offset="1" stop-color="{LIP}"/></linearGradient>
 <linearGradient id="lipLo" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#d48c8a"/><stop offset="1" stop-color="#b06a6c"/></linearGradient>
 <radialGradient id="irisL" cx="0.5" cy="0.5" r="0.5">
  <stop offset="0" stop-color="#a9cbe6"/><stop offset="0.45" stop-color="#5f8fbd"/><stop offset="1" stop-color="#23415f"/></radialGradient>
 <radialGradient id="irisR" cx="0.5" cy="0.5" r="0.5">
  <stop offset="0" stop-color="#a9cbe6"/><stop offset="0.45" stop-color="#5f8fbd"/><stop offset="1" stop-color="#23415f"/></radialGradient>
 <clipPath id="faceClip"><path d="M 540 600 C 642 600 694 680 694 790 C 694 878 664 946 616 990 C 588 1014 564 1024 540 1024 C 516 1024 492 1014 464 990 C 416 946 386 878 386 790 C 386 680 438 600 540 600 Z"/></clipPath>
 <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
 <filter id="soft6" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>
 <filter id="soft2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2"/></filter>
</defs>

<!-- parul din spate -->
<path d="M 540 532 C 366 524 312 660 322 800 C 330 930 296 1060 246 1190 C 220 1300 250 1420 330 1460
         L 750 1460 C 830 1420 860 1300 834 1190 C 784 1060 750 930 758 800 C 768 660 714 524 540 532 Z" fill="url(#hairG)"/>
<path d="M 322 800 C 330 930 296 1060 246 1190" stroke="#c9a8ff" stroke-width="5" fill="none" opacity="0.45" filter="url(#soft2)"/>
<path d="M 758 800 C 750 930 784 1060 834 1190" stroke="#c9a8ff" stroke-width="5" fill="none" opacity="0.45" filter="url(#soft2)"/>

<!-- umeri + piele (se vede doar in decolteu) -->
<path d="M 190 1920 L 196 1320 C 200 1250 232 1206 300 1186 C 380 1164 438 1132 470 1088 L 610 1088
         C 642 1132 700 1164 780 1186 C 848 1206 880 1250 884 1320 L 890 1920 Z" fill="{SKIN}"/>
<!-- gatul -->
<path d="M 492 972 L 588 972 C 590 1030 596 1066 612 1092 L 468 1092 C 484 1066 490 1030 492 972 Z" fill="url(#neckG)"/>
<path d="M 488 1112 C 500 1120 514 1124 528 1123 M 592 1112 C 580 1120 566 1124 552 1123" stroke="{SKIN_DEEP}" stroke-width="2.5" fill="none" opacity="0.4" stroke-linecap="round"/>
<!-- rochia -->
<path d="M 190 1920 L 196 1320 C 200 1250 232 1206 300 1186 C 380 1164 438 1132 466 1094 C 486 1180 510 1268 540 1340
         C 570 1268 594 1180 614 1094 C 642 1132 700 1164 780 1186 C 848 1206 880 1250 884 1320 L 890 1920 Z" fill="url(#dressG)"/>
<path d="M 202 1330 C 206 1256 238 1212 300 1192" stroke="#fff8ec" stroke-width="7" fill="none" opacity="0.7" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 878 1330 C 874 1256 842 1212 780 1192" stroke="#fff8ec" stroke-width="7" fill="none" opacity="0.5" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 300 1500 C 330 1620 340 1760 336 1920 M 780 1500 C 750 1620 740 1760 744 1920" stroke="#9b8f79" stroke-width="10" fill="none" opacity="0.35" filter="url(#soft6)"/>
<path d="M 466 1094 C 486 1180 510 1268 540 1340 C 570 1268 594 1180 614 1094" fill="none" stroke="#b3a68f" stroke-width="5" stroke-linecap="round"/>
<path d="M 458 1098 C 478 1186 504 1276 536 1350 M 622 1098 C 602 1186 576 1276 544 1350" fill="none" stroke="#a89a82" stroke-width="2" stroke-dasharray="3 6" opacity="0.8"/>
{lacing()}

<!-- colierul cu stea -->
<path d="M 478 1100 C 500 1172 580 1172 602 1100" fill="none" stroke="{GOLD}" stroke-width="2.2"/>
<g transform="translate(540,1174)">
 <path d="M 0 -16 L 4 -4 L 16 0 L 4 4 L 0 16 L -4 4 L -16 0 L -4 -4 Z" fill="{GOLD_LT}" stroke="{GOLD}" stroke-width="1.2"/>
 <circle r="2.6" fill="#fff"/>
</g>

<!-- umbra sub barbie -->
<ellipse cx="540" cy="1000" rx="74" ry="30" fill="{SKIN_DEEP}" opacity="0.45" filter="url(#soft6)"/>

<!-- fata -->
<path d="M 540 600 C 642 600 694 680 694 790 C 694 878 664 946 616 990 C 588 1014 564 1024 540 1024
         C 516 1024 492 1014 464 990 C 416 946 386 878 386 790 C 386 680 438 600 540 600 Z" fill="url(#faceG)"/>
<g clip-path="url(#faceClip)">
<ellipse cx="398" cy="800" rx="34" ry="200" fill="{SKIN_DEEP}" opacity="0.45" filter="url(#soft)"/>
<ellipse cx="682" cy="800" rx="34" ry="200" fill="{SKIN_DEEP}" opacity="0.45" filter="url(#soft)"/>
<ellipse cx="540" cy="612" rx="120" ry="26" fill="{SKIN_DEEP}" opacity="0.3" filter="url(#soft)"/>
<ellipse cx="452" cy="884" rx="46" ry="26" fill="#ec8f86" opacity="0.26" filter="url(#soft)"/>
<ellipse cx="628" cy="884" rx="46" ry="26" fill="#ec8f86" opacity="0.26" filter="url(#soft)"/>
<path d="M 398 840 C 412 920 456 984 540 1016 C 474 1000 426 946 408 876 Z" fill="{SKIN_DEEP}" opacity="0.3" filter="url(#soft6)"/>
<path d="M 682 840 C 668 920 624 984 540 1016 C 606 1000 654 946 672 876 Z" fill="{SKIN_DEEP}" opacity="0.3" filter="url(#soft6)"/>
<ellipse cx="540" cy="690" rx="70" ry="40" fill="#fff3e6" opacity="0.16" filter="url(#soft)"/>
<ellipse cx="540" cy="990" rx="26" ry="12" fill="#fff3e6" opacity="0.14" filter="url(#soft6)"/>
</g>

<!-- sprancene -->
<path d="M 432 750 C 452 730 490 723 522 735 C 520 741 516 743 511 743 C 486 735 456 740 436 756 Z" fill="#a98258"/>
<path d="M 648 750 C 628 730 590 723 558 735 C 560 741 564 743 569 743 C 594 735 624 740 644 756 Z" fill="#a98258"/>

<!-- ochii -->
{eye_svg(481, 798, -1, eyes)}
{eye_svg(599, 798, +1, eyes)}

<!-- nasul -->
<path d="M 553 820 C 557 848 562 866 557 880" stroke="{SKIN_DEEP}" stroke-width="3.5" fill="none" opacity="0.35" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 523 884 C 526 892 533 895 538 892" stroke="{SKIN_DEEP}" stroke-width="2.6" fill="none" opacity="0.75" stroke-linecap="round"/>
<path d="M 557 884 C 554 892 547 895 542 892" stroke="{SKIN_DEEP}" stroke-width="2.6" fill="none" opacity="0.75" stroke-linecap="round"/>
<ellipse cx="540" cy="874" rx="9" ry="6" fill="#fff" opacity="0.2" filter="url(#soft2)"/>
<ellipse cx="540" cy="918" rx="7" ry="9" fill="{SKIN_DEEP}" opacity="0.18" filter="url(#soft2)"/>

<!-- gura -->
{mouth_svg(mouth)}

<!-- parul din fata, carare pe mijloc -->
<path d="M 540 572 C 450 572 382 640 372 760 C 366 880 352 990 330 1090 C 306 1200 296 1320 308 1440 C 318 1540 340 1610 384 1662 C 384 1600 392 1540 402 1470 C 414 1380 410 1260 404 1160 C 400 1090 398 1040 398 1040 C 400 950 398 840 410 760 C 424 680 476 616 540 596 Z" fill="url(#hairG)"/>
<path d="M 540 572 C 630 572 698 640 708 760 C 714 880 728 990 750 1090 C 774 1200 784 1320 772 1440 C 762 1540 740 1610 696 1662 C 696 1600 688 1540 678 1470 C 666 1380 670 1260 676 1160 C 680 1090 682 1040 682 1040 C 680 950 682 840 670 760 C 656 680 604 616 540 596 Z" fill="url(#hairG)"/>
<path d="M 540 556 L 540 598" stroke="{HAIR_DK}" stroke-width="2.5" opacity="0.35" stroke-linecap="round"/>
<!-- luciu si suvite ondulate -->
<path d="M 470 580 C 430 610 400 660 388 740" stroke="{HAIR_HI}" stroke-width="7" fill="none" opacity="0.7" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 610 580 C 650 610 680 660 692 740" stroke="{HAIR_HI}" stroke-width="7" fill="none" opacity="0.7" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 520 556 C 470 560 420 590 396 640 M 560 556 C 610 560 660 590 684 640" stroke="{HAIR_HI}" stroke-width="5" fill="none" opacity="0.6" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 362 860 C 346 960 340 1040 330 1120 C 318 1220 336 1300 326 1400 C 320 1480 338 1560 362 1620" stroke="{HAIR_HI}" stroke-width="5" fill="none" opacity="0.55" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 718 860 C 734 960 740 1040 750 1120 C 762 1220 744 1300 754 1400 C 760 1480 742 1560 718 1620" stroke="{HAIR_HI}" stroke-width="5" fill="none" opacity="0.55" stroke-linecap="round" filter="url(#soft2)"/>
<path d="M 384 980 C 372 1080 350 1180 356 1280 C 362 1380 352 1460 366 1560" stroke="{HAIR_DK}" stroke-width="3" fill="none" opacity="0.55"/>
<path d="M 696 980 C 708 1080 730 1180 724 1280 C 718 1380 728 1460 714 1560" stroke="{HAIR_DK}" stroke-width="3" fill="none" opacity="0.55"/>
<path d="M 344 1100 C 332 1200 324 1300 334 1420" stroke="{HAIR_DK}" stroke-width="2.5" fill="none" opacity="0.4"/>
<path d="M 736 1100 C 748 1200 756 1300 746 1420" stroke="{HAIR_DK}" stroke-width="2.5" fill="none" opacity="0.4"/>
<path d="M 374 760 C 370 680 430 590 530 574 M 706 760 C 710 680 650 590 550 574" stroke="#ffe7c2" stroke-width="3" fill="none" opacity="0.45" filter="url(#soft2)"/>
</svg>'''


def render(svg, out_png, width=W):
    p = out_png[:-4] + ".svg"
    with open(p, "w", encoding="utf-8") as f:
        f.write(svg)
    subprocess.run(["rsvg-convert", "-w", str(width), "-o", out_png, p], check=True)


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "build/sofia"
    os.makedirs(out, exist_ok=True)
    render(background_svg(), f"{out}/bg.png")
    for m in VISEMES:
        for e in ("open", "half", "closed"):
            render(sofia_svg(m, e), f"{out}/sofia_{m}_{e}.png")
    print("gata", out)
