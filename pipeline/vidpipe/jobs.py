"""The job queue: one folder per video under ``<workdir>/queue/<job id>/``.

Each job folder holds ``job.json`` (state + metadata) and, as the job moves on,
``script.md``, the rendered ``final.mp4`` (or a path to it) and ``qa.md``.

Status flow::

    idea -> scripted -> approved -> rendered -> checked -> published
                 \\-> rejected
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("idea", "scripted", "approved", "rendered", "checked", "published", "rejected")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(text: str, limit: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].rstrip("-") or "video"


class Job:
    def __init__(self, folder: Path, data: dict):
        self.folder = folder
        self.data = data

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def status(self) -> str:
        return self.data["status"]

    def path(self, name: str) -> Path:
        return self.folder / name

    def save(self) -> None:
        self.data["updated_at"] = now_iso()
        tmp = self.folder / "job.json.tmp"
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.folder / "job.json")

    def set_status(self, status: str, note: str | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        self.data.setdefault("history", []).append(
            {"at": now_iso(), "from": self.data.get("status"), "to": status, **({"note": note} if note else {})}
        )
        self.data["status"] = status
        self.save()

    def video_path(self) -> Path | None:
        value = self.data.get("video")
        if not value:
            return None
        p = Path(value)
        return p if p.is_absolute() else (self.folder / p)

    def posted_to(self, platform: str) -> bool:
        return bool(self.data.get("posts", {}).get(platform, {}).get("id"))

    def record_post(self, platform: str, result: dict) -> None:
        self.data.setdefault("posts", {})[platform] = {"at": now_iso(), **result}
        self.save()


class Queue:
    def __init__(self, workdir: Path):
        self.root = Path(workdir) / "queue"
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, topic: str, **fields) -> Job:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        base = f"{stamp}-{slugify(topic)}"
        job_id, n = base, 2
        while (self.root / job_id).exists():
            job_id, n = f"{base}-{n}", n + 1
        folder = self.root / job_id
        folder.mkdir(parents=True)
        data = {"id": job_id, "status": "idea", "topic": topic, "created_at": now_iso(), "history": [], **fields}
        job = Job(folder, data)
        job.save()
        return job

    def get(self, job_id: str) -> Job:
        folder = self.root / job_id
        if not (folder / "job.json").exists():
            matches = [p for p in self.root.iterdir() if p.name.startswith(job_id) and (p / "job.json").exists()]
            if len(matches) != 1:
                raise KeyError(f"no single job matches {job_id!r}")
            folder = matches[0]
        return Job(folder, json.loads((folder / "job.json").read_text(encoding="utf-8")))

    def all(self, status: str | None = None) -> list[Job]:
        jobs = []
        for folder in sorted(self.root.iterdir()):
            f = folder / "job.json"
            if f.exists():
                job = Job(folder, json.loads(f.read_text(encoding="utf-8")))
                if status is None or job.status == status:
                    jobs.append(job)
        return jobs

    def known_reference_ids(self) -> set[str]:
        ids = set()
        for job in self.all():
            for ref in job.data.get("references", []):
                for key in ("video_id", "ref_id"):
                    if ref.get(key):
                        ids.add(ref[key])
        return ids

    def known_topics(self) -> set[str]:
        return {slugify(j.data.get("topic", "")) for j in self.all()}

    def attach_video(self, job: Job, src: Path, copy: bool = True) -> Path:
        src = Path(src)
        if not src.exists():
            raise FileNotFoundError(src)
        if copy:
            dest = job.path("final.mp4")
            if src.resolve() != dest.resolve():
                shutil.copy2(src, dest)
            job.data["video"] = "final.mp4"
        else:
            job.data["video"] = str(src.resolve())
        job.save()
        return job.video_path()
