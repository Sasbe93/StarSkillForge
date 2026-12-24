# Implementation notes: custom units, abilities and models in StarSkillForge

**Status: partly implemented.** `sc2forge.custom` writes custom units, instant abilities, effects (set, enum area, damage, modify unit, apply behavior), buffs, buttons, hotkeys and editor-composed models (scale, tint, attachments); check `custom_content` (GEN-CUSTOM-01) covers links, strings, icons, hotkeys, energy, id collisions and attach site ops (see `docs/api.md`). Not implemented: imports, target abilities, weapons, upgrades, requirements, the other planned checks below. **Editor loading is still unverified**; do not report any of it as working in game.
Related skills: `skills/sc2-new-content/SKILL.md`, `skills/sc2-custom-models/SKILL.md`.
Proof level of all facts: Blizzard GameData and public guides; no editor or in-game test. **(unverified)** marks open points.

## 1. Current state of the library
- `docs/api.md`, last section "What the library does not do yet": custom unit data, imported models.
- The library writes `Base.SC2Data/GameData/SoundData.xml` (voice) and `Preload.xml` (`Actor SYSTEM_ActorConfig`, `Terrain`, owned `Unit`s).
- Dependencies (`components.DEPENDENCIES`): Liberty (Mod), Swarm (Mod), Void (Mod), Void Multi (Mod).
- `tools/lib/sc2forge/data/sc2_ids.json`: names-only ids of units (979), upgrades, abilities, doodads from those mods.
- Existing related checks: `object_ids` (GEN-IDS-01), `tech_ids` (MIS-TECH-01), `doodad_types` (GEN-DOOD-01), `ui_layout_refs` (GEN-UI-01).

## 2. Files the generator must write for custom content
| File | Content |
|---|---|
| `Base.SC2Data/GameData/UnitData.xml` | `CUnit` entries |
| `.../AbilData.xml` | `CAbilEffectTarget`, `CAbilEffectInstant`, `CAbilTrain`, `CAbilMorph`, `CAbilResearch`, `CAbilTransport` |
| `.../EffectData.xml` | `CEffectSet`, `CEffectDamage`, `CEffectApplyBehavior`, ... |
| `.../BehaviorData.xml` | `CBehaviorBuff`, `CBehaviorVeterancy` |
| `.../WeaponData.xml` | `CWeaponLegacy` |
| `.../ValidatorData.xml`, `RequirementData.xml` | validators, requirements |
| `.../UpgradeData.xml` | upgrades, `AffectedUnitArray`, `EffectArray Reference=` |
| `.../ActorData.xml` | `CActorUnit`, `CActorModel`, site operations |
| `.../ModelData.xml` | `CModel` (path to `.m3`, scale, portrait) |
| `.../ButtonData.xml` | `CButton` (icon) |
| `enUS.SC2Data/LocalizedData/GameStrings.txt` | `Unit/Name/<id>`, `Button/Name|Tooltip/<id>`, ... |
| imported assets | `Assets\Units\...m3`, `Assets\Textures\...dds` |
| `Preload.xml` | maybe custom actors/assets **(unverified)** |

Format details: XML declaration `<?xml version="1.0" encoding="utf-8"?>`, root `<Catalog>`, 4-space indent; entry attributes `id`, optional `parent`; arrays via `index`. Same-id entries merge as overrides across dependency layers. Component list needs `gada` GameData and `text` GameText (the library already writes these).
**(unverified)** Whether the SC2 Editor reads generator-written GameData XML for new catalog entries, and whether Blizzard's own file-per-type layout (`UnitData.xml` etc.) is required or any file name inside `GameData/` works. Blizzard's campaign map `traynor01` ships only `UnitData`, `TerrainData`, `WaterData` and no `GameData.xml`.

## 3. Proposed Python API (MapProject)
```python
m.custom_unit(id, parent, *, name, tooltip, stats={...}, abilities=[...], weapons=[...],
              command_card=[(face, type, abilcmd, row, col)], actor=None, model=None, portrait=None,
              button_icon=None, role=..., chapter=..., showcase=...)
m.custom_ability(id, kind='target'|'instant', *, name, tooltip, effect=..., energy=0, cooldown=0,
                 range=0, target_filters=..., button_icon=..., hotkey=..., requirement=...)
m.custom_weapon(id, *, damage, range, period, target_filters, display_effect=None)
m.custom_behavior(id, *, alignment='Positive'|'Negative', duration, modification={...}, info_icon=None)
m.custom_effect(id, kind='damage'|'apply_behavior'|'set', ...)
m.custom_requirement(id, ...) / m.custom_upgrade(id, affected_units=[...], effects=[(reference, value)])
m.custom_button(id, icon, name, tooltip, hotkey)
m.strings({key: text})                         # GameStrings entries, merged
m.composed_model(id, base_model, *, attachments=[Attach(...)], scale=1.0, tint=None, swap=None,
                 death_model=None, portrait=None, particles=[...])
Attach(model, site='Center'|'Origin'|'Head'|'Weapon'|'Overhead'|'HardPoint', offset=(0,0,0),
       rotation=None, scale=1.0)
m.import_asset(local_path, archive_path, *, author, licence, source_url)
m.dependency('bnet:Liberty (Campaign)/0.0/999,file:Campaigns/Liberty.SC2Campaign')
m.unlock(kind, id, when, announcement)         # records an announced unlock; used by silent_unlock check
```
Design: each helper collects catalog entries; `build()` serialises them into the right `*Data.xml`, merges strings, adds imports to the archive and listfile, and records provenance. Ids get the prefix `VSF_` unless a reason says otherwise. Helpers validate ids against `sc2_ids.json` and the own map data at call time (fail fast).

## 4. Hercules dependency finding
- Hercules cargo: `HerculesTransport` has `TotalCargoSpace=30`, `MaxCargoSize=8`; Medivac/Overlord/Warp Prism have 8. A Hercules carries a big drop only when the mission design wants one (how-to, not a must-include).
- `Hercules` is defined only in `Campaigns/Liberty.SC2Campaign` and `Mods/AlliedCommanders.SC2Mod` (checked in the Talv/sc2-data-trigger tree). It is NOT in the Liberty/Swarm/Void mods listed in `components.DEPENDENCIES`; `sc2_ids.json` contains only `HerculesACGluescreenDummy`.
- Consequence: to use `Hercules` (and `HerculesTransport`), the map must add `bnet:Liberty (Campaign)/0.0/999,file:Campaigns/Liberty.SC2Campaign` to DocumentInfo dependencies (Blizzard's `traynor01` lists Liberty (Mod), Liberty (Campaign), Liberty Story (Campaign)). **(unverified)** side effects of the campaign dependency on other data; editor acceptance.
- Needed: a `m.dependency(...)` API, a dependency list in the DocumentInfo writer, and the `dependency_ids` check.

## 5. Planned checks (static)
| Check | Tests |
|---|---|
| `custom_unit_chain` | custom `CUnit` has `CActorUnit` with matching `unitName`, a `CModel`, portrait |
| `custom_unit_strings` | name/tooltip strings present and non-empty |
| `custom_button_icon` | button exists, icon path in stock list or imports |
| `hotkey_unique` | no duplicate hotkeys on one card; visible buttons have hotkeys |
| `catalog_refs` | every link (abilities, weapons, effects, behaviors, requirements, models, faces) resolves |
| `id_collision` | new id equals stock id without intended-override note |
| `tooltip_refs` | `<d ref=...>` resolves; typed numbers match data |
| `upgrade_coverage` | custom unit in `AffectedUnitArray`/`EffectArray` of relevant upgrades (WARN if deliberate) |
| `requirements_reachable` | requirements reachable in this mission/chapter |
| `energy_pool` | energy-cost ability on a unit without energy |
| `silent_unlock` | granting natives (`TechTreeAbilityAllow`, `TechTreeUnitAllow`, `TechTreeUpgradeAllow`, `TechTreeUpgradeAddLevel`, `TechTreeBehaviorAllow`, `UnitAbilityEnable`, `UnitAbilityShow`, `UnitBehaviorAdd`, `CatalogFieldValueSet`) without announcement in the same chain |
| `tech_chapter` | custom content outside the declared chapter tech list without reason |
| `showcase`, `novelty` | design-note lines present |
| `xml_wellformed` | GameData XML parses, elements/attributes seen in Blizzard data |
| `dependency_ids` | referenced stock id exists in the map's listed dependencies |
| `model_refs` | `CModel` path is stock or an imported file in the archive |
| `actor_model_link` | actor `Model` link resolves to a `CModel` |
| `empty_bounds_models` | blocked/effect-only models used as doodad or unit model |
| `attach_site_ops` | attachment actor has a valid site operation |
| `death_art` | normal death model/effect or `DEATH_FALLBACK` |
| `portrait_form` | portrait matches world model form |
| `import_formats`, `import_paths`, `import_budget` | allowed extensions, matching paths, size budget (20 MB map) |
| `asset_license` | `ASSET` line with licence/author/source for each import |

Each check needs fixtures (known-good and known-bad) and registration in `data/rules.json` with rule id and proof level "static". Never weaken a check to make a map pass.

## 6. Runtime test idea (for the owner to run)
A test map that calls `CatalogEntryIsValid` (natives.galaxy) for each custom id and writes PASS/FAIL to a log. **(unverified)** whether the catalog constants (`c_gameCatalog...`) are exposed as needed.

## 7. Open uncertainties (unverified)
1. Editor loading of generator-written GameData XML with new catalog entries.
2. Hotkey strings: format seen in Blizzard mod data: `enUS.SC2Data/LocalizedData/GameHotkeys.txt`, lines `Button/Hotkey/<id>=<key>` (resolved; the library writes it).
3. Whether `Preload.xml` / `PreloadAssetDB` need entries for custom actors and imports.
4. Empty-bounds heuristic (effect-only models under `Assets\Effects\`).
5. Exact syntax for linking an attached actor to a unit actor (`UnitBirth` event) and the attachment point availability per base model.
6. `.m3`/`.dds` validity rules and tool status (`m3studio` is work-in-progress, Blender 4.5 LTS).
7. Hercules campaign dependency side effects.
8. Local-play size limits on imports (Battle.net limits: 20 MB map, 100 MB mod).

## 8. Sources
- https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/059_Units/
- https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/060_Actors/
- https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/067_Site_Operations_Rundown/
- https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/075_Buttons/
- https://s2editor-guides.readthedocs.io/New_Tutorials/01_Introduction/014_The_Importer/
- https://s2editor-guides.readthedocs.io/New_Tutorials/01_Introduction/016_Publishing/
- https://sc2mapster.wiki.gg/wiki/Data/Actors/Model
- https://sc2mapster.wiki.gg/wiki/File_Formats
- https://mapster.talv.space/star-tools/Material_SC2Standard.html
- https://github.com/Talv/sc2-data-trigger
- https://github.com/SC2Mapster/SC2GameData
- https://github.com/Solstice245/m3studio
- Blizzard Custom Game Acceptable Use Policy (archived): https://web.archive.org/web/20191009004733/www.blizzard.com/en-us/legal/2749df07-2b53-4990-b75e-a7cb3610318b/custom-game-acceptable-use-policy
