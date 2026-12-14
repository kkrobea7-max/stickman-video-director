"""Freshness gate: does a new video look like a copy of a recent one?

Scores two videos 0..1 on colour (HSV histogram intersection), layout (where the detail sits
on screen) and rhythm (cut count, median shot length, share of time in motion), and averages
them into ``look``. Audio is not scored: the narrator's voice is shared on purpose and
dominates any spectrum measure; music and sound effects vary with the template.

Calibration (2026-12-14): three samples made from one whiteboard template scored 0.66 to 0.75
against each other; three samples in different templates scored 0.19 to 0.34. The default
gate, 0.5, sits between.

Needs ffmpeg and numpy. numpy is imported lazily so the rest of vidpipe stays stdlib-only.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

W, H, FPS = 54, 96, 4


class Unavailable(RuntimeError):
    pass


def _np():
    try:
        import numpy as np
        return np
    except ImportError as err:
        raise Unavailable("the freshness check needs numpy (pip install numpy)") from err


def _frames(path):
    np = _np()
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale={W}:{H}:flags=area",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    except FileNotFoundError as err:
        raise Unavailable("the freshness check needs ffmpeg") from err
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32) / 255


def fingerprint(path) -> dict:
    np = _np()
    F = _frames(path)
    mx, mn = F.max(-1), F.min(-1)
    d = mx - mn + 1e-6
    r, g, b = F[..., 0], F[..., 1], F[..., 2]
    h = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6
    s = np.where(mx > 0, d / (mx + 1e-6), 0)
    sat = s > 0.25
    hb = np.minimum((h * 12).astype(int), 11)
    vb = np.minimum((mx * 6).astype(int), 5)
    col = np.concatenate([np.bincount(hb[sat], minlength=12), np.bincount(vb[~sat], minlength=6)]).astype(float)
    col /= max(col.sum(), 1)
    gray = F.mean(-1)
    gx = np.abs(np.diff(gray, axis=2))[:, :-1, :]
    gy = np.abs(np.diff(gray, axis=1))[:, :, :-1]
    lay = (gx + gy).mean(0)
    lay /= max(lay.sum(), 1e-9)
    dpx = np.abs(np.diff(F, axis=0)).max(-1)
    changed = (dpx > 0.15).mean((1, 2))
    big = np.where(changed > 0.04)[0]
    if len(big):
        big = big[np.concatenate([[True], np.diff(big) > 1])]
    shots = np.diff(np.concatenate([[0], big / FPS, [len(F) / FPS]]))
    return {"file": Path(path).name, "colour": col.tolist(), "layout": lay.ravel().tolist(), "cuts": int(len(big)),
            "median_shot_s": float(np.median(shots)), "motion": float(np.mean(dpx.mean((1, 2)) > 0.004)),
            "luma": float(mx.mean())}


def similarity(p: dict, q: dict) -> dict:
    import math
    colour = sum(min(a, b) for a, b in zip(p["colour"], q["colour"]))
    a, b = p["layout"], q["layout"]
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = math.sqrt(sum((x - ma) ** 2 for x in a)); vb = math.sqrt(sum((y - mb) ** 2 for y in b))
    layout = max(0.0, cov / (va * vb)) if va and vb else 0.0
    r1 = (math.log1p(p["cuts"]), math.log(p["median_shot_s"] + .5), p["motion"] * 3)
    r2 = (math.log1p(q["cuts"]), math.log(q["median_shot_s"] + .5), q["motion"] * 3)
    rhythm = math.exp(-math.dist(r1, r2))
    look = (colour + layout + rhythm) / 3
    return {"colour": round(colour, 3), "layout": round(layout, 3), "rhythm": round(rhythm, 3), "look": round(look, 3)}


def recent_videos(queue, n: int, exclude_id: str | None = None) -> list:
    """Videos of the last ``n`` rendered/checked/published jobs, newest first."""
    jobs = [j for j in queue.all() if j.id != exclude_id and j.status in ("rendered", "checked", "published")]
    jobs.sort(key=lambda j: (j.data.get("history") or [{}])[-1].get("at", j.data.get("created_at", "")), reverse=True)
    out = []
    for j in jobs:
        v = j.video_path()
        if v and Path(v).exists():
            out.append((j, Path(v)))
        if len(out) >= n:
            break
    return out


def check(video, others, gate: float = 0.5) -> tuple[bool, list[tuple[str, dict]]]:
    """Compare ``video`` with each of ``others`` [(label, path)]. Passes when every look < gate."""
    fp = fingerprint(video)
    rows = [(label, similarity(fp, fingerprint(path))) for label, path in others]
    return all(s["look"] < gate for _, s in rows), rows
