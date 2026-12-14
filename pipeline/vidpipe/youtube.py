"""YouTube: OAuth refresh, resumable Shorts upload, and stats.

Uploads use ``videos.insert`` (1 unit of the separate 100-uploads-a-day bucket).
Needs ``YT_CLIENT_ID``, ``YT_CLIENT_SECRET`` and ``YT_REFRESH_TOKEN``; run
``python3 -m vidpipe auth youtube`` once to get the refresh token.
"""

from __future__ import annotations

import http.server
import json
import secrets
import threading
import urllib.parse
import webbrowser
from pathlib import Path

from . import http as h
from . import captions

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
API = "https://www.googleapis.com/youtube/v3"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def access_token(cfg) -> str:
    s = cfg.require("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    resp = h.request("POST", TOKEN_URL, form={
        "client_id": s["YT_CLIENT_ID"], "client_secret": s["YT_CLIENT_SECRET"],
        "refresh_token": s["YT_REFRESH_TOKEN"], "grant_type": "refresh_token",
    }).json()
    return resp["access_token"]


def upload(cfg, job, video: Path, token: str | None = None) -> dict:
    token = token or access_token(cfg)
    pcfg = cfg.platform("youtube")
    meta = captions.youtube(job, cfg)
    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": str(pcfg.get("category_id", "27")),
            "defaultLanguage": cfg["language"],
        },
        "status": {
            "privacyStatus": pcfg.get("privacy", "public"),
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": bool(pcfg.get("contains_synthetic_media", False)
                                           or job.data.get("narration", {}).get("synthetic")),
        },
    }
    if job.data.get("publish", {}).get("publish_at"):
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = job.data["publish"]["publish_at"]
    size = video.stat().st_size
    start = h.request("POST", UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                      json_body=body, headers={
                          "Authorization": f"Bearer {token}",
                          "X-Upload-Content-Type": "video/mp4",
                          "X-Upload-Content-Length": str(size),
                      })
    location = start.header("Location")
    if not location:
        raise RuntimeError("YouTube did not return an upload URL")
    done = h.request("PUT", location, data=video.read_bytes(), timeout=900,
                     headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"}).json()
    vid = done["id"]
    return {"id": vid, "url": f"https://www.youtube.com/shorts/{vid}", "privacy": body["status"]["privacyStatus"]}


def stats(cfg, video_ids: list[str], token: str | None = None) -> dict:
    """Return {video_id: {views, likes, comments}}. Uses the API key if set, else OAuth."""
    out: dict = {}
    key = cfg.secret("YOUTUBE_API_KEY")
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i + 50]
        params = {"part": "statistics", "id": ",".join(chunk)}
        headers = {}
        if key:
            params["key"] = key
        else:
            headers["Authorization"] = f"Bearer {token or access_token(cfg)}"
        for item in h.request("GET", f"{API}/videos", params=params, headers=headers).json().get("items", []):
            st = item.get("statistics", {})
            out[item["id"]] = {
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
            }
    return out


def authorize(client_id: str, client_secret: str, port: int = 8765, open_browser: bool = True) -> str:
    """Installed-app OAuth on a loopback port. Returns a refresh token."""
    redirect = f"http://127.0.0.1:{port}/"
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "state": state,
    })
    result: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state and "code" in q:
                result["code"] = q["code"][0]
                msg = "YouTube connected. You can close this tab."
            else:
                result["error"] = q.get("error", ["state mismatch"])[0]
                msg = "Authorization failed: " + result["error"]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(msg.encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    print("Open this URL to connect your YouTube channel:\n" + url, flush=True)
    if open_browser:
        webbrowser.open(url)
    thread.join(timeout=600)
    server.server_close()
    if "code" not in result:
        raise RuntimeError("no authorization code received: " + result.get("error", "timeout"))
    token = h.request("POST", TOKEN_URL, form={
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    }).json()
    if "refresh_token" not in token:
        raise RuntimeError("Google returned no refresh token: " + json.dumps({k: v for k, v in token.items() if "token" not in k}))
    return token["refresh_token"]
