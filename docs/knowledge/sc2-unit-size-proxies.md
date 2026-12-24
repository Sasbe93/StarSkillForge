# Unit size proxies (Zergling-sized, Hydralisk-sized, Ultralisk-sized reference creatures)

Size references for size sheets of new StarCraft II unit models, so the stock models do not have to be extracted
again. The proxies are **own simple 2D side-view silhouettes** of reference creatures (PNG with transparency,
profile facing right). They are simplified look-alikes, not the stock models, and contain no model, mesh or texture
data: only the numbers below come from game data. The width of each silhouette is decorative.

| Proxy | Reference creature | Height | Radius | InnerRadius | Selection radius x scale | Model scale |
|---|---|---|---|---|---|---|
| Zergling | Zergling-sized reference creature: small, low six-legged critter with two raised scythe blades on the back and a small jawed head | 0.554 | 0.375 | - | ~0.340 | 0.77 |
| Hydralisk | Hydralisk-sized reference creature: upright serpentine body with a long tail stretched open backwards along the ground, horned hooded head, two forward scythe arms | 1.358 | 0.625 | 0.375 | ~0.428 | 0.75 |
| Ultralisk | Ultralisk-sized reference creature, a Zerg-like armoured mammoth stand-in: heavy mammoth-like quadruped in side view with a trunk-like snout, chitinous segmented carapace plates and spiky ridges over the back, two large curved blade-like tusks sweeping forward and up, thick armoured legs | 2.318 | 1.0 | 0.75 | ~1.000 | 0.85 |

- **Height**: top of the stock model above ground z = 0 in Stand, in world units, model scale applied. Each sprite is
  scaled so that its visible height (top of the visible pixels to the lowest foot) is exactly this height, with the
  lowest foot on the ground line.
- **Radius**: `UnitData` `Radius`. **InnerRadius**: `UnitData` `InnerRadius` (the Zergling has none).
- **Selection radius x scale**: actor `SelectionRadius` times model scale, **approx., not verified in game**.
- No footprints are included.

## Files
- `data/unit_size_proxies.json`: the values above and the sprite paths.
- `tools/sc2model/size_proxies/zergling_ref.png`, `hydralisk_ref.png`, `ultralisk_ref.png`: the sprites, PNG with
  alpha, cropped tight, at most 512 px tall.
- `tools/sc2model/size_proxies.py`: renders a PNG size sheet with plain Python and Pillow (no Blender needed) and
  checks the sprites and the data file (`check`: alpha present, transparent background, tight crop, size limits,
  heights).

## Placing a new model beside the proxies
1. **Same ground line**: put the new model with its feet on z = 0, like the sprites. Use its Stand pose.
2. **Same scale**: apply the new model's intended model scale (actor or `CModel` scale) so all heights are in world units.
3. **Order**: Zergling-sized, Hydralisk-sized, Ultralisk-sized reference creature, and the **new model on the far right**.
4. **Measuring bar** beside them with marks every **0.25** world units (whole units labelled).
5. **Selection ellipse** on the ground under each item (width = 2 x selection radius), and the selection circle and
   `Radius` of the new unit must match its chosen size. Mark selection values "approx., not verified in game".
6. Before building a new unit model, show the size sheet and ask which size it should have relative to the references.

With the script (new model exported as `.obj` with Z up, or `.glb`; GLB is read in its rest pose and converted from Y up):

```
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png --light
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png --model new_unit.obj \
    --model-name "New unit" --model-scale 1.0 --model-radius 0.5 --model-selection 0.45
```

`--light` draws the sheet on a light background, useful to check the sprite edges. The new model is drawn as a shaded
side view.

In an image editor or in Blender (image planes), place the three sprites and a side render of the new model on one
ground line at one scale. Size sheets and renders are not in-game proof.
