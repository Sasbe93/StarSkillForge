---
name: sc2-ladder-maps
description: Use when designing or building StarCraft II ladder/melee maps with StarSkillForge - symmetric layout, measured ladder numbers (rush distance, bases, ramps, doodad density), standard base layouts and the deliver.py gate.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# SC2 ladder maps (StarSkillForge)

**Visible impassable terrain (GEN-TER-16):** paint no-pathing only along cliff lips or under solid obstacles; never leave broad invisible blockers on flat ground.

**Before any action, clarify an ambiguous request (GEN-CLARIFY-01):** if it is unclear which variant, map, mission, sketch, build, file or scope the user means, ask one focused question naming the plausible options, plus "your choice" where delegation is appropriate, and wait; record the answer as CLARIFIED_SCOPE. Decide ordinary design details yourself. **Before building a new map or mission, offer a sketch (GEN-SKETCH-01):** sketch first for approval, build directly, or "your choice". Record SKETCH_CHOICE; proceed without a sketch when the user declines or chooses direct build, and decide from layout risk without asking again when the user delegates.

## Loading screen
Every ladder, melee and ranked map shows its own top-down view on the loading screen (`GEN-LOADING-01`). `LadderProject.build()` generates it from the final map. Set the English title and tip with `m.set_loading_screen(title='My Ladder Map', tip='Scout early and take your natural expansion.')`; do not pass a custom image unless you declare an explicit override. Only when another image fits better, for example on a melee map that belongs to a mod, pass `override={'source': 'custom', 'reason': '...'}` with an image, or `override={'source': 'composed', 'reason': '...'}` without one; review the recorded reason. After editing the built map, regenerate the loading screen with `sc2forge.loading_screen.apply(files, kind='ladder')`, passing the image and override again if the map uses one. See the [loading screen API](../../docs/api.md#loading-screens-gen-loading-01).

1. Read `AGENTS.md` in the StarSkillForge checkout and follow its workflow (fetch_external, selftest, checklists, provenance, brief, build, check, self-review, deliver).
2. Also read `docs/rules/ladder-maps.md`, `docs/ladder-map-design.md`, `docs/terrain/measurements.md`,
   `docs/terrain/base-layout.md` and `data/ladder_measurements.json`. These are measured from real ladder maps, but
   the maps themselves are never in the repository. Keep any local study copies in git-ignored `external/`.
3. Build with `LadderProject` (`docs/api.md`): `sym_level`, `sym_ramp`, `sym_base`, `sym_start`, `sym_doodads` keep
   rotational or mirror symmetry exact. Do not place one side by hand.
4. `ladder_layout` and `terrain_quality` check bases, symmetry, rush distance, ramps, levels and doodad density
   statically. Pathing timing, building placement feel and balance need a real editor and in-game test, so say so in
   the report.
5. Deliver only the ZIP from `python3 tools/deliver.py <map>`.

## Custom AI behaviour

When planning, building or fixing a custom AI, follow `docs/rules/ai.md` (`GEN-AI-01` to `GEN-AI-25`):
- Custom AI armies leave gathering and defense after a bounded time, attack when superior or at maximum supply, retreat only after comparing the whole army, retarget destroyed targets and log decisions (GEN-AI-26).

- AI expansions build the town hall at the intended base spot: same cliff level as the base's minerals and geysers, standard gap and balanced access to all of them; cache bases at initialization and log the choice (GEN-AI-25).
- Research weapon, armor and unit upgrades for the units the AI fields; check the current level, consider every owned research building and log outcomes (GEN-AI-27).
- Minerals come first: build gas only after enough workers mine minerals, and refill every gas building that still has gas.
- Every faction must be able to produce its worker, including workers shared by several factions.
- Launch repeated waves by army strength, retarget and regroup, finish weakened enemies, and defend only against real threats.
- Send mobile detectors with attacks and respond to cloaked and burrowed enemies with detection.
- AI timed-life combat spawns attack the nearest suitable enemy immediately, stay out of wave strength, rallies and defense, and attack again when idle (GEN-AI-28).
- Log the AI every minute for the whole game, with build orders, every attack wave and the reasons for decisions.
- Run the map checks; `ai_unit_permissions`, `ai_logging` and `ai_defense_readiness` in `tools/checks/checks_ai.py` cover part of these rules. Confirm behaviour with a logged game before claiming it works.
