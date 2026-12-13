"""Find what is working right now in the niche and turn it into ``idea`` jobs.

With ``YOUTUBE_API_KEY`` set, it searches recent Shorts for each keyword, pulls
their stats and ranks them by view velocity (views per hour since upload, with a
small engagement bonus). Without a key, or when results are thin, it falls back
to the evergreen topics in ``finance_seeds.json``.

Quota: each keyword costs one ``search.list`` call (its own 100-calls-a-day
bucket) plus one ``videos.list`` call (1 unit of the 10,000 daily units).
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import http
from .jobs import Queue, slugify

API = "https://www.googleapis.com/youtube/v3"
SEEDS_FILE = Path(__file__).resolve().parent.parent / "finance_seeds.json"

_DURATION = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def parse_duration(iso: str) -> int:
    m = _DURATION.fullmatch(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def score(views: int, likes: int, comments: int, published: datetime, now: datetime) -> float:
    hours = max((now - published).total_seconds() / 3600, 1.0)
    velocity = views / hours ** 0.8
    engagement = (likes + 3 * comments) / views if views else 0.0
    return round(velocity * (1 + min(engagement, 0.2) * 5), 2)


def search_shorts(api_key: str, keyword: str, cfg_ideas: dict, region: str, language: str,
                  now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    after = (now - timedelta(days=cfg_ideas["lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = http.request("GET", f"{API}/search", params={
        "key": api_key, "part": "snippet", "type": "video", "q": f"{keyword} #shorts",
        "videoDuration": "short", "order": "viewCount", "publishedAfter": after,
        "maxResults": cfg_ideas["max_results_per_keyword"], "regionCode": region,
        "relevanceLanguage": language,
    }).json()
    ids = [it["id"]["videoId"] for it in found.get("items", []) if it.get("id", {}).get("videoId")]
    if not ids:
        return []
    details = http.request("GET", f"{API}/videos", params={
        "key": api_key, "part": "snippet,statistics,contentDetails", "id": ",".join(ids),
    }).json()
    out = []
    for v in details.get("items", []):
        seconds = parse_duration(v.get("contentDetails", {}).get("duration", ""))
        if not seconds or seconds > cfg_ideas["max_duration_seconds"]:
            continue
        st = v.get("statistics", {})
        views, likes, comments = (int(st.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
        published = parse_time(v["snippet"]["publishedAt"])
        out.append({
            "video_id": v["id"],
            "url": f"https://www.youtube.com/shorts/{v['id']}",
            "title": v["snippet"]["title"],
            "channel": v["snippet"].get("channelTitle", ""),
            "published_at": v["snippet"]["publishedAt"],
            "seconds": seconds,
            "views": views,
            "likes": likes,
            "comments": comments,
            "keyword": keyword,
            "score": score(views, likes, comments, published, now),
        })
    return out


def load_seeds(path: Path = SEEDS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def find_ideas(cfg, queue: Queue, *, limit: int | None = None, use_api: bool = True,
               now: datetime | None = None) -> dict:
    """Create up to ``limit`` new idea jobs. Returns a summary with the ranked list."""
    ideas_cfg = cfg["ideas"]
    limit = limit or ideas_cfg["new_jobs_per_run"]
    api_key = cfg.secret("YOUTUBE_API_KEY") if use_api else None
    ranked: list[dict] = []
    errors: list[str] = []
    if api_key:
        seen = set()
        for kw in ideas_cfg["keywords"]:
            try:
                for item in search_shorts(api_key, kw, ideas_cfg, cfg["region"], cfg["language"], now):
                    if item["video_id"] not in seen:
                        seen.add(item["video_id"])
                        ranked.append(item)
            except http.HttpError as err:
                errors.append(f"{kw}: {err}")
        ranked.sort(key=lambda x: x["score"], reverse=True)

    known_refs = queue.known_reference_ids()
    known_topics = queue.known_topics()
    created = []
    for item in ranked:
        if len(created) >= limit:
            break
        if item["video_id"] in known_refs:
            continue
        job = queue.create(item["title"], source="youtube-trending", references=[item],
                           niche=cfg["niche"], style=cfg["style"])
        known_refs.add(item["video_id"])
        created.append(job)

    if len(created) < limit:
        seeds = load_seeds()
        for topic in seeds["topics"]:
            if len(created) >= limit:
                break
            if slugify(topic) in known_topics:
                continue
            job = queue.create(topic, source="seed", references=[], niche=cfg["niche"], style=cfg["style"],
                               hook_patterns=seeds.get("hook_patterns", []))
            known_topics.add(slugify(topic))
            created.append(job)

    return {"created": [j.id for j in created], "ranked": ranked, "errors": errors, "used_api": bool(api_key)}


def write_report(result: dict, workdir: Path, now: datetime | None = None) -> Path:
    now = now or datetime.now(timezone.utc)
    folder = Path(workdir) / "ideas"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y-%m-%d}.md"
    lines = [f"# Ideas {now:%Y-%m-%d}", ""]
    if result["ranked"]:
        lines += ["| Score | Views | Secs | Title | Channel |", "| --- | --- | --- | --- | --- |"]
        for it in result["ranked"][:25]:
            title = it["title"].replace("|", "/")
            lines.append(f"| {it['score']:.0f} | {it['views']:,} | {it['seconds']} | [{title}]({it['url']}) | {it['channel']} |")
    else:
        lines.append("No YouTube results (no API key, or nothing matched). Used evergreen seed topics.")
    lines += ["", "New jobs: " + (", ".join(result["created"]) or "none")]
    if result["errors"]:
        lines += ["", "Errors:"] + [f"- {e}" for e in result["errors"]]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
