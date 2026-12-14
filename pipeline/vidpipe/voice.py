"""Narration from VoiceStudio, the free local voice studio (your own cloned voice).

VoiceStudio (github.com/debpalash/VoiceStudio, fork kkrobea7-max/voicestudio)
runs on your computer and serves an OpenAI-compatible API on
``http://localhost:3900``. Loopback calls need no key. ``vidpipe voice <job>``:

1. reads the ``## Narration`` section of ``script.md`` (the same words the
   retention lint scored and the owner approved),
2. asks ``POST /v1/audio/speech`` for a WAV in the configured voice profile
   (for example the owner's cloned voice) and saves ``narration.wav``,
3. transcribes that WAV back with ``POST /v1/audio/transcriptions`` (local
   Whisper in VoiceStudio) and compares it with the script. A word error rate
   above ``voice.verify.max_word_error`` means a mispronounced number or a
   dropped line, so the take is flagged before anyone renders it,
4. saves the word timings as ``narration.words.json`` for word-burst captions.

Nothing leaves the machine and nothing is billed.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import urllib.error
import uuid
import wave
from pathlib import Path

from . import http as h
from . import scriptlint
from .jobs import now_iso

MAX_INPUT_CHARS = 4096  # VoiceStudio's /v1/audio/speech limit


class VoiceError(RuntimeError):
    pass


def settings(cfg) -> dict:
    return cfg.get("voice", {}) or {}


def _vs(cfg) -> dict:
    return settings(cfg).get("voicestudio", {}) or {}


def _base(cfg) -> str:
    return (_vs(cfg).get("base_url") or "http://localhost:3900").rstrip("/")


def _headers(cfg) -> dict:
    key = cfg.secret("OMNIVOICE_API_KEY")  # only needed when VoiceStudio runs on another machine
    return {"Authorization": f"Bearer {key}"} if key else {}


def _call(cfg, method, path, **kw):
    url = _base(cfg) + path
    headers = {**_headers(cfg), **kw.pop("headers", {})}
    try:
        return h.request(method, url, headers=headers, **kw)
    except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
        raise VoiceError(
            f"VoiceStudio is not reachable at {_base(cfg)} ({err}). Open the VoiceStudio app, "
            "or set voice.engine to \"skill\" in config.json so the stickman skill voices it (Kokoro)."
        ) from err
    except h.HttpError as err:
        raise VoiceError(str(err)) from err


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def spoken_text(job) -> str:
    script = job.path("script.md")
    if not script.exists():
        raise VoiceError(f"{job.id} has no script.md")
    text = scriptlint.narration(script.read_text(encoding="utf-8"))
    if not text:
        raise VoiceError(f"{job.id}: no narration found in script.md (add a '## Narration' section)")
    if len(text) > MAX_INPUT_CHARS:
        raise VoiceError(f"{job.id}: narration is {len(text)} characters; VoiceStudio takes at most {MAX_INPUT_CHARS}")
    return text


def list_voices(cfg, timeout: float = 5) -> list[dict]:
    return _call(cfg, "GET", "/v1/audio/voices", timeout=timeout, retries=0).json().get("voices", [])


def synthesize(cfg, text: str, out: Path) -> Path:
    vs = _vs(cfg)
    body = {
        "model": vs.get("model") or "omnivoice",
        "input": text,
        "voice": vs.get("voice") or "default",
        "response_format": "wav",
        "speed": float(vs.get("speed") or 1.0),
        "language": vs.get("language") or cfg.get("language", "en"),
    }
    if vs.get("instructions"):
        body["instructions"] = vs["instructions"]
    resp = _call(cfg, "POST", "/v1/audio/speech", json_body=body, timeout=float(vs.get("timeout", 900)))
    if not resp.body.startswith(b"RIFF"):
        raise VoiceError("VoiceStudio did not return a WAV file: " + resp.body[:200].decode("utf-8", "replace"))
    out.write_bytes(resp.body)
    return out


def _multipart(fields: list[tuple[str, str]], file_field: str, filename: str, payload: bytes,
               content_type: str = "audio/wav") -> tuple[bytes, str]:
    boundary = "vidpipe" + uuid.uuid4().hex
    parts = []
    for name, value in fields:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode() + payload + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe(cfg, wav: Path) -> dict:
    fields = [("model", "whisper-1"), ("response_format", "verbose_json"),
              ("timestamp_granularities[]", "word"), ("language", _vs(cfg).get("language") or cfg.get("language", "en"))]
    data, ctype = _multipart(fields, "file", wav.name, wav.read_bytes())
    return _call(cfg, "POST", "/v1/audio/transcriptions", data=data, headers={"Content-Type": ctype},
                 timeout=float(_vs(cfg).get("timeout", 900))).json()


_DROP = {"percent", "dollar", "dollars"}


def _tokens(text: str) -> list[str]:
    """Words for comparison: lower case, no punctuation, '$200,000' == '200000', '7%' == '7'."""
    out = []
    for raw in re.findall(r"[A-Za-z0-9$%'.,-]+", text.lower()):
        w = re.sub(r"(?<=\d),(?=\d)", "", raw).strip("$%.,'-").replace("$", "").replace("%", "")
        if w and w not in _DROP:
            out.append(w)
    return out


def word_errors(reference: str, heard: str) -> tuple[float, list[str]]:
    """Word error rate of ``heard`` against ``reference`` and the differing spans."""
    ref, hyp = _tokens(reference), _tokens(heard)
    if not ref:
        return (0.0 if not hyp else 1.0), []
    sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    errors, diffs = 0, []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        errors += max(i2 - i1, j2 - j1)
        diffs.append(f"script '{' '.join(ref[i1:i2]) or '-'}' -> heard '{' '.join(hyp[j1:j2]) or '-'}'")
    return round(errors / len(ref), 3), diffs


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return round(w.getnframes() / float(w.getframerate()), 2)


def make_narration(cfg, job, verify: bool | None = None) -> dict:
    """Voice ``job``'s approved narration, check it, and record the result on the job."""
    s = settings(cfg)
    text = spoken_text(job)
    wav = synthesize(cfg, text, job.path("narration.wav"))
    job.path("narration.txt").write_text(text + "\n", encoding="utf-8")
    vs = _vs(cfg)
    rec = {
        "engine": "voicestudio",
        "voice": vs.get("voice") or "default",
        "model": vs.get("model") or "omnivoice",
        "path": "narration.wav",
        "seconds": wav_seconds(wav),
        "text_sha": text_hash(text),
        "synthetic": bool(s.get("disclose_synthetic", True)),
        "at": now_iso(),
    }
    vcfg = s.get("verify", {}) or {}
    if verify is None:
        verify = bool(vcfg.get("enabled", True))
    if verify:
        result = transcribe(cfg, wav)
        heard = (result.get("text") or "").strip()
        wer, diffs = word_errors(text, heard)
        words = result.get("words") or [w for seg in result.get("segments", []) for w in seg.get("words", [])]
        if words:
            job.path("narration.words.json").write_text(
                json.dumps([{"word": w.get("word", "").strip(), "start": w.get("start"), "end": w.get("end")}
                            for w in words], indent=1) + "\n", encoding="utf-8")
        limit = float(vcfg.get("max_word_error", 0.08))
        rec.update({"heard": heard, "word_error": wer, "diffs": diffs[:20], "verified": wer <= limit,
                    "word_timings": "narration.words.json" if words else None})
    job.data["narration"] = rec
    job.save()
    return rec


def is_stale(job) -> bool:
    """True when script.md's narration changed after narration.wav was made."""
    rec = job.data.get("narration")
    if not rec:
        return False
    try:
        return rec.get("text_sha") != text_hash(spoken_text(job))
    except VoiceError:
        return True


def format_record(rec: dict, limit: float) -> str:
    lines = [f"narration: {rec['path']} ({rec['seconds']}s, voice {rec['voice']}, {rec['model']})"]
    if "word_error" in rec:
        verdict = "ok" if rec["verified"] else f"CHECK IT: over the {limit:.0%} limit"
        lines.append(f"read-back: {rec['word_error']:.1%} word error, {verdict}")
        lines += ["  " + d for d in rec.get("diffs", [])[:8]]
        if rec.get("word_timings"):
            lines.append(f"word timings: {rec['word_timings']} (use them for word-burst captions)")
    return "\n".join(lines)
