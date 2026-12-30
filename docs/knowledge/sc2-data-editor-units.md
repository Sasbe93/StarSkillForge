# SC2 data editor: how custom units really work (StarSkillForge)

Source: Blizzard GameData read locally (current multiplayer mods; Liberty campaign data, older copy), 60 Blizzard
campaign maps (Objects), and the in-game errors in The Molt (2026-12-09). Names and derived facts only. Proof level:
static analysis plus the owner's in-game screenshots; the fixed generator output is NOT yet tested in the editor.

## 1. Unit -> actor -> model
- A `CUnit` has no look by itself. A `CActorUnit` with `unitName="<unit>"` is created by its own events:
  the templates (`GenericUnitMinimal` and children, `default="1"`) carry `On Terms="UnitBirth.##unitName##" Send="Create"`,
  `UnitRevive.##unitName##`, `UnitConstruction.##unitName##.Start/Finish` (slots 0-5 on every stock unit actor;
  buildings add slots such as 74-82: flattening, Normal/Suppressed/EditorPlaced births, UnitDeath).
- Model, portrait, wireframe, icons, sounds and death art also come from template tokens (`Model value="##unitName##"`,
  `PortraitModel`, `UnitIcon`, `SoundArray ##unitName##_What`, `DeathArray`). Shadows: `GroundShadow`/`FlyerShadow`
  created on `ActorCreation` by the template.
- CModel templates build the file path from tokens too (`Unit`: `Assets\##Prefix####Race##\##id##\##id##.m3`).

## 2. Tokens are resolved on the entry that inherits from the template
- A child of a CONCRETE stock entry inherits the values already resolved for the parent. Blizzard proves it twice:
  `CActorUnit CarrierInterceptorDummy parent="Carrier"` re-points `On index 0-5` to its own unit, and
  `CUnit BattlecruiserHelios parent="Battlecruiser"` sets `Name="Unit/Name/BattlecruiserHelios"` explicitly.
  Only 4 of 24 concrete-parent unit actors exist in Blizzard data, and they re-declare these events.
- Concrete-parent CModels without a Model path are fine (e.g. `CModel ... parent="UltraliskPortrait"`): the path stays.

## 3. What caused the errors in The Molt
| In game | Root cause |
|---|---|
| `Scope[VSF_X, Unit] Unable to create unit actor. Creating fallback sphere unit.` (flagship, wards, chamber; Venn's white placeholder and empty portrait) | The custom actors were parented on the stock actors and kept `UnitBirth.SensorTower`, `UnitBirth.Queen`, ...: they never react to the custom unit's birth. |
| Giant 'Ultralisk Cavern' 850/850 and giant Queen in the player base | The same actors DID react to the stock UltraliskCavern (116.5, 26.5) and the stock Queens, so those got our scaled, tinted actor in addition to their own. |
| `More than one CActorUnit persisting in the same unit scope: CActorUnit[Queen] and CActorUnit[VSF_Venn]` | Same cause: two unit actors answer one unit's events (birth/revive). Inherited ReviveType=Queen adds to it. |
| Venn shown as 'Queen' | Inherited `Name=Unit/Name/Queen` (token resolved on Queen). |
| `Too many CAbilAttack/CAbilMove abilities for BattlecruiserHelios(Morph)` | Not our XML: the Liberty CAMPAIGN layer (added for the Hercules) stacked with Void Multi, whose Battlecruiser uses BattlecruiserAttack/BattlecruiserMove. Exact merge mechanism unverified (local campaign copy predates patch 4.7.1). See sc2-dependency-stacks.md. |
| Flagship model-less and invulnerable ('Can't target invulnerable units') | Fallback sphere as above, plus scripted invulnerability with no cue and no line. |
| `UI: Failed to locate specified Desc (PremiumIcon)` | Also in Kessel's Rest (no custom data). Only Blizzard lobby layouts name it; most likely the client. Unproven and NOT dismissed (seen again in Hollin Reach v2): needs the empty-map A/B test in the owner's client (docs/format/components.md). |

## 4. How to clone a unit properly (sc2forge.custom.custom_unit)
1. `CUnit id=VSF_X parent=<stock>`; set `Name`, `Description`, `LeaderAlias`, `HotkeyAlias`, `SelectAlias`, `SubgroupAlias`, `ReviveType` to VSF_X.
2. `CActorUnit id=VSF_X parent=<stock actor> unitName=VSF_X` and `On index=k Terms=...VSF_X...` for every own-unit slot
   (`data/unit_actor_events.json`, from tools/scan_unit_actors.py). Without overrides, portrait, wireframe, icons, sounds and death art stay the stock ones, because those values are inherited from the parent. Every custom model, imported or composed, must override them with its own button icon, 140x140 wireframe and group icon, portrait, unit responses and death sound (GEN-ASSET-01); weapon and armor info icons come from the race's matching upgrade type (GEN-UPGRADE-01).
3. Attachments: the unit actor sends `ActorCreation -> Create <attachment>` (Blizzard's main pattern, 332 cases);
   the attachment (`parent="ModelAddition"`, Host `_Selectable`) has `ActorOrphan -> Destroy`.
4. Abilities: remove by slot from the MERGED stock AbilArray; at most one CAbilAttack and one CAbilMove; remove stock
   morphs (BurrowQueenDown turns Venn into the stock QueenBurrowed) unless the morph target is cloned too. Never write a
   stock unit id into the map's data (morph/clone units such as BattlecruiserHelios inherit from it).

## 5. Scale: how Blizzard shows a big unique
- Blizzard campaign maps never scale placed combat units or buildings outside about +-15 % (only beacons, destructibles, props).
- Big uniques are their own named units, usually Heroic, with radii that grow with the model: Hyperion (model 1.5,
  Radius 2.5 vs Battlecruiser 1.25, Heroic), Brutalisk (2.0, Heroic), KerriganChar (1.9, Heroic), Odin (Radius 1.5 vs
  Thor 1.0, Heroic); a re-used building model gets a new footprint (CellBlock: Silo x3, Footprint6x6).
- Rule (GEN-CUSTOM-04): scale outside 0.85-1.15 needs a story/gameplay reason, a visible cue (its own name in a
  briefing or transmission line), Heroic for units, scaled Radius/SeparationRadius/MinimapRadius, a footprint for structures.

## 6. Start forces and placement (MIS-START-03, MIS-PLACE-02)
- Player pre-placed army supply, 32 Blizzard missions with any pre-placed army: median 17, p75 26, p90 34 (finales up to 73).
  FAIL above 26 without START_FORCES_WHY. The Molt delivered: 48 supply in 33 units.
- Regular groups (>= 4 units within 2.5, >= 50 % on evenly spaced lines, >= 75 % one facing): Blizzard max 3.8 % of
  army units per map and 8 per group (49 maps). FAIL above 5 % or a regular group above 8. The Molt: 70 %.
  Helper: `sc2forge.placement.place_group(m, type, n, x, y, player, facing=, spread=)`.

## 7. Invulnerable units (MIS-INVULN-01)
- A scripted invulnerable unit the player can reach needs a visible cue (shield/effect actor or attachment, or a name/
  tooltip change) and a transmission or objective line explaining it when the player can first reach it; otherwise
  keep it out of reach (declared in the manifest). Static check `invulnerable_cue` (coarse: map-wide cue and line).

## 8. Checks
`unit_actor_wiring` (GEN-CUSTOM-02), `ability_slots_unique` (GEN-CUSTOM-03), `scale_justified` (GEN-CUSTOM-04),
`dependency_stack` (GEN-DEPS-02), `start_forces` (MIS-START-03), `natural_grouping` (MIS-PLACE-02),
`invulnerable_cue` (MIS-INVULN-01); tools/checks/checks_units.py, mutations in tools/selftest_units.py. The delivered
The Molt FAILs all seven.


## State-change effects: onset, steady state, removal (shared-base Zerg mod playtest, 2026-12-15)
Every visual that marks a state change (a behaviour turning on or off: creep armour, a shield, a buff, a stance) needs three designed phases, not a switch:
- **Onset (0.5-1 s):** the change builds up where it comes from (for example goo seeping up from the feet), a short one-shot accent (splash or squelch, a stock effect model scaled down, fading in and destroying itself by timer), and the overlay fading in with a blend time (`SetTintColor r,g,b 0.8`, `SetOpacity 1 0.5`).
- **Steady state:** subtle and readable, no particle noise or flicker (a held tint or sheen, at most a slow pulse).
- **Removal (0.5-1 s):** the overlay blends back (same message with a blend time back to the unit's own value), and something is left behind or peels off (drops, a puddle on a stationary site `SOpAttachOriginStationary`) that fades and destroys itself.
- Wire it with actor events: `Behavior.<id>.On` / `Behavior.<id>.Off` (or birth/death), `TimerSet <s> <name>` + `TimerExpired; TimerName <name>`, tint/opacity/scale blends; attachments end with `ActorOrphan -> Destroy` and a timer `Destroy`. Stock models only unless an import is licensed; validate every model id.
- Check: `tools/checks/check_mod.py` GEN-MOD-10 fails a behaviour-driven look change without an Off event, without a 0.5-1 s blend back, or with an onset attachment that is never destroyed.
- Proof level: static. Whether `Behavior.<id>.On/Off` fire on validator enable/disable (not only on create/destroy) is unverified until seen in game.

## In-game unit tests and worker cargo

Every mod or map build ships an in-game unit test map under GEN-TEST-01; its assertions follow the current design decisions under GEN-TEST-02. Custom workers return their cargo when the player right-clicks a drop-off under GEN-WORKER-01 (docs/rules/general.md).

## Galaxy, catalog references, state changes and test timing

- Galaxy: put every local declaration at the top of its function block and forward-declare helpers used before their definition; compile the library and the embedded MapScript separately with strict plaxtony (EDITOR-08, GEN-MOD-07, GEN-GALAXY-02).
- Generated build scripts must preserve \n inside Galaxy string literals (GEN-GALAXY-01).
- Effect actors and buttons reference only stock ids verified against the multiplayer catalog stack, or their own prefixed entries (GEN-MOD-02, GEN-MOD-04, GEN-MOD-09).
- A behaviour Off event reverts with a 0.5 to 1.0 s blend even when the On event uses no tint (GEN-MOD-10).
- In-game tests compare numeric catalog values with StringToFixed and an epsilon; timed tests start harvesting at t=0 and check asynchronous side effects in a later phase (GEN-TEST-01).

## Sizes, friendly force attacks and the buff bar

- Restore all size-related fields together and compare them with the stock data; inherited values also count (GEN-SIZE-01).
- Keep stock-style weapon TargetFilters so the player can force-attack friendly units and structures (GEN-FORCE-01).
- Hide internal marker and timer behaviours; give every visible behaviour a name, tooltip and icon (GEN-BUFF-01).

## Supply displays and actor creation

- Clamp the displayed supply maximum to the supply limit; the provided supply itself can exceed that limit (GEN-SUPPLY-01).
- Cloning an actor can carry over creation events that name the parent unit or another ability. Check the effective Create events of every morph and build target, including inherited events, and test through the actual morph or build ability in game (GEN-MORPH-01).
- A building that morphs or upgrades into another building must keep its tech aliases: requirement nodes usually count TechAliasArray values, not the unit id. For example, Hatchery, Lair and Hive share Alias_Hatchery. Also keep the old building's research and training abilities on the new form (GEN-MORPH-02).

## Isolated mod unit test arena

- Build a separate isolated arena; a normal match with a few phase checks is not a unit test (GEN-TEST-04).
- Test every custom catalog entry and shared mechanic with measured results, and both states of conditional mechanics (GEN-TEST-05, GEN-TEST-06).
- Start independent checks at the same time in isolated lanes; separate checks that change player-wide state into staged batches or dedicated test players, and write the expected total runtime into the test plan (GEN-TEST-10).
- Show a compact, bounded list of check IDs, PASS/FAIL and short labels, with the summary in a separate non-overlapping panel. Keep full measured values in the bank or log and gate the built test map with `python3 tools/checks/checks_unittest_display.py <unit test map> --mod <mod>` (GEN-TEST-09).
- Gate the build with `python3 tools/checks/check_unittest_coverage.py <mod> --test <unit test map>`. If the embedded mod code was rewritten in the test map, pass the dedicated test script; identical copied mod code is ignored automatically (GEN-TEST-03).
- Read AI behaviour from the main map's normal game logs instead of shipping a separate opaque observer map (GEN-TEST-07).
- For mods, run `tools/checks/check_mod.py` and also run `unit_actor_wiring` on the unit test map that embeds the mod. Trace every custom burrowed form and FX attachment to a creation event that actually occurs (GEN-TEST-08).

## Burrow and morph return buttons

When a custom unit replaces a stock burrow or morph ability, rebind the inherited command card button by index on both forms. Find that index on the merged final command card by matching the stock ability's AbilCmd. Do not append another button on the same cell: the inherited button would still point to the removed ability. sc2forge.custom.Catalog.custom_unit detects these indices automatically and fails when it cannot find them. Do not later remove a rebound slot (GEN-MORPH-06).
