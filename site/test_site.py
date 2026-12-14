"""My Money Maths checks: every answer against known values, the site and the video
pipeline agreeing, the build sound, and hostile input staying inert under the real CSP.

Run from the repo root: ``python3 -m pytest -q site`` (node needed; Playwright for the browser test).
"""

import json
import os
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
                 "Strict-Transport-Security", "X-Content-Type-Options: nosniff", "Permissions-Policy", "Referrer-Policy"):
        assert need in h, need
    assert "unsafe-inline" not in h and "unsafe-eval" not in h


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
 await go('/credit-card-payoff/?balance=%3Cscript%3Ealert(1)%3C%2Fscript%3E&apr=1e400&payment=-5');
 out.hostile={big:await p.textContent('#big'),apr:await p.inputValue('#i-apr'),payment:await p.inputValue('#i-payment')};
 await go('/debt-payoff-planner/?d=%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E~5000~20~100%7Cb~1000~25~30');
 out.debtName=await p.inputValue('#debt-rows input[data-f=name]');out.imgs=await p.locator('main img').count();
 await go('/salary-hourly/?mode=evil');out.mode=await p.inputValue('#i-mode');
 await go('/credit-card-payoff/');await p.fill('#i-extra','0');await p.dispatchEvent('#i-extra','input');
 out.payoff=await p.textContent('#big');out.chart=await p.locator('#chart-svg path').count();
 await p.waitForTimeout(400);out.url=new URL(p.url()).search;
 await go('/credit-card-payoff/?balance=8000&payment=300');out.shared=await p.inputValue('#i-balance');
 await go('/mortgage/');out.mortgage=await p.textContent('#big');out.width=await p.evaluate(()=>document.documentElement.scrollWidth);
 out.errs=errs;console.log(JSON.stringify(out));await b.close()})();
"""


def test_browser_hostile_input_stays_inert(dist):
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], capture_output=True).returncode:
        pytest.skip("playwright not available")
    res = subprocess.run([NODE, "-e", BROWSER, str(dist)], capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr
    o = json.loads(res.stdout)
    assert o["errs"] == []                          # no script errors, no CSP violations, no alert
    assert o["hostile"]["apr"] == "0" and o["hostile"]["payment"] == "0"
    assert o["debtName"] == "img src=x onerror=alert(1)" and o["imgs"] == 0
    assert o["mode"] == "yearly"
    assert o["payoff"] == "4 years 4 months" and o["chart"] > 0 and "extra=0" in o["url"]
    assert o["shared"] == "8000"
    assert o["mortgage"] == "$2,539.28" and o["width"] <= 390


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
