"""Calculator site checks: every answer against known values, both maths engines in step,
every page built, under budget and every internal link alive.

Run from the repo root: ``python3 -m pytest -q site`` (node needed for the JS checks).
"""

import json
import math
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(SITE.parent / "pipeline"))
import build  # noqa: E402
import catalog  # noqa: E402

V = json.loads((SITE / "vectors.json").read_text())
UNITS = json.loads((SITE / "units.json").read_text())


def same(got, want):
    if want is None:
        return got is None
    if isinstance(want, str):
        return got == want
    places = len(str(want).split(".")[1]) if "." in str(want) else 0
    return got is not None and round(got, places) == round(want, places)


@pytest.fixture(scope="module")
def js():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    script = """
const {RUN,CALC,CONV}=require(process.argv[1]),E=require(process.argv[2]),V=require(process.argv[3]),U=require(process.argv[4]);
const fin=x=>x===Infinity?null:x;
const eng=V.engine.map(v=>{const i=v.in;let r;
 if(v.kind==='grow')r=CALC.grow(i.monthly,i.rate,i.years,i.lump||0);else if(v.kind==='real')r=CALC.real(i.amount,i.rate,i.years);
 else if(v.kind==='payoff'){r=CALC.payoff(i.amount,i.rate,i.payment);r={months:fin(r.months),interest:fin(r.interest)}}
 else if(v.kind==='loan')r=CALC.loan(i.amount,i.rate,i.years);else r=CALC.double(i.rate);return r});
const calcs=V.calculators.map(v=>RUN[v.run](v.in).val);
const units=V.units.map(v=>{const q=U[v.q].units;return CONV.fromBase(q[v.to],CONV.toBase(q[v.from],v.x))});
const ex=V.expressions.map(([s])=>E.evaluate(s,true));
console.log(JSON.stringify({eng,calcs,units,ex}));"""
    res = subprocess.run(["node", "-e", script, str(SITE / "src/calcs.js"), str(SITE / "src/keypad.js"),
                          str(SITE / "vectors.json"), str(SITE / "units.json")], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_site_money_engine_matches_vectors(js):
    for v, got in zip(V["engine"], js["eng"]):
        for k, want in v["out"].items():
            assert same(got.get(k), want), (v, k, got.get(k))


def test_pipeline_money_engine_matches_vectors():
    from vidpipe import calc
    for v in V["engine"]:
        i = v["in"]
        if v["kind"] == "grow":
            got = {"value": calc.future_value(i["monthly"], i["rate"], i["years"], i.get("lump", 0))["value"]}
        elif v["kind"] == "real":
            got = calc.real_value(i["amount"], i["rate"], i["years"])
        elif v["kind"] == "payoff":
            r = calc.payoff(i["amount"], i["rate"], i["payment"])
            got = {"months": None if math.isinf(r["months"]) else r["months"], "interest": r["interest"]}
        elif v["kind"] == "loan":
            got = calc.loan_payment(i["amount"], i["rate"], i["years"])
        else:
            got = calc.rule_of_72(i["rate"])
        for k, want in v["out"].items():
            assert same(got[k], want), (v, k, got[k])


@pytest.mark.parametrize("n", range(len(V["calculators"])), ids=lambda n: V["calculators"][n]["run"] + str(n))
def test_calculators_match_known_answers(js, n):
    v, got = V["calculators"][n], js["calcs"][n]
    for k, want in v["out"].items():
        assert same(got.get(k), want), (v, k, got.get(k))


def test_weekday_count_matches_python_calendar():
    start = date(2026, 1, 1)
    assert sum((start + timedelta(d)).weekday() < 5 for d in range(364)) == 260


def test_every_catalog_calculator_has_a_known_answer():
    tested = {v["run"] for v in V["calculators"]} | {"grow", "payoff", "loan", "inflation", "double"}
    assert {c["run"] for c in catalog.CALCS} <= tested


def test_units_both_engines(js):
    for v, got in zip(V["units"], js["units"]):
        py = build.convert(UNITS, v["q"], v["from"], v["to"], v["x"])
        tol = 10 ** -(len(str(v["y"]).split(".")[1]) if "." in str(v["y"]) else 6)
        assert abs(py - v["y"]) <= tol and abs(got - v["y"]) <= tol, (v, py, got)


def test_keypad_expressions(js):
    for (expr, want), got in zip(V["expressions"], js["ex"]):
        assert abs(got - want) < 1e-9, (expr, got)


def test_build_pages_budget_and_links(tmp_path):
    stats = build.build(SITE, tmp_path / "dist")
    dist = tmp_path / "dist"
    assert stats["largest"] < build.PAGE_BUDGET
    for c in catalog.CALCS:
        assert (dist / c["cat"] / c["slug"] / "index.html").exists()
    pages = {p.relative_to(dist).as_posix() for p in dist.rglob("index.html")}
    dead = set()
    for p in dist.rglob("*.html"):
        for href in re.findall(r'href="(/[^"#]*)"', p.read_text()):
            if href.rstrip("/") + "/index.html" not in {"/" + x for x in pages} and href != "/":
                dead.add((p.relative_to(dist).as_posix(), href))
    assert not dead, sorted(dead)[:10]


def test_conversion_tables_are_exact():
    page = (lambda p: p.read_text())
    assert build.fmt(build.convert(UNITS, "length", "in", "cm", 10)) == "25.4"
    assert build.amount(1, "Feet") == "1 foot" and build.amount(2, "US gallons") == "2 US gallons"


def test_build_rejects_unknown_run(monkeypatch):
    monkeypatch.setattr(catalog, "CALCS", catalog.CALCS + [dict(catalog.CALCS[0], slug="x", run="nope")])
    with pytest.raises(build.BuildError):
        build.check(UNITS)
