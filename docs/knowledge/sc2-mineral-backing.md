# Mineral-line backing and buildable resource footprints

Derived statistics (ray 1.5-5 cells behind each field, away from the town hall or line centre, side offsets +-0.7).
Campaign (cliff-cell proxy, 137 bases): per-base backed share p10 0.50, p25 0.75, median 1.00; 91 % of bases >= 0.5.
Ladder pool (walk mask, 387 bases): p10 0.10, median 0.50; 53 % of bases >= 0.5; 7 of 25 maps below 35 %.
Ours before: The Molt mains 0.0; Kessel's Rest 0.4-1.0; Rimegate 9 of 16 bases >= 0.5.
Rules `GEN-BASE-03`, check `mineral_backing` (missions: each player main >= 0.5 and 75 % of bases >= 0.5; ladder: FAIL at
0 backed lines, WARN below 35 %). Generator: `MapProject.base` (backing on by default for missions) raises the ground 2.5-5.5
cells behind the line one level (a chasm when the base is on the top level), never within 4 cells (Chebyshev) of a
resource or 7 of the hall.

## Footprints (GEN-RES-06)
The Extractor grid (3x3) and town-hall grid (5x5) must be fully buildable: all footprint vertices on the base level and
no cell carrying the cliff/ramp flag of `t3CellFlags` (bit 0, set on all four cells of every 2x2 cliff cell, so a cliff
corner within 2 cells of the footprint edge already turns part of the grid red). Blizzard ladder maps: 32 of 768 geyser
footprints touch a flagged cell (4 %); 160 (21 %) when a margin of one cell is included, so keep the 2-cell margin as
the generator goal, not as a hard limit for foreign maps (foreign maps only get a warning). The earlier check tested
only the centre cell, which is why geysers beside cliffs in The Molt and Kessel's Rest passed. After the fix:
The Molt 1 of 13 geysers fails (at the edge of an octagon plateau), Kessel's Rest 7 of 16, Rimegate 0 of 32.
