"""TikTok through Buffer's public API (the Free plan includes 1 API key).

Buffer is an approved TikTok partner, so posts go out publicly, which TikTok's
own API does not allow for unaudited apps. Flow: upload the MP4 to Buffer's
upload service (tus, single request up to 100 MB) -> wait until the asset is
ready -> ``createPost`` on the TikTok channel.

Needs ``BUFFER_API_KEY`` (scopes: posts:write, assets:write, assets:read),
``BUFFER_ORG_ID`` and ``BUFFER_TIKTOK_CHANNEL_ID``; run
``python3 -m vidpipe buffer-channels`` to look up the two IDs.
"""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from . import http as h
from . import captions

GRAPHQL = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
MAX_SINGLE_UPLOAD = 100 * 1024 * 1024


def _gql(key: str, query: str, variables: dict | None = None) -> dict:
    resp = h.request("POST", GRAPHQL, json_body={"query": query, "variables": variables or {}},
                     headers={"Authorization": f"Bearer {key}"}).json()
    if resp.get("errors"):
        raise RuntimeError("Buffer API error: " + json.dumps(resp["errors"])[:500])
    return resp.get("data", {})


def channels(cfg) -> list[dict]:
    key = cfg.require("BUFFER_API_KEY")["BUFFER_API_KEY"]
    orgs = _gql(key, "query { account { organizations { id name } } }")["account"]["organizations"]
    out = []
    for org in orgs:
        data = _gql(key, "query($org: OrganizationId!) { channels(input: {organizationId: $org}) "
                         "{ id name displayName service isQueuePaused } }", {"org": org["id"]})
        for ch in data.get("channels", []):
            out.append({"organization_id": org["id"], "organization": org.get("name"), **ch})
    return out


def _meta(**pairs) -> str:
    return ",".join(f"{k} {base64.b64encode(str(v).encode()).decode()}" for k, v in pairs.items())


def upload_asset(key: str, org_id: str, video: Path, *, sleep=time.sleep, max_wait: float = 600) -> str:
    data = video.read_bytes()
    if len(data) > MAX_SINGLE_UPLOAD:
        raise RuntimeError("video is over 100 MB; shorten or re-encode it before posting through Buffer")
    asset = h.request("POST", UPLOADS, data=data, timeout=900, headers={
        "Authorization": f"Bearer {key}",
        "Tus-Resumable": "1.0.0",
        "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(data)),
        "Upload-Metadata": _meta(filename=video.name, organizationId=org_id),
    }).json()
    asset_id = asset.get("id") or asset.get("asset", {}).get("id")
    status = str(asset.get("status") or asset.get("asset", {}).get("status") or "ready").lower()
    wait, waited = 5.0, 0.0
    while status == "processing" and waited < max_wait:
        sleep(wait)
        waited += wait
        conn = _gql(key, "query($org: OrganizationId!, $ids: [AssetId!]!) { assets(input: {organizationId: $org, ids: $ids}) "
                         "{ edges { node { id status } } } }", {"org": org_id, "ids": [asset_id]}).get("assets") or {}
        nodes = [e.get("node", {}) for e in conn.get("edges", [])] or [{}]
        status = str(nodes[0].get("status", status)).lower()
        wait = min(wait * 2, 60)
    if status not in ("ready", "processed", "complete", "completed"):
        raise RuntimeError(f"Buffer asset {asset_id} not ready (status {status})")
    return asset_id


CREATE_POST = """
mutation($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id dueAt } }
    ... on MutationError { message }
  }
}
"""


def post_tiktok(cfg, job, video: Path, *, sleep=time.sleep) -> dict:
    s = cfg.require("BUFFER_API_KEY", "BUFFER_ORG_ID", "BUFFER_TIKTOK_CHANNEL_ID")
    pcfg = cfg.platform("tiktok")
    asset_id = upload_asset(s["BUFFER_API_KEY"], s["BUFFER_ORG_ID"], video, sleep=sleep)
    inp = {
        "channelId": s["BUFFER_TIKTOK_CHANNEL_ID"],
        "text": captions.social(job, cfg, "tiktok"),
        "schedulingType": "automatic",
        "mode": pcfg.get("buffer_mode", "addToQueue"),
        "assets": [{"video": {"id": asset_id, "metadata": {"thumbnailOffset": int(pcfg.get("thumbnail_offset_ms", 1000))}}}],
    }
    due = job.data.get("publish", {}).get("publish_at")
    if due:
        inp["mode"] = "customScheduled"
        inp["dueAt"] = due
    result = _gql(s["BUFFER_API_KEY"], CREATE_POST, {"input": inp})["createPost"]
    if "post" not in result:
        raise RuntimeError("Buffer refused the post: " + result.get("message", "unknown error"))
    return {"id": result["post"]["id"], "due_at": result["post"].get("dueAt"), "via": "buffer"}
