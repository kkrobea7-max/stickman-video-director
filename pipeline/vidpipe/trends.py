"""Free, keyless trend sources for finance ideas: Reddit, Google Trends and RSS.

The YouTube search in ``ideas.py`` shows which *videos* are working. These
sources show which money *questions and news* people are talking about right
now, so a script can be timely (tax season, a Fed rate move, a viral
r/personalfinance thread) without copying another creator.

Adapted from the topic sources in Verticals v3 (rushindrasinha/youtube-shorts-pipeline,
MIT License): rewritten for the standard library, scored by velocity like the
YouTube search, filtered to finance terms, and screened by the finance
compliance check so pump-style headlines never become jobs.

Every source is optional and fails soft: an error is reported, never raised.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import compliance, http

USER_AGENT = "vidpipe/1.0 (finance shorts research; stdlib urllib)"
GOOGLE_TRENDS_RSS = "https://trends.google.com/trending/rss"
MAX_FEED_BYTES = 2_000_000


def _parse_when(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        return parsedate_to_datetime(value)  # RSS pubDate
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))  # Atom updated
    except ValueError:
        return None


def _hours_since(when: datetime | None, now: datetime) -> float:
    if when is None:
        return 24.0
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max((now - when).total_seconds() / 3600, 1.0)


def is_finance(text: str, terms: list[str]) -> bool:
    low = text.lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(t.lower()) + r"(?![a-z0-9])", low) for t in terms)


def is_safe_topic(text: str) -> bool:
    """Drop headlines that would already fail the finance compliance check (pumps, guarantees)."""
    return not compliance.has_errors(compliance.check_text(text))


# ---------- Reddit ----------

def reddit(subreddit: str, *, min_score: int, lookback_hours: float, now: datetime, limit: int = 25) -> list[dict]:
    """Hot posts from one subreddit, ranked by (upvotes + 3 x comments) per hour^0.8.

    Comment-heavy threads are weighted up: a question people argue about is a
    good Short. Stickied mod posts are skipped.
    """
    url = f"https://www.reddit.com/r/{subreddit}/hot.json"
    data = http.request("GET", url, params={"limit": limit, "raw_json": 1},
                        headers={"User-Agent": USER_AGENT}, timeout=20).json()
    out = []
    for child in data.get("data", {}).get("children", []):
        d = child.get("data", {})
        if d.get("stickied") or d.get("over_18"):
            continue
        ups, comments = int(d.get("score", 0)), int(d.get("num_comments", 0))
        if ups < min_score:
            continue
        created = datetime.fromtimestamp(float(d.get("created_utc", 0)), tz=timezone.utc)
        hours = _hours_since(created, now)
        if hours > lookback_hours:
            continue
        out.append({
            "kind": "reddit",
            "ref_id": f"reddit:{d.get('id')}",
            "title": d.get("title", "").strip(),
            "url": "https://www.reddit.com" + d.get("permalink", ""),
            "source": f"r/{subreddit}",
            "upvotes": ups,
            "comments": comments,
            "published_at": created.isoformat().replace("+00:00", "Z"),
            "score": round((ups + 3 * comments) / hours ** 0.8, 2),
        })
    return out


# ---------- RSS / Atom (news feeds, Google Trends) ----------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _kids(el, name: str) -> list:
    return [c for c in el if _local(c.tag) == name]


def _text(el, name: str) -> str:
    for c in _kids(el, name):
        return (c.text or "").strip()
    return ""


def parse_feed(raw: bytes) -> list[dict]:
    """Parse RSS 2.0 or Atom into ``[{title, url, published, traffic, news}]``.

    Namespaces are matched by local name, so Google Trends' ``ht:`` extensions
    work whichever namespace URI the feed uses this year.
    """
    root = ET.fromstring(raw[:MAX_FEED_BYTES])
    items = []
    for el in root.iter():
        kind = _local(el.tag)
        if kind == "item":
            link = _text(el, "link")
            when = _text(el, "pubDate")
        elif kind == "entry":
            links = _kids(el, "link")
            link = links[0].get("href", "") if links else ""
            when = _text(el, "updated") or _text(el, "published")
        else:
            continue
        items.append({
            "title": _text(el, "title"),
            "url": link,
            "published": _parse_when(when),
            "traffic": _text(el, "approx_traffic"),
            "news": [_text(n, "news_item_title") for n in _kids(el, "news_item")][:3],
        })
    return items


def _traffic_number(text: str) -> int:
    m = re.match(r"([\d,]+)\s*([KkMm]?)", text or "")
    if not m:
        return 0
    n = int(m.group(1).replace(",", ""))
    return n * {"k": 1_000, "m": 1_000_000}.get(m.group(2).lower(), 1)


def google_trends(region: str, *, terms: list[str], now: datetime) -> list[dict]:
    """Today's Google search trends for a region, kept only when they touch money.

    A trend counts as finance when its title or one of its linked news headlines
    mentions a finance term (so "stimulus check" or "mortgage rates" pass and a
    celebrity name does not).
    """
    raw = http.request("GET", GOOGLE_TRENDS_RSS, params={"geo": region},
                       headers={"User-Agent": USER_AGENT}, timeout=20).body
    out = []
    for it in parse_feed(raw):
        context = " ".join([it["title"], *it["news"]])
        if not it["title"] or not is_finance(context, terms):
            continue
        traffic = _traffic_number(it["traffic"])
        out.append({
            "kind": "google_trends",
            "ref_id": f"gtrends:{region}:{it['title'].lower()}:{now:%Y-%m-%d}",
            "title": it["title"],
            "url": it["url"],
            "source": f"Google Trends {region}",
            "traffic": it["traffic"],
            "news": it["news"],
            "score": round(math.log10(max(traffic, 10)) * 100, 2),
        })
    return out


def rss(feed_url: str, *, terms: list[str], lookback_hours: float, now: datetime) -> list[dict]:
    raw = http.request("GET", feed_url, headers={"User-Agent": USER_AGENT}, timeout=20).body
    out = []
    for it in parse_feed(raw):
        hours = _hours_since(it["published"], now)
        if not it["title"] or hours > lookback_hours or not is_finance(it["title"], terms):
            continue
        out.append({
            "kind": "news",
            "ref_id": "news:" + (it["url"] or it["title"].lower()),
            "title": it["title"],
            "url": it["url"],
            "source": feed_url.split("/")[2] if "//" in feed_url else feed_url,
            "score": round(100 / hours ** 0.8, 2),
        })
    return out


# ---------- all sources ----------

def collect(cfg, now: datetime | None = None) -> tuple[list[dict], list[str]]:
    """Return (ranked finance topics, errors) from every enabled trend source."""
    now = now or datetime.now(timezone.utc)
    tcfg = cfg["ideas"].get("trends", {})
    if not tcfg.get("enabled", False):
        return [], []
    terms = tcfg.get("finance_terms", [])
    lookback = float(tcfg.get("lookback_hours", 48))
    found, errors = [], []

    rcfg = tcfg.get("reddit", {})
    if rcfg.get("enabled"):
        for sub in rcfg.get("subreddits", []):
            try:
                found += reddit(sub, min_score=int(rcfg.get("min_score", 0)), lookback_hours=lookback, now=now)
            except Exception as err:  # network, JSON or HTTP errors: keep going
                errors.append(f"reddit r/{sub}: {err}")

    if tcfg.get("google_trends", {}).get("enabled"):
        try:
            found += google_trends(cfg["region"], terms=terms, now=now)
        except Exception as err:
            errors.append(f"google trends: {err}")

    for feed in tcfg.get("rss", {}).get("feeds", []) if tcfg.get("rss", {}).get("enabled") else []:
        try:
            found += rss(feed, terms=terms, lookback_hours=lookback, now=now)
        except Exception as err:
            errors.append(f"rss {feed}: {err}")

    seen, ranked = set(), []
    for item in sorted(found, key=lambda x: x["score"], reverse=True):
        key = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()[:60]
        if key in seen or not is_safe_topic(item["title"]):
            continue
        seen.add(key)
        ranked.append(item)
    return ranked, errors
