# Unit size proxies (Zergling-sized, Hydralisk-sized, Ultralisk-sized reference creatures)

Size references for size sheets of new StarCraft II unit models, so the stock models do not have to be extracted
again. The proxies are **own simplified low-poly reference creatures**, built by hand from primitives (ellipsoids,
swept tubes, blades) in `tools/sc2model/size_proxies.py`. They are simplified look-alikes, not the stock models, and
contain no model, mesh or texture data: only the numbers below come from game data. Width and length of each
creature are decorative.

| Proxy | Reference creature | Height | Radius | InnerRadius | Selection radius x scale | Model scale |
|---|---|---|---|---|---|---|
| Zergling | Zergling-sized reference creature: small, low, forward-leaning six-legged critter with raised scythe blades on the back and a small jawed head | 0.554 | 0.375 | - | ~0.340 | 0.77 |
| Hydralisk | Hydralisk-sized reference creature: upright serpentine body rising from a coiled tail, broad hood with spines, two forward scythe arms | 1.358 | 0.625 | 0.375 | ~0.428 | 0.75 |
| Ultralisk | Ultralisk-sized reference creature: huge bulky beast on thick legs, low-slung armoured back plates, two large curved sickle tusks sweeping forward | 2.318 | 1.0 | 0.75 | ~1.000 | 0.85 |

- **Height**: top of the stock model above ground z = 0 in Stand, in world units, model scale applied. Each creature
  is scaled uniformly so that its highest point (blade tips, hood spines, back plates) is exactly this height.
- **Radius**: `UnitData` `Radius`. **InnerRadius**: `UnitData` `InnerRadius` (the Zergling has none).
- **Selection radius x scale**: actor `SelectionRadius` times model scale, **approx., not verified in game**.
- No footprints are included.

## Files
- `data/unit_size_proxies.json`: the values above.
- `tools/sc2model/size_proxies/zergling_proxy.obj`, `hydralisk_proxy.obj`, `ultralisk_proxy.obj`: the low-poly
  reference creatures for Blender size sheets. Axes: -Y forward, +Z up, feet at z = 0; 1 Blender unit = 1 world unit.
- `tools/sc2model/size_proxies/size_proxies_side.svg`: side view of the three creatures with measuring bar and ground ellipses.
- `tools/sc2model/size_proxies.py`: renders a PNG size sheet with plain Python and Pillow (no Blender needed),
  regenerates the OBJ/SVG files (`write-assets`) and checks that they match the data file (`check`).

## Placing a new model beside the proxies
1. **Same ground line**: put the proxies and the new model with their feet on z = 0. Use the Stand pose of the new model.
2. **Same scale**: apply the new model's intended model scale (actor or `CModel` scale) so all heights are in world units.
3. **Order**: Zergling-sized, Hydralisk-sized, Ultralisk-sized reference creature, and the **new model on the far right**.
4. **Measuring bar** beside them with marks every **0.25** world units (whole units labelled).
5. **Selection ellipse** on the ground under each item (width = 2 x selection radius), and the selection circle and
   `Radius` of the new unit must match its chosen size. Mark selection values "approx., not verified in game".
6. Before building a new unit model, show the size sheet and ask which size it should have relative to the references.

With the script (new model exported as `.obj` with Z up, or `.glb`; GLB is read in its rest pose and converted from Y up):

```
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png --three-quarter
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png --model new_unit.obj \
    --model-name "New unit" --model-scale 1.0 --model-radius 0.5 --model-selection 0.45
```

`--three-quarter` adds a smaller three-quarter row below the side view, for judging the shapes only.

In Blender: import the three OBJ proxies, import the new model next to them, and use an orthographic side or front
camera. Size sheets and renders are not in-game proof.
