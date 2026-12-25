#!/usr/bin/env python3
"""Create, inspect, and manage structured error and playtest-feedback reports.

Writes one sanitized JSON file per finding into feedback/inbox/ (git-ignored
in the forge repository) so errors and playtest quality lessons can be
reviewed, consented to, and submitted to improve the forge.

Usage:
  python3 tools/feedback/report.py add --check-id ID --severity SEV --message MSG
      [--report-type error-report|playtest-feedback] [--category CAT]
      [--solved yes|no] [--root-cause TEXT] [--fix TEXT] [--pattern TEXT] [--credit HANDLE]
      [--redact a,b] [--inbox feedback/inbox] [--consent-file feedback/consent.json]
  python3 tools/feedback/report.py show <report.json>
  python3 tools/feedback/report.py list [--inbox feedback/inbox]
  python3 tools/feedback/report.py consent [--scope error|playtest|all]
      [--set always|ask|no] [--credit HANDLE] [--file feedback/consent.json]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
from typing import Iterable

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from sanitize import normalize_for_signature, sanitize_report, sanitize_text  # noqa: E402
from triage_check import evaluate_report, is_solved, solved_missing_fields, solved_refusal_message  # noqa: E402

SCHEMA_VERSION = "1.0"
REPORT_TYPES = ("error-report", "playtest-feedback")
PLAYTEST_CATEGORIES = ("fun", "difficulty", "pacing", "balance", "clarity", "broken", "other")
SEVERITIES = ("map-does-not-start", "blocker", "error", "warn")
CONSENT_CHOICES = ("always", "ask", "no")
CONSENT_SCOPES = ("error", "playtest", "all")
DEFAULT_INBOX = os.path.join("feedback", "inbox")
DEFAULT_CONSENT = os.path.join("feedback", "consent.json")
REPO_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))


def load_config() -> dict:
    cfg_path = os.path.join(_HERE, "config.json")
    if os.path.isfile(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            return json.load(f)
    name = os.path.basename(REPO_ROOT)
    return {"forge": name, "game": "unknown", "repo": f"Sasbe93/{name}"}


def forge_version() -> str:
    vp = os.path.join(REPO_ROOT, "VERSION")
    if os.path.isfile(vp):
        return open(vp, encoding="utf-8").read().strip()
    return "0.0.0"


def utc_now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def compute_signature(check_id: str, message: str, extra_terms: Iterable[str] | None = None) -> str:
    """Stable 16-hex-char SHA-256 signature of check_id + normalized message."""
    cid = (check_id or "unknown").strip().lower()
    norm = normalize_for_signature(message, extra_terms=extra_terms)
    payload = f"{cid}\n{norm}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def read_consent_record(path: str = DEFAULT_CONSENT) -> dict:
    if not os.path.isfile(path):
        return {"consent": "unset", "playtest_consent": "unset", "credit": "", "updated_at": ""}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        err_state = data.get("consent", "unset")
        if err_state not in (*CONSENT_CHOICES, "unset"):
            err_state = "unset"
        pt_state = data.get("playtest_consent", "unset")
        if pt_state not in (*CONSENT_CHOICES, "unset"):
            pt_state = "unset"
        return {
            "consent": err_state,
            "playtest_consent": pt_state,
            "credit": str(data.get("credit", "") or "").strip(),
            "updated_at": str(data.get("updated_at", "") or ""),
        }
    except Exception:
        return {"consent": "unset", "playtest_consent": "unset", "credit": "", "updated_at": ""}


def read_consent(path: str = DEFAULT_CONSENT, scope: str = "error") -> str:
    rec = read_consent_record(path)
    return rec["playtest_consent"] if scope == "playtest" else rec["consent"]


def write_consent(
    state: str,
    path: str = DEFAULT_CONSENT,
    credit: str | None = None,
    scope: str = "error",
) -> dict:
    if state not in CONSENT_CHOICES:
        raise ValueError(f"consent must be one of {CONSENT_CHOICES}, got {state!r}")
    if scope not in CONSENT_SCOPES:
        raise ValueError(f"scope must be one of {CONSENT_SCOPES}, got {scope!r}")
    existing = read_consent_record(path)
    rec = {
        "consent": state if scope in ("error", "all") else existing["consent"],
        "playtest_consent": state if scope in ("playtest", "all") else existing["playtest_consent"],
        "credit": existing["credit"] if credit is None else sanitize_text(credit, max_len=64),
        "updated_at": utc_now_iso(),
    }
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2, ensure_ascii=True)
        f.write("\n")
    return rec


def make_report(
    check_id: str,
    severity: str,
    message: str,
    root_cause: str = "",
    fix_applied: str = "",
    pattern: str = "",
    credit: str = "",
    consent_state: str | None = None,
    extra_terms: Iterable[str] | None = None,
    consent_file: str = DEFAULT_CONSENT,
    timestamp: str | None = None,
    report_type: str = "error-report",
    category: str = "",
    evidence: str = "",
    rationale: str = "",
    scope: str = "",
    solved: bool | str | None = None,
) -> dict:
    if severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}, got {severity!r}")
    if report_type not in REPORT_TYPES:
        raise ValueError(f"report_type must be one of {REPORT_TYPES}, got {report_type!r}")
    clean_cat = (category or "").strip().lower()
    if clean_cat and clean_cat not in PLAYTEST_CATEGORIES:
        raise ValueError(f"category must be one of {PLAYTEST_CATEGORIES}, got {category!r}")
    if report_type == "playtest-feedback" and not clean_cat:
        clean_cat = "other"

    cfg = load_config()
    consent_rec = read_consent_record(consent_file)
    consent_scope = "playtest" if report_type == "playtest-feedback" else "error"
    c_state = consent_state or (consent_rec["playtest_consent"] if consent_scope == "playtest" else consent_rec["consent"])
    if c_state == "unset":
        c_state = "pending"

    default_cid = "playtest-feedback" if report_type == "playtest-feedback" else "player-report"
    clean_check = sanitize_text(check_id or default_cid, extra_terms=extra_terms, max_len=100)
    clean_msg = sanitize_text(message, extra_terms=extra_terms, max_len=600)
    sig_input = f"{clean_cat}\n{message}" if report_type == "playtest-feedback" else message
    sig = compute_signature(clean_check, sig_input, extra_terms=extra_terms)
    chosen_credit = credit or consent_rec.get("credit", "")
    report = {
        "schema_version": SCHEMA_VERSION,
        "report_type": report_type,
        "category": clean_cat,
        "forge": cfg["forge"],
        "forge_version": forge_version(),
        "game": cfg["game"],
        "check_id": clean_check,
        "severity": severity,
        "normalized_message": clean_msg,
        "signature": sig,
        "solved": is_solved(solved),
        "root_cause": sanitize_text(root_cause, extra_terms=extra_terms, max_len=600),
        "fix_applied": sanitize_text(fix_applied, extra_terms=extra_terms, max_len=600),
        "pattern": sanitize_text(pattern, extra_terms=extra_terms, max_len=400),
        "evidence": sanitize_text(evidence, extra_terms=extra_terms, max_len=600),
        "rationale": sanitize_text(rationale, extra_terms=extra_terms, max_len=600),
        "scope": sanitize_text(scope, extra_terms=extra_terms, max_len=200),
        "timestamp": timestamp or utc_now_iso(),
        "consent_state": c_state,
        "credit": sanitize_text(chosen_credit, extra_terms=extra_terms, max_len=64) if chosen_credit else "",
    }
    missing = solved_missing_fields(report)
    if missing:
        raise ValueError(solved_refusal_message(missing))
    return report


def write_report(report: dict, inbox: str = DEFAULT_INBOX) -> str:
    os.makedirs(inbox, exist_ok=True)
    clean = sanitize_report(report)
    ts = (clean.get("timestamp") or utc_now_iso()).replace("-", "").replace(":", "")
    sig = clean.get("signature") or "0000000000000000"
    base = f"{ts}_{sig}"
    path = os.path.join(inbox, f"{base}.json")
    n = 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(inbox, f"{base}_{n}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2, ensure_ascii=True)
        f.write("\n")
    return path


def format_report(report: dict) -> str:
    """Return the exact sanitized plain-text report shown to the user."""
    clean = sanitize_report(report)
    rtype = clean.get("report_type") or "error-report"
    lines = [
        f"Report type: {rtype}",
        f"Forge: {clean.get('forge', '')} ({clean.get('forge_version', '')})",
        f"Game: {clean.get('game', '')}",
    ]
    if rtype == "playtest-feedback":
        lines.append(f"Category: {clean.get('category', '') or 'other'}")
    else:
        lines.append(f"Check ID: {clean.get('check_id', '')}")
    lines += [
        f"Severity: {clean.get('severity', '')}",
        f"Signature: {clean.get('signature', '')}",
        f"Timestamp: {clean.get('timestamp', '')}",
        f"Consent state: {clean.get('consent_state', '')}",
    ]
    if rtype == "playtest-feedback":
        lines += [
            f"Summary: {clean.get('normalized_message', '')}",
            f"Generic design lesson: {clean.get('pattern', '') or '(not yet filled)'}",
        ]
    else:
        lines += [
            f"Normalized error message: {clean.get('normalized_message', '')}",
            f"Root cause: {clean.get('root_cause', '') or '(not yet filled)'}",
            f"Fix applied: {clean.get('fix_applied', '') or '(not yet filled)'}",
            f"Generic pattern sentence: {clean.get('pattern', '') or '(not yet filled)'}",
        ]
    lines.append(f"Already solved: {'yes' if is_solved(clean.get('solved')) else 'no'}")
    if rtype == "playtest-feedback":
        lines += [
            f"Root cause: {clean.get('root_cause', '') or '(not yet filled)'}",
            f"Solution applied: {clean.get('fix_applied', '') or '(not yet filled)'}",
        ]
    lines += [
        f"Evidence: {clean.get('evidence', '') or '(not yet filled)'}",
        f"Design rationale: {clean.get('rationale', '') or '(not yet filled)'}",
        f"Mission scope: {clean.get('scope', '') or '(not yet filled)'}",
    ]
    if clean.get("credit"):
        lines.append(f"Credit name: {clean['credit']}")
    return "\n".join(lines)


def emit_from_failures(
    failures: Iterable[tuple[str, str]],
    inbox: str = DEFAULT_INBOX,
    consent_file: str = DEFAULT_CONSENT,
    severity: str = "error",
) -> list[str]:
    """Emit sanitized inbox reports for (check_id, message) failures. Never raises."""
    written: list[str] = []
    try:
        for check_id, msg in failures:
            if not msg:
                continue
            rep = make_report(
                check_id=check_id,
                severity=severity,
                message=msg,
                consent_file=consent_file,
                report_type="error-report",
            )
            written.append(write_report(rep, inbox=inbox))
    except Exception:
        pass
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Create and inspect structured forge error and playtest-feedback reports.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Write a sanitized JSON report into feedback/inbox/")
    p_add.add_argument("--report-type", default="error-report", choices=REPORT_TYPES)
    p_add.add_argument("--category", default="", choices=("", *PLAYTEST_CATEGORIES))
    p_add.add_argument("--check-id", default="", help="Check id/name, 'player-report', or 'playtest-feedback'")
    p_add.add_argument("--severity", required=True, choices=SEVERITIES)
    p_add.add_argument("--message", required=True, help="Raw or normalized error message / playtest summary")
    p_add.add_argument("--solved", default="no", choices=("yes", "no"), help="Already solved? 'yes' requires --root-cause and --fix (the exact solution)")
    p_add.add_argument("--root-cause", default="", help="Short root cause description")
    p_add.add_argument("--fix", default="", help="Fix applied")
    p_add.add_argument("--pattern", default="", help="Generic pattern sentence / generic design lesson")
    p_add.add_argument("--evidence", default="", help="Concrete observation, check output, or reproducible symptom")
    p_add.add_argument("--rationale", default="", help="Why this is a real defect/lesson rather than personal taste")
    p_add.add_argument("--scope", default="", help="Mission types/context where this applies (avoid Schema F)")
    p_add.add_argument("--credit", default="", help="Optional GitHub handle for CHANGELOG credit")
    p_add.add_argument("--redact", default="", help="Comma-separated custom terms to strip")
    p_add.add_argument("--inbox", default=DEFAULT_INBOX)
    p_add.add_argument("--consent-file", default=DEFAULT_CONSENT)

    p_show = sub.add_parser("show", help="Print the exact sanitized text of a report JSON")
    p_show.add_argument("report", help="Path to report JSON")

    p_list = sub.add_parser("list", help="List reports in the inbox")
    p_list.add_argument("--inbox", default=DEFAULT_INBOX)

    p_con = sub.add_parser("consent", help="Read or update feedback submission consent")
    p_con.add_argument("--scope", default="error", choices=CONSENT_SCOPES, help="Consent scope: error, playtest, or all")
    p_con.add_argument("--set", dest="state", choices=CONSENT_CHOICES, help="Save consent choice")
    p_con.add_argument("--credit", default=None, help="Optional GitHub handle for CHANGELOG credit")
    p_con.add_argument("--file", default=DEFAULT_CONSENT)

    args = ap.parse_args(argv)
    if args.cmd == "add":
        terms = [t.strip() for t in args.redact.split(",") if t.strip()]
        cid = args.check_id or ("playtest-feedback" if args.report_type == "playtest-feedback" else "player-report")
        try:
            rep = make_report(
                check_id=cid,
                severity=args.severity,
                message=args.message,
                root_cause=args.root_cause,
                fix_applied=args.fix,
                pattern=args.pattern,
                credit=args.credit,
                extra_terms=terms,
                consent_file=args.consent_file,
                report_type=args.report_type,
                category=args.category,
                evidence=args.evidence,
                rationale=args.rationale,
                scope=args.scope,
                solved=args.solved,
            )
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        out = write_report(rep, inbox=args.inbox)
        print(f"wrote {out}")
        print("---")
        print(format_report(rep))
        check = evaluate_report(rep)
        if check["hard_flags"] or check["quality_warnings"]:
            print("---")
            for fl in check["hard_flags"]:
                print(f"FLAG (suspicious): {fl}")
            for w in check["quality_warnings"]:
                print(f"WARN (quality): {w}")
        return 0
    if args.cmd == "show":
        with open(args.report, encoding="utf-8") as f:
            rep = json.load(f)
        print(format_report(rep))
        return 0
    if args.cmd == "list":
        if not os.path.isdir(args.inbox):
            print("inbox empty (0 reports)")
            return 0
        files = sorted(fn for fn in os.listdir(args.inbox) if fn.endswith(".json"))
        for fn in files:
            fp = os.path.join(args.inbox, fn)
            try:
                rep = json.load(open(fp, encoding="utf-8"))
                rtype = rep.get("report_type") or "error-report"
                print(f"{fn}  [{rtype}/{rep.get('severity')}] {rep.get('check_id')} sig={rep.get('signature')}")
            except Exception as e:
                print(f"{fn}  [unreadable: {e}]")
        print(f"{len(files)} report(s)")
        return 0
    if args.cmd == "consent":
        if args.state:
            rec = write_consent(args.state, path=args.file, credit=args.credit, scope=args.scope)
            print(json.dumps(rec, indent=2, ensure_ascii=True))
        else:
            print(json.dumps(read_consent_record(args.file), indent=2, ensure_ascii=True))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
