"""Video 1, '$200 a month': a night time-lapse. Coins stack into a tower over 30 years and the
camera rises with it. Palette: night navy into dawn; silver = what you put in, gold = growth.
Type: Nunito heavy. Captions: lower third over the ground, current word in gold."""
import math, random, sys
from stage import *

job = sys.argv[1]
WD = Words(f"{job}/narration.words.json")
A = WD.at; E = WD.end
DUR = WD.duration + 0.4

GY = 1380                       # screen y of the ground at camera height 0
TH, RX, RY = 20, 150, 34        # coin thickness and face radii (world px)
COIN = 2000                     # dollars per coin
N_DEP, N_ALL = 36, 122          # $72,000 and $243,994
N_B_DEP, N_B_ALL = 24, 52       # 20-year tower: $48,000 and $104,185
N_REAL = 50                     # $100,525 in today's dollars
XB = 520                        # world x of the second tower

SILVER = ("#D5DCE6", "#8A96A8", "#5E6B7E")
GOLD = ("#F7C95A", "#C48A1C", "#8A5E0E")
CREAM, GOLDT, CORAL, NAVY = "#F5EDDD", "#F7C95A", "#FF8A73", "#0B1426"

rs = random.Random(4)
STARS = [(rs.uniform(0, W), rs.uniform(0, 1500), rs.uniform(1.2, 3.2), rs.uniform(0, 6.28)) for _ in range(140)]
CAPS = WD.chunks(max_words=3, max_chars=20)

# ------------------------------------------------------------------ key times
t_coin1 = A("$200") + 0.1
t_q = A("What does")
t_dep0, t_dep1 = A("because"), E("put in.")
t_rate = A("7%")
t_g0, t_g1 = A("it grows"), E("$244,000.")
t_zoom = A("You only deposited")
t_other = A("The other")
t_ci = A("That's compound")
t_late = A("Now start")
t_b0, t_b1 = A("Same $200"), E("only 20 years.")
t_b_lbl = A("That's about")
t_gap = A("Waiting ten")
t_less = A("and you only")
t_honest = A("Now the honest")
t_avg = A("long-run average")
t_fees = A("before fees.")
t_today = A("In today's")
t_still = A("Still,")
t_time = A("time,")
t_so = A("So, $200")
t_calc = A("The calculator")


def n_coins_a(t):
    if t < t_coin1:
        return 0.0
    if t < t_dep0:
        return 1.0
    if t < t_g0:
        return lerp(1, N_DEP, eio(prog(t, t_dep0, t_dep1 - t_dep0 + 0.2)))
    if t < t_today:
        u = prog(t, t_g0, t_g1 - t_g0 - 0.15)
        return lerp(N_DEP, N_ALL, u ** 1.6)          # accelerating: growth on growth
    return lerp(N_ALL, N_REAL, eio(prog(t, t_today + 0.3, 1.6)))


def n_coins_b(t):
    return lerp(0, N_B_ALL, prog(t, t_b0, t_b1 - t_b0 + 0.4) ** 1.4) if t >= t_b0 else 0.0


def camera(t):
    """(cx, cy, zoom): cy <= 0 follows the tower top while it grows."""
    top = -n_coins_a(t) * TH
    follow = min(0.0, top + 880)
    keys = [(0, (0, 0, 1.0)), (t_g0, (0, 0, 1.0))]
    if t < t_zoom:
        return (0, follow, 1.0)
    keys = [(t_zoom - 0.05, (0, min(0.0, -N_ALL * TH + 880), 1.0)), (t_zoom + 1.6, (0, 0, 0.42)),
            (t_late, (0, 0, 0.42)), (t_late + 1.2, (XB / 2, 0, 0.42)),
            (t_honest - 0.4, (XB / 2, 0, 0.42)), (t_honest + 0.9, (-40, 0, 0.42)),
            (t_so - 0.3, (-40, 0, 0.42)), (t_so + 1.2, (0, 0, 0.62))]
    return keyframes(t, keys)


def to_screen(cam, x, y):
    cx, cy, z = cam
    return 540 + (x - cx) * z, GY + (y - cy) * z


# ------------------------------------------------------------------ pieces
def sky(c, t):
    dawn = eio(prog(t, t_honest, 4.0)) * 0.55 + eio(prog(t, t_still, 3.0)) * 0.45
    top = mixc("#081022", "#2A2752", dawn)
    bot = mixc("#1B2D52", "#E4875A", dawn)
    vgrad(c, 0, H, top, bot)
    if dawn > 0.4:  # the sun rising behind the tower: time
        s = eio(prog(t, t_still, 3.5))
        glow(c, 760, 1500 - 420 * s, 520, "#FFD58A", 0.55 * s)
        c.drawCircle(760, 1500 - 420 * s, 70, paint(rgb("#FFE2A8", 0.9 * s)))
    for x, y, r, ph in STARS:
        a = (0.45 + 0.4 * math.sin(t * 1.7 + ph)) * (1 - dawn)
        if a > 0.03:
            c.drawCircle(x, y, r, paint(rgb("#FFFFFF", a)))


def coin(c, cam, x, y, colors, alpha=1.0):
    cx, cy, z = cam
    sx, sy = to_screen(cam, x, y)
    rx, ry, th = RX * z, RY * z, TH * z
    topc, side, edge = colors
    c.drawOval(skia.Rect(sx - rx, sy - ry, sx + rx, sy + ry), paint(rgb(side, alpha)))
    c.drawRect(skia.Rect(sx - rx, sy - th, sx + rx, sy), paint(rgb(side, alpha)))
    c.drawOval(skia.Rect(sx - rx, sy - th - ry, sx + rx, sy - th + ry), paint(rgb(topc, alpha)))
    c.drawOval(skia.Rect(sx - rx, sy - th - ry, sx + rx, sy - th + ry), paint(rgb(edge, 0.55 * alpha), max(1, 2.2 * z)))


def tower(c, cam, x, n, n_dep, t, fade_from=None, alpha=1.0, drop=None):
    full = int(math.floor(n))
    for i in range(full):
        a = alpha
        if fade_from is not None and i >= fade_from:
            a *= 0.28
        coin(c, cam, x, -i * TH, SILVER if i < n_dep else GOLD, a)
    frac = n - full
    if frac > 0.02:  # the next coin dropping in
        y = -full * TH - (1 - eo(frac)) * 260
        coin(c, cam, x, y, SILVER if full < n_dep else GOLD, alpha * min(1, frac * 3))


def ground(c, cam):
    _, sy = to_screen(cam, 0, 0)
    c.drawRect(skia.Rect(0, sy, W, H), paint(rgb("#070B15")))
    c.drawLine(0, sy, W, sy, paint(rgb("#3A4A6B"), 3))


def label(c, s, x, y, size, color, align="center", a=1.0, fname="nunito", weight=900):
    if a <= 0.01:
        return
    text(c, s, x, y, fname, size, rgb(color, a), align=align, weight=weight)


def bracket(c, x, y1, y2, color, a, side=1):
    p = paint(rgb(color, a), 4)
    c.drawLine(x, y1, x, y2, p)
    c.drawLine(x, y1, x - 18 * side, y1, p)
    c.drawLine(x, y2, x - 18 * side, y2, p)


def dashed_h(c, x1, x2, y, color, a):
    p = paint(rgb(color, a), 3)
    p.setPathEffect(skia.DashPathEffect.Make([16, 12], 0))
    c.drawLine(x1, y, x2, y, p)


def hud(c, t):
    """Top counter: the running total while the tower grows."""
    a = prog(t, t_dep0 + 0.45, 0.3) * (1 - prog(t, t_zoom, 0.6))
    if a <= 0:
        return
    if t < t_g0:
        val = n_coins_a(t) / N_DEP * 72000 if t >= t_dep0 else 200
        sub, colr = "what you put in", "#D5DCE6"
        yr = 30 * prog(t, t_dep0, t_dep1 - t_dep0 + 0.2)
    else:
        u = prog(t, t_g0, t_g1 - t_g0 - 0.15)
        val = lerp(72000, 243994, u ** 1.6)
        sub, colr = "with 7% a year growth", GOLDT
        yr = None
    if yr is not None:
        label(c, f"YEAR {int(yr):d}", 540, 190, 46, "#9FB0CC", a=a, weight=800)
    label(c, money(round(val, -2) if val > 1000 else val), 540, 330, 150, colr, a=a)
    label(c, sub, 540, 400, 50, CREAM, a=a * 0.85, weight=700)


def captions(c, t):
    for cp in CAPS:
        if cp["start"] <= t < cp["end"]:
            f = font("nunito", 70, 900)
            words = [w["word"] for w in cp["words"]]
            widths = [f.measureText(w + " ") for w in words]
            x = 540 - (sum(widths) - f.measureText(" ")) / 2
            y = 1560
            for w, wd, ww in zip(cp["words"], widths, words):
                on = w["start"] - 0.03 <= t
                text(c, ww, x, y, "nunito", 70, rgb(GOLDT if on and t < w["end"] + 0.15 else CREAM, 1 if on else 0.55),
                     align="left", weight=900, stroke=10, stroke_color=rgb("#050810", 0.85))
                x += wd
            break


# ------------------------------------------------------------------ frame
def frame(c, t):
    sky(c, t)
    cam = camera(t)
    ground(c, cam)
    nA = n_coins_a(t)
    # ghost outline of the 30-year top after the today's-dollars squeeze
    if t_today <= t < t_still:
        x1, y = to_screen(cam, -RX, -N_ALL * TH - RY)
        x2, _ = to_screen(cam, RX, 0)
        dashed_h(c, x1 - 30, x2 + 30, y, CREAM, 0.6 * prog(t, t_today + 0.3, 0.6))
    fade_from = None
    if t >= t_fees and t < t_today + 0.4:
        fade_from = N_ALL - int(10 * prog(t, t_fees, 0.8))
    tower(c, cam, 0, nA, N_DEP, t, fade_from=fade_from)
    bA = 1 - prog(t, t_honest, 0.8)
    if t >= t_b0 and bA > 0:
        tower(c, cam, XB, n_coins_b(t), N_B_DEP, t, alpha=bA)

    # --- intro: one coin, the question mark ghost
    if t < t_dep0 + 0.6:
        a = 1 - prog(t, t_dep0, 0.5)
        label(c, "$200", 540, 520, 200, GOLDT, a=a * prog(t, 0.3, 0.3))
        label(c, "a month  ·  30 years", 540, 610, 62, CREAM, a=a * prog(t, A("30") - 0.1, 0.3), weight=700)
        if t >= t_q:
            k = prog(t, t_q, 0.5)
            p = paint(rgb(CREAM, 0.35 * k * a), 3); p.setPathEffect(skia.DashPathEffect.Make([14, 10], 0))
            c.drawRect(skia.Rect(540 - RX, 760, 540 + RX, GY - 30), p)
            label(c, "?", 540, 1060, 220, CREAM, a=0.8 * k * a)
    if t_rate <= t < t_g0 + 0.8:
        a = prog(t, t_rate, 0.3) * (1 - prog(t, t_g0 + 0.4, 0.4))
        label(c, "+7% a year", 540, 520, 88, GOLDT, a=a)

    # --- zoomed out: what you put in vs growth
    if t_zoom + 0.8 <= t < t_honest + 0.6:
        a = prog(t, t_zoom + 0.8, 0.5) * (1 - prog(t, t_late, 0.5))
        bx, y0 = to_screen(cam, RX + 40, 0)
        _, yd = to_screen(cam, 0, -N_DEP * TH)
        _, yt = to_screen(cam, 0, -N_ALL * TH)
        if a > 0:
            bracket(c, bx, yd, y0 - 4, "#D5DCE6", a, side=1)
            label(c, "$72k", bx + 26, (yd + y0) / 2 + 10, 74, "#D5DCE6", "left", a)
            label(c, "you put in", bx + 26, (yd + y0) / 2 + 62, 42, CREAM, "left", a * 0.8, weight=700)
            ag = a * prog(t, t_other, 0.5)
            bracket(c, bx, yt, yd - 6, GOLDT, ag, side=1)
            label(c, "$172k", bx + 26, (yt + yd) / 2 + 10, 92, GOLDT, "left", ag)
            label(c, "growth", bx + 26, (yt + yd) / 2 + 66, 46, CREAM, "left", ag * 0.85, weight=700)
            label(c, "$244k", 540, yt - 60, 84, GOLDT, a=a * (1 - prog(t, t_ci, 0.3)))
        if t >= t_ci:
            k = prog(t, t_ci, 0.4) * (1 - prog(t, t_late, 0.4))
            glow(c, 540, 300, 380, "#F7C95A", 0.25 * k)
            label(c, "compound", 540, 250, 120, CREAM, a=k)
            label(c, "interest", 540, 370, 120, GOLDT, a=k)

    # --- second example: start ten years later
    if t_late <= t < t_honest + 0.6:
        a = prog(t, t_late + 0.6, 0.5) * (1 - prog(t, t_honest, 0.5))
        xa, ya = to_screen(cam, 0, -N_ALL * TH)
        xb, yb = to_screen(cam, XB, -n_coins_b(t) * TH)
        _, yg = to_screen(cam, 0, 0)
        label(c, "30 yrs", xa, yg + 70, 46, CREAM, a=a, weight=800)
        label(c, "$244k", xa, ya - 40, 66, GOLDT, a=a)
        label(c, "20 yrs", xb, yg + 70, 46, CREAM, a=a * prog(t, t_b0, 0.4), weight=800)
        label(c, "10 years later", 540, 165, 70, CREAM, a=a, weight=900)
        ab = a * prog(t, t_b_lbl, 0.4)
        label(c, "$104k", xb, yb - 40, 66, GOLDT, a=ab)
        if t >= t_gap:
            k = a * prog(t, t_gap, 0.5)
            dashed_h(c, xa + 70, xb + 90, ya, CORAL, k)
            gx = xb + 100
            bracket(c, gx, ya, yb - 90, CORAL, k, side=1)
            label(c, "-$140k", gx + 20, (ya + yb) / 2 - 30, 78, CORAL, "left", k)
            label(c, "for waiting", gx + 20, (ya + yb) / 2 + 20, 42, CREAM, "left", k * 0.9, weight=700)
            kl = k * prog(t, t_less, 0.4)
            label(c, "you only put in", gx + 20, (ya + yb) / 2 + 100, 36, "#D5DCE6", "left", kl, weight=700)
            label(c, "$24k less", gx + 20, (ya + yb) / 2 + 150, 52, "#D5DCE6", "left", kl)

    # --- the honest part
    if t_honest <= t < t_still + 0.5:
        a = prog(t, t_honest, 0.4) * (1 - prog(t, t_still, 0.5))
        label(c, "the honest part", 540, 220, 84, CREAM, a=a)
        xa, y0 = to_screen(cam, 0, 0)
        _, yt = to_screen(cam, 0, -N_ALL * TH)
        if t >= t_avg:  # real returns zig-zag; the smooth 7% is only the average
            k = prog(t, t_avg, 1.4)
            rr = random.Random(9); pts = []
            n = 30
            for i in range(n + 1):
                u = i / n
                y = lerp(y0, yt, u) + (rr.uniform(-1, 1) * 90 if 0 < i < n else 0)
                pts.append((xa - RX * 0.42 - 70 - rr.uniform(0, 40) * (0 < i < n), y))
            m = max(2, int(len(pts) * k))
            pth = skia.Path(); pth.moveTo(*pts[0])
            for p in pts[1:m]:
                pth.lineTo(*p)
            c.drawPath(pth, paint(rgb(CORAL, a), 4))
            label(c, "real years", xa - 150, y0 - 40, 40, CORAL, "right", a * k, weight=800)
            label(c, "7% = average,", 540, 320, 58, GOLDT, a=a * k, weight=800)
            label(c, "not a promise", 540, 390, 58, CREAM, a=a * prog(t, A("not a promise"), 0.3), weight=800)
        if t_fees <= t < t_today + 0.5:
            k = prog(t, t_fees, 0.4) * (1 - prog(t, t_today, 0.4))
            label(c, "minus fees", xa + 110, yt + 60, 46, CORAL, "left", a * k, weight=800)
        if t >= t_today:
            k = prog(t, t_today + 0.6, 0.5)
            _, yr = to_screen(cam, 0, -N_REAL * TH)
            label(c, "≈ $100k", xa + 110, yr - 10, 76, GOLDT, "left", a * k)
            label(c, "in today's dollars", xa + 110, yr + 40, 40, CREAM, "left", a * k * 0.85, weight=700)

    # --- time, not effort
    if t_still <= t < t_so + 0.6:
        a = prog(t, t_time - 0.2, 0.4) * (1 - prog(t, t_so, 0.5))
        label(c, "time", 360, 300, 140, GOLDT, a=a)
        label(c, ">", 540, 290, 90, CREAM, a=a * prog(t, A("not effort."), 0.3))
        label(c, "effort", 730, 300, 90, "#9FB0CC", a=a * prog(t, A("not effort."), 0.3))

    # --- close
    if t >= t_so:
        a = prog(t, t_so, 0.5)
        label(c, "$200 a month.", 540, 280, 92, GOLDT, a=a)
        label(c, "What age did", 540, 410, 100, CREAM, a=a * prog(t, A("What age"), 0.3))
        label(c, "you start?", 540, 520, 100, CREAM, a=a * prog(t, A("What age"), 0.3))
        if t >= t_calc:
            k = prog(t, t_calc, 0.4)
            rrect(c, 290, 640, 790, 740, 50, rgb("#050810", 0.65 * k))
            label(c, "free calculator · link in bio", 540, 705, 40, GOLDT, a=k, weight=800)
    hud(c, t)
    captions(c, t)


MUSIC, MUSIC_GAIN = "bgm-morning", 0.13
MUSIC_META = {"title": "Morning", "artist": "Kevin MacLeod (incompetech.com)", "license": "CC BY 4.0"}


def sfx():
    out = [(t_coin1 + 0.05, "kenney-impact/impactMetal_light_000.ogg", 0.7)]
    for k, tt in enumerate([t_dep0 + 0.3, t_dep0 + 1.1, t_g0 + 0.2, t_g0 + 1.2, t_g0 + 2.0, t_b0 + 0.4, t_b0 + 1.5]):
        out.append((tt, f"kenney-rpg/handleCoins{'' if k % 2 else '2'}.ogg", 0.55))
    out += [(t_g1 + 0.2, "kenney-interface/glass_002.ogg", 0.5), (t_ci, "kenney-interface/glass_004.ogg", 0.4),
            (t_gap + 0.3, "kenney-interface/minimize_003.ogg", 0.4), (t_today + 0.3, "kenney-interface/minimize_006.ogg", 0.4),
            (t_calc, "kenney-interface/confirmation_002.ogg", 0.35)]
    return out
