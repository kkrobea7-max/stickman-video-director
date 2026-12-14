"""The calculator site: one page per video, with that video's numbers filled in.

At 3 videos a day nobody can find "the calculator from that video" in a generic
tool, so every video that uses maths gets its own page at ``/<code>/`` and says
the code on its last frame ("calculator in bio, code 214"). ``vidpipe site add``
writes the page's record into ``site/videos/<code>.json``; Cloudflare Pages
rebuilds the site when that file is pushed (``vidpipe site push``).

``publish`` refuses to post a video until its page exists (and, once
``site.base_url`` is set, until the live page answers), so a viewer never lands
on a missing page. Videos with no maths are marked with ``vidpipe site skip``.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import calc, http

CALC_KEYS = {
    "grow": ("monthly", "rate", "years", "lump", "inflation"),
    "payoff": ("amount", "rate", "payment", "extra"),
    "loan": ("amount", "rate", "years"),
    "inflation": ("amount", "rate", "years"),
    "double": ("rate", "amount"),
}


def root(cfg) -> Path:
    given = (cfg.get("site") or {}).get("root")
    if given:
        p = Path(given)
        return p if p.is_absolute() else cfg.base_dir / p
    return Path(__file__).resolve().parents[2] / "site"


def _site_cfg(cfg) -> dict:
    return json.loads((root(cfg) / "site.json").read_text(encoding="utf-8"))


def records(cfg) -> list[dict]:
    folder = root(cfg) / "videos"
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))] if folder.exists() else []


def next_code(cfg) -> str:
    used = [int(r["code"]) for r in records(cfg) if str(r.get("code", "")).isdigit()]
    return str(max(used + [int(_site_cfg(cfg).get("first_code", 101)) - 1]) + 1)


def sources_from_job(job) -> list[str]:
    """The script's ``## Sources`` bullets, else the lines ``vidpipe calc --job`` recorded."""
    out = []
    script = job.path("script.md")
    if script.exists():
        m = re.search(r"^##\s*Sources\s*$(.*?)(?=^##\s|\Z)", script.read_text(encoding="utf-8"), re.M | re.S)
        if m:
            out = [l.strip()[2:].strip() for l in m.group(1).splitlines() if l.strip().startswith(("- ", "* "))]
    if not out and job.path("math.md").exists():
        out = [l[2:].strip() for l in job.path("math.md").read_text(encoding="utf-8").splitlines() if l.startswith("- ")]
    return [_plain(s) for s in out]


def _plain(source: str) -> str:
    """Viewers read these: turn ``vidpipe calc payoff --amount 5000 ...: result`` into plain words."""
    source = source.replace("`", "").strip()
    m = re.match(r"^vidpipe calc (\w+)((?:\s+--\w+(?:\s+[\d.,]+)?)*)\s*:\s*(.*)$", source)
    if not m:
        return source
    flags = re.findall(r"--(\w+)(?:\s+([\d.,]+))?", m.group(2))
    detail = ", ".join(f"{k} {v}".strip() for k, v in flags)
    return f"Our {m.group(1)} calculation ({detail}): {m.group(3)}" if detail else f"Our {m.group(1)} calculation: {m.group(3)}"


def check_line(kind: str, inputs: dict) -> str:
    """The pipeline's own answer for these inputs, so the owner sees the page will match the video."""
    g = inputs.get
    if kind == "grow":
        return calc.future_value(g("monthly", 0), g("rate", 0), g("years", 0), g("lump", 0))["line"]
    if kind == "payoff":
        return calc.payoff(g("amount", 0), g("rate", 0), g("payment", 0))["line"]
    if kind == "loan":
        return calc.loan_payment(g("amount", 0), g("rate", 0), g("years", 0))["line"]
    if kind == "inflation":
        return calc.real_value(g("amount", 0), g("rate", 0), g("years", 0))["line"]
    return calc.rule_of_72(g("rate", 0))["line"]


def add(cfg, job, kind: str, inputs: dict, *, series: str | None = None, code: str | None = None) -> dict:
    if kind not in CALC_KEYS:
        raise ValueError(f"unknown calculator {kind!r}")
    bad = set(inputs) - set(CALC_KEYS[kind])
    if bad:
        raise ValueError(f"{kind} takes {', '.join(CALC_KEYS[kind])}; not {', '.join(sorted(bad))}")
    scfg = _site_cfg(cfg)
    if series and series not in scfg["series"]:
        raise ValueError(f"unknown series {series!r}; pick one of {', '.join(scfg['series'])}")
    existing = (job.data.get("site") or {}).get("code")
    code = str(code or existing or next_code(cfg))
    if not existing and any(str(r.get("code")) == code for r in records(cfg)):
        raise ValueError(f"code {code} is already used")
    pub = job.data.get("publish", {})
    rec = {
        "code": code,
        "title": (pub.get("title") or job.data.get("topic", "")).strip(),
        "hook": (pub.get("hook") or "").strip(),
        "series": series or (job.data.get("site") or {}).get("series") or "",
        "calc": kind,
        "inputs": inputs,
        "sources": sources_from_job(job),
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "job": job.id,
        "links": {},
    }
    if not rec["series"]:
        del rec["series"]
    folder = root(cfg) / "videos"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{code}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    job.data["site"] = {"code": code, **({"series": rec["series"]} if rec.get("series") else {})}
    job.save()
    return rec


def skip(job, reason: str = "") -> None:
    job.data["site"] = {"none": True, **({"reason": reason} if reason else {})}
    job.save()


def page_url(cfg, code: str) -> str | None:
    base = ((cfg.get("site") or {}).get("base_url") or "").rstrip("/")
    return f"{base}/{code}/" if base else None


def gate(cfg, job) -> str | None:
    """Why this job may not post yet, or None if its calculator page is ready."""
    scfg = cfg.get("site") or {}
    if not scfg.get("require_page", True):
        return None
    info = job.data.get("site") or {}
    if info.get("none"):
        return None
    code = info.get("code")
    if not code:
        return "no calculator page: run `vidpipe site add` (or `vidpipe site skip` if the video has no maths)"
    if not (root(cfg) / "videos" / f"{code}.json").exists():
        return f"calculator page {code} has no record in site/videos"
    url = page_url(cfg, code)
    if url and scfg.get("check_live", True):
        try:
            resp = http.request("GET", url, ok=None, timeout=20)
        except Exception as err:  # network down: don't post a video whose link may be dead
            return f"could not reach {url}: {err}"
        if resp.status != 200:
            return f"calculator page {url} is not live yet (HTTP {resp.status}); push the site and wait for the build"
    return None


def push(cfg, message: str | None = None) -> str:
    """Commit and push new page records so Cloudflare Pages rebuilds the site."""
    r = root(cfg)
    run = lambda *a: subprocess.run(["git", *a], cwd=r, check=True, capture_output=True, text=True).stdout
    run("add", "videos")
    if not run("status", "--porcelain", "videos").strip():
        return "nothing new to push"
    run("commit", "-m", message or "Add calculator pages for new videos")
    run("push")
    return "pushed; Cloudflare Pages rebuilds in about a minute"
