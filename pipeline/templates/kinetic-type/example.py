"""Video 3, 'Rule of 72': bold kinetic type. Full-bleed colour fields, hard cuts every few seconds,
blocks that split in two each time money doubles, green for money, red for debt.
Type: Anton (condensed) + Archivo Black captions with a heavy outline."""
import math, sys
from stage import *

job = sys.argv[1]
WD = Words(f"{job}/narration.words.json")
A = WD.at; E = WD.end
DUR = WD.duration + 0.4

BLACK, GREEN, CREAM, RED, DRED, WHITE, GOLD = "#111111", "#0E9F6E", "#F3EBDD", "#D7263D", "#6E0D1A", "#FFFFFF", "#FFC83D"
CAPS = WD.chunks(max_words=2, max_chars=14)


def pop(t, t0, d=0.22):
    """(scale, alpha) for a word slamming in at t0."""
    if t < t0:
        return 0, 0
    u = prog(t, t0, d)
    return lerp(1.35, 1.0, back(u, 2.2)), min(1, u * 3)


def big(c, s, x, y, size, color, t, t0, fname="anton", align="center", tracking=0):
    sc, a = pop(t, t0)
    if a <= 0:
        return
    c.save(); c.translate(x, y); c.scale(sc, sc)
    text(c, s, 0, 0, fname, size, rgb(color, a), align=align, tracking=tracking)
    c.restore()


def block(c, x, y, s, color, edge=BLACK, label=None, lsize=60, lcolor=BLACK):
    c.drawRect(skia.Rect(x - s / 2, y - s / 2, x + s / 2, y + s / 2), paint(rgb(color)))
    c.drawRect(skia.Rect(x - s / 2, y - s / 2, x + s / 2, y + s / 2), paint(rgb(edge), 8))
    if label:
        text(c, label, x, y + lsize * 0.36, "anton", lsize, rgb(lcolor))


# ------------------------------------------------------------------ shots
def s_divide(c, t, t0):
    big(c, "ONE", 540, 560, 200, CREAM, t, t0)
    big(c, "DIVISION", 540, 760, 200, CREAM, t, A("division"))
    sc, a = pop(t, A("division") + 0.2)
    if a:
        c.save(); c.translate(540, 1150); c.rotate(lerp(-90, 0, eo(prog(t, A("division") + 0.2, 0.4)))); c.scale(sc, sc)
        text(c, "÷", 0, 120, "archivo", 380, rgb(GREEN, a)); c.restore()


def s_split(c, t, t0):
    td = A("doubles.")
    u = eo(prog(t, td, 0.45))
    for side in ((-1, 1) if t >= td else (0,)):
        block(c, 540 + side * 190 * u, 900, 300, CREAM, label="$", lsize=180, lcolor=GREEN)
    big(c, "WHEN YOUR MONEY", 540, 420, 110, CREAM, t, A("when"))
    big(c, "DOUBLES", 540, 1400, 220, CREAM, t, td)


def s_never(c, t, t0):
    for i, (w, key, col) in enumerate([("MOST", "Most", BLACK), ("PEOPLE", "people", BLACK), ("NEVER", "never", RED), ("LEARN IT", "learn", BLACK)]):
        big(c, w, 540, 520 + i * 240, 250, col, t, A(key))


def s_rule(c, t, t0):
    big(c, "THE RULE OF", 540, 520, 150, CREAM, t, A("Rule"))
    big(c, "72", 540, 1220, 720, CREAM, t, A("72."))


def s_formula(c, t, t0):
    big(c, "72", 540, 520, 300, CREAM, t, A("Divide"))
    big(c, "÷ YOUR RATE", 540, 760, 160, GREEN, t, A("yearly"))
    big(c, "=", 540, 960, 160, CREAM, t, A("you get"))
    big(c, "YEARS TO", 540, 1160, 170, GOLD, t, A("years it"))
    big(c, "DOUBLE", 540, 1350, 170, GOLD, t, A("double."))


def s_bars(c, t, t0):
    x0, unit = 140, 62
    for i, (lab, yrs, key, keyy) in enumerate([("6%", 12, "6%,", "12 years."), ("8%", 9, "8%,", "9 years.")]):
        y = 650 + i * 520
        tk = A(key)
        big(c, lab, x0, y - 60, 170, CREAM, t, tk, align="left")
        u = eio(prog(t, A(keyy) - 0.5, 0.8))
        if t >= tk:
            c.drawRect(skia.Rect(x0, y + 20, x0 + unit * yrs * u, y + 150), paint(rgb(CREAM)))
            for k in range(1, 13):
                c.drawLine(x0 + unit * k, y + 165, x0 + unit * k, y + 185, paint(rgb(CREAM, 0.6), 4))
        if u > 0.95:
            big(c, f"{yrs} YRS", x0 + unit * yrs - 10, y + 120, 100, GREEN if u else CREAM, t, A(keyy) + 0.3, align="right")


def s_stack(c, t, t0):
    steps = [("$10K", "YEAR 0", A("$10,000"), 1), ("$20K", "YEAR 9", A("$20,000"), 2),
             ("$40K", "YEAR 18", A("$40,000"), 4), ("$80K", "YEAR 27", A("$80,000"), 8)]
    cur = [s for s in steps if t >= s[2]]
    big(c, "WATCH IT STACK", 540, 330, 120, BLACK, t, t0)
    if not cur:
        return
    amt, yr, ts, n = cur[-1]
    big(c, amt, 540, 620, 260, GREEN, t, ts)
    big(c, yr, 540, 740, 90, BLACK, t, ts)
    s = 150
    prev = cur[-2][3] if len(cur) > 1 else 0
    u = eo(prog(t, ts, 0.45))

    def slot(i):
        r, col = divmod(i, 4)
        n_row = min(4, n - r * 4)
        return 540 + (col - (n_row - 1) / 2) * (s + 24), 1380 - r * (s + 24)
    for i in range(n):
        x, y = slot(i)
        if prev and i >= prev:          # a copy splits off its parent block
            px, py = slot(i - prev)
            x, y = lerp(px, x, u), lerp(py, y, u)
        elif prev:                       # old blocks slide to their new slots
            r, col = divmod(i, 4)
            n_old = min(4, prev - r * 4)
            ox = 540 + (col - (n_old - 1) / 2) * (s + 24)
            x = lerp(ox, x, u)
        size = s * (eo(prog(t, ts, 0.3)) if not prev else 1)
        block(c, x, y, size, GREEN, label="$10K" if size > 100 else None, lsize=48, lcolor=CREAM)


def s_bigger(c, t, t0):
    big(c, "EACH DOUBLING", 540, 380, 140, CREAM, t, A("Each doubling"))
    big(c, "IS BIGGER", 540, 540, 140, GOLD, t, A("bigger"))
    big(c, "SAME MONEY. SAME RATE.", 540, 1560, 70, CREAM, t, t0)
    for i, (lab, h) in enumerate([("+$10K", 1), ("+$20K", 2), ("+$40K", 4)]):
        ti = A("Each doubling") + 0.35 * i
        u = eo(prog(t, ti, 0.5))
        x = 260 + i * 280
        top = 1400 - 180 * h * u
        if t >= ti:
            c.drawRect(skia.Rect(x - 100, top, x + 100, 1400), paint(rgb(CREAM)))
            text(c, lab, x, top - 24, "anton", 72, rgb(CREAM, u))


def s_debt(c, t, t0):
    big(c, "IT WORKS ON", 540, 650, 140, CREAM, t, A("works"))
    big(c, "DEBT", 540, 1100, 460, CREAM, t, A("debt"))
    big(c, "TOO", 540, 1300, 150, BLACK, t, A("too."))


def s_card(c, t, t0):
    # a credit card
    sc, a = pop(t, t0)
    c.save(); c.translate(540, 560); c.rotate(-6); c.scale(sc, sc)
    rrect(c, -330, -200, 330, 200, 34, rgb(RED))
    rrect(c, -250, -90, -150, -10, 12, rgb(GOLD))
    text(c, "24%", 120, 120, "anton", 200, rgb(CREAM))
    c.restore()
    td = A("doubles in")
    u = eo(prog(t, td, 0.45))
    for side in ((-1, 1) if t >= td else (0,)):
        block(c, 540 + side * 160 * u, 1120, 240, CREAM, edge=BLACK, label="$", lsize=150, lcolor=RED)
    if t >= A("just sits"):
        big(c, "JUST SITTING THERE", 540, 920, 70, CREAM, t, A("just sits"))
    big(c, "≈ 3 YEARS", 540, 1450, 170, GOLD, t, A("3 years."))


def s_split_screen(c, t, t0):
    c.drawRect(skia.Rect(0, 960, W, H), paint(rgb(RED)))
    big(c, "72 ÷ RATE", 540, 430, 150, CREAM, t, t0)
    big(c, "WORKS FOR YOU", 540, 640, 100, BLACK, t, A("Same math,") + 0.2)
    big(c, "72 ÷ RATE", 540, 1300, 150, CREAM, t, t0)
    big(c, "WORKS AGAINST YOU", 540, 1510, 100, BLACK, t, A("opposite"))


def s_check(c, t, t0):
    big(c, "CHECK IT", 540, 380, 150, GOLD, t, t0)
    big(c, "AT 10%", 540, 600, 130, CREAM, t, A("At 10%,"))
    big(c, "72 ÷ 10 = 7.2", 540, 860, 150, CREAM, t, A("72 divided"))
    if t >= A("The exact"):
        big(c, "EXACT: 7.3", 540, 1140, 150, GREEN, t, A("The exact"))
        sc, a = pop(t, E("7.3."))
        if a:
            p = skia.Path(); p.moveTo(450, 1330); p.lineTo(520, 1400); p.lineTo(650, 1250)
            c.save(); c.translate(540, 1330); c.scale(sc, sc); c.translate(-540, -1330)
            c.drawPath(p, paint(rgb(GREEN, a), 34)); c.restore()


def s_estimate(c, t, t0):
    big(c, "≈", 540, 820, 600, BLACK, t, t0, fname="archivo")
    big(c, "AN ESTIMATE", 540, 1060, 140, BLACK, t, A("estimate,"))
    big(c, "NOT A PROMISE", 540, 1220, 110, RED, t, A("not a"))
    big(c, "BUT CLOSE", 540, 1400, 140, GREEN, t, A("but it's"))


def s_final(c, t, t0):
    c.drawRect(skia.Rect(0, 960, W, H), paint(rgb(RED)))
    big(c, "YOUR MONEY", 540, 620, 180, CREAM, t, A("money doubling,"))
    big(c, "DOUBLING?", 540, 790, 120, BLACK, t, A("doubling,"))
    big(c, "YOUR DEBT?", 540, 1330, 180, CREAM, t, A("debt?"))
    sc, a = pop(t, A("or your"))
    if a:
        c.drawCircle(540, 960, 90 * sc, paint(rgb(BLACK, a)))
        text(c, "OR", 540, 990, "anton", 90, rgb(CREAM, a))


def s_calc(c, t, t0):
    big(c, "THE CALCULATOR", 540, 640, 140, CREAM, t, t0)
    big(c, "IS FREE", 540, 820, 160, GREEN, t, A("is free,"))
    sc, a = pop(t, A("link in"))
    if a:
        c.save(); c.translate(540, 1080); c.scale(sc, sc)
        rrect(c, -330, -90, 330, 90, 90, rgb(GREEN, a))
        text(c, "LINK IN BIO", 0, 42, "anton", 120, rgb(BLACK, a)); c.restore()


SHOTS = [(0.0, BLACK, s_divide), (A("tells"), GREEN, s_split), (A("Most"), CREAM, s_never),
         (A("It's called"), GREEN, s_rule), (A("Divide"), BLACK, s_formula), (A("At 6%,"), GREEN, s_bars),
         (A("Watch"), CREAM, s_stack), (A("Same money,"), GREEN, s_bigger), (A("But it"), RED, s_debt),
         (A("At 24%"), DRED, s_card), (A("Same math,"), GREEN, s_split_screen), (A("Want to"), BLACK, s_check),
         (A("It's an"), CREAM, s_estimate), (A("So is"), GREEN, s_final), (A("The calculator"), BLACK, s_calc)]
CUTS = [s[0] for s in SHOTS[1:]]


def captions(c, t, bg):
    for cp in CAPS:
        if cp["start"] <= t < cp["end"]:
            s = cp["text"].upper()
            text(c, s, 540, 1700, "archivo", 64, rgb(WHITE), stroke=14, stroke_color=rgb(BLACK))
            break


def frame(c, t):
    i = max(k for k, s in enumerate(SHOTS) if s[0] <= t)
    t0, bg, fn = SHOTS[i]
    c.clear(rgb(bg))
    # entry punch: the whole shot settles from a slight zoom
    u = prog(t, t0, 0.25)
    sc = lerp(1.06, 1.0, eo(u)) if i else 1.0
    c.save(); c.translate(540, 960); c.scale(sc, sc); c.translate(-540, -960)
    fn(c, t, t0)
    c.restore()
    if u < 1 and i:  # a white flash frame on the cut
        c.drawRect(skia.Rect(0, 0, W, H), paint(rgb(WHITE, 0.35 * (1 - prog(t, t0, 0.08)))))
    captions(c, t, bg)


MUSIC, MUSIC_GAIN = "bgm-cipher", 0.14
MUSIC_META = {"title": "Cipher", "artist": "Kevin MacLeod (incompetech.com)", "license": "CC BY 4.0"}


def sfx():
    out = []
    for k, tc in enumerate(CUTS):
        out.append((tc - 0.05, f"artisticdude-swishes/swish-{(k % 6) + 1}.wav", 0.28))
    for tt in (A("doubles."), A("$20,000"), A("$40,000"), A("$80,000"), A("doubles in")):
        out.append((tt, "kenney-digital/pepSound3.ogg", 0.35))
    out += [(A("72."), "kenney-impact/impactPunch_heavy_000.ogg", 0.5), (A("debt"), "kenney-impact/impactPunch_heavy_001.ogg", 0.5),
            (E("7.3."), "kenney-interface/confirmation_001.ogg", 0.4)]
    return out
