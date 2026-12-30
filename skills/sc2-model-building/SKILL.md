---
name: sc2-model-building
description: Use when the user asks to model, build or animate a new StarCraft II .m3 model (unit, building, doodad, portrait) from a reference image or an existing mesh - the image to 3D to Blender to m3studio export workflow, team colour masks, animation sequences, the -Y forward convention, sequence bounds, and the static checks and preview video in tools/sc2model/.
---

> **Examples are for learning, never for copying.** Do not copy layout, terrain, story, names, numbers or triggers from any example mission, note or case (good or bad). Take only the principle. Accidentally reusing a few general ideas is fine.

# StarCraft II: building an .m3 model (StarSkillForge)

For Blender viewing, texture inspection, previews, measurements, import and export, follow the [Blender workflow](../../docs/knowledge/blender-workflow.md).

Wiring an imported model into a map (actors, model links, imports folder): see `skills/sc2-custom-models/SKILL.md`.
Detailed animation rules and pitfalls: `docs/knowledge/sc2-m3-animation-design.md`. Tool usage: `tools/sc2model/README.md`.
Unit size references: simplified Zergling, Hydralisk and Ultralisk silhouettes in `docs/knowledge/sc2-unit-size-proxies.md`.

> Static checks and Blender renders are **not** in-game proof. Final verification is loading the `.m3` in the StarCraft II Editor and testing in game.

## When to bring this up (rule for the agent)
- Name or suggest this modelling workflow **only when the user asks to model something** (a new model, a custom creature, a portrait model, animations for a model). Do not offer it for ordinary map, unit or balance work.
- When the user does ask, offer to run it **on the agent's own computer** or **on the user's PC** (the user installs nothing extra if the agent runs it; on the user's PC the user tests the result directly in StarCraft II). Let the user choose.

## Size budget (before building)
- Before building a custom model for a map or mod, tell the user the Battle.net size limits, estimate the model's size with its textures and portrait, and say how many such models fit (`GEN-MODELSIZE-01`..`04`, `docs/knowledge/sc2-custom-model-size-budget.md`). Keep textures at the resolution the game camera needs, use DXT compression, share textures, drop unused sequences, and track the running size with `python3 tools/sc2model/check_size_budget.py <map or mod>`.

## Licensing
- The user must own, or have the rights to use, every source image and every source model (including image-to-3D results, stock or community models). Ask if the rights are unclear.
- Check the terms of any online service used (image-to-3D, texture or sound generation) for the intended use, and tell the user.
- Record author, licence and source of every imported asset (see `skills/sc2-custom-models/SKILL.md`).

## Workflow
1. **Reference image**: one clear image of the creature or object (side or three-quarter view, plain background). Confirm the design with the user before modelling.
2. **Image to 3D**: generate a mesh with an image-to-3D service such as Meshy.ai (or a similar one), or start from a mesh the user provides. Import the result (GLB/OBJ/FBX) into Blender.
3. **Blender / agent edits**: clean the mesh (scale, normals, holes), reduce the polygon count to a game-like budget, UV-unwrap, paint or bake the textures, build a bone rig, skin the mesh, add attachment points (at least `Ref_Head` on the head bone for units; the game and `facing_check.py` use it) and animate the sequences (below).
4. **Orientation**: StarCraft II models face **-Y** (the head/front is at negative Y, the tail/back at positive Y, up is +Z, feet at z = 0). m3studio keeps Blender's axes. Apply all object rotations and scales before export; an unapplied object rotation can leave the exported model facing the wrong way.
5. **Export with m3studio** to `.m3` (animations included). Textures go to `.dds`; the material's diffuse path is written like `Assets\Textures\Name_Diffuse.dds`.
6. **Bounds**: m3studio can export sequences with an **empty bounding sphere (radius 0)**. StarCraft II uses per-sequence bounds for culling, so a unit can vanish during such an animation. Run `tools/sc2model/fill_seq_bounds.py` and confirm with `m3_inspect.py` that no sequence shows `EMPTY BOUNDS`. If the load/save round trip is not byte-identical, `fill_seq_bounds.py` refuses to write; do not force it without checking.
7. **Inspect**: `python3 tools/sc2model/m3_inspect.py model.m3` lists bones, attachments, sequences with bounds, regions, batches, materials and the round-trip result.
8. **Facing and visibility check**: `python3 tools/sc2model/facing_check.py model.m3 --diffuse texture.dds|png` must print `FACINGCHECK PASS`. It fails when the head is not on the -Y side in Stand or Walk, when a region is not drawn, when a single-sided surface is culled from above, or when alpha hides a region. Use `--building` for buildings and doodads.
9. **Preview video**: `xvfb-run -a blender --factory-startup --python tools/sc2model/preview_video.py -- model.m3 --out preview.mp4` renders the re-imported `.m3`, every sequence once with a caption (libx264, yuv420p, +faststart, decode-checked). Before that, review every animation frame by frame on side, front and three-quarter views, and look at frames extracted from the encoded video.
10. **In game**: test the model in StarCraft II (visibility, facing while moving, animations, team colour). Report honestly which checks were static only.

To try the tools without any asset, generate a small sample with `tools/sc2model/make_sample.py` (see `tools/sc2model/README.md`).

## Team colour
- For dynamic player colour keep the standard material **opaque** (`blend_mode = OPAQUE`) and the diffuse layer channels at **ARGB**. With an opaque material StarCraft II reads the **diffuse alpha as the team-colour mask**: alpha 0 = full team colour, alpha 255 = untinted.
- Paint the team-colour areas (armour plates, markings) into the alpha channel; everything else stays opaque (255).
- Alpha blend or alpha test turns the diffuse alpha into opacity, which breaks team colour and can hide parts. Use a separate alpha layer only for real transparency (membranes, glows).
- Thin surfaces (wings, membranes, fins) need a **two-sided** material, otherwise the top-down camera culls them.

## Animation sequences
- Required for a mobile unit: **`Stand`**, **`Walk`**, **`Attack`**, **`Death`**, **`Birth`**. Optional: **`Burrow`**, `Stand Burrow`, `Unburrow` (burrowed unit remains partly visible, GEN-MODEL-BURROW-01), plus further variants the user asks for (e.g. `Stand 01`, `Attack 01`, special deaths).
- **Burrow and mode switches:** keep a compact part of a burrowed unit visible (roughly 20-35% of vertices above z = 0) and join Burrow and Unburrow continuously to the neighbouring poses (GEN-MODEL-BURROW-01). A symmetric body changes symmetrically in every mode switch; both wings of a winged unit fold symmetrically against its back. Only a designed asymmetry recorded in the design note is an exception (GEN-MODEL-SYMMETRY-01). `Stand 01` and `Stand 02` are looping idles. Run `python3 tools/sc2model/portrait_check.py <Unit>.m3 --unit` and review side, front and top-down renders (docs/knowledge/sc2-m3-animation-design.md). The main map and mod checks run the same unit-model check automatically on imported unit and building models.
- **No `Dance` sequence unless the user asks for one.**
- Sequence names must use valid StarCraft II animation tokens (space-separated), otherwise the game may not find them.
- One-shot sequences and loops should start and end in the `Stand` pose so transitions do not pop. Stand and Walk loop; Attack, Death and Birth play once.
- Every sequence needs non-empty bounds (step 6).

## Common pitfalls
- Model faces +Y: it walks backwards in game. Check with `facing_check.py` and a side view.
- Empty per-sequence bounds after export: fill them (step 6).
- Unapplied rotation/scale on the armature or mesh before export.
- Team colour lost because the material uses alpha blend/test.
- Missing `Ref_Head`: the static facing test cannot run (warning); check side views.
- Left/right inverted limb or wing motion that looks fine from one side: compare front and three-quarter views.

## Toolchain pitfalls (procedural `.m3` builds with `io_m3`)
Details: `docs/knowledge/sc2-m3-animation-design.md` section 11.
- **Section templates:** never use `sl[ref.index]` as a template without checking `ref.index > 0` (`sl[0]` is the `MD34` header; saving then fails with `'int' object has no attribute 'to_buffer'`). Resolve templates by tag (for example `'CHAR'`), and check `type(sec.content)` of every mutated section so the container type `io_m3` created is kept.
- **`IREF` matrices** store `Minv` transposed (translation in the `w` row), not `Minv`; otherwise bones and cameras collapse to the origin looking towards `-Y`.
- **Packed `int16` UVs** (`uv * 2048`): procedural `REGN` entries need `uv_multiply = 16.0`, otherwise only the top-left 1/16 x 1/16 of the texture is sampled.
- **Attachments on bones with non-uniform scale:** invert the blended matrix (`w1*M1 + w2*M2`) exactly.
- **Extending sequences:** sweep every `STC` field starting with `sd` dynamically instead of hard-coding names (a hard-coded list missed `sdev` and `sdr3`).
- **Idle rotations:** verify each bone's local pitch/yaw/roll axes before authoring procedural idle rotations.
- **Triangle budget:** cull off-camera triangles instead of decimating visible silhouette shells (decimation leaves faceted edges).
- **StormLib extraction:** when copying files out of an existing MPQ/SC2Map, skip virtual entries starting with `(` such as `(listfile)`.

## Structural crash patterns (hand-built `.m3`)
Details: `docs/knowledge/sc2-m3-animation-design.md` section 12. A hand-built `.m3` can pass the portrait and look checks and still crash StarCraft II on load (for example a portrait when its unit is selected).
- **anim_ref type index by name:** `SDEV` 0, `SD2V` 1, `SD3V` 2, `SD4Q` 3, `SDCC` 4, `SDR3` 5, `SDU8` 6, `SDS6` 7, `SDU6` 8, `SDS3` 9, `SDU3` 10, `SDFG` 11, `SDMB` 12. A bounding-box track referenced as 11 (empty `SDFG`) instead of 12 crashed a model. Every reference points to an existing track of that type, and every track is referenced.
- **`cameras_addon`:** one `0xFFFF` entry per camera.
- **Materials:** `MAT_` v17+ needs `geometry_visible` (`0x80000000`).
- **Bones:** bones in a region's bone lookup need the skinned flag `0x800`; `REGN.root_bone` is the first lookup entry.
- **Hiding geometry:** never with a bone scale of exactly 0; use about 0.001 with the pivot behind the visible surface.
- **After a crash:** diff every section against the last model that worked in game.
- **Check:** `python3 tools/sc2model/m3_struct_check.py model.m3` (static, not in-game proof).

## Reference-video recreation (`GEN-MODELREF-01`..`07`)
When recreating a model, portrait, or animation from a reference video, follow `docs/knowledge/sc2-m3-animation-design.md` section 10:
- Compare the **full timeline frame by frame**, including the **idle start** (rest posture, jaw/mouth gap, appendages, hanging fluids) — never only sparse peaks.
- Replace rigid static fluid meshes with **living simulated fluids** baked to `.m3` bone TRS keyframes; drive dual-anchor strands from the **actual moving jaw/surface anchors** (stretch, volume-conserving thinning, catenary sag, swing, tear-off into falling drops, snap splatter, collapse/re-form on closing).
- Respect baked-sim `.m3` limits (bone budget, root-parented unit segments, viscous damping against snap Z-kinks, smooth tubes without dumbbell joints, per-sequence bounds, round-trip texture checks).
- Separate **wet glossy film** zones from **matte/dry** zones with exact UV/geometry masks (no uniform plastic shine).
- Review **full-timeline contact sheets** yourself, then deliver a **side-by-side MP4** + standalone preview MP4 (both `libx264`, `yuv420p`, `+faststart`, decode-checked) + focused compare JPGs (idle start, articulated parts, fluids, wet/dry surfaces).
- State explicitly when only Blender-rendered (not tested in SC2) and include an **honest remaining-gaps list**.


## Quality standards for model previews and review
- **Size first:** before building a unit model, ask how big it should be relative to comparable stock units. For Zerg, show a **2D size sheet** with the stock Zergling, Roach, Hydralisk and Ultralisk side by side, the new model on the far right, and a measuring bar with size marks beside it. Size proxies for Zergling, Hydralisk and Ultralisk: `docs/knowledge/sc2-unit-size-proxies.md`. After the size is chosen, make the **selection circle, footprint and radius** match that size.
- **Preview video:** one model in **one player colour**, each animation once, rendered from the re-imported `.m3`. **No `Dance` animation unless the user asks for one.**
- **Offer the user three preview layouts**, each with one sentence on relative time and token cost, and let the user choose:
  1. **Orbiting camera:** fastest and cheapest.
  2. **Simultaneous multi-view:** front, side, three-quarter and game camera side by side, each animation once; about 1.5-3x the render time, similar tokens; recommended for finding errors.
  3. **Each animation once per direction:** about 4x the time and tokens.
- **Send the preview video of every finished intermediate version**, not only of the final one.
- **Self-review frame by frame** (side, front and three-quarter views) before delivery, and inspect frames extracted from the encoded video. The MP4 uses `libx264`, `yuv420p`, `+faststart` and is decode-checked (`ffmpeg -v error -i out.mp4 -f null -`).
- **Recreating from a reference** (image or video): compare the **whole timeline frame by frame, including the idle start**, not only marked key times; compare shapes side by side with the reference. Details: `docs/knowledge/sc2-m3-animation-design.md` section 10.
- **Organic details** such as drool, slime or strands must look alive (forming, stretching, dripping, tearing), never a rigid strand stuck to the model.
- **Shape corrections:** when the user corrects a shape with a contrasting term (e.g. "X instead of O"), fix the fault **toward the normal shape**; do not exaggerate the opposite. Ask how strong the change should be before rebuilding.
- **Checks:** never weaken or skip a check to make a model pass. Static checks and Blender renders are **not** in-game proof; say so in the delivery.
- Building a new look from stock in-game models without importing files (kitbashing): see `skills/sc2-custom-models/SKILL.md`, section "Kitbashing from in-game models". Quality standard for composing without imports: `docs/knowledge/sc2-stock-composition.md` (`GEN-COMPOSE-01`..`09`).
- Scripting m3studio: avoid `bpy.ops.wm.read_factory_settings()` before an m3studio import, link materials through `bl_handle` strings, follow `sequence_transformation_groups` for animation data, and quit and clean up every Blender process you started (docs/knowledge/blender-workflow.md, section 11).

## Portrait models
Quality standard: `docs/knowledge/sc2-portrait-models.md` (`GEN-PORTRAIT-01`..`14`). Static checker: `python3 tools/sc2model/portrait_check.py <Portrait>.m3` (use `--unit` for unit-model `Stand` loop checks). Evidence comes from inspecting stock `HydraliskPortrait.m3`/`ZerglingPortrait.m3` as reference only (never embedded) and in-game crash-isolation testing; the emissive background crash cause below is strongly indicated, not 100 % proven.

- **Looping (`GEN-PORTRAIT-01`):** `SEQS.flags` bit `0x1` = `not_looping`. Every portrait sequence (`Stand`, `Stand` variants, `Talk` variants) and every unit `Stand` sequence must loop (`flags == 0`); a non-looping high-frequency `Stand` variant makes idle play once and freeze. Checker fails on `0x1`.
- **Background (`GEN-PORTRAIT-02`):** One opaque quad (4 verts), empty `layer_diff`, only `layer_emis1` (~256x256 DXT1), `uv_source_related = 0`, `LAYR.flags = 236 (0xec)`, `color_value = (0,0,0,0)`, `hdr_emis = 1.0`, `blend_mode = 0`, plain `MAT_` flags. Multi-quad backgrounds with both `layer_diff` and `layer_emis1`, `uv_source_related = -1`, `color_value = 255`, and `LAYR.flags = 204 (0xcc)` correlated with fatal selection crashes. Checker fails on `uv_source_related < 0` or dual diff+emis1 background materials; warns on other deviations.
- **No team colour (`GEN-PORTRAIT-03`):** Stock portraits have no team colour. Checker fails on `TEAMEMIS`/`TEAMDIFF` blend modes and fails on opaque (`blend_mode = 0`) diffuse layers with `color_channels = 1` (`ARGB`), because opaque diffuse alpha is read as the team-colour mask; `ARGB` on alpha-blended materials (`blend_mode != 0`) is allowed for transparency. Never state that a build has or lacks team colour without checking that build's own file; checker WARNs are not to be ignored before delivery.
- **Lighting (`GEN-PORTRAIT-04`):** Stock portraits have no `LITE` lights; lighting comes from `layer_envi` + `layer_envi_mask`. Coloured lights cause shifting colours. Checker warns on `LITE > 0` or missing `layer_envi`.
- **Unique anim header IDs (`GEN-PORTRAIT-05`):** Every `AnimationReferenceHeader.id` must be unique across the model (copying layers creates duplicates). Checker fails on duplicates.
- **No aliasing or zeroed copies (`GEN-PORTRAIT-06`):** Distinct layers must not alias the same `CHAR`/section reference, and filled `LAYR` entries must not be zeroed copies (`flags = 0`, zero `uv_tiling`, zero `color_multiply`). Checker fails.
- **Track length (`GEN-PORTRAIT-07`):** When extending a sequence, update every `SD*` track so `fend == SEQS.anim_ms_end`. Checker fails on mismatch.
- **Framing (`GEN-PORTRAIT-08`):** Zoom in on the face like stock unit portraits, for example the Hydralisk: the head fills most of the tall frame (about 152:232), and the face (eyes, mouth or teeth) is readable in a slight half-profile, so crests or horns do not hide it. A wide head-and-torso shot where the face is hidden is wrong. Do not over-crop: the whole head silhouette stays inside the frame and centred, and the background stays readable around it. Before delivery, measure the head's share of the frame against the stock render. When the head is bigger on screen, raise head detail (texel density, eye glow only if the design has eyes, anchored teeth rows); use `CameraPortrait` and `CameraAvatar`, each on a bone of the same name, with `use_vertical_fov = 1` like stock; render portrait previews and comparison images in the tall in-game aspect of about 152:232 (stock static images are 152x232), not square. Over-cropping is still wrong: a head cut off at the top or sides, shifted off-centre, or with no readable background around it fails the rule. Orient the camera bones like stock portraits: +X right, +Y up, -Z forward, so the rest-pose -Z axis points at the head/upper torso (a bone left in unrotated importer axes has +X forward). Checker fails if `CameraPortrait` is missing and warns if `CameraAvatar` is missing, a camera has `use_vertical_fov != 1`, or a camera bone's -Z axis points more than 45 degrees away from the model bounding centre and from `Ref_Head`; the framing itself is a visual review. Also check empty headroom: the head must reach the top edge like stock portraits (stock Hydralisk portrait), with at most about 5% of the frame height empty above the topmost head pixel (fix above about 8%) and no large empty top corners (empty square anchored at a top corner with a side of 25% or more of the frame height); measuring the head's share alone does not catch empty headroom. Measure on a CameraPortrait render at the tall aspect (about 152:232) side by side with a stock portrait at the same aspect: headroom = rows from the top edge to the topmost head pixel / frame height. `portrait_check.py` estimates this from a rest-pose projection (WARN above 8% headroom or for a large empty top corner, only when the projection passes a plausibility check; otherwise INFO, measure on a render). Also check the face focal point: in the tall frame the face focal point (eyes, or the maw/main facial feature for eyeless creatures) sits at about 0.40-0.45 of the frame height, measured on the render. Portrait look rules: normal maps with readable macro forms (macro/micro ratio >= 0.45, `GEN-PORTRAIT-21`), envi reflection plus envi mask with Fresnel for wet skin (`GEN-PORTRAIT-22`), material flags 0x4 unfogged, 0x8 two_sided, 0x10 unshaded (`GEN-PORTRAIT-23`), additive emissive eyes only if the design has eyes (`GEN-PORTRAIT-24`), triangles and UV space focused on the head/bust with >80% UV fill (`GEN-PORTRAIT-25`), no baked internal lights and a varied palette (`GEN-PORTRAIT-26`), idle loops of 3-6 s with clearly visible motion (`GEN-PORTRAIT-27`), and the engine limits (Blinn-Phong style shader, no PBR, no subsurface scattering; `GEN-PORTRAIT-28`), and reference before stock lessons: check the creature's own reference or design before applying any stock-derived look lesson, which adapts to the design and never adds, removes or reshapes anatomy against it (`GEN-PORTRAIT-29`, manual review); the face focal point (eyes, or the maw/main facial feature for eyeless creatures) sits at about 0.40-0.45 of the frame height (`GEN-PORTRAIT-08`).
- **Budget (`GEN-PORTRAIT-09`):** Stock reference is ~60 bones, ~2.2-2.6k verts, ~0.4-0.6 MB; portraits count toward map/mod size limits. Checker warns above default thresholds (120 bones, 8,000 verts, 1.5 MB).
- **Test maps (`GEN-PORTRAIT-10`):** On every test map, include a loading/minimap preview image, no auto-select, one change per unit for crash isolation, no variants with already-known faults, and large visible labels.
- **Comparisons (`GEN-PORTRAIT-11`):** Show the real stock reference side by side for portraits, icons, wireframes, and all other UI art, matching the stock interface style (reference only, never embedded), never a placeholder silhouette; inspect the images yourself and give an honest quality verdict. Static checks are not in-game proof.
- **Details, storage and alternatives (GEN-PORTRAIT-34, GEN-PORTRAIT-35, GEN-ALT-01):** Check each added detail at in-game portrait size for fake anatomy, report the storage of the model plus its textures with every portrait delivery, and keep the approved version alongside any requested alternative.
- **Teeth and mouth (`GEN-PORTRAIT-12`):** Teeth must be visibly anchored in a jaw/gum line, arranged in rows (stock portraits show dense upper and lower rows), and match the mouth's brightness/lighting; small isolated bright triangles floating in a dark mouth read as foreign stickers. Before delivery, inspect a close-up mouth crop in several idle frames, side by side with the stock reference, and name any mouth defect in the quality verdict. The verdict must explicitly cover every visible facial feature (eyes, mouth/teeth, head silhouette, framing centre), not only global lighting/framing. Manual review.
- **Accepted look (`GEN-PORTRAIT-13`):** A technical fix pass must not drift from the accepted look. Before delivery, compare against the original user reference AND the last accepted version (not only the stock reference) and name any regression (framing, background, mouth, skin colour/material) in the verdict. Keep the accepted look and apply only the technical fixes. Manual review.
- **Rebuilds keep earlier fixes (`GEN-PORTRAIT-14`):** When a portrait, model, or other asset is rebuilt from a raw or earlier source, re-apply and verify every previously accepted fix before delivery: diff the new build field by field against the last accepted version (cameras, bones and orientation, sequences and loop flags, materials, team colour) and restore any fix the rebuild lost.
- **Crash and black-portrait guards (`GEN-PORTRAIT-15`..`20`):** In portrait mode, `portrait_check.py` also fails on zero `SEQS` bounding spheres (`15`) and zero/duplicate `AnimRef` ids on a textured `layer_emis1` (`17`), and warns on `REGN.bone_lookup_count > 40` (`16`), textured `layer_emis1` on `m3` v29+ (`17`), used-material `layer_diff` `entries = 0` or v29+ zero `uv_triplanar_scale` (`18`), animated/valid camera bone refs missing `STC` tracks (`19`), and >10 % `CameraPortrait` clipping or `.dds` textures over `1024x1024` / `4 MB` total (`20`).
- **Flipbook/video portrait talk (`GEN-PORTRAIT-30`):** The engine cuts a portrait's talk animation when the voice sound ends (observed in game). Build one talk sequence per voice line with unique names (`Talk`, `Talk B`, `Talk C`, ...; numbered names like `Talk 01` are random variants of the same animation). Each sequence is at most the sound length minus 0.1 s, ends on the idle frame, and has its mouth openings aligned to the audio peaks. Wire each line's `SoundData` asset via `FacialAnim`/`PortraitAnim` to its sequence. Check with `portrait_check.py <Portrait>.m3 --sound-data <SoundData.xml | folder | archive>` (WARN). Per-line sequences are not yet confirmed in game.
- **Flipbook/video portrait talk endings (`GEN-PORTRAIT-31`):** Portrait sequences must loop, so between the sequence end and the sound end the first frames play again. Start talk sequences with idle-like frames, and never let a closing frame go past the idle pose (for example a jaw or mandibles pinched tighter than idle), because the following idle frame then reads as a brief reopening. Measure the relevant spread per frame through the ending and the wrap, and replace over-closed frames with real source frames at idle width.
- **Flipbook/video portrait lip sync (`GEN-PORTRAIT-32`):** Measure lip sync, do not assume it. After building or retiming a talk sequence, cross-correlate the per-frame mouth-open curve with the audio RMS envelope (about 10 ms steps), and check discrete events (bites, roar onsets) against audio onsets. Target residual 40 ms or less. When fixing a line that is too late or too early, shift only by the measured offset; a deliberate 4-frame (167 ms) pull-forward once overshot and left the whole line about 170 ms early. First check whether the source video is in sync with its own audio; if it is, keep the source timing 1:1.
- **Flipbook/video portrait no cross-clip splices (`GEN-PORTRAIT-33`):** Do not splice frames from a different source clip into the middle of a talk line; it causes a head-pose jump and breaks the sync with the audio. Use the source clip's own continuation, even if it costs extra atlas cells. Manual checklist item: list the source clip of each frame per talk sequence and check frame-to-frame visual distance for spikes.

- Render M3 previews with Workbench and the model's own diffuse texture or with EEVEE and lights; reject near-black frames with `tools/sc2model/render_sanity.py` (GEN-RENDER-01).
- Custom icons and wireframes face right, like the stock unit icons and wireframes. Verify this by looking at the stock images, render from the stock-side camera without flipping, prefer dynamic three-quarter poses, match stock lighting and compare side by side before delivery (GEN-ICON-FACING-01).
- Merged models: keep the full skeleton, skin weights and sequences of the retained source and parent the added part to a suitable bone; run tools/checks/checks_visual_preservation.py merged MERGED.m3 SOURCE.m3 (GEN-MODEL-MERGE-01).
