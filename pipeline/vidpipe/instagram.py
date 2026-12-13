"""Instagram Reels via the Instagram Graph API, uploading the local file directly.

Flow (Meta "content publishing" docs): create a REELS container with
``upload_type=resumable`` -> POST the bytes to rupload.facebook.com -> poll
``status_code`` until FINISHED -> ``media_publish``. Limit: 25 posts per rolling
24 hours per account. Needs ``IG_USER_ID`` and ``IG_ACCESS_TOKEN`` (a
Professional account connected through Facebook Login for Business).
"""

from __future__ import annotations

import time
from pathlib import Path

from . import http as h
from . import captions

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com/ig-api-upload"


def upload(cfg, job, video: Path, *, poll_seconds: float = 30, max_polls: int = 20, sleep=time.sleep) -> dict:
    s = cfg.require("IG_USER_ID", "IG_ACCESS_TOKEN")
    pcfg = cfg.platform("instagram")
    ver = pcfg.get("api_version", "v25.0")
    token, user = s["IG_ACCESS_TOKEN"], s["IG_USER_ID"]
    container = h.request("POST", f"{GRAPH}/{ver}/{user}/media", form={
        "media_type": "REELS", "upload_type": "resumable",
        "caption": captions.social(job, cfg, "instagram"),
        "share_to_feed": "true" if pcfg.get("share_to_feed", True) else "false",
        "access_token": token,
    }).json()
    cid = container["id"]
    data = video.read_bytes()
    h.request("POST", f"{RUPLOAD}/{ver}/{cid}", data=data, timeout=900, headers={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data)),
    })
    status = "IN_PROGRESS"
    for _ in range(max_polls):
        status = h.request("GET", f"{GRAPH}/{ver}/{cid}", params={
            "fields": "status_code", "access_token": token,
        }).json().get("status_code", "IN_PROGRESS")
        if status in ("FINISHED", "ERROR", "EXPIRED"):
            break
        sleep(poll_seconds)
    if status != "FINISHED":
        raise RuntimeError(f"Instagram container {cid} ended in status {status}")
    pub = h.request("POST", f"{GRAPH}/{ver}/{user}/media_publish", form={
        "creation_id": cid, "access_token": token,
    }).json()
    media_id = pub["id"]
    link = h.request("GET", f"{GRAPH}/{ver}/{media_id}", params={
        "fields": "permalink", "access_token": token,
    }, ok=None).json().get("permalink")
    return {"id": media_id, "url": link}


def stats(cfg, media_ids: list[str]) -> dict:
    """Return {media_id: {views, likes, comments, shares, saved}}; missing metrics count as 0."""
    s = cfg.require("IG_ACCESS_TOKEN")
    ver = cfg.platform("instagram").get("api_version", "v25.0")
    out = {}
    for mid in media_ids:
        resp = h.request("GET", f"{GRAPH}/{ver}/{mid}/insights", params={
            "metric": "views,likes,comments,shares,saved", "access_token": s["IG_ACCESS_TOKEN"],
        }, ok=None)
        values = {"views": 0, "likes": 0, "comments": 0, "shares": 0, "saved": 0}
        if resp.status == 200:
            for item in resp.json().get("data", []):
                vals = item.get("values") or [{}]
                values[item.get("name")] = int(vals[0].get("value", 0) or 0)
        out[mid] = values
    return out
