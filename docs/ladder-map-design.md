# Ladder map design rules (quantified)

Derived from `docs/terrain/measurements.md`. Rule ids are checked by the checks named in `data/rules.json`.

| Rule | Target (from measurements) |
|---|---|
| LAD-SIZE-01 size | playable 16 800–24 000 cells; map 150–216 per side |
| LAD-SYM-01 symmetry | rotational (default) or mirror around the playable centre; resource layout must match within 1.5 cells |
| LAD-BASE-01 bases | 12–18 bases incl. mains; ≥ 85 % standard 8+2; base geometry per `terrain/base-layout.md` |
| LAD-DIST-01 distances | main→main 160–215 ground cells; main→natural 24–42; main→third 40–70 |
| LAD-FEAT-01 features | main on a higher level than its natural with one ramp; 3 walkable levels; largest level ≤ 0.75 of playable; 12–36 ramps; 0–8 rocks; 0–2 towers |
| LAD-MAIN-01 mains | solid (non-flat) doodads deeper than 3 cells inside a main ≤ 4 (Blizzard 33 maps ≤ 3, 2025 pool ≤ 1); edge dressing is free (Disco Bloodbath: 72 neon tubes on the rim) |
| LAD-ROUTE-01 central routes | widest route across the midline ≥ 8 cells at its narrowest (WARN < 10); 2025 pool 8 / 10 / 13 / 14 / 12 / 11 / 14 / 10 (Incorporeal, Last Fantasy, Ley Lines, Magannatha, Persephone, Pylon, Torches, Ultralove) |
| LAD-OUTLINE-01 outline | 67–90 % of the playable rectangle walkable (> 92 % = box); 0–24 % border void; every void pit < 40 cells dressed with a doodad within 3 cells |
| GEN-TER-* terrain quality | height std ≥ 1.3; doodads 5–25 per 100 playable cells with ≥ 15 types; 8 textures, more than one painted visibly |

Campaign maps use the same base geometry and terrain-quality floor, but sizes and symmetry are free.

## How the route, main and outline figures are measured (`tools/lib/sc2forge/lanes.py`)

- **Routes.** Ground distances from the two farthest start locations; the band where both distances agree within ±6 cells
  splits into one component per route across the midline. Each route's army path keeps to the middle of the lane
  (cost 1 + 6 / clearance²). Along that path, outside 40 cells around each start, the local width of every cell is the
  diameter of the largest disc that covers it. A route's width is the minimum along its path. Routes longer than
  1.15 × the shortest are ignored. Rocks count as open (they can be destroyed).
- **Main.** The walkable cells connected to the start location on its own cliff level; depth = distance to the edge.
  Flat doodad names: `FLAT_KEYS` (Decal, Trim, Logo, Splat, Curb ...).
- **Outline.** Walkable share of the playable rectangle; level-0 cells connected to the playable border; small inner
  void pits and the doodads near them.

Figures per pool map (2025 pool, widest central route / solid doodads in a main's build space / walkable share):
Incorporeal 8 / 0 / 0.80, Last Fantasy 10 / 0 / 0.87, Ley Lines 13 / 0 / 0.75, Magannatha 14 / 1 / 0.76,
Persephone 12 / 0 / 0.86, Pylon 11 / 0 / 0.76, Torches 14 / 0 / 0.79, Ultralove 10 / 0 / 0.69.
Rimegate LE (MOD-23, rejected): 6 / 23 / 0.73. To pass, its three central routes (Sluice ford, two tower lanes, all 6)
would need at least 8 and should be 10–12 wide, with the narrow stretch limited to a short deliberate choke.
