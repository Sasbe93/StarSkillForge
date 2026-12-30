# tools/sc2model: StarCraft II .m3 model checks and preview

Small generic tools for checking and previewing StarCraft II model files (`.m3`) exported with the m3studio Blender
add-on. The workflow they belong to is described in `skills/sc2-model-building/SKILL.md`; animation rules are in
`docs/knowledge/sc2-m3-animation-design.md`. Dependencies (Blender 4.2, m3studio, ffmpeg, numpy, Pillow): `DEPENDENCIES.md`.

m3studio is not part of this repository. The scripts only import its `io_m3.py`; they find it through
`--m3studio <folder containing io_m3.py>`, the environment variable `M3STUDIO_DIR`, or the installed Blender add-on folders.

Run everything from the repository root. Blender scripts need a display because m3studio does not load in plain
background mode: use `xvfb-run -a` on headless Linux (on a desktop, run `blender` normally). The Blender scripts end
Blender themselves. All checks are static: they do not replace a test in StarCraft II.

| Script | Runs in | Purpose |
|---|---|---|
| `m3common.py` | Python | shared helper: finds m3studio, loads `io_m3`, decodes M3 strings (imported by the others) |
| `make_sample.py` | Blender | generates a tiny sample `.m3` to try the tools |
| `fill_seq_bounds.py` | Blender | fills empty per-sequence bounding spheres |
| `m3_inspect.py` | Python | lists model contents and checks the load/save round trip |
| `facing_check.py` | Python | facing (-Y forward) and visibility check |
| `preview_video.py` | Blender + ffmpeg | preview video with every sequence once |
| `size_proxies.py` | Python (+ Pillow for PNG) | size sheets with simplified Zergling, Hydralisk and Ultralisk silhouettes (`docs/knowledge/sc2-unit-size-proxies.md`) |
| `check_size_budget.py` | Python | archive size of a map or mod, largest imported files, warning above a configurable budget (default 30 MB) (`docs/knowledge/sc2-custom-model-size-budget.md`, `GEN-MODELSIZE-01`..`04`) |
| `portrait_check.py` | Python | static checks for SC2 `.m3` unit portraits: looping, background quad, team colour, lights, unique anim IDs, layer aliasing/zeroed copies, track end, camera, budget (`docs/knowledge/sc2-portrait-models.md`, `GEN-PORTRAIT-01`..`09`) |
| `portrait_loop_check.py` | Python + ffmpeg/ffprobe | generated portrait idle loops: loop seam, motion, colour drift and audio streams (GEN-PORTRAIT-36..39) |
| `unit_pose_check.py` | Python | warnings for visible burrow poses and asymmetric mirrored bones in mode-switch animations, also run by `portrait_check.py --unit` (`GEN-MODEL-BURROW-01`, `GEN-MODEL-SYMMETRY-01`) |
| `m3_struct_check.py` | Python | structural integrity of hand-built or procedurally edited `.m3` models: `STC` anim_ref type indices, track references, `cameras_addon`, `MAT_` `geometry_visible`, skinned bones, `REGN.root_bone`, zero bone scales, mesh and sequence consistency (`docs/knowledge/sc2-m3-animation-design.md` section 12) |

## make_sample.py

```
xvfb-run -a blender --factory-startup --python tools/sc2model/make_sample.py -- /tmp/m3sample/Sample.m3
xvfb-run -a blender --factory-startup --python tools/sc2model/make_sample.py -- /tmp/m3sample/Sample_rot180.m3 --rotate-180
```

Builds a simple creature from primitives: head towards -Y (forward), a 4-bone rig, a `Ref_Head` attachment, one opaque
material with a generated `Sample_Diffuse.png` next to the `.m3` (alpha = team-colour mask), and the sequences
`Stand`, `Walk`, `Attack`, `Death`, `Birth`. Everything is generated procedurally. `--rotate-180` applies a 180 degree
rotation around Z before export, so the model faces +Y: `facing_check.py` must FAIL on it (negative test).
`--save-blend` also saves the Blender scene. Keep the output outside the repository.

## fill_seq_bounds.py

```
xvfb-run -a blender --factory-startup --python tools/sc2model/fill_seq_bounds.py -- model.m3 [--out out.m3 | --in-place]
    [--samples 16] [--pad 0.02] [--keep-existing] [--force]
```

Imports the model, evaluates the meshes on sampled frames of every animation group and writes min, max and radius into
each sequence's bounding sphere. Default output: `<model>_bounds.m3`; the input is unchanged unless `--in-place`.
Refuses to write if loading and saving with `io_m3` is not byte-identical (`--force` overrides). Exit 0 = written with no
empty bounds left.

## m3_inspect.py

```
python3 tools/sc2model/m3_inspect.py model.m3 [more.m3 ...] [--json] [--strict] [--no-roundtrip]
```

Prints bones, attachment points, sequences with their per-sequence bounds (`EMPTY BOUNDS` when the radius is 0),
divisions, regions, batches, material references, standard materials (flags, blend mode, diffuse path and channels),
model bounds, and `ROUNDTRIP IDENTICAL` or `ROUNDTRIP DIFFERENT`. Exit 1 = load failed, or DIFFERENT with `--strict`;
2 = m3studio not found.

## facing_check.py

```
python3 tools/sc2model/facing_check.py model.m3 [--diffuse texture.dds|png] [--building] [--head-attachment Ref_Head] [--json]
```

Checks that the `Ref_Head` attachment and the front end of the mesh are on the -Y side of the mesh centre in `Stand`, and
that the head stays in front during `Walk`. Also checks that every region is drawn by a visible material, that large
parts are not culled when seen from above (single-sided surfaces facing down), and, for alpha blend/test materials with
`--diffuse`, that the diffuse alpha does not hide a region. Prints `FACINGCHECK PASS` or `FAIL`. Exit 0 = PASS, 1 = FAIL,
2 = error. `--building` skips the facing test.

## preview_video.py

```
xvfb-run -a blender --factory-startup --python tools/sc2model/preview_video.py -- model.m3 --out preview.mp4
    [--diffuse texture.png] [--size 512] [--fps 30] [--sequences Stand,Walk] [--loops 1] [--view three-quarter|side|front]
    [--texture-dir DIR] [--frames-dir DIR] [--keep-frames] [--no-captions]
```

Imports the `.m3` with m3studio and renders it with Workbench from the front (-Y) side, about 55 degrees down. Every
animation group is played once in file order with its name as a caption. The diffuse texture is `--diffuse`, otherwise the
material's diffuse bitmap is searched next to the model; without one the model is grey. Encodes H.264
(`libx264`, `yuv420p`, `+faststart`) and decode-checks the MP4 with ffmpeg. Prints `PREVIEW OK` or `PREVIEW FAIL`.

## size_proxies.py

```
python3 tools/sc2model/size_proxies.py sheet --out /tmp/size_sheet.png [--light] [--model new_unit.obj --model-name "New unit"]
python3 tools/sc2model/size_proxies.py check
```

Renders a side-view size sheet with simplified silhouettes of Zergling, Hydralisk and Ultralisk (traced from the stock
models, minimally altered; 2D single-colour silhouettes with transparency, `size_proxies/*_ref.png`, drawn at the stock heights, with the stock radii); `--light`
uses a light background. A new model can be placed on the far right. Plain Python, Pillow only for PNG output.
Details: `docs/knowledge/sc2-unit-size-proxies.md`.

## portrait_check.py

```
python3 tools/sc2model/portrait_check.py model.m3 [more.m3 ...] [--unit] [--json]
    [--max-bones 120] [--max-verts 8000] [--max-bytes 1500000]
```

Static checker for unit portrait models (`GEN-PORTRAIT-01`..`09`). With `--unit`, relaxes portrait-only rules
(keeps `Stand` looping, emissive `uv_source_related`, layer aliasing/zeroed copies, and track `fend`).
Also checks visible burrow poses and symmetric mode-switch animations (`GEN-MODEL-BURROW-01`, `GEN-MODEL-SYMMETRY-01`). A designed asymmetry recorded in the design note can be passed with `--allow-asymmetry "<left bone>/<right bone> :: <specific reason>"`. Selftest: `python3 tools/selftest_unit_poses.py` (needs m3studio).
The main checks tools/checks/run_all.py and tools/checks/check_mod.py run this unit mode automatically on imported unit and building models.
Exit 0 = no FAIL (WARN allowed), 1 = any FAIL or load error, 2 = m3studio not found.
Selftest (synthetic fixtures, no m3studio/Blender required): `python3 tools/selftest_portrait.py`.

## m3_struct_check.py

```
python3 tools/sc2model/m3_struct_check.py model.m3 [more.m3 ...] [--json]
```

Structural integrity check for hand-built or procedurally edited `.m3` models, including portraits: a model can pass
`portrait_check.py` and still crash StarCraft II on load. Checks `STC` anim_ref type indices (fixed `SD*` order by name,
`SDFG` 11, `SDMB` 12), that every anim_ref points to an existing track and every track is referenced once, one `0xFFFF`
`cameras_addon` entry per camera, `geometry_visible` (`0x80000000`) on `MAT_` v17+ materials used by a batch, the skinned
flag `0x800` on bone lookup bones, `REGN.root_bone` equal to the first lookup entry, no bone scale of exactly 0, and
reference, mesh and sequence consistency. Prints `M3STRUCT PASS` or `FAIL`. Exit 0 = no FAIL (WARN allowed), 1 = any FAIL
or load error, 2 = m3studio not found. Static checks do not prove that a model loads in StarCraft II.
Selftest (synthetic fixtures written with `io_m3` into a temp folder): `python3 tools/selftest_m3_struct.py`.
