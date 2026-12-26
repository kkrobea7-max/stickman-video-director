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
# The mark: a division sign set on an ink square, its bar in the accent. Colours come from the
# stylesheet's tokens through the classes; the favicon gets fixed colours because it has no stylesheet.
LOGO = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect class="m-bg" width="32" height="32"/>'
        '<rect class="m-ac" x="7" y="14.5" width="18" height="3"/>'
        '<circle class="m-fg" cx="16" cy="9" r="2.5"/><circle class="m-fg" cx="16" cy="23" r="2.5"/></svg>')
FAVICON = (LOGO.replace(' aria-hidden="true"', ' xmlns="http://www.w3.org/2000/svg"')
           .replace('class="m-bg"', 'fill="#0b1118"').replace('class="m-ac"', 'fill="#a0306a"').replace('class="m-fg"', 'fill="#e8ecf0"'))
FONTS = ("hanken-grotesk.woff2", "newsreader.woff2", "plex-mono-400.woff2", "plex-mono-500.woff2")
PRELOAD = ("newsreader.woff2", "hanken-grotesk.woff2", "plex-mono-500.woff2")   # the faces on the first screen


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
        # No script may turn a string into markup. The analytics script isn't ours to promise for.
        *([] if beacon else ["require-trusted-types-for 'script'", "trusted-types 'none'"]),
    ])


def headers(cfg) -> str:
    return "\n".join([
        "/*",
        f"  Content-Security-Policy: {csp(cfg)}",
        "  Strict-Transport-Security: max-age=31536000; includeSubDomains",
        "  X-Content-Type-Options: nosniff",
        "  X-Frame-Options: DENY",
        "  Referrer-Policy: strict-origin",
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
        "  Cross-Origin-Opener-Policy: same-origin",
        "  Cache-Control: public, max-age=600",
        "/assets/*",
        "  Cache-Control: public, max-age=31536000, immutable",
        "",
    ])


def page(cfg, assets, *, title, desc, body, data, path, crumbs=(), ld=None, after="") -> str:
    base = cfg.get("base_url", "").rstrip("/")
    canon = f'<link rel="canonical" href="{esc(base + path)}"><meta property="og:url" content="{esc(base + path)}">' if base else ""
    if base:   # the picture chat apps and social sites show beside a link; it needs a full address
        canon += (f'<meta property="og:image" content="{esc(base)}/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
                  f'<meta property="og:image:alt" content="{esc(cfg["name"])}: do the money maths before you decide."><meta name="twitter:card" content="summary_large_image">')
    if path == "/404":
        canon = '<meta name="robots" content="noindex">'
    beacon = ""
    if cfg.get("cloudflare_analytics_token"):
        beacon = ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                  f'data-cf-beacon="{esc(json.dumps({"token": cfg["cloudflare_analytics_token"]}))}"></script>')
    nav = "".join(f'<a href="{u}"{" aria-current=page" if path == u else ""}>{esc(t)}</a>' for u, t in NAV)
    bc = ""
    if crumbs:
        bc = '<nav class="bc" aria-label="Breadcrumb"><a href="/">Home</a>' + "".join(
            f' / <a href="{esc(u)}">{esc(t)}</a>' for u, t in crumbs) + "</nav>"
    nl = ""
    if cfg.get("newsletter_url") and data.get("type") == "calc":
        nl = f'<div class="nl"><b>{esc(cfg["newsletter_text"])}</b> <a href="{esc(cfg["newsletter_url"])}" rel="noopener">Get it free</a></div>'
    scripts = "".join(f'<script defer src="/assets/{assets[s]}"></script>' for s in ("calcs", "app"))
    preload = "".join(f'<link rel="preload" href="/assets/fonts/{assets[f]}" as="font" type="font/woff2" crossorigin>' for f in PRELOAD)
    home = ' class="home"' if data.get("type") == "home" else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{canon}
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:type" content="website"><meta property="og:site_name" content="{esc(cfg['name'])}">
<meta name="theme-color" content="#c8ced5" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0b1118" media="(prefers-color-scheme: dark)"><link rel="icon" href="/favicon.svg" type="image/svg+xml">
{preload}<link rel="stylesheet" href="/assets/{assets['css']}">{scripts}{beacon}</head><body{home}>
<a class="skip" href="#main">Skip to the content</a>
<header class="top"><div><a class="logo" href="/">{LOGO}{esc(cfg['name'])}</a><button type="button" id="menu-btn" aria-expanded="false" aria-controls="nav">Menu</button><nav id="nav" aria-label="Main">{nav}</nav></div></header>
<main id="main">{bc}
{body}
{nl}
</main>{after}
<footer><div><p>{esc(cfg['disclaimer'])}</p><ul><li><a href="/about/">About</a></li><li><a href="/privacy/">Privacy</a></li><li><a href="/#all">All calculators</a></li></ul></div></footer>
{data_block("application/json", data)}{data_block("application/ld+json", {"@context": "https://schema.org", "@graph": ld}) if ld else ""}
</body></html>
"""


def field_html(f) -> str:
    k, label = f["k"], f["label"]
    if f["kind"] == "debts":
        # The opening rows, so the page doesn't jump when app.js swaps in its own identical ones.
        cells = lambda row: "".join(f'<label class="dcell"><span>{t}</span><input type="text" value="{esc(f"{v:,}" if t.endswith("($)") else v)}"></label>'
                                    for t, v in zip(("Name", "Balance ($)", "Rate (%)", "Minimum ($)"), row))
        rows = "".join(f'<div class="drow">{cells(row)}<button type="button" class="ghost del">Remove</button></div>' for row in f["d"])
        return (f'<fieldset class="fld debts"><legend class="flab">{esc(label)}</legend><div id="debt-rows">{rows}</div>'
                '<button type="button" class="ghost" id="add-debt">Add a debt</button></fieldset>')
    if f["kind"] == "select":
        opts = "".join(f'<option value="{esc(v)}"{" selected" if v == f["d"] else ""}>{esc(t)}</option>' for v, t in f["opts"])
        return f'<div class="fld"><label for="i-{k}">{esc(label)}</label><select id="i-{k}" name="{k}">{opts}</select></div>'
    unit = f.get("unit", "")
    shown = f"{f['d']:,}" if unit == "$" else f["d"]
    pre = '<span aria-hidden="true">$</span>' if unit == "$" else ""
    post = f'<span aria-hidden="true">{esc(SUFFIX[unit])}</span>' if unit in SUFFIX else ""
    return (f'<div class="fld"><label for="i-{k}">{esc(label)}</label><div class="inp">{pre}'
            f'<input id="i-{k}" name="{k}" type="text" inputmode="decimal" autocomplete="off" maxlength="14" value="{esc(shown)}">{post}</div>'
            f'<input type="range" id="r-{k}" min="{f["lo"]}" max="{f["hi"]}" step="{f["step"]}" value="{esc(f["d"])}" aria-label="{esc(label)} slider"></div>')


def answers() -> dict:
    """What each calculator says for its default numbers, written by defaults.js."""
    return json.loads((ROOT / "defaults.json").read_text(encoding="utf-8"))


def calc_body(c) -> str:
    fields = "".join(field_html(f) for f in c["fields"])
    a = answers()[c["slug"]]   # the answer to the numbers the page opens with
    about = "".join(f"<p>{esc(p)}</p>" for p in c["about"])
    faq = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in c["faq"])
    related = [x for x in catalog.CALCS if x["group"] == c["group"] and x["slug"] != c["slug"]][:4]
    if len(related) < 3:
        related += [x for x in catalog.CALCS if x["group"] != c["group"]][: 3 - len(related)]
    return f"""<h1>{esc(c['title'])}</h1><p class="sub">{esc(c['short'])}.</p>
<div class="work">
<form id="calc" class="inputs" novalidate autocomplete="off">{fields}</form>
<section class="result" aria-labelledby="lead">
<div class="lead" id="lead">{esc(a['lead'])}</div>
<output class="big{' t-' + a['tone'] if a['tone'] else ''}" id="big" for="calc" aria-live="polite" tabindex="-1">{esc(a['big'])}</output>
<p id="sub">{esc(a['sub'])}</p>
<noscript><p>This is the answer for the numbers shown. Turn on JavaScript to use your own.</p></noscript>
<div id="rows"></div>
<p class="note" id="note"{"" if a['note'] else " hidden"}>{esc(a['note'])}</p>
<figure id="chart" hidden><div class="legend" id="legend"></div><svg id="chart-svg" role="img" aria-label="Chart of the result over time"></svg><div id="tip" hidden></div></figure>
<div class="act"><button type="button" id="share">Share my numbers</button><button type="button" class="ghost" id="reset">Reset</button><span id="msg" role="status"></span></div>
</section>
</div>
<button type="button" id="peek" hidden aria-hidden="true" tabindex="-1"><span id="peek-lead"></span><b id="peek-big"></b></button>
<details id="table-box" class="panel" hidden><summary id="table-title">Year by year</summary><div class="act"><button type="button" class="ghost" id="csv">Download CSV</button></div><div class="tscroll" tabindex="0" role="region" aria-labelledby="table-title"><table id="tbl"></table></div></details>
<div class="prose"><section class="group"><h2>How it works</h2><div>{about}</div></section>
<section class="group"><h2>The formula</h2><div><p class="formula">{esc(c['formula'])}</p></div></section>
{'<section class="group"><h2>Questions</h2><div>' + faq + '</div></section>' if faq else ""}</div>
<section class="rel" aria-labelledby="rel-h"><h2 id="rel-h">Related calculators</h2>{cards(related)}</section>"""


def cards(items) -> str:
    """A ruled index: one row per calculator, its name and what it answers."""
    return '<ul class="index">' + "".join(
        f'<li><a href="/{esc(c["slug"])}/"><b>{esc(c["name"])}</b><small>{esc(c["short"])}</small></a></li>' for c in items) + "</ul>"


def money(x: float) -> str:
    return f"${x:,.0f}"


def span(months: int) -> str:
    y, m = divmod(int(months), 12)
    return " ".join(p for p in (f"{y} yr" if y else "", f"{m} mo" if m else "") if p) or "0 mo"


def payoff_sheet() -> str:
    """The home page's printed sheet: a worked credit card payoff, computed by the video
    pipeline's own maths (pipeline/vidpipe/calc.py), with the row the calculator opens on picked out."""
    sys.path.insert(0, str(ROOT.parent / "pipeline"))
    from vidpipe.calc import payoff  # noqa: E402
    cc = next(c for c in catalog.CALCS if c["slug"] == "credit-card-payoff")
    d = {f["k"]: f["d"] for f in cc["fields"]}
    pick = d["payment"] + d["extra"]
    rows = ""
    for pay in sorted({110, d["payment"], 200, pick, 300, 400}):
        r = payoff(d["balance"], d["apr"], pay)
        rows += (f'<tr{" class=pick" if pay == pick else ""}><td>{money(pay)}</td><td>{span(r["months"])}</td>'
                 f'<td>{money(r["interest"])}</td><td>{money(d["balance"] + r["interest"])}</td></tr>')
    return f"""<div class="sheet"><div class="sheet-head"><h2>A {money(d['balance'])} card at {d['apr']:g}% APR</h2><p>Paying it off</p></div>
<div class="tscroll" tabindex="0" role="region" aria-label="Payoff by monthly payment"><table><thead><tr><th scope="col">Each month</th><th scope="col">Debt-free in</th><th scope="col">Interest</th><th scope="col">You pay in all</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<div class="sheet-foot"><span>No new spending, rate fixed.</span><a href="/credit-card-payoff/">Use your own numbers</a></div></div>"""


def checks_band() -> str:
    """Known answers from vectors.json, the same file the tests check every calculator against."""
    v = json.loads((ROOT / "vectors.json").read_text(encoding="utf-8"))
    n = len(v["engine"]) + len(v["calculators"]) + len(v["debts"])
    calc = {x["run"]: x for x in reversed(v["calculators"])}
    g, m, p, d = calc["grow"], calc["mortgage"], calc["payoff"], calc["double"]
    items = [
        (f"{money(g['in']['monthly'])} a month at {g['in']['rate']:g}% for {g['in']['years']} years", money(g["out"]["value"])),
        (f"A {money(p['in']['balance'])} card at {p['in']['apr']:g}%, paying {money(p['in']['payment'])} a month", f"{p['out']['months']} months"),
        (f"A {money(m['in']['price'])} home, {m['in']['down']:g}% down, {m['in']['rate']:g}% over {m['in']['years']} years", f"${m['out']['payment']:,.2f}"),
        (f"{money(d['in']['amount'])} at {d['in']['rate']:g}% doubles in", f"{d['out']['years']:g} years"),
    ]
    lis = "".join(f"<li><span>{esc(a)}</span><b>{esc(b)}</b></li>" for a, b in items)
    return f"""<section class="band" aria-labelledby="checks-h"><div><div><h2 id="checks-h">Every answer shows its working.</h2>
<p>Each calculator prints its formula. Before each release the maths is checked against {n} known answers, and the same engine checks the numbers in our videos.</p></div>
<ul class="checks">{lis}</ul></div></section>"""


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
            if f["kind"] == "num" and not (f["min"] <= f["lo"] <= f["d"] <= f["cap"] and f["lo"] < f["hi"] <= f["cap"]):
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
    fonts = {f: (root / "fonts" / f).read_bytes() for f in FONTS}
    files = {f: hashed(f, hashlib.sha256(b).hexdigest()) for f, b in fonts.items()}
    for f in FONTS:   # point the stylesheet at the hashed font names, so they can be cached for a year
        if f"url(fonts/{f})" not in src["style.css"]:
            raise BuildError(f"style.css does not load fonts/{f}")
        src["style.css"] = src["style.css"].replace(f"url(fonts/{f})", f"url(fonts/{files[f]})")
    files |= {"calcs": hashed("calcs.js", src["calcs.js"]), "app": hashed("app.js", src["app.js"]), "css": hashed("style.css", src["style.css"])}

    pages: dict[str, str] = {}
    for c in calcs:
        data = {"type": "calc", "run": c["run"], "fields": c["fields"]}
        url = cfg.get("base_url", "").rstrip("/") + f"/{c['slug']}/"
        ld = [{"@type": "WebApplication", "name": c["title"], "description": c["short"], "url": url, "applicationCategory": "FinanceApplication",
               "operatingSystem": "Any", "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
               "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}},
              {"@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Home", "item": url[: -len(c["slug"]) - 1]},
                  {"@type": "ListItem", "position": 2, "name": c["name"], "item": url}]}]
        if c["faq"]:
            ld.append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in c["faq"]]})
        pages[f"{c['slug']}/index.html"] = page(cfg, files, title=f"{c['title']} | {cfg['name']}", desc=f"{c['short']}. Free, no sign-up, and nothing you type leaves your device.",
                                               body=calc_body(c), data=data, path=f"/{c['slug']}/", crumbs=[(f"/#{c['group']}", catalog.GROUPS[c["group"]])], ld=ld)

    top = [c for c in calcs if c["slug"] in ("credit-card-payoff", "debt-payoff-planner", "compound-interest", "mortgage")]
    groups = "".join(f'<div class="group"><h3 id="{g}">{esc(name)}</h3>{cards([c for c in calcs if c["group"] == g])}</div>' for g, name in catalog.GROUPS.items())
    lead, _, fine = cfg["tagline"].partition(". ")
    home = f"""<section class="stage" aria-labelledby="hero-h"><div><h1 id="hero-h">Do the money maths before you decide.</h1><p class="sub">{esc(lead)}.</p>
<div class="act"><a class="btn btn--primary" href="/{top[0]['slug']}/">{esc(top[0]['name'])}</a><a class="btn" href="/{top[1]['slug']}/">{esc(top[1]['name'])}</a></div>
<p class="fine">{esc(fine)}</p></div>{payoff_sheet()}</section>
<section class="catalog" id="all" aria-labelledby="all-h"><h2 id="all-h">All calculators</h2>{groups}</section>"""
    pages["index.html"] = page(cfg, files, title=f"{cfg['name']}: free money calculators with the maths shown", desc=cfg["tagline"], body=home, data={"type": "home"}, path="/",
                               ld=[{"@type": "WebSite", "name": cfg["name"], "url": cfg.get("base_url", "").rstrip("/") + "/", "description": cfg["tagline"]}],
                               after=checks_band())
    pages["about/index.html"] = page(cfg, files, title=f"About {cfg['name']}", desc=f"What {cfg['name']} is and how its answers are checked.", path="/about/", data={"type": "info"},
                                     body=f"""<div class="prose"><h1>About {esc(cfg['name'])}</h1><p>{esc(cfg['tagline'])}</p>
<p>Every calculator shows its formula. The maths is tested against worked examples and known answers before each release, and the same engine checks the numbers in our videos.</p>
<p>Answers are estimates for information only. They are not financial advice, and they can't know your full situation.</p></div>""")
    pages["privacy/index.html"] = page(cfg, files, title=f"Privacy | {cfg['name']}", desc="Nothing you type leaves your device.", path="/privacy/", data={"type": "info"},
                                       body=f"""<div class="prose"><h1>Privacy</h1><p>Every calculation runs in your browser. Nothing you type is sent to us or anyone else, and there are no accounts.</p>
<p>Your numbers are kept in the page's address, after the # sign, so they're still there if you refresh or bookmark it. Browsers never send that part of an address to a website, but it does stay in your browser's history. On a shared computer, press Reset when you finish, or use a private window.</p>
<p>When you press Share, the link holds your numbers, so anyone you send it to sees them. Your debt names are included too; leave them generic if you'd rather.</p>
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
    (out / "assets" / "fonts").mkdir()
    for f, b in fonts.items():
        (out / "assets" / "fonts" / files[f]).write_bytes(b)
    shutil.copy(root / "fonts" / "LICENSE.txt", out / "assets" / "fonts" / "LICENSE.txt")
    for p, h in pages.items():
        f = out / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(h, encoding="utf-8")
    shutil.copy(root / "og.png", out / "og.png")
    (out / "favicon.svg").write_text(FAVICON, encoding="utf-8")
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
