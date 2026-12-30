# StarCraft II unit portrait models (quality standard)

Rule ids: `GEN-PORTRAIT-01`..`13` (`docs/rules/general.md`). Skill: `skills/sc2-model-building/SKILL.md`, section "Portrait models". Checker: `tools/sc2model/portrait_check.py`.

For a new flipbook/video portrait, first offer the user the creation routes in [section 15](#15-flipbookvideo-portraits-creation-routes-and-animations-gen-portrait-30gen-portrait-33-gen-portrait-36gen-portrait-40) (GEN-PORTRAIT-40).

Applies when building, modifying, or validating an imported StarCraft II unit portrait model (`.m3`), its background quad, its portrait test map, or its visual comparison images.

**Evidence and proof level:** Structural field patterns were derived by inspecting stock `HydraliskPortrait.m3` and `ZerglingPortrait.m3` locally as reference only (no Blizzard files or extracted data are included in this repository) and from in-game crash-isolation tests. Static checks do **not** prove a portrait works in StarCraft II. In particular, the fatal crash on selection associated with the emissive background anti-pattern (section 2) is **strongly indicated** by crash-isolation testing, **not 100 % proven** as the sole engine cause.

---

## 1. Looping sequences (`GEN-PORTRAIT-01`)

- `SEQS.flags` bit `0x1` is `not_looping`.
- **Every** portrait sequence (`Stand`, `Stand` variants such as `Stand 01`, `Talk` variants) must loop (`flags & 0x1 == 0`, typically `flags == 0`).
- A non-looping `Stand` variant with high frequency causes the portrait idle animation to play once and freeze.
- On **unit** models, `Stand` sequences (`Stand`, `Stand 01`, etc.) must also loop.
- The main map check (tools/checks/run_all.py) and the main mod check (tools/checks/check_mod.py) automatically run portrait_check.py --unit on imported unit and building models (check imported_unit_models). Portraits referenced only as PortraitModel are checked separately with portrait_check.py. If m3studio is missing, each affected model is reported as a warning and must still be checked before delivery.
- **Static check:** `tools/sc2model/portrait_check.py` emits `FAIL` if any portrait sequence has bit `0x1` set (or, with `--unit`, if any `Stand` sequence has bit `0x1` set).

## 2. Portrait background (`GEN-PORTRAIT-02`)

Observed stock portrait background pattern:
- **Geometry:** one opaque quad (4 vertices).
- **Diffuse layer (`layer_diff`):** empty (no bitmap).
- **Emissive layer (`layer_emis1`):** the only filled layer (roughly 256×256 DXT1 texture).
- **Layer fields:** `uv_source_related == 0`, `LAYR.flags == 236` (`0xec` = `uv_wrap_x | uv_wrap_y | color_clamp | color_add | color_mult`), `color_value == (0, 0, 0, 0)`.
- **Material fields:** `hdr_emis == 1.0`, `blend_mode == 0` (Opaque), plain `MAT_` flags.

Anti-pattern associated with fatal crashes on selection (strongly indicated by isolation testing, not 100 % proven):
- Multi-quad backgrounds with **both** `layer_diff` and `layer_emis1` populated, `uv_source_related == -1`, `color_value == 255`, and `LAYR.flags == 204` (`0xcc`, missing `color_clamp`).

**Static check:** `portrait_check.py` emits:
- `FAIL` if any filled emissive layer (`layer_emis1` / `layer_emis2`) has `uv_source_related < 0`.
- `FAIL` if any background material (`MAT_.flags & 0x4000000` `background_object`, or material name indicating background) has both `layer_diff` and `layer_emis1` filled.
- `WARN` on deviations from the stock background pattern: vertex count != 4, `LAYR.flags != 0xec` (236), non-zero `color_value`, `hdr_emis != 1.0`, `blend_mode != 0`, or extra `MAT_` flags beyond plain opaque/two-sided/`geometry_visible`/`background_object`.

## 3. No team colour in portraits (`GEN-PORTRAIT-03`)

- Stock unit portraits do **not** use dynamic team colour.
- Avoid layer blend modes `TEAMEMIS` (`4`) and `TEAMDIFF` (`5`) on portrait materials.
- Do **not** use `color_channels == 1` (`ARGB`) on opaque diffuse layers (`blend_mode == 0`) in portraits, because StarCraft II reads opaque diffuse alpha as the team-colour mask. A portrait once shipped with dynamic team colour without the checker reporting this case, because a bug in the checker's reference lookup (`_deref` in `portrait_check.py`) made it inspect only the first entry of each multi-entry section of a real `.m3` file.
- `ARGB` on alpha-blended materials (`blend_mode != 0`) is allowed, because there the diffuse alpha is used for transparency.
- **Static check:** `portrait_check.py` emits `FAIL` for `TEAMEMIS`/`TEAMDIFF` blend modes on any portrait material, and `FAIL` when an opaque material (`blend_mode == 0`) with a filled `layer_diff` uses `color_channels == 1` (`ARGB`). `ARGB` on alpha-blended materials (`blend_mode != 0`) is not flagged.
- Never state that a build has or lacks team colour without checking that build's own file; checker WARNs are not to be ignored before delivery.
- Checker selftests must include real loaded files (saved and loaded back through the `.m3` library, with multi-entry sections), not only in-memory mocks; mock-only fixtures can hide bugs that appear only on real loaded data.

## 4. Environment lighting instead of `LITE` lights (`GEN-PORTRAIT-04`)

- Stock portraits contain **no** `LITE` light entries (`len(lights) == 0`).
- Lighting comes from an environment cubemap (`layer_envi`) plus environment mask (`layer_envi_mask`).
- Coloured `LITE` lights in a portrait can produce shifting colour casts that look like unintended team or tint changes.
- **Static check:** `portrait_check.py` emits `WARN` when `len(lights) > 0` in portrait mode, and `WARN` when no non-background material has `layer_envi`.

## 5. Unique animation reference header IDs (`GEN-PORTRAIT-05`)

- Every `AnimationReferenceHeader.id` used across the model must be unique (unset `0` and exporter placeholder `1` are ignored unless actively referenced in `STC_.anim_ids`).
- Copying material layers or nodes without regenerating header IDs creates duplicate IDs that break animation lookup and can crash selection.
- **Static check:** `portrait_check.py` emits `FAIL` on duplicate non-placeholder `AnimationReferenceHeader.id` values, or on any duplicate ID (including `1`) referenced in `STC_.anim_ids`.

## 6. No data aliasing or zeroed layer copies (`GEN-PORTRAIT-06`)

- Distinct material layers must not alias the same `CHAR` or section reference index (for example two `LAYR` entries pointing to the same `color_bitmap` reference slot).
- Filled `LAYR` entries must not be zeroed copies (e.g. `flags == 0`, zeroed `uv_tiling`, or zeroed `color_multiply`).
- **Static check:** `portrait_check.py` emits `FAIL` when two distinct filled layers share a referenced section entry, or when a filled `LAYR` has zeroed copy fields (`flags == 0`, `uv_tiling == (0, 0)`, or `color_multiply == 0.0`).

## 7. Track end matches sequence end (`GEN-PORTRAIT-07`)

- When extending or editing a sequence, every animation data track (`SD*`) belonging to that sequence must end at the sequence end (`fend == SEQS.anim_ms_end`).
- Mismatched `fend` values cause tracks to freeze early or desync when looping.
- **Static check:** `portrait_check.py` emits `FAIL` when a matched `STC_` track with `fend > 0` (or keyframes) has `fend != SEQS.anim_ms_end`.

## 8. Camera framing (`GEN-PORTRAIT-08`)

- **Zoom in on the face like stock unit portraits**, for example the Hydralisk:
  - the **head fills most of the tall frame** (about 152:232);
  - the **face (eyes, mouth or teeth) is readable in a slight half-profile**, so crests or horns do not hide it;
  - a **wide head-and-torso shot where the face is hidden is wrong**;
  - do not over-crop: the **whole head silhouette stays inside the frame and centred** (nothing of the head is cut off at the top or sides), and the **background stays readable around it** and keeps its identity (recognisable scenery, not a flat gradient or a sliver);
  - before delivery, **measure the head's share of the frame against the stock render** (for example the head's height and width as a fraction of the frame height and width in both renders, side by side at the same size);
  - when the head is bigger on screen, **raise head detail** (texel density, eye glow only if the design has eyes, anchored teeth rows).
- Use cameras like stock portraits: a camera named `CameraPortrait` and a camera named `CameraAvatar`, each on a bone of the same name, both with `use_vertical_fov = 1` (vertical FOV). The in-game portrait frame is tall: the stock portrait static images are 152x232 (aspect about 152:232, about 0.655), so portrait previews and comparison renders use that aspect, not a square frame.
- A custom portrait that had a single camera named `Portrait` (on a bone `PortraitCamera`) with `use_vertical_fov = 0`, and whose previews were rendered square, did not match this stock camera setup.
- **Anti-pattern (too wide):** a wide head-and-torso shot. An earlier wording of this rule asked for head and upper torso and warned against framing "tightly on head and jaw"; later builds kept the camera far back, so the head was small in the frame and the face was hidden behind a crest, while the stock portrait shows the head filling most of the frame with the face readable in half-profile.
- **Empty headroom (top of the frame):** a zoomed-in portrait can still leave a large empty band above the head. The head must reach the top edge of the tall frame like stock unit portraits (stock Hydralisk portrait: the head reaches the top edge and the face fills the centre), so the empty space above the topmost head pixel (crest, horns or skull) is at most about 5% of the frame height, and more than about 8% is too much. There must be no large empty top corners: an empty square anchored at the top-left or top-right corner with a side of 25% or more of the frame height is too large. Reaching the top edge does not allow cutting off the face; keep the face readable and centred. Measuring the head's share of the frame alone does not catch empty headroom: a custom portrait was delivered zoomed in on the face, yet about 20% of the frame height above the crest was empty and the upper right was empty too, while the stock Hydralisk portrait's head reaches the top edge.
- **Render-based measurement (required before delivery, and whenever the automatic estimate is INFO):** render one frame of the CameraPortrait view at the tall portrait aspect (152:232 or an integer multiple, for example 608x928), put a stock portrait render or stock portrait static image at the same aspect and the same size next to it, and find the topmost pixel that belongs to the head (not the background). Empty headroom = (rows between the top edge and that pixel) / frame height. Also measure the largest empty square anchored at each top corner and divide its side by the frame height. Target: headroom <= about 5%, review above 5%, fix above about 8%; no top-corner empty square of 25% or more of the frame height. Compare with the stock portrait at the same aspect before delivering and state both numbers in the verdict.
- **Static check (headroom):** portrait_check.py skins the rest-pose subject (standard materials that are not background) and projects it through CameraPortrait into the tall 152:232 frame, rasterises the triangles, and reports headroom and the top-corner empty squares. WARN when headroom > 8% or a top-corner empty square has a side >= 25% of the frame height; PASS at <= 8% (with a note when above the 5% target). The rest-pose projection is not reliable for every portrait (for one stock portrait it produced a blob that does not match the render), so it WARNs only when the projection passes a plausibility check; otherwise it emits INFO and asks the author to measure on a render. The projection is treated as implausible when a single projected subject triangle covers more than half the frame area, when the projected subject covers 98% or more of the frame, when nothing lands inside the frame, or when camera, vertex or geometry data is missing. The estimate is static and does not replace the render measurement.
- **Face focal point (headroom):** in the tall frame the face focal point (eyes, or the maw/main facial feature for eyeless creatures) sits at about 0.40-0.45 of the frame height; measure it on the render together with the empty headroom.
- **Anti-pattern (over-cropped):** zooming so far that the head is cut off at the top or shifted off-centre and the background identity is lost. Zoom in on the face, but keep the whole head silhouette inside the frame and centred, with the background readable around it; match the head's share of the frame to the stock portrait.
- **Camera bone orientation:** stock portrait camera bones use **+X right, +Y up, -Z forward**: in the rest pose the bone's local **-Z** axis points at the head/upper torso. A portrait rebuilt or exported from a raw source can keep its camera bone in unrotated importer axes, where **+X points forward** and -Z points down or away; the camera names and `use_vertical_fov` can still be correct, so the name and FOV checks alone do not catch it. An earlier version may already have had the orientation fixed, and a rebuild from the raw source silently loses that fix (see `GEN-PORTRAIT-14`).
- **Static check:** `portrait_check.py` emits `FAIL` if no camera named `CameraPortrait` is present, `WARN` if no `CameraAvatar` is present, and `WARN` for each camera with `use_vertical_fov != 1`. It cannot judge the framing; review a rendered frame of the portrait camera side by side with the stock portrait and the user's reference, and measure the head's share of the frame in both renders.
- **Static check (camera direction):** `portrait_check.py` computes the world rest pose of each `CameraPortrait` and `CameraAvatar` bone (inverse of its inverse bind pose `IREF`, or the bone rest transform chain if `IREF` is missing) and the world direction of its local -Z axis. If that direction is more than 45 degrees away from both the model bounding centre and `Ref_Head`, it emits `WARN` with the angles, and notes when the local +X axis points at the model instead (unrotated importer orientation). If the portrait has no camera named `CameraPortrait`, the bones of its other cameras are checked the same way, so a misnamed portrait camera is still tested. Measured on stock portraits: the -Z axis is about 2 degrees (stock Hydralisk portrait) and about 8 degrees (stock Zergling portrait) off the bounding centre. A WARN here is not to be ignored: fix the camera bone rotation and re-check.

## 9. Complexity and size budget (`GEN-PORTRAIT-09`)

Reference range observed in stock unit portraits (approximate):
- **Bones:** ~60
- **Vertices:** ~2,200–2,600
- **File size:** ~0.4–0.6 MB

Portraits count toward map/mod publishing size limits (`GEN-MODELSIZE-01`..`04`, `docs/knowledge/sc2-custom-model-size-budget.md`).
- **Static check:** `portrait_check.py` emits `WARN` when a portrait exceeds the default thresholds (**120 bones**, **8,000 vertices**, or **1.5 MB**; configurable via `--max-bones`, `--max-verts`, `--max-bytes`).

## 10. All test maps, including portrait test maps (`GEN-PORTRAIT-10`)

When packaging any test map, including test maps for portraits, models, animations, units and abilities:
- Include a **loading/minimap preview image** so the map displays a preview while loading.
- Do **not auto-select** the unit at map start (so a selection-triggered crash does not occur before the tester chooses a unit).
- For crash isolation, put **one change per unit** so each suspect is tested independently.
- **Never include variants whose faults are already known**; include only new candidate fixes or clean isolation cases.
- Place **large, clearly visible labels** over each test unit (plus optional chat line on selection) so the tester knows immediately which variant is being tested.

## 11. Comparison images and honest quality review (`GEN-PORTRAIT-11`)

- Comparison images for custom portraits, icons, wireframes, and all other UI art (including buttons, dialogs and loading screens) must show the **real stock reference** side by side (fetched as reference only — **never** embedded in shipped maps, mods, or public repositories). Never use a placeholder silhouette.
- All UI art matches the visual style of the stock StarCraft II interface in framing, lighting, colour, readability and size.
- Look directly at the rendered comparison images and write an **honest quality verdict** comparing framing, lighting, contrast, material read, and silhouette against the stock reference before delivering.

## 12. Portrait teeth and mouth detail (`GEN-PORTRAIT-12`)

- Teeth must be **visibly anchored in a jaw or gum line**. Teeth that float inside the mouth cavity without a visible jaw/gum attachment look wrong.
- Teeth are **arranged in rows**; stock unit portraits show dense upper and lower rows of teeth.
- Teeth **brightness/value must match the mouth's lighting**. Small, isolated, bright triangles floating in a dark mouth read as foreign stickers rather than part of the creature.
- Before delivery, inspect a **close-up crop of the mouth in several idle frames**, placed side by side with the same crop of the stock reference, and **name any mouth defect** explicitly in the quality verdict (for example floating, unanchored, too bright, too few, or not in rows).
- A quality verdict must **explicitly cover every visible facial feature**: eyes, mouth/teeth, head silhouette, and framing centre. A verdict that only discusses global lighting and framing is incomplete.
- **Manual review.** Teeth are usually part of the head/body or mouth mesh and share its material and diffuse texture (a stock reference portrait uses one material for body and teeth), so a material-name or material-emissive comparison cannot reliably detect floating or over-bright teeth. `portrait_check.py` does not check this rule; the close-up crop review is required.

## 13. Technical fix passes keep the accepted look (`GEN-PORTRAIT-13`)

- A **technical fix pass** (for example fixing looping flags, background structure, lights, team colour, or animation IDs) must **not drift from the accepted look**.
- **Keep the accepted look and apply only the technical fixes.** Do not reinterpret the art direction (framing, background image, mouth, skin colour or material) while fixing technical problems.
- Before delivery, compare the result against the **original user reference AND the last accepted version**, not only against the stock reference. The stock reference guides technical structure and lighting; the user's reference and the last accepted version define the intended look.
- **Name any regression** (framing, background, mouth, skin colour/material) explicitly in the quality verdict. If a technical fix changed the look, restore the accepted look before delivering.
- **Manual review.** Compare rendered frames side by side: original user reference, last accepted version, new version, stock reference.

---

## 14. Crash and black-portrait guards (`GEN-PORTRAIT-15`..`20`)

All six checks below run in portrait mode of `tools/sc2model/portrait_check.py` (not with `--unit`):

- **SEQS bounding spheres (`GEN-PORTRAIT-15`, FAIL):** every sequence must have `bounding_sphere.radius > 0` and `min != max`. Writers such as `io_m3` default these fields to zero; zero bounds can cause StarCraft II to cull the entire portrait (black portrait frame).
- **Region bone lookups (`GEN-PORTRAIT-16`, WARN):** `REGN.bone_lookup_count > 40` warns to split the region.
- **Textured `layer_emis1` (`GEN-PORTRAIT-17`, FAIL/WARN):** on a textured `layer_emis1`, any `AnimRef` id of `0` or duplicated within the model is a `FAIL`. On `m3` version `>= 29`, a textured `layer_emis1` also emits a `WARN` as a known portrait crash pattern; prefer a diffuse/unlit layer.
- **Empty diffuse ref and zero triplanar scale (`GEN-PORTRAIT-18`, WARN):** stock portraits store an empty diffuse bitmap as an empty-string ref (`entries = 1`); `entries = 0` in a used material warns. On `m3` version `>= 29`, textured layers normally use `uv_triplanar_scale = (1, 1, 1)`; `(0, 0, 0)` warns.
- **Camera bone animation tracks (`GEN-PORTRAIT-19`, WARN):** stock camera bones use flags `0x0` or `0x800` with `loc`/`rot`/`scale` `AnimRef` flags `0x0`. A camera bone with the animated bit (`0x200`) or valid `AnimRef` flags (`0x6`) without a matching `STC` track warns (including an unused `scale` ref on an otherwise animated camera bone).
- **Clipping and texture budget (`GEN-PORTRAIT-20`, WARN):** warns if more than 10 % of rest-pose vertices lie behind `CameraPortrait` or outside `[near, far]`, or if resolved portrait `.dds` textures exceed `1024x1024` each or `4 MB` in total. Textures are resolved relative to the model path (`../Textures`, `../../Textures`, `Assets/Textures` up the tree, or `--textures-dir`); missing files are skipped silently.

---

## 15. Flipbook/video portraits: creation routes and animations (`GEN-PORTRAIT-30`..`GEN-PORTRAIT-33`, `GEN-PORTRAIT-36`..`GEN-PORTRAIT-40`)

A video cannot be played directly as a unit portrait; a video-based portrait is built as a flipbook: the video frames are stored in texture atlases and played back by the portrait model's `Stand` and `Talk` sequences. The portrait rules above (looping sequences, framing, accepted look) also apply to flipbook portraits. Start by letting the user choose the creation routes below (GEN-PORTRAIT-40); the corresponding rules are in [general rules](../rules/general.md).

### Choosing how to create the still and the video (GEN-PORTRAIT-40)

When the user asks for a flipbook/video portrait, show them the options for both stages separately and wait for their choice before creating anything. Do not silently pick a route. If the user has already explicitly chosen the route for one stage, follow it and offer options for the other stage. Mark routes as unavailable when their prerequisites are missing: image and video generators are optional and are never assumed. A recommendation may be added, but the user decides. Record the choice for each stage in the design note.

**Stage 1: still image (starting and approved frame)**

| Criterion | (a) Render from the unit's own model | (b) AI image generator, if available | (c) User-supplied image |
|---|---|---|---|
| Method | Render in Blender or another renderer with engine-like lighting and a portrait camera, using face-zoom framing (GEN-PORTRAIT-08, section 8) | Use renders of the real model as references and forbid invented parts (GEN-PORTRAIT-24, GEN-PORTRAIT-34) | Use the image the user provides and adjust only its crop or size as agreed |
| Prerequisites | The unit's model with textures, a renderer, a portrait camera and lighting | An available image generator and renders of the real model as references; no particular generator is required | An image supplied by the user at sufficient resolution |
| Fidelity to the in-game model | Highest: same geometry, textures and colours | Medium: can resemble the model but may change shapes, materials or colours | Depends on the supplied image; compare it with the in-game model |
| Control | High: camera, pose, lighting and framing are set directly | Medium: controlled through references and prompts; results vary | Limited to what the supplied image already shows; reframing may crop away content |
| Invented-detail risk | Low | Medium to high: may add eyes, mouths or other parts | Depends on the source; check against the model |
| Loop seam | Very good starting point for a self-animated loop; the seam itself is determined by the video stage | Neutral: the still does not close the loop; fine generated texture can make later compression differences more visible | Neutral: the still does not close the loop; check cropping and aspect ratio |
| Consistency between idle and talk | High: the same model, camera and lighting can be reused | Medium: reuse the same approved still for every clip, because regenerating can change the look | High only if every clip starts from that same supplied image |
| Licensing/originality | Depends on the rights to the model and its textures | Check the generator's terms of use and the rights to all reference images | The user confirms that they may use and redistribute the image |

**Stage 2: video (idle and talk clips)**

| Criterion | (a) Animate the model yourself | (b) AI video generator, if available | (c) User-supplied video |
|---|---|---|---|
| Method | Render the model's own animations or a procedural idle, for example in Blender; identical first and last poses | If the available video generator supports first- and last-frame conditioning, use the approved still as both; if it does not, generate image-to-video and build the loop another way (e.g. ping-pong the forward clip or crossfade the tail into the head) and verify the seam (GEN-PORTRAIT-36) | Cut and adapt the user's video to the portrait framing and required clip length |
| Prerequisites | Animated or rigged model, or a procedural animation setup; renderer | An available video generator and the approved still; check which conditioning modes that generator actually supports | Video files supplied by the user |
| Fidelity to the in-game model | Highest | Medium: appearance can drift during the clip | Depends on the supplied video |
| Control | High: exact poses, timing and mouth movement | Medium to low: motion strength and secondary movement vary between generations | Low after delivery of the file; limited to trimming, cropping and post-processing |
| Invented-detail risk | Low | Medium to high: may invent anatomy or effects, or change lighting | Depends on the source; inspect frames across the whole clip |
| Loop seam | Seamless by construction when first and last poses are identical; still measure it | Conditioning both ends constrains the seam; without it, ping-pong reverses motion visibly and a crossfade can show double images; always measure | Unknown until measured; may need trimming, ping-pong or a crossfade |
| Consistency between idle and talk | High: same scene, camera and lighting; mouth timing can follow the voice | Variable: generate every clip from the same approved still and compare transitions between idle and talk | Variable: separate supplied clips may differ in framing, lighting or style |
| Licensing/originality | Depends on the rights to the model, textures and animations | Check the generator's terms of use and the rights to the input still | The user confirms that they may use and redistribute the video and any associated audio |

**Hybrid routes**

- **Self-rendered still + AI video:** the approved starting image matches the in-game model, and the generated video adds organic secondary motion. It needs both a renderer and an available video generator; the motion still carries the risk of invented details and drift.
- **AI still + self-made 2.5D/parallax motion:** animate the approved AI image with layers, masks or a deformation mesh and return to the identical starting deformation. It needs an available image generator once and no video generator; the loop and camera are fully controlled, but large head turns and talking movements are limited by the flat image.
- Hybrids combine the prerequisites and licensing questions of both stages. For any hybrid, compare the result with the approved still and the in-game model.

### Loop construction and quality checks for every route (GEN-PORTRAIT-36..39)

Every idle loop must start and end in the same pose, matching the approved still. If the available video generator supports first- and last-frame conditioning, use the approved still as both; if it does not, build the loop another way (e.g. generate forward and ping-pong, or crossfade the tail into the head) and verify the seam. A self-made animation closes the loop with identical first and last poses. Apply the following checks to every route from GEN-PORTRAIT-40, including self-made, AI-generated, user-supplied and hybrid clips.

The checks below apply to any MP4 regardless of its origin. Before converting the video into a flipbook, run:

    python3 tools/sc2model/portrait_loop_check.py <idle.mp4> --still <approved.png> --report-dir <new directory>

- The report directory receives report.json, diff_max.png, diff_loop.png (differences amplified four times) and contact_sheet.png. Report the measured first-to-last difference and the differences at several timestamps. Measurements take precedence over an automated visual review.
- To remove audio, add --strip-audio <new idle.mp4>. The tool writes a separate copy and then checks that copy. The original file is kept.
- Exit code 0 means no measured failure; exit code 1 means a failure or an unreadable input. Warnings still need review (GEN-WARN-01).
- Review the contact sheet and frames manually for unchanged anatomy, a locked camera, flicker and colour drift, and name which body parts move. If the motion is only a slight head bob, flag the clip as possibly too static and offer a stronger-motion variant.
- The limits are offline screening values. These checks are static and do not prove how the portrait looks in game.
- Selftest: python3 tools/selftest_portrait_loop.py

For talk clips, measure lip sync on the original source first (GEN-PORTRAIT-32), then strip the audio from the portrait copy. Check the transitions between idle and talk as described for talk endings (GEN-PORTRAIT-31).

### Talk animations

- **Talk sequence per voice line (`GEN-PORTRAIT-30`):** the engine cuts a portrait's talk animation when the voice sound ends. Build **one talk sequence per voice line**, with **unique sequence names** (`Talk`, `Talk B`, `Talk C`, ...). Numbered names such as `Talk 01` are random variants of the same animation, not separate per-line animations.
  - Each talk sequence is **at most the sound length minus 0.1 s**, **ends on the idle frame**, and has its **mouth openings aligned to the audio peaks** of that line.
  - Wire each line's `SoundData` asset via `FacialAnim`/`PortraitAnim` to its own sequence.
  - **Status:** the cut at the sound end was observed in game; per-line talk sequences are **not yet confirmed in game**.
  - **Static check:** `python3 tools/sc2model/portrait_check.py <Portrait>.m3 --sound-data <SoundData.xml | unpacked map/mod folder | .SC2Map/.SC2Mod>` warns when a sequence named by a sound asset's `FacialAnim`/`PortraitAnim` is longer than that sound asset's length minus 0.1 s. Sound lengths are read from WAV, Ogg Vorbis and Ogg Opus; a sound file that is not found is reported as INFO "sound file not found, length unknown". The check does not judge the end frame or the alignment to audio peaks.
- **Talk endings and the loop wrap (`GEN-PORTRAIT-31`):** portrait sequences must loop (`GEN-PORTRAIT-01`), so in the gap between the sequence end and the sound end the first frames of the sequence play again.
  - **Start talk sequences with idle-like frames**, so the wrap does not jump to an open mouth.
  - **Never let a closing frame go past the idle pose** (for example a jaw or mandibles pinched tighter than idle): the following idle frame then reads as a brief reopening.
  - **Measure** the relevant spread (mouth, jaw or mandible opening) per frame through the ending and the wrap into the first frames, and **replace over-closed frames with real source frames at idle width**.
  - **Manual review** of the per-frame measurements and the preview; there is no static check.

- **Lip sync is measured, not assumed (`GEN-PORTRAIT-32`):** after building or retiming a talk sequence, measure the sync instead of trusting the plan.
  - **Measure:** compute a per-frame mouth-open curve of the played frames (mouth, jaw or mandible opening) and the audio RMS envelope in about 10 ms steps, and cross-correlate the two curves to get the offset. Also check discrete events (bites, snaps, roar onsets) against the matching audio onsets or bursts.
  - **Target:** a residual offset of **40 ms or less**. Report the measured residual per line.
  - **Fix only by the measured offset:** when a line is reported as "the animation is too late" (or too early), shift it by the measured offset, not by an estimate. A deliberate 4-frame (167 ms) pull-forward once overshot, so the whole line then ran about 170 ms early.
  - **Check the source first:** check whether the source video is in sync with its own audio. If it is, keep the source timing 1:1 in the flipbook and do not retime it by eye or by a guessed offset.
  - **Manual review** of the measured curves and the preview with audio; there is no static check.
- **No cross-clip splices inside one talk line (`GEN-PORTRAIT-33`):** every frame of one talk sequence comes from that line's own source clip.
  - Splicing frames from a different clip in the middle of a line causes a head-pose jump, and the inserted motion no longer belongs to the audio, which breaks the sync.
  - Use the source clip's own continuation, even if the extra frames need more atlas cells or another atlas. Report the added cells and storage.
  - **Manual checklist item:** for every talk sequence, list the source clip of each frame and confirm that it is one clip (the idle lead-in and the idle end frame excepted), and check the frame-to-frame visual distance inside the sequence for spikes well above the normal frame step, which indicate a pose jump. `portrait_check.py` reads only the built model, which does not record which source clip a flipbook cell came from, and there is no flipbook plan checker in this repository, so this is not checked automatically.

---

## Using `tools/sc2model/portrait_check.py`

```bash
python3 tools/sc2model/portrait_check.py path/to/Portrait.m3 [--json]
python3 tools/sc2model/portrait_check.py path/to/Unit.m3 --unit [--json]
```

Optional thresholds: `--max-bones 120 --max-verts 8000 --max-bytes 1500000`. Optional texture search directory: `--textures-dir DIR`.
Requires `m3studio`'s `io_m3.py` (`--m3studio DIR`, `M3STUDIO_DIR`, or installed Blender add-on).
Exit codes: `0` = no FAIL (WARN allowed), `1` = any FAIL or load error, `2` = `m3studio` not found.

Run the standalone selftest (the in-memory fixtures need no `m3studio`; the real-file tests need `m3studio`'s `io_m3.py` but no Blender, and fail if it is not found):
```bash
python3 tools/selftest_portrait.py
```

---

## Pre-delivery checklist for portrait models

- [ ] `python3 tools/sc2model/portrait_check.py <Portrait>.m3` exits `0` (or every remaining WARN is explained honestly).
- [ ] All portrait sequences (`Stand`, `Stand` variants, `Talk` variants) have `SEQS.flags & 0x1 == 0` (`GEN-PORTRAIT-01`).
- [ ] Background is one opaque quad (4 verts), empty `layer_diff`, only `layer_emis1` (~256×256 DXT1), `uv_source_related == 0`, `LAYR.flags == 236 (0xec)`, `color_value == (0,0,0,0)`, `hdr_emis == 1.0`, `blend_mode == 0`, plain `MAT_` flags (`GEN-PORTRAIT-02`).
- [ ] No team colour blend mode (`TEAMEMIS`/`TEAMDIFF`) and no `ARGB` opaque diffuse mask (`blend_mode == 0`) in the portrait; `ARGB` only on alpha-blended materials (`blend_mode != 0`). Any statement about team colour in the delivery is based on this build's own file, and no checker WARN was ignored (`GEN-PORTRAIT-03`).
- [ ] No `LITE` lights; lighting uses `layer_envi` + `layer_envi_mask` (`GEN-PORTRAIT-04`).
- [ ] All non-placeholder `AnimationReferenceHeader.id` values are unique (`GEN-PORTRAIT-05`).
- [ ] No `CHAR`/section aliasing between layers and no zeroed `LAYR` copies (`GEN-PORTRAIT-06`).
- [ ] All `SD*` tracks end at their sequence's `anim_ms_end` (`GEN-PORTRAIT-07`).
- [ ] `CameraPortrait` (+ `CameraAvatar`) is zoomed in on the face like stock unit portraits (for example the Hydralisk): the head fills most of the tall frame (about 152:232), the face (eyes, mouth or teeth) is readable in a slight half-profile and not hidden by crests or horns, it is not a wide head-and-torso shot, the whole head silhouette is inside the frame and centred, the background is still readable around it, the head's share of the frame was measured against the stock render, and head detail was raised for the bigger head (texel density, eye glow only if the design has eyes, anchored teeth rows), the empty headroom above the head was measured on a tall-aspect render against a stock portrait at the same aspect (at most about 5% of the frame height, fix above about 8%, head reaching the top edge like the stock Hydralisk portrait) and no top corner has a large empty square (side 25% or more of the frame height) (`GEN-PORTRAIT-08`).
- [ ] Bone count, vertex count, and file size are checked against stock range (~60 bones, ~2.2–2.6k verts, ~0.4–0.6 MB) and map size budget (`GEN-PORTRAIT-09`).
- [ ] Every test map has a loading/minimap preview image, no auto-select, one change per unit for crash isolation, no known-broken variants, and big visible labels (`GEN-PORTRAIT-10`).
- [ ] Comparison images show real stock reference art (reference only, never embedded), and delivery includes an honest self-reviewed verdict and states that static checks are not in-game proof (`GEN-PORTRAIT-11`).
- [ ] Teeth are visibly anchored in a jaw/gum line, arranged in rows, and match the mouth's brightness/lighting; a close-up mouth crop in several idle frames was compared side by side with the stock reference, any mouth defect is named, and the verdict explicitly covers eyes, mouth/teeth, head silhouette, and framing centre (manual review, `GEN-PORTRAIT-12`).
- [ ] Framing matches stock portraits and the user's reference, and a technical fix pass kept the accepted look: compared against the original user reference AND the last accepted version (not only the stock reference), with any regression (framing, background, mouth, skin colour/material) named in the verdict (manual review, `GEN-PORTRAIT-08`, `GEN-PORTRAIT-13`).
- [ ] Camera bones use the stock orientation (+X right, +Y up, -Z forward): `portrait_check.py` reports no camera-direction WARN (`GEN-PORTRAIT-08`).
- [ ] A portrait rebuilt from a raw or earlier source was diffed field by field against the last accepted version, and every previously accepted fix is still present (`GEN-PORTRAIT-14`).
- [ ] All `SEQS` bounding spheres are non-zero (`radius > 0`, `min != max`, `GEN-PORTRAIT-15`), no `REGN` exceeds 40 bone lookups unaddressed (`GEN-PORTRAIT-16`), no textured `layer_emis1` has zero/duplicate `AnimRef` ids or unreviewed v29+ usage (`GEN-PORTRAIT-17`), no used material has `layer_diff` `entries = 0` or zero v29+ `uv_triplanar_scale` (`GEN-PORTRAIT-18`), camera bones have no animated/valid refs missing `STC` tracks (`GEN-PORTRAIT-19`), and clipping/textures are within limits (`GEN-PORTRAIT-20`).

## Portrait look rules (`GEN-PORTRAIT-21`..`29`)

- **GEN-PORTRAIT-21** Portrait normal maps need readable macro forms: large shapes (brow ridges, cheek plates, jaw, scales, scars) must read at portrait size, with a macro/micro detail ratio of at least 0.45 (stock Hydralisk portrait about 0.57). The detail must be isotropic, not stretched, and not flat noise without large forms. Manual review: compare the normal map and a render with the stock portrait; no automatic check (measuring the ratio needs the texture and a render).
- **GEN-PORTRAIT-22** Wet organic skin uses an envi reflection layer plus an envi mask with Fresnel. Stock Hydralisk portrait: filled layer_envi (reflection), envi mask taken from the diffuse alpha, Fresnel exponent about 2.0, fresnel_min 0.1, fresnel max offset 0.9. Static check: portrait_check.py warns for each used opaque textured non-background, non-eye material without a filled layer_envi, without a filled layer_envi_mask, or whose envi mask and envi layer both have fresnel_type 0; INFO when the envi mask does not use the alpha channel.
- **GEN-PORTRAIT-23** Portrait material flag bits: 0x4 = unfogged, 0x8 = two_sided, 0x10 = unshaded. Stock Hydralisk portrait body material uses 0x4 (unfogged). Set these deliberately; an unshaded (0x10) body loses lighting and looks flat. Static check: portrait_check.py emits INFO listing unshaded non-background materials so the author confirms it is intended.
- **GEN-PORTRAIT-24** This rule applies only if the creature design or reference actually has eyes. Never add eyes or other anatomy the reference lacks just to match a stock portrait. If the design has glowing eyes, they are an additive (blend_mode 2) emissive layer, not an opaque dark bitmap. Stock Hydralisk portrait eyes: blend_mode 2, layer_emis1 with an emissive colour and no diffuse bitmap. Static check: portrait_check.py warns for a used material whose name contains 'eye' that is not additive and is not an opaque material with a textured emissive layer (opaque eyes with a textured emissive layer, as in another stock portrait, are accepted).
- **GEN-PORTRAIT-25** Spend triangles and texture UV space on the head/bust, the focus of the portrait: the focus area should fill more than 80% of the UV space, and the head should hold most of the triangles. A portrait whose head is a small share of the triangles or of the UV space looks soft and low-detail in the zoomed face view. Manual review with a UV layout and triangle counts per region; no automatic check (the checker cannot tell which regions are the head).
- **GEN-PORTRAIT-26** Avoid baked internal lights that flatten the portrait into one hue. Stock portraits use 0 internal LITE lights and a varied palette (for example dark chitin, warm bone, orange eyes). Static check: portrait_check.py warns when a portrait defines internal LITE lights (GEN-PORTRAIT-04 also warns); the palette variety is a visual review against the stock portrait.
- **GEN-PORTRAIT-27** Idle (Stand) loops last 3-6 s with clearly visible motion, not about 2 s with only 2-4 degrees of motion. Static check: portrait_check.py warns when a Stand sequence is shorter than 3 s and emits INFO when it is longer than 6 s; the amount of visible motion is a visual review of the preview video.
- **GEN-PORTRAIT-28** Engine limits for portrait looks: the StarCraft II portrait shader is Blinn-Phong style, with no PBR materials and no subsurface scattering. A realistic HDR look depends on the in-game lighting and environment reflection, so judge portrait materials in the game or in a render that matches it, and do not promise PBR or subsurface effects. Manual note; explain these limits before building a portrait look.
- **GEN-PORTRAIT-29** Reference before stock lessons: before applying any stock-derived look lesson (for example eye glow, eye line in framing, or other features taken from a stock portrait), check the creature's own reference or design. Stock lessons adapt to the design; they never add, remove or reshape anatomy against it. A creature whose design has no eyes gets no eyes and no eye glow. Manual review.
- [ ] Structural integrity: `python3 tools/sc2model/m3_struct_check.py <Portrait>.m3` exits `0`. A portrait can pass `portrait_check.py` and still crash the game when its unit is selected: `STC` anim_ref type indices by name (`SDFG` 11, `SDMB` 12), one `0xFFFF` `cameras_addon` entry per camera, `geometry_visible` on `MAT_` v17+, skinned flag `0x800` on bone lookup bones, `REGN.root_bone` = first lookup entry, no bone scale of exactly 0 (about 0.001 instead); after a crash, diff every section against the last model that worked in game (`docs/knowledge/sc2-m3-animation-design.md` section 12).
- [ ] Flipbook/video portrait: one talk sequence per voice line with unique names (`Talk`, `Talk B`, `Talk C`, ...; numbered names like `Talk 01` are random variants), each at most the sound length minus 0.1 s, ending on the idle frame, mouth openings aligned to the audio peaks, and each line's `SoundData` asset wired via `FacialAnim`/`PortraitAnim` to its sequence; `portrait_check.py <Portrait>.m3 --sound-data <SoundData.xml | folder | archive>` reports no `GEN-PORTRAIT-30` WARN. The cut at the sound end was observed in game; per-line sequences are not yet confirmed in game (`GEN-PORTRAIT-30`).
- [ ] Flipbook/video portrait: talk sequences start with idle-like frames, no closing frame goes past the idle pose (for example a jaw or mandibles pinched tighter than idle), and the relevant spread was measured per frame through the ending and the loop wrap; over-closed frames were replaced with real source frames at idle width (manual review, `GEN-PORTRAIT-31`).
- [ ] Flipbook/video portrait lip sync measured, not assumed: per-frame mouth-open curve cross-correlated with the audio RMS envelope (about 10 ms steps), discrete events (bites, roar onsets) checked against audio onsets, residual 40 ms or less per line; a retiming shifts only by the measured offset; if the source video is in sync with its own audio, its timing is kept 1:1 (manual review, `GEN-PORTRAIT-32`).
- [ ] Flipbook/video portrait: no talk sequence splices frames from a different source clip inside the line; the source clip's own continuation is used even if it needs extra atlas cells; source clip per frame listed and frame-to-frame visual distance checked for spikes (manual checklist item, `GEN-PORTRAIT-33`).

## Additional portrait and alternative rules (GEN-PORTRAIT-34, GEN-PORTRAIT-35, GEN-ALT-01)

- [ ] **Readable details (GEN-PORTRAIT-34):** view each added detail at the actual in-game portrait size and decide what a viewer would read it as. Remove or redesign any detail that reads as anatomy the reference design does not have.
- [ ] **Storage report (GEN-PORTRAIT-35):** every portrait delivery states the size of the model plus its textures and the total, measured from the delivered files; report each portrait type separately.
- [ ] **Alternatives (GEN-ALT-01):** when an alternative is requested, keep the approved version unchanged alongside it under a distinct name.
