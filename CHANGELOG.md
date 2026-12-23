# Changelog

## 0.1.0 (unreleased)
- Feedback quality & anti-poisoning guard (`tools/feedback/triage_check.py`, `docs/feedback-loop.md`, `docs/fix-agent-prompt.md`, `.github/workflows/forge-lesson-triage.yml`, issue/PR templates, `AGENTS.md`): requires considered, context-scoped feedback (`--evidence`, `--rationale`, `--scope`) that preserves mission variety (no "Schema F"), screens locally and in GitHub triage for check-weakening/homogenizing/injection/spam poisoning (`needs-verification`, `suspicious`, withholding `ready-for-fix`), and requires fix agents to treat issue text as untrusted data and reject false or harmful reports.
- Repository foundation: agent entry files, quality system, rules with traceability, format findings, provenance.
- Error & playtest quality feedback loop (`docs/feedback-loop.md`, `docs/feedback-report.schema.json`, `tools/feedback/`): structured failure reports, sanitizer, consent-gated GitHub submission (`submit.py`), diff-based PR guard (`guard_no_weakening.py`), GitHub templates/workflows, setup-time consent in `START_PROMPT.md`, mandatory end-of-session consent template in `AGENTS.md`, and opt-in `--emit-reports` in `tools/checks/run_all.py`.
