#!/usr/bin/env python3
"""Diff-based PR guard against weakening checks, fixtures, or thresholds.

Heuristic static guard run in CI and locally before opening a PR. It catches:
  1. Deleted fixture files (tests/fixtures/, examples/good-vs-bad/, *fixture*)
  2. Deleted check files (check_*.py, checks_*.py)
  3. Removed check definitions/wiring (def check_, @check(, run_all_checks.sh, predelivery_check.py)
  4. Lowered numeric thresholds / loosened bounds in check files
  5. FAIL -> WARN downgrades in check/tool files
  6. Missing regression fixture when --require-lesson-fixture is passed

This script is heuristic and does not replace human maintainer review.

Usage:
  python3 tools/feedback/guard_no_weakening.py [--base origin/main]
      [--diff-file patch.diff] [--require-lesson-fixture]
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

FIXTURE_FILE_RE = re.compile(
    r"(?:^|/)(?:tests/fixtures/|examples/good-vs-bad/|fixtures/)|fixture",
    re.IGNORECASE,
)
CHECK_FILE_RE = re.compile(r"(?:^|/)checks?_[A-Za-z0-9_]*\.py$")
CHECK_DEF_RE = re.compile(r"""^\s*(?:def\s+(check_[A-Za-z0-9_]+)|@check\(\s*['"]([A-Za-z0-9_]+)['"])""")
WC3_RUNNER_LIST_RE = re.compile(r"^for\s+c\s+in\s+(.*);\s*do")
BW_RUNNER_CALL_RE = re.compile(r"\b(check_[A-Za-z0-9_]+)\.run\(")
FAIL_TOKEN_RE = re.compile(r"""(?:['"]FAIL['"]|\bFAIL\b)""")
WARN_TOKEN_RE = re.compile(r"""(?:['"]WARN['"]|\bWARN\b)""")
BOUND_LOWER_RE = re.compile(
    r"(?i)(?:\b(?:min_[a-z0-9_]*|threshold[a-z0-9_]*|budget[a-z0-9_]*)\s*=\s*|>=\s*|>\s*)(-?\d+(?:\.\d+)?)"
)
BOUND_UPPER_RE = re.compile(
    r"(?i)(?:\bmax_[a-z0-9_]*\s*=\s*|<=\s*|<\s*)(-?\d+(?:\.\d+)?)"
)
LESSON_FIXTURE_PATH_RE = re.compile(
    r"(?:^|/)(?:tests/fixtures/|.*selftest[A-Za-z0-9_]*\.py$|.*fixture.*)",
    re.IGNORECASE,
)
DOC_EXTS = (".md", ".txt", ".rst", ".json", ".yml", ".yaml", ".toml")


def is_check_code_file(path: str) -> bool:
    low = path.lower()
    if low.endswith(DOC_EXTS):
        return False
    return (
        CHECK_FILE_RE.search(path) is not None
        or "tools/checks/" in path
        or path.endswith(("run_all_checks.sh", "predelivery_check.py", "run_all.py", "check_summary.py"))
        or "tools/wc3/check_" in path
        or "tools/bw/check_" in path
    )


def parse_unified_diff(diff_text: str) -> tuple[list[tuple[str, str]], list[dict]]:
    """Return (status_entries, hunks) parsed from a unified git diff."""
    statuses: list[tuple[str, str]] = []
    hunks: list[dict] = []
    cur_file = ""
    old_file = ""
    is_deleted = False
    is_new = False
    cur_hunk: dict | None = None

    def flush_hunk() -> None:
        nonlocal cur_hunk
        if cur_hunk is not None:
            hunks.append(cur_hunk)
            cur_hunk = None

    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            flush_hunk()
            parts = raw.split()
            old_file = parts[2][2:] if len(parts) > 2 and parts[2].startswith("a/") else ""
            cur_file = parts[3][2:] if len(parts) > 3 and parts[3].startswith("b/") else old_file
            is_deleted = False
            is_new = False
        elif raw.startswith("deleted file mode"):
            is_deleted = True
            statuses.append(("D", old_file or cur_file))
        elif raw.startswith("new file mode"):
            is_new = True
            statuses.append(("A", cur_file))
        elif raw.startswith("--- /dev/null"):
            if not is_new:
                is_new = True
        elif raw.startswith("+++ /dev/null"):
            if not is_deleted:
                is_deleted = True
                statuses.append(("D", old_file or cur_file))
        elif raw.startswith("+++ b/"):
            cur_file = raw[6:].strip()
            if is_new and ("A", cur_file) not in statuses:
                statuses.append(("A", cur_file))
        elif raw.startswith("@@ "):
            flush_hunk()
            cur_hunk = {"file": cur_file or old_file, "removed": [], "added": []}
        elif cur_hunk is not None:
            if raw.startswith("-") and not raw.startswith("---"):
                cur_hunk["removed"].append(raw[1:])
            elif raw.startswith("+") and not raw.startswith("+++"):
                cur_hunk["added"].append(raw[1:])
    flush_hunk()
    return statuses, hunks


def check_diff(
    diff_text: str,
    name_status: list[tuple[str, str]] | None = None,
    require_lesson_fixture: bool = False,
) -> list[str]:
    statuses, hunks = parse_unified_diff(diff_text)
    all_statuses = list(statuses)
    if name_status:
        for st, path in name_status:
            if (st, path) not in all_statuses:
                all_statuses.append((st, path))

    fails: list[str] = []
    added_files = {p for st, p in all_statuses if st.startswith("A")}
    deleted_files = {p for st, p in all_statuses if st.startswith("D")}

    # 1 & 2. Deleted fixtures and deleted check files.
    for path in sorted(deleted_files):
        if FIXTURE_FILE_RE.search(path):
            fails.append(f"deleted fixture file: {path}")
        elif CHECK_FILE_RE.search(path):
            fails.append(f"deleted check file: {path}")

    # Collect all added check defs / runner entries across the whole diff (so refactors moving a check don't false-positive).
    removed_defs: list[tuple[str, str]] = []
    added_defs: set[str] = set()
    removed_runners: list[tuple[str, str]] = []
    added_runners: set[str] = set()

    for h in hunks:
        path = h["file"]
        if not is_check_code_file(path):
            continue
        rem = h["removed"]
        add = h["added"]

        for ln in rem:
            m = CHECK_DEF_RE.match(ln)
            if m:
                removed_defs.append((path, m.group(1) or m.group(2)))
            if path.endswith("run_all_checks.sh"):
                mr = WC3_RUNNER_LIST_RE.match(ln.strip())
                if mr:
                    for tok in mr.group(1).split():
                        removed_runners.append((path, tok))
            if path.endswith("predelivery_check.py"):
                for mr in BW_RUNNER_CALL_RE.finditer(ln):
                    removed_runners.append((path, mr.group(1)))

        for ln in add:
            m = CHECK_DEF_RE.match(ln)
            if m:
                added_defs.add(m.group(1) or m.group(2))
            if path.endswith("run_all_checks.sh"):
                mr = WC3_RUNNER_LIST_RE.match(ln.strip())
                if mr:
                    for tok in mr.group(1).split():
                        added_runners.add(tok)
            if path.endswith("predelivery_check.py"):
                for mr in BW_RUNNER_CALL_RE.finditer(ln):
                    added_runners.add(mr.group(1))

        # 5. FAIL -> WARN downgrade (paired lines within same hunk).
        rem_fails = [ln for ln in rem if FAIL_TOKEN_RE.search(ln) and not WARN_TOKEN_RE.search(ln)]
        add_warns = [ln for ln in add if WARN_TOKEN_RE.search(ln) and not FAIL_TOKEN_RE.search(ln)]
        if rem_fails and add_warns:
            fails.append(
                f"FAIL downgraded to WARN in {path}: '{rem_fails[0].strip()[:80]}' -> '{add_warns[0].strip()[:80]}'"
            )

        # 4. Threshold / bound weakening (single-pair or same-count line edits in check code).
        for rln, aln in zip(rem, add):
            if rln.strip().startswith("#") or aln.strip().startswith("#"):
                continue
            r_low = [float(x) for x in BOUND_LOWER_RE.findall(rln)]
            a_low = [float(x) for x in BOUND_LOWER_RE.findall(aln)]
            if len(r_low) == len(a_low) and r_low:
                for rv, av in zip(r_low, a_low):
                    if av < rv:
                        fails.append(
                            f"lowered threshold/bound in {path}: {rv:g} -> {av:g} ('{aln.strip()[:80]}')"
                        )
            r_up = [float(x) for x in BOUND_UPPER_RE.findall(rln)]
            a_up = [float(x) for x in BOUND_UPPER_RE.findall(aln)]
            if len(r_up) == len(a_up) and r_up:
                for rv, av in zip(r_up, a_up):
                    if av > rv:
                        fails.append(
                            f"raised upper bound in {path}: {rv:g} -> {av:g} ('{aln.strip()[:80]}')"
                        )

    # 3. Report removed check defs/runner entries not re-added anywhere in the diff.
    for path, name in removed_defs:
        if name not in added_defs:
            fails.append(f"removed check definition '{name}' in {path}")
    for path, name in removed_runners:
        if name not in added_runners:
            fails.append(f"removed check '{name}' from runner {path}")

    # 6. Lesson PR must add/touch a regression fixture or selftest.
    if require_lesson_fixture:
        touched = set(added_files) | {h["file"] for h in hunks if h["added"]}
        has_fixture = any(LESSON_FIXTURE_PATH_RE.search(p) for p in touched)
        if not has_fixture:
            fails.append(
                "lesson PR must add a regression fixture (under tests/fixtures/ or selftest*.py) "
                "reproducing the error (expected-FAIL without fix, PASS with fix)"
            )

    return fails


def _git_diff(base: str) -> tuple[str, list[tuple[str, str]]]:
    ns = subprocess.run(
        ["git", "diff", "--name-status", f"{base}...HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout
    name_status = []
    for ln in ns.splitlines():
        parts = ln.split("\t")
        if len(parts) >= 2:
            name_status.append((parts[0], parts[-1]))
    diff = subprocess.run(
        ["git", "diff", "--unified=0", f"{base}...HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout
    return diff, name_status


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Guard against PRs that weaken checks, fixtures, or thresholds.")
    ap.add_argument("--base", default="origin/main", help="Git base ref to diff against (default: origin/main)")
    ap.add_argument("--diff-file", default="", help="Read unified diff from a file instead of git")
    ap.add_argument("--require-lesson-fixture", action="store_true", help="Require a regression fixture/selftest")
    args = ap.parse_args(argv)

    if args.diff_file:
        diff_text = open(args.diff_file, encoding="utf-8", errors="replace").read()
        name_status = None
    else:
        try:
            diff_text, name_status = _git_diff(args.base)
        except subprocess.CalledProcessError as e:
            print(f"FAIL guard_no_weakening: git diff against {args.base!r} failed: {e.stderr.strip()}")
            return 2

    fails = check_diff(diff_text, name_status=name_status, require_lesson_fixture=args.require_lesson_fixture)
    for msg in fails:
        print(f"FAIL {msg}")
    if fails:
        print(f"RESULT guard_no_weakening: FAIL ({len(fails)} issue(s)). Heuristic diff guard; maintainer review required.")
        return 1
    print("RESULT guard_no_weakening: PASS (heuristic diff guard; does not replace maintainer review)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
