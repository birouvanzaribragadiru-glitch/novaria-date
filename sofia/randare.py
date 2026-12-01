"""Motorul de randare pentru clipurile Sofiei (1080x1920, 30 fps).

Intrări: vocea (WAV), cuvintele cu timpi (de la ElevenLabs), cadrele desenate
(build/frames, build/sofia) și planul clipului (segmente). Ieșire: MP4 H.264.
Lip sync: forme de gură alese din litere + timpii cuvintelor + volumul vocii.
Gândit pentru Mac mini (8 GB): un singur cadru în memorie, trimis direct în ffmpeg.
"""
import json, math, os, random, re, subprocess, sys, time, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
FONT_CAP = os.path.join(ROOT, "assets/fonts/Poppins-Bold.ttf")
GOLD = (241, 217, 154)

# ---------------------------------------------------------------- lip sync

VOW = set("aeiouy")


def word_visemes(word):
    """Litere -> forme de gură (aproximare bună pentru un personaj ilustrat)."""
    w = re.sub(r"[^a-z']", "", word.lower()).replace("'", "")
    out, i = [], 0
    while i < len(w):
        two = w[i:i + 2]
        c = w[i]
        if two in ("oo", "ou", "ow", "wh"):
            out.append(("F", 2)); i += 2; continue
        if two in ("th", "sh", "ch"):
            out.append(("B", 1)); i += 2; continue
        if two in ("ee", "ea", "ay", "ai", "ey"):
            out.append(("C", 2)); i += 2; continue
        if c in "mbp": v, wt = "A", 1
        elif c in "fv": v, wt = "G", 1
        elif c in "uw": v, wt = "F", 1.6
        elif c == "o": v, wt = "E", 2
        elif c == "a": v, wt = "D", 2
        elif c in "ei": v, wt = "C", 1.6
        elif c == "y": v, wt = ("C", 1.2) if i > 0 else ("B", 1)
        elif c == "l": v, wt = "C", 1
        else: v, wt = "B", 0.8
        if c == "e" and i == len(w) - 1 and len(w) > 2:   # e mut la final
            i += 1; continue
        out.append((v, wt)); i += 1
    return out or [("B", 1)]


def viseme_track(words, rms_fn, lead=0.035):
    """Listă (start, end, viseme), plus funcție t -> viseme."""
    ev = []
    for k, wd in enumerate(words):
        s, e = wd["start"], wd["end"]
        parts = word_visemes(wd["text"])
        tot = sum(p[1] for p in parts)
        t = s
        for v, wt in parts:
            d = (e - s) * wt / tot
            ev.append([t, t + d, v]); t += d
        nxt = words[k + 1]["start"] if k + 1 < len(words) else e + 1
        if nxt - e > 0.12:
            ev.append([e, nxt, "X"])
    # unește formele prea scurte (< 2 cadre)
    merged = []
    for a in ev:
        if merged and (a[1] - a[0] < 0.06 or merged[-1][2] == a[2]):
            merged[-1][1] = a[1]
            if a[2] in "DCE" and merged[-1][2] in "B":   # vocala câștigă
                merged[-1][2] = a[2]
        else:
            merged.append(a)
    starts = np.array([m[0] for m in merged])

    def at(t):
        tt = t + lead
        i = int(np.searchsorted(starts, tt, side="right")) - 1
        if i < 0 or tt > merged[i][1]:
            return "X"
        v = merged[i][2]
        if rms_fn(t) < 0.02 and v not in "AF":
            return "X"
        return v
    return at


# ---------------------------------------------------------------- utilitare

def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def load(p):
    return Image.open(p).convert("RGBA")


def camera(img, zoom, fx, fy):
    """Decupaj sub-pixel: zoom în jurul punctului (fx, fy) din coordonatele 1080x1920."""
    sw, sh = img.size
    k = sw / W
    cw, ch = sw / zoom, sh / zoom
    cx, cy = fx * k, fy * k
    x0 = min(max(cx - cw / 2, 0), sw - cw)
    y0 = min(max(cy - ch / 2, 0), sh - ch)
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def over(base, layer, alpha=1.0, dy=0.0):
    if alpha <= 0.001:
        return base
    if alpha < 0.999:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer = layer.copy(); layer.putalpha(a)
    if dy:
        layer = layer.transform(layer.size, Image.AFFINE, (1, 0, 0, 0, 1, -dy), Image.BICUBIC)
    return Image.alpha_composite(base, layer)


def fade_in(t, t0, d=0.25):
    return ease((t - t0) / d)


# ---------------------------------------------------------------- subtitrări

def caption_groups(words, hide, numerals):
    groups, cur = [], []
    for i, wd in enumerate(words):
        if i in hide:
            if cur: groups.append(cur); cur = []
            continue
        txt = wd["text"]
        cur.append(i)
        end_punct = txt.rstrip()[-1:] in ".,?!…" or txt.endswith("...")
        if len(cur) >= 3 or end_punct:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
    out = []
    for g in groups:
        s = words[g[0]]["start"]; e = words[g[-1]]["end"]
        out.append((s, e, g))
    # ține grupul pe ecran până la următorul dacă pauza e mică
    res = []
    for k, (s, e, g) in enumerate(out):
        nxt = out[k + 1][0] if k + 1 < len(out) else e + 0.6
        res.append((s - 0.05, min(nxt - 0.02, e + 0.5), g))
    return res


def clean_word(txt, i, numerals):
    t = txt.replace("...", "").replace("…", "")
    t = re.sub(r"[.,;:]$", "", t)
    low = t.lower().strip("?!")
    if low in numerals.get(i, {}) or low in numerals.get("*", {}):
        rep = numerals.get(i, {}).get(low) or numerals["*"].get(low)
        t = t.lower().replace(low, rep)
    return t


class Captions:
    def __init__(self, words, hide=(), numerals=None, y=1420, size=66):
        self.words = words
        self.groups = caption_groups(words, set(hide), numerals or {})
        self.num = numerals or {}
        self.font = ImageFont.truetype(FONT_CAP, size)
        self.y = y
        self.cache = {}

    def draw(self, frame, t):
        g = next((x for x in self.groups if x[0] <= t < x[1]), None)
        if not g:
            return frame
        s, e, idx = g
        toks = [clean_word(self.words[i]["text"], i, self.num) for i in idx]
        active = max([k for k, i in enumerate(idx) if self.words[i]["start"] <= t + 0.03] or [0])
        key = (tuple(idx), active)
        if key not in self.cache:
            layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            sp = self.font.getlength(" ")
            widths = [self.font.getlength(x) for x in toks]
            total = sum(widths) + sp * (len(toks) - 1)
            x = (W - total) / 2
            shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
            ds = ImageDraw.Draw(shadow)
            xs = x
            for tk, wdt in zip(toks, widths):
                ds.text((xs, 100), tk, font=self.font, fill=(0, 0, 0, 200), anchor="lm")
                xs += wdt + sp
            shadow = shadow.filter(ImageFilter.GaussianBlur(9))
            # „pastila” închisă din spate: subtitrarea se citește și peste rochia albă
            pill = Image.new("RGBA", layer.size, (0, 0, 0, 0))
            dp = ImageDraw.Draw(pill)
            pad_x, top, bot = 34, 100 - 52, 100 + 50
            dp.rounded_rectangle(((W - total) / 2 - pad_x, top, (W + total) / 2 + pad_x, bot), radius=34,
                                 fill=(18, 10, 34, 165))
            pill = pill.filter(ImageFilter.GaussianBlur(2))
            layer = Image.alpha_composite(layer, pill)
            layer = Image.alpha_composite(layer, shadow)
            d = ImageDraw.Draw(layer)
            for k, (tk, wdt) in enumerate(zip(toks, widths)):
                col = GOLD + (255,) if k == active else (255, 250, 240, 255)
                d.text((x, 100), tk, font=self.font, fill=col, anchor="lm",
                       stroke_width=2, stroke_fill=(20, 12, 30, 255))
                x += wdt + sp
            self.cache[key] = layer
        layer = self.cache[key]
        # mic „pop” la apariția grupului
        p = ease((t - s) / 0.12)
        a = p
        y = self.y - 100 + (1 - p) * 14
        lay = layer
        if a < 0.999:
            lay = layer.copy(); lay.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
        frame.alpha_composite(lay, (0, int(y)))
        return frame


# ---------------------------------------------------------------- scene

class SofiaScene:
    def __init__(self, sofia_dir, mouth_at, blink_seed, zoom, focus):
        self.bg = load(f"{sofia_dir}/bg.png")
        self.layers = {}
        self.dir = sofia_dir
        self.mouth_at = mouth_at
        self.zoom, self.focus = zoom, focus
        rnd = random.Random(blink_seed)
        self.blinks, t = [], 0.6
        while t < 600:
            self.blinks.append(t); t += rnd.uniform(2.4, 4.8)

    def sofia(self, m, e):
        k = (m, e)
        if k not in self.layers:
            self.layers[k] = load(f"{self.dir}/sofia_{m}_{e}.png")
        return self.layers[k]

    def eyes(self, t):
        for b in self.blinks:
            d = t - b
            if 0 <= d < 0.17:
                return "half" if d < 0.04 or d >= 0.12 else "closed"
        return "open"

    def frame(self, t, lt, dur):
        m = self.mouth_at(t)
        layer = self.sofia(m, self.eyes(t))
        sw = layer.size[0]; k = sw / W
        ang = 0.55 * math.sin(2 * math.pi * t / 5.3) + 0.25 * math.sin(2 * math.pi * t / 2.1)
        dy = 3.5 * math.sin(2 * math.pi * t / 4.2) * k
        px, py = 540 * k, 1150 * k
        rot = layer.rotate(ang, Image.BICUBIC, center=(px, py), translate=(0, dy))
        img = Image.alpha_composite(self.bg, rot)
        z0, z1 = self.zoom
        z = z0 + (z1 - z0) * ease(lt / dur)
        return camera(img, z, *self.focus)


class LayerScene:
    """Fundal + straturi care se aprind la timpi dați: [(nume, t_on, t_off, tip)]."""
    def __init__(self, folder, events, zoom, focus, extra=None):
        self.bg = load(f"{folder}/bg.png")
        self.folder = folder
        self.events = events
        self.cache = {}
        self.zoom, self.focus = zoom, focus
        self.extra = extra

    def L(self, n):
        if n not in self.cache:
            self.cache[n] = load(f"{self.folder}/{n}.png")
        return self.cache[n]

    def frame(self, t, lt, dur):
        img = self.bg.copy()
        k = img.size[0] / W
        for name, on, off, kind in self.events:
            if t < on:
                continue
            a = fade_in(t, on, 0.22 if kind != "slow" else 0.6)
            if off is not None:
                a *= 1 - fade_in(t, off, 0.18)
            dy = (1 - a) * 18 * k if kind == "rise" else 0
            if kind == "pulse":
                a *= 0.8 + 0.2 * math.sin(2 * math.pi * (t - on) / 1.6)
            img = over(img, self.L(name), a, dy)
        if self.extra:
            img = self.extra(img, t, k)
        z0, z1 = self.zoom
        z = z0 + (z1 - z0) * ease(lt / dur)
        return camera(img, z, *self.focus)


def ripples(center, t0s, maxr=520):
    """Unde aurii care pleacă din fereastră (la „louder”)."""
    def fx(img, t, k):
        cx, cy = center[0] * k, center[1] * k
        ov = None
        for t0 in t0s:
            d = t - t0
            if 0 <= d <= 1.6:
                if ov is None:
                    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(ov)
                r = (60 + (maxr - 60) * ease(d / 1.6)) * k
                a = int(170 * (1 - d / 1.6))
                dr.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 214, 140, a), width=int(4 * k))
        if ov is not None:
            ov = ov.filter(ImageFilter.GaussianBlur(1.2))
            img = Image.alpha_composite(img, ov)
        return img
    return fx


# ---------------------------------------------------------------- finisaj

def make_vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.7)) ** 2)
    return np.clip(1 - 0.38 * np.clip(d - 0.35, 0, 1) ** 1.6, 0, 1)[..., None]


# ---------------------------------------------------------------- randarea

def render(plan, out_mp4, audio_wav, encoder="libx264", preview_every=None):
    total = plan["total"]
    nframes = int(round(total * FPS))
    segs = plan["segments"]
    xf = plan.get("crossfade", 0.4)
    vign = make_vignette()
    rng = np.random.default_rng(7)
    # granulație fină și fixă: scoate benzile din degradeuri fără să umfle fișierul
    grain = np.repeat(np.repeat(rng.normal(0, 1.6, (H // 2, W // 2, 1)).astype(np.float32), 2, 0), 2, 1)
    caps = plan["captions"]
    overlays = plan.get("overlays", [])

    if encoder == "videotoolbox":
        venc = ["-c:v", "h264_videotoolbox", "-b:v", "12M", "-maxrate", "16M", "-bufsize", "24M", "-profile:v", "high"]
    else:
        venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "16M", "-bufsize", "24M", "-profile:v", "high"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", audio_wav, *venc, "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out_mp4]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t_start = time.time()
    for fi in range(nframes):
        t = fi / FPS
        # segmentul curent și, în jurul tăieturii, următorul
        idx = max(i for i, s in enumerate(segs) if s["start"] <= t or i == 0)
        s = segs[idx]
        fr = s["scene"].frame(t, t - s["start"], s["end"] - s["start"]).convert("RGB")
        if idx + 1 < len(segs):
            cut = segs[idx + 1]["start"]
            if t > cut - xf / 2:
                n = segs[idx + 1]
                fr2 = n["scene"].frame(t, max(0.0, t - n["start"]), n["end"] - n["start"]).convert("RGB")
                fr = Image.blend(fr, fr2, ease((t - (cut - xf / 2)) / xf))
        if idx > 0:
            cut = s["start"]
            if t < cut + xf / 2:
                p = segs[idx - 1]
                fr0 = p["scene"].frame(t, t - p["start"], p["end"] - p["start"]).convert("RGB")
                fr = Image.blend(fr0, fr, ease((t - (cut - xf / 2)) / xf))
        fr = fr.convert("RGBA")
        for ov in overlays:
            if ov["on"] <= t < ov["off"] + 0.4:
                a = fade_in(t, ov["on"], 0.3) * (1 - fade_in(t, ov["off"], 0.4))
                fr = over(fr, ov["img"], a)
        caps.draw(fr, t)
        arr = np.asarray(fr.convert("RGB"), dtype=np.float32)
        arr = np.clip(arr * vign + grain, 0, 255).astype(np.uint8)
        ff.stdin.write(arr.tobytes())
        if preview_every and fi % preview_every == 0:
            Image.fromarray(arr).save(f"{os.path.dirname(out_mp4)}/preview_{fi:05d}.jpg", quality=85)
        if fi % 150 == 0:
            el = time.time() - t_start
            print(f"cadrul {fi}/{nframes}  {el:.0f}s", flush=True)
    ff.stdin.close(); ff.wait()
    print(f"gata în {time.time()-t_start:.0f}s -> {out_mp4}")
