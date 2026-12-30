# StarCraft II M3 Model & Animation Design Guide

Practical rules and pitfalls distilled from building and validating custom StarCraft II `.m3` unit and portrait models in Blender (`m3studio` / `m3io`).

> Static checks (M3 section validation, facing/visibility checks, Blender re-import, and rendered review sheets) catch structural and visual defects early, but are **not** in-game proof. Final verification always requires loading the exported `.m3` in the StarCraft II Editor and testing in-game.

---

## 1. Coordinate System & Facing Convention

- **Forward is `-Y`** in SC2 M3 space (`Ref_Head.y < 0`, tail/back `y > 0`, left is `+X`, right is `-X`, up is `+Z`, feet rest at `z = 0.0`).
- Always verify facing both statically (`tools/sc2model/facing_check.py`) and visually on ortho side/front/3/4 sheets. A model facing `+Y` will walk backwards in-game.
- Keep thin surfaces (such as Zerg wing membranes) **two-sided** (`TWO_SIDED` material flag) so top-down SC2 cameras never backface-cull them.

## 2. Dynamic Team Colour & Disintegrate Alpha Fade

- For standard units with dynamic player colour, keep the M3 standard material `blend_mode = OPAQUE` and set `layer_diff.color_channels = 'ARGB'`.
  - In SC2, an opaque material interprets the diffuse alpha channel as the **team-colour mask** (`0` = full team colour, `255` = untinted).
  - Switching the unit material to alpha-blend or alpha-test turns diffuse alpha into opacity and breaks team colour (or hides painted plates).
- Therefore, for **`Death Disintegrate`** alpha fades, keep the M3 material `OPAQUE` and drive the fade via SC2's native `CActorModel` message `SetOpacity 0.0 1.4` on `DeathArray[Disintegrate]` (or use a dedicated `layer_alpha1` cutout mask only when a custom dissolve texture is required).

## 3. Official SC2 Animation Tokens

`m3studio` validates every space-separated word in an animation group name against SC2's `bl_enum.anim_tokens`. Invalid tokens can prevent SC2 from matching the sequence.

- Use **`Death Electrocute`** (not `Death Electric`).
- `Acid` is not a core animation token in `bl_enum.anim_tokens`; export acid-melt deaths as **`Death Alternate`** and map `DeathArray[Acid]` to `AnimProps="Death,Alternate"`.
- Standard verified tokens for full-featured melee/mobile units:
  - Core: `Stand`, `Stand 01`, `Stand 02`, `Walk`, `Walk Spell`, `Attack`, `Attack 01`, `Attack 02`, `Spell`, `Dance`, `Birth`.
  - Burrow: `Burrow`, `Stand Burrow`, `Unburrow` (the burrowed unit stays partly visible, GEN-MODEL-BURROW-01).
  - Cliff jump: `Jump Start`, `Jump`, `Jump End`, plus **`Death Jump`** for midair deaths.
  - Deaths: `Death`, `Death 01` (e.g. Eviscerate/halving), `Death Fire`, `Death Electrocute`, `Death Freeze`, `Death Blast`, `Death Disintegrate`, `Death Alternate` (Acid), `Death Squish`, `Death Jump`.

## 4. Pose Continuity & Seamless Joins

- **Ground sequences** (`Stand 01/02`, `Attack*`, `Spell`, `Dance`, ground `Death*`) must match `Stand` frame 0 with **`0.000000` vertex distance** at frame 0.
- Non-death one-shots (`Spell`, `Attack*`) and loops (`Stand`, `Stand 01`, `Stand 02`, `Stand Burrow`, `Walk`, `Dance`) must also return to their join/loop pose with `0.000000` difference at the final frame.
- Numbered variants such as `Stand 01` and `Stand 02` are looping idle variants, not one-shots: clear bit 0 of `SEQS.flags`
  (`flags & 0x1 == 0`). For example, stock Zergling `Stand 01` and Hydralisk `Stand 02` loop.
- **Midair deaths (`Death Jump`)** must join **`Jump` frame 0** (at airborne jump height, e.g. `min_z > 0.4`), **not** `Stand` frame 0 — otherwise the unit teleports to the ground for one frame before falling.
- **Split-rig synchronization**: If a rig uses a split-waist bone (e.g. `LowerPelvis` alongside `Bone_000` for an Eviscerate halving death), synchronize `LowerPelvis.matrix = Bone_000.matrix` on every frame of every non-halving animation so the waist seam stays invisible.

### Visible burrow poses (GEN-MODEL-BURROW-01)

Do not sink a burrowed unit entirely below `z = 0`. The burrowed pose hides most of the body but leaves a compact,
recognisable part above the ground, as stock units do.

- Measure the skinned vertices of the exported `.m3`. Aim for roughly **20-35% of vertices above `z = 0`** and a highest
  point of roughly **+0.15 to +0.4**. These values are guidance: stock Roach `Stand Burrow` has about 34% above the ground
  (highest point +0.29), the last pose of stock Hydralisk `Burrow` about 23% (+0.27), Drone about 33% (+0.21) and
  Zergling about 39% (+0.14). Vertex density affects the percentage, so always compare renders as well.
- Keep the visible part in one compact group. No isolated claws, spikes or limbs protrude away from it, and the visible
  footprint stays compact around the unit origin.
- `Burrow` starts at `Stand` frame 0 and ends at `Stand Burrow` frame 0. `Unburrow` starts at `Stand Burrow` and ends at
  `Stand` frame 0. `Stand Burrow` loops without a seam.
- Render side and top-down views next to a comparable stock unit, with a ground plane or a line at `z = 0`.
- Run `python3 tools/sc2model/portrait_check.py <Unit>.m3 --unit` (or `python3 tools/sc2model/unit_pose_check.py <Unit>.m3`).
  It samples `Stand Burrow` (or, if absent, the end of `Burrow` or the start of `Unburrow`) and warns when 0% or more than 50% of the vertices are above the ground. Review each warning.

### Symmetric mode switches (GEN-MODEL-SYMMETRY-01)

- A symmetric body stays symmetric throughout mode switches and in the resulting poses: burrow, unburrow, siege, morph,
  transform, uproot, root, lift-off, landing and similar changes. Mirror both the positions and the rotations of paired
  limbs. For winged units, fold **both** wings symmetrically against the back in burrow poses.
- One-sided changes are allowed only when the design explains the asymmetry, for example a mutation, damage or a
  deliberately one-sided limb. Record the affected parts and the reason in the design note.
- The same two commands above compare mirrored bone pairs at five points of every mode-switch sequence. Pairs are found
  by left/right bone names or by mirrored initial positions across `x = 0`. The check warns about asymmetric positions
  or deformations. The main map and mod checks run the same check automatically and read exceptions from this build's Design_Brief.md or Design_Note.md: write one line per pair as MODE_ASYMMETRY: <model asset path> | <left bone>/<right bone> :: <specific reason>. For a standalone run, pass a documented exception as `--allow-asymmetry "<left bone>/<right bone> :: <specific reason>"`;
  it is then printed as information. Never use an exception just to silence a finding.
- Some stock animations deliberately vary between sides too, so findings are warnings for review. Unmatched bones and
  mesh weights still need front and top-down renders.

## 5. Ground Contact, Leg IK & Avoiding Foot Sliding

- **Never lift pelvis above `Stand` f0** (`pel_z <= 0`) during grounded standing/casting/idling poses — lifting hips above resting leg reach pulls feet off the floor and breaks IK.
- **Pure-mathutils IK over depsgraph-loop IK**: Calling `bpy.context.view_layer.update()` inside a coordinate-descent IK loop is ~1,000x slower. Solve 3-DOF hip + 2-DOF knee rotations in pure `mathutils.Matrix` space first, then write the final hip and knee matrices and call `view_layer.update()` once.
- Lock ankle world orientation during stance/planted frames (`set_world_orientation(ankle, REST_ANKLE_R)`) so claws stay flat on `z = 0` with `max_foot_slide < 0.001`.
- **Tail-clamp trap**: During standing thrashes/convulsions, keep the tail lifted slightly clear of the ground (`+X`). If the tail dips below `z = 0`, a global `min_z` ground clamp will lift the entire character — causing the planted feet to float.
- **Never hard-switch IK -> FK mid-fall** without blending: keep continuous IK through buckling/kneeling phases to avoid single-frame knee pops.

## 6. Root Scaling for Melt & Squish Deaths

- Before applying vertical squash scaling (`Death Acid`, `Death Squish`) on the root bone, inspect the root bone's local axes in `Stand` f0.
- On many rigs, the root bone's local **Y** axis (not Z) points along world `+Z`, and may have a slight rest pitch (e.g. `(0, -0.146, 0.989)` = `8.4°` tilt).
- Pitch the root bone by the exact compensating angle (`-8.4°` around X) so local Y aligns 100% with vertical world Z before applying `LocRotScale(loc, q, (sxy, sz, sxy))`. Otherwise, non-uniform scaling tilts the squashed mesh diagonally off the ground.

## 7. Speaking Portraits (`UnitPortrait.m3`)

- Speaking portraits must actively articulate the mouth/jaw (`Talk`, `Talk 01`, `Talk 02`) for the duration of voiced transmissions — never ship a static portrait.
- Share the unit's existing `Diffuse`, `Normal`, and `Specular` DDS textures so the portrait inherits dynamic team colour with minimal ZIP overhead.
- Include an M3 camera named `Portrait` attached to a dedicated `PortraitCamera` bone aimed at the head/jaw/shoulders, and verify framing from that exact camera position.

## 8. Per-Sequence Bounding Spheres & Static Validation

- `m3studio` can export empty per-sequence `bounding_sphere` records unless populated explicitly. Always compute tight per-sequence `min`/`max`/`radius` bounds from the evaluated mesh across each sequence and write them into the exported M3 so SC2 never frustum-culls jumping, blasted, or squished units.
- Mandatory static validation checklist before delivery:
  1. Raw `M3SectionList.load` -> `save` byte-identity check.
  2. All expected sequences present with non-zero bounding sphere volume and radius.
  3. `layer_diff.color_channels == 1` (`ARGB`) and expected `Assets\Textures\...` paths.
  4. `tools/sc2model/facing_check.py` passes with 0 FAIL (forward `-Y`, visible from above, no alpha-hidden regions).
  5. Re-import round-trip into a clean Blender scene succeeds (verify bone count, vertex/tri count, attachment points, cameras, the partly visible burrow pose of GEN-MODEL-BURROW-01, and symmetric mode switches of GEN-MODEL-SYMMETRY-01).

## 9. Frame-by-Frame Self-Review & Preview Video Standards

- **Always self-review every animation frame by frame** on orthographic **side, front, and 3/4** contact sheets before rendering a preview video. Front/3/4 views immediately reveal inverted left/right arm or wing rotation signs that look plausible from a single side angle.
- **Final preview video** must be rendered from the **re-imported `.m3`** (not the source `.blend`), showing one model in one player colour (at most one colour switch), playing each animation once with a top caption, encoded with `libx264`, `yuv420p`, `+faststart`.
- Always verify the encoded MP4 decodes cleanly (`ffmpeg -v error -i out.mp4 -f null -`) and visually inspect extracted frames from the encoded MP4 before delivering.

## 10. Reference-Video Recreation Standard (`GEN-MODELREF-01`..`07`)

When recreating a model, portrait, or animation from a reference video, follow this generic quality bar before delivery.
Static checks and Blender renders remain **pre-engine evidence**, never in-game proof.

### 10.1 Full-timeline comparison including idle start (`GEN-MODELREF-01`)
- Compare the **entire reference timeline frame by frame**, starting from **frame 0 (idle start)** — never inspect only
  marked peaks or sparse key timestamps.
- Match the idle start posture explicitly: resting mouth/jaw gap, secondary appendage separation, gaze, breathing sway,
  and already-present hanging fluids or particles.
- Remodel articulated side parts (mandibles, fins, flaps, jaw plates) directly against reference frames for silhouette,
  thickness, serration/membrane translucency, spread angle, and timing.

### 10.2 Living simulated fluids reacting to moving geometry (`GEN-MODELREF-02`)
- Never ship rigid, static bars or frozen meshes to represent saliva, slime, blood, water, or strands.
- Use a physical simulation (for example Verlet chains, cloth, softbody, or equivalent) baked to bone/vertex animation.
- **Anchor fluids directly to the moving surfaces they connect**: dual-anchor strands spanning articulated jaws, beaks,
  or limbs must be driven by the **actual animated world-space anchor positions** every frame:
  - stretch smoothly as the gape widens;
  - thin out with approximate volume conservation (`r ~ 1 / sqrt(length_ratio)`);
  - sag in a catenary curve inversely proportional to tension and swing with head/body inertia;
  - tear off above a break threshold into quivering recoiling stubs plus falling teardrop beads under gravity;
  - trigger small spray/splatter bursts on rapid closing snaps;
  - collapse and re-form cleanly when the surfaces close again.
- Review dynamic opening, peak gape, closing snap, and idle hang phases **frame by frame** against the reference.

### 10.3 Baked-simulation `.m3` limits and solver stability (`GEN-MODELREF-03`)
- StarCraft II `.m3` has no runtime cloth or softbody solver; bake simulated strands and droplets into standard bone
  TRS keyframes.
- Track the **bone budget** and prefer **root-parented unit-segment bones** oriented along local `+Z`: computing
  `M_pose = M_arm^-1 * M_target * M_rest` yields exact world-space segment placement, orientation, length (`scale.z`),
  and radius (`scale.x/y`) with zero parent-chain shear.
- Keep intermediate strand segments smoothly cylindrical (reserve teardrop flare only for the free tip) so chains never
  read as rigid, bone-shaped, or dumbbell-jointed segments.
- Clamp per-step Verlet velocity and apply gentle viscous alignment (vertical plumb relaxation on hanging strands,
  catenary relaxation on bridged strands) so rapid closing snaps never introduce Z-fold kinks or zigzag jumps.
- Verify diffuse/normal/specular/alpha texture layers survive M3 re-import, recompute tight per-sequence bounding
  spheres covering dynamic drips and sprays, and keep the delivery archive within the target size budget.

### 10.4 Wet vs matte/dry material zones (`GEN-MODELREF-04`)
- Paint and mask **material zones intentionally** using geometry- or UV-derived masks: glossy liquid film (clearcoat,
  high specular, lower roughness, subtle scattered wet beads/drops) on wet carapace, brow, or membrane zones, paired
  with **matte, dry roughness** and zero clearcoat on dry plates or undersides.
- Avoid uniform plastic sheen across the entire mesh and check for flat specular blowout on low-poly facets.

### 10.5 Contact-sheet self-review (`GEN-MODELREF-05`)
- Generate matched **reference-vs-recreation contact sheets** covering the full timeline (idle start, early motion,
  opening/gape phases, fluid/snap peaks, closed holds, and peak silhouette/roar frames).
- Visually inspect every sheet yourself, log concrete defects per region, fix them, and re-render before packaging.

### 10.6 Side-by-side MP4 delivery and focused compares (`GEN-MODELREF-06`)
- Render deliverables from the **re-imported `.m3`** (not the source `.blend`).
- Deliver alongside the validated asset ZIP:
  1. A timing-synced **side-by-side MP4** (reference vs recreation, `libx264`, `yuv420p`, `+faststart`).
  2. A standalone **preview MP4** (`libx264`, `yuv420p`, `+faststart`).
  3. Decode-check both MP4s with `ffmpeg -v error -i <file> -f null -` and inspect extracted frames.
  4. Focused comparison **JPG stills** covering idle start, articulated side parts, dynamic fluids, and wet/dry surfaces.

### 10.7 Honest gap list and verification scope (`GEN-MODELREF-07`)
- State clearly whether the asset is **Blender-rendered only** and **not yet tested in StarCraft II**.
- Include an **honest remaining-gaps list** distinguishing resolved defects from real topology, shading, lighting,
  or engine constraints (such as low-poly highlight facets, simplified fluid silhouettes, or baked vs real-time lighting).
- Never claim a recreation is "identical" or "in-game verified" without evidence from both full-timeline review and SC2.

## 11. M3 Toolchain Pitfalls (procedural builds with `io_m3`)

Knowledge notes learned while building a custom `.m3` model procedurally by reading and writing M3 sections directly with `m3studio`'s `io_m3`. They are unnumbered notes, not rules with IDs. Static checks and re-imports are not in-game proof.

1. **Section templates by tag, never by raw index.** Never use `sl[ref.index]` as a section template without checking `ref.index > 0`: `sl[0]` is the `MD34` header, and saving then fails with `'int' object has no attribute 'to_buffer'`. Resolve templates by tag instead (for example `'CHAR'`). Before saving, check `type(sec.content)` of every mutated section and keep the container type that `io_m3` created.
2. **`IREF` stores the transposed inverse bind matrix.** `IREF` matrices store `Minv` transposed (the translation sits in the `w` row), not `Minv` itself. Writing `Minv` untransposed makes bones and cameras collapse to the origin and look towards `-Y`. After writing, re-import and confirm bone and camera positions and directions.
3. **Packed `int16` UVs and `uv_multiply`.** UVs are stored as packed `int16` values (`uv * 2048`). Procedurally created `REGN` entries need `uv_multiply = 16.0`; otherwise only the top-left 1/16 x 1/16 of the texture is sampled. Check a textured render of every new region.
4. **Attachments on bones with non-uniform scale.** When adding procedural attachments to bones with non-uniform scale, invert the blended skinning matrix (`w1*M1 + w2*M2`) exactly instead of blending inverted matrices or assuming unit scale.
5. **Extending sequences: sweep all `sd*` fields.** When extending or adding sequences, sweep every `STC` field whose name starts with `sd` dynamically instead of hard-coding field names; a hard-coded list missed `sdev` and `sdr3`, leaving those animation references pointing at stale data.
6. **Bone local axes before procedural rotations.** Verify each bone's local pitch/yaw/roll axes before authoring procedural idle rotations; a rotation around the assumed axis can move the part in an unexpected direction (see also section 6).
7. **Triangle budget: cull what the camera never sees.** Reduce the triangle budget by culling off-camera triangles, not by decimating visible silhouette shells, which leaves faceted edges on the outline.
8. **StormLib extraction: skip virtual entries.** When copying files out of an existing MPQ/SC2Map with StormLib, skip virtual entries whose names start with `(` such as `(listfile)`; they are archive metadata, not map files.

## 12. Structural Crash Patterns in Hand-Built `.m3` Models

Knowledge notes, not rules with IDs. A hand-built or procedurally edited `.m3` can pass the portrait and model look checks and still crash StarCraft II when it is loaded, for example a portrait when its unit is selected. Passing `portrait_check.py` therefore does not show that the file structure is sound. Static checks are not in-game proof.

1. **`STC` anim_ref type index by name.** The high 16 bits of an `STC_.anim_refs` entry are an index into the fixed `SD*` order: `SDEV` 0, `SD2V` 1, `SD3V` 2, `SD4Q` 3, `SDCC` 4, `SDR3` 5, `SDU8` 6, `SDS6` 7, `SDU6` 8, `SDS3` 9, `SDU3` 10, `SDFG` 11, `SDMB` 12. Take the index from this list by section name, never from memory or from the position of a field in another tool. A bounding-box track referenced as 11 (the empty `SDFG` section) instead of 12 (`SDMB`) crashed a model. Every anim_ref must point to an existing track of that type, and every track must be referenced exactly once.
2. **`cameras_addon`.** The model needs one `cameras_addon` entry per camera, and each entry is `0xFFFF`.
3. **Material visibility flag.** `MAT_` version 17 and later standard materials need the `geometry_visible` flag `0x80000000`.
4. **Skinned bones and region root.** Every bone listed in a region's bone lookup needs the skinned flag `0x800`, and `REGN.root_bone` must be the first bone lookup entry of that region.
5. **Never hide geometry with a bone scale of exactly 0.** Use a small scale of about `0.001` instead, with the bone pivot behind the visible surface, so the hidden part collapses out of sight without a zero scale.
6. **Diff against the last working model.** When a build crashes, compare every section of the crashing model field by field against the last model that worked in game, not only the sections that were edited on purpose.

Static check: `python3 tools/sc2model/m3_struct_check.py model.m3` reports these faults (items 1 to 5, plus reference, sequence and mesh consistency) and exits 1 on any FAIL. Selftest with synthetic fixtures: `python3 tools/selftest_m3_struct.py`.
