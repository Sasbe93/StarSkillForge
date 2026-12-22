# Changelog

## 0.1.0 (unreleased)
- Repository foundation: agent entry files, quality system, rules with traceability, format findings, provenance.
- Error & playtest quality feedback loop (`docs/feedback-loop.md`, `docs/feedback-report.schema.json`, `tools/feedback/`): structured failure reports, sanitizer, consent-gated GitHub submission (`submit.py`), diff-based PR guard (`guard_no_weakening.py`), GitHub templates/workflows, setup-time consent in `START_PROMPT.md`, mandatory end-of-session consent template in `AGENTS.md`, and opt-in `--emit-reports` in `tools/checks/run_all.py`.
