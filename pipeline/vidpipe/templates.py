"""Video looks (templates) and the rotation that keeps the channel from feeling templated.

``templates/catalog.json`` lists the looks. ``pick`` chooses one for a job:

1. Never one of the looks used by the last ``templates.avoid_recent`` jobs (default 2).
2. Of the rest, the look whose ``fits`` words best match the job's topic, title and narration.
3. Ties go to the look used least recently (never used first), then catalog order.

The choice is stored on the job as ``job.json`` ``template`` so the render step and the
next pick can see it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .jobs import now_iso
from . import scriptlint

ROOT = Path(__file__).resolve().parents[1] / "templates"
CATALOG = ROOT / "catalog.json"
DEFAULTS = {"enabled": True, "avoid_recent": 2, "gate": 0.5, "include": [], "exclude": [], "catalog": None}


def settings(cfg) -> dict:
    return {**DEFAULTS, **(cfg.get("templates", {}) or {})}


def load(cfg=None) -> list[dict]:
    path = Path(settings(cfg)["catalog"]) if cfg is not None and settings(cfg)["catalog"] else CATALOG
    items = json.loads(path.read_text(encoding="utf-8"))["templates"]
    if cfg is not None:
        st = settings(cfg)
        if st["include"]:
            items = [t for t in items if t["id"] in st["include"]]
        items = [t for t in items if t["id"] not in (st["exclude"] or [])]
    return items


def _job_text(job) -> str:
    parts = [job.data.get("topic", ""), (job.data.get("publish") or {}).get("title", "")]
    script = job.path("script.md")
    if script.exists():
        parts.append(scriptlint.narration(script.read_text(encoding="utf-8")))
    return " ".join(p for p in parts if p).lower()


def fit_score(tpl: dict, text: str) -> int:
    words = set(re.findall(r"[a-z0-9/%]+", text.lower()))
    return sum(1 for w in tpl.get("fits", []) if w.lower() in words)


def history(queue, exclude_id: str | None = None) -> list[str]:
    """Template ids of earlier jobs, most recent first (rejected jobs don't count)."""
    used = [j for j in queue.all() if j.id != exclude_id and j.status != "rejected" and j.data.get("template")]
    used.sort(key=lambda j: (j.data["template"].get("seq", 0), j.data["template"].get("picked_at", "")), reverse=True)
    return [j.data["template"]["id"] for j in used]


def pick(cfg, queue, job, force: str | None = None) -> tuple[dict, str]:
    items = load(cfg)
    by_id = {t["id"]: t for t in items}
    if force:
        if force not in by_id:
            raise KeyError(f"unknown template {force!r}; choose from: {', '.join(by_id)}")
        chosen, reason = by_id[force], "set by hand"
    else:
        hist = history(queue, exclude_id=job.id)
        n = max(0, min(int(settings(cfg)["avoid_recent"]), len(items) - 1))
        blocked = set(hist[:n])
        pool = [t for t in items if t["id"] not in blocked] or items
        text = _job_text(job)

        def last_used(t):
            return hist.index(t["id"]) if t["id"] in hist else len(hist) + 1   # bigger = longer ago

        ranked = sorted(pool, key=lambda t: (-fit_score(t, text), -last_used(t), items.index(t)))
        chosen = ranked[0]
        score = fit_score(chosen, text)
        reason = (f"fits the story ({score} matching words)" if score else "least recently used")
        if blocked:
            reason += f"; skipped recent: {', '.join(hist[:n])}"
    seq = 1 + max([j.data["template"].get("seq", 0) for j in queue.all() if j.id != job.id and j.data.get("template")] or [0])
    job.data["template"] = {"id": chosen["id"], "seq": seq, "kind": chosen["kind"], "style": chosen.get("style"),
                            "example": chosen.get("example"), "picked_at": now_iso(), "reason": reason}
    job.save()
    return chosen, reason


def describe(tpl: dict) -> str:
    how = (f"scene from templates/{tpl['example']}" if tpl["kind"] == "kit"
           else f"stickman skill style {tpl.get('style')}")
    return f"{tpl['id']:<22} {tpl['name']:<36} {how}"
