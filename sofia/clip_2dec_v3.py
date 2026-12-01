"""Clipul v3: energia zilei 2 dec. 2026 — retenție (bucle, schimbări de ritm) și conversie
(urmărire la mijloc, abonament la final). Public doar după ce pagina abonamentului e live."""
import json, os, sys, wave
import numpy as np
from PIL import Image
import randare as R
import randare2 as R2
import cadre_v2 as C

ROOT = os.path.dirname(os.path.abspath(__file__))
V2, V3, F1 = f"{ROOT}/build/v2", f"{ROOT}/build/v3", f"{ROOT}/build/frames"
OUT = f"{ROOT}/out"
words = [w for w in json.load(open(f"{ROOT}/audio_v3/words.json"))["words"] if w.get("type", "word") == "word" and not w["text"].startswith("[")]
norm = lambda s: s.lower().strip(".,?!…:;'\"")

# ------------------------------------------------------------ căutare în ordine (cursor)
cur = [0]
def at(*phrase, keep=False):
    """Indexul primului cuvânt al frazei, căutând de la cursor înainte."""
    ph = [p.lower() for p in phrase]
    for i in range(cur[0], len(words) - len(ph) + 1):
        if all(norm(words[i + k]["text"]) == ph[k] for k in range(len(ph))):
            if not keep:
                cur[0] = i
            return i
    raise KeyError(" ".join(phrase))

S_ = lambda i: words[i]["start"]
E_ = lambda i: words[i]["end"]
def cut(i):
    return (E_(i - 1) + S_(i)) / 2 if i > 0 else 0.0

# ------------------------------------------------------------ cadre ajutătoare
if not os.path.exists(f"{V3}/moves/w1.png"):
    C.words_card(f"{V3}/moves", "teal", 70, [("5", 170), ("MOVES", 96)], kicker="#4 IS THE ONE PEOPLE SKIP")

# ------------------------------------------------------------ vocea, gura
with wave.open(f"{ROOT}/audio_v3/voice.wav") as wv:
    v = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).astype(np.float32) / 32768
rms = np.sqrt(np.convolve(v ** 2, np.ones(1440) / 1440, mode="same"))[::480]
rms /= rms.max()
mouth = R.viseme_track(words, lambda t: float(rms[min(len(rms) - 1, max(0, int(t * 100)))]))

# ------------------------------------------------------------ repere din text (în ordine)
i_date = at("the", "date", "reduces"); i_six1 = at("six", "inside")
i_inside4 = at("inside", "a", "four"); i_four = at("four", "month"); i_one = at("one", "year")
i_opens = at("one", "opens"); i_builds = at("four", "builds"); i_protects = at("six", "protects")
i_rules = at("six", "rules"); i_home = at("home"); i_family = at("family"); i_health = at("health"); i_prom = at("promises")
i_here = at("here", "are", "the", "five")
i_a1 = at("one", "fix"); i_a2 = at("two", "cook"); i_a3 = at("three", "book"); i_a4 = at("four", "have"); i_a5 = at("five", "keep")
i_which = at("which", "one"); i_comment = at("comment", "the", "number")
i_num4 = at("number", "four", "matters"); i_say = at("say", "yes", "to", "one"); i_not = at("not", "to", "everyone")
i_follow = at("follow", "me")
i_work = at("at", "work"); i_answer = at("answer"); i_waiting = at("waiting"); i_fup = at("follow", "up")
i_fixc = at("fix", "the", "complaint"); i_grows = at("grows")
i_love = at("in", "love"); i_single = at("single"); i_apps = at("apps")
i_mist = at("and", "the", "mistake"); i_guilt0 = at("saying", "yes"); i_guilt = at("guilt")
i_fixing = at("fixing", "what"); i_nobody = at("nobody")
i_paying = at("paying"); i_happy = at("happy")
i_shadow = at("that's"); i_control = at("control"); i_dressed = at("dressed"); i_care = at("care")
i_but = at("but", "all", "of", "this"); i_yours = at("yours")
i_your = at("your", "personal"); i_name = at("name"); i_birth = at("birth"); i_hour = at("hour"); i_place = at("place")
i_every = at("every", "morning"); i_cal = at("a", "calendar"); i_best = at("best", "days"); i_dec = at("decisions")
i_and_read = at("and", "readings"); i_partner = at("partner"); i_child = at("child")
i_link = at("link", "in", "bio"); i_first = at("first", "week"); i_free = at("free")
i_and_tom = at("and", "tomorrow"); i_seven = at("seven"); i_most = at("most", "misunderstood")
total = E_(len(words) - 1) + 1.8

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

# 1. Sofia — cârligul
add(0.0, R2.Sofia2(sofia, mouth, 1, [(0.0, 1.0, 1.06, (540, 860))]))
# 2. calculul (rapid, doar pe ecran)
t = cut(i_date); dig = [t + 0.1 + 0.07 * k for k in range(7)]
math_ev = [(f"d{k}", x, None, "rise") for k, x in enumerate(dig)]
math_ev += [("total", dig[-1] + 0.15, None, "rise"), ("reduce", dig[-1] + 0.35, None, "rise"), ("result", S_(i_six1) - 0.04, None, "pop", 540, 1180)]
add(t, R2.Card(f"{F1}/math", math_ev, cam(0)), "push", 0.38)
# 3. straturile
t = cut(i_inside4)
add(t, R2.Card(f"{V2}/layers", [("r0", t + 0.05, None, "rise"), ("r1", S_(i_four) - 0.05, None, "rise"), ("r2", S_(i_one) - 0.05, None, "rise")],
               (1.0, 1.05, (540, 900), (540, 860))), "whip", 0.28)
# 4. tripleta rapidă 1-4-6
for idx, f in [(i_opens, "n1"), (i_builds, "n4"), (i_protects, "n6")]:
    add(cut(idx), R2.Card(f"{V2}/{f}", card_ev(cut(idx)), cam(idx)), "flash", 0.16)
# 5. sămânța
t = cut(i_rules); labs = [S_(i_home), S_(i_family), S_(i_health), S_(i_prom)]
seed_ev = [("c0", t + 0.05, None, "slow")] + [(f"c{k}", t + 0.15 + 0.1 * k, None, "slow") for k in range(1, 7)] + [("six", t + 0.25, None, "pop", 540, 900)]
seed_ev += [(f"l{k}", x - 0.05, labs[k + 1] - 0.08 if k + 1 < 4 else None, "rise") for k, x in enumerate(labs)]
add(t, R2.Card(f"{V2}/seed", seed_ev, (1.0, 1.08, (540, 900), (540, 900))), "push", 0.38)
# 6. bucla: „5 moves, #4 e cel sărit”
t = cut(i_here)
add(t, R2.Card(f"{V3}/moves", [("kicker", S_(i_here + 6) - 0.05, None, "rise"), ("w0", t + 0.05, None, "pop", 540, 760), ("w1", t + 0.15, None, "rise")], cam(1)), "whip", 0.26)
# 7. cele 5 mișcări — tăieturi rapide
for k, idx in enumerate([i_a1, i_a2, i_a3, i_a4, i_a5]):
    folder = f"{V3}/act3" if k == 3 else f"{V2}/act{k}"
    extra = [("sub0", cut(idx) + 0.35, None, "pop", 540, 1262)] if k == 3 else []
    add(cut(idx), R2.Card(folder, card_ev(cut(idx), counter=True, extra=extra), cam(k)), "whip", 0.24)
# 8. recap + comentariu
t = cut(i_which)
rec_ev = [(f"r{k}", t + 0.05 + 0.08 * k, None, "rise") for k in range(5)] + [("pill", S_(i_comment) - 0.05, None, "pulse")]
add(t, R2.Card(f"{V3}/recap", rec_ev, (1.0, 1.04, (540, 900), (540, 900))), "push", 0.36)
# 9. Sofia 2 — după o pauză de liniște; punch-in pe „Say yes”
t = cut(i_num4)
add(t, R2.Sofia2(sofia, mouth, 2, [(0.0, 1.06, 1.1, (540, 850)), (S_(i_say) - t - 0.05, 1.3, 1.36, (540, 820)), (S_(i_follow) - t - 0.05, 1.08, 1.12, (540, 860))]), "flash", 0.2)
# 10. muncă
t = cut(i_work)
wl = [("row0", S_(i_answer) - 0.05, None, "rise"), ("row1", S_(i_fup) - 0.05, None, "rise"), ("row2", S_(i_fixc) - 0.05, None, "rise"),
      ("chk0", E_(i_waiting) - 0.1, None, "pop", 190, 760), ("chk1", E_(i_fup + 1) - 0.1, None, "pop", 190, 930), ("chk2", E_(i_grows) - 0.15, None, "pop", 190, 1100)]
add(t, R2.Card(f"{V2}/worklist", wl, (1.0, 1.04, (540, 930), (540, 930))), "push", 0.38)
# 11. dragoste
t = cut(i_love)
add(t, R2.Card(f"{V2}/couple", card_ev(t, kicker=False), cam(2)), "whip", 0.26)
t = cut(i_single)
add(t, R2.Card(f"{V2}/single", card_ev(t, kicker=False, extra=[("sub0", S_(i_apps) - 0.05, None, "pop", 540, 1262)]), (1.0, 1.05, (540, 820), (540, 800))), "whip", 0.26)
# 12. greșeala — ritm încetinit, dronă
t = cut(i_mist)
add(t, R2.Card(f"{V3}/mistake", [("kicker", t + 0.05, None, "fade"), ("w0", t + 0.15, None, "rise"), ("w1", S_(i_mist + 2) - 0.05, None, "stamp", 540, 830)],
               (1.0, 1.1, (540, 840), (540, 840))), "push", 0.4)
for (idx, xt, f, k) in [(i_guilt0, S_(i_guilt), "av_guilt", 0), (i_fixing, S_(i_nobody), "av_fix", 1), (i_paying, S_(i_happy), "av_pay", 2)]:
    add(cut(idx), R2.Card(f"{V3}/{f}", card_ev(cut(idx), kicker=False, counter=True, extra=[("x", xt, None, "stamp", *IC)]), cam(k + 1)), "whip", 0.26)
t = cut(i_shadow)
add(t, R2.Card(f"{V2}/shadowtxt", [("kicker", t + 0.05, None, "fade"), ("w0", S_(i_control) - 0.04, None, "stamp", 540, 700),
                                     ("w1", S_(i_dressed) - 0.04, None, "rise"), ("w2", S_(i_care) - 0.04, None, "pop", 540, 960)],
               (1.06, 1.0, (540, 820), (540, 820))), "flash", 0.2)
# 13. puntea: „pentru toți… al tău?”
t = cut(i_but)
add(t, R2.Card(f"{V3}/everyone", [("grid", t + 0.05, None, "slow"), ("q", S_(i_yours) - 0.05, None, "pop", 540, 963),
                                   ("yours", S_(i_yours) + 0.05, None, "rise")], (1.0, 1.04, (540, 900), (540, 880))), "push", 0.4)
# 14. Sofia 3 — numeroscopul personal
t = cut(i_your)
add(t, R2.Sofia2(sofia, mouth, 3, [(0.0, 1.04, 1.09, (540, 860))]), "xfade", 0.4)
# 15. produsul
t = cut(i_every)
add(t, R2.Card(f"{V3}/p_day", [("phone", t + 0.05, None, "pop", 540, 895)], (1.0, 1.05, (540, 880), (540, 860))), "push", 0.38)
t = cut(i_cal)
add(t, R2.Card(f"{V3}/p_cal", [("cal", t + 0.05, None, "pop", 540, 840), ("chips", t + 0.3, None, "rise"),
                                ("hi", S_(i_best) - 0.05, None, "fade"), ("popup", S_(i_dec) - 0.05, None, "pop", 885, 1060)],
               (1.0, 1.05, (540, 900), (540, 880))), "whip", 0.26)
t = cut(i_and_read)
add(t, R2.Card(f"{V3}/p_family", [("c0", S_(i_partner) - 0.1, None, "pop", 540, 670), ("c1", S_(i_child) - 0.1, None, "pop", 540, 1030)],
               (1.0, 1.05, (540, 860), (540, 860))), "whip", 0.26)
t = cut(i_link)
add(t, R2.Card(f"{V3}/p_offer", [("t0", t + 0.05, None, "pop", 540, 760), ("t1", S_(i_first) - 0.05, None, "pop", 540, 1150),
                                  ("t2", S_(i_free) + 0.1, None, "fade")], (1.04, 1.0, (540, 900), (540, 900))), "flash", 0.2)
# 16. teaser-ul de mâine
t = cut(i_and_tom)
add(t, R2.Card(f"{V3}/teaser", [("kicker", t + 0.05, None, "fade"), ("icon", S_(i_seven) - 0.04, None, "pop", *IC),
                                 ("title", S_(i_most) - 0.05, None, "rise")], (1.0, 1.09, (540, 840), (540, 820))), "push", 0.4)
for k, s in enumerate(SEG):
    s["end"] = SEG[k + 1]["start"] if k + 1 < len(SEG) else total

# ------------------------------------------------------------ subtitrări și suprapuneri
num = {"*": {"six": "6"}}
for idx, w, d in [(i_four, "four", "4"), (i_one, "one", "1"), (i_opens, "one", "1"), (i_builds, "four", "4"),
                  (i_a1, "one", "1"), (i_a2, "two", "2"), (i_a3, "three", "3"), (i_a4, "four", "4"), (i_a5, "five", "5"),
                  (i_here + 3, "five", "5"), (i_here + 7, "four", "4"), (i_num4 + 1, "four", "4"), (i_seven, "seven", "7")]:
    num[idx] = {w: d}
caps = R.Captions(words, numerals=num, y=1450)

def ov(path):
    return Image.open(path).convert("RGBA").resize((R.W, R.H), Image.LANCZOS)
overlays = [dict(img=ov(f"{V3}/hook/hook.png"), on=0.12, off=cut(i_date) - 0.3),
            dict(img=ov(f"{V3}/chips/follow.png"), on=S_(i_follow) - 0.05, off=cut(i_work) - 0.2)]
for k, idx in enumerate([i_name, i_birth, i_hour, i_place]):
    overlays.append(dict(img=ov(f"{V3}/chips/chip{k}.png"), on=S_(idx) - 0.05, off=cut(i_every) - 0.25))
plan = dict(total=total, segments=SEG, captions=caps, overlays=overlays)

# ------------------------------------------------------------ sound design
ev = []
wh = ["whoosh_0", "whoosh_3", "whoosh_2", "whoosh_1"]
for k, s in enumerate(SEG[1:]):
    tr = s["trans"]
    if tr == "flash":
        ev.append((s["start"], "sparkle_2", -15, 0.0, "on"))
        ev.append((s["start"], "tick_2", -12, 0.0, "on"))
    else:
        ev.append((s["start"], wh[k % 4], -7 if tr in ("push", "whip") else -12, -0.45 if k % 2 else 0.45, "peak"))
    if tr == "push":
        ev.append((s["start"], "boom_1", -20, 0.0, "on"))
ev += [(0.0, "bowl_2", -9, 0.0, "on"), (0.05, "sparkle_1", -14, 0.2, "on"), (0.12, "card_3", -3, 0.0, "on")]
for k, x in enumerate(dig):
    ev.append((x, f"tick_{k % 4}", -11, -0.5 + k * 0.16, "on"))
ev += [(S_(i_six1), "riser_2", -15, 0.0, "end"), (S_(i_six1), "boom_3", -13, 0.0, "on")]
for x in [S_(i_four), S_(i_one)]:
    ev.append((x, "pop_2", -9, 0.0, "on"))
for idx in [i_opens, i_builds, i_protects, i_a1, i_a2, i_a3, i_a4, i_a5, i_love, i_single, i_guilt0, i_fixing, i_paying]:
    ev += [(cut(idx) + 0.05, "pop_1", -8, 0.0, "on"), (cut(idx) + 0.14, "card_3", -4, 0.25, "on")]
for k, x in enumerate(labs):
    ev.append((x, "pop_2", -10, -0.3 + 0.2 * k, "on"))
ev.append((cut(i_rules) + 0.05, "sparkle_3", -10, 0.0, "on"))
ev += [(cut(i_here) + 0.05, "boom_2", -16, 0.0, "on"), (S_(i_here + 6), "tick_1", -9, 0.3, "on")]
ev.append((cut(i_a4) + 0.35, "sparkle_2", -12, 0.0, "on"))
for k in range(5):
    ev.append((cut(i_which) + 0.05 + 0.08 * k, "tick_0", -12, -0.4 + 0.2 * k, "on"))
ev += [(S_(i_comment), "pop_0", -6, 0.0, "on"), (S_(i_comment) + 0.02, "sparkle_0", -12, 0.0, "on")]
# Sofia 2: liniște, apoi impact; accent pe „Say yes”, șoaptă cu muzica jos
ev += [(cut(i_num4), "revswell_0", -11, 0.0, "end"), (cut(i_num4), "boom_0", -12, 0.0, "on"), (cut(i_num4) + 0.03, "sparkle_0", -11, 0.0, "on"),
       (S_(i_say) - 0.03, "boom_1", -18, 0.0, "on"), (S_(i_follow) - 0.05, "pop_0", -8, 0.0, "on"), (S_(i_follow), "sparkle_3", -12, 0.0, "on")]
for e_ in wl[3:]:
    ev += [(e_[1], "tick_1", -9, -0.3, "on"), (e_[1] + 0.02, "pop_0", -12, -0.3, "on")]
ev.append((S_(i_apps), "tick_0", -10, 0.0, "on"))
# greșeala: impact, dronă, X-uri
ev += [(cut(i_mist) + 0.05, "boom_3", -10, 0.0, "on"), (cut(i_mist), "drone_1", -11, 0.0, "on"), (cut(i_paying), "drone_2", -13, 0.0, "on"),
       (S_(i_mist + 2), "boom_2", -14, 0.0, "on")]
for xt in [S_(i_guilt), S_(i_nobody), S_(i_happy)]:
    ev += [(xt, "boom_1", -13, 0.0, "on"), (xt, "tick_3", -7, 0.0, "on")]
ev += [(S_(i_control), "boom_2", -14, 0.0, "on"), (S_(i_care), "sparkle_2", -13, 0.0, "on")]
# puntea și finalul
ev += [(S_(i_yours), "pop_3", -7, 0.0, "on"), (S_(i_yours) + 0.02, "sparkle_1", -11, 0.0, "on")]
for k, idx in enumerate([i_name, i_birth, i_hour, i_place]):
    ev.append((S_(idx) - 0.05, "pop_1", -9, -0.4 + 0.27 * k, "on"))
ev += [(cut(i_every) + 0.05, "sparkle_3", -12, 0.0, "on"), (S_(i_best), "sparkle_2", -13, 0.2, "on"), (S_(i_dec), "pop_0", -8, 0.3, "on"),
       (S_(i_partner) - 0.1, "pop_1", -8, -0.2, "on"), (S_(i_child) - 0.1, "pop_1", -8, 0.2, "on"),
       (cut(i_link) + 0.05, "boom_1", -14, 0.0, "on"), (S_(i_first), "sparkle_1", -10, 0.0, "on"),
       (S_(i_seven), "riser_0", -14, 0.0, "end"), (S_(i_seven), "boom_3", -11, 0.0, "on"),
       (E_(len(words) - 1) + 0.15, "bowl_0", -8, 0.0, "on")]

dips = [(cut(i_num4) - 0.55, cut(i_num4) + 0.05, -40),           # liniștea dinaintea replicii cheie
        (S_(i_not) - 0.1, E_(i_not + 2) + 0.15, -9),              # șoapta
        (cut(i_mist), cut(i_but), -6)]                            # greșeala: muzica se retrage sub dronă
if "--fara-sunet" not in sys.argv:                          # mixajul cere scipy și biblioteca de sunete
    import sunet2
    lib = sunet2.Lib(f"{ROOT}/sunete")
    sunet2.mix(f"{ROOT}/audio_v3/voice.wav", f"{ROOT}/sunete/music_0.wav", f"{OUT}/mix_v3.wav", total, ev, lib,
               music_db=-11.0, duck_db=-8.0, dips=dips, stems=f"{OUT}/stem3" if "--stems" in sys.argv else None)
print(f"mix gata {total:.1f}s, {len(SEG)} cadre, {len(ev)} efecte")
if "--doar-sunet" in sys.argv:
    sys.exit(0)
R2.render(plan, f"{OUT}/sofia_2dec_v3.mp4", f"{OUT}/mix_v3_norm.wav",
          encoder="videotoolbox" if "--videotoolbox" in sys.argv else "libx264",
          preview_every=int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None)
