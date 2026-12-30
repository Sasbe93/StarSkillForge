---
name: sc2-feedback-and-learning
description: Use when the user reports a problem or gives playtest feedback on a StarCraft II map built with StarSkillForge, or says "learning mode" - classify feedback, fix the root cause in the repository, do not rebuild delivered maps unless asked, re-check good examples.
---

# Feedback and learning mode (StarSkillForge)

Files: `AGENTS.md` ("Feedback"), `docs/lessons.md`, `docs/decision-logic.md`, `docs/workflows.md`, `examples/good-vs-bad/README.md`.

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

## Do this
1. Classify the feedback: game rule (rule in `docs/rules/`), working mistake (`docs/lessons.md`), measurable property (a check in `tools/checks/checks.py` with a known-bad and a known-good fixture, registered in `data/rules.json`).
2. Learning mode or "I only tell you": do not rebuild or redeliver that map. Find the root cause in the generator, helper, check or guide, fix it there, and say so.
3. Check the whole class: which other maps, units, doodads or triggers share the property? When a rendering bug survives a fix, compare every terrain file of the affected area with Blizzard maps, not only the layer the last fix touched (`docs/lessons.md`).
4. Re-check the good examples against the new rule or check (`python3 tools/selftest_examples.py`). A good example that now fails moves to the bad examples with the reason and is replaced by a better one.
5. Rerun `python3 tools/selftest.py` (0 FAIL) and `python3 tools/checks/check_repo_clean.py`; commit in English.
6. When filing a forge issue (forge-lesson or quality-feedback) about a problem from unit or mission tests: If you already solved the problem, state the root cause and the exact solution in the issue. Mark it with `--solved yes` in `tools/feedback/report.py add` (or `tools/feedback/submit.py --solved yes`); the tools refuse a solved report whose root cause or fix is empty.
7. Every lesson about StarCraft II AI behaviour (economy, attacks, defense, detection or AI logging) becomes a generic rule in `docs/rules/ai.md` with a measurable check, registered in `data/rules.json`, without names from private projects.
8. Record every lesson immediately, in the same work step, as a generic quality standard with a check where one is possible. This includes techniques that worked successfully, not only corrected mistakes. A memory note or a plan for a later check does not replace the standard.
