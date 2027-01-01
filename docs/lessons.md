# Lessons (how StarCraft II maps went wrong before)

Public, map-level lessons. Every one has a rule in `docs/rules/` and, where measurable, a check.

## Halvard Dust 1 "Signal Fire" (first SC2 test mission, rejected)
| What the user saw | Cause | Rule / check |
|---|---|---|
| The SC2 Editor showed no units and no doodads, although both were in game | The generator did not write the `.version` component files every editor-saved map has (most likely cause, being confirmed with diagnosis copies D1-D5); also objects for an undefined player 3, a dangling start location, `Player="0"` on neutrals, template leftovers | EDITOR-01..06, `check_editor_structure`, `check_template_leftovers` |
| Enemy bases did not gather and had no AI | Waves were spawned by script; no AI was started | MIS-AI-01, `check_ai_players` |
| Minerals below the playable edge, optional quest impossible | Resources and a quest target placed outside the playable bounds | GEN-RES-01, `check_resources_playable` |
| Terrain looked awful | Single cliff level, ridges faked with rocks on pathing blockers | GEN-TER-01..04, `check_terrain_quality` |
| The natural's geyser could not be built on | A doodad overlapped the geyser footprint | GEN-RES-02, `check_geyser_clearance` |
| No voices, text only | No audio pipeline | MIS-VOICE-01, `check_voice` |
| Hard and Brutal unreachable when played alone | Difficulty read only from the campaign setting | MIS-DIFF-01, `check_difficulty` |
| An editor save would wipe the mission | Logic lived only in `MapScript.galaxy`, `Triggers` was empty | EDITOR-07, `check_triggers_persist` |
| The main objective was done before the first enemy contact | No timing budget | MIS-PACE-01, `check_design_brief` |
| Faked intro combat, speakers that could die | Scripted kills; ordinary workers as speakers | MIS-STORY-03, manual |

## Rimegate LE (MOD-23 ladder map, rejected 2026-12-09)
| What the user saw | Cause | Rule / check / fix |
|---|---|---|
| Black patches again: blobs at the P1 main beside the main ramp, at the P2 main cliff top near the main ramp, and in the north-field terrace area, some L-shaped on flat low ground near the ramp feet | Ramp encoding differed from Blizzard: side pieces at the wrong offset (only right for w = 4.24), slope cut into the plateau so the plateau touched the slope from the side, wrong centre parity, several vertices capped at 7/8 in a row; `t3CellFlags` set on only 2 of the 4 cells of a cliff cell instead of the whole 2x2 cell | GEN-TER-13, `ramp_template`; GEN-TER-14, `cliff_cell_flags`; generator stamps the measured ramp template. Static comparison only (Rimegate: 26 of 28 ramp 3x3 patterns unknown to Blizzard before, 0 after); not confirmed in editor or game |
| Mains overloaded with odd-looking doodads | The dresser scattered bricks, stones, cliff props, spires and brambles over the main's build space: 23 solid doodads deeper than 3 cells per main (33 Blizzard ladder maps: at most 3, 2025 pool at most 1) | LAD-MAIN-01, `main_restraint`; `decorate` keeps only flat doodads in a ladder main's build space |
| The three central routes to the enemy felt very narrow | Sluice ford (with its 6x6 rock) and both tower lanes are only 6 cells at their narrowest; on every Blizzard ladder map the widest central route keeps at least 8, the 2025 pool 8-14 (median 11.5). To pass, Rimegate's three routes would need at least 8 and should be 10-12 wide, with narrow spots only as short deliberate chokes | LAD-ROUTE-01, `central_routes` |
| The playable map shape does not have to be rectangular | Current pool maps shape the outline with void and cliffs (67-90 % of the playable rectangle walkable). Rimegate (73 %) is inside that band; `LadderProject.sym_outline` gives the library a shaped outline | LAD-OUTLINE-01, `outline_shape` |

**Talematros Steps and Dustfall Relay (v1, v2) share the ramp flaw** (GEN-TER-13); they are not rebuilt. Talematros Steps also fails LAD-ROUTE-01 (its central route is 6 wide), Dustfall Relay v2 fails LAD-MAIN-01 in one main (14 solid doodads).
The three new checks run on ladder maps only; the Dustfall Relay figures above come from calling them directly on that mission.

## Kessel's Rest (The Long Molt, chapter 1), user test

| What the user saw | Root cause | Fix and check |
|---|---|---|
| Black diagonal staircases on every ramp, in editor and game (third time black patches) | `t3CellFlags` in ramp cells: value 1 was set on every cell whose corners differ, i.e. a one-cell staircase along the slope's top edge, and missing on the side-piece cells. MOD-24 fixed heights and rampList, and `cliff_cell_flags` skipped ramp cells as "not understood yet", so every check passed. Byte-for-byte comparison with 729 Blizzard ramps found the rule (docs/format/terrain.md) | GEN-TER-15, `ramp_cell_flags`; generator writes the measured rule. Kessel's Rest FAILs (423 of 1136 ramp cells), Rimegate FAILs (326 of 1032), Blizzard pool 31 PASS / 5 WARN (<= 3 %), scratch rebuild of Kessel's Rest PASSes (1136 of 1136). Static only |
| Red errors at mission start: "CActorDoodad[SmokeStack_Smoke_Constant_Sm/Lg] Model produces empty (zero) bounds" | The build script hand-placed SmokeStack_* actors picked from the full catalog id list; no Blizzard ladder or campaign map uses them (Blizzard smoke: SmokePillarsTall, SmokeEruption, SmokeEmbersMedium, SmokeMedium) | GEN-DOOD-01, `doodad_types`; `MapProject.doodad` refuses blocked types; names of all doodads Blizzard maps place in `data/blizzard_doodads.json` (unknown types warn) |
| Red error "UI: Failed to locate specified Desc [PremiumIcon]" | Not the map: PremiumIcon exists only in Blizzard's lobby (Glue) layouts; the map ships no layout and no frame hookup. The earlier explanation (dependency order) was wrong | Docs corrected (docs/format/components.md); GEN-UI-01, `ui_layout_refs` keeps maps free of layouts/hookups. Owner can confirm with an empty editor map |
| Objectives panel overlapped the "Relays silenced" counter | Counter panel was anchored top-left at 20,250, the objectives corner | MIS-COUNTER-02, `counter_placement`; runtime puts counters at the top centre. Position on screen unproven until tested |
| Same doodads everywhere (repeated lava fields and craters), little variety | `decorate` scattered a few types evenly over whole zones; no grouping, no type cap; the Mar Sara palette in the script had 26 types against a Blizzard campaign median of 51 | GEN-DOOD-02, `doodad_variety` (types < 28 AND same-type spread > 0.63, from 52 Blizzard campaign maps); `decorate(groups=(lo, hi), max_type_share=)`; script uses a Blizzard Mar Sara palette in grouped patches (rebuild: 41 types, spread 0.42, PASS) |
| Giant rock formations that look impassable but are passable | Rock-like doodads without an actor footprint (Rock_Cliff_Chunks, MarSaraCliffDoodadLarge) stood on walkable ground; Blizzard paints no-pathing under such doodads, the forge paints none | GEN-DOOD-03, `walkthrough_rocks`; `decorate` keeps footprint-less solid doodads off walkable ground (footprints in `data/doodad_footprints.json`). Kessel's Rest 41 of 81, Rimegate 310 of 946; pool 36 PASS |
| Enemy bases had too little build space | The Redline main plateau at (108, 20) was planned small; decoration and structures left 64 free cells within 14 of the hall (pool mains min 96, p10 146, median 216) | MIS-BASE-01, `enemy_base_space`. Still FAILs in the rebuild: the delivered map stays as it is (Lernmodus); future layouts must reserve a computer main plateau of ladder-main size before decorating |
| Medivacs unloaded too much (12 Marines, 6 Marauders, 2 Siege Tanks) | `vsf_Drop` spawned the whole cargo under one dropship | MIS-DROP-01, `drop_loads`; `vsf_Drop` splits the cargo over ships of real capacity (Medivac 8 slots); a Hercules (30 slots, `MapProject.hercules()`) only when a big drop fits the design (never a must-include; The Molt repeated Kessel's Rest's drops, MIS-VAR-03) |
| Units suddenly gained abilities | Heart reward: `TechTreeUpgradeAddLevel` for Zerg armour and melee level 1, granted silently when the heart was secured | MIS-REWARD-01, `side_quests`; rewards announced beforehand and given visibly, preferably units or resources (rebuild: +300 minerals / +150 gas with a message, hinted in M02) |
| Side quest poorly presented: timer not announced, no vision, ping seemed to be elsewhere | The quest marker pinged before the announcing line M02, had no vision; the timer's expiry pinged the lifter spawn (118, 30) instead of the heart. Hold radius 14 cells contained the Redline main's Barracks and Missile Turret (9.8-10.5 cells away), so securing the heart meant attacking the enemy main | MIS-SIDE-01, `side_quests`: announce (voiced), then `vsf_QuestMark` (ping + label + revealer from the target unit), then countdown; expiry pings nothing elsewhere; declared targets need a ground path from the start and every entry and no non-guard enemy structure in the hold radius. Ground paths exist (start to heart about 76 cells); rebuild: hold radius 8, expiry ping removed |
| The Molt told its story like StarCraft 1 | Lines at the start, no cinematic, no outro | MIS-SD-01..04, `story_delivery`, `MapProject.cinematic` |
| The Molt repeated Kessel's Rest's drops | A feedback rule was applied as a must-include | MIS-VAR-03, `mechanic_variety` |
| Box-shaped playable area; bare flat outside; clumps on the wall | No outline or edge helper, no check | GEN-EDGE-01..03, `playable_outline`, `oob_terrain`, `edge_doodads` |
| Mineral line on open ground; red extractor grid | Backing never measured; check tested only the geyser's centre cell | GEN-BASE-03, GEN-RES-06, `mineral_backing`, `base_spots_clear` |
| "Could not get timer" every tick in The Molt | A watch read a countdown before it was started | MIS-TIMER-02, `timer_guards`, `vsf_TimerLeft` |

Working lesson 2: a static path check is not a playability check for a quest: look at what stands around the target within the quest's condition radius, and count every other player slot (including neutral/hostile scripted slots) as an enemy unless the quest declares it as guards.

Working lesson: when the user still sees a rendering bug after a "fix", compare EVERY terrain file of the affected area with Blizzard, not only the layer the last fix touched; a check that skips a case "not understood yet" is a known blind spot and must be listed as such in the report.

**Blizzard campaign reference data for the new checks (partial extracts).** The Blizzard campaign folders in the local SC2GameData copy (`ref/gd/campaigns`, 62 `.sc2map` folders) are partial extracts: they contain `Objects`, `MapScript.galaxy` and `t3Terrain.xml`, but no `MapInfo`, `t3HeightMap` or `CellAttribute_*` files. `tools/checks/run_all.py` stops at load ("map cannot be read: 'NoneType' object is not subscriptable"), so `walkthrough_rocks` and `enemy_base_space` cannot be run on them, because both need the height and pathing layers. `doodad_variety` reads only `Objects`: recomputing its formula on those Objects files gives 52 of 60 maps with at least 50 doodads, distinct types p10 28 / median 51, same-type spread median 0.45 / p90 0.63, and 2 maps in the zone where both are bad. That matches the thresholds in GEN-DOOD-02. This is a formula recompute, not a `run_all` result. Blizzard walk-through-rock and enemy-base-space figures for campaign maps stay unmeasured until complete campaign map files are available.

## Process lessons (all SC2 work)
- **Outline first, then a chapter.** A request for a mission or a random mission starts with a written outline of the whole
  campaign; then one chapter is chosen, at random with a recorded roll when a random mission was asked for
  (`SC2-CAMPAIGN-OUTLINE-FIRST`, `docs/workflows.md` section 1).
- **Learning mode: fix the library, not the delivered map.** When the user only reports a problem, find the root cause in the
  generator, helper, check or guide and fix it there. Do not rebuild or redeliver the map unless asked
  (`docs/decision-logic.md` section 6).
- **Examples are for learning, never for copying.** Never copy layout, terrain, story, names, numbers or triggers from an
  example mission, design brief or good/bad case (`examples/good-vs-bad/`). Take the principle only; reusing a few general
  ideas by accident is fine.
- **Keep the good examples good.** After every new rule or check run `python3 tools/selftest_examples.py`. A good example
  that fails moves to the bad examples with the reason and is replaced by a better one.
- **Custom content is allowed.** Campaign missions may use custom units, abilities and models (imported or composed from
  existing models through actors and attachments). The library writes custom units, abilities, buffs and composed
  models (`sc2forge.custom`, check `custom_content`); editor loading is unverified (`docs/custom-content-notes.md`).
- **A hero is a campaign hero, not a renamed stock unit; and no gimmick abilities.** Hollin Reach v1 gave Venn (a Queen)
  Speed 2.95 (about 7.9 on creep), removed her Burrow and added a scripted lure ("False Echo"): Sasbe called it junk. The
  v1 fix overshot: v2 made Venn a plain stock Queen (175 life, Creep Tumor, Spawn Larva, no hero strength, Burrow on the
  VoidMulti column 3), and Sasbe called that "not a hero" and "x=3 instead of x=4". Blizzard's heroes (K5Kerrigan) are their
  own parentless units with every field written: 300 life, regeneration 2, speed 2.25 (creep x1.3), a small own kit, own
  card with Burrow at Row 2 Column 4. Build heroes with `custom.hero_unit`; every kit ability needs a use line; "near
  stock" only forbids unexplained boosts and mission-only junk (`MIS-HERO-10`, `MIS-HERO-14`, `docs/decision-logic.md`).
- **Think through every player unit before building a detection feature.** Hollin Reach v1 alarms fired on transformed
  Changelings and through walls on plain range. List the player's units and abilities (Burrow, Changeling, cloak,
  Spawn Broodling, Transfusion, air units) and decide for each how the sensor treats it, before writing the runtime.

## Design coherence lesson
Technical checks can pass while a mission still feels incoherent: overlapping resources or structures, enemy air or cloaked units with no reachable counter, silent >20 s waits after objective completion, and unexamined choices or non-obvious mechanics. Checks `colocated_placements`, `enemy_answers`, and `dead_pauses`, brief lines (`SYSTEM_VALUE`, `RESCUE_BUDGET`, `CHOICE_INTEGRITY`, `MAIN_BASE_RESERVE`), and self-review questions 11-14 enforce these before delivery.

## Galaxy embedding and verification

Embed Galaxy code only through raw strings or files (GEN-GALAXY-01). Every verifier runs the strict Galaxy compile check and the UnitCreate cross-checks (GEN-GALAXY-02); see docs/rules/general.md.

## Build facts and checker warnings

Read every data fact from the exact build file (GEN-PROOF-01). Fix every WARN or list it with a specific reason before delivery (GEN-WARN-01); see docs/rules/general.md.

- Confirmed-good MainRun stages (user playtest bank log, PASS opening/objective/victory/bombard/manual-path): the opening watchdog, objective identity counting, mission-owned victory flag, spore-shell bombard stage and manual-path stage (moved objective killed by army orders) are proven-good patterns; keep their stage assertions as known-good fixtures and do not weaken them when fixing neighbouring stages.

## Confirmed-good (playtest pass, recorded as evidence)

| What the user confirmed | Solution protected | Rule / check |
|---|---|---|
| Full MainRun pass in game: opening, cinematic, portrait, custom ability, attack, build, bombard, objectives, manual-path, defeat and victory stages all PASS | Objectives armed before cinematic, MainRun waits for intro completion, struct-form wireframe binding, valid mover chain, buildable custom structure with builder slot/button, both-planes weapon filter form, speaker registry with portrait race fit | MIS-TEST-01, GEN-ASSET-01, MIS-CUSTOM-07, MIS-VOICE-06; known-good fixtures beside known-bad ones |
