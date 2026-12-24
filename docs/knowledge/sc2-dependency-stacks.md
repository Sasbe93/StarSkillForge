# SC2 dependency stacks (StarSkillForge, GEN-DEPS-02)

Names only; from Blizzard map files read locally and public knowledge. Items marked (unverified) were not confirmed.

## Stacks
| Stack | Dependencies | Brings |
|---|---|---|
| multiplayer (library default) | Liberty (Mod), Swarm (Mod), Void (Mod), Void Multi (Mod) - as Blizzard's ladder maps | current melee units, balance and melee AI; no campaign units (Hercules, Odin, campaign heroes), no campaign AI or UI |
| Liberty campaign | Liberty (Mod), Liberty (Campaign), Liberty Story (Campaign) - Blizzard's traynor01 | WoL campaign units (Hercules, Odin, Hyperion, mercenaries ...; 949 unit ids not in the multiplayer mods), campaign data and story UI; WoL-era base units (no Swarm/Void units) |
| Swarm / Void campaign | the campaign plus its story layer on the earlier mods (unverified exact lists) | HotS / LotV campaign units and UI (705 / 769 unit ids not in the multiplayer mods) |
| War Chest / Co-op (Allied Commanders) | own mods (unverified) | commander units; not used by the library |
| StarSkillForge custom mod | one .SC2Mod on top of the base mods (not built yet) | our own cloned units, shared across a campaign |
Community campaigns (e.g. large fan campaigns) usually ship their own mod or use one Blizzard campaign stack (unverified per campaign).

## Known conflicts
- Liberty (Campaign) + Void Multi: in-game 'Too many CAbilAttack/CAbilMove abilities for BattlecruiserHelios /
  BattlecruiserHeliosMorph' (The Molt). The campaign's Battlecruiser clones were written for the old Battlecruiser;
  Void Multi replaced its attack/move/stop with BattlecruiserAttack/Move/Stop (patch 4.7.1).
- Generally: a campaign layer was built on top of a specific base; stacking it with a newer balance mod gives
  unknown merges. Never mix.

## Rule
- Exactly ONE stack per map, declared in the brief (`TECH_STACK`) and with `MapProject.stack(name)`.
- A unit the stack lacks is cloned into the map's own data (`custom_unit` on a unit of the stack) or into our mod,
  never pulled in with a second stack. `MapProject.hercules()` therefore refuses on the multiplayer stack.
- Check `dependency_stack`: FAILs mixed stacks and units that only a non-declared stack defines (`data/stack_units.json`).
