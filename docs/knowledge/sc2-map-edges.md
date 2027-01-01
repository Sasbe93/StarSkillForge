# SC2 playable outline, map edges and out-of-bounds terrain

Derived statistics only (no map data). Sources, measured locally with static scripts: the terrain files of the Blizzard
campaign missions (48 regular missions; tutorials, arcade and story rooms excluded) and 25 current ladder pool maps.
Campaign maps ship only `t3Terrain.xml` and the object lists, so outline measures use the cliff-cell grid
(2x2-cell blocks that carry cliff geometry): outer region = cliff-free blocks connected to the map border; inner region =
the largest remaining component. Our maps are measured the same way (`tools/lib/sc2forge/edges.py`).
Triggered by owner feedback on The Molt (2026-12-09): box outline, clumps on the wall, black stair-step and flat band
outside, black strip along the bottom edge.

## Outline of the playable area (campaign, 48 missions)
| Measure | median | p90 | max |
|---|---|---|---|
| inner share of the map | 0.70 | 0.84 | |
| fill of the bounding box | 0.74 | 0.87 | 0.96 |
| straightness (share of boundary blocks on straight horizontal, vertical or 45-degree runs of 8+ blocks) | 0.17 | 0.53 | 0.75 |
| solidity (area / convex hull) | 0.86 | 0.96 | |
All 48 campaign missions have an outer ring. Ladder maps with a ring reach straightness up to 0.88 (fill 0.95); some
ladder maps have no outer ring and are judged by the lane check instead.
Ours before this change: The Molt 0.99 / fill 0.98, Kessel's Rest 0.87 / 0.92, Rimegate 0.99 / 0.99.
Rules: `GEN-EDGE-01`, check `playable_outline` (missions FAIL above 0.80 straight or without a ring; ladder FAIL above
0.92 straight and 0.90 fill). Helper: `MapProject.shape_outline` / `LadderProject.shape_outline` (symmetric).

## Outside the outline
- Ladder: unwalkable border regions are mostly lower than the playable ground (20 of 25 maps), 0 mostly higher.
  Out-of-bounds share of the map: median 0.17 of the playable area. Height spread of the out-of-bounds ground is
  typically 1-5; flat and bare cases (spread <= 0.41, < 0.1 doodads per 100 cells) are only space or platform maps.
- Campaign: doodads outside the outer ring on 32 of 48 maps at 0.5+ per 100 cells (median 1.36, p10 0.15, p90 5.78);
  inside the map the median is 5.2. Outside categories (maps with 10+ in a category): rock/cliff 27, plants 18,
  structures 12, space/sky 7, water 5, lava/chasm 3. Names and counts: `tools/lib/sc2forge/data/edge_doodads.json`.
- Large doodads on the wall band (within 3 cells of the unpathable region at the border): ladder pool maps have at most
  4 in one tight clump (except curtain/force-field/cliff-doodad sets, which are made for edges); wall variety: 9-53
  types, top type 9-62 %.
- Playable-bounds margins in Blizzard ladder maps: median left 18, bottom 10, right 18, top 22 (minimum 8 / 4 / 8 / 8).
  Ours were 8 on all sides.
- Steep slopes without a cliff mesh (more than 1.2 height within one cell) do not occur in our maps.
Rules: `GEN-EDGE-02` (check `oob_terrain`: height spread >= 0.8 AND >= 1.8 doodads per 100 cells outside - richer than the Blizzard median, `dress_edges` defaults to 2.6 per 100 - no empty
texture slot, at least 4 / 8 cells of terrain to the map edge), `GEN-EDGE-03` (check `edge_doodads`: at most 4 large
non-edge doodads in a tight clump on the wall, at least 5 types and none above 60 % outside). Helpers:
`MapProject.dress_edges`, `MapProject.decorate` (no large doodads within 3.5 cells of the wall).

## What the screenshot of The Molt shows, and what the data says
Owner screenshot (right edge): dark thorn-vine clusters and a cube-like rock pile on the wall, a black stair-stepped
area directly beyond the playable boundary, then a pale flat stretched band to the map edge, then black; in game a
black strip along the bottom edge. Findings from the files of the built map:
- The playable bounds lie inside a uniform field of cliff level 0 (no level jump across the bounds on any side), while
  Blizzard ladder maps have a level jump across 6-55 % of the bound lines. Our out-of-bounds ground is perfectly flat
  (height spread 0.3) with no doodads and one dominant texture layer (72 %): the "pale flat band".
- Cliff cells between level 0 and level 3 (131 in The Molt, 16 % of its cliff cells) exist on Blizzard maps too
  (up to 28 %), so deep cliffs alone do not explain black cells. The 2x2 cliff cell shapes pass `cliff_cell_defects`.
- Texture masks, cell flags and heightmap sizes match the map size; no empty texture slots.
- NOT proven: the cause of the black stair-step and of the bottom strip. Candidates left: the stepped cliff cells along
  a diagonal outline edge and the vertex-colour file `t3VertCol`, which we write as constant white (255) while Blizzard
  files vary. Only the editor or the game can confirm; the checks above cover the measurable correlates.
