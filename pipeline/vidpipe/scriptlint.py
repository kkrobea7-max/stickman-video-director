"""Retention lint for ``script.md``: the craft checks a viewer feels in the first 2 seconds.

The finance compliance check (``compliance.py``) protects the channel. This one
protects watch time. It never blocks approval; it gives the owner a quick read
on each script and orders the review digest.

Rules are adapted from two open source pipelines:

* reels-af (Agent-Field/reels-af, Apache-2.0): the delayed-reveal structure
  (tease, common belief, reveal, payoff), the loop-back rule (the payoff echoes a
  word from the tease so the video loops), and its list of auto-fail openers.
* Verticals v3 (rushindrasinha/youtube-shorts-pipeline, MIT): the finance niche
  profile's "lead with a number, no greeting" rule and its forbidden phrases.

``script.md`` layout the producer routine writes::

    ## Narration
    <the spoken words, one or more paragraphs>

    ## Scenes
    1. ...

    ## Sources
    - ...

Without a ``## Narration`` heading, every line that is not a heading, list item,
table row or ``Label:`` line is treated as narration.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CLICHE_OPENERS = [
    "did you know", "hey guys", "hi guys", "what's up", "whats up", "welcome back", "in this video",
    "in today's video", "today we", "today i'm going to", "you won't believe", "let me tell you",
    "so basically", "have you ever wondered",
]
FILLER_PHRASES = ["like and subscribe", "smash that", "hit the bell", "thanks for watching", "link in bio"]
STOPWORDS = set("""
a an and are as at be been but by can could did do does for from had has have how i if in into is it its
just like make makes more most my no not of on or our out so than that the their them then there these they
this to too up us was we were what when where which who why will with would you your you're it's that's
here's dont don't cant can't wont won't about over under after before again only every each much many
""".split())

NUMBER = re.compile(r"\$\s?\d|\d+(?:[.,]\d+)?\s?(?:%|percent|k\b|x\b|years?|months?|days?|dollars?)|\b\d{2,}\b")


@dataclass
class Note:
    rule: str
    text: str
    weight: int  # points taken off the 100-point score


def narration(script_text: str) -> str:
    m = re.search(r"^#{1,6}\s*narration\b[^\n]*\n(.*?)(?=^#{1,6}\s|\Z)", script_text, re.I | re.S | re.M)
    if m:
        body = m.group(1)
    else:
        keep = []
        for line in script_text.splitlines():
            s = line.strip()
            if not s or s.startswith(("#", "-", "*", "|", ">")) or re.match(r"^\d+[.)]\s", s) \
                    or re.match(r"^[A-Za-z][\w ]{0,20}:\s", s):
                continue
            keep.append(s)
        body = "\n".join(keep)
    # drop TTS delivery tags like [curious] and stage directions in (parentheses)
    body = re.sub(r"\[[^\]]{1,30}\]|\([^)]{0,60}\)", " ", body)
    return re.sub(r"\s+", " ", body).strip()


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[\"'A-Z0-9$])", text)
    return [p.strip() for p in parts if p.strip()]


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9$%'][A-Za-z0-9$%'.,-]*", text)


def _content_words(text: str) -> set[str]:
    out = set()
    for w in words(text.lower()):
        w = w.strip(".,'-")
        if len(w) >= 4 and w not in STOPWORDS and not w.isdigit():
            out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)  # crude plural fold
    return out


def lint(script_text: str, settings: dict | None = None) -> dict:
    """Return ``{"score", "words", "seconds", "hook", "notes"}`` for a script."""
    st = {"min_words": 70, "max_words": 120, "max_hook_words": 15, "words_per_minute": 160, **(settings or {})}
    text = narration(script_text)
    sents = sentences(text)
    n_words = len(words(text))
    seconds = round(n_words / st["words_per_minute"] * 60)
    hook = sents[0] if sents else ""
    notes: list[Note] = []

    if not text:
        return {"score": 0, "words": 0, "seconds": 0, "hook": "",
                "notes": [Note("no-narration", "no narration found (add a '## Narration' section)", 100)]}

    if n_words < st["min_words"]:
        notes.append(Note("too-short", f"{n_words} words (~{seconds}s); aim for {st['min_words']}-{st['max_words']}", 10))
    elif n_words > st["max_words"]:
        notes.append(Note("too-long", f"{n_words} words (~{seconds}s); aim for {st['min_words']}-{st['max_words']}", 15))

    hook_words = len(words(hook))
    if hook_words > st["max_hook_words"]:
        notes.append(Note("slow-hook", f"hook is {hook_words} words; keep it under {st['max_hook_words']} so it lands in ~2s", 20))
    low_hook = hook.lower()
    for opener in CLICHE_OPENERS:
        if low_hook.startswith(opener) or f" {opener}" in f" {low_hook[:40]}":
            notes.append(Note("cliche-opener", f"hook starts with a scroll-past opener: '{opener}'", 20))
            break

    low = text.lower()
    for phrase in FILLER_PHRASES:
        if phrase in low:
            notes.append(Note("filler", f"cut '{phrase}'", 5))

    if not NUMBER.search(text):
        notes.append(Note("no-number", "no concrete number; show one worked example (e.g. '$200 a month at 7%')", 15))

    if len(sents) >= 3:
        tail = " ".join(sents[-2:])
        if not (_content_words(hook) & _content_words(tail)):
            notes.append(Note("no-loop-back", "the last lines never echo a word from the hook, so the video won't loop", 10))
        if not sents[-1].endswith("?"):
            notes.append(Note("no-comment-question", "end on a question viewers can answer in the comments", 5))

    long_ones = [s for s in sents if len(words(s)) > 25]
    if long_ones:
        notes.append(Note("long-sentence", f"{len(long_ones)} sentence(s) over 25 words; split them for the voice", 5))

    score = max(0, 100 - sum(n.weight for n in notes))
    return {"score": score, "words": n_words, "seconds": seconds, "hook": hook, "notes": notes}


def format_result(result: dict) -> str:
    head = f"retention lint: {result['score']}/100, {result['words']} words (~{result['seconds']}s)"
    return "\n".join([head] + [f"  {n.rule:20} {n.text}" for n in result["notes"]])
