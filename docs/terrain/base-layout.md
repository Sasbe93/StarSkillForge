# Standard base layout (measured)

Every measured main uses the same arc, rotated/mirrored per corner. Offsets are resource centre minus hall centre
(hall centre on an x.5 grid, minerals at x.5/x.0 because they are 2×1):

```
minerals: (-7.5,1) (-6.5,0) (-6.5,2) (-6.5,4) (-5.5,5) (-4.5,6) (-1.5,6..7) (-0.5,7..6)
geysers : (-7,-3) (3,7)
```

Rules derived:
* 8 mineral fields, alternating full and 750 variants, in one arc around one quarter of the hall.
* 2 geysers at the two ends of the arc, 7.0–7.6 cells from the hall centre.
* At least a 3-cell gap between the hall footprint (5×5) and every resource footprint (engine no-build rule).
* No doodad, cliff or ramp inside the resource footprints or the mining area between arc and hall.
* `sc2forge.layout.standard_base(hall, facing)` reproduces this arc; `check_base_layout` verifies the distances.

## Computer mains in missions: plateau size

Plan every computer main plateau in the layout **before** building or decorating. It must be large enough that the finished map passes `enemy_base_space` (MIS-BASE-01): at least 120 free build cells within 14 cells of the computer town hall, on its level, after buildings, resources, mineral-line gaps and non-flat doodads (Blizzard pool mains: min 96, p10 146, median 216). Kessel's Rest planned its Redline main plateau small and had only 64 free cells. Keep solid decoration at the rim of the plateau, not inside the build space, and do not let cliffs, ramps or unpathable edges cut into the 14-cell disk around the hall.
