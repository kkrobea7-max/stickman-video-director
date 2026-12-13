"""Tests for the pieces brought in from Verticals v3 and reels-af: trend sources,
retention lint, the review digest, and GET retries."""

from datetime import datetime, timezone

import pytest

from vidpipe import compliance, http, ideas, review, scriptlint, trends

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
TS = NOW.timestamp()


def _reddit_body(posts):
    return {"data": {"children": [{"data": p} for p in posts]}}


def _post(pid, title, score=900, comments=300, hours=5, **kw):
    return {"id": pid, "title": title, "score": score, "num_comments": comments,
            "created_utc": TS - hours * 3600, "permalink": f"/r/personalfinance/comments/{pid}/x/", **kw}


TRENDS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel>
<item><title>mortgage rates</title><link>https://trends.google.com/x</link>
  <ht:approx_traffic>50,000+</ht:approx_traffic>
  <ht:news_item><ht:news_item_title>Mortgage rates fall to 6%</ht:news_item_title></ht:news_item></item>
<item><title>celebrity wedding</title><ht:approx_traffic>500K+</ht:approx_traffic>
  <ht:news_item><ht:news_item_title>Star marries</ht:news_item_title></ht:news_item></item>
<item><title>stimulus</title><ht:approx_traffic>20K+</ht:approx_traffic>
  <ht:news_item><ht:news_item_title>New tax refund rules for 2027</ht:news_item_title></ht:news_item></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Fed holds interest rates steady</title><link href="https://news.example/fed"/>
<updated>2026-12-13T08:00:00Z</updated></entry>
<entry><title>Old budget story</title><link href="https://news.example/old"/>
<updated>2026-11-01T08:00:00Z</updated></entry>
</feed>"""


def _enable_trends(cfg, subs=("personalfinance",), feeds=()):
    t = cfg.data["ideas"]["trends"]
    t["enabled"] = True
    t["reddit"]["subreddits"] = list(subs)
    t["rss"]["feeds"] = list(feeds)


# ---------- trend sources ----------

def test_reddit_ranks_and_filters(cfg, fake):
    _enable_trends(cfg)
    cfg.data["ideas"]["trends"]["google_trends"]["enabled"] = False
    fake.add("GET", "reddit.com/r/personalfinance/hot.json", body=_reddit_body([
        _post("a", "Is a 401k match really free money?", score=2000, comments=900),
        _post("b", "Megathread", stickied=True),
        _post("c", "Low score question", score=10),
        _post("d", "Too old", hours=100),
        _post("e", "This coin is the next 100x, buy now", score=5000),  # fails compliance -> dropped
    ]))
    ranked, errors = trends.collect(cfg, NOW)
    assert errors == []
    assert [r["ref_id"] for r in ranked] == ["reddit:a"]
    assert ranked[0]["url"].startswith("https://www.reddit.com/r/personalfinance/")
    assert "User-Agent" in fake.calls[0]["headers"]


def test_google_trends_keeps_money_topics(cfg, fake):
    fake.add("GET", "trends.google.com/trending/rss", body=TRENDS_XML)
    got = trends.google_trends("US", terms=cfg["ideas"]["trends"]["finance_terms"], now=NOW)
    assert [g["title"] for g in got] == ["mortgage rates", "stimulus"]  # via its 'tax refund' headline
    assert got[0]["score"] > got[1]["score"]


def test_rss_atom_and_lookback(cfg, fake):
    fake.add("GET", "news.example/feed", body=ATOM)
    got = trends.rss("https://news.example/feed", terms=cfg["ideas"]["trends"]["finance_terms"],
                     lookback_hours=48, now=NOW)
    assert [g["title"] for g in got] == ["Fed holds interest rates steady"]


def test_source_errors_do_not_stop_ideas(cfg, queue, fake):
    _enable_trends(cfg)
    cfg._env.pop("YOUTUBE_API_KEY")
    fake.add("GET", "reddit.com", status=403, body={"error": 403})
    fake.add("GET", "trends.google.com", status=200, body=TRENDS_XML)
    result = ideas.find_ideas(cfg, queue, limit=3, now=NOW)
    assert any("reddit" in e for e in result["errors"])
    sources = [queue.get(j).data["source"] for j in result["created"]]
    assert sources[:2] == ["google_trends", "google_trends"] and sources[2] == "seed"


def test_find_ideas_mixes_videos_and_trends(cfg, queue, fake):
    _enable_trends(cfg)
    cfg.data["ideas"]["keywords"] = ["budgeting"]
    cfg.data["ideas"]["trends"]["google_trends"]["enabled"] = False
    cfg.data["ideas"]["trends"]["jobs_per_run"] = 1
    fake.add("GET", "/search", body={"items": [{"id": {"videoId": "v1"}}, {"id": {"videoId": "v2"}}]})
    fake.add("GET", "/videos", body={"items": [
        {"id": vid, "snippet": {"title": f"Short {vid}", "publishedAt": "2026-12-12T12:00:00Z"},
         "statistics": {"viewCount": "1000"}, "contentDetails": {"duration": "PT30S"}} for vid in ("v1", "v2")]})
    fake.add("GET", "reddit.com", body=_reddit_body([_post("a", "Should I pay off debt or invest first?")]))
    result = ideas.find_ideas(cfg, queue, limit=3, now=NOW)
    sources = sorted(queue.get(j).data["source"] for j in result["created"])
    assert sources == ["reddit", "youtube-trending", "youtube-trending"]
    report = ideas.write_report(result, cfg.workdir, NOW).read_text()
    assert "Money topics people are talking about" in report and "r/personalfinance" in report
    # the same Reddit thread is not queued twice
    assert "reddit:a" in queue.known_reference_ids()


# ---------- retries ----------

def test_get_retries_transient_errors(fake):
    fake.add("GET", "example.com", status=503)
    fake.add("GET", "example.com", status=200, body={"ok": True})
    assert http.request("GET", "https://example.com/x").json() == {"ok": True}


def test_post_is_not_retried(fake):
    fake.add("POST", "example.com", status=503)
    with pytest.raises(http.HttpError):
        http.request("POST", "https://example.com/x")
    assert len(fake.calls) == 1


# ---------- compliance addition ----------

def test_nfa_hedge_warns():
    found = compliance.check_text("Not financial advice, but this fund is a lock.")
    assert [f.rule for f in found] == ["nfa-hedge"] and not compliance.has_errors(found)


# ---------- retention lint ----------

GOOD = """# Compound interest

## Narration
[curious] Why does $200 a month beat a $50,000 raise?
Most people think you need a big salary to build wealth.
Here is the math. Put $200 a month into an index fund that averages 7% a year.
After 30 years you have put in $72,000, and the account is worth about $244,000.
The extra $172,000 is interest earning interest.
Start ten years later and you end up with less than half.
So the $200 a month wins because time does the heavy lifting, not the raise.
What would you do with an extra $200 a month?

## Scenes
1. Stickman holding a tiny coin.

## Sources
- SEC compound interest calculator
"""


def test_lint_good_script():
    r = scriptlint.lint(GOOD)
    assert r["hook"].startswith("Why does $200")
    assert r["score"] == 100, [n.text for n in r["notes"]]
    assert 70 <= r["words"] <= 120
    assert "Stickman" not in scriptlint.narration(GOOD)  # scenes are not narration
    assert "[curious]" not in scriptlint.narration(GOOD)


def test_lint_flags_weak_script():
    bad = ("Did you know that there are lots of different ways that people can think about saving money "
           "for later in life when they get older? Saving is good. You should save more. Thanks for watching.")
    rules = {n.rule for n in scriptlint.lint(bad)["notes"]}
    assert {"slow-hook", "cliche-opener", "too-short", "no-number", "no-comment-question", "filler"} <= rules


def test_lint_loop_back():
    no_loop = "## Narration\nWhy is rent so high? Landlords pay 7% mortgages now. Costs pass to tenants. Prices rose 20% since 2020. Would you buy instead?"
    assert "no-loop-back" in {n.rule for n in scriptlint.lint(no_loop)["notes"]}
    looped = no_loop.replace("Would you buy instead?", "That is why rent feels high. Would you buy instead?")
    assert "no-loop-back" not in {n.rule for n in scriptlint.lint(looped)["notes"]}


def test_lint_without_heading():
    text = "Title: x\n- scene one\nYour paycheck shrinks 3% a year to inflation. Here is why.\n"
    assert scriptlint.narration(text) == "Your paycheck shrinks 3% a year to inflation. Here is why."


# ---------- review digest ----------

def test_review_orders_blocked_first_then_score(cfg, queue):
    good = queue.create("Compound interest")
    good.path("script.md").write_text(GOOD)
    good.data["publish"] = {"title": "Why $200 beats a raise", "hashtags": ["#investing"]}
    good.set_status("scripted")
    weak = queue.create("Saving")
    weak.path("script.md").write_text("## Narration\nSaving is good. You should save more.\n")
    weak.data["publish"] = {"title": "Save more"}
    weak.set_status("scripted")
    blocked = queue.create("Pump")
    blocked.path("script.md").write_text("## Narration\nYou should buy $GME today, it is risk-free.\n")
    blocked.data["publish"] = {"title": "Buy this"}
    blocked.set_status("scripted")
    queue.create("still an idea")

    path, rows = review.write(cfg, queue, NOW)
    assert [r["job"].id for r in rows] == [blocked.id, good.id, weak.id]
    text = path.read_text()
    assert path.name == "2026-12-13.md"
    assert "BLOCKED by compliance" in text and "retention 100/100" in text
    assert f"python3 -m vidpipe approve {good.id}" in text
    assert "still-an-idea" not in text
