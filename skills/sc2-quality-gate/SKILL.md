---
name: sc2-quality-gate
description: Use before delivering any StarCraft II map built with StarSkillForge - self-review, the delivery gate, rule traceability, provenance record and the honest report of proof levels.
---

# Quality gate and delivery (StarSkillForge)

Loading screens: the blocking `loading_screen` check (`GEN-LOADING-01`) must pass for every map, including test maps. Decode the embedded DDS from the delivered archive, for example with Pillow, and view it; read the `LoadingScreen/...` strings in the English GameStrings. A passing check is static only: ask the user to verify the loading screen in game until it has been seen there. See the [loading screen API](../../docs/api.md#loading-screens-gen-loading-01).

Files: `docs/quality-system.md`, `docs/quality-bar.md`, `docs/checklists/pre-build.md`, `docs/checklists/pre-delivery.md`, `docs/review-prompt.md`, `docs/provenance.md`.

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

## Do this
1. Log every prompt that changes a map (`tools/provenance.py add-prompt`); write `unknown` for what you do not know.
2. `python3 tools/checks/run_all.py output/<name>/<name>.SC2Map` and read every FAIL and WARN as the player would.
3. Fill `templates/Self_Review_template.md` with concrete names, places and times of this map; no shortcut admissions, no padding.
4. Tick `docs/checklists/pre-delivery.md`.
5. `python3 tools/deliver.py output/<name>/<name>.SC2Map`. Deliver only the ZIP. A FAIL blocks delivery; never edit a check to pass, never call a FAIL "known".
6. Optional: independent review with `docs/review-prompt.md`.
7. Report honestly: structural, static, or seen in the editor or game. The build box cannot run StarCraft II, so list what the user must test.

Decisions (when a FAIL blocks, what counts as proof): `docs/decision-logic.md`.

Custom AI: tick the custom AI section of `docs/checklists/pre-delivery.md` against a logged game (`docs/rules/ai.md`, `GEN-AI-01` to `GEN-AI-25`). Read every WARN from `ai_unit_permissions`, `ai_logging` and `ai_defense_readiness`; resolve it or explain in the self-review why it does not apply. Check ai_attack_liveness for stalled attack cycles (GEN-AI-26).

Before building changes from several independent patches, apply all of them together and compile every resulting Galaxy script with `tools/check_combined_galaxy.py` (GEN-GALAXY-03). Before testing custom AI attack or retreat logic in game, run the offline timeline with `tools/ai_attack_timeline.py` (GEN-AI-SIM-01). Check model previews with `tools/sc2model/render_sanity.py` (GEN-RENDER-01).

New versions: run tools/checks/checks_visual_preservation.py version PREVIOUS NEW --decided decided.json before delivery (GEN-VERSION-01). Check morph cleanup (GEN-MORPH-04) and merged models (GEN-MODEL-MERGE-01) with the same tool.
