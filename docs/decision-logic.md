# Decision logic

How an agent working with StarSkillForge decides, in tables and trees. Everything here is derived from `AGENTS.md`,
`docs/rules/`, `docs/lessons.md`, the checklists and the gate; where a decision is a rule, the rule ID is named.
If this page and `AGENTS.md` ever disagree, `AGENTS.md` wins and this page is stale: fix it.

> **Examples are for learning, never for copying.** Never copy layout, terrain, story, names, numbers or triggers from an
> example mission, design brief or good/bad case. Take the principle only. Accidentally reusing a few general ideas is fine.

## 1. Which rule wins (rule levels)
Rules come in four levels (`GEN-RULE-LEVELS`). On a conflict the higher level wins:

| Level | What it is | Where it lives | A deviation needs |
|---|---|---|---|
| 1. Fixed rules | Always hold (scope, delivery, honesty, never gaming a check) | `AGENTS.md` "Never", `docs/rules/general.md` | Nothing can waive them |
| 2. Mission design | A per-mission choice that departs from a default | The design brief, with its reason | A named exception line (`*_OK:`) with at least four words of its own reason |
| 3. Campaign rules | Optional, chosen once per campaign | The campaign outline and chapter design notes (`campaigns/`) | A line in every chapter that uses them |
| 4. Classic standards | Blizzard campaign defaults and measured bands | `docs/terrain/`, `docs/ladder-map-design.md`, `docs/rules/` | A named exception line with a reason |

```
Is the thing a fixed rule?            -> follow it, no exception
Else does the design brief name it?   -> follow the brief (its exception line must carry a real reason)
Else is it a campaign rule?           -> follow the campaign's choice, consistently in every chapter
Else                                  -> follow the classic standard or measured band
```
A request from the user changes levels 2-4 for the work at hand; it never waives a fixed rule or a gate FAIL.
Rules learned in another game stay in that game (`GEN-PORT-ONLY-EXISTING-MECHANICS`).

## 2. Ask the user, or proceed?
Decide design details yourself and defend sound designs (`GEN-DECIDE-AND-DEFEND`); build only what was asked
(`GEN-BUILD-ONLY-WHAT-WAS-ASKED`).

| Situation | Decision |
|---|---|
| The request is clear, only options differ (model, effect, setting, name) | Proceed and decide. Report the decision and why. No option menus. |
| The user questions a design that follows the rules | Explain why it is right first; change it only if the user still wants that. |
| The request is ambiguous about the intent, referent or scope: which variant, map, mission, sketch, build, file or earlier option is meant; one item or several; repair or feedback | Stop before acting. Ask one focused question naming the plausible options and "your choice" where delegation is appropriate. Wait for the answer, then record CLARIFIED_SCOPE (GEN-CLARIFY-01). |
| A new map or mission is about to be built and the user has not chosen whether to see a sketch | Offer sketch first for approval, build directly, or "your choice" (GEN-SKETCH-01). Combine this with the clarification question if both are needed. |
| The user declines a sketch or chooses direct build | Build without a sketch and record SKETCH_CHOICE: direct. |
| The user delegates the sketch decision with "your choice" | A simple layout with one clear route and low risk: build directly. Several branches, elevation levels, crossings, gates or competing routes: make a sketch. Record the reason and do not ask again. |
| An extra idea would improve the map but was not requested | Do not build it. Put it in the report as a proposal. |
| Own campaign/mission or custom units/heroes/structures | Ask which model sources are acceptable as a multi-select (stock / reimported composed / reimported optimized / externally imported / newly self-made / all / your choice) before building (`GEN-ASK-MODEL-SOURCE`). |
| New or changed units, heroes, buildings or abilities | Proactively offer a provided test map or an agent self-test before building, also for standalone content (`GEN-ASK-HOW-NEW-CONTENT-IS-TESTED`). |
| A required tool or data set is missing (`DEPENDENCIES.md`, `external/`) | Install it yourself (`DEPENDENCIES.md`, `external/README.md`, `python3 tools/sc2/fetch_external.py`); stop and ask the user only if it is truly impossible without them. No silent downgrade, no flat placeholder map. |
| The map may have been edited in the SC2 Editor | Check the provenance record; tell the user a rebuild replaces their editor changes. |
| Touching the user's PC or game | Never without explicit permission. The user runs tests locally and may send replays, logs or screenshots. |

## 3. Campaign and chapter selection
```
Request is "a mission", "a random mission", or "a map with a story"?
  -> it is a campaign mission: write the campaign outline FIRST, even for one mission
Outline (campaigns/<campaign>/outline.md): the whole campaign - premise, cast, campaign rules,
  chapter list (title, place, tileset, size, duration, mission type and pressure source), what changes between chapters
Random chapter requested?  -> choose one chapter of the outline at random (a recorded roll, not a favourite); build that chapter
Specific chapter named?    -> build that chapter
Then: chapter design note -> design brief -> build -> check -> self-review -> gate -> deliver
```
Neighbouring chapters never share the same mission type, side pattern, tileset or start corner. The pattern lists and
catalogues are examples to inspire, never a limit: invent beyond them. Example of the process: `campaigns/the-long-molt/`
(outline, roll, chapter design note). That campaign is a plan and a first chapter, not a template to copy.

## 4. Difficulty, power budget and pacing
| Decision | Rule |
|---|---|
| How many difficulties? | Four: Easy, Normal, Hard, Brutal (`SC2-FOUR-DIFFICULTIES`, `MIS-DIFF-01`); each changes the game measurably (`MIS-DIFF-02`). |
| How hard is Normal? | Hard from the first chapter and rising over the campaign. The enemy starts stronger than the player and spreads over more bases as the campaign goes on (`SC2-FROM-BW-ENEMIES-STRONGER`). |
| How strong is the enemy? | Planned against the player's REAL power at that point (`POWER_BUDGET:` in the design brief). |
| When does the first fight happen? | Before the earliest time the first main objective can be done (`FIRST_CONTACT:`, `MIS-PACE-01`). |
| How long is the mission? | Declare `TARGET_DURATION:` with a time budget per objective; about one encounter per 1-2 minutes (`GEN-TARGET-DURATION-AND-THREAT-BUDGET`). |
| Where does pressure come from? | Visible sources (a base, a drop pad, a wave origin), varied composition and timing, lasting until victory can fire (`MIS-WAVE-01`). |
| How big is a drop? | Only what the ships can hold: a Medivac carries 8 cargo slots, a Hercules 30; when a big drop fits the design a Hercules carries it, never as a must-include and never in the chapter right after another drop mission (`MIS-DROP-01`, `MIS-VAR-03`, `drop_loads`, `mechanic_variety`). |
| Which tech is available? | Restrict the tech tree to the chapter and grow it over the campaign (`MIS-TECH-01`, `GEN-TECH-GROWS`). |
| Which dependency stack? | Exactly one (`TECH_STACK`, `GEN-DEPS-02`, check `dependency_stack`): multiplayer, one campaign stack, or a StarSkillForge mod. A unit the stack lacks is cloned into the map data, never pulled in by a second stack (docs/knowledge/sc2-dependency-stacks.md). |
| How big is the start army, how does it stand? | Small like Blizzard (`MIS-START-03`, at most 26 supply without `START_FORCES_WHY`) and in loose groups (`MIS-PLACE-02`, `placement.place_group`). |
| A stealth or infiltration mission? | Alarm network with true rings, Calling labels, detectors, announced consequence and a live counter (`MIS-ALARM-01/02`, `docs/knowledge/sc2-stealth-missions.md`); no base only with `NO_BASE:` and a reason (`MIS-NOBASE-01`); unreachable wall mass painted no-pathing (`GEN-TER-12`). |
| A hero, infiltration or cave mission without a base? | Declare `MISSION_TYPE: hero\|infiltration\|cave` plus `NO_BASE:` in the brief, then build to the Blizzard hero numbers: organic outline, 50 % corridor and 59 % wall-near ground, ramps w 1.4-2.8 on caves, enemy supply at least 9 times the start supply, vision reveals and pings for objectives, alarm lights or cameras instead of sight rings, 42+ doodad types (`MIS-HERO-01..09`, docs/knowledge/sc2-hero-missions.md). |
| A custom unit, bigger, or invulnerable? | Own actor and identity (`GEN-CUSTOM-02`), one attack/move ability (`GEN-CUSTOM-03`), scale outside 0.85-1.15 only with reason, cue, Heroic and scaled radii (`GEN-CUSTOM-04`), invulnerable only with a visible cue and an explaining line or out of reach (`MIS-INVULN-01`). |
| A hero in a mission: which stats and abilities? | A campaign hero built like Blizzard's K5Kerrigan (`custom.hero_unit`): its own unit with no stock parent, hero-grade strength (life at least max(250, 1.6 x the stock look), armour at least 1, regeneration at least 0.5), speed 2.25 and creep x1.3 at most (Blizzard's hero reference), a small kit (about 2-3 abilities) and its own burrow pair on the campaign card position (Row 2 Column 4). Every kit ability has a `HERO_ABILITY_USE: <ability> :: <where and why>` line; Spawn Larva and Creep Tumor only with a hatchery or creep on the map; no mission-only scripted ability (Hollin Reach v1 'False Echo' was junk, v2's plain 175-life Queen with Creep Tumor was 'not a hero'). Speed above the reference needs `HERO_STATS_OK`, a map-made ability `HERO_ABILITY_OK` (both count as exceptions) (`MIS-HERO-10`, `MIS-HERO-14`, `hero_stock_kit`, `hero_card_positions`). |
| How does the mission tell its story? | A story-delivery plan first (`MIS-SD-01..04`, check `story_delivery`): intro cinematic with letterbox, camera shots, scripted action and voiced lines (`MapProject.cinematic`), reactions during play through portrait transmissions, an outro before the victory. Brood War style (a wall of lines, fixed camera) is a defect (docs/knowledge/sc2-story-delivery.md). |
| Does the mission repeat the previous chapter? | Never its signature mechanic (`SIGNATURE_MECHANICS`, `PREVIOUS_MISSION_BRIEF`, check `mechanic_variety`); Hercules and Medivac drops are one family. A repeat needs `MECHANIC_REPEAT: <family> :: <story reason>`. A feedback rule says HOW to do something when it fits, never that it must appear (`MIS-VAR-03`). |
| What does each enemy AI do? | A deliberate decision per computer or scripted player, with story and gameplay reason: expand, rebuild, static, or static with scripted waves (`AI_PLAN`, `MIS-AI-03`, check `ai_plan`; Blizzard campaigns use scripted waves and often rebuild, rarely expand: docs/knowledge/sc2-campaign-ai.md). |
| How is a key enemy unit protected? | Prefer letting key ships and bosses be destroyed early on purpose when it fits, with a clear consequence or reward; scripted invulnerability is the exception with cue, explanation and a `KEY_TARGETS: <unit> :: destroyable-early \| invulnerable-until-<phase> :: why` line (`MIS-INVULN-01`). |
| What shape is the playable area, and what lies outside? | Organic outline (`MapProject.shape_outline`, `GEN-EDGE-01`), dressed out-of-bounds terrain with height and varied doodads (`MapProject.dress_edges`, `GEN-EDGE-02`), no large non-edge doodad clumps on the wall (`GEN-EDGE-03`). Never a box or an octagon (docs/knowledge/sc2-map-edges.md). |
| Where do mineral lines and geysers stand? | Mineral line with its back against a cliff, chasm or water (`MapProject.base` backs it by default, `GEN-BASE-03`); every geyser and town-hall footprint fully buildable, no cliff within 2 cells (`GEN-RES-06`, `base_spots_clear`). |
| May a script read a timer? | Only through `vsf_TimerLeft` / `vsf_CountdownLeft` or behind a null guard (`MIS-TIMER-02`, `timer_guards`). |
| What does a reward look like? | Announced beforehand and handed over visibly; prefer units or resources; never a silent ability or upgrade gain (`MIS-REWARD-01`). |

## 5. Base, expansion and layout choices
| Question | Decision |
|---|---|
| How much room does a computer base need? | At least 120 free build cells within 14 of each computer town hall; plan the plateau in the layout before decorating (`MIS-BASE-01`, `enemy_base_space`). |
| How decorated is a main? | Sparse and readable: flat doodads only in the build space (`LAD-MAIN-01`, `MIS-MAIN-01`). |
| How wide are the main attack routes? | As wide as on the current pool: ladder at least 8 cells, aim for 10-14 (`LAD-ROUTE-01`); mission routes at least 14 cells (`MIS-ROUTE-01`). Only deliberate chokes are narrow. |
| Must the playable shape be a rectangle? | No. Shape the outline with void and cliffs like the current pool (`LAD-OUTLINE-01`). |
| Is a doodad solid-looking? | It must be unpathable. Footprint-less solid doodads never stand on walkable ground (`GEN-DOOD-03`, `walkthrough_rocks`). |
| Do doodads repeat? | Vary and group them like Blizzard campaign maps; each area gets its own mix (`GEN-DOOD-02`, `doodad_variety`). Use only doodad types Blizzard maps place (`GEN-DOOD-01`). |
| Is everything inside the playable bounds? | Every unit, base, resource and building site, and every scripted point (`GEN-BOUNDS-01`, `GEN-BOUNDS-03`). |
| Is a region empty? | Large empty areas are rare (`GEN-NO-LARGE-EMPTY-AREAS`). |
| Which ladder reference? | The CURRENT ladder map pool; analyse it first and build one ladder map at a time (`SC2-LADDER-CURRENT-POOL`). |

## 6. Feedback: fix the library or rebuild the map?
```
User reports a problem with a delivered map
  |- Did the user ask to fix THAT map ("fix it", "rebuild it", an explicit map name and request)?
  |     yes -> fix scope = exactly what was marked; log the prompt, back up, rebuild, gate, deliver the ZIP
  |     no  -> LEARNING MODE (also when the user says "learning mode" or "I am only telling you"):
  |            1. Do NOT rebuild or redeliver that map. A new rule applies to future maps only
  |               (GEN-RESPECT-DELIVERED-AND-EDITED).
  |            2. Find the root cause (generator, helper, check, guide), not the symptom. When a rendering bug survives
  |               a fix, compare EVERY terrain file of the affected area with Blizzard maps.
  |            3. Check the whole class: which other maps, units, doodads, triggers share the property?
  |            4. Classify: game rule -> `docs/rules/`; working mistake -> `docs/lessons.md`;
  |               measurable property -> a check with a known-bad and a known-good fixture, registered in data/rules.json.
  |            5. Re-check the good examples against the new rule or check (`python3 tools/selftest_examples.py`);
  |               a good example that fails moves to the bad examples with the reason and is replaced.
  |            6. Run `python3 tools/selftest.py` (0 FAIL) and `python3 tools/checks/check_repo_clean.py`; commit in English.
  |- While the user still gives feedback on a test map: only collect the criticism and verify suspected issues; report
  |  results, do not change that map.
  |- The user is frustrated about a repeated issue: say what went wrong and why first, then fix.
```

## 7. When does a FAIL block?
| Result | Decision |
|---|---|
| Any FAIL or crash in a check | Blocks delivery. Fix the map, or fix the check with a fixture if the check is wrong, and say so. Never call a FAIL "known" or "existing". |
| WARN | Does not block, but read it as the player would. A WARN repeated on every map is a design fault, not a pass. |
| A required exception line (`*_OK:`) | Allowed only with a concrete reason of your own; the gate lists every exception (`GEN-DEL-04`). |
| The gate refuses | Fix and rerun `python3 tools/deliver.py`. Never deliver around the gate. |
| A check passes but the map looks wrong in the preview or in the user's test | The user's observation wins: fix the root cause, and if the property is measurable, add a check. A check that skips a case "not understood yet" is a blind spot and is listed in the report. |
| A check seems wrong | Verify against the game's own data or official maps first; a tool refusal is not a fact about the game. |

## 8. What counts as proof
| Level | Source | May be called |
|---|---|---|
| Structural | Checks that compare the archive with editor-saved Blizzard maps | "structurally consistent" |
| Static | Checks that analyse script, layout or audio without running the game | "predicted": a check is a prediction, not proof |
| Seen in the editor or game | The user opens, saves and plays the map and sends results (replay, log, screenshot) | "tested in the editor" / "tested in game" |

Never write "works" for something only checked statically. Say in the report what was not tested in the editor or game
(`GEN-DEL-05`). Planned features (custom units, custom models, `docs/custom-content-notes.md`) are unverified.

## 9. Using examples
| Question | Decision |
|---|---|
| May I copy from an example? | No. Never copy layout, terrain, story, names, numbers or triggers. Examples show the pipeline and the principles only (`GEN-EXAMPLES-ARE-STRUCTURE`). |
| An example breaks a new rule | Fix the example too (examples get copied), and re-check all good examples (`python3 tools/selftest_examples.py`). |
| A "good" example is later found to be bad | Move it to the bad examples with the reason and replace it by a better good example (`examples/good-vs-bad/README.md`). |

## 10. Where a new rule goes
Game rule -> a rule in `docs/rules/` with an id; working mistake -> `docs/lessons.md`; measurable property -> a check in
`tools/checks/checks.py` with fixtures; mapping -> `data/rules.json`. Then `python3 tools/selftest.py`.
