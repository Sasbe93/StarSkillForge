"""Generate a tiny generic sample StarCraft II .m3 model for trying the tools/sc2model scripts (run inside Blender with m3studio).

  xvfb-run -a blender --factory-startup --python tools/sc2model/make_sample.py -- /tmp/m3sample/Sample.m3 [--rotate-180]

Builds a simple creature from primitives (body, head towards -Y = forward, tail towards +Y), a 4-bone rig
(Root, Body, Head, Tail), a Ref_Head attachment on the Head bone, one opaque standard material whose generated
diffuse texture (Sample_Diffuse.png, written next to the .m3) uses the alpha channel as team-colour mask, and the
animation groups Stand, Walk, Attack, Death and Birth. Everything is generated procedurally; no third-party asset
is used. Keep the output outside the repository.

--rotate-180 turns the finished rig by 180 degrees around Z and applies the rotation before export, so the model
faces +Y. Use it for a negative test: facing_check.py must FAIL on that file.

The sequences are exported with empty per-sequence bounds on purpose, so fill_seq_bounds.py can be tried.
Needs a display for m3studio (xvfb-run on headless Linux). Exit code 0 = written, 1 = error.
"""
import argparse, math, os, sys, uuid

import bpy
import addon_utils
from mathutils import Quaternion


def parse():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', help='output .m3 path (a folder is created if needed)')
    ap.add_argument('--rotate-180', action='store_true', help='apply a 180 degree rotation around Z before export (negative facing test)')
    ap.add_argument('--save-blend', action='store_true', help='also save the Blender scene next to the .m3')
    return ap.parse_args(argv)


def prim(kind, loc, scale, **kw):
    getattr(bpy.ops.mesh, 'primitive_%s_add' % kind)(location=loc, **kw)
    o = bpy.context.view_layer.objects.active
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return o


def build(a):
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        addon = addon_utils.enable('m3studio', default_set=False)
    except Exception:
        addon = None
    if addon is None or not hasattr(bpy.types.Object, 'm3_animation_groups'):
        print('ERROR: m3studio add-on did not load (use the Blender version it is installed for; on headless Linux run under xvfb-run -a without -b)', flush=True)
        return 1
    if not hasattr(bpy.types.Object, 'm3_animation_groups'):
        print('ERROR: m3studio add-on not enabled/installed (see DEPENDENCIES.md)')
        return 1
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.scene.render.fps = 30
    H = lambda: uuid.uuid4().hex

    parts = {'body': prim('uv_sphere', (0, 0, 0.45), (0.45, 0.6, 0.35), segments=24, ring_count=12),
             'head': prim('uv_sphere', (0, -0.7, 0.55), (0.25, 0.3, 0.22), segments=16, ring_count=8),
             'tail': prim('cone', (0, 0.8, 0.4), (0.15, 0.15, 0.5), vertices=12)}
    parts['tail'].rotation_euler = (math.radians(90), 0, 0)
    bpy.context.view_layer.objects.active = parts['tail']
    bpy.ops.object.transform_apply(rotation=True)
    for o in bpy.data.objects:
        o.select_set(o in parts.values())
    bpy.context.view_layer.objects.active = parts['body']
    bpy.ops.object.join()
    mesh = parts['body']
    mesh.name = 'SampleMesh'
    bpy.ops.object.transform_apply(location=True)

    bpy.ops.object.armature_add(location=(0, 0, 0))
    arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
    arm.name = 'SampleArmature'
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    eb[0].name = 'Root'
    eb[0].head = (0, 0, 0)
    eb[0].tail = (0, 0, 0.4)
    for n, h, t, par in [('Body', (0, 0, 0.4), (0, -0.3, 0.5), 'Root'), ('Head', (0, -0.45, 0.5), (0, -0.95, 0.6), 'Body'),
                         ('Tail', (0, 0.5, 0.4), (0, 1.05, 0.4), 'Body')]:
        b = eb.new(n)
        b.head = h
        b.tail = t
        b.parent = eb[par]
    bpy.ops.object.mode_set(mode='OBJECT')

    for n in ('Root', 'Body', 'Head', 'Tail'):
        mesh.vertex_groups.new(name=n)
    for v in mesh.data.vertices:
        y = v.co.y
        g = 'Head' if y < -0.45 else ('Tail' if y > 0.5 else 'Body')
        mesh.vertex_groups[g].add([v.index], 1.0, 'REPLACE')
    mesh.parent = arm
    md = mesh.modifiers.new('Armature', 'ARMATURE')
    md.object = arm
    mesh.data.uv_layers.new(name='UVMap')

    # generated diffuse: colour, alpha = team-colour mask (bottom strip = team colour)
    img = bpy.data.images.new('SampleDiffuse', 64, 64, alpha=True)
    px = []
    for y in range(64):
        for x in range(64):
            px += [0.25 + 0.3 * x / 64, 0.45, 0.2, 0.0 if y < 16 else 1.0]
    img.pixels = px
    img.filepath_raw = os.path.join(os.path.dirname(out), 'Sample_Diffuse.png')
    img.file_format = 'PNG'
    img.save()
    lay = arm.m3_materiallayers.add()
    lay.bl_handle = H()
    lay.name = 'Diffuse'
    lay.color_type = 'BITMAP'
    lay.color_bitmap = 'Assets\\Textures\\Sample_Diffuse.png'
    lay.color_channels = 'ARGB'
    mat = arm.m3_materials_standard.add()
    mat.bl_handle = H()
    mat.layer_diff = lay.bl_handle
    ref = arm.m3_materialrefs.add()
    ref.bl_handle = H()
    ref.name = 'Sample'
    ref.mat_type = 'm3_materials_standard'
    ref.mat_handle = mat.bl_handle
    mesh.m3_mesh_batches.add().material.handle = ref.bl_handle
    mesh.m3_mesh_uv0 = 'UVMap'

    ap = arm.m3_attachmentpoints.add()
    ap.name = 'Ref_Head'
    ap.bone.value = 'Head'

    def key(bone, frame, rot=None, loc=None, scale=None):
        pb = arm.pose.bones[bone]
        pb.rotation_mode = 'QUATERNION'
        if rot is not None:
            pb.rotation_quaternion = rot
            pb.keyframe_insert('rotation_quaternion', frame=frame)
        if loc is not None:
            pb.location = loc
            pb.keyframe_insert('location', frame=frame)
        if scale is not None:
            pb.scale = scale
            pb.keyframe_insert('scale', frame=frame)

    qx = lambda ang: Quaternion((1, 0, 0), math.radians(ang))
    qz = lambda ang: Quaternion((0, 0, 1), math.radians(ang))
    I = Quaternion()

    def new_action(name):
        act = bpy.data.actions.new(name)
        arm.animation_data_create()
        arm.animation_data.action = act
        for pb in arm.pose.bones:
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = I
            pb.location = (0, 0, 0)
            pb.scale = (1, 1, 1)
        return act

    specs = {}
    new_action('Stand')  # slight breathing
    for f, s in ((0, 1.0), (15, 1.04), (30, 1.0)):
        key('Body', f, scale=(s, 1, s))
    specs['Stand'] = (0, 30, True)
    new_action('Walk')
    for f, ang in ((0, 0), (8, 20), (15, 0), (22, -20), (30, 0)):
        key('Tail', f, rot=qz(ang))
        key('Head', f, rot=qx(ang / 4))
    specs['Walk'] = (0, 30, True)
    new_action('Attack')
    for f, ang in ((0, 0), (6, 25), (10, -35), (20, 0)):
        key('Head', f, rot=qx(ang))
    specs['Attack'] = (0, 20, False)
    new_action('Death')
    for f, ang, z in ((0, 0, 0), (25, 80, -0.25)):
        key('Body', f, rot=qz(ang), loc=(0, 0, z))
    specs['Death'] = (0, 25, False)
    new_action('Birth')
    for f, s in ((0, 0.05), (20, 1.0)):
        key('Root', f, scale=(s, s, s))
    specs['Birth'] = (0, 20, False)
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = I
        pb.scale = (1, 1, 1)
        pb.location = (0, 0, 0)

    for name, (f0, f1, loop) in specs.items():
        g = arm.m3_animation_groups.add()
        g.name = name
        g.frame_start = f0
        g.frame_end = f1
        g.not_looping = not loop
        ga = g.animations.add()
        ga.name = '01'
        ga.action = bpy.data.actions[name]
    bb = arm.m3_bounds
    bb.left, bb.right, bb.back, bb.front, bb.bottom, bb.top = -0.5, 0.5, 1.1, -1.0, 0.0, 0.8

    if a.rotate_180:
        for o in bpy.data.objects:
            o.select_set(False)
        arm.rotation_mode = 'XYZ'
        arm.rotation_euler = (0, 0, math.pi)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.context.view_layer.update()
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        bb.back, bb.front = 1.0, -1.1
        bpy.context.view_layer.update()

    class Op:
        output_anims = True
        section_reuse_mode = 'EXPLICIT'
        cull_unused_bones = False
        cull_material_layers = False
        use_only_max_bounds = False

        def report(self, level, msg):
            print('M3REPORT', level, msg, flush=True)

    import m3studio.io_m3_export as ex
    ex.m3_export(ob=arm, filepath=out, bl_op=Op())
    ok = os.path.exists(out)
    print('SAMPLE', out, ok, os.path.getsize(out) if ok else 0, '(rotated 180)' if a.rotate_180 else '', flush=True)
    if a.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.splitext(out)[0] + '.blend')
    return 0 if ok else 1


if __name__ == '__main__':
    rc = 1
    try:
        rc = build(parse())
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 0
    except Exception:
        import traceback
        traceback.print_exc()
        rc = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
