# Workflows

Step-by-step workflows for StarSkillForge. `AGENTS.md` is the mandatory entry point and wins on any difference; decisions
inside a step are in `docs/decision-logic.md`; the tools are listed in `docs/tools-overview.md`.

> **Examples are for learning, never for copying.** No workflow step permits copying layout, terrain, story, names, numbers
> or triggers from an example mission, design brief or good/bad case.

## Before every workflow (mandatory)
**Before any action, clarify an ambiguous request (GEN-CLARIFY-01):** if it is unclear which variant, map, mission, sketch, build, file or scope the user means, ask one focused question naming the plausible options, plus "your choice" where delegation is appropriate, and wait; record the answer as CLARIFIED_SCOPE. Decide ordinary design details yourself. **Before building a new map or mission, offer a sketch (GEN-SKETCH-01):** sketch first for approval, build directly, or "your choice". Record SKETCH_CHOICE; proceed without a sketch when the user declines or chooses direct build, and decide from layout risk without asking again when the user delegates.

## 1. New campaign or mission (outline -> random chapter -> design brief -> build -> gate -> deliver)
1. **Read first:** `AGENTS.md`, `docs/lessons.md`, `docs/quality-bar.md`, `docs/rules/`, `docs/checklists/pre-build.md`. Once per checkout: `python3 tools/sc2/fetch_external.py`, `python3 tools/selftest.py` (0 FAIL).
2. **Log the prompt** in the provenance record (`python3 tools/provenance.py add-prompt ...`, `docs/provenance.md`).
3. **Campaign outline for the WHOLE campaign** (`campaigns/<campaign>/outline.md`): premise, cast, campaign rules, chapter list, what changes between chapters (tileset, start corner, mission type) (`SC2-CAMPAIGN-OUTLINE-FIRST`).
4. **Choose the chapter:** a random chapter of the outline when a random mission was requested (record the roll, as in `campaigns/the-long-molt/roll.txt`), otherwise the chapter the user named.
5. **Chapter design note and design brief** from `templates/Design_Brief_template.md`: every required field (`TARGET_DURATION`, `POWER_BUDGET`, `FIRST_CONTACT`, `VARIETY`, difficulty table, voice cast, briefing). Decide design details yourself; do not hand the user a menu.
5b. **Story-delivery plan and variety check, before any layout:** write the intro cinematic (shots, scripted action, lines), the in-mission reactions and the outro (`MIS-SD-01..04`, docs/knowledge/sc2-story-delivery.md); read the previous chapter's brief and list `SIGNATURE_MECHANICS` that this mission must NOT reuse (`MIS-VAR-03`); decide per computer or scripted player whether it expands, rebuilds or stays static with waves (`AI_PLAN`, `MIS-AI-03`); decide per key enemy unit `KEY_TARGETS` (destroyable early is preferred over invulnerable).
6. **Plan the layout before decorating:** organic outline and dressed outside (`GEN-EDGE-01..03`), mineral lines against a cliff or chasm and buildable geyser/hall footprints (`GEN-BASE-03`, `GEN-RES-06`), computer main plateaus of ladder-main size (`MIS-BASE-01`), route widths (`MIS-ROUTE-01`), playable bounds around all content (`GEN-BOUNDS-01`), doodad variety (`GEN-DOOD-02`).
7. **Build with the library:** `output/<name>/build_<name>.py` on the API in `docs/api.md`, then `python3 tools/build.py`. Copy only the STRUCTURE of an example, never its design.
8. **Voice every story line** and keep dialogue sequential through portrait transmissions; the opening is an intro cinematic, the objectives appear when it ends; every victory plays an outro (`MIS-SD-01..04`).
9. **Custom content and models**, if the mission needs them: `skills/sc2-new-content`, `skills/sc2-custom-models`, `docs/custom-content-notes.md` (planned, unverified). Ask how new content gets tested.
10. **Checks:** `python3 tools/checks/run_all.py output/<name>/<name>.SC2Map` (exit 1 on any FAIL). Look at the top-down preview.
11. **Self-review:** `templates/Self_Review_template.md`, concrete to this map. Tick `docs/checklists/pre-delivery.md`.
12. **Gate:** `python3 tools/deliver.py output/<name>/<name>.SC2Map`; deliver only its ZIP, with the map, brief, self-review and a top-down preview rendered from the real map data. Deliver each finished and checked map as soon as it is done.
13. **Report honestly:** what was checked structurally or statically, and what the user must test in the SC2 Editor and in game.
14. **Progress:** during longer campaign work, report progress regularly (done, in progress, next).

## 2. Fixing a bug the user asked you to fix
1. Confirm which map is meant (ask if ambiguous). Fix scope = exactly what was marked.
2. Log the prompt; find the root cause, not the symptom.
3. Fix, rebuild with `tools/build.py`, rerun `run_all.py` and the gate.
4. Check the whole class of the bug; add a check with fixtures if the property is measurable; add a lesson if it was a working mistake.
5. Deliver the ZIP and say which parts were not tested in the editor or game.

## 3. Learning mode (the user only tells you about a problem)
Triggered by "learning mode", "I only tell you", or any report without a request to change that map.
1. Say what went wrong and why (short). Do NOT rebuild or redeliver that map; the rule applies to future maps.
2. Find the root cause in the generator, helper, check or guide. For a rendering bug that survives a fix, compare every terrain file of the affected area with Blizzard maps.
3. Fix the library: rule in `docs/rules/`, a check with fixtures registered in `data/rules.json`, a lesson if it was a working mistake. Check the whole class.
4. **Re-check the good examples:** run `python3 tools/selftest_examples.py`. A good example that no longer passes the new rule or check is moved to the bad examples with the reason and replaced by a better good example (`examples/good-vs-bad/README.md`).
5. `python3 tools/selftest.py` (0 FAIL), `python3 tools/checks/check_repo_clean.py`; commit in English.

## 4. Feedback on any delivered map (default path)
Same as learning mode unless the user asks for that map to be fixed (then section 2). Always finish with the good-examples re-check (step 4 of section 3).

## 5. Ranked / ladder map
1. Read `skills/sc2-ladder-maps`, `docs/rules/ladder-maps.md`, `docs/ladder-map-design.md`, `docs/terrain/`.
2. Analyse the CURRENT ladder map pool first; do not guess (`SC2-LADDER-CURRENT-POOL`). Build one ladder map at a time.
3. Build with `LadderProject` (`docs/api.md`), keeping symmetry exact.
4. `python3 tools/checks/run_all.py <map>`; look at the top-down preview (symmetry, mains sparse, route widths, outline shape).
5. `python3 tools/deliver.py <map>`; deliver only the ZIP.

## 6. Test-map loop with the user's replays, logs and screenshots
1. Run the checks the repository has (`run_all.py`) and look at the top-down preview.
2. Give the user the map and say exactly what was checked structurally or statically and what only the editor or game can show. The delivery ZIP contains `TEST_IN_EDITOR.txt` with the steps.
3. The user tests it locally in the SC2 Editor and in game. The agent never touches the user's PC or game.
4. The user sends back what he saw: replay, screenshots, logs, notes, or the map after editing it.
5. Read the findings against the brief and the checks. State the proof level. Fix root causes in the library or check (learning mode) or in the map (only if the user asked for that map); save new builds under a NEW file name; repeat.

## 7. New or changed content
New or changed units, heroes, buildings, abilities or models: ask first how the content gets tested, review each ability, plan the visual (stock, composed, imported), then build. The library writes custom units, abilities, buffs and composed models (`sc2forge.custom`, `docs/api.md`, check `custom_content`); imports are not supported yet and editor loading is unverified (`docs/custom-content-notes.md`).

## 8. Keeping the repository current
- A rule given once is written down in the same turn (`AGENTS.md` "Feedback").
- Good examples are kept current: every new rule or check is run over them. When one turns out to be bad (user feedback or a new check fails on it) it moves to the bad examples with the reason and a better good example replaces it.
- `python3 tools/gen_tools_overview.py --write` after adding or removing a tool script or check.
