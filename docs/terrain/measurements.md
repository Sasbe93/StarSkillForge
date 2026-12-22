# Ladder map measurements

Measured with `tools/sc2/measure_maps.py` on 25 Blizzard ladder maps (2017–2019 ladder packs, studied locally,
**not included** in this repo). Raw numbers: `data/ladder_measurements.json`. Own top-down renders: `img/`
(grey = playable cliff levels 1–3 with hill shading, dark = unplayable/level 0, blue = minerals, green = geysers,
red = start locations, white = Xel'Naga towers, orange = destructible rocks, magenta squares = ramp centres).

Method notes (approximations, stated honestly):
* cell level = minimum cliff level of its four vertices; "walkable" = level ≥ 1 and corner height spread ≤ 0.9
  (cliff edges jump 2.0 per level), minus mineral (2×1) and geyser (3×3) footprints. Doodad footprints are ignored.
* ground distances are 8-connected shortest paths on that grid, in cells, hall centre to hall centre.
* non-start hall spots are estimated (best fit to the resource arc with the 3-cell no-build gap).

| Metric | min | p10 | median | p90 | max |
|---|---|---|---|---|---|
| width × height (cells) | 152×128 | 168×147 | 176×176 | 200×192 | 216×216 |
| playable cells | 16 800 | 17 664 | 20 672 | 22 034 | 23 712 |
| walkable cliff levels used | 2 | 3 | 3 | 3 | 3 |
| largest single level share of playable area | 0.34 | 0.39 | 0.49 | 0.68 | 0.77 |
| unwalkable share inside playable area | 0.10 | 0.12 | 0.25 | 0.28 | 0.33 |
| ramps | 4 | 17 | 20 | 31 | 36 |
| height std. dev. (playable) | 1.32 | 1.49 | 3.43 | 4.33 | 8.55 |
| doodads per 100 playable cells | 4.8 | 7.1 | 10.8 | 17.0 | 26.5 |
| distinct doodad types | 17 | 35 | 47 | 69 | 106 |
| terrain textures in the set | 8 | 8 | 8 | 8 | 16 |
| bases (incl. mains) | 12 | 14 | 16 | 18 | 18 |
| destructible rocks | 0 | 2 | 4 | 8 | 8 |
| Xel'Naga towers | 0 | 0 | 0 | 2 | 2 |
| main → main ground distance | 131 | 168 | 182 | 196 | 213 |
| main → natural ground distance | 24.7 | 27.7 | 31.2 | 34.4 | 41.3 |
| main → third ground distance | 41.1 | 49.5 | 57.1 | 64.3 | 69.7 |

Base geometry (all bases): mineral field centre to hall centre 6.0–8.6 (p5 6.5, median 7.8, p95 8.6);
geyser centre to hall centre 7.0–8.9 (median 7.6). 92 % of bases are standard 8 minerals + 2 geysers
(the rest are rich/reduced bases). Mineral fields are split half "full" / half "750" variants.
Symmetry: 21 rotational (point-symmetric around the playable centre), 3 mirror, 1 other.
In 48 of 48 measured starts the main sits on a higher cliff level than its natural.

See `base-layout.md` for the standard resource arc and `../ladder-map-design.md` for the derived rules.
