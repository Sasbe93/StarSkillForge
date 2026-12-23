#!/usr/bin/env python3
"""Submit a sanitized error or playtest-feedback report as a GitHub issue.

Enforces separate consent keys in feedback/consent.json:
  - error-report uses 'consent'
  - playtest-feedback uses 'playtest_consent'

For each scope:
  - 'always': allowed to submit
  - 'ask' / 'unset': requires --approved-once after showing the exact report
  - 'no': always refused

Re-sanitizes all fields before building the issue body. Uses gh issue create
when available; otherwise prints a prefilled GitHub issue URL.

Usage:
  python3 tools/feedback/submit.py <report.json> [--approved-once] [--dry-run]
      [--url-only] [--repo owner/name] [--consent-file feedback/consent.json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from report import DEFAULT_CONSENT, load_config, read_consent  # noqa: E402
from sanitize import sanitize_report  # noqa: E402
from triage_check import evaluate_report  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))


def detect_repo_slug(override: str = "") -> str:
    if override:
        return override.strip()
    try:
        out = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
        m = re.search(r"github\.com[:/]([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?$", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    return load_config().get("repo", "Sasbe93/VibeWarForge")


def build_issue(report: dict) -> tuple[str, str, list[str], str]:
    """Return (title, body, labels, template_filename)."""
    clean = sanitize_report(report)
    rtype = clean.get("report_type") or "error-report"
    sig = clean.get("signature") or "0000000000000000"
    sev = clean.get("severity") or "error"

    if rtype == "playtest-feedback":
        cat = (clean.get("category") or "other").strip().lower()
        short = (clean.get("pattern") or clean.get("normalized_message") or cat).replace("\n", " ").strip()
        if len(short) > 72:
            short = short[:69].rstrip() + "..."
        title = f"[quality-feedback] {cat}: {short} ({sig})"
        body = "\n".join([
            "### Forge",
            clean.get("forge") or load_config().get("forge", ""),
            "",
            "### Game",
            clean.get("game") or load_config().get("game", ""),
            "",
            "### Category",
            cat,
            "",
            "### Severity",
            sev,
            "",
            "### Signature",
            sig,
            "",
            "### Summary",
            clean.get("normalized_message") or "_None provided._",
            "",
            "### Generic design lesson",
            clean.get("pattern") or "_To be summarized._",
            "",
            "### Evidence",
            clean.get("evidence") or "_None provided._",
            "",
            "### Design rationale",
            clean.get("rationale") or "_None provided._",
            "",
            "### Mission scope",
            clean.get("scope") or "_Not specified._",
            "",
            "### Optional credit name",
            clean.get("credit") or "_No response_",
            "",
            "### Sanitization confirmation",
            "- [x] I reviewed the exact sanitized text and confirm it contains no map names, story, personal data, paths, or game files.",
            "",
            f"<!-- forge-feedback-schema: {clean.get('schema_version', '1.0')} | type: playtest-feedback | timestamp: {clean.get('timestamp', '')} -->",
        ])
        labels = ["quality-feedback", f"category:{cat}", f"severity:{sev}"]
        return title, body, labels, "quality-feedback.yml"

    cid = clean.get("check_id") or "player-report"
    short = (clean.get("pattern") or clean.get("normalized_message") or cid).replace("\n", " ").strip()
    if len(short) > 72:
        short = short[:69].rstrip() + "..."
    title = f"[forge-lesson] {cid}: {short} ({sig})"
    body = "\n".join([
        "### Forge",
        clean.get("forge") or load_config().get("forge", ""),
        "",
        "### Game",
        clean.get("game") or load_config().get("game", ""),
        "",
        "### Check ID",
        cid,
        "",
        "### Severity",
        sev,
        "",
        "### Signature",
        sig,
        "",
        "### Normalized error message",
        clean.get("normalized_message") or "_None provided._",
        "",
        "### Root cause",
        clean.get("root_cause") or "_To be investigated._",
        "",
        "### Fix applied",
        clean.get("fix_applied") or "_To be implemented._",
        "",
        "### Generic pattern sentence",
        clean.get("pattern") or "_To be summarized._",
        "",
        "### Evidence",
        clean.get("evidence") or "_None provided._",
        "",
        "### Design rationale",
        clean.get("rationale") or "_None provided._",
        "",
        "### Mission scope",
        clean.get("scope") or "_Not specified._",
        "",
        "### Optional credit name",
        clean.get("credit") or "_No response_",
        "",
        "### Sanitization confirmation",
        "- [x] I reviewed the exact sanitized text and confirm it contains no personal data, paths, maps, mods, or game files.",
        "",
        f"<!-- forge-feedback-schema: {clean.get('schema_version', '1.0')} | type: error-report | timestamp: {clean.get('timestamp', '')} -->",
    ])
    labels = ["forge-lesson", f"severity:{sev}"]
    return title, body, labels, "forge-lesson.yml"


def build_prefilled_url(repo_slug: str, title: str, body: str, template: str = "forge-lesson.yml") -> str:
    base = f"https://github.com/{repo_slug}/issues/new"
    params = {"template": template, "title": title, "body": body}
    url = base + "?" + urllib.parse.urlencode(params)
    if len(url) > 7500:
        short_body = body[:3000].rstrip() + "\n\n_(Truncated to fit URL length; paste the rest from the local report JSON.)_"
        url = base + "?" + urllib.parse.urlencode({"template": template, "title": title, "body": short_body})
    return url


def check_consent_allowed(consent_state: str, approved_once: bool, scope: str = "error") -> tuple[bool, str]:
    key = "playtest_consent" if scope == "playtest" else "consent"
    if consent_state == "always":
        return True, f"{key} is 'always'"
    if consent_state == "no":
        return False, f"submission blocked: feedback/consent.json '{key}' is set to 'no'"
    if approved_once:
        return True, f"user approved this single {scope} submission (--approved-once)"
    return (
        False,
        f"submission blocked: '{key}' is '{consent_state}'. Show the exact sanitized report to the user first, "
        f"and re-run with --approved-once only after they say Yes (or save 'always' via report.py consent --scope {scope} --set always).",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Submit a sanitized forge error or playtest-feedback report as a GitHub issue.")
    ap.add_argument("report", help="Path to the report JSON in feedback/inbox/")
    ap.add_argument("--consent-file", default=DEFAULT_CONSENT)
    ap.add_argument("--approved-once", action="store_true", help="User explicitly approved submitting this report")
    ap.add_argument("--dry-run", action="store_true", help="Print title, labels, body, and URL without calling gh")
    ap.add_argument("--url-only", action="store_true", help="Print a prefilled GitHub issue URL instead of calling gh")
    ap.add_argument("--repo", default="", help="Override GitHub owner/repo slug")
    ap.add_argument("--strict", action="store_true", help="Refuse submission when evidence, rationale, or scope are missing")
    ap.add_argument("--allow-flagged", action="store_true", help="Maintainer testing only: do not block locally on suspicious flags")
    args = ap.parse_args(argv)

    with open(args.report, encoding="utf-8") as f:
        report = json.load(f)

    rtype = report.get("report_type") or "error-report"
    scope = "playtest" if rtype == "playtest-feedback" else "error"
    consent = read_consent(args.consent_file, scope=scope)
    allowed, reason = check_consent_allowed(consent, args.approved_once, scope=scope)
    if not allowed:
        print(reason, file=sys.stderr)
        return 2

    triage = evaluate_report(report)
    for w in triage["quality_warnings"]:
        print(f"WARN: {w}", file=sys.stderr)
    if triage["hard_flags"] and not args.allow_flagged:
        print("submission blocked by anti-poisoning check:", file=sys.stderr)
        for fl in triage["hard_flags"]:
            print(f"  FLAG: {fl}", file=sys.stderr)
        return 3
    if args.strict and triage["quality_warnings"]:
        print("submission blocked (--strict): fill --evidence, --rationale, and --scope before submitting.", file=sys.stderr)
        return 3

    repo_slug = detect_repo_slug(args.repo)
    title, body, labels, template = build_issue(report)
    url = build_prefilled_url(repo_slug, title, body, template=template)

    if args.dry_run:
        print(f"DRY RUN ({reason})")
        print(f"Repo: {repo_slug}")
        print(f"Template: {template}")
        print(f"Title: {title}")
        print(f"Labels: {', '.join(labels)}")
        print("---")
        print(body)
        print("---")
        print(f"Prefilled URL: {url}")
        return 0

    gh = shutil.which("gh")
    if args.url_only or not gh:
        if not gh and not args.url_only:
            print("GitHub CLI ('gh') not found. Open this prefilled URL to review and submit:")
        else:
            print("Prefilled GitHub issue URL:")
        print(url)
        return 0

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as tf:
        tf.write(body)
        body_path = tf.name
    try:
        cmd = [gh, "issue", "create", "--repo", repo_slug, "--title", title, "--body-file", body_path]
        for lb in labels:
            cmd += ["--label", lb]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print(res.stdout.strip())
            return 0
        print(f"gh issue create failed (exit {res.returncode}): {res.stderr.strip()}", file=sys.stderr)
        print("Fallback prefilled URL:")
        print(url)
        return 1
    finally:
        if os.path.exists(body_path):
            os.remove(body_path)


if __name__ == "__main__":
    raise SystemExit(main())
