#!/usr/bin/env python3
"""Submit a sanitized error or playtest-feedback report as a GitHub issue.

Enforces separate consent keys in feedback/consent.json:
  - error-report uses 'consent'
  - playtest-feedback uses 'playtest_consent'

For each scope:
  - 'always': allowed to submit
  - 'ask' / 'unset': requires --approved-once after showing the exact report
  - 'no': always refused

Before creating a new issue, checks OPEN issues in the target repository for:
  1. Exact 16-hex signature match -> does NOT create a duplicate; posts a
     sanitized occurrence comment on the existing open issue instead.
  2. Clearly similar open issues (same check_id/category and strongly
     overlapping title/summary) -> pauses without filing and asks the caller
     to either comment on an existing issue (--comment-on <n>) or confirm
     the report is genuinely distinct (--distinct "<one-line reason>").

Re-sanitizes all fields and screens both issues and comments with
triage_check.py before sending. Uses gh when available; otherwise falls back
to the GitHub REST API for open-issue lookup and prints a prefilled URL or
sanitized comment text.

Usage:
  python3 tools/feedback/submit.py <report.json> [--approved-once] [--dry-run]
      [--url-only] [--repo owner/name] [--consent-file feedback/consent.json]
      [--comment-on N | --distinct "reason"] [--open-issues-json path]
      [--solved yes|no] [--root-cause TEXT] [--fix TEXT]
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
import urllib.error
import urllib.parse
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from report import DEFAULT_CONSENT, load_config, read_consent  # noqa: E402
from sanitize import sanitize_report, sanitize_text  # noqa: E402
from triage_check import (  # noqa: E402
    evaluate_comment_text,
    evaluate_report,
    is_solved,
    solved_missing_fields,
    solved_refusal_message,
)

REPO_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "has", "have", "had", "not", "but", "into", "onto", "when", "where", "which",
    "while", "should", "must", "can", "will", "would", "could", "none",
    "provided", "specified", "map", "maps", "mission", "missions", "error",
    "fail", "failed", "check", "player", "report", "issue", "instead", "without",
    "only", "also", "then", "than", "them", "they", "their", "there", "these",
    "those", "being", "been", "does", "did", "not", "before", "after", "during",
})

_SIG_RE = re.compile(r"\b([0-9a-f]{16})\b", re.IGNORECASE)
_TITLE_SIG_RE = re.compile(r"\(([0-9a-f]{16})\)", re.IGNORECASE)
_TITLE_PREFIX_RE = re.compile(r"^\[(forge-lesson|quality-feedback)\]\s+([^:]+):\s*", re.IGNORECASE)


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
    return load_config().get("repo", "Sasbe93/WarSkillForge")


def _parse_section(body: str, heading: str) -> str:
    pat = re.compile(rf"###\s+{re.escape(heading)}\s*\n+([^#\n][^#]*?)(?=\n###\s|$)", re.IGNORECASE)
    m = pat.search(body or "")
    return m.group(1).strip() if m else ""


def _stem_token(tok: str) -> str:
    if len(tok) >= 6 and tok.endswith("ing"):
        return tok[:-3]
    if len(tok) >= 5 and tok.endswith("ed"):
        return tok[:-2]
    if len(tok) >= 5 and tok.endswith("es"):
        return tok[:-2]
    if len(tok) >= 4 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _tokenize(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9_]+", (text or "").lower()):
        if len(raw) < 3 or raw.isdigit() or raw in _STOPWORDS:
            continue
        stem = _stem_token(raw)
        if len(stem) >= 3 and stem not in _STOPWORDS:
            tokens.add(stem)
    return tokens


def _normalize_labels(raw_labels: object) -> list[str]:
    if not isinstance(raw_labels, list):
        return []
    out: list[str] = []
    for item in raw_labels:
        if isinstance(item, dict) and item.get("name"):
            out.append(str(item["name"]).strip().lower())
        elif isinstance(item, str) and item.strip():
            out.append(item.strip().lower())
    return out


def extract_issue_signature(issue: dict) -> str:
    body = str(issue.get("body") or "")
    title = str(issue.get("title") or "")
    sec = _parse_section(body, "Signature")
    m = _SIG_RE.search(sec)
    if m:
        return m.group(1).lower()
    m = _TITLE_SIG_RE.search(title)
    if m:
        return m.group(1).lower()
    return ""


def extract_issue_key(issue: dict, is_quality: bool) -> str:
    body = str(issue.get("body") or "")
    title = str(issue.get("title") or "")
    labels = _normalize_labels(issue.get("labels"))
    if is_quality:
        cat = _parse_section(body, "Category").strip().lower()
        if cat:
            return cat
        for lb in labels:
            if lb.startswith("category:"):
                return lb.split(":", 1)[1].strip().lower()
    else:
        cid = _parse_section(body, "Check ID").strip().lower()
        if cid:
            return cid
    m = _TITLE_PREFIX_RE.match(title)
    if m:
        return m.group(2).strip().lower()
    return ""


def _issue_is_quality(issue: dict) -> bool | None:
    labels = _normalize_labels(issue.get("labels"))
    title = str(issue.get("title") or "").strip().lower()
    if "quality-feedback" in labels or title.startswith("[quality-feedback]"):
        return True
    if "forge-lesson" in labels or title.startswith("[forge-lesson]"):
        return False
    return None


def _issue_similarity_text(issue: dict, is_quality: bool) -> str:
    title = str(issue.get("title") or "")
    body = str(issue.get("body") or "")
    clean_title = _TITLE_PREFIX_RE.sub("", title)
    clean_title = _TITLE_SIG_RE.sub("", clean_title).strip()
    if is_quality:
        parts = [
            clean_title,
            _parse_section(body, "Summary"),
            _parse_section(body, "Generic design lesson"),
        ]
    else:
        parts = [
            clean_title,
            _parse_section(body, "Normalized error message"),
            _parse_section(body, "Generic pattern sentence"),
        ]
    return " ".join(p for p in parts if p)


def fetch_open_issues(repo_slug: str, type_label: str) -> list[dict]:
    """Fetch OPEN issues of the given type label via gh CLI or GitHub REST API."""
    gh = shutil.which("gh")
    if gh:
        try:
            res = subprocess.run(
                [
                    gh, "issue", "list",
                    "--repo", repo_slug,
                    "--state", "open",
                    "--label", type_label,
                    "--limit", "100",
                    "--json", "number,title,body,url,labels",
                ],
                capture_output=True, text=True, timeout=20,
            )
            if res.returncode == 0:
                data = json.loads(res.stdout or "[]")
                if isinstance(data, list):
                    return [
                        {
                            "number": int(it["number"]),
                            "title": str(it.get("title") or ""),
                            "body": str(it.get("body") or ""),
                            "url": str(it.get("url") or f"https://github.com/{repo_slug}/issues/{it['number']}"),
                            "labels": _normalize_labels(it.get("labels")),
                        }
                        for it in data
                        if isinstance(it, dict) and it.get("number") is not None
                    ]
        except Exception:
            pass

    url = (
        f"https://api.github.com/repos/{repo_slug}/issues"
        f"?state=open&labels={urllib.parse.quote(type_label)}&per_page=100"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "forge-feedback-submit",
    }
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        if not isinstance(raw, list):
            return []
        out: list[dict] = []
        for it in raw:
            if not isinstance(it, dict) or "pull_request" in it or it.get("number") is None:
                continue
            out.append({
                "number": int(it["number"]),
                "title": str(it.get("title") or ""),
                "body": str(it.get("body") or ""),
                "url": str(it.get("html_url") or it.get("url") or f"https://github.com/{repo_slug}/issues/{it['number']}"),
                "labels": _normalize_labels(it.get("labels")),
            })
        return out
    except Exception as exc:
        print(
            f"WARN: could not query open issues for {repo_slug} ({exc}); proceeding without remote dedup check.",
            file=sys.stderr,
        )
        return []


def find_duplicate_issues(report: dict, open_issues: list[dict]) -> dict:
    """Return {'exact': [issue, ...], 'similar': [(score, issue), ...]} against OPEN issues."""
    clean = sanitize_report(report)
    is_quality = (clean.get("report_type") or "error-report") == "playtest-feedback"
    sig = str(clean.get("signature") or "").strip().lower()
    report_key = (
        (clean.get("category") or "other").strip().lower()
        if is_quality
        else (clean.get("check_id") or "player-report").strip().lower()
    )
    report_text = " ".join(
        p for p in (clean.get("pattern") or "", clean.get("normalized_message") or "") if p
    )
    report_tokens = _tokenize(report_text)

    exact: list[dict] = []
    similar: list[tuple[float, dict]] = []

    for issue in open_issues:
        if not isinstance(issue, dict) or "pull_request" in issue or issue.get("number") is None:
            continue
        kind = _issue_is_quality(issue)
        if kind is not None and kind != is_quality:
            continue

        issue_sig = extract_issue_signature(issue)
        if sig and issue_sig == sig:
            exact.append(issue)
            continue

        issue_key = extract_issue_key(issue, is_quality)
        if not issue_key or issue_key != report_key or not report_tokens:
            continue

        issue_tokens = _tokenize(_issue_similarity_text(issue, is_quality))
        if not issue_tokens:
            continue
        shared = report_tokens & issue_tokens
        if len(shared) < 3:
            continue
        jaccard = len(shared) / len(report_tokens | issue_tokens)
        overlap = len(shared) / min(len(report_tokens), len(issue_tokens))
        if jaccard >= 0.30 or overlap >= 0.50:
            similar.append((round(max(jaccard, overlap), 3), issue))

    exact.sort(key=lambda it: int(it["number"]))
    similar.sort(key=lambda pair: (-pair[0], int(pair[1]["number"])))
    return {"exact": exact, "similar": similar}


def build_occurrence_comment(report: dict) -> str:
    """Build a sanitized follow-up occurrence comment for an existing open issue."""
    clean = sanitize_report(report)
    rtype = clean.get("report_type") or "error-report"
    sig = clean.get("signature") or "0000000000000000"
    sev = clean.get("severity") or "error"
    forge = clean.get("forge") or load_config().get("forge", "")
    game = clean.get("game") or load_config().get("game", "")

    if rtype == "playtest-feedback":
        cat = (clean.get("category") or "other").strip().lower()
        lines = [
            "### Additional occurrence (sanitized)",
            f"- **Forge:** {forge} ({game})",
            f"- **Category:** {cat}",
            f"- **Severity:** {sev}",
            f"- **Signature:** `{sig}`",
            "",
            "### Summary",
            clean.get("normalized_message") or "_None provided._",
            "",
            "### Already solved?",
            "yes" if is_solved(clean.get("solved")) else "no",
            "",
            "### Root cause",
            clean.get("root_cause") or "_To be investigated._",
            "",
            "### Solution applied",
            clean.get("fix_applied") or "_To be implemented._",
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
            f"<!-- forge-feedback-occurrence: schema={clean.get('schema_version', '1.0')} | type=playtest-feedback | signature={sig} | timestamp={clean.get('timestamp', '')} -->",
        ]
        return "\n".join(lines)

    cid = clean.get("check_id") or "player-report"
    lines = [
        "### Additional occurrence (sanitized)",
        f"- **Forge:** {forge} ({game})",
        f"- **Check ID:** {cid}",
        f"- **Severity:** {sev}",
        f"- **Signature:** `{sig}`",
        "",
        "### Normalized error message",
        clean.get("normalized_message") or "_None provided._",
        "",
        "### Already solved?",
        "yes" if is_solved(clean.get("solved")) else "no",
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
        f"<!-- forge-feedback-occurrence: schema={clean.get('schema_version', '1.0')} | type=error-report | signature={sig} | timestamp={clean.get('timestamp', '')} -->",
    ]
    return "\n".join(lines)


def build_issue(report: dict, distinct_reason: str = "") -> tuple[str, str, list[str], str]:
    """Return (title, body, labels, template_filename)."""
    clean = sanitize_report(report)
    rtype = clean.get("report_type") or "error-report"
    sig = clean.get("signature") or "0000000000000000"
    sev = clean.get("severity") or "error"
    clean_distinct = sanitize_text(distinct_reason.replace("\n", " ").strip()) if distinct_reason else ""

    if rtype == "playtest-feedback":
        cat = (clean.get("category") or "other").strip().lower()
        short = (clean.get("pattern") or clean.get("normalized_message") or cat).replace("\n", " ").strip()
        if len(short) > 72:
            short = short[:69].rstrip() + "..."
        title = f"[quality-feedback] {cat}: {short} ({sig})"
        sections = [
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
            "### Already solved?",
            "yes" if is_solved(clean.get("solved")) else "no",
            "",
            "### Root cause",
            clean.get("root_cause") or "_To be investigated._",
            "",
            "### Solution applied",
            clean.get("fix_applied") or "_To be implemented._",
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
        ]
        if clean_distinct:
            sections.extend([
                "### Distinct from existing open issues",
                clean_distinct,
                "",
            ])
        sections.extend([
            "### Optional credit name",
            clean.get("credit") or "_No response_",
            "",
            "### Sanitization confirmation",
            "- [x] I reviewed the exact sanitized text and confirm it contains no map names, story, personal data, paths, or game files.",
            "",
            f"<!-- forge-feedback-schema: {clean.get('schema_version', '1.0')} | type: playtest-feedback | timestamp: {clean.get('timestamp', '')} -->",
        ])
        body = "\n".join(sections)
        labels = ["quality-feedback", f"category:{cat}", f"severity:{sev}"]
        return title, body, labels, "quality-feedback.yml"

    cid = clean.get("check_id") or "player-report"
    short = (clean.get("pattern") or clean.get("normalized_message") or cid).replace("\n", " ").strip()
    if len(short) > 72:
        short = short[:69].rstrip() + "..."
    title = f"[forge-lesson] {cid}: {short} ({sig})"
    sections = [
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
        "### Already solved?",
        "yes" if is_solved(clean.get("solved")) else "no",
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
    ]
    if clean_distinct:
        sections.extend([
            "### Distinct from existing open issues",
            clean_distinct,
            "",
        ])
    sections.extend([
        "### Optional credit name",
        clean.get("credit") or "_No response_",
        "",
        "### Sanitization confirmation",
        "- [x] I reviewed the exact sanitized text and confirm it contains no personal data, paths, maps, mods, or game files.",
        "",
        f"<!-- forge-feedback-schema: {clean.get('schema_version', '1.0')} | type: error-report | timestamp: {clean.get('timestamp', '')} -->",
    ])
    body = "\n".join(sections)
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


def _post_issue_comment(
    repo_slug: str,
    issue_number: int,
    comment_body: str,
    reason: str,
    dry_run: bool,
    url_only: bool,
) -> int:
    issue_url = f"https://github.com/{repo_slug}/issues/{issue_number}"
    if dry_run:
        print(f"DRY RUN ({reason}) — commenting on existing issue #{issue_number} (no new issue created)")
        print(f"Repo: {repo_slug}")
        print(f"Issue: #{issue_number} ({issue_url})")
        print("---")
        print(comment_body)
        print("---")
        return 0

    gh = shutil.which("gh")
    if url_only or not gh:
        if not gh and not url_only:
            print(f"GitHub CLI ('gh') not found. Post this sanitized comment on existing issue #{issue_number} instead of filing a duplicate:")
        else:
            print(f"Existing issue #{issue_number} URL (comment instead of filing a duplicate):")
        print(f"{issue_url}#new_comment_field")
        print("---")
        print(comment_body)
        print("---")
        return 0

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as tf:
        tf.write(comment_body)
        body_path = tf.name
    try:
        cmd = [gh, "issue", "comment", str(issue_number), "--repo", repo_slug, "--body-file", body_path]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            out = res.stdout.strip() or issue_url
            print(f"Commented on existing issue #{issue_number}: {out}")
            return 0
        print(f"gh issue comment failed (exit {res.returncode}): {res.stderr.strip()}", file=sys.stderr)
        print(f"Fallback issue URL: {issue_url}#new_comment_field")
        print(comment_body)
        return 1
    finally:
        if os.path.exists(body_path):
            os.remove(body_path)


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
    ap.add_argument("--comment-on", type=int, default=0, metavar="N", help="Comment on existing open issue #N instead of filing a new issue")
    ap.add_argument("--distinct", default="", metavar="REASON", help="One-line reason why this report is distinct from similar open issues")
    ap.add_argument("--open-issues-json", default="", help="Optional path to a JSON list of open issues (for offline testing/mocking)")
    ap.add_argument("--solved", default=None, choices=("yes", "no"), help="Already solved? 'yes' marks the report solved and requires a root cause and fix/solution")
    ap.add_argument("--root-cause", default=None, help="Override/fill the report's root cause before submitting")
    ap.add_argument("--fix", default=None, help="Override/fill the report's fix/solution applied before submitting")
    args = ap.parse_args(argv)

    if args.comment_on and args.distinct:
        print("error: --comment-on and --distinct cannot be used together.", file=sys.stderr)
        return 2
    if args.comment_on < 0:
        print("error: --comment-on requires a positive issue number.", file=sys.stderr)
        return 2

    with open(args.report, encoding="utf-8") as f:
        report = json.load(f)

    if args.solved == "yes":
        report["solved"] = True
    elif args.solved == "no" and is_solved(report.get("solved")):
        print("error: --solved no cannot clear a report that is marked as already solved.", file=sys.stderr)
        sys.exit(2)
    if args.root_cause is not None:
        report["root_cause"] = sanitize_text(args.root_cause, max_len=600)
    if args.fix is not None:
        report["fix_applied"] = sanitize_text(args.fix, max_len=600)
    solved_missing = solved_missing_fields(report)
    if solved_missing:
        print(solved_refusal_message(solved_missing), file=sys.stderr)
        return 2

    rtype = report.get("report_type") or "error-report"
    scope = "playtest" if rtype == "playtest-feedback" else "error"
    type_label = "quality-feedback" if rtype == "playtest-feedback" else "forge-lesson"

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

    distinct_reason = ""
    if args.distinct:
        distinct_reason = sanitize_text(args.distinct.replace("\n", " ").strip())
        if len(distinct_reason) < 10:
            print("error: --distinct requires a clear one-line reason (at least 10 characters).", file=sys.stderr)
            return 2
        distinct_triage = evaluate_comment_text(distinct_reason)
        if distinct_triage["hard_flags"] and not args.allow_flagged:
            print("submission blocked by anti-poisoning check on --distinct reason:", file=sys.stderr)
            for fl in distinct_triage["hard_flags"]:
                print(f"  FLAG: {fl}", file=sys.stderr)
            return 3

    repo_slug = detect_repo_slug(args.repo)

    if args.comment_on:
        comment_body = build_occurrence_comment(report)
        comment_triage = evaluate_comment_text(comment_body)
        if comment_triage["hard_flags"] and not args.allow_flagged:
            print("comment blocked by anti-poisoning check:", file=sys.stderr)
            for fl in comment_triage["hard_flags"]:
                print(f"  FLAG: {fl}", file=sys.stderr)
            return 3
        return _post_issue_comment(
            repo_slug=repo_slug,
            issue_number=args.comment_on,
            comment_body=comment_body,
            reason=reason,
            dry_run=args.dry_run,
            url_only=args.url_only,
        )

    open_issues: list[dict]
    if args.open_issues_json:
        with open(args.open_issues_json, encoding="utf-8") as f:
            loaded = json.load(f)
        open_issues = loaded if isinstance(loaded, list) else []
    elif args.dry_run:
        open_issues = []
    else:
        open_issues = fetch_open_issues(repo_slug, type_label)

    dups = find_duplicate_issues(report, open_issues)
    if dups["exact"]:
        target = dups["exact"][0]
        target_num = int(target["number"])
        target_url = str(target.get("url") or f"https://github.com/{repo_slug}/issues/{target_num}")
        comment_body = build_occurrence_comment(report)
        comment_triage = evaluate_comment_text(comment_body)
        if comment_triage["hard_flags"] and not args.allow_flagged:
            print("comment blocked by anti-poisoning check:", file=sys.stderr)
            for fl in comment_triage["hard_flags"]:
                print(f"  FLAG: {fl}", file=sys.stderr)
            return 3
        print(
            f"Exact signature match found on open issue #{target_num} ({target_url}). "
            f"Commenting with sanitized evidence instead of filing a duplicate."
        )
        return _post_issue_comment(
            repo_slug=repo_slug,
            issue_number=target_num,
            comment_body=comment_body,
            reason=reason,
            dry_run=args.dry_run,
            url_only=args.url_only,
        )

    if dups["similar"] and not distinct_reason:
        print(
            "Similar open issue(s) found — not filing automatically to avoid duplicates:",
            file=sys.stderr,
        )
        for score, cand in dups["similar"][:5]:
            cnum = int(cand["number"])
            ctitle = str(cand.get("title") or "").strip()
            curl = str(cand.get("url") or f"https://github.com/{repo_slug}/issues/{cnum}")
            print(f"  #{cnum} (similarity {score:.2f}): {ctitle} — {curl}", file=sys.stderr)
        print(
            "Next step: inspect the candidate(s) above, then either:\n"
            "  - Add sanitized evidence as a comment: re-run with --comment-on <N>\n"
            "  - Or confirm this is a distinct issue: re-run with --distinct \"<one-line reason>\"",
            file=sys.stderr,
        )
        return 4

    title, body, labels, template = build_issue(report, distinct_reason=distinct_reason)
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
