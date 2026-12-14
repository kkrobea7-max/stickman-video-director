import json
from datetime import datetime, timezone

import pytest

from vidpipe import buffer, captions, compliance, ideas, instagram, probe, publish, report, youtube
from vidpipe.cli import main
from vidpipe.config import Config, read_env_file, write_env_value

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


# ---------- compliance ----------

@pytest.mark.parametrize("text,rule", [
    ("This ETF has guaranteed returns of 10%", "guaranteed-returns"),
    ("A risk-free way to grow money", "risk-free"),
    ("How to get rich quick with options", "get-rich-quick"),
    ("You should buy $TSLA before Friday", "buy-sell-call"),
    ("buy $NVDA now", "ticker-call"),
    ("This coin is the next 100x", "crypto-pump"),
])
def test_compliance_errors(text, rule):
    found = compliance.check_text(text)
    assert any(f.rule == rule and f.severity == "error" for f in found), found


def test_compliance_allows_education():
    text = ("The risk-free rate is what Treasury bills pay.\n"
            "$200 a month at 7% for 30 years grows to about $244,000.\n"
            "Index funds spread risk across hundreds of companies.")
    assert compliance.check_text(text) == []


def test_compliance_warns_income_claim():
    found = compliance.check_text("I make $5,000 a month from this")
    assert [f.rule for f in found] == ["income-claim"]
    assert not compliance.has_errors(found)


# ---------- ideas ----------

def test_parse_duration():
    assert ideas.parse_duration("PT45S") == 45
    assert ideas.parse_duration("PT1M5S") == 65
    assert ideas.parse_duration("PT1H") == 3600
    assert ideas.parse_duration("bad") == 0


def test_score_prefers_velocity():
    fresh = ideas.score(100_000, 5000, 200, datetime(2026, 12, 13, 0, tzinfo=timezone.utc), NOW)
    old = ideas.score(100_000, 5000, 200, datetime(2026, 12, 7, tzinfo=timezone.utc), NOW)
    assert fresh > old


def _search_routes(fake, n_keywords):
    for _ in range(n_keywords):
        fake.add("GET", "/search", body={"items": [{"id": {"videoId": "aaa"}}, {"id": {"videoId": "bbb"}}]})
        fake.add("GET", "/videos", body={"items": [
            {"id": "aaa", "snippet": {"title": "Stop paying minimums", "publishedAt": "2026-12-12T12:00:00Z", "channelTitle": "C1"},
             "statistics": {"viewCount": "500000", "likeCount": "20000", "commentCount": "800"},
             "contentDetails": {"duration": "PT38S"}},
            {"id": "bbb", "snippet": {"title": "Long video", "publishedAt": "2026-12-12T12:00:00Z"},
             "statistics": {"viewCount": "900000"}, "contentDetails": {"duration": "PT12M"}},
        ]})


def test_find_ideas_with_api(cfg, queue, fake):
    cfg.data["ideas"]["keywords"] = ["budgeting"]
    _search_routes(fake, 1)
    result = ideas.find_ideas(cfg, queue, limit=2, now=NOW)
    assert result["used_api"]
    assert [r["video_id"] for r in result["ranked"]] == ["aaa"]  # 12-minute video filtered out
    jobs = queue.all()
    assert len(jobs) == 2
    assert jobs[0].data["references"][0]["video_id"] == "aaa" or jobs[1].data["references"][0]["video_id"] == "aaa"
    assert "videoDuration=short" in fake.calls[0]["url"]
    # second run: same reference is not queued twice
    _search_routes(fake, 1)
    again = ideas.find_ideas(cfg, queue, limit=1, now=NOW)
    assert all(queue.get(j).data["source"] == "seed" for j in again["created"])
    path = ideas.write_report(result, cfg.workdir, NOW)
    assert "Stop paying minimums" in path.read_text()


def test_find_ideas_without_key_uses_seeds(cfg, queue):
    cfg._env.pop("YOUTUBE_API_KEY")
    result = ideas.find_ideas(cfg, queue, limit=3)
    assert not result["used_api"] and len(result["created"]) == 3
    second = ideas.find_ideas(cfg, queue, limit=3)
    topics = {queue.get(j).data["topic"] for j in result["created"] + second["created"]}
    assert len(topics) == 6


# ---------- captions ----------

def test_captions(cfg, ready_job):
    yt = captions.youtube(ready_job, cfg)
    assert yt["title"].endswith("#Shorts") and len(yt["title"]) <= 100
    assert cfg["disclaimer"] in yt["description"]
    assert "investing" in yt["tags"] and "money" in yt["tags"]
    ig = captions.social(ready_job, cfg, "instagram")
    assert ig.startswith("The snowball you start early.")
    assert ig.split().count("#money") == 1  # de-duplicated against config hashtags


# ---------- uploaders ----------

def test_youtube_upload(cfg, ready_job, fake):
    fake.add("POST", "oauth2.googleapis.com/token", body={"access_token": "AT"})
    fake.add("POST", "/upload/youtube/v3/videos", body={}, headers={"Location": "https://up.example/session1"})
    fake.add("PUT", "up.example/session1", body={"id": "yt123"})
    result = youtube.upload(cfg, ready_job, ready_job.video_path())
    assert result == {"id": "yt123", "url": "https://www.youtube.com/shorts/yt123", "privacy": "public"}
    meta = json.loads(fake.calls[1]["data"])
    assert meta["status"]["selfDeclaredMadeForKids"] is False
    assert "uploadType=resumable" in fake.calls[1]["url"]
    assert fake.calls[2]["headers"]["Authorization"] == "Bearer AT"


def test_youtube_scheduled_upload_is_private_until_publish_at(cfg, ready_job, fake):
    ready_job.data["publish"]["publish_at"] = "2026-12-14T13:00:00Z"
    fake.add("POST", "/upload/youtube/v3/videos", body={}, headers={"Location": "https://up.example/s"})
    fake.add("PUT", "up.example/s", body={"id": "y2"})
    youtube.upload(cfg, ready_job, ready_job.video_path(), token="AT")
    status = json.loads(fake.calls[0]["data"])["status"]
    assert status["privacyStatus"] == "private" and status["publishAt"] == "2026-12-14T13:00:00Z"


def test_instagram_upload(cfg, ready_job, fake):
    fake.add("POST", "/17841/media", body={"id": "c1"})
    fake.add("POST", "rupload.facebook.com/ig-api-upload/v25.0/c1", body={"success": True})
    fake.add("GET", "/c1?", body={"status_code": "IN_PROGRESS"})
    fake.add("GET", "/c1?", body={"status_code": "FINISHED"})
    fake.add("POST", "/17841/media_publish", body={"id": "m9"})
    fake.add("GET", "/m9?", body={"permalink": "https://instagram.com/reel/x"})
    result = instagram.upload(cfg, ready_job, ready_job.video_path(), sleep=lambda s: None)
    assert result == {"id": "m9", "url": "https://instagram.com/reel/x"}
    up = fake.calls[1]
    assert up["headers"]["Authorization"] == "OAuth igt" and up["headers"]["file_size"] == "1024"
    assert b"media_type=REELS" in fake.calls[0]["data"] and b"upload_type=resumable" in fake.calls[0]["data"]


def test_instagram_error_status_raises(cfg, ready_job, fake):
    fake.add("POST", "/17841/media", body={"id": "c1"})
    fake.add("POST", "rupload", body={"success": True})
    fake.add("GET", "/c1?", body={"status_code": "ERROR"})
    with pytest.raises(RuntimeError, match="ERROR"):
        instagram.upload(cfg, ready_job, ready_job.video_path(), sleep=lambda s: None)


def test_buffer_tiktok(cfg, ready_job, fake):
    fake.add("POST", "uploads.buffer.com/uploads", status=201, body={"id": "as1", "status": "processing"})
    fake.add("POST", "api.buffer.com", body={"data": {"assets": {"edges": [{"node": {"id": "as1", "status": "READY"}}]}}})
    fake.add("POST", "api.buffer.com", body={"data": {"createPost": {"post": {"id": "p1", "dueAt": "2026-12-13T15:00:00Z"}}}})
    result = buffer.post_tiktok(cfg, ready_job, ready_job.video_path(), sleep=lambda s: None)
    assert result == {"id": "p1", "due_at": "2026-12-13T15:00:00Z", "via": "buffer"}
    up = fake.calls[0]["headers"]
    assert up["Tus-Resumable"] == "1.0.0" and up["Upload-Length"] == "1024" and "organizationId" in up["Upload-Metadata"]
    post = json.loads(fake.calls[2]["data"])["variables"]["input"]
    assert post["channelId"] == "ch1" and post["mode"] == "addToQueue"
    assert post["assets"][0]["video"]["id"] == "as1"


def test_buffer_mutation_error(cfg, ready_job, fake):
    fake.add("POST", "uploads.buffer.com/uploads", status=201, body={"id": "as1", "status": "ready"})
    fake.add("POST", "api.buffer.com", body={"data": {"createPost": {"message": "channel disconnected"}}})
    with pytest.raises(RuntimeError, match="channel disconnected"):
        buffer.post_tiktok(cfg, ready_job, ready_job.video_path(), sleep=lambda s: None)


# ---------- publish orchestration ----------

def test_publish_respects_caps_and_partial_failure(cfg, queue, ready_job, tmp_path):
    calls = []

    def ok(name):
        def f(c, job, video):
            calls.append((name, job.id))
            return {"id": f"{name}-{job.id[-3:]}"}
        return f

    def boom(c, job, video):
        raise RuntimeError("instagram down")

    uploaders = {"youtube": ok("youtube"), "instagram": boom, "tiktok": ok("tiktok")}
    log = publish.run(cfg, queue, uploaders=uploaders, now=NOW)
    job = queue.get(ready_job.id)
    assert job.posted_to("youtube") and job.posted_to("tiktok") and not job.posted_to("instagram")
    assert job.status == "checked"  # not every platform succeeded
    assert any(e.get("error") == "instagram down" for e in log)
    # retry: only instagram is attempted
    uploaders["instagram"] = ok("instagram")
    calls.clear()
    publish.run(cfg, queue, uploaders=uploaders, now=datetime.now(timezone.utc))
    assert calls == [("instagram", ready_job.id)]
    assert queue.get(ready_job.id).status == "published"


def test_publish_daily_cap(cfg, queue, tmp_path):
    cfg.data["platforms"] = {"youtube": {"enabled": True, "daily_cap": 1}}
    for i in range(2):
        j = queue.create(f"topic {i}")
        j.data["publish"] = {"title": f"t{i}"}
        v = tmp_path / f"{i}.mp4"
        v.write_bytes(b"x")
        queue.attach_video(j, v)
        j.set_status("checked")
    log = publish.run(cfg, queue, uploaders={"youtube": lambda c, j, v: {"id": j.id}})
    assert sum(1 for e in log if e.get("id")) == 1
    assert any(e.get("skipped") == "daily cap reached" for e in log)


def test_publish_dry_run_changes_nothing(cfg, queue, ready_job):
    log = publish.run(cfg, queue, dry_run=True)
    assert {e["platform"] for e in log} == {"youtube", "instagram", "tiktok"}
    assert not queue.get(ready_job.id).data.get("posts")


# ---------- report ----------

def test_report(cfg, queue, ready_job, tmp_path):
    ready_job.record_post("youtube", {"id": "yt1"})
    ready_job.record_post("instagram", {"id": "ig1"})
    (cfg.workdir / "tiktok_stats.csv").write_text(f"job_id,views,likes,comments,shares\n{ready_job.id},300,10,2,1\n")
    fetch = {"youtube": lambda c, ids: {"yt1": {"views": 1000, "likes": 50, "comments": 5}},
             "instagram": lambda c, ids: {"ig1": {"views": 200, "likes": 9, "comments": 1, "shares": 0, "saved": 3}}}
    result = report.collect(cfg, queue, fetch=fetch)
    assert result["rows"][0]["total_views"] == 1500
    path = report.write(result, cfg.workdir)
    text = path.read_text()
    assert "1,500" in text and "Repeat next week" in text
    assert queue.get(ready_job.id).data["stats"]


# ---------- probe ----------

def test_probe_problems():
    assert probe.problems({"width": 1080, "height": 1920, "seconds": 40, "has_audio": True}) == []
    bad = probe.problems({"width": 1920, "height": 1080, "seconds": 400, "has_audio": False})
    assert len(bad) == 3


def test_probe_real_file(tmp_path):
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    out = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=white:s=1080x1920:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-shortest", "-pix_fmt", "yuv420p", str(out)], check=True)
    info = probe.probe(out)
    assert (info["width"], info["height"], info["has_audio"]) == (1080, 1920, True)
    assert probe.problems(info) == []


# ---------- config + CLI end to end ----------

def test_env_file_roundtrip(tmp_path):
    p = tmp_path / ".env"
    p.write_text("# c\nA=1\n")
    write_env_value("B", "two", p)
    write_env_value("A", "3", p)
    assert read_env_file(p) == {"A": "3", "B": "two"}
    assert (p.stat().st_mode & 0o777) == 0o600


def test_cli_flow(tmp_path, monkeypatch, capsys):
    (tmp_path / "config.json").write_text(json.dumps({"workdir": "work", "ideas": {"trends": {"enabled": False}}}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VIDPIPE_ENV_FILE", str(tmp_path / "none.env"))
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    assert main(["ideas", "--limit", "1"]) == 0
    job_id = capsys.readouterr().out.split("\n")[1].strip()
    folder = tmp_path / "work" / "queue" / job_id
    (folder / "script.md").write_text("You should buy $GME today.\n")
    assert main(["meta", job_id, "--title", "Why minimum payments trap you"]) == 0
    assert main(["approve", job_id]) == 1  # compliance error blocks
    (folder / "script.md").write_text("Minimum payments stretch a $3,000 balance over years.\n")
    assert main(["review"]) == 0
    assert "retention" in (tmp_path / "work" / "review").glob("*.md").__next__().read_text()
    assert main(["approve", job_id]) == 0
    video = tmp_path / "r.mp4"
    video.write_bytes(b"x")
    assert main(["attach", job_id, str(video)]) == 0
    assert main(["qa", job_id, "--pass", "--skip-probe", "--notes", "hook ok"]) == 0
    assert main(["publish", "--dry-run"]) == 0
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "checked" in out
    assert Config.load(tmp_path / "config.json").workdir == tmp_path / "work"


def test_publish_max_spreads_videos_over_runs(cfg, queue, tmp_path):
    for i in range(3):
        job = queue.create(f"Video {i}")
        job.data["publish"] = {"title": f"Video {i}"}
        job.save()
        video = tmp_path / f"v{i}.mp4"
        video.write_bytes(b"\0")
        queue.attach_video(job, video)
        job.set_status("checked")
    up = {p: (lambda c, j, v: {"id": j.id}) for p in ("youtube", "instagram", "tiktok")}
    publish.run(cfg, queue, uploaders=up, max_jobs=1)
    assert len(queue.all("published")) == 1
    publish.run(cfg, queue, uploaders=up, max_jobs=1)
    assert len(queue.all("published")) == 2
