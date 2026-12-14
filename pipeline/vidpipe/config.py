"""Configuration: a JSON file for settings, environment variables for secrets.

Secrets are read from the process environment first, then from
``~/.config/vidpipe/.env`` (override with ``VIDPIPE_ENV_FILE``). They are never
written to the config file or the job folders.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

DEFAULTS: dict = {
    "niche": "finance",
    "language": "en",
    "region": "US",
    "workdir": "work",
    "ideas": {
        "keywords": [
            "personal finance tips",
            "budgeting",
            "investing for beginners",
            "credit score",
            "money mistakes",
            "saving money",
        ],
        "lookback_days": 7,
        "max_results_per_keyword": 25,
        "max_duration_seconds": 180,
        "new_jobs_per_run": 5,
        # Free, keyless trend sources (see vidpipe/trends.py). Up to
        # ``jobs_per_run`` of the new jobs come from here; the rest from YouTube.
        "trends": {
            "enabled": True,
            "jobs_per_run": 2,
            "lookback_hours": 48,
            "reddit": {
                "enabled": True,
                "subreddits": ["personalfinance", "povertyfinance", "financialindependence", "Frugal", "investing"],
                "min_score": 200,
            },
            "google_trends": {"enabled": True},
            "rss": {"enabled": True, "feeds": []},
            "finance_terms": [
                "401k", "401(k)", "ira", "roth", "budget", "credit", "debt", "loan", "mortgage", "rent",
                "interest", "rate", "fed", "inflation", "tax", "irs", "refund", "salary", "paycheck",
                "savings", "invest", "index fund", "etf", "stock market", "recession", "social security",
                "retire", "insurance", "student loan", "bank", "price", "wage", "money",
            ],
        },
    },
    "style": {"stickman_style": "B9", "ratio": "9:16", "target_seconds": 40},
    # Retention lint for script.md (vidpipe/scriptlint.py). Warnings only: they never block approval.
    "script": {"min_words": 70, "max_words": 120, "max_hook_words": 15, "words_per_minute": 160},
    # Narration (vidpipe/voice.py). "voicestudio": your local VoiceStudio app voices the approved
    # script (set voicestudio.voice to your cloned voice profile's name). "skill": the stickman
    # skill makes the speech itself (Kokoro by default). Both are free.
    "voice": {
        "engine": "voicestudio",
        "voicestudio": {
            "base_url": "http://localhost:3900",
            "voice": "",
            "model": "omnivoice",
            "speed": 1.0,
            "language": "en",
            "instructions": "",
            "timeout": 900,
        },
        # Read the take back with VoiceStudio's local Whisper; flag it over this word error rate.
        "verify": {"enabled": True, "max_word_error": 0.08},
        # A cloned voice is synthetic media: tick YouTube's "altered or synthetic content" box.
        "disclose_synthetic": True,
    },
    # Calculator site (vidpipe/site.py, site/). Every video with maths gets a page at
    # <base_url>/<code>/; publish waits until that page exists (and is live, once
    # base_url is set). root defaults to the repo's site/ folder.
    "site": {"root": "", "base_url": "", "require_page": True, "check_live": True},
    "disclaimer": "Educational only, not financial advice. Do your own research.",
    "hashtags": ["#personalfinance", "#money", "#moneytips", "#financetips"],
    "platforms": {
        "youtube": {"enabled": True, "daily_cap": 3, "privacy": "public", "category_id": "27"},
        "instagram": {"enabled": True, "daily_cap": 3, "api_version": "v25.0", "share_to_feed": True},
        "tiktok": {"enabled": True, "daily_cap": 3, "via": "buffer", "buffer_mode": "addToQueue"},
    },
}

SECRET_KEYS = (
    "YOUTUBE_API_KEY",
    "YT_CLIENT_ID",
    "YT_CLIENT_SECRET",
    "YT_REFRESH_TOKEN",
    "IG_USER_ID",
    "IG_ACCESS_TOKEN",
    "BUFFER_API_KEY",
    "BUFFER_ORG_ID",
    "BUFFER_TIKTOK_CHANNEL_ID",
    "OMNIVOICE_API_KEY",
)


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def env_file_path() -> Path:
    return Path(os.environ.get("VIDPIPE_ENV_FILE", Path.home() / ".config" / "vidpipe" / ".env"))


def read_env_file(path: Path | None = None) -> dict:
    path = path or env_file_path()
    values: dict = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_env_value(key: str, value: str, path: Path | None = None) -> Path:
    """Set one key in the private env file, keeping the other lines. Mode 0600."""
    path = path or env_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out, done = [], False
    for line in lines:
        if line.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return path


class Config:
    def __init__(self, data: dict, base_dir: Path, env: dict | None = None):
        self.data = data
        self.base_dir = base_dir
        self._env = env if env is not None else {**read_env_file(), **os.environ}

    @classmethod
    def load(cls, path: str | os.PathLike | None = None, env: dict | None = None) -> "Config":
        given = path or os.environ.get("VIDPIPE_CONFIG")
        candidates = [Path(given)] if given else [Path("config.json"), Path("pipeline/config.json")]
        for candidate in candidates:
            if candidate.exists():
                data = _merge(DEFAULTS, json.loads(candidate.read_text(encoding="utf-8")))
                return cls(data, candidate.resolve().parent, env)
        if given:
            raise FileNotFoundError(f"config file not found: {given}")
        return cls(copy.deepcopy(DEFAULTS), Path.cwd(), env)

    def __getitem__(self, key):
        return self.data[key]

    def get(self, key, default=None):
        return self.data.get(key, default)

    def secret(self, key: str) -> str | None:
        value = self._env.get(key)
        return value or None

    def require(self, *keys: str) -> dict:
        missing = [k for k in keys if not self.secret(k)]
        if missing:
            raise MissingSecret(missing)
        return {k: self.secret(k) for k in keys}

    def platform(self, name: str) -> dict:
        return self.data["platforms"].get(name, {})

    @property
    def workdir(self) -> Path:
        wd = Path(self.data["workdir"])
        return wd if wd.is_absolute() else (self.base_dir / wd)


class MissingSecret(RuntimeError):
    def __init__(self, keys):
        self.keys = list(keys)
        super().__init__(
            "missing secret(s): " + ", ".join(self.keys) + f" (set them in the environment or {env_file_path()})"
        )
