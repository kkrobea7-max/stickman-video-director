"""Weekly results review: pull stats for posted videos and rank them.

YouTube and Instagram stats come from their APIs. TikTok has no free stats API
for this setup, so TikTok numbers can be added by hand in ``tiktok_stats.csv``
(columns: job_id,views,likes,comments,shares).
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import instagram, youtube
from .config import MissingSecret
from .jobs import Queue, now_iso


def _tiktok_manual(workdir: Path) -> dict:
    path = Path(workdir) / "tiktok_stats.csv"
    out = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                out[row["job_id"]] = {k: int(row.get(k) or 0) for k in ("views", "likes", "comments", "shares")}
    return out


def collect(cfg, queue: Queue, *, days: int = 7, now: datetime | None = None, fetch=None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    fetch = fetch or {"youtube": youtube.stats, "instagram": instagram.stats}
    jobs = [j for j in queue.all() if j.data.get("posts")]
    recent = [j for j in jobs if any(p.get("at", "") >= since for p in j.data["posts"].values())]
    errors = []
    by_platform: dict = {}
    for platform in ("youtube", "instagram"):
        ids = [j.data["posts"][platform]["id"] for j in recent if j.posted_to(platform)]
        if not ids:
            continue
        try:
            by_platform[platform] = fetch[platform](cfg, ids)
        except MissingSecret as err:
            errors.append(f"{platform}: {err}")
        except Exception as err:  # report, don't crash the review
            errors.append(f"{platform}: {str(err)[:300]}")
    tiktok = _tiktok_manual(cfg.workdir)
    rows = []
    for job in recent:
        row = {"job": job.id, "title": job.data.get("publish", {}).get("title", job.data.get("topic", "")),
               "hook": job.data.get("publish", {}).get("hook", ""), "style": job.data.get("style", {}).get("stickman_style", ""),
               "source": job.data.get("source", ""), "total_views": 0}
        for platform in ("youtube", "instagram"):
            if job.posted_to(platform):
                st = by_platform.get(platform, {}).get(job.data["posts"][platform]["id"])
                if st:
                    row[platform] = st
                    row["total_views"] += st.get("views", 0)
        if job.id in tiktok:
            row["tiktok"] = tiktok[job.id]
            row["total_views"] += tiktok[job.id]["views"]
        job.data.setdefault("stats", []).append({"at": now_iso(), **{k: v for k, v in row.items() if k in ("youtube", "instagram", "tiktok")}})
        job.save()
        rows.append(row)
    rows.sort(key=lambda r: r["total_views"], reverse=True)
    return {"since": since, "rows": rows, "errors": errors}


def write(result: dict, workdir: Path, now: datetime | None = None) -> Path:
    now = now or datetime.now(timezone.utc)
    folder = Path(workdir) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"week-{now:%Y-%m-%d}.md"
    rows = result["rows"]
    lines = [f"# Weekly results to {now:%Y-%m-%d}", ""]
    if not rows:
        lines.append("No videos posted in this window.")
    else:
        lines += ["| Rank | Video | Total views | YouTube | Instagram | TikTok | Hook | Source |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for i, r in enumerate(rows, 1):
            cell = lambda p: f"{r[p]['views']:,}" if p in r else "-"  # noqa: E731
            title = r["title"].replace("|", "/")
            hook = (r["hook"] or "").replace("|", "/")
            lines.append(f"| {i} | {title} | {r['total_views']:,} | {cell('youtube')} | {cell('instagram')} | {cell('tiktok')} | {hook} | {r['source']} |")
        top = rows[: max(1, len(rows) // 4)]
        lines += ["", "## Repeat next week", ""] + [f"- {r['title']}" + (f" (hook: {r['hook']})" if r["hook"] else "") for r in top]
    if result["errors"]:
        lines += ["", "## Errors", ""] + [f"- {e}" for e in result["errors"]]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
