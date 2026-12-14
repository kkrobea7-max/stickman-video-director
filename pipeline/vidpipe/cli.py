"""Command line: ``python3 -m vidpipe <command>`` (run from the ``pipeline/`` folder)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import buffer, calc, compliance, freshness, ideas, probe, publish, report, review, scriptlint, templates, voice, youtube
from .config import SECRET_KEYS, Config, MissingSecret, env_file_path, write_env_value
from .jobs import STATUSES, Queue


def _queue(cfg) -> Queue:
    return Queue(cfg.workdir)


def cmd_ideas(cfg, args):
    q = _queue(cfg)
    result = ideas.find_ideas(cfg, q, limit=args.limit, use_api=not args.no_api)
    path = ideas.write_report(result, cfg.workdir)
    if args.no_api:
        src = "seed topics only (--no-api)"
    else:
        src = ("YouTube trending" if result["used_api"] else "no YOUTUBE_API_KEY") + \
              f", {len(result['trending'])} trend topic(s), seeds"
    print(f"{len(result['created'])} new idea job(s) from {src}. Report: {path}")
    for jid in result["created"]:
        print("  " + jid)
    for err in result["errors"]:
        print("  error: " + err, file=sys.stderr)


def cmd_status(cfg, args):
    q = _queue(cfg)
    jobs = q.all(args.status)
    counts = {s: 0 for s in STATUSES}
    for j in q.all():
        counts[j.status] += 1
    print("  ".join(f"{s}:{n}" for s, n in counts.items() if n) or "queue is empty")
    for j in jobs:
        posts = ",".join(sorted(j.data.get("posts", {}))) or "-"
        print(f"{j.status:10} {j.id:52} posted:{posts}")


def cmd_show(cfg, args):
    job = _queue(cfg).get(args.job)
    print(json.dumps(job.data, indent=2, ensure_ascii=False))
    print(f"folder: {job.folder}")


def cmd_meta(cfg, args):
    job = _queue(cfg).get(args.job)
    pub = job.data.setdefault("publish", {})
    for field in ("title", "description", "caption", "hook", "publish_at"):
        value = getattr(args, field)
        if value is not None:
            pub[field] = value
    if args.hashtags is not None:
        pub["hashtags"] = [t for t in args.hashtags.replace(",", " ").split() if t]
    job.save()
    if job.status == "idea" and job.path("script.md").exists() and pub.get("title"):
        job.set_status("scripted")
    findings = compliance.check_job(job, cfg.get("disclaimer", ""))
    print(f"{job.id}: {job.status}")
    print(compliance.format_findings(findings))
    _print_lint(cfg, job)


def _print_lint(cfg, job):
    if job.path("script.md").exists():
        result = scriptlint.lint(job.path("script.md").read_text(encoding="utf-8"), cfg.get("script"))
        print(scriptlint.format_result(result))


def cmd_check(cfg, args):
    job = _queue(cfg).get(args.job)
    findings = compliance.check_job(job, cfg.get("disclaimer", ""))
    print(compliance.format_findings(findings))
    _print_lint(cfg, job)
    return 1 if compliance.has_errors(findings) else 0


def cmd_review(cfg, args):
    path, rows = review.write(cfg, _queue(cfg))
    if not rows:
        print("nothing to review (no scripted jobs)")
        return 0
    for r in rows:
        flag = "BLOCKED" if r["blocked"] else f"{r['lint']['score']:>3}/100"
        print(f"{flag:8} {r['job'].id:52} {r['lint']['hook'][:70]}")
    print(f"digest: {path}")


def cmd_approve(cfg, args):
    job = _queue(cfg).get(args.job)
    if job.status not in ("scripted", "idea"):
        print(f"{job.id} is {job.status}; only scripted jobs can be approved", file=sys.stderr)
        return 1
    findings = compliance.check_job(job, cfg.get("disclaimer", ""))
    if compliance.has_errors(findings) and not args.force:
        print(compliance.format_findings(findings))
        print("Not approved: fix the errors above, or pass --force if you have checked them.", file=sys.stderr)
        return 1
    job.set_status("approved", note="forced past compliance errors" if compliance.has_errors(findings) else None)
    print(f"approved {job.id}")


def cmd_reject(cfg, args):
    job = _queue(cfg).get(args.job)
    job.set_status("rejected", note=args.note)
    print(f"rejected {job.id}")


def cmd_voice(cfg, args):
    job = _queue(cfg).get(args.job)
    if job.status not in ("approved", "rendered") and not args.force:
        print(f"{job.id} is {job.status}; voice the script after it is approved (or pass --force)", file=sys.stderr)
        return 1
    engine = voice.settings(cfg).get("engine", "voicestudio")
    if engine != "voicestudio":
        print(f"voice.engine is {engine!r}: the stickman skill makes the narration while rendering")
        return 0
    try:
        rec = voice.make_narration(cfg, job, verify=False if args.no_verify else None)
    except voice.VoiceError as err:
        print(str(err), file=sys.stderr)
        return 3
    limit = float(voice.settings(cfg).get("verify", {}).get("max_word_error", 0.08))
    print(f"{job.id}:")
    print(voice.format_record(rec, limit))
    return 0 if rec.get("verified", True) else 4


def cmd_voices(cfg, args):
    try:
        items = voice.list_voices(cfg)
    except voice.VoiceError as err:
        print(str(err), file=sys.stderr)
        return 3
    for v in items:
        if v.get("type") == "profile":
            name_ok = "" if v.get("addressable_by_name") else "  (name is not unique: use the id)"
            print(f"{v['voice_id']:38} {v.get('name', '')}  [{v.get('language') or '-'}]{name_ok}")
    print("Set voice.voicestudio.voice in config.json to one of these names or ids.")


def cmd_calc(cfg, args):
    kind = args.kind
    if kind == "grow":
        res = calc.future_value(args.monthly, args.rate, args.years, args.lump,
                                periods_per_year=1 if args.yearly else 12)
    elif kind == "loan":
        res = calc.loan_payment(args.amount, args.rate, args.years)
    elif kind == "payoff":
        res = calc.payoff(args.amount, args.rate, args.payment)
    elif kind == "inflation":
        res = calc.real_value(args.amount, args.rate, args.years)
    else:
        res = calc.rule_of_72(args.rate)
    print(res["line"])
    if args.job:
        path = calc.record(_queue(cfg).get(args.job), res["line"])
        print(f"recorded in {path}")


def cmd_attach(cfg, args):
    q = _queue(cfg)
    job = q.get(args.job)
    if job.status not in ("approved", "rendered", "checked"):
        print(f"{job.id} is {job.status}; approve the script before attaching a render", file=sys.stderr)
        return 1
    if voice.is_stale(job):
        print("warning: script.md changed after narration.wav was made; rerun `vidpipe voice` and re-render",
              file=sys.stderr)
    path = q.attach_video(job, Path(args.video), copy=not args.no_copy)
    job.set_status("rendered")
    print(f"{job.id}: rendered -> {path}")


def cmd_qa(cfg, args):
    job = _queue(cfg).get(args.job)
    if job.status != "rendered":
        print(f"{job.id} is {job.status}; QA runs on rendered jobs", file=sys.stderr)
        return 1
    issues = []
    if args.passed and not args.skip_probe:
        try:
            issues = probe.problems(probe.probe(job.video_path()))
        except Exception as err:
            issues = [f"could not probe video: {err}"]
        if issues and not args.force:
            print("Technical check failed:\n  " + "\n  ".join(issues), file=sys.stderr)
            print("Fix the render, or pass --force to accept it anyway.", file=sys.stderr)
            return 1
    fresh_text = ""
    if args.passed and not args.skip_fresh:
        try:
            ok, fresh_text = _fresh(cfg, job)
        except freshness.Unavailable as err:
            ok, fresh_text = True, f"freshness: skipped ({err})"
        print(fresh_text)
        if not ok and not args.force:
            print("This video looks too much like a recent one. Re-render it in another template "
                  "(python3 -m vidpipe template pick <job>), or pass --force.", file=sys.stderr)
            return 1
    notes = (args.notes or "").strip()
    if fresh_text:
        notes += "\n\n" + fresh_text
    if issues:
        notes += "\n\nAccepted despite: " + "; ".join(issues)
    job.path("qa.md").write_text(notes + "\n", encoding="utf-8")
    if args.passed:
        job.set_status("checked", note="QA passed")
        print(f"{job.id}: checked, ready to post")
    else:
        job.set_status("approved", note="QA failed: " + (args.notes or "")[:200])
        print(f"{job.id}: sent back to approved for a re-render")


def cmd_template(cfg, args):
    if args.action == "list":
        q = _queue(cfg)
        hist = templates.history(q)
        for t in templates.load(cfg):
            uses = hist.count(t["id"])
            print(f"{templates.describe(t)}  used {uses}x")
        print(f"\nrecent: {', '.join(hist[:5]) or 'none'}  (avoid_recent = {templates.settings(cfg)['avoid_recent']})")
        return 0
    if not args.job:
        print("template pick needs a job id", file=sys.stderr)
        return 1
    job = _queue(cfg).get(args.job)
    tpl, reason = templates.pick(cfg, _queue(cfg), job, force=args.set)
    print(f"{job.id}: {tpl['name']} ({tpl['id']}) - {reason}")
    if tpl["kind"] == "kit":
        print(f"  copy templates/{tpl['example']} to work/renders/{job.id}/scene.py, rewrite its scenes for this script, then:")
        print(f"  python3 templates/kit/render.py work/renders/{job.id}/scene.py {job.folder} work/renders/{job.id}/final.mp4")
    else:
        print(f"  render with the directing-stickman-videos skill, Code Engine style {tpl.get('style')}, native 9:16")
    return 0


def _fresh(cfg, job):
    """Run the freshness gate on a job's video. Returns (passed, report_text)."""
    st = templates.settings(cfg)
    n = max(1, int(st["avoid_recent"]) + 1)
    others = [(j.id, v) for j, v in freshness.recent_videos(_queue(cfg), n, exclude_id=job.id)]
    if not others:
        return True, "freshness: no earlier videos to compare with"
    ok, rows = freshness.check(job.video_path(), others, float(st["gate"]))
    lines = [f"freshness vs {label}: look {s['look']:.2f} (colour {s['colour']:.2f}, layout {s['layout']:.2f}, "
             f"rhythm {s['rhythm']:.2f}){'  TOO CLOSE' if s['look'] >= st['gate'] else ''}" for label, s in rows]
    lines.append("freshness: PASS" if ok else f"freshness: FAIL (look >= {st['gate']}): re-render in another template")
    return ok, "\n".join(lines)


def cmd_fresh(cfg, args):
    job = _queue(cfg).get(args.job)
    if not job.video_path():
        print(f"{job.id} has no video attached", file=sys.stderr)
        return 1
    try:
        ok, text = _fresh(cfg, job)
    except freshness.Unavailable as err:
        print(str(err), file=sys.stderr)
        return 3
    print(text)
    return 0 if ok else 1


def cmd_publish(cfg, args):
    only = args.only.split(",") if args.only else None
    log = publish.run(cfg, _queue(cfg), dry_run=args.dry_run, only=only, job_id=args.job, max_jobs=args.max)
    if not log:
        print("nothing to post (no checked jobs)")
    for entry in log:
        print(json.dumps(entry, ensure_ascii=False))
    return 1 if any("error" in e for e in log) else 0


def cmd_report(cfg, args):
    result = report.collect(cfg, _queue(cfg), days=args.days)
    path = report.write(result, cfg.workdir)
    print(f"report: {path}")
    for err in result["errors"]:
        print("  error: " + err, file=sys.stderr)


def cmd_auth(cfg, args):
    if args.platform != "youtube":
        print("only 'youtube' needs this step", file=sys.stderr)
        return 1
    s = cfg.require("YT_CLIENT_ID", "YT_CLIENT_SECRET")
    token = youtube.authorize(s["YT_CLIENT_ID"], s["YT_CLIENT_SECRET"], port=args.port, open_browser=not args.no_browser)
    path = write_env_value("YT_REFRESH_TOKEN", token)
    print(f"saved YT_REFRESH_TOKEN to {path}")


def cmd_buffer_channels(cfg, args):
    for ch in buffer.channels(cfg):
        print(f"{ch['service']:10} channel={ch['id']}  org={ch['organization_id']}  {ch.get('displayName') or ch.get('name')}")


def cmd_doctor(cfg, args):
    print(f"config workdir: {cfg.workdir}")
    print(f"secrets file:   {env_file_path()}")
    for key in SECRET_KEYS:
        print(f"  {key:26} {'set' if cfg.secret(key) else '-'}")
    for tool in ("ffmpeg", "ffprobe", "node", "python3"):
        print(f"  {tool:26} {'found' if shutil.which(tool) else 'MISSING'}")
    needs = {
        "ideas (trending)": ["YOUTUBE_API_KEY"],
        "youtube": ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"],
        "instagram": ["IG_USER_ID", "IG_ACCESS_TOKEN"],
        "tiktok (buffer)": ["BUFFER_API_KEY", "BUFFER_ORG_ID", "BUFFER_TIKTOK_CHANNEL_ID"],
    }
    for name, keys in needs.items():
        missing = [k for k in keys if not cfg.secret(k)]
        print(f"{name:18} {'ready' if not missing else 'missing ' + ', '.join(missing)}")
    print(f"{'voice':18} {_voice_status(cfg)}")


def _voice_status(cfg) -> str:
    vs = voice.settings(cfg)
    if vs.get("engine", "voicestudio") != "voicestudio":
        return f"engine {vs.get('engine')!r} (the stickman skill makes the speech)"
    try:
        items = voice.list_voices(cfg, timeout=3)
    except voice.VoiceError:
        return "VoiceStudio not running at " + voice._base(cfg) + " (open the app before rendering)"
    want = (vs.get("voicestudio", {}) or {}).get("voice") or ""
    if not want:
        return "VoiceStudio ready, using its default voice (set voice.voicestudio.voice to your cloned voice)"
    key = want.strip().lower()
    found = any(v.get("voice_id") == want or (v.get("type") == "profile" and (v.get("name") or "").strip().lower() == key)
                for v in items)
    return f"VoiceStudio ready, voice {want!r} " + ("found" if found else "NOT FOUND (run: python3 -m vidpipe voices)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vidpipe", description=__doc__)
    p.add_argument("--config", help="path to config.json (default: pipeline/config.json or $VIDPIPE_CONFIG)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ideas", help="find trending finance Shorts and queue new idea jobs")
    s.add_argument("--limit", type=int)
    s.add_argument("--no-api", action="store_true", help="use seed topics only")
    s.set_defaults(fn=cmd_ideas)

    s = sub.add_parser("status", help="list jobs")
    s.add_argument("--status", choices=STATUSES)
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("show", help="print one job")
    s.add_argument("job")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("meta", help="set a job's title/caption/hashtags (marks it scripted once script.md exists)")
    s.add_argument("job")
    for field in ("title", "description", "caption", "hook", "hashtags"):
        s.add_argument(f"--{field}")
    s.add_argument("--publish-at", dest="publish_at", help="ISO 8601 UTC time to schedule (YouTube, TikTok)")
    s.set_defaults(fn=cmd_meta)

    s = sub.add_parser("check", help="run the finance compliance check and retention lint on a job")
    s.add_argument("job")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("review", help="write the approval digest for scripted jobs (work/review/<date>.md)")
    s.set_defaults(fn=cmd_review)

    s = sub.add_parser("approve", help="approve a scripted job (the human step)")
    s.add_argument("job")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_approve)

    s = sub.add_parser("reject", help="reject a job")
    s.add_argument("job")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_reject)

    s = sub.add_parser("voice", help="narrate an approved job with VoiceStudio and read the take back")
    s.add_argument("job")
    s.add_argument("--no-verify", action="store_true", help="skip the read-back transcription")
    s.add_argument("--force", action="store_true", help="voice a job that is not approved yet")
    s.set_defaults(fn=cmd_voice)

    s = sub.add_parser("voices", help="list your VoiceStudio voice profiles")
    s.set_defaults(fn=cmd_voices)

    s = sub.add_parser("calc", help="check a worked money number (grow, loan, payoff, inflation, double)")
    s.add_argument("kind", choices=["grow", "loan", "payoff", "inflation", "double"])
    s.add_argument("--rate", type=float, required=True, help="yearly %% (inflation %% for 'inflation')")
    s.add_argument("--years", type=float, default=0)
    s.add_argument("--monthly", type=float, default=0, help="grow: amount added each month")
    s.add_argument("--lump", type=float, default=0, help="grow: amount invested up front")
    s.add_argument("--yearly", action="store_true", help="grow: compound once a year instead of monthly")
    s.add_argument("--amount", type=float, default=0, help="loan principal, card balance, or future amount")
    s.add_argument("--payment", type=float, default=0, help="payoff: monthly payment")
    s.add_argument("--job", help="also record the line in that job's math.md")
    s.set_defaults(fn=cmd_calc)

    s = sub.add_parser("attach", help="attach the rendered MP4 to an approved job")
    s.add_argument("job")
    s.add_argument("video")
    s.add_argument("--no-copy", action="store_true", help="reference the file instead of copying it")
    s.set_defaults(fn=cmd_attach)

    s = sub.add_parser("qa", help="record the /watch quality check")
    s.add_argument("job")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--pass", dest="passed", action="store_true")
    g.add_argument("--fail", dest="passed", action="store_false")
    s.add_argument("--notes")
    s.add_argument("--force", action="store_true", help="pass even if the ffprobe check finds problems")
    s.add_argument("--skip-probe", action="store_true", help="skip the ffprobe check")
    s.add_argument("--skip-fresh", action="store_true", help="skip the freshness check against recent videos")
    s.set_defaults(fn=cmd_qa)

    s = sub.add_parser("template", help="list the video looks, or pick one for a job (rotates so looks don't repeat)")
    s.add_argument("action", choices=["list", "pick"])
    s.add_argument("job", nargs="?")
    s.add_argument("--set", help="use this template id instead of the automatic pick")
    s.set_defaults(fn=cmd_template)

    s = sub.add_parser("fresh", help="check a rendered video doesn't look like a copy of recent ones")
    s.add_argument("job")
    s.set_defaults(fn=cmd_fresh)

    s = sub.add_parser("publish", help="post checked jobs to enabled platforms")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--only", help="comma list: youtube,instagram,tiktok")
    s.add_argument("--max", type=int, help="post at most this many videos this run (spread 3 a day over 3 runs)")
    s.add_argument("--job")
    s.set_defaults(fn=cmd_publish)

    s = sub.add_parser("report", help="weekly results review")
    s.add_argument("--days", type=int, default=7)
    s.set_defaults(fn=cmd_report)

    s = sub.add_parser("auth", help="one-time OAuth for YouTube uploads")
    s.add_argument("platform", choices=["youtube"])
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_auth)

    s = sub.add_parser("buffer-channels", help="list Buffer organization and channel IDs")
    s.set_defaults(fn=cmd_buffer_channels)

    s = sub.add_parser("doctor", help="show which tools and secrets are set up")
    s.set_defaults(fn=cmd_doctor)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load(args.config)
    try:
        return args.fn(cfg, args) or 0
    except MissingSecret as err:
        print(str(err), file=sys.stderr)
        return 2
    except KeyError as err:
        print(str(err).strip("'\""), file=sys.stderr)
        return 1
