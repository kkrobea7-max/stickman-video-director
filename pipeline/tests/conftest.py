import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vidpipe import http  # noqa: E402
from vidpipe.config import DEFAULTS, Config  # noqa: E402
from vidpipe.jobs import Queue  # noqa: E402


class FakeTransport:
    """Records calls and answers them from a list of (method, url-substring, Response or callable)."""

    def __init__(self):
        self.routes = []
        self.calls = []

    def add(self, method, needle, status=200, body=None, headers=None):
        self.routes.append((method, needle, status, body, headers or {}))

    def __call__(self, method, url, data, headers, timeout):
        self.calls.append({"method": method, "url": url, "data": data, "headers": headers})
        for i, (m, needle, status, body, hdrs) in enumerate(self.routes):
            if m == method and needle in url:
                self.routes.pop(i)
                raw = body if isinstance(body, bytes) else json.dumps(body if body is not None else {}).encode()
                return http.Response(status, raw, hdrs)
        raise AssertionError(f"unexpected call {method} {url}")


@pytest.fixture
def fake(monkeypatch):
    t = FakeTransport()
    monkeypatch.setattr(http, "transport", t)
    monkeypatch.setattr(http, "sleep", lambda s: None)
    return t


@pytest.fixture
def cfg(tmp_path):
    import copy
    data = copy.deepcopy(DEFAULTS)
    data["workdir"] = str(tmp_path / "work")
    data["ideas"]["trends"]["enabled"] = False  # tests opt in, so nothing touches the network
    data["site"]["require_page"] = False  # the calculator-page gate has its own tests (test_site.py)
    env = {
        "YOUTUBE_API_KEY": "k", "YT_CLIENT_ID": "cid", "YT_CLIENT_SECRET": "cs", "YT_REFRESH_TOKEN": "rt",
        "IG_USER_ID": "17841", "IG_ACCESS_TOKEN": "igt",
        "BUFFER_API_KEY": "bk", "BUFFER_ORG_ID": "org1", "BUFFER_TIKTOK_CHANNEL_ID": "ch1",
    }
    return Config(data, tmp_path, env)


@pytest.fixture
def queue(cfg):
    return Queue(cfg.workdir)


@pytest.fixture
def ready_job(queue, tmp_path):
    job = queue.create("Compound interest explained")
    job.path("script.md").write_text("Hook: $200 a month becomes a lot.\nScene 1: a snowball.\n", encoding="utf-8")
    job.data["publish"] = {"title": "Compound interest in 40 seconds", "caption": "The snowball you start early.",
                           "hashtags": ["#investing", "money"], "hook": "$200 a month"}
    job.save()
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\x00" * 1024)
    queue.attach_video(job, video)
    job.set_status("checked")
    return job
