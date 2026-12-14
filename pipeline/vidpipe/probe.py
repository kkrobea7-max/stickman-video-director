"""Technical checks on a rendered MP4 with ffprobe: vertical 9:16, length, audio."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

MIN_SECONDS, MAX_SECONDS = 5, 180  # YouTube Shorts allow up to 3 minutes; Reels and TikTok accept this range too.


def probe(video: Path) -> dict:
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe not found; install ffmpeg")
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
         "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    return {
        "width": int(v.get("width", 0)),
        "height": int(v.get("height", 0)),
        "seconds": float(data.get("format", {}).get("duration", 0) or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }


def problems(info: dict) -> list[str]:
    out = []
    w, h = info["width"], info["height"]
    if not w or not h:
        out.append("no video stream")
    elif abs(w / h - 9 / 16) > 0.02:
        out.append(f"not 9:16 ({w}x{h})")
    elif h < 1280:
        out.append(f"low resolution ({w}x{h}); render 1080x1920")
    if not MIN_SECONDS <= info["seconds"] <= MAX_SECONDS:
        out.append(f"length {info['seconds']:.1f}s outside {MIN_SECONDS}-{MAX_SECONDS}s")
    if not info["has_audio"]:
        out.append("no audio track")
    return out
