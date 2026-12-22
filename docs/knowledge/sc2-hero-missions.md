# SC2 no-base hero, infiltration and cave missions (library notes, 2026-12-09)

How Blizzard's StarCraft II missions with a small squad or one hero and no base look, measured with
`tools/measure_hero_missions.py` over the local campaign data (names and derived numbers only, nothing copied), and where
Hollin Reach (The Long Molt ch3) lies against them. Rules from these numbers: `MIS-HERO-01..09` (docs/rules/missions.md),
checks in `tools/checks/checks_hero.py`, limits in `tools/lib/sc2forge/heroshape.py`.

## Classification (read from the data, not from memory)
Each of the 51 scanned map entries is classified from its own data: placed or script-created town halls and workers for the
player, start minerals, resource nodes, enabled build abilities.
- **No-base hero/squad** (no hall, no worker, no economy, no build): Piercing the Shroud, Liberation Day (tutorial),
  Breakout, Ghost of a Chance, Belly of the Beast, Whispers of Doom, Back in the Saddle, Supreme. (With Friends Like
  These... has no terrain in the extract and is left out.)
- **No town hall, but resources or building**: The Evacuation, Cutthroat, The Dig, Harvest of Screams, Conviction.
- **Base/economy missions** (not used here): all others, including Media Blitz, Lab Rat, Infested, Domination (they all
  start with or build a hall).
- The 13 missions of the first two groups are the **reference set** (n = 13; the ratio rows use the 8 with start supply).

## Numbers (13 Blizzard missions; Hollin Reach for comparison)
| Measure | Min | Q1 | Median | Q3 | Max | Hollin Reach |
|---|---|---|---|---|---|---|
| Map cells (w x h) | 21,760 | 26,880 | 29,440 | 50,176 | 65,536 | 16,128 (144 x 112) |
| Outline straight share | 0 | .04 | .11 | .30 | .48 | .385 |
| Bounding-box fill | .39 | .70 | .74 | .77 | .96 | .90 |
| Walkable share of map | .17 | .24 | .35 | .47 | .65 | .48 |
| Corridor share (ground a 13-wide square does not fit) | .25 | .50 | .55 | .62 | .97 | .31 |
| Ground within 4 cells of a wall | .33 | .59 | .65 | .69 | .90 | .50 |
| Ramps / median ramp width w | 2 / 1.4 | 5 / 1.4 | 8 / 2.8 | 10 / 2.8 | 23 / 3.4 | 7 / 5.7 |
| Start units / start supply | 0 / 0 | 3 / 0 | 7 / 6 | 14 / 10 | 22 / 32 | 15 / 19 |
| Enemy units / supply on the map | 34 / 38 | 136 / 212 | 175 / 269 | 212 / 319 | 375 / 601 | 87 / 116-125 |
| Enemy supply / start supply (n = 8) | 6.3 (tutorial) | 14.5 | 28 | 39.5 | 190 (9.2 is the next lowest) | 6.1-6.6 |
| Enemy units per start unit | 4.9 | 12.8 | 22 | 48 | 375 | 5.8 |
| Transmissions | 19 | 35 | 49 | 67 | 116 | 49 |
| Primary / bonus objectives | 0 / 0 | 0 / 0 | 2 / 1 | 3 / 1 | 4 / 2 | 4 / 1 |
| Timers | 0 | 1 | 1 | 4 | 14 | 7 |
| Vision-reveal call sites | 6 | 17 | 22 | 35 | 49 | 3 |
| Ping call sites | 7 | 13 | 19 | 25 | 53 | 9-10 |
| Doodad types | 22 | 42 | 71 | 82 | 98 | 35 |
| Doodads per 1,000 cells | 22 | 31 | 38 | 49 | 114 | 44 |
| Squad growth (reinforcement units placed by script) | 0 | 0 | 0 | 6 | 15 | 2 |
| Revive or checkpoint hits | 0 | 0 | 0 | 7 | 28 | 0 |
All reference missions have an intro cinematic and all but one (Ghost of a Chance) an outro.

## Stealth presentation
- Blizzard shows detection with **props and units in the world**: alarm lights, searchlights (also destructible ones),
  security cameras, ship and lab alarms. Counted in the scanned campaign maps: 6 to 60 per stealth mission (AlarmLight 6-55,
  Searchlight 2-11, DestructibleSearchlight 2-11, cameras 1-3), most about 10.
- Detection has a world cue, a short state change (alert ping, line, sound) and often a destroyable source; **no
  Blizzard mission shows detection as a range ring** around a sensor. Hollin Reach's Watchlights are shown by rings
  (`range_ring`) and have no light or camera prop at all: 0 against Blizzard's 6-60.
- Objectives are announced by a vision reveal plus a ping: at least 6 reveals and 7 pings in every reference mission.

## Open plateau versus cave feel
Hero missions are narrow: half of the ground is corridor (median .55) and two thirds lies within 4 cells of a wall.
Caves are the extreme end: Belly of the Beast, Whispers of Doom and Back in the Saddle have .72-.90 of the ground near a
wall and .72-.97 corridor. Hollin Reach has .31 corridor and .50 near walls, with one 24-wide chamber holding 13 % of the
ground: it reads as a plateau with scattered guards, which the top-down render shows. Its ramps (median w 5.7) are
twice the Blizzard width, so levels are not separated by chokes either.

## Guard density, supply ratio, squad growth
- Enemy supply is 9 or more times the start supply in every reference mission except the Liberation Day tutorial (6.3);
  the median is 28. Hollin Reach: 116-125 enemy supply against 19 start supply = 6.1-6.6, below every non-tutorial value.
- Blizzard puts 136-212 enemy units on a 27k-50k cell map (median 175); Hollin Reach has 87 on 16k cells. Per unit of
  start force that is 5.8 against a median of 22. The squad can fight through guards; Blizzard's cannot.
- Squads in the reference set rarely grow (median 0 reinforcement units, Q3 6); the hero or squad stays small and the
  enemy is large. Hollin Reach's 2 reinforcements are in range; its start force of 19 supply is high for a squad that
  has to sneak.

## Where Hollin Reach is inside and outside the range
- **Inside**: map size (small but above the minimum), walkable share, doodad density per cell, transmissions, objective
  and timer counts, ping count, squad growth, start units.
- **Outside**: corridor share (.31 vs Q1 .50), wall proximity (.50 vs Q1 .59), outline straightness above Q3 (.385) and
  fill (.90), ramp width (5.7 vs max 3.4), enemy-to-start ratio (6.1 vs 9.2+), reveal call sites (3 vs 6+), stealth
  cue props (0 vs 6+), doodad types (35 vs Q1 42), no revive or checkpoint (0 hits; Blizzard median 0, so fine).

## Method notes and limits
- Blizzard extracts lack height maps and pathing: their shape numbers come from the cliff grid (2 x 2 cell blocks, f=1
  cliffs only, regions of 40+ blocks), ours from true walkable cells (levels, height steps, no-pathing paint). On the one map
  where both could be computed the two methods differ by .01-.03. Free areas of the reference maps are upper bounds.
- Supply per unit comes from the Blizzard UnitData food values; custom units count like their stock parent.
- Enemy counts include everything hostile and placed or created in the script, minus neutral and decor units.
- Cue props are matched by name (alarm, searchlight, camera, siren) in Objects, units and doodads.

## Corridor widths (MIS-HERO-13, 2x2-block method, added 2026-12-09)

Measured the same way on both sides: walkable ground in 2x2 blocks (a block counts when at least half its cells are
walkable; Blizzard's from the coarse cliff grid, ours from the true walk), widths = 2 x distance to the nearest wall along
the medial ridge. Before this, our cell-level walk was compared with block-level Blizzard numbers, which made the
tunnels of Hollin Reach v2 pass although they were far too narrow.

| Measure | Hollin Reach v2 | 13 Blizzard no-base missions | Check |
|---|---|---|---|
| ridge share 8+ wide | .16 | min .32, caves .40-.59 | FAIL < .32, WARN < .40 |
| ridge share 12+ wide | .05 | min .07 | FAIL < .07 |
| widest chamber | 14 | min 14.4 | FAIL < 14 |
| chambers 12+ wide per 1000 free cells | 2.3 | min about .85 | FAIL < .8 or fewer than 3 |
| longest narrow (< 8) run | 42 | max 42, median about 18 | WARN > 28, FAIL > 42 |
| width variation (CV) | .47 | min .38 | FAIL < .38 |
| ridge share 16+ wide | .00 | non-PtS max .34 | WARN > .30, FAIL > .40 |

Derived numbers only; no Blizzard map data is stored.
