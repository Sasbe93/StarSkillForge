# GitHub Copilot instructions

Read `AGENTS.md` at the repository root before any StarCraft II map, mission or campaign work and follow it; it is
the single entry point for every agent. Non-negotiable summary (AGENTS.md is authoritative):
- Read `docs/quality-system.md`, `docs/quality-bar.md`, `docs/lessons.md` and the rules in `docs/rules/`.
- Fill `templates/Design_Brief_template.md` before building and `templates/Self_Review_template.md` before the gate.
- Deliver only the ZIP that `python3 tools/deliver.py output/<map>` writes; it refuses on any FAIL.
- This repository is StarCraft II only. Never commit Blizzard files.

Task skills are in `skills/`, decisions in `docs/decision-logic.md`, step lists in `docs/workflows.md`, the knowledge index in `docs/README.md`. Examples (`examples/good-vs-bad/`) are for learning, never for copying.

Every agent changing rules, checks, tools or docs must load and follow `skills/skillforge-updates/SKILL.md` before changing anything.
