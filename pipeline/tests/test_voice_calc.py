"""VoiceStudio narration, read-back check, synthetic-media flag and the money calculator."""

import io
import json
import urllib.error
import wave

import pytest

from vidpipe import calc, cli, http, review, voice, youtube

SCRIPT = """## Narration
Why does $200 a month turn into a quarter million? At 7% for 30 years it grows to about $244,000.
You only put in $72,000. Time did the rest. So when will you start your $200 a month?

## Scenes
1. A snowball.

## Sources
- SEC Investor.gov compound interest calculator
"""


def _wav(seconds=2.0, rate=24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


@pytest.fixture
def approved(queue):
    job = queue.create("Compound interest")
    job.path("script.md").write_text(SCRIPT, encoding="utf-8")
    job.data["publish"] = {"title": "Why $200 a month matters"}
    job.save()
    job.set_status("approved")
    return job


def _transcript(text):
    return {"text": text, "words": [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
                                     for i, w in enumerate(text.split())]}


def test_narration_voiced_checked_and_timed(cfg, approved, fake):
    cfg.data["voice"]["voicestudio"]["voice"] = "Kwaku clone"
    spoken = voice.spoken_text(approved)
    fake.add("POST", "/v1/audio/speech", body=_wav(3.0))
    fake.add("POST", "/v1/audio/transcriptions", body=_transcript(spoken.replace("$244,000", "244,000 dollars")))
    rec = voice.make_narration(cfg, approved)

    speech = json.loads(fake.calls[0]["data"])
    assert fake.calls[0]["url"] == "http://localhost:3900/v1/audio/speech"
    assert speech["voice"] == "Kwaku clone" and speech["response_format"] == "wav"
    assert speech["input"] == spoken and "Scenes" not in speech["input"]
    assert b'name="timestamp_granularities[]"' in fake.calls[1]["data"]
    assert "Authorization" not in fake.calls[0]["headers"]  # loopback needs no key

    assert rec["seconds"] == 3.0 and rec["word_error"] == 0 and rec["verified"]
    assert approved.path("narration.wav").read_bytes().startswith(b"RIFF")
    assert json.loads(approved.path("narration.words.json").read_text())[0]["word"] == "Why"
    saved = type(approved)(approved.folder, json.loads(approved.path("job.json").read_text()))
    assert saved.data["narration"]["synthetic"] is True


def test_mispronounced_number_is_flagged(cfg, approved, fake):
    spoken = voice.spoken_text(approved)
    fake.add("POST", "/v1/audio/speech", body=_wav())
    fake.add("POST", "/v1/audio/transcriptions",
             body={"text": spoken.replace("$244,000", "$24,000").replace("Time did the rest.", "")})
    rec = voice.make_narration(cfg, approved)
    assert not rec["verified"] and rec["word_error"] > 0.08
    assert any("244000" in d and "24000" in d for d in rec["diffs"])


def test_word_errors_normalises_money():
    assert voice.word_errors("It grows to $244,000 at 7%.", "it grows to 244000 dollars at 7 percent")[0] == 0
    assert voice.word_errors("a b c d", "a x c d")[0] == 0.25


def test_api_key_sent_when_set(cfg, approved, fake):
    cfg._env["OMNIVOICE_API_KEY"] = "secret"
    fake.add("POST", "/v1/audio/speech", body=_wav())
    voice.make_narration(cfg, approved, verify=False)
    assert fake.calls[0]["headers"]["Authorization"] == "Bearer secret"


def test_not_running_gives_a_clear_fallback(cfg, approved, monkeypatch, capsys):
    def refused(*a):
        raise urllib.error.URLError("Connection refused")
    monkeypatch.setattr(http, "transport", refused)
    monkeypatch.setattr(cli, "Config", type("C", (), {"load": staticmethod(lambda p: cfg)}))
    assert cli.main(["voice", approved.id]) == 3
    assert "Kokoro" in capsys.readouterr().err


def test_voice_waits_for_approval(cfg, queue, monkeypatch, capsys):
    job = queue.create("Not yet")
    monkeypatch.setattr(cli, "Config", type("C", (), {"load": staticmethod(lambda p: cfg)}))
    assert cli.main(["voice", job.id]) == 1


def test_stale_narration_detected(cfg, approved, fake):
    fake.add("POST", "/v1/audio/speech", body=_wav())
    voice.make_narration(cfg, approved, verify=False)
    assert not voice.is_stale(approved)
    approved.path("script.md").write_text(SCRIPT.replace("$200", "$300"), encoding="utf-8")
    assert voice.is_stale(approved)


def test_rejects_non_wav(cfg, approved, fake):
    fake.add("POST", "/v1/audio/speech", body={"error": "no engine"})
    with pytest.raises(voice.VoiceError):
        voice.make_narration(cfg, approved)


def test_youtube_marks_cloned_voice_as_synthetic(cfg, ready_job, fake):
    ready_job.data["narration"] = {"engine": "voicestudio", "synthetic": True}
    ready_job.save()
    fake.add("POST", "oauth2.googleapis.com/token", body={"access_token": "at"})
    fake.add("POST", "upload/youtube/v3/videos", headers={"Location": "https://upload.example/session"})
    fake.add("PUT", "upload.example/session", body={"id": "vid1"})
    youtube.upload(cfg, ready_job, ready_job.video_path())
    sent = json.loads(fake.calls[1]["data"])
    assert sent["status"]["containsSyntheticMedia"] is True


def test_calc_matches_known_answers():
    assert round(calc.future_value(200, 7, 30)["value"]) == 243994
    assert round(calc.loan_payment(300000, 6.5, 30)["payment"]) == 1896
    p = calc.payoff(5000, 22, 150)
    assert p["months"] == 52 and 2700 < p["interest"] < 2900
    assert calc.payoff(5000, 24, 100)["months"] == float("inf")  # payment below the monthly interest
    assert round(calc.real_value(1_000_000, 3, 30)["value"]) == 411987
    assert round(calc.rule_of_72(8)["years"], 1) == 9.0


def test_review_lists_checked_numbers(cfg, queue):
    job = queue.create("Snowball")
    job.path("script.md").write_text(SCRIPT, encoding="utf-8")
    job.data["publish"] = {"title": "Snowball"}
    job.save()
    job.set_status("scripted")
    calc.record(job, calc.future_value(200, 7, 30)["line"])
    path, _ = review.write(cfg, queue)
    assert "grows to $243,994" in path.read_text()
