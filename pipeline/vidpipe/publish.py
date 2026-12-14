"""Post every ``checked`` job to each enabled platform, within daily caps.

Run it on a schedule (cron, Task Scheduler, or a Claude Code scheduled task) at
the times you want videos to go live. Each platform is tracked separately in
``job.json`` so a failure on one never re-posts to another.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import buffer, instagram, site, youtube
from .config import MissingSecret
from .jobs import Queue

UPLOADERS = {
    "youtube": lambda cfg, job, video: youtube.upload(cfg, job, video),
    "instagram": lambda cfg, job, video: instagram.upload(cfg, job, video),
    "tiktok": lambda cfg, job, video: buffer.post_tiktok(cfg, job, video),
}


def posted_today(queue: Queue, platform: str, now: datetime) -> int:
    day = now.strftime("%Y-%m-%d")
    return sum(1 for j in queue.all() if j.data.get("posts", {}).get(platform, {}).get("at", "").startswith(day))


def run(cfg, queue: Queue, *, dry_run: bool = False, only: list[str] | None = None,
        job_id: str | None = None, now: datetime | None = None, uploaders=None,
        max_jobs: int | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    uploaders = uploaders or UPLOADERS
    platforms = [p for p, pc in cfg["platforms"].items() if pc.get("enabled") and (not only or p in only)]
    jobs = [queue.get(job_id)] if job_id else queue.all("checked")
    log: list[dict] = []
    budget = {p: max(int(cfg.platform(p).get("daily_cap", 1)) - posted_today(queue, p, now), 0) for p in platforms}
    started = 0
    for job in jobs:
        if max_jobs is not None and started >= max_jobs:
            break
        if job.status != "checked":
            log.append({"job": job.id, "skipped": f"status is {job.status}, needs checked"})
            continue
        video = job.video_path()
        if not video or not video.exists():
            log.append({"job": job.id, "error": "no rendered video attached"})
            continue
        if not all(job.posted_to(p) for p in platforms):
            blocked = site.gate(cfg, job)
            if blocked:
                log.append({"job": job.id, "error": blocked})
                continue
        started += 1
        for platform in platforms:
            if job.posted_to(platform):
                continue
            if budget[platform] <= 0:
                log.append({"job": job.id, "platform": platform, "skipped": "daily cap reached"})
                continue
            if dry_run:
                log.append({"job": job.id, "platform": platform, "dry_run": True})
                budget[platform] -= 1
                continue
            try:
                result = uploaders[platform](cfg, job, video)
            except MissingSecret as err:
                log.append({"job": job.id, "platform": platform, "error": str(err)})
                continue
            except Exception as err:  # keep going with the other platforms
                job.data.setdefault("post_errors", []).append({"platform": platform, "error": str(err)[:500]})
                job.save()
                log.append({"job": job.id, "platform": platform, "error": str(err)[:300]})
                continue
            job.record_post(platform, result)
            budget[platform] -= 1
            log.append({"job": job.id, "platform": platform, **result})
        if not dry_run and all(job.posted_to(p) for p in platforms):
            job.set_status("published")
    return log
