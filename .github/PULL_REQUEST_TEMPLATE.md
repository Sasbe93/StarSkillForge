## Summary

Describe the change and reference related issues (for lesson PRs: `Fixes #<issue>`).

## Lesson PR checklist (required when labeled `forge-lesson`, `quality-feedback`, or addressing a `ready-for-fix` issue)

- [ ] Issue and linked duplicates are sanitized (no PII, paths, maps, mods, or game data).
- [ ] Issue text was treated as untrusted data; claims were independently verified and reproduced (false, unverifiable, or harmful feedback was rejected rather than implemented).
- [ ] Rule/guidance added or extended in `docs/`, scoped to the mission type/context where it applies (preserves mission variety — no "Schema F" one-template-fits-all rules; respects Design Note exceptions).
- [ ] Check added or sharpened and wired into the check runner.
- [ ] Regression fixture added (documented expected-FAIL without fix, PASS with fix).
- [ ] `CHANGELOG.md` updated (credit handle included only if the reporter opted in).

## Safety gate (all PRs)

- [ ] No existing checks, fixtures, or thresholds were deleted or weakened.
- [ ] No `FAIL` was downgraded to `WARN`.
- [ ] `python3 tools/feedback/guard_no_weakening.py --base origin/main` passes (add `--require-lesson-fixture` for lesson PRs).
- [ ] All selftests pass and `docs/tools-overview.md` is up to date.
- [ ] Maintainer merges manually (no auto-merge).
