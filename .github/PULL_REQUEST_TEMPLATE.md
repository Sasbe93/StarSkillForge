## Summary

Describe the change and reference related issues (for lesson PRs: `Fixes #<issue>`).

## Lesson PR checklist (required when labeled `forge-lesson`, `quality-feedback`, or addressing a `ready-for-fix` issue)

- [ ] Issue and linked duplicates are sanitized (no PII, paths, maps, mods, or game data).
- [ ] Rule/guidance added or extended in `docs/`.
- [ ] Check added or sharpened and wired into the check runner.
- [ ] Regression fixture added (documented expected-FAIL without fix, PASS with fix).
- [ ] `CHANGELOG.md` updated (credit handle included only if the reporter opted in).

## Safety gate (all PRs)

- [ ] No existing checks, fixtures, or thresholds were deleted or weakened.
- [ ] No `FAIL` was downgraded to `WARN`.
- [ ] `python3 tools/feedback/guard_no_weakening.py --base origin/main` passes (add `--require-lesson-fixture` for lesson PRs).
- [ ] All selftests pass and `docs/tools-overview.md` is up to date.
- [ ] Maintainer merges manually (no auto-merge).
