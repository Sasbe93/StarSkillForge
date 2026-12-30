"""Render a preview video of a StarCraft II .m3 model: every animation sequence once, with captions (Blender + ffmpeg).

  xvfb-run -a blender --factory-startup --python tools/sc2model/preview_video.py -- model.m3 --out preview.mp4
      [--diffuse texture.png] [--size 512] [--fps 30] [--sequences Stand,Walk] [--loops 1] [--view three-quarter]
      [--texture-dir DIR] [--frames-dir DIR] [--keep-frames]

The model is imported with m3studio into a clean scene and rendered with the Workbench engine from a camera on the
front (-Y) side, about 55 degrees down (three-quarter view by default; also `side`, `front`). Each animation group is
played once in file order (looping sequences can be repeated with --loops), with the sequence name as a caption at
the top. Textures: --diffuse, else the diffuse bitmap of the first standard material is searched next to the model,
in --texture-dir and by file name under the model's folder.

The frames are encoded with ffmpeg as H.264 (libx264, yuv420p, +faststart) and the MP4 is then decode-checked with
`ffmpeg -v error -i out.mp4 -f null -`. Prints PREVIEW OK or PREVIEW FAIL. Exit code 0 = OK, 1 = failure.
Needs a display for m3studio (xvfb-run on headless Linux; plain `blender -b` fails) and ffmpeg on PATH.
A Blender render is not an in-game view: check the model in StarCraft II as well.
"""
import argparse, glob, math, os, shutil, subprocess, sys, tempfile

import bpy
import addon_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C

FONT_CANDIDATES = ['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
                   'C:/Windows/Fonts/arialbd.ttf', '/Library/Fonts/Arial Bold.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf']


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', help='.m3 file')
    ap.add_argument('--out', required=True, help='output .mp4')
    ap.add_argument('--diffuse', help='diffuse texture image to show on the model')
    ap.add_argument('--texture-dir', help='extra folder to search for the diffuse texture')
    ap.add_argument('--size', type=int, default=512, help='square video size in pixels (default 512, made even)')
    ap.add_argument('--fps', type=int, default=30, help='frames per second (default 30 = SC2 animation rate)')
    ap.add_argument('--sequences', help='comma-separated sequence names to render (default: all, file order)')
    ap.add_argument('--loops', type=int, default=1, help='repetitions of looping sequences (default 1)')
    ap.add_argument('--hold', type=float, default=0.25, help='seconds of the last frame held after each sequence (default 0.25)')
    ap.add_argument('--view', choices=['three-quarter', 'side', 'front'], default='three-quarter')
    ap.add_argument('--elevation', type=float, default=55.0, help='camera elevation in degrees (default 55)')
    ap.add_argument('--frames-dir', help='folder for the rendered PNG frames (default: temporary)')
    ap.add_argument('--keep-frames', action='store_true', help='keep the PNG frames')
    ap.add_argument('--no-captions', action='store_true', help='no sequence name captions')
    C.add_m3studio_arg(ap)
    return ap.parse_args(argv)


def find_diffuse(model, io, explicit, texture_dir):
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    try:
        sl = io.M3SectionList.load(model)
        m = sl[sl[0][0].model][0]
        rel = None
        for mm in sl[m.materials_standard]:
            if mm.layer_diff.entries:
                rel = C.text(sl[mm.layer_diff][0].color_bitmap, sl)
                break
    except Exception:
        rel = None
    if not rel:
        return None
    base = os.path.basename(rel.replace('\\', '/'))
    stem = os.path.splitext(base)[0]
    dirs = [os.path.dirname(os.path.abspath(model))] + ([texture_dir] if texture_dir else [])
    for d in dirs:
        for ext in ('.png', '.tga', '.dds', '.jpg', '.PNG'):
            p = os.path.join(d, stem + ext)
            if os.path.isfile(p):
                return p
    for d in dirs:
        hits = glob.glob(os.path.join(d, '**', stem + '.*'), recursive=True)
        hits = [h for h in hits if h.lower().endswith(('.png', '.tga', '.jpg'))]
        if hits:
            return hits[0]
    return None


def main():
    a = parse()
    src = os.path.abspath(a.model)
    out = os.path.abspath(a.out)
    if not os.path.isfile(src):
        print('PREVIEW FAIL: no such file', src); return 1
    if not shutil.which('ffmpeg'):
        print('PREVIEW FAIL: ffmpeg not found on PATH'); return 1
    d = C.find_m3studio(a.m3studio)
    if not d:
        print('PREVIEW FAIL: m3studio not found (install the add-on, see DEPENDENCIES.md, or pass --m3studio DIR)'); return 1
    try:
        addon = addon_utils.enable('m3studio', default_set=False)
    except Exception:
        addon = None
    if addon is None or not hasattr(bpy.types.Object, 'm3_animation_groups'):
        print('PREVIEW FAIL: m3studio add-on did not load (use the Blender version it is installed for; on headless Linux run under xvfb-run -a without -b)', flush=True)
        return 1
    import m3studio.io_m3_import as imp
    io = C.load_io_m3(d)

    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    class Op:
        def report(self, level, msg):
            print('M3REPORT', level, msg, flush=True)
    before = set(bpy.data.objects)
    imp.m3_import(filepath=src, ob=None, bl_op=Op(), opts={'mesh': True, 'effects': True, 'rig': True, 'anims': True})
    new = [o for o in bpy.data.objects if o not in before]
    arms = [o for o in new if o.type == 'ARMATURE']
    if not arms:
        print('PREVIEW FAIL: import produced no armature'); return 1
    arm = arms[0]
    meshes = [o for o in new if o.type == 'MESH']
    sc = bpy.context.scene
    sc.render.fps = a.fps

    # material
    diffuse = find_diffuse(src, io, a.diffuse, a.texture_dir)
    mat = bpy.data.materials.new('preview')
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if diffuse:
        try:
            img = bpy.data.images.load(diffuse)
            tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
            tex.image = img
            mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
            mat.node_tree.nodes.active = tex
            print('DIFFUSE', diffuse, flush=True)
        except Exception as e:
            print('WARN diffuse not loaded:', e, flush=True); diffuse = None
    if not diffuse:
        bsdf.inputs['Base Color'].default_value = (0.55, 0.55, 0.55, 1)
        print('DIFFUSE none (grey shading)', flush=True)
    for me in meshes:
        me.data.materials.clear()
        me.data.materials.append(mat)

    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'TEXTURE' if diffuse else 'MATERIAL'
    sh.show_shadows = True
    sh.show_cavity = True
    size = a.size + (a.size % 2)
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.film_transparent = False
    world = bpy.data.worlds.new('w') if sc.world is None else sc.world
    sc.world = world
    world.color = (0.18, 0.2, 0.22)

    # bounds over all sampled frames of all groups -> camera framing and ground
    groups = [g for g in arm.m3_animation_groups if any(x.action for x in g.animations)]
    if a.sequences:
        want = [s.strip() for s in a.sequences.split(',') if s.strip()]
        missing = [w for w in want if w not in [g.name for g in groups]]
        if missing:
            print('PREVIEW FAIL: sequences not found:', missing, 'available:', [g.name for g in groups]); return 1
        groups = [g for g in groups if g.name in want]
    if not groups:
        print('PREVIEW FAIL: no animation groups with actions'); return 1

    def set_action(g):
        act = next(x.action for x in g.animations if x.action)
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = act
        try:
            if hasattr(arm.animation_data, 'action_slot') and getattr(act, 'slots', None) and len(act.slots):
                arm.animation_data.action_slot = act.slots[0]
        except Exception:
            pass

    mn = Vector((math.inf,) * 3); mx = Vector((-math.inf,) * 3)
    dg = bpy.context.evaluated_depsgraph_get()
    for g in groups:
        set_action(g)
        f0, f1 = int(g.frame_start), int(g.frame_end)
        for f in sorted(set([f0, f1] + list(range(f0, f1 + 1, max(1, (f1 - f0) // 8 or 1))))):
            sc.frame_set(f)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            for me in meshes:
                ev = me.evaluated_get(dg)
                for c in ev.bound_box:
                    p = ev.matrix_world @ Vector(c)
                    mn = Vector(map(min, mn, p)); mx = Vector(map(max, mx, p))
    centre = (mn + mx) / 2
    extent = max((mx - mn).length, 1e-3)

    ground_z = mn.z - 0.002 * extent
    R = extent
    gm = bpy.data.meshes.new('ground')
    gm.from_pydata([(-R, -R, ground_z), (R, -R, ground_z), (R, R, ground_z), (-R, R, ground_z)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new('ground', gm)
    sc.collection.objects.link(ground)
    gmat = bpy.data.materials.new('groundmat'); gmat.diffuse_color = (0.32, 0.34, 0.3, 1)
    gm.materials.append(gmat)

    cam_d = bpy.data.cameras.new('cam'); cam_d.type = 'ORTHO'; cam_d.ortho_scale = extent * 1.15
    cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
    az = {'three-quarter': -35.0, 'side': -90.0, 'front': 0.0}[a.view]
    el = math.radians(a.elevation); azr = math.radians(az)
    dist = extent * 3
    # azimuth 0 = camera on the -Y side (in front of a model facing -Y); negative azimuth = front-left
    offset = Vector((math.sin(azr) * math.cos(el), -math.cos(azr) * math.cos(el), math.sin(el))) * dist
    cam.location = centre + offset
    cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()

    frames_dir = a.frames_dir or tempfile.mkdtemp(prefix='m3preview_')
    os.makedirs(frames_dir, exist_ok=True)
    for old in glob.glob(os.path.join(frames_dir, 'f_*.png')):
        os.remove(old)
    idx = 0
    segments = []
    hold = int(round(a.hold * a.fps))
    for g in groups:
        set_action(g)
        f0, f1 = int(g.frame_start), int(g.frame_end)
        looping = not g.not_looping
        start = idx
        reps = max(1, a.loops) if looping else 1
        for _ in range(reps):
            for f in range(f0, f1 + 1):
                sc.frame_set(f)
                sc.render.filepath = os.path.join(frames_dir, f'f_{idx:05d}.png')
                bpy.ops.render.render(write_still=True)
                idx += 1
        for _ in range(hold):
            sc.frame_set(f1)
            sc.render.filepath = os.path.join(frames_dir, f'f_{idx:05d}.png')
            bpy.ops.render.render(write_still=True)
            idx += 1
        segments.append((g.name, start, idx - 1))
        print(f'  rendered {g.name!r}: frames {f0}-{f1}, {idx - start} video frames', flush=True)

    # GEN-RENDER-01: check the raw frames before captions are added, so a bright caption cannot hide a black frame.
    sanity = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'render_sanity.py')
    pythons = [os.environ.get('STARSKILLFORGE_PYTHON'), 'python3', 'python']
    checked = None
    for py in pythons:
        if not py or not shutil.which(py):
            continue
        probe = subprocess.run([py, '-c', 'import PIL, numpy'], capture_output=True)
        if probe.returncode == 0:
            checked = subprocess.run([py, sanity, frames_dir], capture_output=False)
            break
    if checked is None:
        print('PREVIEW FAIL: GEN-RENDER-01 needs a system Python with Pillow and numpy; set STARSKILLFORGE_PYTHON to it')
        return 1
    if checked.returncode:
        print('PREVIEW FAIL: GEN-RENDER-01 preview frames are not readable')
        return 1

    vf = []
    if not a.no_captions:
        font = next((f for f in FONT_CANDIDATES if os.path.isfile(f)), None)
        for name, s0, s1 in segments:
            label = name.replace('\\', '').replace("'", '').replace(':', '\\:').replace('%', '\\%')
            opt = f"drawtext=text='{label}':x=(w-text_w)/2:y=h*0.03:fontsize={max(14, size // 16)}:fontcolor=white:" \
                  f"box=1:boxcolor=black@0.55:boxborderw=6:enable='between(n,{s0},{s1})'"
            if font:
                opt += f":fontfile='{font}'"
            vf.append(opt)
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-framerate', str(a.fps), '-i', os.path.join(frames_dir, 'f_%05d.png')]
    if vf:
        cmd += ['-vf', ','.join(vf)]
    cmd += ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(out):
        print('PREVIEW FAIL: ffmpeg encode failed:', r.stderr[-800:]); return 1
    chk = subprocess.run(['ffmpeg', '-v', 'error', '-i', out, '-f', 'null', '-'], capture_output=True, text=True)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries',
                            'stream=codec_name,pix_fmt,nb_read_frames,width,height', '-of', 'csv=p=0', out],
                           capture_output=True, text=True)
    info = probe.stdout.strip()
    with open(out, 'rb') as fh:
        head = fh.read(4096)
    faststart = b'moov' in head
    ok = chk.returncode == 0 and not chk.stderr.strip() and 'h264' in info and 'yuv420p' in info and faststart
    print(f'ENCODED {out} ({os.path.getsize(out)} bytes) stream={info} faststart={faststart} decode_errors={chk.stderr.strip() or "none"}')
    print('PREVIEW', 'OK' if ok else 'FAIL', f'{len(segments)} sequences, {idx} frames')
    if not a.keep_frames and not a.frames_dir:
        shutil.rmtree(frames_dir, ignore_errors=True)
    return 0 if ok else 1


if __name__ == '__main__':
    rc = 1
    try:
        rc = main()
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 0
    except Exception:
        import traceback; traceback.print_exc(); rc = 1
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(rc)
