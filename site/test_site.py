"""My Money Maths checks: every answer against known values, the site and the video
pipeline agreeing, the build sound, and hostile input staying inert under the real CSP.

Run from the repo root: ``python3 -m pytest -q site`` (node needed; Playwright for the browser test).
"""

import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(SITE.parent / "pipeline"))
import build  # noqa: E402
import catalog  # noqa: E402
import oracle  # noqa: E402

V = json.loads((SITE / "vectors.json").read_text())
NODE = shutil.which("node")


def same(got, want):
    if want is None:
        return got is None
    places = len(str(want).split(".")[1]) if "." in str(want) else 0
    return got is not None and round(got, places) == round(want, places)


@pytest.fixture(scope="module")
def js():
    if not NODE:
        pytest.skip("node not installed")
    script = """
const M=require(process.argv[1]),V=require(process.argv[2]),fin=x=>x===Infinity?null:x;
const eng=V.engine.map(v=>{const i=v.in;let r;
 if(v.kind==='grow')r=M.grow(i.monthly,i.rate,i.years,i.lump||0);else if(v.kind==='real')r=M.real(i.amount,i.rate,i.years);
 else if(v.kind==='payoff'){r=M.payoff(i.amount,i.rate,i.payment);r={months:fin(r.months),interest:fin(r.interest)}}
 else if(v.kind==='loan'){const p=M.payment(i.amount,i.rate,i.years*12);r={payment:p,interest:p*i.years*12-i.amount}}
 else r=M.double(i.rate);return r});
const calcs=V.calculators.map(v=>M.RUN[v.run](v.in).val);
const debts=V.debts.map(v=>({avalanche:M.debtPlan(v.debts,v.extra,'avalanche'),snowball:M.debtPlan(v.debts,v.extra,'snowball')}));
// properties over a grid of random debt lists (seeded)
let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;const props=[];
for(let t=0;t<300;t++){const n=1+Math.floor(rnd()*5),ds=[];for(let k=0;k<n;k++){const b=100+rnd()*20000,r=rnd()*30;ds.push({name:'d'+k,balance:b,rate:r,min:b*r/1200+10+rnd()*200})}
 const ex=rnd()*500,a=M.debtPlan(ds,ex,'avalanche'),b=M.debtPlan(ds,ex,'snowball');props.push([a.interest,b.interest,a.months,b.months])}
const single=[[5000,22,150],[12000,9,300],[800,29,40]].map(([b,r,p])=>{const d=M.debtPlan([{name:'x',balance:b,rate:r,min:p}],0,'avalanche'),o=M.payoff(b,r,p);return [d.months,o.months,d.interest,o.interest]});
const amort=[[320000,6.5,360],[25000,7.5,60],[400000,7,180],[9000,0,36]].map(([P,r,n])=>{const a=M.amortize(P,r,M.payment(P,r,n),0);return [n,a.months,a.rows.reduce((t,x)=>t+x.principal,0),P,a.rows[a.rows.length-1].balance]});
console.log(JSON.stringify({eng,calcs,debts,props,single,amort,runs:Object.keys(M.RUN)}));"""
    res = subprocess.run([NODE, "-e", script, str(SITE / "src/calcs.js"), str(SITE / "vectors.json")], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_engine_matches_known_answers(js):
    for v, got in zip(V["engine"], js["eng"]):
        for k, want in v["out"].items():
            assert same(got.get(k), want), (v, k, got.get(k))


def test_engine_matches_video_pipeline(js):
    calc = pytest.importorskip("vidpipe.calc")
    for v, got in zip(V["engine"], js["eng"]):
        i = v["in"]
        if v["kind"] == "grow":
            py = calc.future_value(i["monthly"], i["rate"], i["years"], i.get("lump", 0))
        elif v["kind"] == "real":
            py = calc.real_value(i["amount"], i["rate"], i["years"])
        elif v["kind"] == "payoff":
            py = calc.payoff(i["amount"], i["rate"], i["payment"])
            py = {k: (None if py[k] == float("inf") else py[k]) for k in ("months", "interest")}
        elif v["kind"] == "loan":
            py = calc.loan_payment(i["amount"], i["rate"], i["years"])
        else:
            py = calc.rule_of_72(i["rate"])
        for k in v["out"]:
            a, b = got.get(k), py.get(k)
            assert (a is None and b is None) or abs(a - b) < 1e-6, (v, k, a, b)


def test_every_calculator_gives_known_answers(js):
    assert {v["run"] for v in V["calculators"]} | {"debts"} == {c["run"] for c in catalog.CALCS}
    for v, got in zip(V["calculators"], js["calcs"]):
        for k, want in v["out"].items():
            assert same(got.get(k), want), (v["run"], v["in"], k, got.get(k))


def test_debt_planner_known_case(js):
    for v, got in zip(V["debts"], js["debts"]):
        for strat in ("avalanche", "snowball"):
            for k, want in v[strat].items():
                assert same(got[strat][k], want), (strat, k, got[strat][k])


def test_avalanche_never_costs_more_than_snowball(js):
    for av, sn, am, sm in js["props"]:
        assert av <= sn + 1e-6


def test_one_debt_plan_equals_simple_payoff(js):
    for dm, pm, di, pi in js["single"]:
        assert dm == pm and abs(di - pi) < 1e-6


def test_amortization_repays_exactly(js):
    for n, months, principal_sum, loan, last in js["amort"]:
        assert months == n and abs(principal_sum - loan) < 1e-4 and last == 0


def test_every_catalog_run_exists(js):
    assert {c["run"] for c in catalog.CALCS} <= set(js["runs"])


# ---------------------------------------------------------------- a second opinion on every answer
# Random inputs from everything a field accepts, with its edges over-represented, answered by
# calcs.js and by oracle.py. Seeded, so a failure repeats.
CASES = 150


def draw(rnd, f):
    if f["kind"] == "select":
        v = rnd.choice(f["opts"])[0]
        return int(v) if v.isdigit() else v
    if f["kind"] == "debts":
        out = []
        for k in range(rnd.randint(1, 5)):
            balance, rate = round(rnd.choice([rnd.uniform(50, 2000), rnd.uniform(2000, 250000)]), 2), round(rnd.uniform(0, 36), 2)
            out.append({"name": rnd.choice(["Card", f"Debt {k}"]), "balance": balance, "rate": rate,
                        "min": round(balance * rate / 1200 * rnd.uniform(0.7, 2) + rnd.uniform(0, 80), 2)})
        return out
    pick = rnd.random()
    if pick < 0.12:
        return rnd.choice([f["min"], f["cap"], f["lo"], f["hi"]])
    x = rnd.uniform(f["lo"], f["hi"]) if pick < 0.85 else rnd.uniform(f["min"], f["cap"])
    return max(f["min"], round(x, 0 if f["unit"] == "mo" else 2))


def words(o):
    parts = [o[k] for k in ("lead", "big", "sub", "note", "share") if o.get(k)]
    parts += [x for row in o.get("rows") or [] for x in (row["label"], row["value"])]
    return parts + [c for row in (o.get("table") or {"rows": []})["rows"] for c in row]


def close(got, want):
    if want is None or got is None:
        return want is None and got is None
    want = float(want)
    return abs(got - want) <= max(0.01, abs(want) * 1e-7)   # to the cent, or 9 figures on huge numbers


@pytest.mark.parametrize("c", catalog.CALCS, ids=lambda c: c["slug"])
def test_random_inputs_match_an_independent_answer(c):
    if not NODE:
        pytest.skip("node not installed")
    rnd = random.Random(c["slug"])
    cases = [{f["k"]: draw(rnd, f) for f in c["fields"]} for _ in range(CASES)]
    script = "const M=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const q=JSON.parse(s);console.log(JSON.stringify(q.cases.map(v=>M.RUN[q.run](v))))})"
    res = subprocess.run([NODE, "-e", script, str(SITE / "src/calcs.js")], input=json.dumps({"run": c["run"], "cases": cases}),
                         capture_output=True, text=True, check=True)
    for v, o in zip(cases, json.loads(res.stdout)):
        want = oracle.ANSWER[c["run"]](v)
        for k, w in want.items():
            g = o["val"].get(k)
            if isinstance(w, dict):
                assert all(close((g or {}).get(n), x) for n, x in w.items()), (v, k, g, w)
            else:
                assert close(g, w), (v, k, g, w)
        for t in words(o):   # and nothing a visitor reads is broken
            assert not re.search(r"NaN|undefined|null|Infinity|-\$0(?![\d.,]*[1-9])|(?<![\d.,])1 (years|months)\b", t), (v, t)
        for se in (o.get("chart") or {"series": []})["series"]:
            assert se["pts"] and all(None not in p for p in se["pts"]), (v, se["name"])


def test_debts_with_the_same_name_keep_their_own_dates():
    res = subprocess.run([NODE, "-e", """const M=require(process.argv[1]);console.log(JSON.stringify(M.RUN.debts({extra:100,debts:[
      {name:'Card',balance:3000,rate:10,min:60},{name:'Card',balance:900,rate:25,min:30}]}).table.rows))""", str(SITE / "src/calcs.js")],
                         capture_output=True, text=True, check=True) if NODE else pytest.skip("node not installed")
    assert json.loads(res.stdout) == [["Card", "month 8", "month 8"], ["Card", "month 23", "month 23"]]


def test_opening_answers_are_current():
    """defaults.json is what each page shows before its script runs; defaults.js writes it."""
    if not NODE:
        pytest.skip("node not installed")
    res = subprocess.run([NODE, str(SITE / "defaults.js")], input=json.dumps(catalog.CALCS), capture_output=True, text=True, check=True)
    assert json.loads(res.stdout) == build.answers(), "maths or defaults changed: run the command at the top of defaults.js"


# ---------------------------------------------------------------- build
@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    stats = build.build(out=out)
    assert stats["calculators"] == len(catalog.CALCS)
    return out


def pages(dist):
    return {p: p.read_text() for p in dist.rglob("*.html")}


def test_every_calculator_has_a_page(dist):
    for c in catalog.CALCS:
        assert (dist / c["slug"] / "index.html").exists()
    for p in ("index.html", "about/index.html", "privacy/index.html", "404.html", "favicon.svg", "_headers", "_redirects"):
        assert (dist / p).exists(), p


def test_internal_links_resolve(dist):
    for p, text in pages(dist).items():
        for href in re.findall(r'(?:href|src)="(/[^"#?]*)', text):
            target = dist / href.lstrip("/")
            assert target.is_file() or (target / "index.html").is_file(), (p, href)


def test_no_inline_code_anywhere(dist):
    """The CSP forbids inline scripts and styles; this keeps the build honest about it."""
    for p, text in pages(dist).items():
        for tag in re.findall(r"<script\b[^>]*>", text):
            assert "src=" in tag or re.search(r'type="application/(ld\+)?json"', tag), (p, tag)
        assert not re.search(r"<[^>]+\sstyle=", text), p
        assert not re.search(r"\son[a-z]+=", text), p
        assert "<style" not in text, p


def test_data_blocks_cannot_break_out(dist):
    for p, text in pages(dist).items():
        for blob in re.findall(r'<script type="application/(?:ld\+)?json"[^>]*>(.*?)</script>', text, re.S):
            assert "<" not in blob
            json.loads(blob)


def test_security_headers(dist):
    h = (dist / "_headers").read_text()
    for need in ("default-src 'none'", "script-src 'self'", "style-src 'self'", "frame-ancestors 'none'", "base-uri 'none'",
                 "require-trusted-types-for 'script'",
                 "Strict-Transport-Security", "X-Content-Type-Options: nosniff", "Permissions-Policy", "Referrer-Policy: strict-origin\n"):
        assert need in h, need
    assert "unsafe-inline" not in h and "unsafe-eval" not in h


def test_pages_can_be_found_and_shared(dist):
    """What a search engine or chat app reads: one title, description and address per page,
    valid structured data, a preview picture, the answer in the HTML, and a sitemap of it all."""
    base = json.loads((SITE / "site.json").read_text())["base_url"]
    seen = {}
    for p, text in pages(dist).items():
        rel = "/" + p.relative_to(dist).as_posix().removesuffix("index.html")
        if rel == "/404.html":
            assert 'name="robots" content="noindex"' in text and "canonical" not in text
            continue
        title, desc = (html.unescape(re.search(x, text)[1]) for x in (r"<title>(.*?)</title>", r'name="description" content="(.*?)"'))
        assert len(title) <= 75 and len(desc) <= 170, (rel, len(title), len(desc))
        for x in (title, desc):
            assert x not in seen, (rel, seen.get(x))
            seen[x] = rel
        assert text.count("<h1") == 1, rel
        assert f'<link rel="canonical" href="{base}{rel}">' in text and f'property="og:url" content="{base}{rel}"' in text
        assert f'property="og:image" content="{base}/og.png"' in text and "summary_large_image" in text
        assert f"<loc>{base}{rel}</loc>" in (dist / "sitemap.xml").read_text()
    for c in catalog.CALCS:
        text = (dist / c["slug"] / "index.html").read_text()
        assert build.esc(build.answers()[c["slug"]]["big"]) in text
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)[1])
        assert {"WebApplication", "BreadcrumbList", "FAQPage"} == {x["@type"] for x in ld["@graph"]}, c["slug"]
    png = (dist / "og.png").read_bytes()
    assert png[:4] == b"\x89PNG" and png[16:24] == (1200).to_bytes(4, "big") + (630).to_bytes(4, "big") and len(png) < 300_000


def test_pages_stay_small(dist):
    for p, text in pages(dist).items():
        assert len(text.encode()) <= build.PAGE_BUDGET, p


def test_bad_catalog_fails_the_build(monkeypatch):
    bad = [dict(catalog.CALCS[0]), dict(catalog.CALCS[0])]
    with pytest.raises(build.BuildError):
        build.check(bad)
    wrong = dict(catalog.CALCS[0], fields=[dict(catalog.CALCS[0]["fields"][0], d=-5)])
    with pytest.raises(build.BuildError):
        build.check([wrong])


# ---------------------------------------------------------------- the real browser, under the real CSP
BROWSER = r"""
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const dist=process.argv[1],headers=fs.readFileSync(path.join(dist,'_headers'),'utf8');
const policy=headers.match(/Content-Security-Policy: (.*)/)[1];
const type=f=>f.endsWith('.js')?'text/javascript':f.endsWith('.css')?'text/css':f.endsWith('.svg')?'image/svg+xml':'text/html';
(async()=>{const b=await chromium.launch(),p=await b.newPage({viewport:{width:390,height:844}}),out={};const errs=[];
 p.on('pageerror',e=>errs.push(String(e)));p.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
 p.on('dialog',d=>{errs.push('dialog '+d.message());d.dismiss()});
 await p.route('https://mm.test/**',r=>{let u=new URL(r.request().url()).pathname,f=path.join(dist,u);
  if(u.endsWith('/'))f=path.join(f,'index.html');if(!fs.existsSync(f))f=path.join(dist,'404.html');
  r.fulfill({status:200,contentType:type(f),headers:{'content-security-policy':policy},body:fs.readFileSync(f)})});
 const go=async u=>{await p.goto('https://mm.test'+u);await p.waitForTimeout(300)};
 const box=(k,v)=>p.fill('#i-'+k,v), big=()=>p.textContent('#big'), err=k=>p.textContent('#i-'+k+'-err',{timeout:1000}).catch(()=>null);
 const sent=[];p.on('request',r=>{sent.push(r.url()+' '+(r.headers().referer||''))});
 // hostile links
 await go('/credit-card-payoff/#balance=%3Cscript%3Ealert(1)%3C%2Fscript%3E&apr=1e400&payment=-5&extra=99999999999999');
 out.hostile={balance:await p.inputValue('#i-balance'),apr:await p.inputValue('#i-apr'),payment:await p.inputValue('#i-payment'),extra:await p.inputValue('#i-extra')};
 await go('/debt-payoff-planner/#d=%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E~5000~20~100%7Cb~1000~25~30');
 out.debtName=await p.inputValue('#debt-rows input[data-f=name]');out.imgs=await p.locator('main img').count();
 await go('/salary-hourly/#mode=evil');out.mode=await p.inputValue('#i-mode');
 out.sink=await p.evaluate(()=>{try{document.createElement('div').innerHTML='<b>x</b>';return 'allowed'}catch(e){return 'blocked'}});errs.length=0;
 // typing
 await go('/credit-card-payoff/');out.first=await big();
 await box('extra','0');out.payoff=await big();out.chart=await p.locator('#chart-svg path').count();
 out.typed={};for(const t of ['8,000','$8k','8000.00','1.2m','6,5']){await box('balance',t);await p.locator('#i-balance').blur();out.typed[t]=await p.inputValue('#i-balance')}
 await box('balance','8000');const before=await big();await box('balance','eight');
 out.bad={same:before===await big(),why:await err('balance'),aria:await p.getAttribute('#i-balance','aria-invalid')};
 await box('balance','8000');out.bad.after=await err('balance');
 await box('apr','9999');out.high=await err('apr');await box('payment','-5');out.low=await err('payment');
 // the visitor's numbers stay out of every request: after a reload, on the next page, and in referrers
 await go('/debt-payoff-planner/');sent.length=0;
 await p.fill('#debt-rows input[data-f=name]','Secretname');await p.fill('#debt-rows input[data-f=bal]','77777');await p.waitForTimeout(400);
 out.hash=new URL(p.url()).hash;await p.reload();await p.waitForTimeout(200);
 out.kept=await p.inputValue('#debt-rows input[data-f=bal]');
 await p.click('.logo');await p.waitForTimeout(300);
 out.requests=sent.length;out.leaks=sent.filter(x=>/Secretname|77777/.test(x));
 // links: old ones still open, a second one in the same tab works, Share never sends a stale one
 await go('/credit-card-payoff/?balance=8000&payment=300');out.shared=await p.inputValue('#i-balance');out.oldUrl=new URL(p.url()).search;
 await p.evaluate(()=>{location.hash='balance=1234'});await p.waitForTimeout(200);out.second=await p.inputValue('#i-balance');
 out.link=await p.evaluate(()=>new Promise(done=>{navigator.share=d=>{done(d.url);return Promise.resolve()};
   const b=document.querySelector('#i-balance');b.value='4321';b.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#share').click()}));
 // salary or hourly
 await go('/salary-hourly/');await p.selectOption('#i-mode','hourly');
 out.hourly=[await p.inputValue('#i-amount'),await big(),await p.getAttribute('#r-amount','max')];
 await p.selectOption('#i-mode','yearly');out.yearly=await p.inputValue('#i-amount');
 // phone: the answer stays in view while the inputs are used
 await go('/mortgage/');out.mortgage=await big();out.width=await p.evaluate(()=>document.documentElement.scrollWidth);
 out.peek=[await p.locator('#peek').isVisible(),await p.textContent('#peek-big')];
 await p.click('#peek');await p.waitForTimeout(400);out.peekAfter=await p.locator('#peek').isVisible();
 out.errs=errs;console.log(JSON.stringify(out));await b.close()})();
"""


def test_browser_under_the_real_policy(dist):
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright not available")
    res = subprocess.run([NODE, "-e", BROWSER, str(dist)], capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr
    o = json.loads(res.stdout)
    assert o["errs"] == []                          # no script errors, no CSP violations, no alert
    assert o["hostile"] == {"balance": "5,000", "apr": "22", "payment": "0", "extra": "100,000"}   # nonsense keeps the default, too big is capped
    assert o["debtName"] == "img src=x onerror=alert(1)" and o["imgs"] == 0
    assert o["mode"] == "yearly" and o["sink"] == "blocked"
    assert o["first"] == o["payoff"] == "4 years 4 months" and o["chart"] > 0
    assert o["typed"] == {"8,000": "8,000", "$8k": "8,000", "8000.00": "8,000", "1.2m": "1,200,000", "6,5": "6.5"}
    assert o["bad"] == {"same": True, "why": "Enter a number, like $5,000.", "aria": "true", "after": None}
    assert "500%" in o["high"] and "$0" in o["low"]
    assert "77777" in o["hash"] and o["kept"] == "77,777" and o["requests"] > 5 and o["leaks"] == []
    assert o["shared"] == "8,000" and o["oldUrl"] == "" and o["second"] == "1,234" and "balance=4321" in o["link"]
    assert o["hourly"] == ["28.85", "$60,008", "150"] and o["yearly"] == "60,008"
    assert o["mortgage"] == "$2,539.28" and o["width"] <= 390
    assert o["peek"] == [True, "$2,539.28"] and o["peekAfter"] is False


# ------------------------------------------------------------------ design
# The site's look follows Hallmark's Almanac theme. These cheap checks hold its floor on
# every run; test_design_linters runs the two outside linters when they are installed.

def test_design_floor():
    css = (SITE / "src/style.css").read_text()
    assert css.startswith("/* Hallmark · "), "the Hallmark stamp must be the first line of style.css"
    root_end = css.index("\n}\n", css.index(":root {"))
    rules = css[root_end:]
    bodies = " ".join(re.findall(r"\{([^{}]*)\}", rules))
    literals = re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(", bodies)
    assert not literals, f"colours outside the token block: {literals}"
    assert not re.search(r"transition:\s*all", css)
    for prop in re.findall(r"transition:([^;}]*)", css):
        assert not re.search(r"\b(width|height|top|left)\b", prop), prop
    assert not re.search(r"font-family:[^;]*\b(Inter|Arial|Helvetica)\b", css)


def test_fonts_are_self_hosted(dist):
    css = next((dist / "assets").glob("style.*.css")).read_text()
    urls = re.findall(r"url\((fonts/[^)]+)\)", css)
    assert len(urls) == len(build.FONTS)
    for u in urls:
        assert (dist / "assets" / u).is_file(), u
    assert (dist / "assets/fonts/LICENSE.txt").is_file()
    for p, text in pages(dist).items():
        assert "fonts.googleapis" not in text and "fonts.gstatic" not in text, p


def test_design_linters(dist):
    """Hallmark's sloplint and Impeccable's detector, rendered: no FAIL, no finding."""
    import design_check
    sloplint, imp = design_check.find_tools()
    if not sloplint or not imp or not NODE:
        pytest.skip("hallmark or impeccable not installed (see design_check.py)")
    res = subprocess.run([sys.executable, str(SITE / "design_check.py")], capture_output=True, text=True, timeout=1800,
                         env={**os.environ, "DESIGN_DIST": str(dist)})
    assert res.returncode == 0, res.stdout[-3000:] + res.stderr[-2000:]
