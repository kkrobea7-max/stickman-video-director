"""Small B9 whiteboard renderer: one pen, authored strokes grown along their paths,
handwritten labels written glyph by glyph, an editor-style drag, static semantic captions.
Frames are drawn with skia and piped to ffmpeg. Throwaway project renderer for vidpipe samples."""
import json, math, random, subprocess, sys
import numpy as np
import skia

W, H, FPS = 1080, 1920, 30
BG = skia.Color(251, 251, 249)
INK = skia.Color(22, 22, 22)
RED = skia.Color(168, 30, 40)
GRAY = skia.Color(110, 110, 110)
CAP = skia.Color(70, 70, 70)
SEL = skia.Color(70, 140, 220)
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
from stage import load_words, ASSETS  # noqa: E402
FONT = f"{ASSETS}/fonts/Caveat.ttf"
TF = skia.Typeface.MakeFromFile(FONT)


def font(size):
    f = skia.Font(TF, size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    return f


# ---------------------------------------------------------------- geometry
class Pen:
    """Hand-jittered polylines."""

    def __init__(self, seed):
        self.r = random.Random(seed)

    def wob(self, n, amp):
        ph1, ph2 = self.r.uniform(0, 6.28), self.r.uniform(0, 6.28)
        f1, f2 = self.r.uniform(1.0, 2.2), self.r.uniform(2.5, 4.5)
        return [amp * (0.65 * math.sin(f1 * 6.28 * i / max(1, n - 1) + ph1) + 0.35 * math.sin(f2 * 6.28 * i / max(1, n - 1) + ph2)) for i in range(n)]

    def line(self, a, b, amp=2.0):
        (x1, y1), (x2, y2) = a, b
        L = math.hypot(x2 - x1, y2 - y1)
        n = max(6, int(L / 12))
        nx, ny = (-(y2 - y1) / (L or 1), (x2 - x1) / (L or 1))
        w = self.wob(n, amp * min(1, L / 200 + 0.3))
        return [(x1 + (x2 - x1) * i / (n - 1) + nx * w[i], y1 + (y2 - y1) * i / (n - 1) + ny * w[i]) for i in range(n)]

    def poly(self, pts, amp=2.0):
        out = []
        for a, b in zip(pts, pts[1:]):
            seg = self.line(a, b, amp)
            out += seg if not out else seg[1:]
        return out

    def ellipse(self, cx, cy, rx, ry, start=None, sweep=None, amp=0.03):
        start = self.r.uniform(-2.2, -1.2) if start is None else start
        sweep = (2 * math.pi + self.r.uniform(0.08, 0.25)) if sweep is None else sweep
        n = max(16, int((rx + ry) * abs(sweep) / 10))
        w = self.wob(n, amp)
        return [(cx + rx * (1 + w[i]) * math.cos(start + sweep * i / (n - 1)),
                 cy + ry * (1 + w[i]) * math.sin(start + sweep * i / (n - 1))) for i in range(n)]

    def curve(self, pts, amp=1.5, n=60):
        """Catmull-Rom through pts."""
        P = [pts[0]] + list(pts) + [pts[-1]]
        out = []
        for i in range(1, len(P) - 2):
            p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
            for k in range(n // (len(pts) - 1) + 1):
                t = k / (n // (len(pts) - 1))
                t2, t3 = t * t, t * t * t
                x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                if not out or (x, y) != out[-1]:
                    out.append((x, y))
        w = self.wob(len(out), amp)
        res = []
        for i, (x, y) in enumerate(out):
            j = min(i + 1, len(out) - 1); k = max(i - 1, 0)
            dx, dy = out[j][0] - out[k][0], out[j][1] - out[k][1]
            L = math.hypot(dx, dy) or 1
            res.append((x - dy / L * w[i], y + dx / L * w[i]))
        return res


def plen(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


# ---------------------------------------------------------------- film model
class Film:
    def __init__(self, words_json, seed=7):
        self.words, self.duration, self.lines = load_words(words_json)
        self.pen = Pen(seed)
        self.scenes = []          # each: {"start": t, "events": [...]}
        self.cursor_word = 0
        self.sfx = []             # (time, name, gain_db)

    # word lookup -------------------------------------------------------
    def at(self, phrase, after=None):
        toks = [t.strip(".,?!").lower() for t in phrase.split()]
        ws = [w["word"].strip(".,?!").lower() for w in self.words]
        start = self.cursor_word if after is None else after
        for i in range(start, len(ws)):
            if ws[i:i + len(toks)] == toks:
                self.cursor_word = i
                return self.words[i]["start"]
        raise ValueError(f"phrase not found: {phrase}")

    def end_of(self, phrase):
        self.at(phrase)
        n = len(phrase.split())
        return self.words[self.cursor_word + n - 1]["end"]

    # authoring ---------------------------------------------------------
    def scene(self, t):
        self.scenes.append({"start": t, "q": []})
        return self

    def wait(self, t):
        self.scenes[-1]["q"].append(("wait", t))

    def stroke(self, pts, color=INK, width=5.0, group=None, speed=1.0):
        self.scenes[-1]["q"].append(("stroke", {"pts": pts, "color": color, "width": width, "group": group, "speed": speed}))

    def text(self, s, x, y, size=80, color=INK, group=None, align="center", speed=1.0):
        f = font(size)
        widths = f.getWidths(f.textToGlyphs(s))
        total = sum(widths)
        x0 = x - total / 2 if align == "center" else (x - total if align == "right" else x)
        self.scenes[-1]["q"].append(("text", {"s": s, "x": x0, "y": y, "size": size, "color": color,
                                              "group": group, "widths": widths, "speed": speed}))
        return (x0, y - size * 0.75, x0 + total, y + size * 0.2)

    def drag(self, group, dx, dy, dur=0.9, bbox=None):
        self.scenes[-1]["q"].append(("drag", {"group": group, "dx": dx, "dy": dy, "dur": dur, "bbox": bbox}))

    # shapes ------------------------------------------------------------
    def line(self, a, b, **k):
        self.stroke(self.pen.line(a, b), **k)

    def rect(self, x1, y1, x2, y2, **k):
        p = self.pen
        self.stroke(p.poly([(x1, y1), (x2 + p.r.uniform(-3, 3), y1), (x2, y2), (x1, y2 + p.r.uniform(-3, 3)), (x1 + 4, y1 - 2)]), **k)

    def circle(self, cx, cy, r, **k):
        self.stroke(self.pen.ellipse(cx, cy, r, r), **k)

    def oval(self, cx, cy, rx, ry, **k):
        self.stroke(self.pen.ellipse(cx, cy, rx, ry), **k)

    def arrow(self, pts, head=26, **k):
        path = self.pen.curve(pts) if len(pts) > 2 else self.pen.line(pts[0], pts[1])
        self.stroke(path, **k)
        (ax, ay), (bx, by) = path[-6], path[-1]
        ang = math.atan2(by - ay, bx - ax)
        for s in (2.6, -2.6):
            self.line((bx, by), (bx + head * math.cos(ang + s), by + head * math.sin(ang + s)), **k)

    def underline(self, x1, x2, y, **k):
        self.stroke(self.pen.curve([(x1, y + 3), ((x1 + x2) / 2, y - 4), (x2, y + 2)]), **k)

    def person(self, x, y, s=1.0, pose="stand", **k):
        """Head centre at (x, y)."""
        r = 34 * s
        self.circle(x, y, r, **k)
        neck, hip = (x, y + r), (x, y + r + 120 * s)
        self.line(neck, hip, **k)
        sh = (x, y + r + 30 * s)
        if pose == "think":
            self.stroke(self.pen.poly([sh, (x + 55 * s, y + r + 80 * s), (x + 22 * s, y + r * 0.6)]), **k)
            self.line(sh, (x - 60 * s, y + r + 100 * s), **k)
        elif pose == "carry":
            self.stroke(self.pen.poly([sh, (x + 50 * s, y + r + 60 * s), (x + 85 * s, y + r + 45 * s)]), **k)
            self.stroke(self.pen.poly([sh, (x + 45 * s, y + r + 75 * s), (x + 85 * s, y + r + 65 * s)]), **k)
        elif pose == "point":
            self.line(sh, (x + 100 * s, y + r - 10 * s), **k)
            self.line(sh, (x - 50 * s, y + r + 100 * s), **k)
        else:
            self.line(sh, (x - 55 * s, y + r + 100 * s), **k)
            self.line(sh, (x + 55 * s, y + r + 100 * s), **k)
        bend = 18 * s if pose == "carry" else 0
        self.stroke(self.pen.poly([hip, (x - 30 * s + bend, y + r + 190 * s), (x - 48 * s, y + r + 250 * s)]), **k)
        self.stroke(self.pen.poly([hip, (x + 30 * s + bend, y + r + 190 * s), (x + 50 * s, y + r + 250 * s)]), **k)

    def coin(self, cx, cy, r=30, **k):
        self.circle(cx, cy, r, **k)
        self.text("$", cx, cy + r * 0.38, size=int(r * 1.3), **{kk: v for kk, v in k.items() if kk in ("group", "color")})

    def bag(self, cx, cy, s=1.0, label="$", label_size=None, **k):
        p = self.pen
        self.stroke(p.curve([(cx - 30 * s, cy - 60 * s), (cx - 85 * s, cy + 10 * s), (cx - 70 * s, cy + 70 * s), (cx, cy + 80 * s),
                             (cx + 70 * s, cy + 70 * s), (cx + 85 * s, cy + 10 * s), (cx + 30 * s, cy - 60 * s)], n=90), **k)
        self.stroke(p.poly([(cx - 30 * s, cy - 60 * s), (cx - 45 * s, cy - 95 * s), (cx + 45 * s, cy - 95 * s), (cx + 30 * s, cy - 60 * s)]), **k)
        self.text(label, cx, cy + 40 * s, size=label_size or int(70 * s), **{kk: v for kk, v in k.items() if kk in ("group", "color")})

    # scheduling --------------------------------------------------------
    def build(self, ink_speed=1300.0, text_speed=13.0):
        """Assign start/end times on one global pen queue per scene; speed the pen up if a scene overruns."""
        self.events = []
        for si, sc in enumerate(self.scenes):
            limit = self.scenes[si + 1]["start"] if si + 1 < len(self.scenes) else self.duration
            mult = 1.0
            for attempt in range(12):
                rs = random.Random(si)
                evs, t = [], sc["start"]
                for kind, ev in sc["q"]:
                    if kind == "wait":
                        t = max(t, ev)
                        continue
                    e = dict(ev, kind=kind, scene=si)
                    if kind == "stroke":
                        L = plen(ev["pts"])
                        dur = max(0.1, (L / (ink_speed * ev["speed"] * mult)) ** 0.85 * 0.9)
                        gap = (0.07 + 0.05 * rs.random()) / mult ** 0.5
                    elif kind == "text":
                        n = len(ev["s"].replace(" ", ""))
                        dur = max(0.18, n / (text_speed * ev["speed"] * mult) * (ev["size"] / 80) ** 0.3)
                        gap = 0.12 / mult ** 0.5
                    else:
                        dur, gap = ev["dur"] + 0.55, 0.15
                    e["start"], e["end"] = t, t + dur
                    t += dur + gap
                    evs.append(e)
                if t <= limit - 0.25 or attempt == 11:
                    break
                mult *= 1.15
            if mult > 1:
                print(f"scene {si}: pen sped up x{mult:.2f}", file=sys.stderr)
            if t > limit:
                print(f"WARN scene {si} overruns by {t - limit:.2f}s", file=sys.stderr)
            self.events += evs
        # stroke ledger for the B9 single-pen check
        ledger = []
        for i, e in enumerate(self.events):
            if e["kind"] in ("stroke", "text"):
                ledger.append({"scene": e["scene"], "id": f"s{e['scene']}-{i}", "gid": e.get("group") or f"g{i}",
                               "start": round(e["start"], 4), "end": round(e["end"], 4)})
        return ledger

    # captions ----------------------------------------------------------
    def captions(self, max_words=3, max_w=840, size=92):
        f = font(size)
        caps = []
        for li in range(len(self.lines)):
            ws = [w for w in self.words if w["line"] == li]
            chunk = []
            for w in ws:
                chunk.append(w)
                txt = " ".join(c["word"] for c in chunk)
                brk = w["word"][-1] in ".,?!:" or len(chunk) >= max_words or f.measureText(txt) > max_w
                if brk:
                    caps.append(chunk); chunk = []
            if chunk:
                caps.append(chunk)
        # merge dangling single short words into previous chunk in same sentence
        out = []
        for c in caps:
            if out and len(c) == 1 and len(c[0]["word"]) <= 4 and out[-1][-1]["word"][-1] not in ".?!" and c[0]["line"] == out[-1][0]["line"]:
                out[-1] = out[-1] + c
            else:
                out.append(c)
        res = []
        for i, c in enumerate(out):
            end = out[i + 1][0]["start"] if i + 1 < len(out) else self.duration
            if c[-1]["word"][-1] in ".?!":
                end = min(end, c[-1]["end"] + 0.35) if i + 1 < len(out) else end
            res.append({"text": " ".join(w["word"] for w in c), "start": c[0]["start"] - 0.05, "end": end})
        self.caps = res
        self.cap_size = size
        return res


# ---------------------------------------------------------------- rendering
def ease(u):
    u = min(1, max(0, u))
    return u * u * (3 - 2 * u) * 0.75 + u * 0.25


def stroke_paint(color, width):
    return skia.Paint(AntiAlias=True, Color=color, StrokeWidth=width, Style=skia.Paint.kStroke_Style,
                      StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


def path_of(pts, upto=None):
    p = skia.Path()
    p.moveTo(*pts[0])
    if upto is None:
        for q in pts[1:]:
            p.lineTo(*q)
        return p
    acc = 0
    for a, b in zip(pts, pts[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + seg >= upto:
            u = (upto - acc) / (seg or 1)
            p.lineTo(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            return p
        p.lineTo(*b)
        acc += seg
    return p


def draw_text(c, e, frac=1.0):
    f = font(e["size"])
    fill = skia.Paint(AntiAlias=True, Color=e["color"])
    edge = stroke_paint(e["color"], max(1.0, e["size"] / 45))
    s, x = e["s"], e["x"]
    n = len(s)
    shown = frac * n
    for i, ch in enumerate(s):
        if i >= shown:
            break
        w = e["widths"][i]
        if ch != " ":
            blob = skia.TextBlob.MakeFromString(ch, f)
            part = min(1.0, shown - i)
            c.save()
            if part < 1:
                c.clipRect(skia.Rect(x - 4, e["y"] - e["size"], x + 4 + w * part, e["y"] + e["size"] * 0.5))
            c.drawTextBlob(blob, x, e["y"], fill)
            c.drawTextBlob(blob, x, e["y"], edge)
            c.restore()
        x += w


def draw_event(c, e, frac=1.0):
    if e["kind"] == "stroke":
        L = plen(e["pts"])
        c.drawPath(path_of(e["pts"], None if frac >= 1 else L * frac), stroke_paint(e["color"], e["width"]))
    elif e["kind"] == "text":
        draw_text(c, e, frac)


def cursor(c, x, y, pressed=False):
    p = skia.Path()
    p.moveTo(x, y); p.lineTo(x, y + 46); p.lineTo(x + 12, y + 35); p.lineTo(x + 22, y + 56)
    p.lineTo(x + 30, y + 52); p.lineTo(x + 20, y + 32); p.lineTo(x + 36, y + 32); p.close()
    c.drawPath(p, skia.Paint(AntiAlias=True, Color=skia.ColorWHITE if not pressed else skia.Color(235, 240, 250)))
    c.drawPath(p, stroke_paint(INK, 3))


def group_bbox(events, gid):
    xs, ys = [], []
    for e in events:
        if e.get("group") != gid:
            continue
        if e["kind"] == "stroke":
            xs += [p[0] for p in e["pts"]]; ys += [p[1] for p in e["pts"]]
        elif e["kind"] == "text":
            xs += [e["x"], e["x"] + sum(e["widths"])]; ys += [e["y"] - e["size"] * 0.75, e["y"] + e["size"] * 0.2]
    return min(xs) - 22, min(ys) - 22, max(xs) + 22, max(ys) + 22


def draw_frame(film, c, t):
    events = film.events
    drags = [e for e in events if e['kind'] == 'drag']
    capf = font(film.cap_size)
    capfill = skia.Paint(AntiAlias=True, Color=CAP)
    capedge = stroke_paint(CAP, 1.4)
    si = max([i for i, s in enumerate(film.scenes) if s["start"] <= t] or [0])
    c.clear(BG)
    # group offsets from drags in this scene
    offs = {}
    ui = None
    for d in drags:
        if d["scene"] != si or t < d["start"]:
            continue
        acq, rel = 0.35, 0.2
        mv = d["dur"]
        u = (t - d["start"] - acq) / mv
        k = ease(min(1, max(0, u)))
        k = 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, u)))
        offs[d["group"]] = (d["dx"] * k, d["dy"] * k)
        if t < d["end"]:
            x1, y1, x2, y2 = d["bbox0"]
            ox, oy = offs[d["group"]]
            phase = "acq" if u < 0 else ("move" if u <= 1 else "rel")
            ui = (x1 + ox, y1 + oy, x2 + ox, y2 + oy, phase, (t - d["start"]) / 0.35)
    for e in events:
        if e["scene"] != si or e["kind"] == "drag" or t < e["start"]:
            continue
        frac = 1.0 if t >= e["end"] else (t - e["start"]) / (e["end"] - e["start"])
        if e["kind"] == "stroke":
            frac = ease(frac) if frac < 1 else 1
        o = offs.get(e.get("group"))
        if o:
            c.save(); c.translate(*o)
        draw_event(c, e, frac)
        if o:
            c.restore()
    if ui:
        x1, y1, x2, y2, phase, a = ui
        sel = stroke_paint(SEL, 3)
        sel.setPathEffect(skia.DashPathEffect.Make([14, 8], 0))
        if phase != "acq" or a > 0.5:
            c.drawRect(skia.Rect(x1, y1, x2, y2), sel)
            for hx, hy in ((x1, y1), (x2, y1), (x1, y2), (x2, y2)):
                c.drawRect(skia.Rect(hx - 7, hy - 7, hx + 7, hy + 7), skia.Paint(AntiAlias=True, Color=skia.ColorWHITE))
                c.drawRect(skia.Rect(hx - 7, hy - 7, hx + 7, hy + 7), stroke_paint(SEL, 2.5))
        cx, cy = (x1 + x2) / 2 + 10, (y1 + y2) / 2
        if phase == "acq":
            cx, cy = cx + 120 * (1 - min(1, a)), cy + 160 * (1 - min(1, a))
        cursor(c, cx, cy, pressed=phase == "move")
    # caption
    for cp in film.caps:
        if cp["start"] <= t < cp["end"]:
            blob = skia.TextBlob.MakeFromString(cp["text"], capf)
            w = capf.measureText(cp["text"])
            x = 500 - w / 2
            c.drawTextBlob(blob, x, 1365, capfill)
            c.drawTextBlob(blob, x, 1365, capedge)
            break


def prep(film):
    for d in [e for e in film.events if e['kind']=='drag']:
        d['bbox0'] = group_bbox([e for e in film.events if e['scene'] == d['scene']], d['group'])


def stills(film, times, out_png):
    prep(film)
    surf = skia.Surface(W, H); c = surf.getCanvas(); imgs=[]
    for t in times:
        draw_frame(film, c, t); imgs.append(surf.makeImageSnapshot().toarray()[:, :, 2::-1].copy())
    from PIL import Image
    row = np.concatenate([np.pad(i, ((0,0),(4,4),(0,0))) for i in imgs], axis=1)
    Image.fromarray(row).resize((row.shape[1]//3, row.shape[0]//3)).save(out_png)


def render(film, out_mp4, audio_wav, extra_end=0.0):
    events = film.events
    total = film.duration + extra_end
    nframes = int(total * FPS)
    drags = [e for e in events if e["kind"] == "drag"]
    for d in drags:
        d["bbox0"] = group_bbox([e for e in events if e["scene"] == d["scene"]], d["group"])
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", audio_wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_mp4],
                          stdin=subprocess.PIPE)
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    for fi in range(nframes):
        draw_frame(film, c, fi / FPS)
        ff.stdin.write(surf.makeImageSnapshot().tobytes())
    ff.stdin.close()
    ff.wait()
