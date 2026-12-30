# Rules

Every rule has an id in bold (`**GEN-RES-01**`). `data/rules.json` maps every id to the check that enforces it or
marks it `manual` with a reason; `tools/checks/check_rules_traceability.py` fails when a rule is unmapped or a check
is not linked to a rule.

| File | Scope |
|---|---|
| `general.md` | Every SC2 map: editor openability, resources, terrain, delivery |
| `missions.md` | Campaign missions: difficulty, AI, voice, pacing, story, objectives |
| `ai.md` | Custom scripted AI: economy, permissions, attacks, timed-life spawns, defense, detection and logging |
| `ladder-maps.md` | Ladder / melee maps: layout, bases, distances, symmetry |
| `memory_import/` | Placeholder for rules exported from the maintainer's agent memory. Files dropped here are merged into the three files above with new ids; nothing in `memory_import/` counts as a rule until merged. |

Rule names describe what they check. Internal ticket numbers never appear in rule ids or text.
