"""Finance-content checks run before a script can be approved.

Errors block approval (they are the claims most likely to get a video removed,
demonetized or to mislead viewers). Warnings are shown for a human to judge.
This is a safety net, not legal review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RULES = [
    ("error", "guaranteed-returns", r"\bguarantee(?:d|s)?\b[^.\n]{0,40}\b(?:returns?|profits?|income|gains?|money)\b"),
    ("error", "risk-free", r"\brisk[- ]free\b(?![^.\n]{0,30}\b(?:rate|treasur))"),
    ("error", "get-rich-quick", r"\b(?:get rich (?:quick|fast)|overnight millionaire|double your money (?:fast|overnight|in \d+ (?:days?|weeks?)))\b"),
    ("error", "buy-sell-call", r"\b(?:you should|go|must) (?:buy|sell|short)\b[^.\n]{0,25}(?:\$[A-Z]{1,5}\b|\bstock\b|\bshares?\b|\bcoin\b)"),
    ("error", "ticker-call", r"\b(?:buy|sell|short)\s+\$[A-Z]{1,5}\b"),
    ("error", "crypto-pump", r"\b(?:next|easy)\s+\d{2,4}x\b|\bto the moon\b"),
    ("warning", "income-claim", r"\b(?:make|makes|made|making|earn|earns|earned|earning|profit|pull in)\b[^.\n]{0,30}\$\s?\d[\d,]*(?:\.\d+)?\s*k?\s*(?:a|per|/)\s*(?:day|week|month)\b"),
    ("warning", "absolute-claim", r"\b(?:always|never) (?:lose|loses|fails?|goes? down|goes? up)\b"),
    ("warning", "tax-legal-advice", r"\b(?:avoid|dodge) (?:all )?taxes\b|\btax loophole\b"),
    ("warning", "nfa-hedge", r"\bnot (?:financial|investment) advice,? but\b"),
    ("warning", "named-product-promo", r"\b(?:use my (?:code|link)|sign up (?:with|using) my)\b"),
]

_COMPILED = [(sev, name, re.compile(pat, re.IGNORECASE)) for sev, name, pat in RULES]


@dataclass
class Finding:
    severity: str
    rule: str
    text: str
    line: int


def check_text(text: str) -> list[Finding]:
    findings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for sev, name, rx in _COMPILED:
            for m in rx.finditer(line):
                findings.append(Finding(sev, name, m.group(0), lineno))
    return findings


def check_job(job, disclaimer: str) -> list[Finding]:
    parts = []
    script = job.path("script.md")
    if script.exists():
        parts.append(script.read_text(encoding="utf-8"))
    meta = job.data.get("publish", {})
    parts += [meta.get("title", ""), meta.get("description", ""), meta.get("caption", "")]
    findings = check_text("\n".join(p for p in parts if p))
    if not script.exists():
        findings.append(Finding("error", "missing-script", "script.md not found", 0))
    if not meta.get("title"):
        findings.append(Finding("error", "missing-title", "publish.title is empty", 0))
    if not disclaimer:
        findings.append(Finding("warning", "no-disclaimer", "config disclaimer is empty", 0))
    return findings


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == "error" for f in findings)


def format_findings(findings: list[Finding]) -> str:
    if not findings:
        return "compliance: clean"
    return "\n".join(f"{f.severity.upper():7} {f.rule:22} line {f.line}: {f.text}" for f in findings)
