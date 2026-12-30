# Composing from stock models without imports (quality standard)

Rule ids: `GEN-COMPOSE-01`..`09` (`docs/rules/general.md`). Skill: `skills/sc2-custom-models/SKILL.md`, sections "Composed models" and "Kitbashing from in-game models".

Applies when a new unit or building look is built **only in the editor from stock StarCraft II models, with nothing imported**: a host model plus attached stock models or doodads, shaped with scale, rotation, local offset, tint, opacity and animation messages.

Proof level: derived from static data checks and Blender previews of composed units and buildings. Not verified in the StarCraft II Editor or in game.

## 1. What the editor can and cannot change

- Actor operations (scale, tint, opacity, position, rotation, model swap) act on the **whole model**. A single body part of a stock model cannot be enlarged, shrunk or hidden by editor data (`GEN-COMPOSE-01`).
- Editing single parts (deleting geometry, resizing bones, merging meshes) changes the model file, so the result is an **imported** model. When the task requires stock models only, do not do this; use the workarounds and state what they cannot achieve.
- Workarounds without imports:
  - **hide** unwanted parts **below the terrain** (the ground occludes everything under it, as with burrowed units) or **inside or behind another part** of the composition;
  - **attach** a wanted part (head, claw, spine, carapace) on an attach point of the host;
  - **scale** whole models, per axis if needed (for example stretch one axis to make a dome taller).
- Limits of hiding parts (`GEN-COMPOSE-02`):
  - at **cliff edges, ramps or terrain height changes** hidden parts can show;
  - **Walk, Attack, Birth, Death or breathing** can push hidden parts out through the cover; review every animation and prefer calm poses for hidden parts;
  - **shadow and selection bounds follow the whole model**, including hidden geometry; check the shadow and set the radii to the visible footprint.
- Verified editor-only part control (`GEN-COMPOSE-02`):
  - no stock actor message targets a single bone or region; SetVisibility, SetOpacity, SetScale, ModelSwap, TextureSelect*, ModelMaterialApply, AnimSetPaused and AnimSetTime act on the whole actor;
  - a custom `CModel` can give one texture of a stock model its own slot (`TextureDeclares`) and swap only that texture; this **recolours** a part but does **not hide** it when the part's material is opaque (no alpha blend/test): a transparent replacement texture then shows as solid team colour, because opaque diffuse alpha drives team colour;
  - `TextureSelectByMatch` fills a slot with the matching texture of another slot (for example a normal map); it does not search and replace a named texture;
  - a part disappears without import only if the stock model already has an animation that hides it (for example a cover or deploy animation that removes a shield); check the model's sequences and visibility tracks before promising it;
  - before claiming a part can or cannot be hidden, check the model's regions, materials (blend mode, alpha test) and sequences; say "only partly possible" and show alternatives (use the host's own moving parts, a whole other stock model, or an imported part).
- When a stock part must be isolated anyway, cut it into its **own small imported .m3** (only its geometry, the bones driving it, its material and a looping animation) and attach it by actor; reference the stock texture path instead of importing the texture when it already ships with a loaded dependency.
- Mirroring an attachment with a negative actor scale is risky when its material is **single-sided** (backface culling and normals flip). Check the material's two-sided flag; if single-sided, build a separate right-side model from the source's own right part and state the extra size.

## 2. Choosing the host and the parts

- Show **2-3 concepts with images** and let the user choose before building the full version. Agree the target size first (for units with a size sheet, see `skills/sc2-model-building/SKILL.md`).
- **List the host's animation sequences before choosing it** (`GEN-COMPOSE-03`). The host decides which animations exist: a host without Burrow/Unburrow cannot burrow, and some hosts lack Attack or Death. Pick a host that covers every animation the unit needs.
- List the host's **attach points**. Attachments go on named attach points, not on arbitrary bones.
- Doodad models used as body parts are often **much larger than units** and need small scales (for example 0.2-0.3). Measure each part instead of guessing.
- A stock part used as a substitute for a missing feature (for example curved spiked growths instead of wings) is named as a substitute in the delivery notes.
- A **whole stock unit or doodad laid over the host** as an overlay clips through the host body; it does not read as a clean single part.

## 3. Attachment and animation (`GEN-COMPOSE-04`)

- **Left and right attach points of a stock rig can have different rotations** (for example weapon left vs weapon right). Mirrored parts need a **per-side rotation**, and both sides are checked in front, side and three-quarter views.
- Attached parts move **rigidly with their attach point**. Parts attached to `Ref_Origin` do not follow body bones, so during Walk, Attack or Burrow they can look detached or floating. Attach parts to a point that moves with the body part they belong to, and review the animations, not only Stand.
- Asymmetric stock parts cannot always be mirrored (negative scale can invert normals); check the left and right silhouettes.
- Keep the host at scale 1 where possible so children inherit no unintended scale; otherwise account for the inherited scale and offsets.

## 4. Size, radii and data (`GEN-COMPOSE-05`)

- Measure the **true in-game height**: model bounds times the `CModel` scale. Report the **top above the ground** separately from the bounding-box height, because bounds that reach below the ground make the box taller than the visible height.
- Compare units on a **size sheet** with the stock reference units (Zerg: Zergling, Roach, Hydralisk, Ultralisk; size proxies in `sc2-unit-size-proxies.md`) and a measuring bar. Added parts that rise above the host change the height; measure the composed result, not the host alone.
- **Selection radius, unit radius, shadow radius, footprint and health-bar offset** match the visible size and footprint.
- **Stock model data may redirect a model to a newer variant** (for example `*Ex1.m3`, `*Ex2.m3`) with its own scale. Verify that the referenced path exists and loads in the current client, and record which variant and scale the composition uses.
- **Portraits do not inherit the world-model tint**; a tinted or composed world model keeps a stock portrait unless a fitting portrait is chosen. Say so in the delivery.
- Confirm that the map archive contains **no imported files** (no `.m3`, `.dds`, `.m3a` or audio).

## 5. Look: a new creature, not a stock unit with parts glued on (`GEN-COMPOSE-06`)

- A clearly recognisable stock unit with parts stuck on reads as **"that unit with stuff glued on"**, not as a new creature. The **silhouette** must read as a new creature from the game camera.
- Parts must look **grown in**: hide seams and part bases under the body, under another part or under the ground, so parts emerge from the body instead of sitting on it.
- A **fan of spikes with a membrane** reads as sails or wings. Choose a part whose shape matches the intended feature.
- Spikes, limbs and growths **point in the intended direction**; check front, side, three-quarter and top views for parts that point forward or backward when they should point sideways.
- Tint alone does not make an overgrowth or a new material.
- Defining poses or features of the concept (for example a contracted rest pose) are present; missing ones are listed honestly.

## 6. Buildings composed from stock models (`GEN-COMPOSE-07`)

- Compare the building with **the most similar stock building of its race** (one comparison image, not a lineup of all race buildings) in **every phase**: construction, stand/idle, death and decay, from the game camera.
- An intentional variant of a known stock unit or building keeps the namesake's silhouette and uses that namesake's stock model. Render it side by side with the stock namesake and its siblings; siblings must be distinguishable at a glance (GEN-COMPOSE-10).
- Use the race's **stock construction sequence** (for Zerg the stock Zerg build cocoon) and keep finished parts hidden until construction finishes, so no parts float in the cocoon.
- If the placement ghost must show the finished look, set the building actor's `PlacementModel` to a merged model of the finished host and its visible parts (GEN-COMPOSE-11). Attached actor parts are not included automatically. Use a licensed imported model; an import-free build documents how its stock placement ghost differs.
- Building-to-building morphs also show a cocoon or morph animation until they finish, never an instant model swap (GEN-MORPH-03).
- Use a **real stock death model** of a similar building instead of a pure fade, followed by the stock **decay** of the remains; parts may sink or play their own death sequence; clean up attachments on death (`ActorOrphan -> Destroy`). If only a fade is possible, say so.
- Check the **height** against comparable stock buildings of the same race.
- Match **colour saturation** to the stock buildings; strong tints look out of place.
- Give the building **organic mass in the centre** and a material that reads as the race's material (Zerg: chitin and flesh, not rubble or rock).
- Ground under a Zerg building needs **creep and organic overlays**; keep the intended ground feature visible.
- Terrain-material doodads (for example ground cracks) sample the map terrain; their contrast is only visible in game.

## 7. Proof (`GEN-COMPOSE-08`)

- Static checks and Blender renders are **not** proof that the composition works in the editor or in game. The delivery says so and lists open points (attachment behaviour, shadows, terrain materials, model paths).

## 8. Checklist (`GEN-COMPOSE-09`)

- [ ] Concepts with images shown; user chose; target size agreed.
- [ ] Nothing imported: the archive contains no model, texture or audio files.
- [ ] Host animation list checked against every needed animation (Stand, Walk, Attack, Death, Burrow/Unburrow, Birth).
- [ ] Host attach points listed; parts on named attach points that move with the right body part.
- [ ] Left/right parts checked for asymmetric attach-point rotations; both sides match.
- [ ] Animations reviewed (Walk, Attack, Death, Burrow), not only Stand; no detached or floating parts; hidden parts stay hidden.
- [ ] Hidden parts: cliff edges and ramps considered; shadow checked.
- [ ] True height measured (top above ground, bounds times scale); size sheet with stock units; radii, selection circle, footprint and health bar match.
- [ ] Referenced stock model paths verified for the current client (variant redirects).
- [ ] Portrait vs world-model tint noted.
- [ ] Silhouette reads as a new creature; seams hidden; parts look grown in; spike and limb directions consistent; no sail or wing misread.
- [ ] Buildings: one comparison with the most similar stock race building in construction, stand, death and decay; stock construction sequence; real stock death model; height, saturation, centre mass, material read, creep and organic ground.
- [ ] Buildings: placement ghost compared in game with the finished building; where it must show the finished look, PlacementModel is a merged model of all visible parts (GEN-COMPOSE-11).
- [ ] Delivery states that checks are static and previews are Blender renders, not editor or in-game tests.

- When a composed model burrows, keep a compact part visible above the ground without isolated protruding attachments
  (GEN-MODEL-BURROW-01). Review every mode-switch animation and its held pose: symmetric composed models change
  symmetrically, and both wings fold symmetrically against the back, unless the design note explains the asymmetry
  (GEN-MODEL-SYMMETRY-01).
