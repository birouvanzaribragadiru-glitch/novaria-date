"""Clipul v3b: același clip v3 (energia zilei de 2 dec. 2026), fără partea cu abonamentul.
Se scoate tot de la „But all of this is tomorrow for everyone” până la „And tomorrow?” (puntea + oferta),
iar teaserul pentru 3 dec. vine imediat după „control, dressed up as care.”. Sunetul se remixează pe noua durată."""
import os, subprocess, sys, wave, json
import numpy as np

AICI = os.path.dirname(os.path.abspath(__file__))
SURSA = os.path.join(AICI, "clip_2dec_v3.py")
cod = open(SURSA, encoding="utf-8").read()
cod = cod[: cod.index('if "--fara-sunet" not in sys.argv:')]      # planul și efectele v3, fără mixaj și randare
g = {"__file__": SURSA, "__name__": "v3"}
exec(compile(cod, SURSA, "exec"), g)
R, R2, sunet2 = g["R"], g["R2"], __import__("sunet2")
words, SEG, ev, dips, num, total = g["words"], g["SEG"], g["ev"], g["dips"], g["num"], g["total"]
cut, i_but, i_and_tom = g["cut"], g["i_but"], g["i_and_tom"]
OUT, ROOT = g["OUT"], g["ROOT"]

# tăieturile cad în liniștea dinaintea lui „But” și a lui „And” (timpii Scribe sunt prea strânși: am verificat volumul vocii)
with wave.open(f"{ROOT}/audio_v3/voice.wav") as wv:
    SR_V = wv.getframerate()
    VV = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def liniste_inainte(t):
    """Primul punct, mergând înapoi de la t, unde vocea tace (10 ms sub -60 dB)."""
    while t > 0:
        x = VV[int((t - 0.01) * SR_V): int(t * SR_V)]
        if 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9) < -60:
            return t
        t -= 0.005
    return t


A = liniste_inainte(cut(i_but))
B = liniste_inainte(cut(i_and_tom)) - 0.30          # +0,3 s de respiro înainte de „And tomorrow?” (tot în liniște)
D = B - A
total2 = total - D
print(f"scot {A:.2f}–{B:.2f} s ({D:.2f} s); durata nouă {total2:.1f} s")


class Shift:
    """O scenă de după tăietură: îi dau timpul vechi, ca animațiile ei să rămână la locul lor."""
    def __init__(self, inner, d):
        self.inner, self.d = inner, d

    def frame(self, t, lt, dur):
        return self.inner.frame(t + self.d, lt, dur)


SEG2 = []
for s in SEG:
    if s["start"] < A:
        SEG2.append(dict(s))
    elif s["start"] >= B:
        SEG2.append(dict(s, start=s["start"] - D, scene=Shift(s["scene"], D)))
for k, s in enumerate(SEG2):
    s["end"] = SEG2[k + 1]["start"] if k + 1 < len(SEG2) else total2

nscot = i_and_tom - i_but
words2 = words[:i_but] + [dict(w, start=w["start"] - D, end=w["end"] - D) for w in words[i_and_tom:]]
num2 = {}
for k, v in num.items():
    if k == "*" or k < i_but:
        num2[k] = v
    elif k >= i_and_tom:
        num2[k - nscot] = v
caps2 = R.Captions(words2, numerals=num2, y=1450)
ov2 = [o for o in g["overlays"] if o["on"] < A]
plan2 = dict(total=total2, segments=SEG2, captions=caps2, overlays=ov2)

ev2 = [((e[0] - D) if e[0] >= B else e[0],) + tuple(e[1:]) for e in ev if not (A <= e[0] < B)]
dips2 = [(x0 - D if x0 >= B else x0, x1 - D if x1 >= B else min(x1, A), db) for x0, x1, db in dips if not (A <= x0 < B)]

# vocea: aceeași tăietură, cu o trecere de 10 ms ca să nu pocnească
with wave.open(f"{ROOT}/audio_v3/voice.wav") as wv:
    sr, ch = wv.getframerate(), wv.getnchannels()
    v = np.frombuffer(wv.readframes(wv.getnframes()), dtype=np.int16).astype(np.float32)
v = v.reshape(-1, ch)
ia, ib, f = int(A * sr), int(B * sr), int(0.01 * sr)
ramp = np.linspace(1, 0, f)[:, None]
v2 = np.concatenate([v[: ia - f], v[ia - f: ia] * ramp + v[ib - f: ib] * (1 - ramp), v[ib:]])
VOCE = f"{OUT}/voice_v3b.wav"
with wave.open(VOCE, "wb") as wv:
    wv.setnchannels(ch); wv.setsampwidth(2); wv.setframerate(sr)
    wv.writeframes(np.clip(v2, -32768, 32767).astype(np.int16).tobytes())

lib = sunet2.Lib(f"{ROOT}/sunete")
sunet2.mix(VOCE, f"{ROOT}/sunete/music_0.wav", f"{OUT}/mix_v3b.wav", total2, ev2, lib,
           music_db=-11.0, duck_db=-8.0, dips=dips2)

# loudnorm în două treceri: -14 LUFS, vârf -1,5 dBTP
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", f"{OUT}/mix_v3b.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json",
                    "-f", "null", "-"], capture_output=True, text=True)
m = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{OUT}/mix_v3b.wav", "-af",
                f"loudnorm=I=-14:TP=-1.5:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
                "-ar", "48000", "-c:a", "pcm_s16le", f"{OUT}/mix_v3b_norm.wav"], check=True)
print(f"mix gata {total2:.1f}s, {len(SEG2)} cadre, {len(ev2)} efecte")
if "--doar-sunet" in sys.argv:
    sys.exit(0)
R2.render(plan2, f"{OUT}/sofia_2dec_v3b.mp4", f"{OUT}/mix_v3b_norm.wav", encoder="libx264",
          preview_every=int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None)
