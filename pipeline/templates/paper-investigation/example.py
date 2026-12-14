"""Video 2, 'the box nobody reads': an investigation on a paper statement lying on a desk.
Camera pushes, pans and zooms across the page; figures are highlighted, months are crossed
off in pen on a worksheet, a rubber stamp lands. Type: JetBrains Mono + red-pen hand notes.
Captions: a black label-tape strip at the top."""
import math, random, sys
from stage import *

job = sys.argv[1]
WD = Words(f"{job}/narration.words.json")
A = WD.at; E = WD.end
DUR = WD.duration + 0.4

PAPER = "#F4F0E6"; INKC = "#1E1E1E"; FINE = "#5A5A5A"; RED = "#C0262D"; BLUE = "#1F4FA8"; GRAPH = "#3D3D3D"
HL = "#FFE24A"; GREEN = "#7BDC8C"
PW, PH = 1000, 2900
CAPS = WD.chunks(max_words=3, max_chars=20)
rs = random.Random(5)
GRAIN = [(rs.uniform(-200, 1300), rs.uniform(0, 1), rs.uniform(0.6, 2.2), rs.uniform(0.04, 0.12)) for _ in range(90)]

GRID = {"A": dict(top=1400, n=52, color=RED, label="$150 / month"),
        "B": dict(top=1900, n=26, color=BLUE, label="$250 / month"),
        "C": dict(top=2400, n=34, color=GRAPH, label="$200 / month")}
CX0, CELL, COLS = 128, 62, 12

t_start = 0.0
t_box_glimpse = A("has a box")
t_owe = A("Say you owe")
t_5k, t_22 = A("$5,000"), A("22%")
t_A0, t_A1 = A("and it takes"), E("52 months.")
t_A4 = A("That's over")
t_Aint = A("and $2,798")
t_B = A("Now pay")
t_B0, t_B1 = A("Done in"), E("26 months,")
t_Bint = A("with $1,286")
t_save = A("That extra")
t_saves = A("saves you")
t_2y = A("and more than")
t_C = A("Even $50")
t_C0, t_C1 = A("it's 34"), E("34 months")
t_Cint = A("and $1,750")
t_box = A("And that box?")
t_mpw = A("It's the Minimum")
t_card = A("Since the 2009")
t_min = A("how long")
t_total = A("It also shows")
t_3y = A("the monthly payment")
t_find = A("Find the box")
t_yours = A("How many years")
t_calc = A("The calculator")


def camera(t):
    gA, gB, gC = (GRID[k]["top"] + 150 for k in "ABC")
    keys = [(0.0, (500, 950, 0.72)), (t_box_glimpse + 0.6, (500, 860, 0.95)),
            (t_owe - 0.2, (500, 860, 0.95)), (t_owe + 0.9, (500, 420, 1.08)),
            (t_A0 - 1.2, (500, 420, 1.08)), (t_A0 - 0.1, (500, gA, 1.05)),
            (t_B - 0.4, (500, gA, 1.05)), (t_B + 0.6, (500, gB, 1.05)),
            (t_save - 0.2, (500, gB, 1.05)), (t_save + 0.9, (500, (gA + gB) / 2 + 60, 0.88)),
            (t_C - 0.3, (500, (gA + gB) / 2 + 60, 0.88)), (t_C + 0.9, (500, gC, 1.05)),
            (t_box - 0.5, (500, gC, 1.05)), (t_box + 1.2, (500, 860, 1.12)),
            (t_card + 0.6, (500, 860, 1.12)), (t_min, (500, 980, 1.22)),
            (t_total - 0.1, (500, 980, 1.22)), (t_total + 0.8, (540, 1010, 1.22)),
            (t_find - 0.2, (540, 1010, 1.22)), (t_yours, (470, 1000, 1.7)),
            (t_calc - 0.2, (470, 1000, 1.7)), (t_calc + 1.2, (500, 900, 0.8))]
    return keyframes(t, keys)


def hand(seed, pts, amp=2.2):
    r = random.Random(seed); out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(4, int(math.hypot(x2 - x1, y2 - y1) / 10))
        for i in range(n):
            u = i / n
            out.append((x1 + (x2 - x1) * u + r.uniform(-amp, amp) * 0.5, y1 + (y2 - y1) * u + r.uniform(-amp, amp) * 0.5))
    out.append(pts[-1])
    return out


def draw_path(c, pts, frac, color, width, a=1.0):
    if frac <= 0:
        return
    m = max(2, int(len(pts) * min(1, frac)))
    p = skia.Path(); p.moveTo(*pts[0])
    for q in pts[1:m]:
        p.lineTo(*q)
    c.drawPath(p, paint(rgb(color, a), width))


def highlight(c, x1, y1, x2, y2, u, color=HL, a=0.55):
    if u <= 0:
        return
    p = paint(rgb(color, a)); p.setBlendMode(skia.BlendMode.kMultiply)
    c.drawRect(skia.Rect(x1, y1, x1 + (x2 - x1) * eo(u), y2), p)


def mono(c, s, x, y, size, color=INKC, align="left", bold=False, a=1.0):
    text(c, s, x, y, "monob" if bold else "mono", size, rgb(color, a), align=align)


def pen(c, s, x, y, size, color=RED, align="left", upto=None, a=1.0):
    text(c, s, x, y, "caveat", size, rgb(color, a), align=align, upto=upto, stroke=1.2, stroke_color=rgb(color, a))


def write(t, t0, s, rate=14):
    return (t - t0) * rate if t >= t0 else -1


# ------------------------------------------------------------------ desk & paper
def desk(c, t):
    vgrad(c, 0, H, rgb("#3B2A20"), rgb("#22170F"))
    for x, y, wdt, a in GRAIN:
        p = paint(rgb("#120B06", a), wdt)
        yy = y * H
        c.drawLine(-50, yy, W + 50, yy + 40 * math.sin(x / 300), p)
    glow(c, 300, 300, 1300, "#FFE9C4", 0.12)   # desk-lamp pool


def statement(c, t):
    mono(c, "ACCOUNT STATEMENT", 60, 120, 46, bold=True)
    c.drawLine(60, 150, 940, 150, paint(rgb(INKC), 3))
    rows = [("Statement closing date", "__/__/__"), ("Payment due date", "__/__/__"),
            ("New balance", "$5,000.00"), ("APR (purchases)", "22.00%"), ("Minimum payment due", "see box")]
    for i, (k, v) in enumerate(rows):
        y = 230 + i * 62
        if k == "New balance":
            highlight(c, 52, y - 34, 948, y + 12, prog(t, t_5k, 0.5))
        if k.startswith("APR"):
            highlight(c, 52, y - 34, 948, y + 12, prog(t, t_22, 0.5))
        mono(c, k, 60, y, 30)
        mono(c, v, 940, y, 30, align="right", bold=k in ("New balance", "APR (purchases)"))
        dots = paint(rgb(FINE, 0.5), 2); dots.setPathEffect(skia.DashPathEffect.Make([2, 8], 0))
        c.drawLine(60 + text_w(k, "mono", 30) + 14, y - 6, 940 - text_w(v, "mono", 30) - 14, y - 6, dots)
    # the box
    reveal = prog(t, t_mpw, 0.8)
    ink = mixc("#B9B4A8", INKC, reveal)
    c.drawRect(skia.Rect(60, 610, 940, 1100), paint(ink, 3))
    text(c, "Minimum Payment Warning:", 80, 660, "monob", 28, ink, align="left")
    for i, l in enumerate(["If you make only the minimum payment each period,",
                           "you will pay more in interest and it will take",
                           "you longer to pay off your balance. For example:"]):
        text(c, l, 80, 700 + i * 30, "mono", 21, ink, align="left")
    cols = [80, 370, 660]
    heads = [["If you make no", "additional charges", "and each month", "you pay..."],
             ["You will pay off the", "balance shown on this", "statement in about..."],
             ["And you will end up", "paying an estimated", "total of..."]]
    c.drawLine(70, 800, 930, 800, paint(ink, 2))
    for x, h in zip(cols, heads):
        for i, l in enumerate(h):
            text(c, l, x, 830 + i * 24, "mono", 18, ink, align="left")
    c.drawLine(70, 935, 930, 935, paint(ink, 2))
    c.drawLine(70, 1020, 930, 1020, paint(ink, 1.5))
    for x in (360, 650):
        c.drawLine(x, 800, x, 1100, paint(ink, 1.5))
    # row 1: only the minimum
    highlight(c, 66, 940, 934, 1016, prog(t, t_min, 0.6), a=0.5 * (1 - prog(t, t_total, 0.4)))
    text(c, "Only the minimum", 80, 972, "monob", 21, ink, align="left")
    text(c, "payment", 80, 998, "monob", 21, ink, align="left")
    text(c, "__ years", 380, 985, "monob", 26, ink, align="left")
    text(c, "$______", 670, 985, "monob", 26, ink, align="left")
    # row 2: the three-year payment
    highlight(c, 66, 1024, 934, 1096, prog(t, t_3y, 0.6), a=0.5 * (1 - prog(t, t_find, 0.4)))
    text(c, "$____", 80, 1068, "monob", 26, ink, align="left")
    text(c, "3 years", 380, 1068, "monob", 26, ink, align="left")
    text(c, "$______", 670, 1060, "monob", 24, ink, align="left")
    text(c, "(Savings = $____)", 670, 1088, "mono", 17, ink, align="left")
    if t >= t_total:
        k = prog(t, t_total, 0.5)
        pen(c, "the total", 690, 925 - 4, 40, a=k)
    # glimpse: the box hides in grey fine print, circled at the start
    if t_box_glimpse <= t < t_owe:
        draw_path(c, hand(3, [(500 + 470 * math.cos(a), 855 + 270 * math.sin(a)) for a in
                               [i / 40 * 6.6 - 1.8 for i in range(41)]], 2), prog(t, t_box_glimpse, 0.9), RED, 6)
    if t >= t_card:
        k = prog(t, t_card, 0.5)
        pen(c, "CARD Act, 2009", 560, 590, 52, upto=write(t, t_card, "CARD Act, 2009", 18))
    if t >= t_yours:
        k = prog(t, t_yours, 0.8)
        draw_path(c, hand(8, [(470 + 110 * math.cos(a), 977 + 38 * math.sin(a)) for a in
                               [i / 40 * 6.7 - 1.6 for i in range(41)]], 1.5), k, RED, 5)
        pen(c, "yours?", 470, 1150, 64, upto=write(t, t_yours + 0.3, "yours?", 10))


def grid(c, t, key, t0, t1, n_draw):
    g = GRID[key]; top = g["top"]
    # outline cells (52 for every grid so the empty months show)
    for i in range(52):
        r, col = divmod(i, COLS)
        x, y = CX0 + col * CELL, top + r * CELL
        c.drawRect(skia.Rect(x, y, x + CELL, y + CELL), paint(rgb("#9DB6C9", 0.7), 1.5))
    for i in range(n_draw):
        ti = t0 + (t1 - t0) * i / n_draw
        if t < ti:
            break
        u = prog(t, ti, 0.14)
        r, col = divmod(i, COLS)
        x, y = CX0 + col * CELL, top + r * CELL
        draw_path(c, hand(i * 7 + ord(key), [(x + 12, y + 12), (x + CELL - 12, y + CELL - 12)]), u * 2, g["color"], 4.5)
        draw_path(c, hand(i * 7 + ord(key) + 1, [(x + CELL - 12, y + 12), (x + 12, y + CELL - 12)]), u * 2 - 1, g["color"], 4.5)


def worksheet(c, t):
    # graph paper area
    c.drawRect(skia.Rect(40, 1240, 960, 2860), paint(rgb("#EEF3F6")))
    for x in range(40, 961, 31):
        c.drawLine(x, 1240, x, 2860, paint(rgb("#C9D9E4", 0.6), 1))
    for y in range(1240, 2861, 31):
        c.drawLine(40, y, 960, y, paint(rgb("#C9D9E4", 0.6), 1))
    pen(c, "$5,000 at 22%  ·  months to pay off", 70, 1310, 50, INKC, upto=write(t, t_A0 - 1.0, "", 40))
    # grid A
    gA = GRID["A"]
    if t >= t_A0 - 1.1:
        pen(c, gA["label"], CX0, gA["top"] - 22, 54, RED, upto=write(t, A("Pay $150"), "", 16))
        grid(c, t, "A", t_A0 + 0.2, E("52 months.") + 0.3, 52)
        if t >= E("52 months."):
            pen(c, "52 months", 560, gA["top"] + 4 * CELL + 50, 52, RED, upto=write(t, E("52 months."), "", 16))
        if t >= t_A4:
            pen(c, "4+ years", 900, gA["top"] - 22, 46, RED, align="right", upto=write(t, t_A4, "", 14))
        if t >= t_Aint:
            pen(c, "$2,798 interest", CX0, gA["top"] + 5 * CELL + 70, 60, RED, upto=write(t, t_Aint, "", 18))
    gB = GRID["B"]
    if t >= t_B:
        pen(c, gB["label"], CX0, gB["top"] - 22, 54, BLUE, upto=write(t, t_B, "", 16))
        grid(c, t, "B", t_B0, t_B1 + 0.3, 26)
        if t >= t_Bint:
            pen(c, "$1,286 interest", CX0, gB["top"] + 5 * CELL + 70, 60, BLUE, upto=write(t, t_Bint, "", 18))
        if t >= t_2y:  # the months you never have to pay
            u = prog(t, t_2y, 0.9)
            for i in range(26, 52):
                r, col = divmod(i, COLS)
                x, y = CX0 + col * CELL, gB["top"] + r * CELL
                highlight(c, x + 3, y + 3, x + CELL - 3, y + CELL - 3, clamp(u * 26 - (i - 26)), GREEN, 0.7)
            pen(c, "26 months free", 560, gB["top"] + 4 * CELL + 50, 50, "#1F7A35", upto=write(t, t_2y + 0.4, "", 16))
        if t >= t_saves:  # rubber stamp
            u = prog(t, t_saves, 0.22)
            s = lerp(1.8, 1.0, eo(u)); a = u
            c.save(); c.translate(640, gB["top"] + 140); c.rotate(-9); c.scale(s, s)
            stamp = rgb(RED, 0.85 * a)
            c.drawRect(skia.Rect(-230, -78, 230, 78), paint(stamp, 7))
            c.drawRect(skia.Rect(-216, -64, 216, 64), paint(stamp, 2.5))
            text(c, "SAVED $1,512", 0, 22, "monob", 58, stamp)
            c.restore()
    gC = GRID["C"]
    if t >= t_C:
        pen(c, gC["label"], CX0, gC["top"] - 22, 54, GRAPH, upto=write(t, A("At $200"), "", 16))
        grid(c, t, "C", t_C0, t_C1 + 0.6, 34)
        if t >= t_Cint:
            pen(c, "$1,750 interest", CX0, gC["top"] + 5 * CELL + 70, 60, GRAPH, upto=write(t, t_Cint, "", 18))
        if t >= t_C1:
            pen(c, "34 months", 560, gC["top"] + 4 * CELL + 50, 52, GRAPH, upto=write(t, t_C1, "", 16))


def captions(c, t):
    for cp in CAPS:
        if cp["start"] <= t < cp["end"]:
            s = cp["text"].upper()
            f = 50
            w = text_w(s, "monob", f)
            x1, x2 = 540 - w / 2 - 34, 540 + w / 2 + 34
            c.save(); c.translate(540, 250); c.rotate(-1.2); c.translate(-540, -250)
            rrect(c, x1, 196, x2, 282, 10, rgb("#111111"))
            text(c, s, 540, 256, "monob", f, rgb("#F4F4F4"))
            c.restore()
            break


def frame(c, t):
    desk(c, t)
    cx, cy, z = camera(t)
    c.save()
    c.translate(540, 960); c.scale(z, z); c.rotate(-1.1); c.translate(-cx, -cy)
    sh = skia.Paint(Color=rgb("#000000", 0.45), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 26))
    c.drawRect(skia.Rect(14, 24, PW + 14, PH + 24), sh)
    c.drawRect(skia.Rect(0, 0, PW, PH), paint(rgb(PAPER)))
    statement(c, t)
    worksheet(c, t)
    c.restore()
    if t >= t_calc:
        k = prog(t, t_calc + 0.6, 0.5)
        rrect(c, 230, 1480, 850, 1580, 12, rgb("#111111", 0.9 * k))
        text(c, "FREE CALCULATOR · LINK IN BIO", 540, 1545, "monob", 34, rgb(HL, k))
    captions(c, t)


MUSIC, MUSIC_GAIN = "bgm-investigations", 0.12
MUSIC_META = {"title": "Investigations", "artist": "Kevin MacLeod (incompetech.com)", "license": "CC BY 4.0"}


def sfx():
    out = [(0.2, "kenney-rpg/bookFlip2.ogg", 0.5), (t_5k, "artisticdude-swishes/swish-3.wav", 0.25), (t_22, "artisticdude-swishes/swish-5.wav", 0.25),
           (t_A0 - 0.6, "kenney-rpg/bookFlip1.ogg", 0.4), (t_B - 0.2, "kenney-rpg/bookFlip3.ogg", 0.4),
           (t_saves, "kenney-impact/impactPunch_medium_001.ogg", 0.7), (t_C - 0.2, "kenney-rpg/bookFlip1.ogg", 0.4),
           (t_box, "kenney-rpg/bookFlip2.ogg", 0.4), (t_2y, "artisticdude-swishes/swish-8.wav", 0.25),
           (t_min, "artisticdude-swishes/swish-3.wav", 0.25), (t_3y, "artisticdude-swishes/swish-5.wav", 0.25)]
    for t0, t1, n in ((t_A0 + 0.2, E("52 months.") + 0.3, 52), (t_B0, t_B1 + 0.3, 26), (t_C0, t_C1 + 0.6, 34)):
        for i in range(0, n, 6):
            out.append((t0 + (t1 - t0) * i / n, "fupi-erase/erase_0.wav", 0.18))
    return out
