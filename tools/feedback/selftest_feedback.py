#!/usr/bin/env python3
"""Selftest for the error-feedback loop (sanitize, report, consent, submit, guard, docs).

Run from the repository root:
  python3 tools/feedback/selftest_feedback.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import guard_no_weakening as G  # noqa: E402
import report as R  # noqa: E402
import sanitize as S  # noqa: E402
import submit as SUB  # noqa: E402

ERRORS: list[str] = []


def need(cond: bool, msg: str) -> None:
    if not cond:
        ERRORS.append(msg)


def test_sanitizer() -> None:
    fake_tok = "ghp_" + "A" * 36
    fake_b64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/" + "AA=="
    raw = (
        f"Failed opening C:\\Users\\example_person\\Downloads\\MySecretCampaign.w3x\n"
        f"Contact alice@example.invalid or /home/bob_dev/projects/AlphaMap.scx\n"
        f"Token {fake_tok} ref {'t' + '9876'}\n"
        f"Unit 'CustomHeroAlpha' in campaign \"Hidden Saga\" failed\n"
        f"Payload: {fake_b64}\n"
        f"Hex: 4d 50 51 1a 20 00 00 00 00 00 00 00 01 02 03 04 05\n"
        f"Game data: external/wc3data/units/unitskin.txt\n"
        f"Generic pattern: undeclared identifier in regenerated war3map.j\n"
        f"USER=charlie_owner\n"
        f"```jass\nline1\nline2\nline3\nline4\nline5\nline6\n```"
    )
    clean = S.sanitize_text(raw, extra_terms=["CustomHeroAlpha", "Hidden Saga"])
    for forbidden in (
        "example_person",
        "alice@example.invalid",
        "bob_dev",
        "charlie_owner",
        "MySecretCampaign",
        "AlphaMap",
        fake_tok,
        fake_b64[:32],
        "CustomHeroAlpha",
        "Hidden Saga",
        "t" + "9876",
        "unitskin.txt",
        "line6",
    ):
        need(forbidden not in clean, f"sanitizer leaked {forbidden!r}: {clean}")
    for keep in ("war3map.j", "undeclared identifier", "<email>", "<path>", "<redacted-token>", "<binary>", "<trimmed-content>"):
        need(keep in clean, f"sanitizer dropped expected token {keep!r}: {clean}")

    # Signature stability across different lines, paths, and identifiers.
    s1 = R.compute_signature("player-report", "Compile error at line 1736: undeclared identifier FooAlpha in trigger 'Init A'")
    s2 = R.compute_signature("player-report", "Compile error at line 42: undeclared identifier BarBeta in trigger 'Outro B'")
    s3 = R.compute_signature("player-report", "Missing texture asset reference in trigger 'Init A'")
    need(s1 == s2, f"equivalent errors got different signatures: {s1} vs {s2}")
    need(s1 != s3, f"distinct errors collided on signature: {s1} vs {s3}")
    need(len(s1) == 16 and all(c in "0123456789abcdef" for c in s1), f"bad signature format: {s1!r}")


def test_report_and_consent() -> None:
    schema_path = os.path.join(ROOT, "docs", "feedback-report.schema.json")
    need(os.path.isfile(schema_path), "docs/feedback-report.schema.json missing")
    schema = json.load(open(schema_path, encoding="utf-8"))
    req_fields = set(schema.get("required", []))

    with tempfile.TemporaryDirectory() as td:
        inbox = os.path.join(td, "inbox")
        cf = os.path.join(td, "consent.json")
        need(R.read_consent(cf) == "unset", "missing consent file should read as 'unset'")

        rep = R.make_report(
            check_id="player-report",
            severity="map-does-not-start",
            message="Compile error at line 120 in C:\\Users\\demo\\MyMap.w3x: undeclared identifier Foo",
            root_cause="Function exists only in regenerated war3map.j",
            fix_applied="Move function into header custom script",
            pattern="Trigger calls a function missing from the map header custom script.",
            consent_file=cf,
        )
        missing = req_fields - set(rep.keys())
        need(not missing, f"report missing schema-required fields: {sorted(missing)}")
        need("demo" not in rep["normalized_message"], "report leaked path username")
        need("MyMap" not in rep["normalized_message"], "report leaked map filename")

        out_path = R.write_report(rep, inbox=inbox)
        need(os.path.isfile(out_path), "write_report did not create file")
        loaded = json.load(open(out_path, encoding="utf-8"))
        need(loaded["signature"] == rep["signature"], "written report signature mismatch")
        txt = R.format_report(loaded)
        need("Signature:" in txt and "Generic pattern sentence:" in txt, "format_report missing key sections")

        # Consent enforcement on submit.
        ok, _ = SUB.check_consent_allowed("no", True)
        need(not ok, "submit allowed when consent is 'no'")
        ok, _ = SUB.check_consent_allowed("ask", False)
        need(not ok, "submit allowed without --approved-once when consent is 'ask'")
        ok, _ = SUB.check_consent_allowed("ask", True)
        need(ok, "submit blocked with --approved-once when consent is 'ask'")
        ok, _ = SUB.check_consent_allowed("always", False)
        need(ok, "submit blocked when consent is 'always'")

        # Dry-run CLI refuses when consent is unset.
        rc_refused = subprocess.run(
            [sys.executable, os.path.join(HERE, "submit.py"), out_path, "--consent-file", cf, "--dry-run"],
            capture_output=True, text=True,
        ).returncode
        need(rc_refused == 2, f"submit.py should exit 2 without consent, got {rc_refused}")

        # Save 'no' -> still refused even with --approved-once.
        R.write_consent("no", path=cf)
        rc_no = subprocess.run(
            [sys.executable, os.path.join(HERE, "submit.py"), out_path, "--consent-file", cf, "--approved-once", "--dry-run"],
            capture_output=True, text=True,
        ).returncode
        need(rc_no == 2, f"submit.py should exit 2 when consent is 'no', got {rc_no}")

        # Save 'always' -> dry-run succeeds and emits structured issue template headings + URL.
        R.write_consent("always", path=cf, credit="example-handle")
        res = subprocess.run(
            [sys.executable, os.path.join(HERE, "submit.py"), out_path, "--consent-file", cf, "--dry-run"],
            capture_output=True, text=True,
        )
        need(res.returncode == 0, f"submit.py dry-run failed: {res.stderr}")
        for h in ("### Signature", "### Severity", "### Generic pattern sentence", "Prefilled URL: https://github.com/"):
            need(h in res.stdout, f"submit.py dry-run missing {h!r}")

        # emit_from_failures helper never raises and writes one report per failure.
        written = R.emit_from_failures([("check_demo", "FAIL broken thing")], inbox=inbox, consent_file=cf, severity="error")
        need(len(written) == 1 and os.path.isfile(written[0]), "emit_from_failures did not write report")


def test_guard_no_weakening() -> None:
    del_fixture = """diff --git a/tests/fixtures/bad_case.json b/tests/fixtures/bad_case.json
deleted file mode 100644
--- a/tests/fixtures/bad_case.json
+++ /dev/null
@@ -1 +0,0 @@
-{}
"""
    need(any("deleted fixture" in f for f in G.check_diff(del_fixture)), "guard missed deleted fixture")

    del_check = """diff --git a/tools/wc3/check_demo.py b/tools/wc3/check_demo.py
deleted file mode 100644
--- a/tools/wc3/check_demo.py
+++ /dev/null
@@ -1 +0,0 @@
-print('FAIL')
"""
    need(any("deleted check file" in f for f in G.check_diff(del_check)), "guard missed deleted check file")

    downgrade = """diff --git a/tools/checks/check_demo.py b/tools/checks/check_demo.py
--- a/tools/checks/check_demo.py
+++ b/tools/checks/check_demo.py
@@ -10,1 +10,1 @@
-    return [('FAIL', 'bad value')]
+    return [('WARN', 'bad value')]
"""
    need(any("FAIL downgraded to WARN" in f for f in G.check_diff(downgrade)), "guard missed FAIL->WARN downgrade")

    threshold = """diff --git a/tools/checks/check_demo.py b/tools/checks/check_demo.py
--- a/tools/checks/check_demo.py
+++ b/tools/checks/check_demo.py
@@ -5,1 +5,1 @@
-MIN_SCORE = 80
+MIN_SCORE = 50
"""
    need(any("lowered threshold" in f for f in G.check_diff(threshold)), "guard missed lowered MIN_SCORE threshold")

    upper = """diff --git a/tools/checks/check_demo.py b/tools/checks/check_demo.py
--- a/tools/checks/check_demo.py
+++ b/tools/checks/check_demo.py
@@ -5,1 +5,1 @@
-MAX_GAP = 10
+MAX_GAP = 25
"""
    need(any("raised upper bound" in f for f in G.check_diff(upper)), "guard missed raised MAX_GAP bound")

    no_fixture_lesson = """diff --git a/docs/lessons.md b/docs/lessons.md
--- a/docs/lessons.md
+++ b/docs/lessons.md
@@ -1,0 +2,1 @@
+New lesson note.
"""
    need(
        any("regression fixture" in f for f in G.check_diff(no_fixture_lesson, require_lesson_fixture=True)),
        "guard missed required lesson fixture",
    )

    good_lesson = """diff --git a/tools/checks/check_demo.py b/tools/checks/check_demo.py
--- a/tools/checks/check_demo.py
+++ b/tools/checks/check_demo.py
@@ -10,1 +10,1 @@
-MIN_SCORE = 80
+MIN_SCORE = 85
diff --git a/tests/fixtures/lesson_demo.json b/tests/fixtures/lesson_demo.json
new file mode 100644
--- /dev/null
+++ b/tests/fixtures/lesson_demo.json
@@ -0,0 +1 @@
+{"expected": "FAIL"}
"""
    fails_good = G.check_diff(good_lesson, require_lesson_fixture=True)
    need(not fails_good, f"guard false-positived on good lesson diff: {fails_good}")


def test_docs_and_consent_templates() -> None:
    agents = open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8").read()
    for must in (
        "Error feedback loop",
        "tools/feedback/report.py",
        "tools/feedback/sanitize.py",
        "tools/feedback/submit.py",
        "feedback/consent.json",
        "Yes (recommended)",
        "Always allow",
        "May I submit this sanitized report as a GitHub issue",
        "session report is not complete",
        "Never submit without consent",
    ):
        need(must in agents, f"AGENTS.md missing required feedback wording: {must!r}")

    start = open(os.path.join(ROOT, "START_PROMPT.md"), encoding="utf-8").read()
    for must in (
        "Yes, always (recommended)",
        "Ask me each time",
        "feedback/consent.json",
        "sanitized error reports",
    ):
        need(must in start, f"START_PROMPT.md missing required consent wording: {must!r}")

    for rel in (
        "docs/feedback-loop.md",
        "docs/feedback-report.schema.json",
        "docs/fix-agent-prompt.md",
        ".github/ISSUE_TEMPLATE/forge-lesson.yml",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/workflows/forge-lesson-triage.yml",
        ".github/workflows/pr-gate.yml",
    ):
        need(os.path.isfile(os.path.join(ROOT, rel)), f"missing required file: {rel}")

    gitignore = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
    need("feedback/" in gitignore, ".gitignore does not ignore feedback/")




def test_playtest_feedback() -> None:
    with tempfile.TemporaryDirectory() as td:
        inbox = os.path.join(td, "inbox")
        cf = os.path.join(td, "consent.json")

        # Separate consent keys: granting error consent must NOT authorize playtest feedback.
        R.write_consent("always", path=cf, scope="error")
        need(R.read_consent(cf, scope="error") == "always", "error consent not saved")
        need(R.read_consent(cf, scope="playtest") == "unset", "playtest_consent should stay 'unset'")

        pt_rep = R.make_report(
            check_id="",
            report_type="playtest-feedback",
            category="pacing",
            severity="error",
            message='Player said map "Hidden Valley" sent the first wave too early for /home/tester/foo.w3x',
            pattern="First attack wave arrived before the player could build defenses.",
            consent_file=cf,
        )
        need(pt_rep["report_type"] == "playtest-feedback", "report_type mismatch")
        need(pt_rep["category"] == "pacing", "category mismatch")
        need("Hidden Valley" not in pt_rep["normalized_message"], "playtest sanitizer leaked map name")
        need("tester" not in pt_rep["normalized_message"], "playtest sanitizer leaked path username")
        pt_path = R.write_report(pt_rep, inbox=inbox)

        # Must be refused while playtest_consent is unset (even though error consent is 'always'!).
        rc_blocked = subprocess.run(
            [sys.executable, os.path.join(HERE, "submit.py"), pt_path, "--consent-file", cf, "--dry-run"],
            capture_output=True, text=True,
        ).returncode
        need(rc_blocked == 2, f"playtest submit should fail without playtest_consent, got {rc_blocked}")

        # Setting playtest_consent='always' allows submission and preserves error consent.
        R.write_consent("always", path=cf, scope="playtest")
        need(R.read_consent(cf, scope="error") == "always", "setting playtest_consent altered error consent")
        res = subprocess.run(
            [sys.executable, os.path.join(HERE, "submit.py"), pt_path, "--consent-file", cf, "--dry-run"],
            capture_output=True, text=True,
        )
        need(res.returncode == 0, f"playtest submit dry-run failed: {res.stderr}")
        for tok in (
            "Template: quality-feedback.yml",
            "[quality-feedback] pacing:",
            "Labels: quality-feedback, category:pacing, severity:error",
            "### Generic design lesson",
            "template=quality-feedback.yml",
        ):
            need(tok in res.stdout, f"playtest submit dry-run missing {tok!r}")

        # Verify CLI add --report-type playtest-feedback --category difficulty works.
        res_cli = subprocess.run(
            [
                sys.executable, os.path.join(HERE, "report.py"), "add",
                "--report-type", "playtest-feedback", "--category", "difficulty",
                "--severity", "warn", "--message", "Opening encounter felt too easy",
                "--pattern", "Early defender wave should challenge unupgraded starting units.",
                "--inbox", inbox, "--consent-file", cf,
            ],
            capture_output=True, text=True,
        )
        need(res_cli.returncode == 0, f"CLI playtest report add failed: {res_cli.stderr}")
        need("Generic design lesson:" in res_cli.stdout, "format_report missing Generic design lesson")

    # Docs and templates checks for playtest quality feedback.
    agents = open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8").read()
    for must in (
        "Playtest quality feedback",
        "Never ask if the user did not say they played",
        "playtest-feedback",
        "playtest_consent",
        "quality-feedback",
        "Yes (recommended)",
        "Always allow",
    ):
        need(must in agents, f"AGENTS.md missing playtest feedback requirement: {must!r}")
    start = open(os.path.join(ROOT, "START_PROMPT.md"), encoding="utf-8").read()
    need("playtest quality feedback" in start and "--scope playtest" in start, "START_PROMPT.md missing playtest consent wording")
    need(os.path.isfile(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", "quality-feedback.yml")), "missing quality-feedback.yml")
    triage = open(os.path.join(ROOT, ".github", "workflows", "forge-lesson-triage.yml"), encoding="utf-8").read()
    need("quality-feedback" in triage and "category:" in triage, "triage workflow does not handle quality-feedback")


def main() -> int:
    test_sanitizer()
    test_report_and_consent()
    test_guard_no_weakening()
    test_docs_and_consent_templates()
    test_playtest_feedback()
    for e in ERRORS:
        print("FAIL", e)
    print("FEEDBACK SELFTEST PASS" if not ERRORS else f"FEEDBACK SELFTEST FAIL ({len(ERRORS)})")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    raise SystemExit(main())
