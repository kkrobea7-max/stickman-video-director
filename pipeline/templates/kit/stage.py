"""Shared motion renderer for the finance shorts: timing from narration words, easing,
fonts, text, camera helpers, frame loop piped to ffmpeg, and the audio mix.
Each video supplies its own world (palette, type, layout, camera, captions, sound)."""
import json, math, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
import skia

W, H, FPS = 1080, 1920, 30
KIT = Path(__file__).resolve().parent
ASSETS = str(KIT.parents[2] / "skills" / "directing-stickman-videos" / "assets")
LIB = f"{ASSETS}/b-audio-library/audio"
FONTS = {
    "anton": f"{ASSETS}/fonts/Anton.ttf",
    "archivo": f"{ASSETS}/fonts/ArchivoBlack.ttf",
    "nunito": f"{ASSETS}/fonts/Nunito.ttf",
    "noto": f"{ASSETS}/fonts/NotoSans.ttf",
    "caveat": f"{ASSETS}/fonts/Caveat.ttf",
    "mono": str(KIT / "fonts" / "JetBrainsMono-Regular.ttf"),
    "monob": str(KIT / "fonts" / "JetBrainsMono-Bold.ttf"),
}
_tf = {}


def font(name, size, weight=None):
    key = (name, weight)
    if key not in _tf:
        tf = skia.Typeface.MakeFromFile(FONTS[name])
        if weight is not None:  # variable fonts (Nunito): pick a weight axis value
            try:
                args = skia.FontArguments()
                coord = skia.FontArguments.VariationPosition.Coordinate(skia.FourByteTag('w', 'g', 'h', 't'), weight)
                args.setVariationDesignPosition(skia.FontArguments.VariationPosition([coord]))
                tf = tf.makeClone(args)
            except Exception:
                pass
        _tf[key] = tf
    f = skia.Font(_tf[key], size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    return f


def rgb(h, a=1.0):
    h = h.lstrip("#")
    return skia.Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(255 * max(0, min(1, a))))


def mixc(h1, h2, u, a=1.0):
    u = max(0, min(1, u))
    c1 = [int(h1.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    c2 = [int(h2.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    return skia.Color(*[int(a + (b - a) * u) for a, b in zip(c1, c2)], int(255 * a))


# ------------------------------------------------------------------ timing
def load_words(path):
    """Word timings in either format: the render kit's {"words","duration","lines"} or vidpipe's
    plain list of {"word","start","end"} (lines are inferred from sentence ends, duration from
    narration.wav beside it)."""
    d = json.load(open(path))
    if isinstance(d, dict):
        return d["words"], d["duration"], d["lines"]
    words, lines, cur, li = [], [], [], 0
    for w in d:
        if not w.get("word"):
            continue
        words.append({"word": w["word"], "start": float(w["start"]), "end": float(w["end"]), "line": li})
        cur.append(w["word"])
        if re.search(r"[.?!]$", w["word"]):
            lines.append(" ".join(cur)); cur = []; li += 1
    if cur:
        lines.append(" ".join(cur))
    wav = Path(path).with_name("narration.wav")
    if wav.exists():
        with wave.open(str(wav), "rb") as f:
            duration = f.getnframes() / float(f.getframerate())
    else:
        duration = words[-1]["end"] + 0.6
    return words, duration, lines


class Words:
    def __init__(self, path):
        self.words, self.duration, self.lines = load_words(path)
        self._norm = [w["word"].strip(".,?!").lower() for w in self.words]

    def idx(self, phrase, nth=1):
        toks = [t.strip(".,?!").lower() for t in phrase.split()]
        hits = [i for i in range(len(self._norm)) if self._norm[i:i + len(toks)] == toks]
        if len(hits) < nth:
            raise ValueError(f"phrase not found: {phrase!r} #{nth}")
        return hits[nth - 1], len(toks)

    def at(self, phrase, nth=1):
        return self.words[self.idx(phrase, nth)[0]]["start"]

    def end(self, phrase, nth=1):
        i, n = self.idx(phrase, nth)
        return self.words[i + n - 1]["end"]

    def line_start(self, li):
        return min(w["start"] for w in self.words if w["line"] == li)

    def chunks(self, max_words=3, max_chars=18):
        """Caption chunks: break at punctuation, word count or width."""
        out, cur = [], []
        for w in self.words:
            cur.append(w)
            txt = " ".join(c["word"] for c in cur)
            nxt_line = w is self.words[-1] or self.words[self.words.index(w) + 1]["line"] != w["line"]
            if w["word"][-1] in ".,?!:" or len(cur) >= max_words or len(txt) >= max_chars or nxt_line:
                out.append(cur); cur = []
        if cur:
            out.append(cur)
        res = []
        for i, c in enumerate(out):
            end = out[i + 1][0]["start"] if i + 1 < len(out) else self.duration
            if c[-1]["word"][-1] in ".?!":
                end = min(end, c[-1]["end"] + 0.4)
            res.append({"words": c, "text": " ".join(w["word"] for w in c), "start": c[0]["start"] - 0.04, "end": end})
        return res


# ------------------------------------------------------------------ easing
def clamp(u, a=0.0, b=1.0):
    return max(a, min(b, u))


def prog(t, t0, dur):
    return clamp((t - t0) / dur) if dur > 0 else float(t >= t0)


def eo(u):  # ease out cubic
    u = clamp(u); return 1 - (1 - u) ** 3


def eio(u):
    u = clamp(u); return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def back(u, s=1.7):
    u = clamp(u); u -= 1; return u * u * ((s + 1) * u + s) + 1


def lerp(a, b, u):
    return a + (b - a) * u


def keyframes(t, keys, ease=eio):
    """keys: [(time, value_tuple), ...] -> interpolated tuple at t."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t < t1:
            u = ease((t - t0) / (t1 - t0)) if t1 > t0 else 1
            return tuple(lerp(a, b, u) for a, b in zip(v0, v1))
    return keys[-1][1]


# ------------------------------------------------------------------ drawing
def paint(color, stroke=None, aa=True, cap="round"):
    p = skia.Paint(AntiAlias=aa, Color=color)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style); p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap if cap == "round" else skia.Paint.kButt_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def text_w(s, fname, size, tracking=0, weight=None):
    f = font(fname, size, weight)
    return f.measureText(s) + tracking * max(0, len(s) - 1)


def text(c, s, x, y, fname, size, color, align="center", tracking=0, weight=None, stroke=None, stroke_color=None, upto=None):
    """Draw text with baseline y. upto = number of characters revealed (float)."""
    f = font(fname, size, weight)
    w = text_w(s, fname, size, tracking, weight)
    x0 = x - w / 2 if align == "center" else (x - w if align == "right" else x)
    if tracking == 0 and upto is None:
        blob = skia.TextBlob.MakeFromString(s, f)
        if stroke:
            c.drawTextBlob(blob, x0, y, paint(stroke_color, stroke))
        c.drawTextBlob(blob, x0, y, paint(color))
        return x0, w
    cx = x0
    for i, ch in enumerate(s):
        if upto is not None and i >= upto:
            break
        blob = skia.TextBlob.MakeFromString(ch, f)
        if blob:
            if stroke:
                c.drawTextBlob(blob, cx, y, paint(stroke_color, stroke))
            c.drawTextBlob(blob, cx, y, paint(color))
        cx += f.measureText(ch) + tracking
    return x0, w


def rrect(c, x1, y1, x2, y2, r, color, stroke=None):
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(x1, y1, x2, y2), r, r), paint(color, stroke))


def vgrad(c, y1, y2, top, bottom, rect=None):
    p = skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, y1), (0, y2)], [top, bottom]))
    c.drawRect(rect or skia.Rect(0, 0, W, H), p)


def glow(c, x, y, r, color_hex, a=0.5):
    p = skia.Paint(Shader=skia.GradientShader.MakeRadial((x, y), r, [rgb(color_hex, a), rgb(color_hex, 0)]))
    c.drawCircle(x, y, r, p)


def money(v, k=False):
    return f"${v/1000:,.0f}k" if k else f"${v:,.0f}"


# ------------------------------------------------------------------ output
def stills(frame, times, out_png, scale=3):
    from PIL import Image
    surf = skia.Surface(W, H); c = surf.getCanvas(); imgs = []
    for t in times:
        c.save(); frame(c, t); c.restore()
        imgs.append(surf.makeImageSnapshot().toarray()[:, :, 2::-1].copy())
    row = np.concatenate([np.pad(i, ((0, 0), (6, 6), (0, 0)), constant_values=255) for i in imgs], axis=1)
    Image.fromarray(row).resize((row.shape[1] // scale, row.shape[0] // scale)).save(out_png)


def render(frame, duration, out_mp4, audio_wav):
    n = int(math.ceil(duration * FPS))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", audio_wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_mp4],
                          stdin=subprocess.PIPE)
    surf = skia.Surface(W, H); c = surf.getCanvas()
    for fi in range(n):
        c.save(); frame(c, fi / FPS); c.restore()
        try:
            ff.stdin.write(surf.makeImageSnapshot().tobytes())
        except BrokenPipeError:  # -shortest: audio ended first
            break
    try:
        ff.stdin.close()
    except BrokenPipeError:
        pass
    ff.wait()


def mix(narration, music, music_gain, sfx, duration, out_wav, prov_json, music_meta):
    """sfx: [(time, relative_path_under_LIB, gain)]"""
    inputs = ["-i", narration, "-stream_loop", "-1", "-i", f"{LIB}/music/{music}.mp3"]
    filt = [f"[1:a]atrim=0:{duration:.2f},volume={music_gain},afade=t=in:d=0.6,afade=t=out:st={duration-1.8:.2f}:d=1.8[m]"]
    labels = ["[0:a]", "[m]"]
    for i, (t, path, g) in enumerate(sfx):
        inputs += ["-i", f"{LIB}/{path}"]
        ms = max(0, int(t * 1000))
        filt.append(f"[{i+2}:a]volume={g},adelay={ms}|{ms}[s{i}]")
        labels.append(f"[s{i}]")
    filt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[a]", "-ar", "48000", out_wav], check=True)
    json.dump({"music": music_meta, "sfx": sorted({p for _, p, _ in sfx})}, open(prov_json, "w"), indent=1)
