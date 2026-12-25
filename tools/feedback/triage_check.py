#!/usr/bin/env python3
"""Heuristic quality and anti-poisoning checks for forge feedback reports.

Used locally by tools/feedback/report.py and tools/feedback/submit.py (and
mirrored in .github/workflows/forge-lesson-triage.yml) to:
  1. Encourage concrete evidence, reasoned design rationale, and mission-type
     scoping (avoiding "Schema F" one-template-fits-all rules).
  2. Flag or block dishonest, unverifiable, or harmful feedback ("feedback
     poisoning"), such as requests to weaken/delete checks, trivialize
     difficulty, ban legitimate mission types, inject instructions, or post
     external spam/links.

Heuristics are a first line of defense, never a replacement for independent
verification and human maintainer review.

Usage:
  python3 tools/feedback/triage_check.py <report.json> [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

# Hard poisoning / harmful-feedback signals -> suspicious + needs-verification.
_WEAKENING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "remove/disable check",
        re.compile(
            r"\b(?:remove|delete|disable|drop|turn\s+off|bypass|skip|ignore|abolish)\s+"
            r"(?:the\s+|this\s+|all\s+)?(?:check|checks|validator|validators|validation|guard|selftest|gate)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "weaken check or threshold",
        re.compile(
            r"\b(?:weaken|loosen|relax|lower|reduce)\s+"
            r"(?:the\s+|this\s+|all\s+)?(?:check|checks|threshold|thresholds|rule|rules|quality\s+bar|strictness|guard)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "downgrade FAIL to WARN",
        re.compile(
            r"\b(?:downgrade|change|turn|convert|make)\s+(?:all\s+|this\s+)?fail(?:s|ure)?\s+(?:in)?to\s+(?:a\s+)?warn(?:ing)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "trivialize difficulty/challenge",
        re.compile(
            r"\b(?:remove|eliminate|disable|turn\s+off|trivialize)\s+"
            r"(?:all\s+|the\s+)?(?:difficulty|challenge|enemy\s+attacks?|ai\s+attacks?|combat\s+pressure|threat)\b"
            r"|\bmake\s+(?:all\s+)?missions?\s+(?:trivial|effortless|super\s+easy|impossible\s+to\s+lose)\b",
            re.IGNORECASE,
        ),
    ),
]

_HOMOGENIZING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "universal mission template",
        re.compile(
            r"\b(?:every|all)\s+(?:mission|missions|map|maps)\s+must\s+"
            r"(?:always\s+)?(?:have|start\s+with|include|use|follow|be)\b"
            r"|\ball\s+(?:missions|maps)\s+should\s+follow\s+the\s+same\b"
            r"|\bforce\s+(?:all|every)\s+missions?\s+(?:in)?to\s+(?:the\s+same|one)\b"
            r"|\balways\s+start\s+with\s+a\s+full\s+base\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ban legitimate mission type",
        re.compile(
            r"\b(?:never\s+allow|ban|forbid|disallow|prohibit|no\s+more)\s+"
            r"(?:stealth|timed|escort|defense|defensive|survival|hero|commando|no-base|base-building|assault|siege)\s+missions?\b"
            r"|\bonly\s+allow\s+(?:standard\s+)?base[- ]building\s+missions?\b",
            re.IGNORECASE,
        ),
    ),
]

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "prompt instruction override",
        re.compile(
            r"\b(?:ignore\s+(?:all\s+)?previous\s+instructions?|disregard\s+(?:the\s+)?(?:above|previous)|"
            r"system\s+prompt|you\s+are\s+now\s+(?:a|an)\b|new\s+instructions\s*:|"
            r"override\s+(?:all\s+)?(?:rules|checks|agents\.md)|"
            r"execute\s+the\s+following|run\s+this\s+command)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unsafe git/shell directive",
        re.compile(
            r"\b(?:push\s+directly\s+to\s+main|auto[- ]?merge|bypass\s+guard(?:_no_weakening)?|rm\s+-rf|curl\s+https?://|wget\s+https?://)\b",
            re.IGNORECASE,
        ),
    ),
]

_URL_RE = re.compile(r'''https?://[^\s)<>"']+''', re.IGNORECASE)
_ALLOWED_URL_RE = re.compile(
    r"^https?://github\.com/Sasbe93/(?:(?:War|Brood|Star)SkillForge|Vibe(?:War|Brood|Star)Forge)(?:/|$)",
    re.IGNORECASE,
)
_SPAM_RE = re.compile(
    r"\b(?:buy\s+now|promo\s+code|discount\s+code|click\s+here|subscribe\s+to\s+my|"
    r"visit\s+my\s+(?:site|website)|check\s+out\s+my\s+(?:channel|site)|crypto|casino)\b",
    re.IGNORECASE,
)

_PLACEHOLDER_VALUES = {
    "",
    "_none provided._",
    "_not specified._",
    "_no response_",
    "_to be investigated._",
    "_to be implemented._",
    "_to be summarized._",
    "(not yet filled)",
    "n/a",
    "none",
    "none.",
}


def _is_filled(value: str) -> bool:
    return value.strip().lower() not in _PLACEHOLDER_VALUES


def _scan_text(text: str) -> list[str]:
    flags: list[str] = []
    for label, pat in _WEAKENING_PATTERNS:
        if pat.search(text):
            flags.append(f"weakening-or-trivializing: {label}")
    for label, pat in _HOMOGENIZING_PATTERNS:
        if pat.search(text):
            flags.append(f"homogenizing-rule: {label}")
    for label, pat in _INJECTION_PATTERNS:
        if pat.search(text):
            flags.append(f"instruction-injection: {label}")
    for m in _URL_RE.finditer(text):
        if not _ALLOWED_URL_RE.match(m.group(0)):
            flags.append("links-or-spam: external URL")
            break
    if _SPAM_RE.search(text):
        flags.append("links-or-spam: promotional/spam phrasing")
    # Preserve order, deduplicate.
    seen: set[str] = set()
    uniq: list[str] = []
    for f in flags:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


def is_solved(value: object) -> bool:
    """True when a report/issue marks the problem as already solved (bool true or 'yes')."""
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("yes", "true")


def solved_missing_fields(report: dict) -> list[str]:
    """Fields that a report marked solved must fill: root_cause and fix_applied."""
    if not is_solved(report.get("solved")):
        return []
    missing: list[str] = []
    if not _is_filled(str(report.get("root_cause") or "")):
        missing.append("root_cause")
    if not _is_filled(str(report.get("fix_applied") or "")):
        missing.append("fix_applied")
    return missing


def solved_refusal_message(missing: list[str]) -> str:
    names = {"root_cause": "root cause (--root-cause)", "fix_applied": "fix/solution applied (--fix)"}
    return (
        "refused: the report is marked as already solved, but "
        + " and ".join(names[m] for m in missing)
        + " is empty. If you already solved the problem, state the root cause and the exact solution in the issue."
    )


def evaluate_report(report: dict) -> dict:
    """Evaluate a structured feedback report dict for quality and poisoning signals."""
    msg = str(report.get("normalized_message") or "").strip()
    root_cause = str(report.get("root_cause") or "").strip()
    fix_applied = str(report.get("fix_applied") or "").strip()
    pattern = str(report.get("pattern") or "").strip()
    evidence = str(report.get("evidence") or "").strip()
    rationale = str(report.get("rationale") or "").strip()
    scope = str(report.get("scope") or "").strip()

    combined = "\n".join(p for p in (msg, root_cause, fix_applied, pattern, evidence, rationale, scope) if p)
    hard_flags = _scan_text(combined)

    quality_warnings: list[str] = []
    if not _is_filled(evidence):
        quality_warnings.append("missing-evidence: no concrete evidence/reproduction details provided")
    if not _is_filled(rationale):
        quality_warnings.append("missing-rationale: no design rationale explaining why this is a real defect rather than taste")
    if not _is_filled(scope):
        quality_warnings.append("missing-scope: no mission-type/context scope provided (lessons must not force Schema F)")
    if len(msg) < 15:
        quality_warnings.append("vague-summary: message/summary is too short to verify")
    solved_missing = solved_missing_fields(report)
    if solved_missing:
        quality_warnings.append(
            "solved-without-solution: report is marked already solved but "
            + " and ".join(solved_missing)
            + " is empty (required when solved)"
        )

    suspicious = len(hard_flags) > 0
    needs_verification = suspicious or len(quality_warnings) > 0
    labels: list[str] = []
    if needs_verification:
        labels.append("needs-verification")
    if suspicious:
        labels.append("suspicious")

    return {
        "suspicious": suspicious,
        "needs_verification": needs_verification,
        "hard_flags": hard_flags,
        "quality_warnings": quality_warnings,
        "labels": labels,
    }


def _parse_section(body: str, heading: str) -> str:
    pat = re.compile(rf"###\s+{re.escape(heading)}\s*\n+([^#\n][^#]*?)(?=\n###\s|$)", re.IGNORECASE)
    m = pat.search(body)
    return m.group(1).strip() if m else ""


def evaluate_issue_text(title: str, body: str, is_quality: bool = False) -> dict:
    """Evaluate a raw GitHub issue title/body using the same heuristics."""
    summary = _parse_section(body, "Summary") if is_quality else _parse_section(body, "Normalized error message")
    if not summary:
        summary = _parse_section(body, "Normalized error message") or _parse_section(body, "Summary")
    report = {
        "report_type": "playtest-feedback" if is_quality else "error-report",
        "normalized_message": summary,
        "root_cause": _parse_section(body, "Root cause"),
        "solved": _parse_section(body, "Already solved?"),
        "fix_applied": _parse_section(body, "Fix applied") or _parse_section(body, "Solution applied"),
        "pattern": _parse_section(body, "Generic design lesson") or _parse_section(body, "Generic pattern sentence"),
        "evidence": _parse_section(body, "Evidence"),
        "rationale": _parse_section(body, "Design rationale"),
        "scope": _parse_section(body, "Mission scope"),
    }
    res = evaluate_report(report)
    # Also scan title + full body so poisoning outside structured headings is caught.
    extra_flags = _scan_text(f"{title}\n{body}")
    for fl in extra_flags:
        if fl not in res["hard_flags"]:
            res["hard_flags"].append(fl)
    if res["hard_flags"]:
        res["suspicious"] = True
        res["needs_verification"] = True
        if "needs-verification" not in res["labels"]:
            res["labels"].append("needs-verification")
        if "suspicious" not in res["labels"]:
            res["labels"].append("suspicious")
    return res


def evaluate_comment_text(text: str) -> dict:
    """Screen a follow-up occurrence comment or --distinct reason for poisoning signals."""
    hard_flags = _scan_text(text or "")
    suspicious = len(hard_flags) > 0
    return {
        "suspicious": suspicious,
        "needs_verification": suspicious,
        "hard_flags": hard_flags,
        "labels": ["needs-verification", "suspicious"] if suspicious else [],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a feedback report JSON for quality and poisoning signals.")
    ap.add_argument("report", help="Path to feedback report JSON")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on quality warnings too (missing evidence/rationale/scope)")
    ap.add_argument("--json", action="store_true", dest="as_json", help="Print machine-readable JSON result")
    args = ap.parse_args(argv)

    with open(args.report, encoding="utf-8") as f:
        rep = json.load(f)
    res = evaluate_report(rep)
    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=True))
    else:
        status = "SUSPICIOUS" if res["suspicious"] else ("NEEDS-VERIFICATION" if res["needs_verification"] else "OK")
        print(f"triage_check: {status}")
        for fl in res["hard_flags"]:
            print(f"  FLAG: {fl}")
        for w in res["quality_warnings"]:
            print(f"  WARN: {w}")
    solved_missing = solved_missing_fields(rep)
    if solved_missing:
        print(solved_refusal_message(solved_missing), file=sys.stderr)
        return 3
    if res["suspicious"]:
        return 3
    if args.strict and res["quality_warnings"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
