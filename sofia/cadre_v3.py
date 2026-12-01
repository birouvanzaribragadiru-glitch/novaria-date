"""Cadrele v3: retenție și conversie (recap cu comentariu, greșeala, grila „pentru toți”,
cipuri nume/dată/oră/loc, machetele produsului, abonamentul, teaser-ul de mâine)."""
import os, random
import cadre_v2 as C
from cadre_v2 import svg, render, sky, glow_text, medallion, card, GOLD, GOLD_LT, LINE, ROSE, CAP, NUM

UI = "Inter"
W, H = C.W, C.H


def pill(cx, cy, text, size=38, pad=34, fill="#120a22", op=0.78, stroke=GOLD, col="#fff6e0", ls=4, font=CAP, weight=600):
    w = len(text) * size * 0.72 + pad * 2
    h = size * 1.9
    return (f'<rect x="{cx-w/2:.0f}" y="{cy-h/2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h/2:.0f}" fill="{fill}" opacity="{op}"/>'
            f'<rect x="{cx-w/2:.0f}" y="{cy-h/2:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h/2:.0f}" fill="none" stroke="{stroke}" stroke-width="2.5"/>'
            f'<text x="{cx}" y="{cy+size*0.36:.0f}" text-anchor="middle" font-family="{font}" font-weight="{weight}" font-size="{size}" '
            f'letter-spacing="{ls}" fill="{col}">{text}</text>')


def kicker_svg(text, y=420):
    return (f'<text x="540" y="{y}" text-anchor="middle" font-family="{CAP}" font-weight="500" font-size="40" '
            f'letter-spacing="10" fill="{GOLD}" opacity="0.92">{text}</text>'
            f'<line x1="400" y1="{y+30}" x2="680" y2="{y+30}" stroke="{GOLD}" stroke-width="1.5" opacity="0.5"/>')


def hook(out):
    os.makedirs(out, exist_ok=True)
    body = (f'<text x="540" y="240" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="56" '
            f'letter-spacing="8" fill="#000" opacity="0.55" filter="url(#glow6)">DECEMBER 2 IS A</text>'
            f'<text x="540" y="240" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="56" '
            f'letter-spacing="8" fill="#fff6e0">DECEMBER 2 IS A</text>' + glow_text(540, 385, "6 DAY", 140, gop=0.7, ls=6)
            + pill(540, 480, "5 MOVES · 1 MISTAKE", size=36))
    render(svg(body), f"{out}/hook.png")


def recap(out, items):
    os.makedirs(out, exist_ok=True)
    d, b = sky("violet", 61)
    render(svg(b + kicker_svg("WHICH ONE FIRST?", 470), d), f"{out}/bg.png")
    for i, it in enumerate(items):
        y = 650 + i * 150
        body = (f'<circle cx="230" cy="{y-14}" r="48" fill="#000" opacity="0.25"/>'
                f'<circle cx="230" cy="{y-14}" r="48" fill="none" stroke="{GOLD}" stroke-width="3"/>'
                + glow_text(230, y + 8, str(i + 1), 60, gop=0.6, ls=0)
                + glow_text(310, y + 2, it, 46, anchor="start", gop=0.3, ls=2, fill="#fff6e0"))
        render(svg(body), f"{out}/r{i}.png")
    bub = ('<g transform="translate(372 1405)" fill="none" stroke="#fff6e0" stroke-width="5" stroke-linejoin="round">'
           '<path d="M -22 -18 L 22 -18 Q 32 -18 32 -8 L 32 10 Q 32 20 22 20 L -4 20 L -16 32 L -14 20 L -22 20 '
           'Q -32 20 -32 10 L -32 -8 Q -32 -18 -22 -18 Z"/></g>')
    render(svg(pill(540, 1405, "COMMENT 1 – 5", size=48, pad=60, fill="#3a2366", op=0.9)), f"{out}/pill.png")


def everyone(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky("blue", 62)
    cells = []
    for r in range(6):
        for c in range(5):
            if (r, c) == (3, 2):
                continue
            x, y = 220 + c * 160, 610 + r * 125
            cells.append(f'<text x="{x}" y="{y}" text-anchor="middle" font-family="{CAP}" font-size="64" fill="{GOLD}" opacity="0.38">6</text>')
    render(svg(b + kicker_svg("TOMORROW FOR EVERYONE", 400), d), f"{out}/bg.png")
    render(svg("".join(cells)), f"{out}/grid.png")
    q = (f'<circle cx="540" cy="963" r="78" fill="{GOLD}" opacity="0.25" filter="url(#glow)"/>'
         f'<circle cx="540" cy="963" r="62" fill="none" stroke="{GOLD_LT}" stroke-width="3"/>'
         + glow_text(540, 995, "?", 96, gop=0.9, ls=0, fill="#fff1c9"))
    render(svg(q), f"{out}/q.png")
    render(svg(glow_text(540, 1335, "YOURS?", 84, gop=0.7, ls=10)), f"{out}/yours.png")


def chips(out):
    os.makedirs(out, exist_ok=True)
    pos = [(330, 210, "NAME"), (750, 210, "BIRTH DATE"), (330, 320, "HOUR"), (750, 320, "PLACE")]
    for i, (x, y, t) in enumerate(pos):
        render(svg(pill(x, y, t, size=40, pad=40)), f"{out}/chip{i}.png")
    render(svg(pill(540, 300, "FOLLOW FOR TOMORROW", size=40, pad=50, fill="#3a2366", op=0.9)), f"{out}/follow.png")


def phone_day(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky("violet", 63)
    render(svg(b + kicker_svg("EVERY MORNING · YOUR OWN DAY", 330), d), f"{out}/bg.png")
    x0, y0, w, h = 300, 415, 480, 960
    rows = [("ENERGY", "Movement, freedom, new faces"), ("BEST FOR", "Short trips · first meetings"),
            ("AVOID", "Signing anything in a rush"), ("TONIGHT", "Call the friend you miss")]
    ui = "".join(
        f'<text x="{x0+50}" y="{y0+430+i*120}" font-family="{CAP}" font-size="24" letter-spacing="5" fill="{GOLD}">{k}</text>'
        f'<text x="{x0+50}" y="{y0+470+i*120}" font-family="{UI}" font-size="27" fill="#efe7f7">{v}</text>'
        for i, (k, v) in enumerate(rows))
    week = "".join(
        f'<circle cx="{x0+90+i*50}" cy="{y0+900}" r="{14 if i==1 else 9}" fill="{GOLD if i==1 else "#6d5c8f"}" opacity="{1 if i==1 else 0.8}"/>'
        for i in range(7))
    phone = (f'<rect x="{x0-14}" y="{y0-14}" width="{w+28}" height="{h+28}" rx="74" fill="#0c0818"/>'
             f'<rect x="{x0-14}" y="{y0-14}" width="{w+28}" height="{h+28}" rx="74" fill="none" stroke="{GOLD}" stroke-width="3" opacity="0.7"/>'
             f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="60" fill="#1b1236"/>'
             f'<rect x="{x0+180}" y="{y0+22}" width="120" height="30" rx="15" fill="#0c0818"/>'
             f'<text x="{x0+50}" y="{y0+120}" font-family="{UI}" font-size="26" fill="#bfb2d6">Tuesday · Dec 2</text>'
             f'<text x="{x0+50}" y="{y0+170}" font-family="{UI}" font-weight="600" font-size="34" fill="#ffffff">Good morning, Anna</text>'
             f'<circle cx="{x0+w/2}" cy="{y0+290}" r="84" fill="{GOLD}" opacity="0.16" filter="url(#glow6)"/>'
             f'<circle cx="{x0+w/2}" cy="{y0+290}" r="76" fill="none" stroke="{GOLD}" stroke-width="3"/>'
             + glow_text(x0 + w / 2, y0 + 328, "5", 110, gop=0.6, ls=0, fill="#fff1c9")
             + f'<text x="{x0+w/2}" y="{y0+395}" text-anchor="middle" font-family="{CAP}" font-size="22" letter-spacing="6" fill="{GOLD}">YOUR PERSONAL DAY</text>'
             + ui + week)
    render(svg(phone), f"{out}/phone.png")


def calendar(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky("teal", 64)
    render(svg(b + kicker_svg("YOUR BEST DAYS FOR BIG DECISIONS", 360), d), f"{out}/bg.png")
    x0, y0, cw, ch = 130, 560, 117, 112
    head = "".join(f'<text x="{x0+cw*i+cw/2}" y="{y0-20}" text-anchor="middle" font-family="{CAP}" font-size="28" fill="{GOLD}" opacity="0.8">{t}</text>'
                   for i, t in enumerate(["M", "T", "W", "T", "F", "S", "S"]))
    good, bad = {4, 8, 13, 17, 22, 26, 31}, {10, 19, 28}
    cells, hi = [], []
    for day in range(1, 32):
        idx = day  # 1 dec. 2026 e marți -> coloana 1
        r, cidx = divmod(idx, 7)
        cx, cy = x0 + cidx * cw + cw / 2, y0 + r * ch + ch / 2
        cells.append(f'<text x="{cx:.0f}" y="{cy+12:.0f}" text-anchor="middle" font-family="{UI}" font-size="36" fill="#e9e2f5" opacity="0.85">{day}</text>')
        if day in good:
            hi.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="44" fill="{GOLD}" opacity="0.9"/>'
                      f'<text x="{cx:.0f}" y="{cy+12:.0f}" text-anchor="middle" font-family="{UI}" font-weight="700" font-size="36" fill="#1b1236">{day}</text>')
        if day in bad:
            hi.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="42" fill="none" stroke="{ROSE}" stroke-width="4" stroke-dasharray="6 6"/>')
    frame = (f'<rect x="{x0-30}" y="{y0-120}" width="{cw*7+60}" height="{ch*5+170}" rx="40" fill="#000" opacity="0.28"/>'
             f'<rect x="{x0-30}" y="{y0-120}" width="{cw*7+60}" height="{ch*5+170}" rx="40" fill="none" stroke="{GOLD}" stroke-width="2" opacity="0.55"/>'
             f'<text x="540" y="{y0-70}" text-anchor="middle" font-family="{CAP}" font-weight="600" font-size="40" letter-spacing="8" fill="{GOLD_LT}">DECEMBER 2026</text>')
    render(svg(frame + head + "".join(cells)), f"{out}/cal.png")
    render(svg("".join(hi)), f"{out}/hi.png")
    chips_ = (pill(250, 1290, "SIGN", size=34, pad=30, fill="#3a2366", op=0.95) + pill(445, 1290, "MOVE", size=34, pad=30)
              + pill(650, 1290, "LAUNCH", size=34, pad=30) + pill(860, 1290, "TALK", size=34, pad=30))
    render(svg(chips_), f"{out}/chips.png")
    # 26 dec.: rândul 3, coloana 5; bula stă dedesubt, pe rândul 4 care e gol în dreapta
    bx, by = x0 + 5 * cw + cw / 2, y0 + 3 * ch + ch / 2
    pop = (f'<path d="M {bx} {by+48} L {bx-18} {by+76} L {bx+18} {by+76} Z" fill="#fff6e0"/>'
           f'<rect x="{bx-150}" y="{by+74}" width="300" height="84" rx="22" fill="#fff6e0"/>'
           f'<text x="{bx}" y="{by+127}" text-anchor="middle" font-family="{UI}" font-weight="700" font-size="30" fill="#1b1236">Best day to sign</text>')
    render(svg(pop), f"{out}/popup.png")


def family(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky("amber", 65)
    render(svg(b + kicker_svg("FOR YOUR PARTNER · YOUR CHILD", 380), d), f"{out}/bg.png")

    def box(y, icon, title, line1, line2):
        g = C.ICONS[icon]
        return (f'<rect x="130" y="{y}" width="820" height="300" rx="36" fill="#000" opacity="0.28"/>'
                f'<rect x="130" y="{y}" width="820" height="300" rx="36" fill="none" stroke="{GOLD}" stroke-width="2" opacity="0.6"/>'
                f'<g transform="translate(270 {y+150}) scale(0.45)">{g}</g>'
                f'<text x="400" y="{y+105}" font-family="{CAP}" font-weight="600" font-size="40" letter-spacing="6" fill="{GOLD_LT}">{title}</text>'
                f'<text x="400" y="{y+170}" font-family="{UI}" font-size="32" fill="#f3ece2">{line1}</text>'
                f'<text x="400" y="{y+220}" font-family="{UI}" font-size="32" fill="#f3ece2">{line2}</text>')
    render(svg(box(520, "rings", "YOU + PARTNER", "Your numbers, side by side", "Best days to talk: 4 · 13 · 22")), f"{out}/c0.png")
    render(svg(box(880, "people", "YOUR CHILD", "Their cycle this month: 3", "Needs play and expression")), f"{out}/c1.png")


def offer(out):
    os.makedirs(out, exist_ok=True)
    d, b = sky("violet", 66)
    render(svg(b + medallion(cy=820, r=300), d), f"{out}/bg.png")
    arrow = (f'<g fill="none" stroke="{GOLD_LT}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">'
             f'<path d="M 540 640 L 540 520"/><path d="M 490 570 L 540 520 L 590 570"/></g>')
    render(svg(arrow + glow_text(540, 800, "LINK", 120, gop=0.7, ls=10) + glow_text(540, 930, "IN BIO", 120, gop=0.7, ls=10)), f"{out}/t0.png")
    render(svg(pill(540, 1150, "FIRST WEEK FREE", size=52, pad=60, fill="#3a2366", op=0.95)), f"{out}/t1.png")
    render(svg(f'<text x="540" y="1270" text-anchor="middle" font-family="{UI}" font-size="34" fill="#e9e2f5" opacity="0.85">'
               f'then $8 / month · cancel anytime</text>'), f"{out}/t2.png")


def teaser(out):
    card(out, "plum", 67, numeral="7", title=("THE MOST", "MISUNDERSTOOD NUMBER"), kicker="TOMORROW · DECEMBER 3")


def mistake(out):
    C.words_card(out, "ember", 68, [("THE", 64), ("MISTAKE", 132)], kicker="ON A 6 DAY")


if __name__ == "__main__":
    import sys
    R = sys.argv[1] if len(sys.argv) > 1 else "build/v3"
    hook(f"{R}/hook")
    recap(f"{R}/recap", ["FIX ONE THING AT HOME", "COOK FOR SOMEONE", "BOOK THE APPOINTMENT", "HAVE THE HONEST TALK", "KEEP ONE OLD PROMISE"])
    card(f"{R}/act3", "plum", 13, icon="talk", title=("HAVE THE", "HONEST TALK"), kicker="BEST FOR TOMORROW", counter="4 / 5",
         sub=("★  THE ONE PEOPLE SKIP",))
    card(f"{R}/av_guilt", "ember", 32, icon="yes", title=("A YES", "FROM GUILT"), cross=True, counter="1 / 3")
    card(f"{R}/av_fix", "ember", 31, icon="wrench", title=("UNASKED", "FIXING"), cross=True, counter="2 / 3")
    card(f"{R}/av_pay", "ember", 33, icon="coins", title=("PAYING", "TO PLEASE"), cross=True, counter="3 / 3")
    mistake(f"{R}/mistake")
    everyone(f"{R}/everyone")
    chips(f"{R}/chips")
    phone_day(f"{R}/p_day")
    calendar(f"{R}/p_cal")
    family(f"{R}/p_family")
    offer(f"{R}/p_offer")
    teaser(f"{R}/teaser")
    print("gata")
