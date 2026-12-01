"""Mixajul v2: voce procesată + muzică ElevenLabs cu ducking pe benzi + biblioteca de efecte.

Efectele sunt generate o singură dată (sunete/*.wav) și refolosite în fiecare clip.
evenimente: (timp, nume, gain_db, pan, aliniere) — aliniere: 'on' (începe la timp),
'peak' (vârful cade pe timp), 'end' (se termină la timp, ex. riser).
"""
import json, wave
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000


def rd(p):
    with wave.open(p) as w:
        ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    x = x.reshape(-1, ch)
    return x if ch == 2 else np.repeat(x, 2, 1)


def wr(p, x):
    x = np.clip(x, -1, 1)
    with wave.open(p, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def filt(x, kind, f, order=4):
    return sosfilt(butter(order, f, kind, fs=SR, output="sos"), x, axis=0)


def follower(mono, att=0.03, rel=0.35, hop=48):
    env = np.sqrt(np.maximum(filt(mono ** 2, "low", 8, 2), 0))
    env = np.clip(env / (env.max() + 1e-9) * 5, 0, 1)
    out = np.zeros_like(env); acc = 0.0
    a1, r1 = np.exp(-hop / (att * SR)), np.exp(-hop / (rel * SR))
    for i in range(0, len(env), hop):
        e = env[i]; c = a1 if e > acc else r1
        acc = c * acc + (1 - c) * e
        out[i:i + hop] = acc
    return out


def reverb_ir(secs=2.2, seed=3):
    rng = np.random.default_rng(seed)
    n = int(secs * SR)
    ir = rng.standard_normal((n, 2)) * np.exp(-np.linspace(0, 6.5, n))[:, None]
    ir = filt(ir, "low", 6000, 2)
    return ir / np.sqrt((ir ** 2).sum(0))


class Lib:
    def __init__(self, folder):
        self.f = folder
        self.info = json.load(open(f"{folder}/info.json"))
        self.cache = {}

    def get(self, name):
        if name not in self.cache:
            x = rd(f"{self.f}/{name}.wav")
            i = self.info[name]
            x = x[: int(min(len(x) / SR, i["end"] + 0.4) * SR)]
            x = x / (np.abs(x).max() + 1e-9) * 0.9
            fade = np.minimum(1, np.arange(len(x))[::-1] / (0.08 * SR))[:, None]
            self.cache[name] = x * fade
        return self.cache[name]


def place(bus, clip, start):
    i = int(round(start * SR))
    if i < 0:
        clip = clip[-i:]; i = 0
    j = min(len(bus), i + len(clip))
    if j > i:
        bus[i:j] += clip[: j - i]


def mix(voice_wav, music_wav, out_wav, total, events, lib, music_db=-15.0, duck_db=-9.0, dips=(), music_offset=0.0, stems=None):
    n = int(total * SR)
    v = rd(voice_wav)[:n]
    voice = np.zeros((n, 2)); voice[: len(v)] = v
    voice *= 0.9 / (np.abs(voice).max() + 1e-9)

    m = rd(music_wav)
    m = m[int(music_offset * SR): int(music_offset * SR) + n]
    music = np.zeros((n, 2)); music[: len(m)] = m
    music /= (np.sqrt((music ** 2).mean()) + 1e-9)          # nivel de referință
    music *= 10 ** (music_db / 20) * 0.25
    t = np.arange(n) / SR
    music *= (np.minimum(1, t / 1.2) * np.minimum(1, (total - t) / 2.0))[:, None]

    # ducking: toată muzica scade sub voce, iar banda vocii (1–5 kHz) scade în plus
    env = follower(voice.mean(1))
    lo = filt(music, "low", 1100); hi = music - lo
    g_all = 10 ** ((duck_db * env) / 20)
    g_hi = 10 ** ((-5.0 * env) / 20)
    dip = np.ones(n)
    for a, b, db in dips:
        k = np.clip((t - a) / 0.25, 0, 1) * np.clip((b - t) / 0.4, 0, 1)
        dip *= 10 ** (db * k / 20)
    music = (lo * g_all[:, None] + hi * (g_all * g_hi)[:, None]) * dip[:, None]

    fx = np.zeros((n, 2))
    for (tm, name, gdb, pan, align) in events:
        c = lib.get(name)
        info = lib.info[name]
        if align == "peak":
            st = tm - info["peak"]
        elif align == "end":
            st = tm - info["end"]
        else:
            st = tm - info["onset"]
        th = (pan + 1) * np.pi / 4
        g = 10 ** (gdb / 20)
        place(fx, c * g * np.array([np.cos(th), np.sin(th)]) * np.sqrt(2), st)

    ir = reverb_ir()
    wet = np.stack([fftconvolve(fx[:, i], ir[:, i])[:n] for i in range(2)], 1)
    fx_bus = fx * 0.82 + wet * 0.35
    mwet = np.stack([fftconvolve(music[:, i], ir[:, i])[:n] for i in range(2)], 1)
    music_bus = music * 0.85 + mwet * 0.2
    vwet = np.stack([fftconvolve(voice[:, i], ir[:, i])[:n] for i in range(2)], 1)
    voice_bus = voice + vwet * 0.06

    master = voice_bus + music_bus + fx_bus
    if stems:
        for nm, x in (('voce', voice_bus), ('muzica', music_bus), ('efecte', fx_bus)):
            wr(f'{stems}_{nm}.wav', x)
    # limitator cu „look-ahead”: reduce doar vârfurile, nu turtește tot mixul
    ceil = 0.89
    look = int(0.004 * SR)
    a = np.abs(master).max(1)
    from scipy.ndimage import maximum_filter1d
    env = maximum_filter1d(a, size=2 * look + 1)
    g = np.minimum(1.0, ceil / np.maximum(env, 1e-9))
    rel = np.exp(-1 / (0.12 * SR))
    gs = np.empty_like(g); acc = 1.0
    for i in range(0, len(g), 32):
        blk = g[i:i + 32].min()
        acc = blk if blk < acc else rel ** 32 * acc + (1 - rel ** 32) * blk
        gs[i:i + 32] = acc
    master = master * gs[:, None]
    wr(out_wav, master)
