# Blender workflow: viewing, textures, previews, measurements, import and export (StarCraft II)

Use this quality standard whenever an agent uses Blender to look at, build, change or measure a model, texture or map.
Before building, tell the user the engine limits, what works, what does not, and realistic alternatives. Research an
unfamiliar format or feature first and compare against a real stock reference.

> **A Blender render is a preview, not proof of how the asset looks in the game.** Blender does not reproduce every
> StarCraft II shader, light, camera or animation effect. Check the final file in the editor and in game, and say
> plainly in the delivery when it has not been tested in game. Mark any procedure or result that you have not verified
> as **unverified**.

## 1. Choosing and starting Blender

- Locate Blender explicitly. It may not be on the shell's PATH; it can be an unpacked download:
  ```sh
  BLENDER="$(command -v blender || true)"
  [ -n "$BLENDER" ] || BLENDER=/path/to/blender-4.2.3-linux-x64/blender
  "$BLENDER" --version
  ```
  Record the version in the run log with `print(bpy.app.version_string)`.
- Add-ons are installed per Blender version. In the environment checked for this guide, m3studio was installed for
  Blender 4.2.3 LTS and not for Blender 5.3.1. Use 4.2 LTS for the M3 tools here; Blender 5.3 can be used for generic
  GLB viewing and rendering. Other m3studio/Blender 5 combinations are **unverified**.
- Use plain background mode for generic viewing, GLB import, measurements and renders:
  ```sh
  timeout 300 "$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 \
      --python view.py -- /abs/path/input.glb /abs/path/out.png
  ```
- m3studio creates GPU drawing resources when it loads and fails under plain `-b` ("GPU functions for drawing are not
  available in background mode"). On headless Linux, start Blender without `-b` on its own virtual display:
  ```sh
  timeout 300 xvfb-run -a "$BLENDER" --factory-startup --disable-autoexec --python-exit-code 1 \
      --python tools/sc2model/preview_video.py -- /abs/path/model.m3 --out /abs/path/preview.mp4
  ```
  Never use or stop another session's shared desktop display. Without `-b`, Blender does not quit by itself after the
  script, so end the script explicitly (flush output, then `os._exit(code)`, as the tools in this repository do) and keep a
  timeout on the outer command.
- `--factory-startup` makes settings repeatable; enable the required add-ons from the script. Disable automatic script
  execution for files from other sources. Only open untrusted `.blend` files with care.
- Read script arguments after `--`. Use absolute paths for inputs and outputs.

## 2. Making scripts fail visibly

The add-on failure above is silent unless the script checks it: `addon_utils.enable()` returned `None`, and Blender
still exited with code 0. An uncaught Python exception in a `--python` script also ended background Blender 4.2.3 with
code 0 in a test; `--python-exit-code 1` changed that to 1.

```python
import addon_utils
import bpy

def require_m3studio():
    try:
        addon = addon_utils.enable('m3studio', default_set=False)
    except Exception as exc:
        raise RuntimeError('m3studio could not be enabled: %s' % exc)
    if addon is None or not hasattr(bpy.types.Object, 'm3_animation_groups'):
        raise RuntimeError('m3studio is not loaded; use the matching Blender version and, on headless Linux, xvfb-run -a')
    return addon

require_m3studio()
```

- Also check one operator or property that the add-on registers. With `default_set=False`, the add-on need not appear
  in the saved preferences, so the preferences list alone is not a reliable test.
- If an add-on is enabled with `bpy.ops.preferences.addon_enable(module=...)`, check for `'FINISHED'` in the result and
  for the registered property.
- Write renders to a new output folder or a new file name, so an old file cannot pass as the new result. Check that
  every expected output exists, is non-empty, opens as an image and has the requested size.
- Read the log as well as the exit code. Resolve every checker warning, and report any that remains. Some add-ons print
  log noise even on success; explain such noise only after confirming that the written output is correct.
- `python3 tools/lint_blender_addons.py --selftest` runs in the repository selftests. It flags Python files and Python
  code blocks in Markdown that enable an add-on without immediately checking the result and stopping on failure. Pass
  paths to lint your own working scripts too. It is a cheap static check and cannot prove that an add-on loads.

## 3. Blender as a headless viewer

Start with a clean scene and make the first pass a diagnostic one:

1. Import the file and list objects, types, parent relationships, dimensions, world locations, materials and images.
2. Render front, back, left, right, three-quarter and top views, plus an approximation of the game camera. Label each
   view with its direction.
3. Render a plain clay (single-colour) or Workbench view to judge the silhouette and separate shape from texture.
   Add a wireframe or X-ray view when topology or bones need checking.
4. Compare the asset with the user's reference. Do not add anatomy or details that the design does not have.

Blender cameras look down their local **-Z** axis, with local **+Y** up. StarCraft II models face **-Y**; +Z is up.
An orthographic camera is best for measuring views:

```python
import math
from mathutils import Vector

def aim(cam, centre, azimuth_deg, elevation_deg, distance):
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    # azimuth 0: camera on the -Y side, looking at the front of a -Y-facing model
    offset = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = Vector(centre) + offset * distance
    cam.rotation_euler = (Vector(centre) - cam.location).to_track_quat('-Z', 'Y').to_euler()
```

Set `clip_start` and `clip_end` to fit the scene. The default range (0.1 to 1000 in both Blender versions checked) can cut
off very small close-ups or very large scenes. Scale clipping with the model.

## 4. Cameras, portraits and map views

- Render what the player will see in the same aspect ratio as the game. Always set `resolution_percentage = 100`
  (or document a reduced value) and `pixel_aspect_x = pixel_aspect_y = 1`.
- **Portraits:** the StarCraft II portrait window is tall, about **152x232** (width:height about 0.655). Render through
  the exported `CameraPortrait` at 152x232 or an integer multiple such as 456x696 or 608x928, never square. Set
  `camera.sensor_fit = 'VERTICAL'` and `camera.angle_y` to the exported vertical field of view. Zoom in on the face as
  stock portraits do; keep little empty space above the head. Check the image at the real size as well as enlarged.
  See [sc2-portrait-models.md](sc2-portrait-models.md).
- **Game camera:** `tools/sc2model/preview_video.py` uses an orthographic three-quarter view 55 degrees above the ground
  as an approximation. Its default square output is for general animation review; render a separate tall video for a
  portrait. The exact in-game camera varies with the map and zoom, and the approximation is **unverified** as a match
  for any particular map.
- **Top-down maps:** place an orthographic camera straight above the centre with rotation `(0, 0, 0)`, so +Y is up and
  +X is right in the image. Set the image aspect to the map width:height ratio, so there are no unintended black bars
  and no stretching. Set `sensor_fit` explicitly and choose `ortho_scale` to cover the longer side of the map. Raise
  `clip_end` above the camera distance plus the terrain depth. Mark north, scale and the playable boundary. Put labels,
  coordinates and the legend in separate strips outside the map. Keep a separate oblique view for cliffs, ramps and
  overhangs. The Pillow renderer `tools/lib/sc2forge/render.py` already makes a top-down map image without Blender.

## 5. Choosing a render engine

Measured once on a CPU-only machine with Blender 4.2.3, a single untextured test mesh at 456x696, in background mode:

| Engine | First frame | Second frame | Use |
|---|---|---|---|
| Workbench | 0.67 s | 0.32 s | Quick viewing, silhouettes, long animation and turntable sequences |
| Cycles, 24 samples, denoising, CPU | 2.19 s | 2.06 s | Lit preview of colours, roughness, emission and transparency |
| Eevee Next (`BLENDER_EEVEE_NEXT`), default samples | 10.35 s | 8.38 s | Optional; slower than Cycles on this CPU-only setup |

These are indicative only; real models take longer and other hardware differs. Set `scene.cycles.device = 'CPU'` when no
GPU is available. Engine identifiers change between versions: Blender 5.3.1 reports `BLENDER_EEVEE` instead of
`BLENDER_EEVEE_NEXT`. The list of engine identifiers in Blender's RNA metadata did not show every usable engine in the test
(it listed only Eevee, although Workbench and Cycles rendered), so do not use that list alone to decide availability.
Try assigning the engine and fall back explicitly.

Workbench setup:
```python
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'TEXTURE'
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
```

Workbench does not show the full node material. Use Cycles when the question is about transparency, emission, normal

**Black previews (GEN-RENDER-01):** The default Blender setup can render M3 previews black. In the Workbench setup above, load the model's own diffuse texture and make that image texture node the active node of the material, or use EEVEE with lights aimed at the model. Check every rendered image and every video frame with `python3 tools/sc2model/render_sanity.py <paths>`; render again if it fails.
maps or highlights, and state which engine made each image.

**Colour management:** the default view transform in the tested scenes was `AgX`. It changes how colours look. Use
`Standard` to judge texture colours, or keep the same transform, look, exposure and lighting across every compared image.
Record the choice. Do not "correct" a texture from a render made with unknown colour settings.

## 6. Inspecting textures and materials

1. **Decode the actual game files.** Use the texture that will be exported or, for final review, the file extracted
   from the delivered archive. Decode DDS to PNG with Pillow, which reads common DXT/BC formats:
   ```python
   from PIL import Image, ImageOps

   im = Image.open('Unit_Diffuse.dds')
   im.load()
   print(im.format, im.mode, im.size, im.getchannel('A').getextrema() if 'A' in im.getbands() else 'no alpha')
   rgba = im.convert('RGBA')
   rgba.save('Unit_Diffuse.png')                       # lossless copy with alpha
   rgb = rgba.convert('RGB')
   rgb.save('Unit_Diffuse_rgb.png')                    # colour only
   alpha = rgba.getchannel('A')
   alpha.save('Unit_Diffuse_alpha.png')                # black = 0, white = 255
   ImageOps.invert(alpha).save('Unit_TeamMask.png')    # white = team colour, for opaque SC2 diffuse layers
   ```
   If the decoder fails on a format, stop or use another decoder and say which; do not substitute the source PNG.
2. **Show every channel separately:** RGB colour, alpha, and the meaning of the alpha in this material. Composite real
   transparency over a checkerboard or over light and dark backgrounds. Report the minimum, maximum and the share of
   masked texels.
3. **StarCraft II team colour:** on an opaque standard material with ARGB channels, the diffuse alpha is the team-colour
   mask: 0 = full team colour, 255 = untinted. On alpha-blended or alpha-tested materials, alpha is transparency. Do not
   wire a team-colour mask into Blender transparency. Prepare a separate preview image for each player colour with
   `Image.composite(rgb, team_colour_image, alpha)`, or mix in the material nodes. Show several contrasting player colours
   in a separate still comparison sheet and check that the tint stays inside the intended parts. Portraits follow their
   own stricter rule in [sc2-portrait-models.md](sc2-portrait-models.md).
4. **Other maps:** view normal, specular, emissive and environment masks as separate images. Set colour textures
   (diffuse, emissive colour) to `sRGB` and data textures (normal, specular masks, roughness, environment masks) to
   `Non-Color`. Check which channels a compressed normal map stores before reconstructing it. The green-channel direction
   expected by each target must be checked against a stock texture; if it was not checked, label the preview
   **unverified**.
5. **Missing textures:** fail or clearly mark a preview with a missing texture. Check for pink error output and for
   `image.size` equal to zero. A grey or stand-in colour must be labelled as such.
6. **UVs:** overlay the UV islands on the texture, check stretching with a checker texture, and look for seams. Verify
   the vertical direction: Blender UV coordinates start at the bottom left, while image pixels and Pillow start at the
   top left.
7. **Compression round trip:** decode the written DDS and compare it with the source. Compression changes values
   slightly; check both colour and mask. Record dimensions, format, mipmaps and file size.
8. **Baking:** bake high-detail normals, ambient occlusion or combined materials with Cycles into a new image of the
   target size. Add margin beyond UV islands to avoid seams. Inspect the baked image and the baked model. Keep the source.

Blender's `image.pixels` data starts with the bottom row. Use Pillow and `numpy` for off-line channel analysis.
When saving analysis renders, save as PNG (lossless); use JPEG only for smaller delivery copies where loss is acceptable.

## 7. Single-sided materials and back faces

- Many preview setups show both sides of every face, which hides holes that appear in game. Check the exported material
  flags: StarCraft II `MAT_` flag `0x8` means two-sided. Thin wings, membranes and fins need a two-sided material or real
  back faces.
- Render a diagnostic image with back faces clearly marked or removed, matching each game material. In Cycles, a
  **Geometry** node provides a `Backfacing` output; use it to show back faces in a bright colour or make them transparent.
  Check every engine separately: do not assume that one flag, such as `material.use_backface_culling`, affects
  Workbench, Eevee and Cycles in the same way.
- Include the game camera, top view, underside and opposite sides. Run `tools/sc2model/facing_check.py` as well.
- Check mirrored parts and negative scales. Applying a negative scale or mirroring can reverse winding; recalculate
  normals only on the parts that need it and compare before and after.
- Diagnostic material overrides must not be exported. Work on a copy or restore the original materials.

## 8. Measurements: bounds, height, orientation and intersections

Measure the evaluated mesh in world space, after modifiers and animation. Transforming each object's bounding box is a
quick, conservative estimate; exact measurements use the vertices:

```python
import math
import bpy

def world_bounds(objects):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    count = 0
    for obj in objects:
        if obj.type != 'MESH':
            continue
        ev = obj.evaluated_get(dg)
        mesh = ev.to_mesh()
        try:
            for v in mesh.vertices:
                p = ev.matrix_world @ v.co
                for i in range(3):
                    if not math.isfinite(p[i]):
                        raise ValueError('non-finite vertex in ' + obj.name)
                    lo[i] = min(lo[i], p[i])
                    hi[i] = max(hi[i], p[i])
                count += 1
        finally:
            ev.to_mesh_clear()
    if not count:
        raise ValueError('no mesh vertices')
    return lo, hi
```

- Exclude ground planes, lights, cameras, helpers and portrait background quads from the measured objects.
- Report width, length and height in game units, as well as the lowest and highest point. Height above ground is
  `hi[2]`; the size of the bounding box is `hi[2] - lo[2]`. These differ for flying or sunken models. Apply the in-game
  actor scale when comparing with the game.
- Put ground units' feet at z = 0. StarCraft II models face **-Y**; invert neither axis silently.
- Repeat for every animation, including first and last frames and the extremes (Death, Attack, Burrow). Sampled frames
  can miss a peak between samples; add a margin and measure more frames for fast motion. Compare with the bounds stored
  in the exported file. See `tools/sc2model/fill_seq_bounds.py`.
- Count triangles on the evaluated, triangulated mesh, and count bones, materials and unweighted vertices. Check skin
  weights sum correctly and that no vertex exceeds the target's limits.
- Use ray casts (`scene.ray_cast` or `mathutils.bvhtree.BVHTree`) to find what is visible at a pixel, floating parts,
  gaps, overlapping surfaces and intersections. Project points with `bpy_extras.object_utils.world_to_camera_view` to
  measure framing, headroom and clipping.
- Validate a comparison checker on two identical inputs first; it must report no difference.

## 9. Side-by-side comparison sheets and captions

- Show the **real stock reference**, the user's reference and, for a revision, the last accepted version. Simplified
  silhouettes are useful for planning but do not replace the real reference. Keep stock assets local.
- Render models **next to each other at real unit scale**: one scene, one ground plane at z = 0, one camera, the same
  facing and the same pose (normally Stand). Multiply by each unit's in-game scale. Do not normalize each model to fill
  its own panel. If separate images are necessary, use identical orthographic scale and alignment and say so.
- Use the same lighting, engine, colour settings and resolution for all panels. Add a scale marker or measured heights.
- Keep each panel's aspect ratio when composing; pad instead of stretching. For portraits, keep the tall aspect and add
  a copy at actual size when judging small details.
- Draw a difference image or overlay to find unintended changes. A technical fix must keep the accepted look.
- **Labels:** name every panel, its version and the view. State approximations in the caption (for example "Blender
  preview, no game effects").
- **Captions and titles must never be cut off.** Reserve separate title and caption bands above or below the images.
  Measure text with `draw.textbbox()`, wrap or enlarge the canvas, and fail if the box lies outside its band or overlaps
  another label or the subject. Do not shrink text until it becomes unreadable.
  ```python
  from PIL import ImageDraw, ImageFont

  def draw_centred(canvas, text, band, font, margin=12):
      draw = ImageDraw.Draw(canvas)
      x0, y0, x1, y1 = band
      left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
      w, h = right - left, bottom - top
      if w > (x1 - x0) - 2 * margin or h > (y1 - y0) - 2 * margin:
          raise ValueError('text does not fit: ' + text)
      x = x0 + ((x1 - x0) - w) // 2 - left
      y = y0 + ((y1 - y0) - h) // 2 - top
      draw.text((x, y), text, font=font, fill=(255, 255, 255))
  ```
- **Open and view the final saved image yourself**, including after any cropping, compression or resizing. Check all
  four edges, every title and caption, unwanted black bars, missing objects and readability at the displayed size.
  Write an honest verdict for each image. An automatic bounding-box test does not replace viewing.

## 10. Animation review, turntables and video

- Review every sequence from its first to its last frame, at least from front, side and three-quarter views, using a
  contact sheet across the full timeline. Look for intersections, collapsing joints, inverted left/right motion,
  sliding or floating feet, and pops between sequences. Measure loop closure as the largest vertex distance between the
  first and last frame.
- Keep one fixed camera over a whole clip, framed from the bounds of all frames, so the model does not drift out of view.
- **Turntable:** for `N` frames, rotate by `360 * i / N` for `i = 0 .. N-1`. Do not add a final frame at 360 degrees,
  which duplicates the first frame in a loop. Rotate the camera around the model, or use a separate turntable parent;
  do not change the exported model's orientation.
- Write consecutive numbered PNG frames (`f_00000.png`) into a fresh temporary folder. Preserve real timing: set the
  scene frame rate to the exported animation rate (StarCraft II sequences are usually 30 fps).
- Encode with ffmpeg as H.264, using even width and height:
  ```sh
  ffmpeg -y -v error -framerate 30 -start_number 0 -i frames/f_%05d.png \
      -c:v libx264 -pix_fmt yuv420p -crf 20 -movflags +faststart preview.mp4
  ffmpeg -v error -i preview.mp4 -f null -
  ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,pix_fmt,width,height,nb_frames:format=duration,size \
      -of default=nw=1 preview.mp4
  ```
- Keep each preview MP4 **under 25 MB** (25,000,000 bytes), and respect any smaller delivery limit. Measure the actual
  file size. If it is too large, shorten repeated loops, raise CRF moderately or reduce resolution, then view it again.
  For a long video, compute a bitrate budget from the duration and use two-pass encoding.
- Check the frame count and duration against the rendered frames. Extract and view several frames from the encoded
  MP4, including the first, a middle frame and the last, to confirm that captions and motion survived encoding.
- If the video has sound, check that audio exists and is in sync by measuring it. Side-by-side videos need the same
  frame rate and synchronized start times.
- `tools/sc2model/preview_video.py` renders every sequence of a re-imported M3 and checks the encoded MP4. Check its
  output size against the 25 MB limit yourself, because the script does not enforce that limit.

## 11. Import, editing, export and round trips

- **Source formats:** import GLB/glTF with Blender's built-in `bpy.ops.import_scene.gltf(filepath=...)`. OBJ and FBX use
  `bpy.ops.wm.obj_import` and `bpy.ops.import_scene.fbx`. Other formats: check that the operator exists in the chosen
  Blender version first. Record the source, author and licence of every asset.
- Record the objects that existed before importing and work with the difference. Fail if the import creates no meshes
  or returns anything other than `FINISHED`. Keep the operator's context valid; the glTF importer can fail in a scene
  without an active object. Import into the factory scene first and remove only the recorded default objects afterwards.
- glTF is Y-up; Blender converts it to Z-up on import and back on export. Check the resulting facing and scale against
  the target game instead of assuming them.
- **M3 import:** use m3studio's `m3studio.io_m3_import.m3_import` as in `tools/sc2model/preview_video.py`. Check the
  imported armature, meshes, animation groups, attachments and cameras.
- **Mesh work:** clean loose geometry, preserve the silhouette when reducing triangles, keep a copy of the original,
  and apply rotation and scale before export. Avoid applying a rigged mesh's transforms without its armature unless you
  verify the result.
- **Rigging and attachments:** inspect joints with front and side X-ray views, run bend tests, check weights, and verify
  attachment points. Show attachment positions as small markers in diagnostic renders only. Blender 4.4 and later use
  slotted actions; check `action_slot` when assigning actions across versions.
- **Export M3** with m3studio to a new file. Never overwrite the last working version. Keep the editable `.blend` and
  texture sources outside the public repository if they contain private or third-party content. Write game texture paths
  exactly as the archive will contain them (`Assets\Textures\Name_Diffuse.dds`).
- **Round trip:** parse the exported file with `tools/sc2model/m3_inspect.py`, run `m3_struct_check.py`,
  `facing_check.py` and, for portraits, `portrait_check.py`. Re-import the exported M3 into a clean scene and compare
  counts, bounds, orientation, materials, texture paths, cameras and animations with the source. Render the final
  previews **from the re-imported exported file**.
- The same applies to interchange exports: export GLB, OBJ or FBX only for the selected objects, then re-import and
  compare. GLB is an interchange format here, not a substitute for the game's M3.
- State facts about textures, team colour or geometry only after inspecting the exact delivered file.
- See [sc2-m3-animation-design.md](sc2-m3-animation-design.md) for animation and structural rules.

### Scripting m3studio data

- **Do not call `bpy.ops.wm.read_factory_settings()` before an m3studio import.** Resetting the scene this way can
  break the subsequent m3studio import. Start a fresh Blender process for each m3studio job, enable and verify the
  add-on, and remove the recorded default objects afterwards.
- **Materials are linked by `bl_handle` strings**, not by collection indices or object assignments. Create each entry
  with `m3studio.shared.m3_item_add(collection, item_name)` so it receives a unique handle. Create texture layers in
  the armature's `m3_materiallayers` and assign their `bl_handle` values to a standard material's `layer_diff`,
  `layer_norm` and `layer_spec`. Link each `m3_materialrefs` entry to its material with `mat_type` and
  `mat_handle` (the material's `bl_handle`). Link a mesh batch in `m3_mesh_batches` to a material reference with
  `batch.material.handle = matref.bl_handle`. Verify after export that every batch still has its intended material
  and textures.
- **Sequences map to animation data through `sequence_transformation_groups`.** In the raw M3, group `i` belongs to
  sequence `i`, and its `stc_indices` list the indices into `sequence_transformation_collections` (STC). Follow this
  mapping instead of assuming that sequence `i` uses transformation collection `i`.
- **Quit every Blender process you started**, on success, on failure and after a timeout. Save needed work first, then
  flush output and exit. Check by the recorded process IDs that Blender and its virtual display have stopped, and stop
  any leftover processes of that run; never stop another session's processes.

## 12. Time, memory and disk budgets

- Render one test frame first. Multiply its time by the planned frame count and decide whether to continue. Run the
  outer command with `timeout`; stop only processes that you started yourself.
- Iterate with Workbench at reduced resolution, and render final stills at delivery size only when framing is fixed.
  Recommended planning budgets (**recommendations, not engine limits**): one Blender process at a time on a shared
  machine, a few minutes for a still-image review, and splitting long animation jobs into resumable parts.
- Check free disk space before rendering a sequence. A rough estimate is the size of a few test PNGs times the frame
  count. Keep a safety margin and stop before the disk fills.
- Keep temporary frames in a dedicated folder outside the repository. After the video is verified, remove only your own
  temporary frames. Do not delete saved source scenes, approved versions or other people's files without permission.
  Disable or clean up Blender backup files only if you created them.
- Free meshes after evaluation (`to_mesh_clear()`). Remove unused data only in a disposable working scene.
- Report the storage of the delivered model and its textures separately from the size of preview renders and videos.
  Follow [sc2-custom-model-size-budget.md](sc2-custom-model-size-budget.md).

## 13. Checklist

- [ ] The Blender version and add-ons are recorded; every required add-on was verified loaded.
- [ ] The final previews were rendered from the re-imported exported file, or the image says which earlier source it shows.
- [ ] Cameras match the in-game aspect; portraits are tall; maps keep their proportions and orientation.
- [ ] Decoded textures, alpha and team-colour masks were viewed separately; no missing textures or unlabelled stand-ins.
- [ ] Back faces, bounds, height, facing, animation extremes and attachments were checked.
- [ ] Comparisons use the real stock reference, the user's reference and the last accepted version at the same scale.
- [ ] Every final image was viewed; no title or caption is cut off; each image has a verdict.
- [ ] Videos decode, have the expected frames and timing, and are under 25 MB.
- [ ] Every preview image and video frame passes `tools/sc2model/render_sanity.py` (GEN-RENDER-01).
- [ ] Render time and disk use stayed within budget; only the agent's own temporary files were cleaned up.
- [ ] Every Blender process started for this work, and its virtual display, has quit; no leftover processes remain.
- [ ] The delivery says that renders are previews and whether the asset was tested in game; unverified points are marked.
