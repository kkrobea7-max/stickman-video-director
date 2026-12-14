#!/usr/bin/env python3
"""Build the calculator and unit-converter website into site/dist/ (stdlib only).

Pages: the home page (search, keypad calculator, every category), one page per
calculator (catalog.py), the keypad calculator, a converter per kind of unit and a
page for each popular conversion with a ready-made table (units.json), plus about,
privacy, 404, sitemap and robots. Every page carries its own CSS and JavaScript and
works without JavaScript for reading; the build fails if a page passes PAGE_BUDGET
bytes, so pages open fast in TikTok and Instagram's in-app browsers.
Cloudflare Pages runs ``python3 site/build.py`` and serves ``site/dist``.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import catalog  # noqa: E402

PAGE_BUDGET = 100_000
POPULAR = ("mortgage", "compound-interest", "credit-card-payoff", "loan", "percentage", "bmi", "age", "tip")


class BuildError(Exception):
    pass


def esc(s) -> str:
    return html.escape(str(s), quote=True)


# ---------------------------------------------------------------- units (mirrors app.js)
def to_base(u, x):
    f = u[1]
    if isinstance(f, list):
        return x * f[0] + f[1] if len(f) == 2 else f[0] / x
    return x * f


def from_base(u, b):
    f = u[1]
    if isinstance(f, list):
        return (b - f[1]) / f[0] if len(f) == 2 else f[0] / b
    return b / f


def convert(units, q, a, b, x):
    U = units[q]["units"]
    return from_base(U[b], to_base(U[a], x))


def fmt(x: float, sig: int = 10) -> str:
    """Up to ``sig`` significant digits, thousands separated, no trailing zeros."""
    if x != 0 and (abs(x) >= 1e12 or abs(x) < 1e-6):
        return f"{x:.6g}"
    s = f"{float(f'{x:.{sig}g}'):,.10f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def one(name: str) -> str:
    """Singular unit name for '1 ...': 'feet' -> 'foot', 'litres per 100 km' -> 'litre per 100 km'."""
    n = low(re.sub(r"\s*\(.*?\)", "", name))
    head, sep, tail = n.partition(" per ")
    words = head.split(" ")
    w = words[-1]
    w = {"feet": "foot", "inches": "inch"}.get(w, w[:-1] if w.endswith("s") and w not in ("celsius",) else w)
    return " ".join(words[:-1] + [w]) + sep + tail


def low(name: str) -> str:
    """Lowercase a unit name but keep acronyms: 'US gallons' -> 'US gallons', 'Pounds' -> 'pounds'."""
    return " ".join(w if w.isupper() and len(w) > 1 else w.lower() for w in name.split(" "))


def amount(x: float, name: str, sig: int = 10) -> str:
    return f"{fmt(x, sig)} {one(name) if x == 1 else low(re.sub(r'\s*\(.*?\)', '', name))}"


def unit_slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"\(.*?\)", "", label).lower()).strip("-")


def pair_slug(units, q, a, b) -> str:
    U = units[q]["units"]
    return f"{unit_slug(U[a][0])}-to-{unit_slug(U[b][0])}"


# ---------------------------------------------------------------- validation
def check(units) -> None:
    slugs = set()
    for c in catalog.CALCS:
        if c["cat"] not in catalog.CATEGORIES:
            raise BuildError(f"{c['slug']}: unknown category {c['cat']}")
        if c["slug"] in slugs:
            raise BuildError(f"{c['slug']}: used twice")
        slugs.add(c["slug"])
        if not re.fullmatch(r"[a-z0-9-]+", c["slug"]):
            raise BuildError(f"{c['slug']}: slug must be lowercase letters, digits and hyphens")
        run_keys = set(re.findall(r"R(?:\.([\w]+)|\['([\w-]+)'\])\s*=\s*function", (ROOT / "src" / "calcs.js").read_text()))
        if c["run"] not in {a or b for a, b in run_keys}:
            raise BuildError(f"{c['slug']}: no RUN['{c['run']}'] in src/calcs.js")
    for q, a, b in catalog.PAIRS:
        if q not in units or a not in units[q]["units"] or b not in units[q]["units"]:
            raise BuildError(f"conversion pair {q} {a}->{b} names a unit units.json doesn't have")


# ---------------------------------------------------------------- page shell
NAV = [("/finance/", "Finance"), ("/math/", "Math"), ("/health/", "Health"), ("/time/", "Dates"),
       ("/everyday/", "Everyday"), ("/convert/", "Converter"), ("/calculator/", "Calculator")]


def page(cfg, assets, *, title, desc, body, data, path, crumbs=(), scripts=("calcs", "app")) -> str:
    base = cfg.get("base_url", "").rstrip("/")
    canon = f'<link rel="canonical" href="{esc(base + path)}">' if base else ""
    beacon = ""
    if cfg.get("cloudflare_analytics_token"):
        beacon = ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                  f"data-cf-beacon='{esc(json.dumps({'token': cfg['cloudflare_analytics_token']}))}'></script>")
    nl = ""
    if cfg.get("newsletter_url") and path.startswith("/finance/"):
        nl = f'<div class="nl"><b>{esc(cfg["newsletter_text"])}</b> <a href="{esc(cfg["newsletter_url"])}">Get it free</a></div>'
    nav = "".join(f'<a href="{u}"{" aria-current=page" if path.startswith(u) else ""}>{esc(t)}</a>' for u, t in NAV)
    bc = ""
    if crumbs:
        bc = '<nav class="bc" aria-label="Breadcrumb"><a href="/">Home</a>' + "".join(
            f' › <a href="{esc(u)}">{esc(t)}</a>' for u, t in crumbs) + "</nav>"
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    js = "".join(f"<script>{assets[s]}</script>" for s in scripts)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{canon}
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:type" content="website">
<meta name="theme-color" content="#0b0c0d"><style>{assets['css']}</style></head><body>
<header class="top"><div><a class="logo" href="/">{esc(cfg['name'])}</a><nav class="scroll">{nav}</nav></div></header>
<main>{bc}
{body}
{nl}
</main>
<footer><div><p>{esc(cfg['disclaimer'])}</p><p><a href="/about/">About</a> · <a href="/privacy/">Privacy</a> · <a href="/convert/">All converters</a></p></div></footer>
<script id="page" type="application/json">{blob}</script>{js}{beacon}
</body></html>
"""


def field_html(f) -> str:
    key, label, default = f[0], f[1], f[2]
    kind = f[3] if len(f) > 3 else "n"
    if kind == "s":
        opts = "".join(f'<option value="{esc(v)}"{" selected" if v == default else ""}>{esc(t)}</option>' for v, t in f[4])
        ctl = f'<select id="i-{key}">{opts}</select>'
    elif kind == "d":
        ctl = f'<input id="i-{key}" type="date" value="{"" if default == "today" else esc(default)}">'
    elif kind == "t":
        ctl = f'<input id="i-{key}" type="time" value="{esc(default)}">'
    elif kind == "x":
        ctl = f'<textarea id="i-{key}" rows="3">{esc(default)}</textarea>'
    else:
        ctl = f'<input id="i-{key}" type="number" inputmode="decimal" step="any" min="0" value="{esc(default)}">'
    return f'<label{" class=wide" if kind == "x" else ""}>{esc(label)}{ctl}</label>'


def calc_url(c) -> str:
    return f"/{c['cat']}/{c['slug']}/"


def link_grid(items) -> str:
    return '<div class="grid">' + "".join(f'<a href="{esc(u)}">{esc(n)}<small>{esc(s)}</small></a>' for u, n, s in items) + "</div>"


def keypad_html(full: bool) -> str:
    sci = [("sin(", "sin"), ("cos(", "cos"), ("tan(", "tan"), ("sqrt(", "√"), ("^", "xʸ"), ("ln(", "ln"), ("log(", "log"),
           ("π", "π"), ("e", "e"), ("!", "n!"), ("asin(", "sin⁻¹"), ("acos(", "cos⁻¹"), ("atan(", "tan⁻¹"), ("abs(", "|x|")]
    main = [("C", "C"), ("(", "("), (")", ")"), ("÷", "÷"), ("7", "7"), ("8", "8"), ("9", "9"), ("×", "×"),
            ("4", "4"), ("5", "5"), ("6", "6"), ("−", "−"), ("1", "1"), ("2", "2"), ("3", "3"), ("+", "+"),
            ("%", "%"), ("0", "0"), (".", "."), ("=", "=")]
    b = lambda k, t, cls="": f'<button type="button" data-k="{esc(k)}"{f" class={cls}" if cls else ""}>{esc(t)}</button>'
    return (f'<section id="keypad" class="kp{" sci" if full else ""}" aria-label="Calculator">'
            '<div class="kscreen"><input id="kd" inputmode="none" autocomplete="off" aria-label="Expression" placeholder="0">'
            '<output id="kr" aria-live="polite"></output></div>'
            '<div class="ktools">' + b("sci", "Scientific") + b("deg", "Deg") + b("del", "⌫") + "</div>"
            '<div class="ksci">' + "".join(b(k, t) for k, t in sci) + "</div>"
            '<div class="kmain">' + "".join(b(k, t, "eq" if k == "=" else "op" if k in "÷×−+" else "") for k, t in main) + "</div>"
            '<ol id="kh" class="kh" aria-label="History"></ol></section>')


def build(root: Path = ROOT, out: Path | None = None) -> dict:
    out = out or root / "dist"
    cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
    units = json.loads((root / "units.json").read_text(encoding="utf-8"))
    check(units)
    assets = {k: (root / "src" / f).read_text(encoding="utf-8") for k, f in
              (("css", "style.css"), ("calcs", "calcs.js"), ("app", "app.js"), ("keypad", "keypad.js"))}
    pages: dict[str, str] = {}
    P = lambda path, **kw: page(cfg, assets, path=path, **kw)

    pairs = [(q, a, b, pair_slug(units, q, a, b)) for q, a, b in catalog.PAIRS]
    search = ([{"n": c["title"], "u": calc_url(c), "k": f"{c['title']} {c['name']} {c['short']} {c['cat']}".lower()} for c in catalog.CALCS]
              + [{"n": f"{units[q]['units'][a][0]} to {units[q]['units'][b][0]}", "u": f"/convert/{s}/",
                  "k": f"{units[q]['units'][a][0]} {units[q]['units'][b][0]} {a} {b} convert {units[q]['name']}".lower()} for q, a, b, s in pairs]
              + [{"n": f"{u['name']} converter", "u": f"/convert/{q}/", "k": f"{u['name']} convert converter".lower()} for q, u in units.items()]
              + [{"n": "Calculator (basic and scientific)", "u": "/calculator/", "k": "calculator scientific basic keypad"}])

    # home
    cats = "".join(f'<h2><a href="/{k}/">{esc(n)}</a></h2>' + link_grid([(calc_url(c), c["name"], c["short"]) for c in catalog.CALCS if c["cat"] == k])
                   for k, (n, _) in catalog.CATEGORIES.items())
    body = (f'<div class="hero"><div><h1>Free calculators and unit converters</h1><p class="sub">{esc(cfg["tagline"])}</p>'
            '<form id="search" role="search"><input id="q" type="search" autocomplete="off" placeholder="Search: mortgage, BMI, kg to lb…" aria-label="Search calculators">'
            '</form><ul id="qr" class="qr"></ul><h2>Popular</h2><p class="pills">' + "".join(
                f'<a href="{calc_url(c)}">{esc(c["name"])}</a>' for c in catalog.CALCS if c["slug"] in POPULAR)
            + "".join(f'<a href="/convert/{s}/">{esc(units[q]["units"][a][0])} to {esc(low(units[q]["units"][b][0]))}</a>' for q, a, b, s in pairs[:6])
            + '<a href="/calculator/">Scientific calculator</a></p></div>' + keypad_html(False) + "</div>" + cats
            + '<h2><a href="/convert/">Unit converters</a></h2>'
            + link_grid([(f"/convert/{q}/", u["name"], ", ".join(x[0] for x in list(u["units"].values())[:3]) + "…") for q, u in units.items()])
            + "<h2>Popular conversions</h2>" + '<p class="pills">' + "".join(
                f'<a href="/convert/{s}/">{esc(units[q]["units"][a][0])} to {esc(low(units[q]["units"][b][0]))}</a>' for q, a, b, s in pairs[:24]) + "</p>")
    pages["index.html"] = P("/", title=f"{cfg['name']}: free calculators and unit converters", desc=cfg["tagline"], body=body,
                            data={"type": "home", "items": search}, scripts=("calcs", "keypad", "app"))

    pages["calculator/index.html"] = P("/calculator/", title=f"Online calculator (basic and scientific) | {cfg['name']}",
                                       desc="A free basic and scientific calculator with brackets, powers, roots, trig and history. Works with your keyboard.",
                                       body="<h1>Calculator</h1>" + keypad_html(True)
                                       + '<div class="prose"><h2>How to use it</h2><p>Type with the keypad or your keyboard. Press = or Enter for the answer; '
                                         'the line under the display shows the result as you type. Scientific adds powers, roots, logs, factorials and trig, '
                                         'in degrees or radians. Your last answers stay in the history below the keys, on this device only.</p></div>',
                                       data={"type": "keypad"}, crumbs=[("/calculator/", "Calculator")], scripts=("calcs", "keypad", "app"))

    for k, (name, blurb) in catalog.CATEGORIES.items():
        cs = [c for c in catalog.CALCS if c["cat"] == k]
        pages[f"{k}/index.html"] = P(f"/{k}/", title=f"{name} calculators | {cfg['name']}", desc=f"Free {name.lower()} calculators. {blurb}",
                                     body=f"<h1>{esc(name)} calculators</h1><p class=\"sub\">{esc(blurb)}</p>" + link_grid([(calc_url(c), c["name"], c["short"]) for c in cs]),
                                     data={"type": "list"}, crumbs=[(f"/{k}/", name)])
        for c in cs:
            faq = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in c["faq"])
            related = [x for x in cs if x is not c][:6]
            body = (f"<h1>{esc(c['title'])}</h1>"
                    '<section id="calc" class="calc"><div class="f">' + "".join(field_html(f) for f in c["fields"]) + "</div>"
                    '<div class="out"><div class="lead" id="lead">Your answer</div><div class="big" id="big">…</div><p class="sub" id="sub"></p><div id="bars"></div>'
                    '<div class="act"><button id="copy" type="button">Copy result</button><button id="reset" type="button" class="ghost">Reset</button><span id="msg" aria-live="polite"></span></div></div></section>'
                    f'<div class="prose"><h2>How it works</h2>{"".join(f"<p>{esc(p)}</p>" for p in c["about"])}'
                    + (f'<h2>Formula</h2><p class="formula">{esc(c["formula"])}</p>' if c["formula"] else "")
                    + (f"<h2>Questions</h2>{faq}" if faq else "") + "</div>"
                    + (f"<h2>Related</h2>" + link_grid([(calc_url(x), x["name"], x["short"]) for x in related]) if related else ""))
            pages[f"{k}/{c['slug']}/index.html"] = P(calc_url(c), title=f"{c['title']} | {cfg['name']}", desc=f"{c['short']}. {c['about'][0]}",
                                                     body=body, data={"type": "calc", "slug": c["slug"], "run": c["run"], "fields": c["fields"]},
                                                     crumbs=[(f"/{k}/", name), (calc_url(c), c["name"])])

    # converters
    def conv_body(q, a, b, x=1):
        U = units[q]["units"]
        sel = lambda i, cur: f'<select id="{i}" aria-label="Unit">' + "".join(
            f'<option value="{k}"{" selected" if k == cur else ""}>{esc(v[0])}</option>' for k, v in U.items()) + "</select>"
        return ('<section class="conv"><div class="cv"><input id="ca" type="number" inputmode="decimal" step="any" value="' + fmt(x) + '" aria-label="From value">'
                + sel("fa", a) + '</div><button id="swap" type="button" class="ghost" aria-label="Swap units">⇅ Swap</button>'
                '<div class="cv"><input id="cb" type="number" inputmode="decimal" step="any" value="' + fmt(convert(units, q, a, b, x)) + '" aria-label="To value">'
                + sel("fb", b) + f'</div><p class="cline" id="cline" aria-live="polite"></p></section>')

    conv_index = ""
    for q, u in units.items():
        U = u["units"]
        keys = list(U)
        a, b = next(((pa, pb) for pq, pa, pb, _ in pairs if pq == q), (keys[0], keys[1]))
        mine = [(f"/convert/{s}/", f"{U[pa][0]} to {low(U[pb][0])}", "") for pq, pa, pb, s in pairs if pq == q]
        pages[f"convert/{q}/index.html"] = P(f"/convert/{q}/", title=f"{u['name']} converter | {cfg['name']}",
                                             desc=f"Convert {u['name'].lower()}: " + ", ".join(v[0].lower() for v in U.values()) + ".",
                                             body=f"<h1>{esc(u['name'])} converter</h1>" + conv_body(q, a, b)
                                             + (("<h2>Popular</h2>" + link_grid(mine)) if mine else ""),
                                             data={"type": "convert", "units": u}, crumbs=[("/convert/", "Converter"), (f"/convert/{q}/", u["name"])])
        conv_index += f'<h2><a href="/convert/{q}/">{esc(u["name"])}</a></h2>' + ('<p class="pills">' + "".join(
            f'<a href="{x[0]}">{esc(x[1])}</a>' for x in mine) + "</p>" if mine else "")
    pages["convert/index.html"] = P("/convert/", title=f"Unit converter | {cfg['name']}", desc="Free unit converters for length, weight, volume, temperature, area, speed, time, data, energy, pressure and fuel economy.",
                                    body="<h1>Unit converter</h1>" + conv_index, data={"type": "list"}, crumbs=[("/convert/", "Converter")])

    for q, a, b, s in pairs:
        U = units[q]["units"]
        na, nb = U[a][0], U[b][0]
        if q == "temperature":
            vals = [-40, -20, -10, 0, 10, 20, 25, 30, 37, 40, 50, 60, 80, 100]
            if a == "f":
                vals = [-40, 0, 20, 32, 40, 50, 60, 68, 70, 75, 80, 90, 98.6, 100, 212]
        elif q == "fuel":
            vals = [4, 5, 6, 7, 8, 10, 12, 15] if a == "l100km" else [10, 15, 20, 25, 30, 35, 40, 50]
        else:
            vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50, 75, 100, 250, 500, 1000]
        rows = "".join(f"<tr><td>{esc(amount(v, na))}</td><td>{esc(amount(convert(units, q, a, b, v), nb, 6))}</td></tr>" for v in vals)
        if q == "temperature" or q == "fuel" and "l100km" in (a, b):
            rule = f"There's no single factor: {low(na)} and {low(nb)} {'have different zero points' if q == 'temperature' else 'are inverses (one measures fuel per distance, the other distance per fuel)'}. Examples: " + \
                   ", ".join(f"{amount(v, na)} = {amount(convert(units, q, a, b, v), nb, 6)}" for v in vals[:3]) + "."
        else:
            f1 = convert(units, q, a, b, 1)
            rule = f"1 {one(na)} = {amount(f1, nb, 8)}. Multiply by {fmt(f1, 8)} to convert {low(na)} to {low(nb)}."
        rev = next((r for pq, pa, pb, r in pairs if (pq, pa, pb) == (q, b, a)), None)
        body = (f"<h1>{esc(na)} to {esc(low(nb))}</h1><p class=\"sub\">{esc(rule)}</p>" + conv_body(q, a, b)
                + f"<h2>{esc(na)} to {esc(low(nb))} table</h2><table><thead><tr><th>{esc(na)}</th><th>{esc(nb)}</th></tr></thead><tbody>{rows}</tbody></table>"
                + "<p class=\"pills\">" + (f'<a href="/convert/{rev}/">{esc(nb)} to {esc(low(na))}</a>' if rev else "")
                + f'<a href="/convert/{q}/">All {esc(units[q]["name"].lower())} units</a></p>')
        pages[f"convert/{s}/index.html"] = P(f"/convert/{s}/", title=f"{na} to {low(nb)} converter | {cfg['name']}", desc=f"Convert {low(na)} to {low(nb)}. {rule}",
                                             body=body, data={"type": "convert", "units": units[q]},
                                             crumbs=[("/convert/", "Converter"), (f"/convert/{q}/", units[q]["name"]), (f"/convert/{s}/", f"{na} to {low(nb)}")])

    pages["about/index.html"] = P("/about/", title=f"About | {cfg['name']}", desc=cfg["tagline"], data={"type": "list"}, crumbs=[("/about/", "About")],
                                  body=f"<h1>About {esc(cfg['name'])}</h1><div class=\"prose\"><p>{esc(cfg['tagline'])}</p>"
                                       "<p>Every calculator shows its formula and the assumptions behind it, so you can check the answer yourself. "
                                       "Conversions use exact international definitions (for example, 1 inch is exactly 2.54 cm and 1 pound is exactly 0.45359237 kg).</p>"
                                       "<p>The money calculators are the same maths used in our short videos, and both are tested against the same answers.</p></div>")
    pages["privacy/index.html"] = P("/privacy/", title=f"Privacy | {cfg['name']}", desc="What this site does with your data: nothing you type leaves your device.",
                                    data={"type": "list"}, crumbs=[("/privacy/", "Privacy")],
                                    body="<h1>Privacy</h1><div class=\"prose\"><p>Everything you type is calculated in your browser and never sent to us. "
                                         "Your last inputs and calculator history are kept in your own browser's storage so they are there next time; clear your browser data to remove them.</p>"
                                         + ("<p>We count page visits with Cloudflare Web Analytics, which uses no cookies and doesn't track you across sites.</p>" if cfg.get("cloudflare_analytics_token") else "<p>There are no cookies and no tracking.</p>")
                                         + "</div>")
    pages["404.html"] = P("/404", title=f"Page not found | {cfg['name']}", desc=cfg["tagline"], data={"type": "home", "items": search},
                          body='<h1>That page isn\'t here</h1><form id="search" role="search"><input id="q" type="search" placeholder="Search calculators" aria-label="Search calculators"></form><ul id="qr" class="qr"></ul>'
                               + link_grid([(f"/{k}/", n, b) for k, (n, b) in catalog.CATEGORIES.items()]))

    over = {p: len(h.encode()) for p, h in pages.items() if len(h.encode()) > PAGE_BUDGET}
    if over:
        raise BuildError(f"pages over the {PAGE_BUDGET:,}-byte budget: {over}")
    if out.exists():
        shutil.rmtree(out)
    for p, h in pages.items():
        f = out / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(h, encoding="utf-8")
    (out / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
                                  "  Cache-Control: public, max-age=600\n", encoding="utf-8")
    base = cfg.get("base_url", "").rstrip("/")
    if base:
        urls = ["/" + p[: -len("index.html")] for p in pages if p.endswith("index.html")]
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<url><loc>{esc(base + u)}</loc></url>" for u in sorted(urls)) + "</urlset>\n", encoding="utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    sizes = [len(h.encode()) for h in pages.values()]
    return {"pages": len(pages), "calculators": len(catalog.CALCS), "conversions": len(pairs), "largest": max(sizes)}


if __name__ == "__main__":
    try:
        print(json.dumps(build()))
    except BuildError as err:
        print(f"build failed: {err}", file=sys.stderr)
        sys.exit(1)
