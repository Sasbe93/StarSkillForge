# Terrain encoding (measured on editor-saved maps)

Grids: vertices `(w+1) x (h+1)`; cells `w x h`; cliff cells `w/2 x h/2` (each owns 2x2 cells).

## t3HeightMap (`HMAP` v101, 32-byte header, 6 bytes per vertex)
Three u16 per vertex, each dequantized `v * quantizeScale - quantizeBias` (both from `t3Terrain.xml`):
1. fine ground height, about `standardHeight` (8.0) on normal ground; lower in sunken areas;
2. cliff height offset: `(level - 1) * 2` - level 1 = 0, level 2 = 2, level 3 = 4; level 0 = -8; ramp vertices take
   values in between;
3. cliff level of the vertex: 0 (unwalkable low ground / abyss), 1, 2, 3 (ladder maps use 0-3).
Final ground height = field 1 + field 2. Measured: Acropolis level 1 = 7.99, level 2 = 9.99, level 3 = 11.99.

## t3Terrain.xml (`<terrain version="114">`, newer editors write 115)
- `<heightMap tileSet= dim="w+1 h+1">`, `<cliffSetList>` (cliff set id, e.g. `MarSaraCliff0`), `<vertData>` with
  quantize values, `<masks>`, `<textureSetList>`, `<textureList num="64">`, `<blockTextureSetList>`.
- `<rampList>`: one `<ramp dir hi lo leftLo leftHi rightLo rightHi base mid cid ...>` per ramp; `dir` 1-8, `hi`/`lo`
  cliff levels.
- `<cliffCellList num="(w/2)*(h/2)" numOccupied=N>` with `<cc i f cid cvar>`: index into the cliff-cell grid
  (row-major, `w/2` per row), flag, cliff set index, variation. Measured on Acropolis and Battle on the Boardwalk:
  every cliff cell whose 3x3 vertex levels differ is listed with `f="1"` (cliff) or `f="2"` (ramp/transition);
  uniform cells are either absent or listed with `f="0"` (painted cliff set). The library writes `f=1` for cliff
  cells and `f=2` for ramp cells. That the editor builds identical cliff meshes from this is **unverified**.
- `<rampList num=N>`: on all 25 measured ladder maps ramps are diagonal: `dir` 4 (uphill towards -x,-y), 5 (+x,-y),
  6 (-x,+y), 7 (+x,+y); 0-3 (axis-aligned) appear only a few times. `base`/`mid` carry the ramp frame
  (`u` = uphill unit vector, `r` across, `c` centre, `w` width 1.4-8.5, mostly 4.24; measured walkable width on the 2025 pool: w 1.414 = 4.0 (every main ramp), 2.83 = 6.32, 4.24 = 8.94, 5.66 = 11.66; the library carve gives 4.0 / 6.0 / 6.32 / 8.0, so only 1.414 and 2.83 match Blizzard closely), `leftLo`/`rightLo` the two
  low cliff-end pieces. In the height map a ramp is a gradual `f1` from the low to the high level over about
  5.7 cells; ramp vertices keep the low level until the top.

## Sync files
- `t3SyncHeightMap` (`SMAP` v102, 64-byte header, 4 bytes per vertex): `(cliff level << 16) | int16(height * 256)`.
  The level part matches the height map on 100 % of vertices of Acropolis and Kairos Junction.
- `t3SyncCliffLevel` (`CLIF` v100, 32-byte header, u16 per cell): `max(0, 64 + 32 * f1)` of the cell's lower-left
  vertex (level 1 = 64, 2 = 128, 3 = 192, ramps in between). Matches 90-95 %; the rest is editor smoothing.
- Both are what the game simulation uses; the editor regenerates them on save.
- `t3CellFlags` (`LFCT` v102, 32-byte header with width and height at bytes 24-31, one byte per cell; values 0-4,
  meaning not decoded - the library writes 2, and 3 on cliff cells), `t3SyncTextureInfo` (`RTXT` v101, name table + 8 bytes per cell),
  `t3TextureMasks` (`MASK` v102, 8 layers of 4-bit weights, 8 samples per cell, 64x64 tiles), `t3VertCol` (`VTCL`),
  `t3Water`, `t3HardTile`, `t3FluffDoodad` (empty headers are valid).

## Quantization
`quantizeScale`/`quantizeBias` differ per map. Ladder maps use about 2.746e-4 / 9.003 (range -9 to +9), which holds
level 0 (`f1 = -8`) and level 3 (`f1 = 4`); the pysc2 templates use 1.526e-4 / 1.0 (range -1 to 9), too small for
cliffs. The library writes the ladder values.

## Rules measured on 34 Blizzard maps (v2)
- **Cliff vertex rule.** Cliff levels are set per cliff cell (2x2 cells, 3x3 vertices). The corner vertices carry the
  cell levels; inside the cell each edge midpoint takes the *maximum* of its two corners and the centre vertex the
  *second-highest* of the four corners. Patterns (rows top to bottom): straight edge `111/111/000`, outer corner
  `110/100/000`, inner corner `111/111/110`. This matches 84-97 % of Blizzard cliff cells (the check fails above 30 % mismatch; the minimum rule gives 100 %) (the rest are hand-made
  notches and ramp shoulders); taking the minimum inverts the shapes and renders black stepped holes in editor and game.
- **blockTextureSetList** has one entry per 8x8 cells: `(w/8) * (h/8)` (256 on a 128x128 map).
- **cliffCellList** has `(w/2) * (h/2)` entries.
- **t3TextureMasks:** the eight 4-bit weights of each pixel sum to exactly 15 on every Blizzard map.
- **CellAttribute_\*** painted layers: u32 header `w * h * 8`, then one byte per cell (file size `w * h + 4`). Blizzard
  maps use only the names Pnp, Pnb, Cda, Pcl, Pde, Vsh. A layer copied from a 64x64 template keeps the header 0x8000
  and paints only the first 4096 cells - on a 128-wide map the bottom 32 rows (the dark, unbuildable strip of
  Dustfall Relay v1). The forge writes only `CellAttribute_Pnp` (no-pathing, `Terrain.paint_no_pathing`, `MapProject.wall_off_unreachable`): 255 on every painted cell, row 0 = y 0 (orientation confirmed by doodad positions on three ladder maps: 54 %, 50 %, 39 % of doodad centres on painted cells versus 15-35 % flipped).
- **Ramp sides (GEN-TER-10).** Every measured rampList entry spans exactly one level (488 of 2-1, 58 of 3-2). On the ramp
  surface the vertices keep the LOW cliff level while the cliff offset rises (e.g. level 1 with offsets 0.25 ... 1.75);
  a walkable vertex never has an offset at or above the next level's offset (0 of about 927,000 vertices on 34 maps).
  Cliff cells beside ramps follow the same shapes as any cliff: a lone spike or notch (an edge midpoint outside the
  range of its two corners, or a centre outside the range of the four corners) occurs only 22 times in 34 maps.
  Jumps of 2 or 3 levels between neighbouring vertices are normal (3859 vertex pairs with a 3-level jump on 21 maps);
  they are encoded with the same cliff vertex rule, so they are not an error by themselves.
  The forge's old ramp carve overwrote single vertices inside a rectangle and left both defects (Dustfall Relay v2:
  37 cells, black squares in a staircase beside its ramps). Ramps are now cut on whole cliff-cell corners and the
  vertex levels are derived with the cliff vertex rule; `Terrain.files()` refuses terrain with such cells.

- **Ramp template (GEN-TER-13, measured after Rimegate LE).** The GEN-TER-10 carve was still wrong. All 729
  diagonal ramps of 33 Blizzard ladder maps share one exact template. In ramp coordinates (u = sx*dx + sy*dy uphill,
  v = sx*dx - sy*dy across, one step per vertex, V = 2n for rampList w = n * 1.414):
  * w is always n * 1.414 with n = 1..6; the mid centre lies on odd/odd vertices for odd n (1.414, 4.24, 7.07) and on
    even/even vertices for even n (2.83, 5.66, 8.49);
  * leftLo/rightLo low cliff pieces sit at mid -/+ w * r, base at mid + 2 * (sx, sy) (2916 of 2916 pieces reproduced;
    the forge's old offset w/2 + 2.12 was fitted on one 4.24 ramp and put the pieces of 1.414 and 2.83 ramps 1.4 and
    0.7 cells off);
  * slope |u| <= 3, |v| <= V: low level, offset raised by (u + 4) / 8 of the level step; the vertex at u = 4 is already
    the high level (the old cap at high - 0.25 made several 7/8 vertices in a row, which no Blizzard ramp has);
  * gutters |u| <= 3, |v| > V, (|v| - V) + |u| <= 4: low level, plain offset. The plateau touches the slope only across
    its top edge, never from the side (the old carve cut the slope into the plateau);
  * foot -6 <= u <= -4 and top 4 <= u <= 6 for |v| <= V: low / high level.
  Every position above agrees on 100 % of the 729 ramps (only the outer rim u = +-6 differs on one Automaton ramp, so
  the check skips it). Ramp cells do not follow the cliff vertex rule. `Terrain.ramp()` snaps width and centre,
  `Terrain.grids()` stamps the template (sc2forge.terrain.ramp_template), `ramp_template` checks it. Blizzard maps
  also carry 2-76 hand-made slope vertices outside any diagonal ramp on 25 of 33 maps, so stray slope vertices only
  warn on foreign maps and fail on forge maps. Blizzard's Simple64 test map (not a ladder map) has an older ramp shape
  and fails. Rimegate LE fails on all 18 ramps; a scratch rebuild with the fixed library passes, and every 3x3 vertex
  window of its ramp cells occurs on Blizzard maps (before: 26 of 28 window shapes never occur on any Blizzard map).
  **Talematros Steps and Dustfall Relay (v1, v2) were built with the same flawed ramps; they are not rebuilt.**
- **t3CellFlags (GEN-TER-14).** Bit 1 is set on all four cells of every non-ramp cliff cell on Blizzard maps (98.7-100 %).
  **Ramp cells (GEN-TER-15, measured after Kessel's Rest):** inside cliff cells with f=2 the flag value 1 is set
  only on the three outer 2x2 cliff cells around each side piece centre (leftLo = mid - n*(sy, -sx), rightLo =
  mid + n*(sy, -sx)); the cliff cell pointing to the ramp centre is left out, and every other ramp cell carries 2 only.
  This rule matches 98.5-100 % of ramp cells on all 33 Blizzard ladder maps (31 maps exactly; 5 maps differ on 32
  cells each, hand-edited ramps). The forge used to set value 1 on every cell whose four corner levels differ, which
  put a one-cell diagonal staircase of flagged cells along the top edge of every ramp and missed the side cells:
  Kessel's Rest showed black diagonal staircases on every ramp in editor and game. Heights, rampList and cliffCellList
  were already identical to Blizzard's; only this file differed. Checked by `ramp_cell_flags`.

**Ramp widths and unreachable ground on the 2025 pool (checks `ramp_widths`, `unreachable_ground`).** Every main ramp
of all eight maps measures 4.0 (14 cells). Five maps (Incorporeal, Magannatha, Pylon, Torches, Ultralove) have every
ramp paired with a symmetric partner of the same width and cell count and every unreachable pocket paired; Persephone
has two small edge ramps differing by one or two cells (4.00/13 vs 6.00/15), Ley Lines one ramp of 45 vs 42 cells,
and Last Fantasy is not point-symmetric around its starts. Unreachable walkable pockets are normal on Blizzard maps
(decorative mesas up to ~1500 cells, 12-cell gaps behind mineral lines) because painted pathing hides them; none holds
an object. Foreign maps therefore only warn; forge ladder maps must pass exactly.
