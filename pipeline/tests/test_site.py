"""Calculator site: shared maths, per-video pages and the publish gate."""

import json
import math
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

from vidpipe import calc, captions, http, publish, site

SITE = Path(__file__).resolve().parents[2] / "site"
VECTORS = json.loads((SITE / "vectors.json").read_text())


def py_answer(v):
    i = v["in"]
    if v["kind"] == "grow":
        return {"value": calc.future_value(i["monthly"], i["rate"], i["years"], i.get("lump", 0))["value"]}
    if v["kind"] == "real":
        return {"value": calc.real_value(i["amount"], i["rate"], i["years"])["value"]}
    if v["kind"] == "payoff":
        r = calc.payoff(i["amount"], i["rate"], i["payment"])
        return {"months": None if math.isinf(r["months"]) else r["months"], "interest": r["interest"]}
    if v["kind"] == "loan":
        return calc.loan_payment(i["amount"], i["rate"], i["years"])
    return {"years": calc.rule_of_72(i["rate"])["years"]}


def close(got, want):
    if want is None:
        return got is None
    return round(got, 1) == want if isinstance(want, float) else round(got) == want


@pytest.mark.parametrize("vec", VECTORS, ids=lambda v: f"{v['kind']}-{json.dumps(v['in'])}")
def test_pipeline_maths_matches_shared_vectors(vec):
    got = py_answer(vec)
    for key, want in vec["out"].items():
        assert close(got[key], want), (key, got[key], want)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_site_maths_matches_shared_vectors():
    script = """
const C=require(process.argv[1]),V=require(process.argv[2]);const out=V.map(v=>{const i=v.in;
let r; if(v.kind==='grow')r=C.grow(i.monthly,i.rate,i.years,i.lump||0); else if(v.kind==='real')r=C.real(i.amount,i.rate,i.years);
else if(v.kind==='payoff'){r=C.payoff(i.amount,i.rate,i.payment); if(!isFinite(r.months))r={months:null};}
else if(v.kind==='loan')r=C.loan(i.amount,i.rate,i.years); else r=C.double(i.rate); return r;});
console.log(JSON.stringify(out));"""
    res = subprocess.run(["node", "-e", script, str(SITE / "src" / "calc.js"), str(SITE / "vectors.json")],
                         capture_output=True, text=True, check=True)
    for vec, got in zip(VECTORS, json.loads(res.stdout)):
        for key, want in vec["out"].items():
            assert close(got[key], want), (vec, key, got[key], want)


@pytest.fixture
def site_cfg(cfg, tmp_path):
    root = tmp_path / "site"
    shutil.copytree(SITE, root, ignore=shutil.ignore_patterns("dist", "videos"))
    (root / "videos").mkdir()
    cfg.data["site"] = {"root": str(root), "base_url": "", "require_page": True, "check_live": True}
    return cfg


def make_job(queue, title="Credit card box", sources=True):
    job = queue.create(title)
    body = "Hook line.\n"
    if sources:
        body += "\n## Sources\n- `vidpipe calc payoff --amount 5000 --rate 22 --payment 150`: 52 months\n- CFPB, Regulation Z\n"
    job.path("script.md").write_text(body, encoding="utf-8")
    job.data["publish"] = {"title": f"The {title.lower()} nobody reads", "hook": "Your statement hides a box."}
    job.save()
    return job


def test_add_writes_record_and_numbers_codes(site_cfg, queue):
    a = site.add(site_cfg, make_job(queue), "payoff", {"amount": 5000, "rate": 22, "payment": 150, "extra": 100},
                 series="fine-print")
    b = site.add(site_cfg, make_job(queue, "Rule of 72"), "double", {"rate": 24})
    assert (a["code"], b["code"]) == ("101", "102")
    rec = json.loads((site.root(site_cfg) / "videos" / "101.json").read_text())
    assert rec["inputs"]["payment"] == 150 and rec["series"] == "fine-print"
    assert rec["sources"][0] == "Our payoff calculation (amount 5000, rate 22, payment 150): 52 months"
    again = site.add(site_cfg, queue.get(rec["job"]), "payoff", {"amount": 5000, "rate": 22, "payment": 200})
    assert again["code"] == "101"  # re-adding keeps the code already on the video


def test_add_rejects_wrong_inputs_and_series(site_cfg, queue):
    job = make_job(queue)
    with pytest.raises(ValueError):
        site.add(site_cfg, job, "payoff", {"monthly": 200})
    with pytest.raises(ValueError):
        site.add(site_cfg, job, "payoff", {"amount": 1}, series="nope")


def test_gate_blocks_until_page_exists_and_is_live(site_cfg, queue, fake):
    job = make_job(queue)
    assert "no calculator page" in site.gate(site_cfg, job)
    site.add(site_cfg, job, "payoff", {"amount": 5000, "rate": 22, "payment": 150})
    assert site.gate(site_cfg, job) is None  # no base_url yet: the record is enough
    site_cfg.data["site"]["base_url"] = "https://money.pages.dev"
    fake.add("GET", "money.pages.dev/101/", status=404)
    assert "not live yet" in site.gate(site_cfg, job)
    fake.add("GET", "money.pages.dev/101/", status=200, body=b"<html>")
    assert site.gate(site_cfg, job) is None
    other = make_job(queue, "Mindset")
    site.skip(other, "no maths")
    assert site.gate(site_cfg, other) is None


def test_publish_holds_video_without_page(site_cfg, queue, tmp_path):
    job = make_job(queue)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\0")
    queue.attach_video(job, video)
    job.set_status("checked")
    posted = []
    up = {p: (lambda c, j, v, p=p: posted.append(p) or {"id": p}) for p in ("youtube", "instagram", "tiktok")}
    log = publish.run(site_cfg, queue, uploaders=up)
    assert posted == [] and "no calculator page" in log[0]["error"]
    site.add(site_cfg, queue.get(job.id), "payoff", {"amount": 5000, "rate": 22, "payment": 150})
    publish.run(site_cfg, queue, uploaders=up)
    assert sorted(posted) == ["instagram", "tiktok", "youtube"]


def test_captions_carry_the_code(site_cfg, queue):
    job = make_job(queue)
    site.add(site_cfg, job, "double", {"rate": 24})
    assert "link in bio, code 101" in captions.social(job, site_cfg, "tiktok")
    assert "code 101" in captions.youtube(job, site_cfg)["description"]


def test_build_makes_a_page_per_video(site_cfg, queue):
    root = site.root(site_cfg)
    for i, (kind, inputs) in enumerate([("payoff", {"amount": 5000, "rate": 22, "payment": 150}),
                                        ("grow", {"monthly": 200, "rate": 7, "years": 30}),
                                        ("double", {"rate": 24}), ("loan", {"amount": 30000, "rate": 7, "years": 5})]):
        site.add(site_cfg, make_job(queue, f"Video {i} <b>"), kind, inputs, series="one-rule")
    build = runpy.run_path(str(root / "build.py"))
    stats = build["build"](root)
    dist = root / "dist"
    assert stats["videos"] == 4 and stats["largest"] < 100_000
    page = (dist / "101" / "index.html").read_text()
    assert '"payment": 150' in page and "&lt;b&gt;" in page and "<b>\"" not in page
    home = (dist / "index.html").read_text()
    assert home.index("/104/") < home.index("/101/")  # newest first
    assert '"codes": ["104", "103", "102", "101"]' in home
    for k in ("grow", "payoff", "loan", "inflation", "double", "series/one-rule"):
        assert (dist / k / "index.html").exists()


def test_build_refuses_bad_records(site_cfg):
    root = site.root(site_cfg)
    build = runpy.run_path(str(root / "build.py"))
    (root / "videos" / "101.json").write_text(json.dumps({"code": "101", "title": "x", "calc": "magic", "date": "2026-12-14"}))
    with pytest.raises(build["BuildError"]):
        build["build"](root)
    (root / "videos" / "101.json").write_text(json.dumps({"code": "101", "title": "x", "calc": "grow",
                                                          "inputs": {"payment": 1}, "date": "2026-12-14"}))
    with pytest.raises(build["BuildError"]):
        build["build"](root)


def test_publish_max_spreads_videos_over_runs(cfg, queue, tmp_path):
    for i in range(3):
        job = make_job(queue, f"Video {i}")
        video = tmp_path / f"v{i}.mp4"
        video.write_bytes(b"\0")
        queue.attach_video(job, video)
        job.set_status("checked")
    up = {p: (lambda c, j, v: {"id": j.id}) for p in ("youtube", "instagram", "tiktok")}
    publish.run(cfg, queue, uploaders=up, max_jobs=1)
    assert len(queue.all("published")) == 1
    publish.run(cfg, queue, uploaders=up, max_jobs=1)
    assert len(queue.all("published")) == 2
