#!/usr/bin/env python3
"""Design check: run the two outside design linters on the built site.

- Hallmark's sloplint (https://github.com/kkrobea7-max/hallmark) reads the stylesheet's
  stamp and renders every page at eight widths. The home page is checked as a page,
  the calculators, about, privacy and 404 as app screens.
- Impeccable's detector (https://github.com/kkrobea7-max/impeccable) renders every page
  at a phone, tablet, laptop and wide width and reports UI anti-patterns.

Pass means no Hallmark FAIL or unwaived REFLEX and no Impeccable finding.

    python3 site/build.py && python3 site/design_check.py

Tools are found through HALLMARK_DIR (a hallmark checkout) and IMPECCABLE_BIN (the
impeccable launcher or binary), else beside this repository (../hallmark,
../impeccable), else `npx impeccable`. Both need Chrome: set CHROME_PATH, and
HALLMARK_PUPPETEER to a folder where puppeteer-core is installed. Exit code 0 is a
pass, 1 a fail, 2 tools missing.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

SITE = Path(__file__).resolve().parent
DIST = Path(os.environ.get("DESIGN_DIST") or SITE / "dist")
REPO = SITE.parent
VIEWPORTS = ("390x844", "768x1024", "1440x900", "1920x1080")


def find_tools() -> tuple[Path | None, list[str] | None]:
    hm = Path(os.environ.get("HALLMARK_DIR", REPO.parent / "hallmark"))
    sloplint = hm / "skills/hallmark/scripts/sloplint.mjs"
    imp = os.environ.get("IMPECCABLE_BIN") or str(REPO.parent / "impeccable/skill/scripts/impeccable")
    if Path(imp).is_file():
        imp_cmd = [imp]
    elif shutil.which("npx"):
        imp_cmd = ["npx", "--yes", "impeccable"]
    else:
        imp_cmd = None
    return (sloplint if sloplint.is_file() else None), imp_cmd


def pages() -> list[str]:
    out = ["/"]
    for p in sorted(DIST.rglob("index.html")):
        rel = p.parent.relative_to(DIST).as_posix()
        if rel != "." and not rel.startswith("."):
            out.append(f"/{rel}/")
    return out + ["/404.html"]


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(DIST))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def hallmark(sloplint: Path, base: str, paths: list[str]) -> list[str]:
    css = sorted((DIST / "assets").glob("style.*.css"))
    env = {**os.environ, "IMPECCABLE_NO_TELEMETRY": "1"}
    bad = []
    for scope, group in (("page", ["/"]), ("app", [p for p in paths if p != "/"])):
        cmd = ["node", str(sloplint), *map(str, css), "--scope", scope, "--render"]
        for p in group:
            cmd += ["--url", base + p]
        res = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO, env=env, timeout=900)
        out = res.stdout + res.stderr
        if "render tier not run" in out:
            raise RuntimeError("Hallmark could not start Chrome: " + out.split("render tier not run", 1)[1][:300])
        bad += [f"[{scope}] {line.strip()}" for line in out.splitlines() if re.match(r"\s+(FAIL|REFLEX)\b", line)]
    shutil.rmtree(REPO / ".hallmark", ignore_errors=True)
    return bad


def impeccable(cmd: list[str], base: str, paths: list[str]) -> list[str]:
    env = {**os.environ, "DO_NOT_TRACK": "1", "IMPECCABLE_NO_TELEMETRY": "1"}
    bad = []
    for vp in VIEWPORTS:
        res = subprocess.run([*cmd, "detect", "--json", "--viewport", vp, *[base + p for p in paths]],
                             capture_output=True, text=True, env=env, timeout=900)
        try:
            found = json.loads(res.stdout or "[]")
        except json.JSONDecodeError:
            raise RuntimeError(f"Impeccable did not run: {res.stderr[:300]}")
        bad += [f"[{vp}] {f['antipattern']} {f['file'].replace(base, '')}: {f['snippet'][:120]}" for f in found]
    return bad


def main() -> int:
    if not (DIST / "index.html").is_file():
        print("build the site first: python3 site/build.py", file=sys.stderr)
        return 2
    sloplint, imp = find_tools()
    if not sloplint or not imp:
        print(f"tools missing: hallmark={sloplint} impeccable={imp}", file=sys.stderr)
        return 2
    srv, base = serve()
    try:
        paths = pages()
        problems = hallmark(sloplint, base, paths) + impeccable(imp, base, paths)
    finally:
        srv.shutdown()
    for p in problems:
        print(p)
    print(f"design check: {len(paths)} pages, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
