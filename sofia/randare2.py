"""Motorul v2: mai multe cadre, animații pe elemente, tranziții variate, praf auriu.

Refolosește lip sync-ul, subtitrările și camera din randare.py.
"""
import math, os, random, subprocess, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import randare as R
from randare import W, H, FPS, ease, load, camera, fade_in

# ---------------------------------------------------------------- utilitare de animație

def ease_back(x, s=1.6):
    x = min(1.0, max(0.0, x)) - 1
    return x * x * ((s + 1) * x + s) + 1


def with_alpha(layer, a):
    if a >= 0.999:
        return layer
    lay = layer.copy()
    lay.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    return lay


def scaled(layer, s, ax, ay, dy=0.0):
    """Scalează stratul în jurul punctului (ax, ay) — coordonatele stratului."""
    if abs(s - 1) < 1e-3 and not dy:
        return layer
    return layer.transform(layer.size, Image.AFFINE, (1 / s, 0, ax - ax / s, 0, 1 / s, ay - ay / s - dy / s), Image.BICUBIC)


# ---------------------------------------------------------------- scena cu straturi

class Card:
    """events: (strat, t_on, t_off, fel, ancoră_x, ancoră_y) în coordonate 1080x1920.
    fel: rise | pop | stamp | slow | fade | pulse"""
    def __init__(self, folder, events, cam=(1.0, 1.07, (540, 880), (540, 860)), extra=None):
        self.bg = load(f"{folder}/bg.png")
        self.folder = folder
        self.events = events
        self.cache = {}
        self.cam = cam
        self.extra = extra

    def L(self, n):
        if n not in self.cache:
            self.cache[n] = load(f"{self.folder}/{n}.png")
        return self.cache[n]

    def frame(self, t, lt, dur):
        img = self.bg.copy()
        k = img.size[0] / W
        for ev in self.events:
            name, on, off, kind = ev[:4]
            ax, ay = (ev[4], ev[5]) if len(ev) > 5 else (540, 880)
            if t < on:
                continue
            d = t - on
            lay = self.L(name)
            if kind == "pop":
                p = min(1.0, d / 0.32)
                s = 0.78 + 0.22 * ease_back(p)
                a = ease(d / 0.18)
                lay = scaled(lay, s, ax * k, ay * k)
            elif kind == "stamp":
                p = min(1.0, d / 0.22)
                s = 1.35 - 0.35 * ease(p)
                a = ease(d / 0.12)
                lay = scaled(lay, s, ax * k, ay * k)
            elif kind == "rise":
                a = ease(d / 0.28)
                lay = scaled(lay, 1.0, 0, 0, dy=(1 - a) * 26 * k)
            elif kind == "slow":
                a = ease(d / 0.6)
            elif kind == "pulse":
                a = ease(d / 0.4) * (0.82 + 0.18 * math.sin(2 * math.pi * d / 1.7))
            else:
                a = ease(d / 0.2)
            if off is not None:
                a *= 1 - ease((t - off) / 0.18)
            if a > 0.002:
                img = Image.alpha_composite(img, with_alpha(lay, a))
        if self.extra:
            img = self.extra(img, t, k)
        z0, z1, f0, f1 = self.cam
        p = ease(lt / max(dur, 0.01))
        z = z0 + (z1 - z0) * p
        fx = f0[0] + (f1[0] - f0[0]) * p
        fy = f0[1] + (f1[1] - f0[1]) * p
        return camera(img, z, fx, fy)


class Sofia2(R.SofiaScene):
    """Sofia cu „punch-in”: tăieturi bruște de încadrare în același segment.
    shots: [(t_rel, z0, z1, (fx, fy)), ...]"""
    def __init__(self, sofia_dir, mouth_at, blink_seed, shots):
        super().__init__(sofia_dir, mouth_at, blink_seed, (1, 1), (540, 860))
        self.shots = shots

    def frame(self, t, lt, dur):
        idx = max(i for i, s in enumerate(self.shots) if s[0] <= lt or i == 0)
        s0 = self.shots[idx]
        end = self.shots[idx + 1][0] if idx + 1 < len(self.shots) else dur
        self.zoom = (s0[1], s0[2])
        self.focus = s0[3]
        return R.SofiaScene.frame(self, t, lt - s0[0], max(0.1, end - s0[0]))


# ---------------------------------------------------------------- tranziții

def hblur(img, k):
    if k < 2:
        return img
    a = np.asarray(img, dtype=np.float32)
    c = np.cumsum(np.pad(a, ((0, 0), (k, k), (0, 0)), mode="edge"), axis=1)
    out = (c[:, 2 * k:] - c[:, :-2 * k]) / (2 * k)
    return Image.fromarray(np.clip(out[:, :W], 0, 255).astype(np.uint8))


def zoomed(img, s):
    cw, ch = W / s, H / s
    x0, y0 = (W - cw) / 2, (H - ch) / 2
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def transition(kind, A, B, p):
    e = ease(p)
    if kind == "xfade":
        return Image.blend(A, B, e)
    if kind == "push":
        a2 = zoomed(A, 1 + 0.28 * e)
        b2 = zoomed(B, 1.16 - 0.16 * e) if e < 0.999 else B
        return Image.blend(a2, b2, ease(min(1, p * 1.25)))
    if kind == "whip":
        off = int(W * e)
        can = Image.new("RGB", (W, H))
        can.paste(A, (-off, 0)); can.paste(B, (W - off, 0))
        return hblur(can, int(70 * math.sin(math.pi * p)))
    if kind == "dip":                                   # prin negru: schimbarea de tempo (formatul 4)
        k = Image.new("RGB", (W, H), (0, 0, 0))
        return Image.blend(A, k, ease(p * 2)) if p < 0.5 else Image.blend(k, B, ease(p * 2 - 1))
    if kind == "flash":
        base = A if p < 0.5 else B
        a = 0.28 * (1 - abs(p * 2 - 1))
        return Image.blend(base, Image.new("RGB", (W, H), (255, 236, 205)), a)
    return B


# ---------------------------------------------------------------- praf auriu

class Dust:
    def __init__(self, n=55, seed=11):
        rnd = random.Random(seed)
        self.p = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1.2, 3.4), rnd.uniform(-14, -34),
                   rnd.uniform(-6, 6), rnd.uniform(0, 6.28), rnd.uniform(0.4, 1.0)) for _ in range(n)]
        self.sprites = {}

    def sprite(self, r):
        r = round(r * 2) / 2
        if r not in self.sprites:
            s = int(r * 8) + 2
            im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse((s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r), fill=(255, 228, 170, 255))
            glow = im.filter(ImageFilter.GaussianBlur(r * 1.6))
            self.sprites[r] = Image.alpha_composite(glow, im.filter(ImageFilter.GaussianBlur(0.6)))
        return self.sprites[r]

    def draw(self, frame, t):
        for x, y, r, vy, vx, ph, a in self.p:
            yy = (y + vy * t) % H
            xx = (x + vx * t + 10 * math.sin(t * 0.5 + ph)) % W
            tw = a * (0.55 + 0.45 * math.sin(t * 1.7 + ph))
            sp = self.sprite(r)
            frame.alpha_composite(with_alpha(sp, tw * 0.7), (int(xx - sp.size[0] / 2), int(yy - sp.size[1] / 2)))
        return frame


# ---------------------------------------------------------------- randarea

def render(plan, out_mp4, audio_wav, encoder="libx264", preview_every=None):
    total = plan["total"]
    nframes = int(round(total * FPS))
    segs = plan["segments"]
    vign = R.make_vignette()
    rng = np.random.default_rng(7)
    grain = np.repeat(np.repeat(rng.normal(0, 1.6, (H // 2, W // 2, 1)).astype(np.float32), 2, 0), 2, 1)
    caps = plan["captions"]
    overlays = plan.get("overlays", [])
    dust = Dust()

    if encoder == "videotoolbox":
        venc = ["-c:v", "h264_videotoolbox", "-b:v", "12M", "-maxrate", "16M", "-bufsize", "24M", "-profile:v", "high"]
    else:
        venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "16M", "-bufsize", "24M", "-profile:v", "high"]
    cmd = [os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", audio_wav, *venc, "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out_mp4]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()

    def seg_frame(i, t):
        s = segs[i]
        return s["scene"].frame(t, max(0.0, t - s["start"]), s["end"] - s["start"]).convert("RGB")

    for fi in range(nframes):
        t = fi / FPS
        idx = max(i for i, s in enumerate(segs) if s["start"] <= t or i == 0)
        fr = None
        # tranziția spre segmentul următor / dinspre cel anterior
        for j in (idx, idx + 1):
            if 0 < j < len(segs):
                cut = segs[j]["start"]; d = segs[j].get("tdur", 0.4); kind = segs[j].get("trans", "xfade")
                if cut - d / 2 <= t < cut + d / 2:
                    p = (t - (cut - d / 2)) / d
                    fr = transition(kind, seg_frame(j - 1, t), seg_frame(j, t), p)
                    break
        if fr is None:
            fr = seg_frame(idx, t)
        fr = fr.convert("RGBA")
        dust.draw(fr, t)
        for ov in overlays:
            if ov["on"] <= t < ov["off"] + 0.4:
                a = fade_in(t, ov["on"], 0.3) * (1 - fade_in(t, ov["off"], 0.4))
                fr = Image.alpha_composite(fr, with_alpha(ov["img"], a))
        for f in plan.get("dyn", ()):                    # straturi desenate pe loc (bara de progres, flash-ul de start)
            fr = f(fr, t)
        caps.draw(fr, t)
        arr = np.asarray(fr.convert("RGB"), dtype=np.float32)
        arr = np.clip(arr * vign + grain, 0, 255).astype(np.uint8)
        ff.stdin.write(arr.tobytes())
        if preview_every and fi % preview_every == 0:
            Image.fromarray(arr).save(f"{os.path.dirname(out_mp4)}/v2prev_{fi:05d}.jpg", quality=85)
        if fi % 300 == 0:
            print(f"cadrul {fi}/{nframes}  {time.time()-t0:.0f}s", flush=True)
    ff.stdin.close(); ff.wait()
    print(f"gata în {time.time()-t0:.0f}s -> {out_mp4}")
