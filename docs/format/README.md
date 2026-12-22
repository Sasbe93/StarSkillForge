# SC2 map format - what the editor expects

Findings from comparing editor-saved Blizzard maps (25 ladder maps from the 2017-2019 ladder packs, 9 melee test
maps, Blizzard trigger libraries) with a generated map that the editor opened without units or doodads. Only the
findings are here; the Blizzard files stay out of the repository.

| File | Topic |
|---|---|
| `components.md` | Archive container, component list, `.version` files, DocumentHeader, DocumentInfo, MapInfo |
| `objects.md` | `Objects` (units, doodads, points) conventions |
| `terrain.md` | Height map, cliff levels, cliff cells, ramps, sync files, textures |
| `triggers.md` | Editor-visible trigger XML that survives a save; custom script; AI start; voice; dialogs |
| `editor-invisibility.md` | Why the first generated map showed no objects in the editor, and the diagnosis copies |

Sources: editor-saved maps (local study), `sc2-arcade-watcher/sc2-file-format-docs` (community reverse engineering,
not official), `Talv/sc2-data-trigger` (Blizzard trigger libraries), `erivgout/sc2-map-editor-mcp` notes (MIT,
editor round-trip tested). Anything not seen in real files is marked **unverified**.
