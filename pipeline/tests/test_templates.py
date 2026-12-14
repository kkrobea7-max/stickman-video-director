"""Template rotation and the freshness gate."""

import shutil
import subprocess
from pathlib import Path

import pytest

from vidpipe import cli, freshness, templates

ROOT = Path(__file__).resolve().parents[1]


def _job(queue, topic, narration=""):
    job = queue.create(topic)
    if narration:
        job.path("script.md").write_text(f"## Narration\n{narration}\n", encoding="utf-8")
    return job


def test_catalog_entries_are_complete():
    items = templates.load()
    ids = [t["id"] for t in items]
    assert len(ids) == len(set(ids))
    assert {"whiteboard", "night-tower", "paper-investigation", "kinetic-type"} <= set(ids)
    for t in items:
        assert t["kind"] in ("kit", "skill") and t["fits"]
        if t["kind"] == "kit":
            assert (ROOT / "templates" / t["example"]).exists(), t["example"]
        else:
            assert t["style"].startswith("B")
    assert (ROOT / "templates" / "kit" / "render.py").exists()
    assert (ROOT / "templates" / "kit" / "fonts" / "JetBrainsMono-Bold.ttf").exists()


def test_pick_matches_the_story(cfg, queue):
    job = _job(queue, "credit card minimum payment", "Your statement has a box about the minimum payment and the APR.")
    tpl, reason = templates.pick(cfg, queue, job)
    assert tpl["id"] == "paper-investigation" and "fits" in reason
    assert job.data["template"]["id"] == "paper-investigation"


def test_rotation_never_repeats_the_last_two_looks(cfg, queue):
    picked = []
    for i in range(6):  # six compound-interest stories in a row still get different looks
        job = _job(queue, f"compound interest {i}", "Invest $200 a month and let compound growth work for years.")
        picked.append(templates.pick(cfg, queue, job)[0]["id"])
    for a, b, c in zip(picked, picked[1:], picked[2:]):
        assert len({a, b, c}) == 3, picked
    assert picked[0] == "night-tower"


def test_rejected_jobs_do_not_count_and_force_overrides(cfg, queue):
    first = _job(queue, "rule of 72 doubling")
    assert templates.pick(cfg, queue, first)[0]["id"] == "kinetic-type"
    first.set_status("rejected")
    again = _job(queue, "rule of 72 doubling again")
    assert templates.pick(cfg, queue, again)[0]["id"] == "kinetic-type"
    third = _job(queue, "rule of 72 doubling third")
    assert templates.pick(cfg, queue, third, force="whiteboard")[0]["id"] == "whiteboard"
    with pytest.raises(KeyError):
        templates.pick(cfg, queue, third, force="nope")


def test_include_limits_the_rotation(cfg, queue):
    cfg.data["templates"] = {**templates.DEFAULTS, "include": ["whiteboard", "kinetic-type"], "avoid_recent": 5}
    ids = [templates.pick(cfg, queue, _job(queue, f"budget {i}"))[0]["id"] for i in range(4)]
    assert set(ids) == {"whiteboard", "kinetic-type"}
    assert all(a != b for a, b in zip(ids, ids[1:]))


def _fp(colour, layout, cuts, shot, motion):
    return {"colour": colour, "layout": layout, "cuts": cuts, "median_shot_s": shot, "motion": motion}


def test_similarity_scores_identical_high_and_different_low():
    a = _fp([0.0] * 17 + [1.0], [1, 2, 3, 4, 5, 6], 3, 10.0, 0.05)
    b = _fp([0.5] + [0.0] * 16 + [0.5], [6, 5, 4, 3, 2, 1], 29, 1.4, 0.4)
    assert freshness.similarity(a, a)["look"] == pytest.approx(1.0)
    assert freshness.similarity(a, b)["look"] < 0.5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_gate_flags_a_copy_and_passes_a_different_look(tmp_path):
    pytest.importorskip("numpy")

    def clip(name, src):
        out = tmp_path / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", "4", "-pix_fmt", "yuv420p", str(out)],
                       check=True)
        return out
    white = clip("a.mp4", "color=c=white:s=270x480:r=10,drawbox=x=40:y=60:w=80:h=200:c=black:t=4")
    same = clip("b.mp4", "color=c=white:s=270x480:r=10,drawbox=x=40:y=60:w=80:h=200:c=black:t=4")
    other = clip("c.mp4", "testsrc2=s=270x480:r=10")
    ok, rows = freshness.check(white, [("same", same)])
    assert not ok and rows[0][1]["look"] >= 0.5
    ok, rows = freshness.check(white, [("other", other)])
    assert ok


def test_cli_template_pick_and_list(cfg, queue, capsys, monkeypatch):
    job = _job(queue, "credit card statement fees")
    monkeypatch.setattr(cli.Config, "load", staticmethod(lambda path=None: cfg))
    assert cli.main(["template", "pick", job.id]) == 0
    assert "paper-investigation" in capsys.readouterr().out
    assert cli.main(["template", "list"]) == 0
    assert "used 1x" in capsys.readouterr().out
