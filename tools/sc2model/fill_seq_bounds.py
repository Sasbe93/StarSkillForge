"""Fill per-sequence bounding boxes/spheres of a StarCraft II .m3 model (run inside Blender with m3studio).

  xvfb-run -a blender --factory-startup --python tools/sc2model/fill_seq_bounds.py -- model.m3 [--out out.m3 | --in-place]
      [--samples 16] [--pad 0.02] [--keep-existing]

m3studio can export sequences with an empty bounding sphere (radius 0). StarCraft II uses these bounds for
culling, so empty or too small bounds can make a unit disappear in some animations. This script imports the
.m3, evaluates every mesh of the model on sampled frames of every animation group, computes the axis-aligned
box of the deformed meshes and writes min, max and radius (half the box diagonal) into the matching sequence.

The input file is not changed unless --in-place is given; otherwise the result goes to --out (default:
<model>_bounds.m3). Sequences whose bounds are already non-empty are recomputed unless --keep-existing.
Before writing, the script checks that loading and saving the file with io_m3 is byte-identical; if it is not,
it refuses to write (re-saving would change other bytes) unless --force is given.

Needs a display for m3studio (use xvfb-run on headless Linux; plain `blender -b` fails). The script ends Blender
itself. Exit code 0 = written, 1 = error/refused. Static processing only; check the model in StarCraft II.
"""
import argparse, math, os, shutil, sys, tempfile

import bpy
import addon_utils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', help='.m3 file')
    ap.add_argument('--out', help='output .m3 (default <model>_bounds.m3)')
    ap.add_argument('--in-place', action='store_true', help='overwrite the input file')
    ap.add_argument('--samples', type=int, default=16, help='frames sampled per sequence (default 16)')
    ap.add_argument('--pad', type=float, default=0.02, help='padding added on every side (default 0.02)')
    ap.add_argument('--keep-existing', action='store_true', help='do not change sequences that already have bounds')
    ap.add_argument('--force', action='store_true', help='write even if the io_m3 load/save round trip is not byte-identical')
    C.add_m3studio_arg(ap)
    return ap.parse_args(argv)


def import_m3(path):
    import m3studio.io_m3_import as imp

    class Op:
        def report(self, level, msg):
            print('M3REPORT', level, msg, flush=True)
    before = set(bpy.data.objects)
    imp.m3_import(filepath=path, ob=None, bl_op=Op(), opts={'mesh': True, 'effects': True, 'rig': True, 'anims': True})
    return [o for o in bpy.data.objects if o not in before]


def mesh_points(meshes):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for me in meshes:
        ev = me.evaluated_get(dg)
        mw = ev.matrix_world
        data = ev.to_mesh()
        pts.extend([tuple(mw @ v.co) for v in data.vertices])
        ev.to_mesh_clear()
    return pts


def main():
    a = parse()
    src = os.path.abspath(a.model)
    if not os.path.isfile(src):
        print('ERROR: no such file', src); return 1
    out = src if a.in_place else os.path.abspath(a.out or os.path.splitext(src)[0] + '_bounds.m3')
    d = C.find_m3studio(a.m3studio)
    if not d:
        print('ERROR: m3studio not found (install the add-on, see DEPENDENCIES.md, or pass --m3studio DIR)'); return 1
    try:
        addon = addon_utils.enable('m3studio', default_set=False)
    except Exception:
        addon = None
    if addon is None or not hasattr(bpy.types.Object, 'm3_animation_groups'):
        print('ERROR: m3studio add-on did not load (use the Blender version it is installed for; on headless Linux run under xvfb-run -a without -b)', flush=True)
        return 1
    io = C.load_io_m3(d)

    # round-trip safety check
    fd, tmp = tempfile.mkstemp(suffix='.m3'); os.close(fd)
    try:
        io.M3SectionList.load(src).save(tmp)
        identical = open(tmp, 'rb').read() == open(src, 'rb').read()
    finally:
        os.remove(tmp)
    print('ROUNDTRIP', 'IDENTICAL' if identical else 'DIFFERENT', flush=True)
    if not identical and not a.force:
        print('REFUSED: re-saving this file with io_m3 changes other bytes; use --force only if that is acceptable')
        return 1

    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    new = import_m3(src)
    arms = [o for o in new if o.type == 'ARMATURE']
    if not arms:
        print('ERROR: import produced no armature'); return 1
    arm = arms[0]
    meshes = [o for o in new if o.type == 'MESH' and (o.parent == arm or o.find_armature() == arm)]
    if not meshes:
        meshes = [o for o in new if o.type == 'MESH']
    print(f'IMPORTED armature {arm.name}, {len(meshes)} mesh object(s), {len(arm.m3_animation_groups)} animation groups', flush=True)
    sc = bpy.context.scene
    bounds = {}
    for g in arm.m3_animation_groups:
        act = next((x.action for x in g.animations if x.action), None)
        if act is None:
            print(f'  WARN group {g.name!r} has no action; skipped'); continue
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = act
        try:
            if hasattr(arm.animation_data, 'action_slot') and getattr(act, 'slots', None) and len(act.slots):
                arm.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
        f0, f1 = int(g.frame_start), int(g.frame_end)
        n = max(1, a.samples - 1)
        frames = sorted(set([f0, f1] + [int(round(f0 + (f1 - f0) * i / n)) for i in range(n + 1)]))
        mn = [math.inf] * 3; mx = [-math.inf] * 3
        for f in frames:
            sc.frame_set(f)
            bpy.context.view_layer.update()
            for p in mesh_points(meshes):
                for k in range(3):
                    mn[k] = min(mn[k], p[k]); mx[k] = max(mx[k], p[k])
        if not all(math.isfinite(v) for v in mn):
            print(f'  WARN group {g.name!r}: no mesh vertices'); continue
        mn = [v - a.pad for v in mn]; mx = [v + a.pad for v in mx]
        rad = 0.5 * math.sqrt(sum((mx[k] - mn[k]) ** 2 for k in range(3)))
        bounds[g.name] = (mn, mx, rad, len(frames))

    sl = io.M3SectionList.load(src)
    m = sl[sl[0][0].model][0]
    changed, missing = 0, []
    names = set()
    for q in sl[m.sequences]:
        nm = C.text(q.name, sl); names.add(nm)
        b = q.bounding_sphere
        old = b.radius
        if nm not in bounds:
            missing.append(nm); continue
        if a.keep_existing and old > 0:
            print(f'  KEEP {nm!r} radius {old:.4f}'); continue
        mn, mx, rad, nf = bounds[nm]
        b.min.x, b.min.y, b.min.z = mn
        b.max.x, b.max.y, b.max.z = mx
        b.radius = rad
        changed += 1
        print(f'  {nm!r}: radius {old:.4f} -> {rad:.4f}, min {[round(v, 3) for v in mn]} max {[round(v, 3) for v in mx]} ({nf} frames sampled)')
    for nm in bounds:
        if nm not in names:
            print(f'  WARN animation group {nm!r} has no sequence of that name in the file')
    for nm in missing:
        print(f'  WARN sequence {nm!r} has no imported animation group; bounds unchanged')
    fd, tmp = tempfile.mkstemp(suffix='.m3', dir=os.path.dirname(out)); os.close(fd)
    sl.save(tmp)
    shutil.move(tmp, out)
    # verify
    sl2 = io.M3SectionList.load(out)
    m2 = sl2[sl2[0][0].model][0]
    empty = [C.text(q.name, sl2) for q in sl2[m2.sequences] if q.bounding_sphere.radius <= 0]
    print(f'WROTE {out}: {changed} sequence bounds set; empty after write: {empty or "none"}', flush=True)
    return 0 if not empty else 1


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
