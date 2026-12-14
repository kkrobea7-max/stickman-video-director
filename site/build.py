#!/usr/bin/env python3
"""Build the calculator site into site/dist/ (stdlib only, no install step).

Every video the pipeline publishes leaves one record in site/videos/<code>.json
(``vidpipe site add``). This script turns those records into:

- ``/``            the bio-link landing: today's videos first, a box for the code
                   shown at the end of each video, the series and the calculators
- ``/<code>/``     one page per video, its numbers already filled in
- ``/<calc>/``     one page per calculator, with a short plain-English explainer
- ``/series/<s>/`` every video in a series

Pages are self-contained (CSS and JS inlined) so they open fast in the TikTok and
Instagram in-app browsers; the build fails if any page passes PAGE_BUDGET bytes.
Cloudflare Pages runs ``python3 site/build.py`` and serves ``site/dist``.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE_BUDGET = 100_000

CALCS = {
    "grow": {"name": "Grow", "title": "What your monthly savings grow to",
             "keys": {"monthly", "rate", "years", "lump", "inflation"},
             "about": ["Put in an amount every month, add a starting amount if you have one, and pick a yearly return. "
                       "The calculator compounds monthly and shows what you put in against the growth on top.",
                       "It also shows the answer in today's dollars, because a number 30 years away buys less than it looks."],
             "faq": [("What return should I use?", "There is no right answer. Long-run stock market averages are often quoted around 7% before inflation, but returns vary a lot and are never promised. Try a lower number too."),
                     ("Are fees and taxes included?", "No. Fees and taxes lower the real result, sometimes by a lot over decades.")]},
    "payoff": {"name": "Pay off", "title": "How long your credit card takes to pay off",
               "keys": {"amount", "rate", "payment", "extra"},
               "about": ["Enter the balance, the APR and what you pay each month. You get the months to zero and the interest you pay on the way, "
                         "and what an extra amount each month would save."],
               "faq": [("Why does it say never?", "If your payment is smaller than the interest added each month, the balance never goes down."),
                       ("Is this my real payoff date?", "It assumes no new charges and a fixed rate. Your statement's Minimum Payment Warning box shows your card's own numbers.")]},
    "loan": {"name": "Loan payment", "title": "What a loan really costs each month",
             "keys": {"amount", "rate", "years"},
             "about": ["For a car, personal loan or mortgage with a fixed rate: the monthly payment, and how much of everything you pay back is interest."],
             "faq": [("Does it include insurance or taxes?", "No. A mortgage payment usually adds property tax and insurance on top.")]},
    "inflation": {"name": "Today's dollars", "title": "What a future amount is worth today",
                  "keys": {"amount", "rate", "years"},
                  "about": ["A future amount buys less than the same number today. Enter the amount, the years and an inflation rate to see what it is really worth in today's money."],
                  "faq": [("What inflation rate should I use?", "Long-run US inflation has averaged roughly 3% a year, but it changes. Try a few rates.")]},
    "double": {"name": "Double", "title": "When your money (or debt) doubles",
               "keys": {"rate", "amount"},
               "about": ["The Rule of 72: divide 72 by the yearly rate to get roughly the years it takes to double. "
                         "It works on debt as well as savings. The exact figure is shown beside the estimate."],
               "faq": [("How accurate is the Rule of 72?", "Close for rates between about 4% and 15%. Above that it drifts, which is why the exact number is shown too.")]},
}


class BuildError(Exception):
    pass


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def load_config(root: Path) -> dict:
    return json.loads((root / "site.json").read_text(encoding="utf-8"))


def load_videos(root: Path, cfg: dict) -> list[dict]:
    vids, seen = [], set()
    for f in sorted((root / "videos").glob("*.json")):
        v = json.loads(f.read_text(encoding="utf-8"))
        where = f.name
        code = str(v.get("code", ""))
        if not re.fullmatch(r"\d{3,6}", code):
            raise BuildError(f"{where}: code must be 3 to 6 digits")
        if code in seen:
            raise BuildError(f"{where}: code {code} is used twice")
        seen.add(code)
        if v.get("calc") not in CALCS:
            raise BuildError(f"{where}: unknown calculator {v.get('calc')!r}")
        bad = set(v.get("inputs", {})) - CALCS[v["calc"]]["keys"]
        if bad:
            raise BuildError(f"{where}: inputs {sorted(bad)} don't belong to {v['calc']}")
        if not all(isinstance(x, (int, float)) for x in v.get("inputs", {}).values()):
            raise BuildError(f"{where}: inputs must be numbers")
        if v.get("series") and v["series"] not in cfg["series"]:
            raise BuildError(f"{where}: unknown series {v['series']!r}")
        if not v.get("title"):
            raise BuildError(f"{where}: missing title")
        date.fromisoformat(v.get("date", ""))
        vids.append(v)
    vids.sort(key=lambda v: (v["date"], int(v["code"])), reverse=True)
    return vids


def page(cfg: dict, assets: dict, *, title: str, desc: str, body: str, data: dict, path: str) -> str:
    canon = f'<link rel="canonical" href="{esc(cfg["base_url"].rstrip("/") + path)}">' if cfg.get("base_url") else ""
    beacon = ""
    if cfg.get("cloudflare_analytics_token"):
        beacon = ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                  f"data-cf-beacon='{esc(json.dumps({'token': cfg['cloudflare_analytics_token']}))}'></script>")
    nl = ""
    if cfg.get("newsletter_url"):
        nl = f'<div class="nl"><b>{esc(cfg["newsletter_text"])}</b> <a href="{esc(cfg["newsletter_url"])}">Get it free</a></div>'
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{canon}
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<style>{assets['css']}</style></head><body><main>
{'' if path == '/' else f'<header><a href="/">{esc(cfg["name"])}</a></header>'}
{body}
{nl}
<footer>{esc(cfg['disclaimer'])}</footer>
</main>
<script id="page" type="application/json">{blob}</script>
<script>{assets['calc']}</script><script>{assets['app']}</script>{beacon}
</body></html>
"""


def vid_card(v: dict, cfg: dict) -> str:
    series = cfg["series"].get(v.get("series", ""), "")
    meta = " · ".join(x for x in [f"Code {v['code']}", series, CALCS[v["calc"]]["name"]] if x)
    return f'<a class="vid" href="/{esc(v["code"])}/"><b>{esc(v["title"])}</b><small>{esc(meta)}</small></a>'


def calc_grid() -> str:
    return '<div class="grid">' + "".join(
        f'<a href="/{k}/">{esc(c["name"])}<small>{esc(c["title"])}</small></a>' for k, c in CALCS.items()) + "</div>"


def build(root: Path = ROOT, out: Path | None = None) -> dict:
    out = out or root / "dist"
    cfg = load_config(root)
    vids = load_videos(root, cfg)
    assets = {k: (root / "src" / f).read_text(encoding="utf-8") for k, f in
              (("css", "style.css"), ("calc", "calc.js"), ("app", "app.js"))}
    if out.exists():
        shutil.rmtree(out)
    pages: dict[str, str] = {}
    codes = [v["code"] for v in vids]

    today, earlier = vids[:3], vids[3:12]
    body = [f"<h1>{esc(cfg['name'])}</h1><p class=\"sub\">{esc(cfg['tagline'])}</p>",
            '<form id="go"><input id="code" inputmode="numeric" autocomplete="off" placeholder="Code from the video" aria-label="Code from the video">'
            '<button>Go</button></form><p class="note" id="code-msg"></p>']
    if today:
        body.append('<h2>Latest videos</h2><div class="vids">' + "".join(vid_card(v, cfg) for v in today) + "</div>")
    body.append("<h2>Calculators</h2>" + calc_grid())
    if earlier:
        body.append('<h2>Earlier videos</h2><div class="vids">' + "".join(vid_card(v, cfg) for v in earlier) + "</div>")
    used = [s for s in cfg["series"] if any(v.get("series") == s for v in vids)]
    if used:
        body.append("<h2>Series</h2><div class=\"grid\">" + "".join(
            f'<a href="/series/{s}/">{esc(cfg["series"][s])}</a>' for s in used) + "</div>")
    pages["index.html"] = page(cfg, assets, title=cfg["name"], desc=cfg["tagline"], body="\n".join(body),
                               data={"codes": codes}, path="/")

    for k, c in CALCS.items():
        faq = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in c["faq"])
        b = (f"<h1>{esc(c['title'])}</h1><section id=\"calc\"></section>"
             f"<h2>How it works</h2><div class=\"prose\">{''.join(f'<p>{esc(p)}</p>' for p in c['about'])}{faq}</div>"
             "<h2>Other calculators</h2>" + calc_grid())
        pages[f"{k}/index.html"] = page(cfg, assets, title=f"{c['title']} | {cfg['name']}", desc=c["about"][0],
                                        body=b, data={"calc": k}, path=f"/{k}/")

    for v in vids:
        c = CALCS[v["calc"]]
        src = "".join(f"<li>{esc(s)}</li>" for s in v.get("sources", []))
        links = "".join(f'<a href="{esc(u)}">Watch on {esc(p.capitalize())}</a> ' for p, u in v.get("links", {}).items()
                        if str(u).startswith("https://"))
        series = cfg["series"].get(v.get("series", ""))
        b = (f'<span class="chip">Code {esc(v["code"])}</span><h1>{esc(v["title"])}</h1>'
             + (f'<p class="sub">{esc(v["hook"])}</p>' if v.get("hook") else "")
             + '<section id="calc"></section>'
             + (f'<p class="note">{links}</p>' if links else "")
             + (f'<h2>Where the numbers come from</h2><ul class="src">{src}</ul>' if src else "")
             + (f'<p class="note">Part of <a href="/series/{esc(v["series"])}/">{esc(series)}</a>.</p>' if series else "")
             + "<h2>More calculators</h2>" + calc_grid())
        pages[f"{v['code']}/index.html"] = page(cfg, assets, title=f"{v['title']} | {cfg['name']}",
                                                desc=f"The calculator from the video: {c['title'].lower()}.", body=b,
                                                data={"calc": v["calc"], "inputs": v.get("inputs", {}), "code": v["code"]},
                                                path=f"/{v['code']}/")

    for s in used:
        sv = [v for v in vids if v.get("series") == s]
        b = f"<h1>{esc(cfg['series'][s])}</h1><div class=\"vids\">" + "".join(vid_card(v, cfg) for v in sv) + "</div>"
        pages[f"series/{s}/index.html"] = page(cfg, assets, title=f"{cfg['series'][s]} | {cfg['name']}",
                                               desc=f"Every {cfg['series'][s]} video and its calculator.", body=b,
                                               data={}, path=f"/series/{s}/")

    pages["404.html"] = page(cfg, assets, title=f"Not found | {cfg['name']}", desc=cfg["tagline"],
                             body='<h1>That page isn\'t here</h1><p>Type the code from the end of the video:</p>'
                                  '<form id="go"><input id="code" inputmode="numeric" placeholder="Code from the video" aria-label="Code from the video">'
                                  '<button>Go</button></form><p class="note" id="code-msg"></p>' + calc_grid(),
                             data={"codes": codes}, path="/404")

    over = {p: len(h.encode()) for p, h in pages.items() if len(h.encode()) > PAGE_BUDGET}
    if over:
        raise BuildError(f"pages over the {PAGE_BUDGET:,}-byte budget: {over}")
    for p, h in pages.items():
        f = out / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(h, encoding="utf-8")
    (out / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
                                  "  Cache-Control: public, max-age=300\n", encoding="utf-8")
    if cfg.get("base_url"):
        base = cfg["base_url"].rstrip("/")
        urls = ["/"] + [f"/{k}/" for k in CALCS] + [f"/{v['code']}/" for v in vids] + [f"/series/{s}/" for s in used]
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<url><loc>{esc(base + u)}</loc></url>" for u in urls) + "</urlset>\n", encoding="utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    return {"pages": len(pages), "videos": len(vids), "largest": max(len(h.encode()) for h in pages.values())}


if __name__ == "__main__":
    try:
        print(json.dumps(build()))
    except (BuildError, ValueError) as err:
        print(f"build failed: {err}", file=sys.stderr)
        sys.exit(1)
