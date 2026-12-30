---
name: sc2-new-content
description: Use when designing or building NEW StarCraft II units, buildings, heroes, abilities, weapons, behaviors, upgrades or requirements for StarSkillForge missions - role fit, data chain (unit, actor, model, button, strings), readable tooltips, icons, hotkeys, balance vs campaign position, tech availability per chapter, and no silent ability or upgrade gains.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# StarCraft II: new units, buildings, heroes and abilities (StarSkillForge)

Visuals and models: see `sc2-custom-models`. Map and mission design: see `sc2-campaign-maps`. Technical file work: see `sc2-editor`.
The repository (StarSkillForge `AGENTS.md`, `docs/rules/*.md`, `docs/api.md`) is the source of truth; this skill adds the content rules.

Proof level: every statement about engine behaviour here is from Blizzard GameData (Liberty/Swarm campaign and mod data read locally) or public editor guides. It is NOT tested in the SC2 Editor or in game. Items marked **(unverified)** were not confirmed.

## 0. Verify ids against Blizzard data, never from memory
- Check every id, actor message and field name against the dependency catalogs. The library has names-only lists in `tools/lib/sc2forge/data/sc2_ids.json` (units, upgrades, abilities, doodads) and `tools/lib/sc2forge/data/blizzard_doodads.json`. Local Blizzard GameData copies stay in git-ignored `external/` and are never committed.
- Third-party AI-written skill files (e.g. ShadowDragonSC2/Base.SC2Data) contain errors (example: `CUnitHero` for campaign heroes). Use them only as pointers, then check Blizzard data.
- A check's allow-list must come from Blizzard data, not from the generator.

## 1. Where custom data lives in a map
- Map data: `Base.SC2Data/GameData/<Type>Data.xml`, root `<Catalog>`, one element per entry: `UnitData.xml`, `AbilData.xml`, `EffectData.xml`, `BehaviorData.xml`, `WeaponData.xml`, `ActorData.xml`, `ModelData.xml`, `ButtonData.xml`, `UpgradeData.xml`, `RequirementData.xml`, `ValidatorData.xml`.
- Strings: `enUS.SC2Data/LocalizedData/GameStrings.txt`, key = `<Type>/<Field>/<id>` (`Unit/Name/<id>`, `Button/Name/<id>`, `Button/Tooltip/<id>`, `Abil/Name/<id>`, `Behavior/Name|Tooltip/<id>`, `Upgrade/Name/<id>`, `Weapon/Name/<id>`). An entry's `Name`/`Tooltip` field holds the key.
- Dependencies: the map's DocumentInfo lists mods (library default: `bnet:Liberty (Mod)`, `bnet:Swarm (Mod)`, `bnet:Void (Mod)`, `bnet:Void Multi (Mod)`). A stock id is usable only if it exists in one of the listed dependencies. **Hercules** (campaign transport) is defined only in `Campaigns/Liberty.SC2Campaign` and `Mods/AlliedCommanders.SC2Mod`, not in the mods the library lists (see section 8).
- Same-id entries merge across layers as sparse overrides. A NEW custom id must not collide with a stock id unless an override is intended and documented.
- **(unverified)** Whether the SC2 Editor loads generator-written `Base.SC2Data/GameData/*.xml` for new data. Open it in the editor and test before relying on it (the same path as the existing `SoundData.xml`).

## 2. The chain of one custom unit
| Layer | Entry | Role |
|---|---|---|
| Data | `CUnit id="VSF_<Name>"` | stats, abilities (`AbilArray Link=`), weapons (`WeaponArray Link=`), command card (`CardLayouts/LayoutButtons Face= Type=AbilCmd AbilCmd="abil,Cmd" Row= Column=`) |
| Actor | `CActorUnit id="VSF_<Name>" unitName="VSF_<Name>"` | model, portrait, death arrays, sounds, icon; the actor points at the unit through `unitName` |
| Model | `CModel id="VSF_<Name>"` | `.m3` path (`Model value=...`), scale, selection radius, required animations |
| Portrait | `CModel` of type Portrait | the portrait in the info panel |
| Button | `CButton id="VSF_<Name>"` | `Icon` (`Assets\Textures\btn-*.dds`, standard 76x76) |
| Strings | GameStrings keys | name, tooltip, subtitle |

- A unit has at most 32 abilities. Standard `stop`, `attack`, `move` links are lowercase.
- Blizzard campaign heroes (e.g. Kerrigan) are plain `CUnit`s: `Attributes index="Heroic"`, a `CBehaviorVeterancy` (`VeterancyLevelArray`), and an energy pool. Do not rely on a `CUnitHero` type.
- Ability chain: `CAbilEffectTarget` / `CAbilEffectInstant` with `Cost/Vital index="Energy"`, `Cost/Cooldown TimeUse=`, `Range`, `TargetFilters`, `Effect index="0"`, `CmdButtonArray index="Execute" DefaultButtonFace= Requirements=` -> `CEffectSet` / `CEffectDamage` / `CEffectApplyBehavior` (with `WhichUnit`, `Behavior`) -> `CBehaviorBuff` (`Alignment`, `Duration`, `Modification`, `InfoIcon`).
- Weapon chain: `CWeaponLegacy` (`Range`, `Period`, `TargetFilters`, `Effect`, `DisplayEffect`) -> `CEffectDamage` (`Amount`).

### Example skeleton (structure only, not to copy as content)
```xml
<?xml version="1.0" encoding="utf-8"?>
<Catalog>
    <CUnit id="VSF_Spinesinger" parent="Roach">
        <LifeMax value="220"/>
        <AbilArray Link="stop"/><AbilArray Link="attack"/><AbilArray Link="move"/>
        <AbilArray Link="VSF_SpineBarrage"/>
        <WeaponArray Link="VSF_SpinesingerWeapon"/>
        <CardLayouts>
            <LayoutButtons Face="VSF_SpineBarrage" Type="AbilCmd" AbilCmd="VSF_SpineBarrage,Execute" Row="2" Column="1"/>
        </CardLayouts>
    </CUnit>
    <CAbilEffectInstant id="VSF_SpineBarrage">
        <Effect index="0" value="VSF_SpineBarrageApply"/>
        <Cost><Vital index="Energy" value="50"/><Cooldown TimeUse="30"/></Cost>
        <CmdButtonArray index="Execute" DefaultButtonFace="VSF_SpineBarrage"/>
    </CAbilEffectInstant>
    <CActorUnit id="VSF_Spinesinger" parent="GenericUnitStandard" unitName="VSF_Spinesinger">
        <Model value="VSF_Spinesinger"/>
    </CActorUnit>
</Catalog>
```
Field names and parents must be re-checked against Blizzard data before use; the example only shows how the pieces link.

## 3. Design workflow (order)
1. **Concept**: role, race, where it is trained/built or how it arrives, requirements, costs, supply, the gap it fills in the mission. Write it into the Design Brief.
2. **Ability review** (below).
3. **Visual plan**: stock model, composed model, or import (see `sc2-custom-models`). One clear look per custom unit.
4. **Data**: write the chain in section 2 through the library (see `IMPLEMENTATION_NOTES.md`), never hand-write archive files.
5. **Static checks** (section 9).
6. Only then use it in a mission. Delivered maps are changed only on explicit request; otherwise the change goes on a TODO list.

## 4. Role fit
- Every object has one clear role (worker, melee, ranged, scout, caster, air, anti-air, siege, heavy, defence, production, transport, hero). Every ability must fit that role.
- Every new unit needs a map situation in the chapter where it can show its role (showcase): healer gets wounded allies, anti-air gets air enemies, siege gets structures, detector gets cloaked enemies. Record `SHOWCASE <id> :: <role> :: <abilities> :: <concrete situation>` in the design note.
- A new ability needs a real mechanical idea (effect chain, behavior, validator combination, scripted Galaxy effect), not a stock ability with a new name, icon and numbers. Record `NOVEL <id> :: <twist>`.
- Ability that uses energy: the unit needs `EnergyMax`, `EnergyStart` and regeneration that support it, and its role must allow an energy pool.
- Defensive structures must be able to attack.

## 5. Ability review (for every ability, before building)
Check: effect read from the data (not from the tooltip), sense (a real decision), role fit, balance against comparable stock abilities (damage, cost, cooldown, range, duration), overlap with other abilities of the mission, testability. If questionable, decide yourself, run a second pass, record `DECISION` with reason and rejected alternatives. Do not hand option lists to the owner.

## 6. Tooltips, icons, hotkeys
- Tooltip style like Blizzard: short description, then a coloured line with who it can attack, e.g. `<c val="#ColorAttackInfo">Can attack ground and air units.</c>`; line break `<n/>`.
- Numbers in tooltips use references: `<d ref="Effect,<id>,Amount"/>`, `<d ref="Behavior,<id>,Duration"/>`. This keeps text and data equal. Hand-typed numbers drift.
- Every visible command-card button: a `CButton` with an existing icon, a name string, a tooltip string, a hotkey. Hotkeys must be unique on one card (including Move, Stop, Hold, Attack, Patrol). **(unverified)** The exact file and format of the hotkey strings (`Button/Hotkey/<id>`); I found the key, not a sample file.
- Icon fits the ability (record `ICON_FIT <ability> :: <icon> :: what the icon shows`). Prefer stock `btn-*.dds` icons that exist in the dependency catalogs; imported icons only with licence record.
- No two visible buttons on one card share an icon. Helper abilities stay off the card.
- Button positions follow the stock layout (row 0: Move, Stop, Hold, Patrol, Attack; unit abilities in row 2). Set positions explicitly; do not inherit them from a base of another role.
- Verify production for every custom unit, building and morph: producer button -> ability -> produced unit. Remove replaced stock units from the producer card and lock them for the affected players; update the AI to use the custom commands. Unit tests must issue the real production commands, not only spawn units directly (GEN-PROD-01, unit_producible).
- Check the effective command card separately for every player and hero (GEN-UI-02, command_card_layout). Each visible set is compact and ordered by tech tier, especially on shared training and building cards. Declare dynamic or player-specific visibility in StarSkillForge/command_cards.json or the design note. Arrange production and construction buttons as a balanced block over the first two rows (5 as 3+2, 8 as 4+4, 10 as 5+5); use the third row only above ten. Stock Barracks, Gateway and Stargate fill the first row, but custom cards follow the balanced two-row rule.
- Show passive abilities as Type="Passive" buttons in Row="1". Hide permanent carrier behaviours and show buff icons only for timed effects (GEN-UI-03). Damage from behaviours, periodic effects or abilities needs a display-only weapon in the unit info panel (GEN-UI-04). Remove inherited stock buttons that do not apply (inside `CardLayouts`: `<LayoutButtons index="n" removed="1"/>`), move retained passive buttons to Row 1 and regroup the card. Use PASSIVE_OK only for genuine, documented intent, never to silence a real finding. Also explain custom upgrades and other unit traits with passive info buttons; active abilities go in Row="2".
- Every custom unit or building, with an imported or a composed model, gets its own button icon (76x76, transparent), wireframe and group icon (140x140), portrait, unit responses and death sound (GEN-ASSET-01). Weapon and armor info icons come from the race's matching upgrade type (GEN-UPGRADE-01). Custom button icons and wireframes use the same viewing side and facing as the stock units of that race: render them from the stock-side camera and never mirror the image, because mirroring flips asymmetric details and lighting. Stock Zerg icons and wireframes face RIGHT. Identify the anatomical front before judging direction: the Ultralisk's curved Kaiser blades are mounted at its front and sweep to the right and down; the Zergling's large curved red blades are on its back toward the upper left, while its jaws and front claws are to the right; the Roach's mandibles and front legs point right and down. Use the same camera side for custom models whose forward axis matches those models, and verify the rendered image against the stock images. Zerg icon grading targets: warm tan highlights and cool blue-purple accents covering 11-17% of the opaque area, with edge/interior luminance 0.67-0.93. Zerg wireframes target edge/interior luminance 0.49-0.58 and opaque coverage of about 0.23-0.34; a long tail is cropped by the frame or curled so the body fills the frame. Measure these values on the decoded DDS. Prefer dynamic three-quarter poses like the stock units over stiff frontal views, and match the stock lighting, highlights and how much of the frame the unit fills.
- Tooltips must be true: a "throw" ability needs a real missile/projectile visual; an aura needs a visible indicator; a temporary buff must appear in the status bar while it is active (`InfoIcon` on the buff).

## 7. Balance versus campaign position
- Compare the new object with stock units of the same role and supply (HP, armour, DPS, range, cost, speed, energy). Put the table into the design note.
- Early chapters: fewer custom objects, moderate numbers. Later chapters may raise them. State the chapter number.
- Difficulty: the object must be beatable on every difficulty of the mission; a strong custom enemy gets a stated counter (unit or tactic) the player has.
- Check shortcuts: a new ability may trivialise an objective (teleport, cloak, long range). List shortcut vectors per objective and block or justify them.

## 8. Tech availability per chapter
- Every requirement (building, upgrade, research) of a custom object must be reachable in this mission by the player who uses it. Never reference requirements of another race or a later chapter.
- Techtree per chapter is restricted by design (`m.tech`, rule MIS-TECH-01): declare the allowed units/upgrades. Custom units must be in the allowed list or have a stated story reason.
- Inheritance trap: a custom entry with `parent=` inherits abilities, requirements, actors and sounds of the parent. List inherited items and remove what does not fit.
- Projectiles: verify each parent inside its own catalog. The Hydralisk needle `CModel` is `NeedleSpinesWeapon`. `CEffectLaunchMissile` uses `AmmoUnit` (default `##id##Weapon`), and the attack `CActorAction` uses `Missile` for the missile actor (GEN-MISSILE-01, check `missile_data`).
- **Transport capacity**: a Medivac transport has cargo space 8; the Hercules has cargo space 30 (`HerculesTransport`). A Hercules carries a big drop only when the mission design wants one (how-to, not a must-include; never repeat the previous chapter's drops). **Dependency finding:** `Hercules` is only in `Campaigns/Liberty.SC2Campaign` and `Mods/AlliedCommanders.SC2Mod`. The library's default dependencies do not include them, and `sc2_ids.json` has only `HerculesACGluescreenDummy`. So a Hercules needs the Liberty campaign dependency in DocumentInfo. **(unverified)** Whether adding that dependency has side effects on other data of the map.

## 9. Units never silently gain abilities or upgrades
Owner rule (2026-12-09): units must not suddenly have abilities they did not have before.
- A new ability, behavior, passive or upgrade that appears during a mission needs: an announcement (transmission, objective or alert), a visible button or buff icon, and a design-note line `UNLOCK <id> :: when :: announcement`.
- Watch these Galaxy natives: `TechTreeAbilityAllow`, `TechTreeUnitAllow`, `TechTreeUpgradeAllow`, `TechTreeUpgradeAddLevel`, `TechTreeBehaviorAllow`, `UnitAbilityEnable`, `UnitAbilityShow`, `UnitBehaviorAdd`, `CatalogFieldValueSet`. Each call that grants something needs an announcement in the same trigger chain.
- Weapon/armour upgrades: an upgrade applies per unit only through explicit `EffectArray Reference="Effect,<id>,Amount"` entries and `AffectedUnitArray`. A custom unit is NOT covered by stock upgrades unless the map adds it. Conversely, a reward that grants +1 armour/weapons silently is still a silent gain: announce it.
- Actor events `Upgrade.<id>.Add` fire only if the unit is in the upgrade's `AffectedUnitArray`.

## 10. Checks (static, the library should implement)
| Check | FAILs when |
|---|---|
| `custom_unit_chain` | a custom `CUnit` has no `CActorUnit` with matching `unitName`, no `CModel`, or no portrait where the stock units of the same kind have one |
| `custom_unit_strings` | a custom unit/ability/button/behavior lacks `.../Name/<id>` in GameStrings, or its tooltip is empty |
| `custom_button_icon` | a command-card face has no `CButton`, or the icon path is neither in the stock catalog nor imported |
| `hotkey_unique` | two buttons on one command card share a hotkey, or a visible button has none |
| `catalog_refs` | any `AbilArray`, `WeaponArray`, `Effect`, `Behavior`, `Requirements`, `Model`, face or `Link` does not resolve to stock data (dependencies) or map data |
| `id_collision` | a new custom id equals a stock id without an intended-override note |
| `tooltip_refs` | a `<d ref="...">` in a tooltip points to a missing entry; hand-typed numbers differ from data |
| `upgrade_coverage` | a custom unit that should receive weapon/armour upgrades is missing from their `AffectedUnitArray`/`EffectArray` (WARN when deliberate) |
| `requirements_reachable` | a requirement of a custom object cannot be reached in this mission/chapter |
| `energy_pool` | an ability costs energy but the unit has no energy pool |
| `silent_unlock` | a granting native (section 9) in mission logic without announcement in the same chain |
| `tech_chapter` | the custom unit/ability is not in the declared chapter tech list and has no reason line |
| `showcase` | a new unit/ability has no `SHOWCASE` line |
| `novelty` | a new ability has no `NOVEL` line |
| `xml_wellformed` | GameData XML does not parse or uses an element/attribute not seen in Blizzard data (schema) |
| `dependency_ids` | a referenced stock id is not in the map's listed dependencies (e.g. Hercules) |

Proof level: static only. Function, visuals, selection and balance need a real editor and in-game test by the owner.

## 11. Pitfalls
- Editing the unit but forgetting the actor or model: the unit is invisible or has the base look.
- More than one `CActorUnit` with the same `unitName` causes an editor error (community guide).
- Duplicating a unit without updating actor-event tokens (Send/Target/Terms) keeps the copy bound to the original ids.
- Silent unlocks by trigger (section 9).
- Inheriting abilities/requirements from a base of another race or role.
- Using ids from secondary sources without checking Blizzard data (`CUnitHero`, tint message syntax).
- Using a transport smaller than the planned cargo (Medivac for big drops).
- Custom data only in `MapScript.galaxy` (editor regenerates it; logic belongs in Triggers).
- Reporting static checks as proof of in-game function.

## 12. Examples
Examples in the repository show structure only. Never copy content, ids or numbers from examples; a few accidental similar ideas are fine. A good example that turns out bad is moved to the bad examples with the reason.

## 13. Data editor essentials (learned from The Molt, 2026-12-09)
Details: StarSkillForge `docs/knowledge/sc2-data-editor-units.md`.
- A child of a CONCRETE stock entry inherits its template tokens already resolved (`##id##`, `##unitName##`). Blizzard proves it: `CActorUnit CarrierInterceptorDummy parent="Carrier"` re-points `On index 0-5`; `CUnit BattlecruiserHelios` sets its own `Name`.
- Therefore every clone sets its own `Name`, `Description`, `LeaderAlias`, `HotkeyAlias`, `SelectAlias`, `SubgroupAlias` and `ReviveType`. Otherwise Venn shows as "Queen" and a revive brings back a stock Queen.
- The clone's actor re-points every inherited own-unit event slot (`UnitBirth/UnitRevive/UnitConstruction.<stock>` -> the clone; `tools/lib/sc2forge/data/unit_actor_events.json`). Without that the game prints "Unable to create unit actor. Creating fallback sphere unit." and "More than one CActorUnit persisting in the same unit scope", and stock units of the parent type get the clone's look (giant Ultralisk Cavern and Queen).
- Abilities: at most one CAbilAttack and one CAbilMove; remove stock morphs (BurrowQueenDown turns the clone into the stock QueenBurrowed) unless the morph target is cloned too; never write a stock unit id into map data.
- Scale outside 0.85-1.15 needs a reason, a visible cue (its name in a briefing or transmission line), Heroic, scaled radii, and a footprint for structures (Blizzard: Hyperion 1.5, Radius 2.5, Heroic).
- A scripted invulnerable unit the player can reach needs a visible cue and an explaining line, or stays out of reach.
- Exactly one dependency stack per map (`TECH_STACK` in the brief, `MapProject.stack()`): multiplayer, one campaign stack, or our mod. A unit missing from the stack is cloned into the map data, never added through a second stack (Liberty Campaign + Void Multi gave "Too many CAbilAttack abilities for BattlecruiserHeliosMorph").
- New checks: `unit_actor_wiring`, `ability_slots_unique`, `scale_justified`, `dependency_stack`, `invulnerable_cue` (plus `start_forces` and `natural_grouping` for the mission start).


## State-change effects: onset, steady state, removal (shared-base Zerg mod playtest, 2026-12-15)
Every visual that marks a state change (a behaviour turning on or off: creep armour, a shield, a buff, a stance) needs three designed phases, not a switch:
- **Onset (0.5-1 s):** the change builds up where it comes from (for example goo seeping up from the feet), a short one-shot accent (splash or squelch, a stock effect model scaled down, fading in and destroying itself by timer), and the overlay fading in with a blend time (`SetTintColor r,g,b 0.8`, `SetOpacity 1 0.5`).
- **Steady state:** subtle and readable, no particle noise or flicker (a held tint or sheen, at most a slow pulse).
- **Removal (0.5-1 s):** the overlay blends back (same message with a blend time back to the unit's own value), and something is left behind or peels off (drops, a puddle on a stationary site `SOpAttachOriginStationary`) that fades and destroys itself.
- Wire it with actor events: `Behavior.<id>.On` / `Behavior.<id>.Off` (or birth/death), `TimerSet <s> <name>` + `TimerExpired; TimerName <name>`, tint/opacity/scale blends; attachments end with `ActorOrphan -> Destroy` and a timer `Destroy`. Stock models only unless an import is licensed; validate every model id.
- Check: `tools/checks/check_mod.py` GEN-MOD-10 fails a behaviour-driven look change without an Off event, without a 0.5-1 s blend back, or with an onset attachment that is never destroyed.
- Proof level: static. Whether `Behavior.<id>.On/Off` fire on validator enable/disable (not only on create/destroy) is unverified until seen in game.
- Review the cloned ability's own Requirements and Validators, which may require the original caster's form or behaviour (GEN-CLONE-01, check inherited_ability_requirements).
- Verify scripted AbilityCommand indices against TriggerLibs/GameData/Abil.galaxy. CAbilTransport: 0 Load, 1 UnloadAll, 2 UnloadAt, 3 UnloadUnit, 4 LoadAll; use index 2 with OrderTargetingPoint to unload at a point (GEN-MOD-16, check ability_command_indices).

## Range indicators
- Create structure range rings with custom.range_ring(..., units=(...)): owner-only and only while selected. Additional rings during building placement are driven by the placing player's local placement cursor, exclude creep tumors and disappear when placement ends. Disable the minimap display. See GEN-RANGE-01 for documented exceptions.
