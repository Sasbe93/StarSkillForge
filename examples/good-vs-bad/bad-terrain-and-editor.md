# Bad examples: terrain, doodads, bounds and editor (StarCraft II)

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any case. Accidentally reusing a few general ideas is fine.

Real failure cases, written as bad pattern, why it is bad, correct pattern and the check that catches it. Own text only.

### BAD-SC2-BLACK-RAMP-PATCHES-TEMPLATE: Ramp encoding differed from Blizzard
- **Bad pattern:** A ladder map showed black blobs beside the main ramps of both players and L-shaped black patches on flat
  low ground near the ramp feet. The ramp side pieces sat at the wrong offset, the slope was cut into the plateau, the centre
  parity was wrong and several vertices were capped in a row.
- **Why it is bad:** The map looks broken in the editor and in game; the defect came back in several maps.
- **Correct pattern:** Stamp the ramp template measured on Blizzard ramps (width multiples, centre parity, side pieces, vertex template).
- **Caught by:** `ramp_template`
- **Rules:** `GEN-TER-13`

### BAD-SC2-BLACK-STAIRCASES-RAMP-FLAGS: Flagging every mixed ramp cell
- **Bad pattern:** Black diagonal staircases on every ramp, in editor and game (the third time black patches appeared). Bit 0 of
  `t3CellFlags` was set on every ramp cell whose corners differ, a one-cell staircase along the slope's top edge, and missing on
  the side-piece cells. The earlier check skipped ramp cells as "not understood yet", so all checks passed.
- **Why it is bad:** A check that skips a case hides the bug; the user sees the patches anyway.
- **Correct pattern:** Set the flag only on the three outer 2x2 cliff cells around each ramp side piece. When a rendering bug
  survives a fix, compare every terrain file of the area with Blizzard maps and list skipped cases as blind spots.
- **Caught by:** `ramp_cell_flags`
- **Rules:** `GEN-TER-15`, `GEN-TER-14`

### BAD-SC2-CLIFF-FLAGS-PARTIAL: Only some cells of a cliff cell flagged
- **Bad pattern:** `t3CellFlags` was set on only 2 of the 4 cells of a cliff cell instead of the whole 2x2 cell.
- **Why it is bad:** Cliff cells render differently from Blizzard maps.
- **Correct pattern:** All four cells of every non-ramp cliff cell carry the flag, as on Blizzard maps.
- **Caught by:** `cliff_cell_flags`
- **Rules:** `GEN-TER-14`

### BAD-SC2-OUT-OF-BOUNDS-AREA: A large area outside the playable bounds
- **Bad pattern:** A mission had a large lower part outside the playable area (dark on the minimap, not buildable), although
  units stood there.
- **Why it is bad:** Content there cannot be used or reached as designed; the camera does not match the designed map.
- **Correct pattern:** Every unit, base, resource and building site lies inside the playable bounds; camera and playable bounds
  match the designed map; scripted points stay inside too.
- **Caught by:** `objects_in_playable`, `script_points`
- **Rules:** `GEN-BOUNDS-01`, `GEN-BOUNDS-03`, `SC2-PLAYABLE-AREA-CONTENT`

### BAD-SC2-OVERLOADED-MAINS: Mains full of odd-looking doodads
- **Bad pattern:** A ladder map's main bases were overloaded with bricks, stones, cliff props, spires and brambles in the build
  space: 23 solid doodads deeper than 3 cells per main (33 Blizzard ladder maps: at most 3).
- **Why it is bad:** Build space becomes unreadable and the main looks messy.
- **Correct pattern:** Keep mains sparse and coherent: flat doodads only in the build space, set pieces on the rim or outside.
- **Caught by:** `main_restraint`, `mission_mains`
- **Rules:** `LAD-MAIN-01`, `MIS-MAIN-01`

### BAD-SC2-BOX-OUTLINE: A plain rectangular playable shape
- **Bad pattern:** The playable area was treated as if it had to be a rectangle.
- **Why it is bad:** Current pool maps shape the outline with void and cliffs (67-90 % of the playable rectangle walkable).
- **Correct pattern:** Shape the outline with void, cliffs and unpathable edges; use the symmetric outline helper for ladder maps.
- **Caught by:** `outline_shape`
- **Rules:** `LAD-OUTLINE-01`, `GEN-NON-SQUARE-OK`

### BAD-SC2-SMOKE-DOODADS: Hand-placed doodads no Blizzard map uses
- **Bad pattern:** The build script hand-placed smoke-stack doodad actors picked from the full catalog list. The game showed red
  errors at mission start: the model produces empty (zero) bounds.
- **Why it is bad:** Engine errors at start; no Blizzard ladder or campaign map places these types.
- **Correct pattern:** Use only doodad types Blizzard ladder or campaign maps place; the library refuses blocked types.
- **Caught by:** `doodad_types`
- **Rules:** `GEN-DOOD-01`

### BAD-SC2-REPEATED-DOODADS: Same doodads everywhere
- **Bad pattern:** Repeated lava fields and craters and identical giant rock blobs; the dresser scattered a few types evenly over
  whole zones with no grouping and no type cap (26 types against a Blizzard campaign median of 51).
- **Why it is bad:** The map reads as a pattern, not a place.
- **Correct pattern:** Many tileset types in grouped patches, each area with its own mix.
- **Caught by:** `doodad_variety`, `doodad_mix`
- **Rules:** `GEN-DOOD-02`, `GEN-TER-08`

### BAD-SC2-WALK-THROUGH-ROCKS: Rocks that look impassable but are passable
- **Bad pattern:** Giant rock formations without an actor footprint stood on walkable ground; units walked through them.
- **Why it is bad:** The player reads the terrain wrongly and the illusion breaks.
- **Correct pattern:** A solid-looking doodad is unpathable: keep footprint-less solid doodads off walkable ground or paint
  no-pathing under them.
- **Caught by:** `walkthrough_rocks`
- **Rules:** `GEN-DOOD-03`

### BAD-SC2-EDITOR-INVISIBLE-OBJECTS: Editor showed no units or doodads
- **Bad pattern:** The first SC2 test mission showed no units and no doodads in the SC2 Editor although both were in game. The
  generator did not write the `.version` component files every editor-saved map has; there were also objects for an undefined
  player, a dangling start location and template leftovers.
- **Why it is bad:** The user cannot edit the map in the editor.
- **Correct pattern:** Write every component and version file an editor-saved map has; define every player; no template leftovers.
- **Caught by:** `editor_structure`, `template_leftovers`
- **Rules:** `EDITOR-01`, `EDITOR-02`, `EDITOR-03`, `EDITOR-04`, `EDITOR-06`, `SC2-OPENS-IN-EDITOR`

### BAD-SC2-LOGIC-ONLY-IN-GALAXY: An editor save would wipe the mission
- **Bad pattern:** Mission logic lived only in `MapScript.galaxy`; `Triggers` was empty.
- **Why it is bad:** The editor regenerates `MapScript.galaxy` from `Triggers` on save, so the logic is lost.
- **Correct pattern:** Store logic as editor-visible trigger elements.
- **Caught by:** `triggers_persist`
- **Rules:** `EDITOR-07`, `SC2-LOGIC-IN-TRIGGERS`
