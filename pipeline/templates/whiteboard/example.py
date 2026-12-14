"""Whiteboard (B9-style) example: '$200 a month'. One pen draws and labels a diagram on
near-white paper; captions are static semantic lines under the drawing."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b9engine import *  # noqa: F401,F403

job = sys.argv[1]
F = Film(f"{job}/narration.words.json", seed=11)

# A: $200 a month for 30 years ... what does it turn into?
F.scene(0.0)
F.text("$200", 330, 470, size=190, group="a")
F.text("a month", 330, 560, size=80, group="a")
# calendar stack
for i, (dx, dy) in enumerate([(24, -24), (12, -12), (0, 0)]):
    F.rect(600 + dx, 330 + dy, 860 + dx, 560 + dy, width=4.5)
F.line((600, 390), (860, 390), width=4)
F.text("30", 730, 520, size=120)
F.text("years", 730, 640, size=70)
F.wait(F.at("What does it"))
F.text("?", 500, 1000, size=260, color=RED, speed=3)

# B: most people guess $72,000
F.scene(F.at("Most people") - 0.05)
F.person(260, 640, 1.1, pose="think")
F.oval(620, 420, 250, 140, width=4.5)
F.circle(400, 600, 14, width=4)
F.circle(365, 640, 9, width=4)
F.text("$72,000?", 620, 450, size=110)
F.wait(F.at("because"))
for i in range(3):
    x = 600 + i * 95
    for j in range(3):
        F.oval(x, 1000 - j * 26, 34, 12, width=4, speed=1.6)
F.text("what you put in", 720, 1130, size=60, color=GRAY)

# C: invested at 7% grows to about $244,000
F.scene(F.at("But invested") - 0.05)
F.line((150, 1050), (900, 1050), width=5)
F.line((150, 1050), (150, 330), width=5)
F.text("7% a year", 330, 420, size=90, color=INK)
F.wait(F.at("it grows"))
F.stroke(F.pen.curve([(155, 1020), (400, 975), (600, 880), (760, 720), (880, 470)], n=90), color=RED, width=7, speed=0.7)
F.circle(880, 470, 14, color=RED, width=6)
F.text("$244,000", 600, 600, size=120, color=RED)
F.text("30 years", 760, 1120, size=60, color=GRAY)

# D: deposited $72k + $172k growth -> drag growth on top
F.scene(F.at("You only deposited") - 0.05)
F.rect(170, 900, 420, 1100, width=5, group="you")
F.text("$72k", 295, 1030, size=90, group="you")
F.text("you put in", 295, 1170, size=60, color=GRAY)
F.wait(F.at("The other"))
F.rect(600, 300, 850, 760, width=6, color=RED, group="g")
F.text("$172k", 725, 560, size=95, color=RED, group="g")
F.text("growth", 725, 640, size=60, color=RED, group="g")
F.drag("g", -430, 140, dur=0.9)
F.text("= $244k", 650, 820, size=100)
F.wait(F.at("That's compound"))
F.text("compound interest", 500, 300, size=95, color=INK)
F.underline(170, 830, 325, color=RED, width=6)

# E: the honest part
F.scene(F.at("Now the honest") - 0.05)
F.text("the honest part", 500, 360, size=100)
F.underline(210, 790, 385, width=5)
F.wait(F.at("is a long-run"))
F.text("7% = long-run average", 140, 560, size=72, align="left")
F.wait(F.at("not a promise"))
F.text("not a promise", 140, 680, size=72, align="left", color=RED)
F.wait(F.at("before fees"))
F.text("before fees", 140, 800, size=72, align="left")
F.wait(F.at("In today's dollars"))
F.text("today's dollars:", 140, 960, size=72, align="left")
F.text("about $100k", 640, 1060, size=90, color=RED)

# F: time, not effort; closing question
F.scene(F.at("Still,") - 0.05)
F.circle(330, 560, 170, width=6)
F.line((330, 560), (330, 450), width=6)
F.line((330, 560), (410, 600), width=6)
F.text("time", 330, 800, size=100)
F.text(">", 560, 590, size=140, color=RED)
F.person(760, 470, 0.9, pose="stand")
F.text("effort", 760, 800, size=90, color=GRAY)
F.wait(F.at("So,"))
F.text("$200 a month", 500, 990, size=110, color=RED)
F.text("what age did you start?", 500, 1110, size=78)

F.build()
F.captions()
prep(F)
DUR = F.duration


def frame(c, t):
    draw_frame(F, c, t)


MUSIC, MUSIC_GAIN = "bgm-easy-lemon", 0.11
MUSIC_META = {"title": "Easy Lemon", "artist": "Kevin MacLeod (incompetech.com)", "license": "CC BY 4.0"}


def sfx():
    out = []
    for d in [e for e in F.events if e["kind"] == "drag"]:
        out += [(d["start"] + 0.3, "kenney-interface/click_002.ogg", 0.5), (d["start"] + 0.35 + d["dur"], "kenney-interface/drop_002.ogg", 0.45)]
    for s in F.scenes[1:]:
        out.append((max(0, s["start"] - 0.02), "kenney-interface/switch_002.ogg", 0.18))
    return out
