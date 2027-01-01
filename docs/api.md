# StarSkillForge API

All maps are built with `tools/lib/sc2forge`. A build script defines `make()` returning a project; build it with
`python3 tools/build.py output/<name>/build_<name>.py output/<name>/<name>.SC2Map` (records the build in the
provenance file). Coordinates are in cells; (0, 0) is the bottom-left corner.

## Missions: `sc2forge.mission.MapProject`
```python
from sc2forge.mission import MapProject
m = MapProject(title, width, height, tileset='VolcanoIsle', kind='mission', seed=None, playable_margin=8)
```
`width`, `height`: multiples of 8 (64, 96, 128, 160, 192 ...). `tileset`: a key of `tools/lib/sc2forge/data/tilesets.json`
(MarSara, Char, Agria, Shakuras, Redstone, Aiur, Avernus, Meinhoff, Tarsonis, Korhal, Haven, Typhon, Xil, Ulnar,
Monlyth); it sets textures, cliff set and lighting. `m.playable` = (left, bottom, right, top).

| Call | Effect |
|---|---|
| `m.player(id, race, name, start=(x, y), team=1, color=1)` | human slot; race `Terr`, `Zerg`, `Prot` |
| `m.computer(id, race, name, start=(x, y), team=2, color=2)` | computer slot; melee AI starts after the difficulty choice |
| `m.base((x.5, y.5), facing, owner=None, hall=None, workers=0, rich=False, minerals=8)` | measured standard resource arc on the side `facing` (`NW`, `NE`, `SW`, `SE`); with `owner` also the town hall and workers between hall and minerals |
| `m.unit(type, x, y, player=None, facing=270, force=False)` | any unit; `player=None` = neutral (no Player attribute) |
| `m.doodad(type, x, y, scale=1, rotation=None, variation=None)` | one doodad (type = a CActorDoodad id fitting the tileset); z is set from the terrain |
| `m.decorate(types, count, where='edges'|'low'|'open', min_dist=3, keep_clear=13)` | scatter varied doodads along cliff rims, on unpathable low ground or on open ground, keeping bases and ramps clear |
| `m.region(name, x0, y0, x1, y1)` | rectangle region (returns its id) |
| `m.say(line_id, speaker_unit, speaker_name, text, voice_name='am_michael')` | registers a voiced line (local TTS at build time) and returns the Galaxy call that plays it as a transmission with portrait and subtitle, waiting until it ends |
| `m.mission_code(galaxy)` | mission logic; must define `void vsf_MissionStart ()` (runs after the difficulty choice). Stored in the Triggers file |
| `m.difficulty` | `{'ai': {'easy': 3, 'normal': 5, 'hard': 6, 'brutal': 7}, 'scale': {'easy': 70, ...}}` - melee AI level and wave scale per difficulty |
| `m.pick_timeout` | seconds before the dialog picks Normal (default 20) |
| `m.description` | map description in the map browser |
| `m.build(path)` | writes the `.SC2Map` and a `_components` folder next to it |

### Terrain: `m.terrain` (`sc2forge.terrain.Terrain`)
| Call | Effect |
|---|---|
| `t.level(shape, level)` | cliff level inside a shape: 0 unpathable low ground, 1-3 walkable |
| `t.ramp(x, y, direction, width=4.24)` | diagonal ramp (width = rampList w; measured walkable width: 1.414 -> 4.0 = Blizzard main ramp, 2.83 -> 6.0, 4.24 -> 6.32, 5.66 -> 8.0; use 1.414 for main ramps, 2.83 for natural chokes; checked by `ramp_widths`) centred on a rim; `direction` 4..7 = uphill towards (-,-) (+,-) (-,+) (+,+). Raises an error if it does not join a lower and a higher walkable level |
| `t.paint(shape, layer, strength=1, soft=2)` | texture layer 1..7 (0 is the base) |
| `t.noise_paint(layer, scale=12, threshold=0.55)` | organic texture patches over the map |
| `t.roughen(amp=0.35, scale=6)` | gentle height variation without changing cliff levels |
| `t.blob(cx, cy, r, rough=0.15)` | an irregular round shape for `level`/`paint` |
Shapes: `('rect', x0, y0, x1, y1)`, `('circle', cx, cy, r)`, `t.blob(...)`, `('poly', [(x, y), ...])`.

- `t.paint_mask(mask, layer, strength=1.0, soft=2.0)`: paint a texture layer on a vertex-grid bool mask of shape (H+1, W+1), e.g. `t.vertex_levels() == 1`.
- Tilesets: only entries in `tilesets.json` with `verified_by` (texture set, textures, cliffs and lighting found on Blizzard maps by `tools/scan_terrain_ids.py`) may be used; entries marked `unverified` make check `terrain_ids_verified` (GEN-TER-09) FAIL. Verified: ShakurasTemple, Slayn, TheVoid, Elsecaro, Zerus, Endion, PurificationDesert, VolcanoIsle, MarSaraEx1/Ex2, KorhalCityEx2, TarsonisCity, TarsonisEx1, MeinhoffEx3, CastanarEx2 and more (see the file).
- `m.base(..., minerals=8, geysers=2, rich_gas=0)`: `geysers` 1 or 2; the first `rich_gas` geysers are `RichVespeneGeyser`.

### Galaxy helpers available in `mission_code`
`vsf_difficulty` (1 Easy .. 4 Brutal), `vsf_Scale(n)` (n scaled by difficulty), `vsf_Wave(player, unitType, count,
fromPoint, targetPoint)` (spawned from a visible source you place; attacks into the target and re-issues orders),
`vsf_Say(...)` (use `m.say`), `vsf_WorkersGather(player)`, `vsf_StartAI()`. Blizzard natives are available
(`ObjectiveCreate`, `GameOver`, `UnitGroup`, ...); the `galaxy_script` check verifies every call.

## Ladder maps: `sc2forge.ladder.LadderProject`
```python
from sc2forge.ladder import LadderProject
m = LadderProject(title, width, height, tileset='VolcanoIsle', symmetry='rotational')   # or 'mirror-x'
```
Every `sym_*` call places the original and its symmetric copy: `sym_level(shape, level)`, `sym_paint(...)`,
`sym_ramp(x, y, direction)`, `sym_start(hall, facing)` (start location + main resources, one player slot each),
`sym_base(hall, facing, rich=False)`, `sym_unit(type, x, y)` (towers `XelNagaTower`, rocks such as
`DestructibleRockEx16x6`), `sym_doodads(types, count, where, min_dist)`. Melee initialization is Blizzard's standard
melee trigger. Targets: `docs/ladder-map-design.md`.


- `m.sym_doodad(type, x, y, scale, rotation)`: one doodad and its symmetric copy (rotation mirrored).
- `m.sym_outline(shape, level=0)`: shapes the playable outline (LAD-OUTLINE-01); every cliff corner outside the shape and its symmetric copy becomes void. Pool maps leave 67-90 % of the playable rectangle walkable.
- `decorate` / `sym_doodads` keep a ladder main's build space (deeper than 3 cells) free of everything but flat doodads (LAD-MAIN-01); hand-placed doodads are checked by `main_restraint`.
- `sc2forge.lanes`: `central_routes(walk, s1, s2)` (route widths, LAD-ROUTE-01), `main_mask`, `main_solid_doodads`, `outline`; the checks and the measurement in `docs/ladder-map-design.md` use the same code. Keep the widest central route at 10-14 cells; 8 is the floor.
- `m.sym_zone(kind, x, y)`: `InhibitorZoneSmall/Medium` or `AccelerationZoneSmall/Medium/Large` (ids from Blizzard maps), checked by `special_objects_clear` (GEN-RES-05).
- `m.sym_sight_blocker(x, y, dress=None, scale, rotation)`: `PathingandSightBlocker2x2Doodad` (blocks ground pathing and sight, as on Kairos Junction) with an optional dressing doodad; also checked by `special_objects_clear`.

## Loading screens (`GEN-LOADING-01`)
`MapProject.build()` and `LadderProject.build()` automatically embed a loading screen in every map, including test maps.
The image is generated from the final terrain and objects. Default output is a 1920x1080 DDS DXT1 image (about 1 MB)
at `Assets\Textures\StarSkillForge\loading_screen.dds`, with MapInfo custom loading type and aspect-preserving scaling.

```python
# Mission, campaign or mod map: omit image to compose an image from this map.
m.set_loading_screen(title='My Map', tip='Build an expansion early.')

# Or supply a composed or generated image that may be redistributed with the map.
m.set_loading_screen('output/MyMap/loading.png', title='My Map', tip='Build an expansion early.',
                     body='Secure the northern ridge.', restart_tip='Fortify the ramps before advancing.')

# Ladder or melee map: by default the image comes from this map itself.
m.set_loading_screen(title='My Ladder Map', tip='Scout early and take your natural expansion.')

# Explicit exception, for example a melee map that belongs to a mod.
m.set_loading_screen('output/MyMap/loading.png', title='My Mod Map',
                     override={'source': 'custom', 'reason': 'This melee map is part of a mod and uses the mod artwork.'})
```

| Call | Effect |
|---|---|
| `m.set_loading_screen(image=None, title=None, tip=None, body=None, restart_tip=None, size=(1920, 1080), fit='contain', override=None)` | Configures the loading screen written by `build()` and returns the project. Calling it again replaces the previous configuration. |
| `sc2forge.loading_screen.apply(files, image=None, kind=None, title=None, tip=None, body=None, restart_tip=None, size=(1920, 1080), fit='contain', override=None)` | Adds or replaces the loading screen in an archive file dictionary, in place; returns the embedded image path. `files` maps backslash-separated archive paths to bytes. |

- Ladder, melee and ranked maps use their own top-down view, north up, showing the playable area, starting locations, minerals and Vespene gas. Passing a custom `image` for one of these maps without an override raises `ValueError`.
- `override={'source': 'custom', 'reason': '...'}` or `override={'source': 'composed', 'reason': '...'}` declares a different image for a map of any kind, for example a melee map that belongs to a mod. The reason must be non-empty English text. `'custom'` requires `image`; `'composed'` takes no image and creates the same composition as a mod map. Both helpers record it under `loading_screen.override` in `StarSkillForge\manifest.json`, together with the image path and SHA-256. An override cannot be recorded without a forge manifest, so `apply` raises `ValueError` in that case. To return to the default, call the helper again without `override`. The check still requires a valid image, title and tip, and the image must match the recorded override. A ladder map without an override must still show its own minimap.
- Missions, campaign maps and maps that use a mod get a composed image from the map by default, or a custom composed or generated image. `image` is a PNG/JPEG/TGA/DDS path, bytes or a PIL image (Pillow must be able to read it), at least 512x256.
- `fit='contain'` (default) shows the whole custom image and fills unused areas with a dark background. `fit='cover'` fills the canvas and crops the edges. Neither stretches the image. Custom images are not overlaid with text; the game displays the title and tip from the strings.
- `size` defaults to (1920, 1080). Width must be 512 to 4096 and height 256 to 4096; both must be multiples of 4.
- Text is written to the English `GameStrings.txt` (`enUS.SC2Data\LocalizedData\GameStrings.txt`) as `LoadingScreen/Title`, `LoadingScreen/Tip`, and optionally `LoadingScreen/TextBody` (`body`) and `LoadingScreen/TipRestart` (`restart_tip`). Write English text without story spoilers. The title is one line of at most 60 characters; each other field has at most 300 characters and 5 lines. These are forge limits, not measured engine limits.
- Omitted text keeps existing loading-screen text. Otherwise the title comes from the map name and the tip is a default for the map kind. Pass an empty string to remove an optional body or restart tip.
- For `apply`, `kind` is `'mission'`, `'mod'`, `'ladder'`, `'melee'` or `'ranked'`; it defaults to the forge manifest kind, or `'mission'` if there is none. Changing `kind` does not bypass the check: a ladder map is still checked as a ladder map unless it declares an `override`.

```python
import os
from sc2forge import loading_screen, mpq, reader

source = 'output/MyMap/MyMap.SC2Map'
target = 'output/MyMap/MyMap_WithLoadingScreen.SC2Map'
# Never overwrite the input archive or any other existing file.
if os.path.lexists(target):
    raise FileExistsError('choose a new output file: ' + target)
files = dict(reader.read_map(source).files)
# Finish all terrain, object and GameStrings edits first.
# apply removes the MPQ bookkeeping files (listfile) and (attributes); mpq.write generates them again.
loading_screen.apply(files, title='My Map', tip='Build an expansion early.')
mpq.write(target, files)
```

`apply` removes stale root-level `(listfile)` and `(attributes)` entries from `files`. StormLib generates both again when writing; the pure-Python writer generates a new `(listfile)` and omits `(attributes)`. Other files are kept. Omit `kind` to use the kind recorded in the forge manifest.

A standalone mod archive has no MapInfo and raises `ValueError` in `apply`; add the loading screen to each map that uses the mod.
If the archive has no forge manifest, `apply` cannot record which image it wrote, and calling it again on the processed dictionary raises an error. Keep the original dictionary and start each run from a copy, or remove only the previously generated loading image after confirming its path.
The blocking check `loading_screen` fails when the image is missing, unreadable, blank or in the wrong format, when the aspect ratio is not kept, when required text is missing or too long, or when a ladder image does not match the current map.
This check is static; view the decoded image and verify the loading screen in game.

## Reading, measuring, rendering
`sc2forge.reader.read_map(path)` (archive or component folder: `files`, `mapinfo()`, `objects()`, `heightmap()`,
`ramps()`), `python3 tools/sc2/measure_maps.py MAPS --json out.json --render DIR`,
`sc2forge.render.render_map(map, png)` (top-down preview).

## What the library does not do yet
Water, campaign AI scripts (`AIStart` with campaign waves), cinematics and cameras, imported models and textures. Add such features to the library with a check and fixtures (AGENTS.md, "Feedback") instead of hand-writing
archive files.

- `m.symmetrize()` (ladder): copies player 1's half of the cliff levels and fine heights exactly onto the other half; `build()` calls it. Call it before measuring a project in memory.
- `sc2forge.pathing`: `walk_grid`, `ramp_clusters`, `islands` (shared by checks `ramp_widths` and `unreachable_ground`). Mineral walls: `m.unit('MineralField450', x, y, resources=10)` (Thunderbird/World of Sleepers style, 2x1 footprint, x integer, y .5).

## Players, tech, unit setup, delivery notes (MOD-25)
- `m.scripted(pid, race, name, team=2, color=2)`: enemy player without AI (relay owners, static guards, scripted drops). MapInfo control is neutral, so `MeleeInitAI` runs the melee AI only for `m.computer` players; `vsf_SetupTeams` sets every pair allied (same team, shared vision) or hostile at map init. Check `teams` (MIS-TEAM-01).
- `m.tech(player, deny_units=[...], deny_upgrades=[...], add_levels={id: n})`: tech restrictions and start upgrades (`vsf_TechInit`). Ids must exist in `data/sc2_ids.json`; check `tech_ids` (MIS-TECH-01).
- `m.unit(..., life=1500, invulnerable=True)`: life or invulnerability set at map init through `UnitFromId(id)`; the returned id is the placed object id.
- `m.speaker(name, portrait_unit, voice, gender, race=, faction='-', importance=, intro=)`: declares a dialogue speaker (MIS-VOICE-04/06). The portrait unit's gender, race and faction must match the character (refused at build time); `importance` is `major|recurring|minor`, `intro` the introduction beat (`dialogue:<line id>|visual:<beat>|objective:<beat>|briefing:<beat>|previous:<where introduced>|none` for a minor extra). The same fields go into the brief `SPEAKERS:` registry line; check `speaker_registry` compares registry, declarations and every `say()` line. A deliberate mismatch needs `portrait_exception='<story reason>'` plus a `SPEAKER_PORTRAIT_OK:` brief line.
- `m.say(id, portrait_unit, speaker, text, voice, delivery='emotion: ..., pace: ...')`: `*stress*` and `(0.3)` pauses in `text` are delivery markup; subtitles and TTS get clean words; `StarSkillForge/Dialogue_Script.md` lists every line with portrait and delivery. Check `voice_delivery` (MIS-VOICE-03).
- Every placed unit/doodad type must exist in the dependency catalogs (`data/sc2_ids.json`, rebuilt by `tools/scan_catalog_ids.py`); check `object_ids` (GEN-IDS-01).

## Mission helpers (runtime, MOD-25 batch 3)

Python side (`MapProject`):
- `counter(key, title, total)` returns `{'show', 'set'(expr), 'hide', 'index'}` galaxy snippets for a live on-screen counter ("Relays silenced: 1/3"). Check `live_counters` (MIS-COUNTER-01): declared counters must be shown and updated; objectives are never renamed for progress.
- `countdown(key, title)` returns `{'start'(seconds_expr), 'stop', 'handler'}`. The mission code must define `bool vsf_Expire_<key> (bool testConds, bool runActions)` that does what the countdown announced. Check `timer_expiry` (MIS-TIMER-01): no bare `TimerWindowCreate`, every countdown started with its handler, the handler acts.
- `area_buff(key, source, radius, behavior, target_player, interval=1.0)` returns `{'start', 'stop', 'index'}`: while the source unit (object id or galaxy expression) lives, every `interval` s (multiple of 0.25) the buff goes on target_player's non-structure units within `radius` (0-30). Runtime `vsf_AreaBuffStart(i, unit, radius, behavior, player, interval)` / `vsf_AreaBuffStop(i)`, one 0.25 s loop, at most 9. The buff must be a map-defined `custom_behavior` with name, tooltip and `duration` in (interval, interval + 3]. Check `area_buffs` (MIS-AREA-BUFF-01). Unverified in game: whether re-adding a buff refreshes its duration (stock buffs with max stack 1 do).
- `revive(key, unit_id, seconds, x, y, title, line, energy=None)` returns `{'watch', 'unit', 'index'}`: call `watch` once at mission start; on death the `line` (a `say()` snippet) plays, then a visible countdown `title` (one countdown slot) runs for `seconds` (galaxy fixed expression); at 0:00 `vsf_ReviveNow` creates the unit again at (x, y) with `energy` (None = default), pings it and hides the timer. `unit` (`vsf_ReviveUnit(i)`) is the current unit after any revive; at most 5. Check `revive_timers` (MIS-REVIVE-01).
- `tint(unit, (r, g, b))` returns `vsf_Tint(unit, r, g, b);`: `SetTintColor` to every actor of the unit (model and attachments), e.g. stages of a structure's shell; channels 0-255. Check `actor_messages` (GEN-ACTOR-01; the look is verified in the editor).
- Hercules capacity (verified 2026-12-09 in the Liberty campaign AbilData): 30 slots, units up to cargo size 8 (Thor, Ultralisk), at most 30 units; `drop_loads` FAILs a cargo unit without a known size in `data/cargo.json`.

Galaxy runtime (`galaxy_runtime.galaxy`, callable from mission code):
- `vsf_CounterShow(i, title, total)`, `vsf_CounterSet(i, value)`, `vsf_CounterHide(i)`.
- `vsf_CountdownStart(i, title, seconds, "handler")`, `vsf_CountdownStop(i)`, `vsf_CountdownLeft(i)`.
- `vsf_Ping(point, duration)` minimap/world ping (model `PingSimple`); `vsf_Label(point, text)` floating text over a world object.
- `vsf_Creep(point, radius)` instant creep (`CreepModify`).
- `vsf_Push(group, target)` attack-move now and keep re-ordering idle units to the nearest structure of `vsf_pushVictim` (default player 1) every 8 s.
- `vsf_Drop(player, ship, pad, land, target, t1, n1, t2, n2, t3, n3, t4, n4)` visible drop: the dropship flies pad to landing point; the cargo (counts scaled by `vsf_Scale`) appears at the landing point when it arrives and is pushed; the ship flies back and is removed. A ship shot down before landing loses its cargo (returns false). Proof level: compiles against the natives; behaviour unproven in game.
- `vsf_ArmyAttack(player, point)` every idle non-worker, non-structure unit of an AI player attack-moves to the point (relay reaction). The melee AI may take its units back later.
- `vsf_NoStructures(player)` Blizzard base-mission defeat test.

Check `script_points` (GEN-BOUNDS-03): every `Point(x, y)` literal in the script lies at least 1 cell inside the playable bounds.

## Custom content (`sc2forge.custom`, check `custom_content`, GEN-CUSTOM-01)
Writes `Base.SC2Data/GameData/{Unit,Abil,Effect,Behavior,Button,Actor,Model}Data.xml`, `Unit/Name`, `Abil/Name`,
`Button/Name|Tooltip`, `Behavior/Name|Tooltip` into GameStrings and `Button/Hotkey/<id>` into
`enUS.SC2Data/LocalizedData/GameHotkeys.txt`. Custom ids start with `VSF_`. Field names follow Blizzard GameData;
**editor loading is unverified** until the owner opens a map (`docs/custom-content-notes.md`).
```python
from sc2forge.custom import Attach
m.composed_model('VSF_WardModel', 'SensorTower', scale=1.5, tint=(80, 220, 210),
                 attachments=[Attach('XelNagaHalo', site='Overhead', scale=0.6, tint=None)], reason='...')
m.custom_behavior('VSF_Slow', 'Name', 'Tooltip', duration=4, icon='Assets\Textures\btn-....dds', alignment='Negative', move_speed=0.6, attack_speed=0.85)
m.custom_effect('VSF_Hit', 'damage', amount=40)                       # kinds: damage, modify_unit (life=, impact='Caster'|'Target'),
m.custom_effect('VSF_Area', 'enum_area', radius=6, effect='VSF_Hit', filters='Ground;Player,Ally,Neutral,Missile,Dead')
m.custom_effect('VSF_Cast', 'set', effects=['VSF_Area', ...])          #        apply_behavior (behavior=), set, enum_area
m.custom_ability('VSF_Surge', 'Name', 'Tooltip', 'VSF_Cast', icon='Assets\Textures\btn-....dds', hotkey='E', energy=50, cooldown=20, life_cost=0, novel='...')
m.custom_unit('VSF_Hero', 'Queen', 'Venn', model='VSF_HeroModel', fields={'LifeMax': 450, 'LifeStart': 450}, heroic=True,
              abilities=['VSF_Surge'], remove_abilities=['BurrowQueenDown'], remove_buttons=[8],
              buttons=[('VSF_Surge', 'VSF_Surge,Execute', 2, 3)], role='hero caster', showcase='...')
m.unit('VSF_Hero', x, y, player)                                        # custom unit types are accepted by object_ids
m.imported_model('VSF_SpireModel', 'Assets\\Models\\Spire.m3', data=m3_bytes)  # imported model shipped in the archive
m.asset('Assets\\Textures\\btn-spire.dds', dds_bytes)                  # imported icon/texture shipped likewise
```
- `custom_unit` writes the `CUnit` (parented on the stock unit), one `CActorUnit` (parented on the stock unit's actor,
  `unitName` = the new id, model and tint from the composed model) and one `CActorModel` per attachment (parent
  `ModelAddition`, `HostSiteOps`, created on `UnitBirth.<id>`, destroyed on `UnitDeath.<id>`).
- `remove_abilities` takes stock ability ids (e.g. `'Hyperjump'`); the library looks up the slot in the merged stock
  `AbilArray` (`data/abil_arrays.json`, names only, rebuilt by `tools/scan_abil_arrays.py <sdt folder>` with the map's
  dependency order) and writes `<AbilArray index="n" removed="1"/>`; check `custom_content` FAILs a removed slot that the
  parent lacks or that holds another ability than the one named. `remove_buttons` still takes `CardLayouts[0]`
  LayoutButtons indices (e.g. Queen burrow button 8).
- `custom_behavior(..., move_speed=, attack_speed=)` write `Modification MoveSpeedMultiplier` / `AttackSpeedMultiplier`
  (below 1 is slower; Blizzard's Stimpack uses 1.5 for both).
- Stock ids are checked against the names-only list `tools/lib/sc2forge/data/sc2_catalog_refs.json` (models, actors, buttons,
  effects, behaviors, weapons, abilities, units, btn icons, units with energy), rebuilt by `tools/scan_catalog_refs.py <mods folder>`.
- The manifest lists every custom unit, ability and model (`custom`) and shipped imported assets (`assets`) for the design-note review. Every custom unit/structure needs an in-game help-catalog entry (`TechTreeUnitHelp`) and a tutorial/hint pointer (MIS-CUSTOM-07, check `custom_content`).
