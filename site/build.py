#!/usr/bin/env python3
"""Build My Money Maths into site/dist/ (Python standard library only).

Pages: the home page, one page per calculator (catalog.py), about, privacy and 404,
plus sitemap and robots when ``base_url`` is set. JavaScript and CSS are separate,
content-hashed files, so the site runs under a strict Content-Security-Policy with no
inline code at all; ``_headers`` sets that policy and the other security headers.
Cloudflare Pages runs ``python3 site/build.py`` and serves ``site/dist``.
"""

from __future__ import annotations

import hashlib
import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import catalog  # noqa: E402

PAGE_BUDGET = 60_000        # bytes of HTML per page; assets are cached separately
NAV = (("/credit-card-payoff/", "Credit card"), ("/debt-payoff-planner/", "Debt planner"),
       ("/compound-interest/", "Compound interest"), ("/mortgage/", "Mortgage"), ("/#all", "All calculators"))
SUFFIX = {"%": "%", "yrs": "years", "mo": "months"}
LOGO = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#0b7a4b"/>'
        '<path d="M7 22l6-6 4 4 8-9" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M20 11h5v5" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')


class BuildError(Exception):
    pass


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def data_block(kind: str, obj) -> str:
    """A non-executed JSON block. '<' is escaped so no value can close the tag."""
    blob = json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="{kind}"{" id=page" if kind == "application/json" else ""}>{blob}</script>'


def csp(cfg) -> str:
    beacon = bool(cfg.get("cloudflare_analytics_token"))
    return "; ".join([
        "default-src 'none'",
        "script-src 'self'" + (" https://static.cloudflareinsights.com" if beacon else ""),
        "style-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self'" + (" https://cloudflareinsights.com" if beacon else ""),
        "font-src 'self'",
        "manifest-src 'self'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
        "upgrade-insecure-requests",
    ])


def headers(cfg) -> str:
    return "\n".join([
        "/*",
        f"  Content-Security-Policy: {csp(cfg)}",
        "  Strict-Transport-Security: max-age=31536000; includeSubDomains",
        "  X-Content-Type-Options: nosniff",
        "  X-Frame-Options: DENY",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
        "  Cross-Origin-Opener-Policy: same-origin",
        "  Cache-Control: public, max-age=600",
        "/assets/*",
        "  Cache-Control: public, max-age=31536000, immutable",
        "",
    ])


def page(cfg, assets, *, title, desc, body, data, path, crumbs=(), ld=None) -> str:
    base = cfg.get("base_url", "").rstrip("/")
    canon = f'<link rel="canonical" href="{esc(base + path)}">' if base else ""
    beacon = ""
    if cfg.get("cloudflare_analytics_token"):
        beacon = ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                  f'data-cf-beacon="{esc(json.dumps({"token": cfg["cloudflare_analytics_token"]}))}"></script>')
    nav = "".join(f'<a href="{u}"{" aria-current=page" if path == u else ""}>{esc(t)}</a>' for u, t in NAV)
    bc = ""
    if crumbs:
        bc = '<nav class="bc" aria-label="Breadcrumb"><a href="/">Home</a>' + "".join(
            f' › <a href="{esc(u)}">{esc(t)}</a>' for u, t in crumbs) + "</nav>"
    nl = ""
    if cfg.get("newsletter_url") and data.get("type") == "calc":
        nl = f'<div class="nl"><b>{esc(cfg["newsletter_text"])}</b> <a href="{esc(cfg["newsletter_url"])}" rel="noopener">Get it free</a></div>'
    scripts = "".join(f'<script defer src="/assets/{assets[s]}"></script>' for s in ("calcs", "app"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{canon}
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:type" content="website"><meta property="og:site_name" content="{esc(cfg['name'])}">
<meta name="theme-color" content="#0b7a4b"><link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/{assets['css']}">{scripts}{beacon}</head><body>
<a class="skip" href="#main">Skip to the calculator</a>
<header class="top"><div><a class="logo" href="/">{LOGO}{esc(cfg['name'])}</a><button type="button" id="menu-btn" aria-expanded="false" aria-controls="nav">Menu</button><nav id="nav" aria-label="Main">{nav}</nav></div></header>
<main id="main">{bc}
{body}
{nl}
</main>
<footer><div><p>{esc(cfg['disclaimer'])}</p><p><a href="/about/">About</a> · <a href="/privacy/">Privacy</a> · <a href="/#all">All calculators</a></p></div></footer>
{data_block("application/json", data)}{data_block("application/ld+json", ld) if ld else ""}
</body></html>
"""


def field_html(f) -> str:
    k, label = f["k"], f["label"]
    if f["kind"] == "debts":
        return (f'<fieldset class="fld debts"><legend class="flab">{esc(label)}</legend><div id="debt-rows"></div>'
                '<button type="button" class="ghost" id="add-debt">Add a debt</button></fieldset>')
    if f["kind"] == "select":
        opts = "".join(f'<option value="{esc(v)}"{" selected" if v == f["d"] else ""}>{esc(t)}</option>' for v, t in f["opts"])
        return f'<div class="fld"><label for="i-{k}">{esc(label)}</label><select id="i-{k}" name="{k}">{opts}</select></div>'
    unit = f.get("unit", "")
    pre = '<span aria-hidden="true">$</span>' if unit == "$" else ""
    post = f'<span aria-hidden="true">{esc(SUFFIX[unit])}</span>' if unit in SUFFIX else ""
    return (f'<div class="fld"><label for="i-{k}">{esc(label)}</label><div class="inp">{pre}'
            f'<input id="i-{k}" name="{k}" type="text" inputmode="decimal" autocomplete="off" maxlength="14" value="{esc(f["d"])}">{post}</div>'
            f'<input type="range" id="r-{k}" min="{f["lo"]}" max="{f["hi"]}" step="{f["step"]}" value="{esc(f["d"])}" aria-label="{esc(label)} slider"></div>')


def calc_body(c) -> str:
    fields = "".join(field_html(f) for f in c["fields"])
    about = "".join(f"<p>{esc(p)}</p>" for p in c["about"])
    faq = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in c["faq"])
    related = [x for x in catalog.CALCS if x["group"] == c["group"] and x["slug"] != c["slug"]][:4]
    if len(related) < 3:
        related += [x for x in catalog.CALCS if x["group"] != c["group"]][: 3 - len(related)]
    return f"""<h1>{esc(c['title'])}</h1><p class="sub">{esc(c['short'])}.</p>
<div class="work">
<form id="calc" class="inputs" novalidate autocomplete="off">{fields}</form>
<section class="result" aria-labelledby="lead">
<div class="lead" id="lead">Your answer</div>
<output class="big" id="big" for="calc" aria-live="polite">–</output>
<p id="sub"></p>
<noscript><p>Turn on JavaScript to see your answer. The formula is below.</p></noscript>
<div id="rows"></div>
<p class="note" id="note" hidden></p>
<figure id="chart" hidden><div class="legend" id="legend"></div><svg id="chart-svg" role="img" aria-label="Chart of the result over time"></svg><div id="tip" hidden></div></figure>
<div class="act"><button type="button" id="share">Share my numbers</button><button type="button" class="ghost" id="reset">Reset</button><span id="msg" role="status"></span></div>
</section>
</div>
<details id="table-box" class="panel" hidden><summary id="table-title">Year by year</summary><div class="act"><button type="button" class="ghost" id="csv">Download CSV</button></div><div class="tscroll"><table id="tbl"></table></div></details>
<div class="prose"><h2>How it works</h2>{about}<h2>The formula</h2><p class="formula">{esc(c['formula'])}</p>
{"<h2>Questions</h2>" + faq if faq else ""}</div>
<h2>Related calculators</h2>{cards(related)}"""


def cards(items) -> str:
    return '<div class="cards">' + "".join(
        f'<a href="/{esc(c["slug"])}/"><b>{esc(c["name"])}</b><small>{esc(c["short"])}</small></a>' for c in items) + "</div>"


def check(calcs) -> None:
    slugs = [c["slug"] for c in calcs]
    if len(set(slugs)) != len(slugs):
        raise BuildError("duplicate calculator slugs")
    for c in calcs:
        if c["group"] not in catalog.GROUPS:
            raise BuildError(f"{c['slug']}: unknown group {c['group']}")
        keys = [f["k"] for f in c["fields"]]
        if len(set(keys)) != len(keys) or "d" in keys:
            raise BuildError(f"{c['slug']}: field keys must be unique and not 'd'")
        for f in c["fields"]:
            if f["kind"] == "num" and not (f["lo"] <= f["d"] <= f.get("cap", f["hi"] * 100) and f["lo"] < f["hi"]):
                raise BuildError(f"{c['slug']}.{f['k']}: default outside its range")
            if f["kind"] == "select" and f["d"] not in [v for v, _ in f["opts"]]:
                raise BuildError(f"{c['slug']}.{f['k']}: default is not an option")


def hashed(name: str, text: str) -> str:
    stem, ext = name.rsplit(".", 1)
    return f"{stem}.{hashlib.sha256(text.encode()).hexdigest()[:10]}.{ext}"


def build(root: Path = ROOT, out: Path | None = None) -> dict:
    out = out or root / "dist"
    cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
    calcs = catalog.CALCS
    check(calcs)
    src = {n: (root / "src" / n).read_text(encoding="utf-8") for n in ("calcs.js", "app.js", "style.css")}
    files = {"calcs": hashed("calcs.js", src["calcs.js"]), "app": hashed("app.js", src["app.js"]), "css": hashed("style.css", src["style.css"])}

    pages: dict[str, str] = {}
    for c in calcs:
        data = {"type": "calc", "run": c["run"], "fields": c["fields"]}
        ld = None
        if c["faq"]:
            ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in c["faq"]]}
        pages[f"{c['slug']}/index.html"] = page(cfg, files, title=f"{c['title']} | {cfg['name']}", desc=f"{c['short']}. Free, no sign-up, and nothing you type leaves your device.",
                                               body=calc_body(c), data=data, path=f"/{c['slug']}/", crumbs=[(f"/#{c['group']}", catalog.GROUPS[c["group"]])], ld=ld)

    top = [c for c in calcs if c["slug"] in ("credit-card-payoff", "debt-payoff-planner", "compound-interest", "mortgage")]
    groups = "".join(f'<h2 id="{g}">{esc(name)}</h2>{cards([c for c in calcs if c["group"] == g])}' for g, name in catalog.GROUPS.items())
    hero_chart = ('<svg viewBox="0 0 320 200" aria-hidden="true"><path d="M10 40 C 90 60 150 120 310 190" fill="none" stroke="#ff6b5e" stroke-width="5" stroke-linecap="round"/>'
                  '<path d="M10 190 C 120 185 220 150 310 20" fill="none" stroke="#3ccf8a" stroke-width="5" stroke-linecap="round"/></svg>')
    home = f"""<section class="hero"><div><h1>Do the money maths before you decide.</h1><p class="sub">{esc(cfg['tagline'])}</p>{cards(top)}</div>{hero_chart}</section>
<div id="all">{groups}</div>"""
    pages["index.html"] = page(cfg, files, title=f"{cfg['name']}: free money calculators with the maths shown", desc=cfg["tagline"], body=home, data={"type": "home"}, path="/")
    pages["about/index.html"] = page(cfg, files, title=f"About {cfg['name']}", desc=f"What {cfg['name']} is and how its answers are checked.", path="/about/", data={"type": "info"},
                                     body=f"""<div class="prose"><h1>About {esc(cfg['name'])}</h1><p>{esc(cfg['tagline'])}</p>
<p>Every calculator shows its formula. The maths is tested against worked examples and known answers before each release, and the same engine checks the numbers in our videos.</p>
<p>Answers are estimates for information only. They are not financial advice, and they can't know your full situation.</p></div>""")
    pages["privacy/index.html"] = page(cfg, files, title=f"Privacy | {cfg['name']}", desc="Nothing you type leaves your device.", path="/privacy/", data={"type": "info"},
                                       body=f"""<div class="prose"><h1>Privacy</h1><p>Every calculation runs in your browser. Nothing you type is sent to us or anyone else, and there are no accounts.</p>
<p>When you press Share, your numbers go into the link itself, so anyone you send it to sees them. Your debt names are included too; leave them generic if you'd rather.</p>
{"<p>We count page visits with Cloudflare Web Analytics, which uses no cookies and doesn't track you across sites.</p>" if cfg.get("cloudflare_analytics_token") else "<p>There are no cookies and no tracking.</p>"}</div>""")
    pages["404.html"] = page(cfg, files, title=f"Page not found | {cfg['name']}", desc="That page doesn't exist.", path="/404", data={"type": "info"},
                             body=f'<h1>That page doesn\'t exist.</h1><p class="sub">Try one of these.</p>{cards(calcs)}')

    over = {p: len(h.encode()) for p, h in pages.items() if len(h.encode()) > PAGE_BUDGET}
    if over:
        raise BuildError(f"pages over the {PAGE_BUDGET:,}-byte budget: {over}")
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    for key, name in (("calcs", "calcs.js"), ("app", "app.js"), ("css", "style.css")):
        (out / "assets" / files[key]).write_text(src[name], encoding="utf-8")
    for p, h in pages.items():
        f = out / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(h, encoding="utf-8")
    (out / "favicon.svg").write_text(LOGO.replace(' aria-hidden="true"', ' xmlns="http://www.w3.org/2000/svg"'), encoding="utf-8")
    (out / "_headers").write_text(headers(cfg), encoding="utf-8")
    (out / "_redirects").write_text("/finance/* /:splat 301\n", encoding="utf-8")   # addresses from the first version
    base = cfg.get("base_url", "").rstrip("/")
    if base:
        urls = sorted("/" + p[: -len("index.html")] for p in pages if p.endswith("index.html"))
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<url><loc>{esc(base + u)}</loc></url>" for u in urls) + "</urlset>\n", encoding="utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    sizes = [len(h.encode()) for h in pages.values()]
    return {"pages": len(pages), "calculators": len(calcs), "largest": max(sizes)}


if __name__ == "__main__":
    try:
        print(json.dumps(build()))
    except BuildError as err:
        print(f"build failed: {err}", file=sys.stderr)
        sys.exit(1)
