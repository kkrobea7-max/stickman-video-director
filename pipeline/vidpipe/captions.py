"""Build per-platform titles and captions from a job's ``publish`` block.

The job's ``publish`` block (written by the producer routine) looks like::

    {"title": "...", "description": "...", "hashtags": ["#budget", ...]}
"""

from __future__ import annotations

LIMITS = {"youtube_title": 100, "youtube_description": 5000, "instagram": 2200, "tiktok": 2200}
MAX_IG_HASHTAGS = 30


def _hashtags(job, cfg) -> list[str]:
    tags = list(job.data.get("publish", {}).get("hashtags", [])) + list(cfg.get("hashtags", []))
    seen, out = set(), []
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        tag = tag if tag.startswith("#") else "#" + tag
        key = tag.lower()
        if key not in seen:
            seen.add(key)
            out.append(tag)
    return out


def _calc_line(job) -> str:
    code = (job.data.get("site") or {}).get("code")
    return f"Free calculator for this video: link in bio, code {code}." if code else ""


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def youtube(job, cfg) -> dict:
    pub = job.data.get("publish", {})
    title = pub["title"].strip()
    if "#shorts" not in title.lower() and len(title) + 8 <= LIMITS["youtube_title"]:
        title = f"{title} #Shorts"
    tags = _hashtags(job, cfg)
    desc = "\n\n".join(x for x in [pub.get("description", "").strip(), _calc_line(job), cfg.get("disclaimer", ""),
                                    " ".join(tags)] if x)
    return {
        "title": _clip(title, LIMITS["youtube_title"]),
        "description": _clip(desc, LIMITS["youtube_description"]),
        "tags": [t.lstrip("#") for t in tags][:15],
    }


def social(job, cfg, platform: str) -> str:
    pub = job.data.get("publish", {})
    tags = _hashtags(job, cfg)
    if platform == "instagram":
        tags = tags[:MAX_IG_HASHTAGS]
    body = pub.get("caption") or pub.get("description") or pub["title"]
    text = "\n\n".join(x for x in [body.strip(), _calc_line(job), cfg.get("disclaimer", ""), " ".join(tags)] if x)
    return _clip(text, LIMITS[platform])
