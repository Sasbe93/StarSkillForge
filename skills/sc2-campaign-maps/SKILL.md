---
name: sc2-campaign-maps
description: Use when planning, building, fixing or delivering StarCraft II campaign missions (.SC2Map) with StarSkillForge - design brief, terrain, bases, AI, difficulty dialog, voiced transmissions, waves, objectives and the deliver.py gate.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# SC2 campaign missions (StarSkillForge)

**Terrain, gates and tests:** visible obstacles must match no-pathing paint (GEN-TER-16), and each playable chamber is a declared named composition (GEN-DOOD-04). Protect ability-gate blockers and keep gates out of main objectives unless the ability is central (MIS-GATE-01, MIS-OBJ-05). MainRun helpers use bounded timeouts (MIS-TEST-01), and creep removal covers normal and permanent creep with a test assertion (MIS-CREEP-01).

**Before any action, clarify an ambiguous request (GEN-CLARIFY-01):** if it is unclear which variant, map, mission, sketch, build, file or scope the user means, ask one focused question naming the plausible options, plus "your choice" where delegation is appropriate, and wait; record the answer as CLARIFIED_SCOPE. Decide ordinary design details yourself. **Before building a new map or mission, offer a sketch (GEN-SKETCH-01):** sketch first for approval, build directly, or "your choice". Record SKETCH_CHOICE; proceed without a sketch when the user declines or chooses direct build, and decide from layout risk without asking again when the user delegates.

## Loading screen
Every mission map, including test maps, needs its own loading screen (`GEN-LOADING-01`). `MapProject.build()` composes one automatically. To use a fitting composed or generated image, call `m.set_loading_screen('output/MyMap/loading.png', title='My Map', tip='Build an expansion early.')` before building. Choose the image or composition that fits the mission, use only redistributable images, and keep the English text free of story spoilers. See the [loading screen API](../../docs/api.md#loading-screens-gen-loading-01).
Generate fresh loading art per mission by default (composition/colors distinct from the previous chapter, declared in `LOADING_ART`); reuse a previous image only with a `LOADING_ART_REUSE` story-fit justification (`loading_art_freshness`, MIS-SD-05). Likewise prefer a new model per custom object, declare `MODEL_PROVENANCE` per custom unit/structure, and reuse a model look only with a `MODEL_REUSE` story fit (`model_reuse`, MIS-CUSTOM-07).

The repository is the source of truth. This skill only routes you there.

1. Open the StarSkillForge checkout and read `AGENTS.md` completely. Follow its numbered workflow. Do not skip steps.
2. Once per checkout: `python3 tools/sc2/fetch_external.py`, then `python3 tools/selftest.py` must exit 0.
3. Tick `docs/checklists/pre-build.md`. Rules: `docs/rules/missions.md`, `docs/rules/general.md`,
   `docs/rules/campaign-general.md`, `docs/rules/sc2-campaign.md`. Bar: `docs/quality-bar.md`.
4. Log the prompt with `tools/provenance.py add-prompt` (exact model id or `unknown`).
5. Fill `output/<name>/Design_Brief.md` from the template first. It needs FIRST_CONTACT, power budget, difficulty table, voice cast, the SPEAKERS registry (race, faction, importance, portrait unit, introduction beat per dialogue speaker, MIS-VOICE-06) and briefing. Every portrait must show the speaker's own race/faction, and major/recurring characters are introduced before they carry dialogue.
6. Build only through the API in `docs/api.md` (`MapProject`: `base`, `computer`, `decorate`, `say`, `mission_code`)
   and `tools/build.py`. Never hand-write archive files. Never copy layout, story or numbers from `examples/`.
7. `python3 tools/checks/run_all.py <map>`, then write `Self_Review.md` with concrete names, places and times, and tick `docs/checklists/pre-delivery.md`.
8. Deliver only `output/delivery/<name>_delivery.zip` from `python3 tools/deliver.py <map>` (exit 0).
9. Report honestly. Static checks are not editor or in-game proof. List what the user must test in the SC2 Editor and in game.

Feedback: game rule -> `docs/rules/*.md` with an id; measurable -> a check and fixtures registered in `data/rules.json`; working mistake -> `docs/lessons.md`. Then run the selftest and commit.

## Lessons from the Kessel's Rest user test (see `docs/lessons.md`)
- Ramps: `t3CellFlags` follows the Blizzard ramp rule (GEN-TER-15, `ramp_cell_flags`). Black staircase patches came from flagging every mixed ramp cell.
- Doodads: use only types Blizzard ladder/campaign maps place (`tools/lib/sc2forge/data/blizzard_doodads.json`, GEN-DOOD-01, `doodad_types`); no `SmokeStack_*`. Solid-looking doodads without a footprint never stand on walkable ground (GEN-DOOD-03, `walkthrough_rocks`). Vary and group doodads like Blizzard campaign maps: `decorate(..., groups=(lo, hi), max_type_share=)`, many tileset types (GEN-DOOD-02, `doodad_variety`).
- Computer mains: reserve a plateau of ladder-main size before decorating (MIS-BASE-01, `enemy_base_space`, >= 120 free cells within 14).
- Drops: `vsf_Drop` splits cargo over ships of real capacity; use the Hercules for a big drop only when it fits the design and the previous chapter had no drops (never a must-include; `MapProject.hercules()`, MIS-VAR-03, MIS-DROP-01, `drop_loads`).
- Side quests: announce (voiced), then `vsf_QuestMark(i, targetUnit, name, sight)` for ping, label and vision from the target unit, then the countdown; the expiry pings nothing elsewhere. Declare with `MapProject.side_quest(...)`: ground path from start and entries, no non-guard enemy structures in the hold radius (MIS-SIDE-01, `side_quests`).
- Rewards: announce beforehand; give units or resources visibly (`vsf_RewardUnits`, `vsf_RewardResources`), an upgrade only via `vsf_RewardUpgrade` (MIS-REWARD-01). Never let a unit suddenly gain abilities.
- Counter panels: top centre (MIS-COUNTER-02, `counter_placement`).

## Story delivery, outline, edges, resources (2026-12-09, owner feedback on The Molt)
- Start every mission with a story-delivery plan: intro cinematic (`MapProject.cinematic`: letterbox, 2+ camera shots, scripted action, voiced lines, skippable, same end state on skip), reactions during play as portrait transmissions (`MapProject.say`, never BW-style text or voice only), an outro before the victory (`MIS-SD-01..04`, check `story_delivery`, `docs/knowledge/sc2-story-delivery.md`).
- Read the previous chapter's brief before designing: its signature mechanics must not return (`SIGNATURE_MECHANICS`, `PREVIOUS_MISSION_BRIEF`, check `mechanic_variety`). A feedback rule says how to do something when it fits, never that it must appear.
- Decide per computer or scripted player: `AI_PLAN: P<n> :: expand | rebuild | static | static_waves :: reason` (`MIS-AI-03`, `docs/knowledge/sc2-campaign-ai.md`); per key enemy unit `KEY_TARGETS` - destroyable early with a consequence is preferred over scripted invulnerability (`MIS-INVULN-01`).
- Shape the playable outline organically (`MapProject.shape_outline`) and dress the outside (`MapProject.dress_edges`); no big doodad clumps on the wall (`GEN-EDGE-01..03`, `docs/knowledge/sc2-map-edges.md`).
- Mineral lines have their back against a cliff or chasm; geyser and town-hall footprints stay fully buildable (`GEN-BASE-03`, `GEN-RES-06`, `docs/knowledge/sc2-mineral-backing.md`).
- Never read a timer that may not exist: `vsf_TimerLeft` / `vsf_CountdownLeft` (`MIS-TIMER-02`, check `timer_guards`).
- Examples (`examples/good-vs-bad`) are learned from, never copied; The Molt's failures are bad cases there.

## Custom AI behaviour

When planning, building or fixing a custom AI, follow `docs/rules/ai.md` (`GEN-AI-01` to `GEN-AI-25`):
- Custom AI armies leave gathering and defense after a bounded time, attack when superior or at maximum supply, retreat only after comparing the whole army, retarget destroyed targets and log decisions (GEN-AI-26).

- Research weapon, armor and unit upgrades for the units the AI fields; check the current level, consider every owned research building and log outcomes (GEN-AI-27).
- Minerals come first: build gas only after enough workers mine minerals, and refill every gas building that still has gas. When reassigning a worker carrying resources, make it return the cargo to a nearby drop-off first, then queue the new gather order (GEN-AI-04).
- Every faction must be able to produce its worker, including workers shared by several factions.
- Above ideal mineral saturation (two workers per patch), the AI fills gas (three per building), then expands and transfers surplus workers once the new base finishes; pause or redirect worker production when all bases are saturated. Log per-base workers versus ideal and flag more than about 60 seconds above ideal (GEN-AI-24).
- AI expansions build the town hall at the intended base spot: same cliff level as the base's minerals and geysers, standard gap and balanced access to all of them; cache bases at initialization and log the choice (GEN-AI-25).
- AI timed-life combat spawns attack the nearest suitable enemy immediately, stay out of wave strength, rallies and defense, and attack again when idle; never put them into the normal army, where they wait at the rally point until they expire (`ai_timed_life_attack`, `GEN-AI-28`).
- Enable pushing between allied players in both directions with c_allianceIdPushable; idle allied units make way for passing allies unless they hold position, attack, gather or build (MIS-TEAM-02).
- Launch repeated waves by army strength, retarget and regroup, finish weakened enemies, and defend only against real threats.
- Send mobile detectors with attacks and respond to cloaked and burrowed enemies with detection.
- Log the AI every minute for the whole game, with build orders, every attack wave and the reasons for decisions.
- Run the map checks; `ai_unit_permissions`, `ai_logging` and `ai_defense_readiness` in `tools/checks/checks_ai.py` cover part of these rules. Confirm behaviour with a logged game before claiming it works.
