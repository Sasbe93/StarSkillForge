---
name: sc2-editor
description: Use for technical StarCraft II map file work with StarSkillForge - SC2Map MPQ container, component files, MapInfo, t3 terrain files, Triggers/Galaxy, sounds and why something is invisible or lost in the SC2 Editor.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# SC2 Editor technical work (StarSkillForge)

## Loading screens
Every map needs an embedded loading screen (`GEN-LOADING-01`). When editing an archive file dictionary directly, finish the terrain, object and string edits, then call `sc2forge.loading_screen.apply(files, kind='mission', ...)` before writing the archive to a new output file; never overwrite the input archive. `apply` removes stale MPQ `(listfile)` and `(attributes)` entries, which `mpq.write` generates again. It embeds a DDS DXT1 image and sets MapInfo and the English `LoadingScreen/...` strings. A standalone mod has no loading screen of its own; add one to every map that uses the mod. Do not replace MapInfo or GameStrings afterwards with older copies, because that removes the loading screen wiring. See the [loading screen API](../../docs/api.md#loading-screens-gen-loading-01).

- Start with `docs/format/README.md` (what the editor needs), then `components.md`, `terrain.md`, `objects.md`,
  `triggers.md` and `editor-invisibility.md` in `docs/format/`.
- Use the library in `tools/lib/sc2forge` (`mpq`, `components`, `terrain`, `triggers`, `voice`, `reader`,
  `mapinfo`, `render`) rather than writing files by hand. `reader.read_map` plus `render.render_map` give a top-down check image from the real map data.
- Mission logic must live in editor-visible `Triggers` elements. `MapScript.galaxy` alone is regenerated and lost on save. The `triggers_persist` and `galaxy_script` checks enforce this.
- Every rule and check is listed in `data/rules.json` with its proof level. `editor_structure` is structural only.
  Opening the map in the SC2 Editor, saving, reopening and running it is still a manual test.
- Never commit Blizzard or third-party data. `tools/checks/check_repo_clean.py` enforces this.

## Terrain flags and doodads (Kessel's Rest playtest)
- `docs/format/terrain.md` documents the measured `t3CellFlags` ramp rule (GEN-TER-15, `ramp_cell_flags`).
- Doodad footprints (names only) are in `tools/lib/sc2forge/data/doodad_footprints.json`; doodad names Blizzard maps place in `tools/lib/sc2forge/data/blizzard_doodads.json` (GEN-DOOD-01/03).
- The Hercules exists only in Campaigns/Liberty.SC2Campaign and Mods/AlliedCommanders.SC2Mod; maps that fly Hercules add `bnet:Liberty (Campaign)/0.0/999,file:Campaigns/Liberty.SC2Campaign` right after Liberty (Mod) (`MapProject.hercules()`; dependency order check accepts it).
- No SC2Layout files or UI frame hookups in maps (GEN-UI-01, `ui_layout_refs`); the PremiumIcon message is a client/lobby matter (docs/format/components.md).
