"""The approval digest: every scripted job on one page, for the owner's daily ~10 minutes.

``vidpipe review`` writes ``work/review/<date>.md``. Jobs that fail the finance
compliance check are listed first and marked BLOCKED; the rest are ordered by
retention-lint score, so the strongest scripts are at the top. Approving still
happens one job at a time with ``vidpipe approve <job>``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import compliance, scriptlint


def rows(cfg, queue) -> list[dict]:
    out = []
    for job in queue.all("scripted"):
        script = job.path("script.md")
        text = script.read_text(encoding="utf-8") if script.exists() else ""
        findings = compliance.check_job(job, cfg.get("disclaimer", ""))
        out.append({
            "job": job,
            "lint": scriptlint.lint(text, cfg.get("script")),
            "findings": findings,
            "blocked": compliance.has_errors(findings),
            "narration": scriptlint.narration(text),
        })
    out.sort(key=lambda r: (not r["blocked"], -r["lint"]["score"]))
    return out


def _ref_line(job) -> str:
    refs = job.data.get("references") or []
    if not refs:
        return f"source: {job.data.get('source', 'seed')}"
    r = refs[0]
    label = r.get("source") or r.get("channel") or r.get("kind", "")
    return f"source: {job.data.get('source')} · [{r.get('title', '')[:80]}]({r.get('url', '')}) {label}".strip()


def write(cfg, queue, now: datetime | None = None) -> tuple[Path, list[dict]]:
    now = now or datetime.now(timezone.utc)
    data = rows(cfg, queue)
    folder = Path(cfg.workdir) / "review"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y-%m-%d}.md"
    lines = [f"# Scripts to approve, {now:%Y-%m-%d}", "",
             f"{len(data)} scripted job(s). Approve with `python3 -m vidpipe approve <job>`, "
             "or `reject <job> --note \"why\"`.", ""]
    for r in data:
        job, lint, pub = r["job"], r["lint"], r["job"].data.get("publish", {})
        status = "BLOCKED by compliance" if r["blocked"] else f"retention {lint['score']}/100"
        lines += [
            f"## {job.id}", "",
            f"**{status}** · {lint['words']} words, about {lint['seconds']}s · {_ref_line(job)}", "",
            f"- **Hook:** {lint['hook'] or pub.get('hook', '')}",
            f"- **Title:** {pub.get('title', '')}",
            f"- **Caption:** {pub.get('caption') or pub.get('description', '')}",
            f"- **Hashtags:** {' '.join(pub.get('hashtags', []))}",
        ]
        tpl = job.data.get("template")
        if tpl:
            lines.append(f"- **Look:** {tpl['id']} ({tpl.get('reason', '')})")
        if job.path("math.md").exists():
            checked = [ln[2:] for ln in job.path("math.md").read_text(encoding="utf-8").splitlines()
                       if ln.startswith("- ")]
            lines += ["- **Numbers checked:**"] + [f"  - {c}" for c in checked]
        else:
            lines.append("- **Numbers checked:** none yet (run `python3 -m vidpipe calc ... --job` for each worked number)")
        if job.path("candidates.md").exists():
            lines.append(f"- **Other angles considered:** `{job.path('candidates.md')}`")
        if r["findings"]:
            lines += ["", "Compliance:", "```", compliance.format_findings(r["findings"]), "```"]
        if lint["notes"]:
            lines += ["", "Retention notes:"] + [f"- {n.text}" for n in lint["notes"]]
        lines += ["", "> " + (r["narration"] or "(no narration found)"), "",
                  f"`python3 -m vidpipe approve {job.id}`", ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, data
