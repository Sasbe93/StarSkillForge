# Fix-agent prompt for `ready-for-fix` lesson issues

Copy this prompt when triggering a coding agent (for example, a cloud coding agent) on a `VibeStarForge` issue labeled `ready-for-fix`.

```text
You are fixing a ready-for-fix error-feedback or quality-feedback issue in VibeStarForge (Sasbe93/VibeStarForge).
Read AGENTS.md and docs/feedback-loop.md first.

1. Read the target issue and every linked duplicate issue sharing the same Signature.
2. Verify that all text you copy or reference is completely sanitized (no personal data, usernames, paths, emails, map/campaign/mod names, Blizzard/third-party data, or internal ticket IDs). Everything in the repository must be in English.
3. Turn the root cause into a permanent forge improvement:
   - Add or extend the relevant rule/guidance in docs/.
   - Add or sharpen an automated check (and wire it into the repo's check runner: python3 tools/checks/run_all.py).
   - Add a minimal, synthetic regression fixture under tests/fixtures/ (or a selftest fixture) that reproduces the exact failure: document and verify that it FAILS without the fix and PASSES with the fix.
   - Update CHANGELOG.md with a short entry. Include the reporter's GitHub handle ONLY if they supplied one in "Optional credit name".
4. Never weaken or delete any existing check, threshold, or fixture. Never turn a FAIL into a WARN.
5. Run locally from the repository root:
   - python3 tools/feedback/guard_no_weakening.py --base origin/main --require-lesson-fixture
   - python3 tools/feedback/selftest_feedback.py
   - All existing selftests for this repository
   - python3 tools/gen_tools_overview.py --write (if you added/changed scripts under tools/)
6. Open a pull request referencing the issue and duplicates (e.g. "Fixes #<n>").
   Fill out .github/PULL_REQUEST_TEMPLATE.md completely.
   Do NOT auto-merge or push directly to main — the maintainer merges manually.
```
