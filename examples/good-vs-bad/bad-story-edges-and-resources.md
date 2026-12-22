# Bad examples: story delivery, outline, edges, resources and timers (StarCraft II)

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any case. Accidentally reusing a few general ideas is fine.

Failure cases from The Molt (a Zerg campaign mission, 2026-12-09, now a bad example as a whole) and Kessel's Rest, written as bad pattern, why it is bad, correct pattern and the check that catches it. Own text only.

### BAD-SC2-BW-STYLE-STORY: Story told like StarCraft 1
- **Bad pattern:** The mission opened with a run of voice lines and text, a fixed camera, no letterbox, nothing moving; no outro.
- **Why it is bad:** SC2 campaigns open with an in-engine cinematic (49 of 49 measured Blizzard missions), react to play with portrait transmissions (median 19 queued exchanges) and end with a victory beat (47 of 49).
- **Correct pattern:** A skippable intro cinematic with camera shots, scripted action and lines that cleans up the same way on skip; reactions during play; an outro before the victory.
- **Caught by:** `story_delivery`
- **Rules:** `MIS-SD-01`, `MIS-SD-02`, `MIS-SD-03`, `MIS-SD-04`

### BAD-SC2-REPEATED-MECHANIC: The previous chapter's drops again
- **Bad pattern:** A feedback sentence ("use Hercules for big drops") was applied as a must-include, so the next chapter repeated the previous chapter's signature drops.
- **Why it is bad:** Consecutive missions feel the same; a rule says how to do something when it fits, not that it must appear.
- **Correct pattern:** List the previous chapter's signature mechanics first and choose others; a repeat needs a written story reason.
- **Caught by:** `mechanic_variety`
- **Rules:** `MIS-VAR-03`, `MIS-DROP-01`

### BAD-SC2-STRAIGHT-LINE-OUTLINE: Outline made of straight runs (box with cut corners)
- **Bad pattern:** The walkable outline ran on straight horizontal, vertical and 45-degree lines (99 % of its boundary).
- **Why it is bad:** Blizzard campaign outlines are organic (median 17 % straight, maximum 75 %), shaped by cliffs, chasms, space or water.
- **Correct pattern:** `MapProject.shape_outline`: a noisy unpathable ring of varying depth with rounded corners and bites.
- **Caught by:** `playable_outline`
- **Rules:** `GEN-EDGE-01`

### BAD-SC2-BARE-OUTSIDE: Flat bare band outside, big clumps on the wall
- **Bad pattern:** The area beyond the playable bounds was a flat height field with no doodads, one texture and an 8-cell strip to the map edge; large doodad clumps stood on the cliff edge.
- **Why it is bad:** Blizzard maps dress the outside (campaign median 1.36 doodads per 100 cells, ladder height spread 1-5) and keep large set pieces off the wall.
- **Correct pattern:** `MapProject.dress_edges` (height variation, painted textures, varied edge-set doodads) and no large doodads within 3.5 cells of the wall.
- **Caught by:** `oob_terrain`, `edge_doodads`
- **Rules:** `GEN-EDGE-02`, `GEN-EDGE-03`

### BAD-SC2-OPEN-MINERALS: Mineral line on open ground
- **Bad pattern:** The start base's mineral fields stood on open flat ground with nothing unpathable behind them.
- **Why it is bad:** Blizzard campaign bases have a median of 100 % of their fields backed (91 % of bases at least half).
- **Correct pattern:** `MapProject.base` raises or lowers the ground behind the line; keep a cliff-free margin of 2 cells around footprints.
- **Caught by:** `mineral_backing`
- **Rules:** `GEN-BASE-03`

### BAD-SC2-RED-GEYSER: Extractor grid partly red
- **Bad pattern:** A geyser stood beside a cliff edge; the 3x3 extractor grid was partly unbuildable. The check had only tested the geyser's centre cell.
- **Why it is bad:** The player cannot build gas there.
- **Correct pattern:** Test every footprint cell (vertex levels and the cliff flag of `t3CellFlags`) for geysers and town halls.
- **Caught by:** `base_spots_clear`
- **Rules:** `GEN-RES-06`

### BAD-SC2-UNGUARDED-TIMER: Watch reads a timer that does not exist yet
- **Bad pattern:** A periodic watch called `TimerGetRemaining` on a countdown that the hold phase had not started yet: "Could not get timer from parameter".
- **Why it is bad:** A script error repeats every tick in game.
- **Correct pattern:** Read timers through `vsf_TimerLeft` / `vsf_CountdownLeft` (-1.0 means not running) or behind a null guard.
- **Caught by:** `timer_guards`
- **Rules:** `MIS-TIMER-02`
