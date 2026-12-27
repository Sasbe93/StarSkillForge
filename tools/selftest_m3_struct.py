#!/usr/bin/env python3
"""Selftest for tools/sc2model/m3_struct_check.py.

  python3 tools/selftest_m3_struct.py [--m3studio DIR]

Writes tiny synthetic .m3 files with m3studio's io_m3 into a temp folder (no Blender needed, nothing is
committed): one structurally sound model that must PASS, and one regression fixture per structural fault
from docs/knowledge/sc2-m3-animation-design.md section 12 that must FAIL with the matching message. Each
faulty fixture is the sound model with exactly one fault, so the regression fails without the fix and
passes with it. All fixtures are generated procedurally; no stock or third-party model is used.
If m3studio is not found, the selftest is reported as FAIL.
"""
import argparse, os, struct, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sc2model'))
import m3common as C
import m3_struct_check as SC

BOUNDS_ID = 0x1f9bd2


def _ref(sl, owner, field, version=0):
    return sl.section_for_reference(owner, field, version=version)


def _sec(sl, tag, nth=0):
    return [s for s in sl if s.desc and s.desc.history.name == tag][nth]


def build(io, path, mutate=None, hide_scale=None):
    """Sound synthetic model: 2 bones, one skinned quad, one material, 2 cameras, one Stand sequence with a
    location track (SD3V) and a bounds track (SDMB). mutate(sl) runs before references are resolved."""
    sl = io.M3SectionList.new('SyntheticModel', 29)
    m = sl.model
    m.vertex_flags = 0x182007d
    bones = _ref(sl, m, 'bones', 1)
    for i, parent in enumerate((-1, 0)):
        b = bones.content_add()
        b.parent = parent
        b.flags = 0x800
        b.rotation.default.w = 1.0
        b.scale.default.x = b.scale.default.y = b.scale.default.z = 1.0
        b.location.header.id = 0x1000 + i
        b.scale.header.id = 0x2000 + i
        _ref(sl, b, 'name').content_from_string('Bone%d' % i)
    rests = _ref(sl, m, 'bone_rests')
    for _ in range(2):
        rests.content_add()
    _ref(sl, m, 'bone_lookup').content += [0, 1]
    m.skin_bone_count = 2
    vb = bytearray()
    for k in range(4):
        vb += struct.pack('<3f', float(k % 2), float(k // 2), 0.0)
        vb += bytes([255, 0, 0, 0, 0, 0, 0, 0])
        vb += bytes([0, 0, 127, 255])
        vb += struct.pack('<2h', 0, 0)
        vb += bytes([127, 0, 0, 0])
    _ref(sl, m, 'vertices').content += list(vb)
    d = _ref(sl, m, 'divisions', 2).content_add()
    _ref(sl, d, 'faces').content += [0, 1, 2, 1, 3, 2]
    r = _ref(sl, d, 'regions', 5).content_add()
    r.first_vertex_index = 0; r.vertex_count = 4; r.first_face_index = 0; r.face_count = 6
    r.bone_count = 2; r.first_bone_lookup_index = 0; r.bone_lookup_count = 2; r.root_bone = 0
    r.uv_multiply = 16.0
    _ref(sl, d, 'msec', 1).content_add()
    bt = _ref(sl, d, 'batches', 1).content_add()
    bt.region_index = 0; bt.material_reference_index = 0; bt.bounds_index = 0
    mt = _ref(sl, m, 'materials_standard', 19).content_add()
    mt.flags = 0x80000000
    _ref(sl, mt, 'name').content_from_string('Body')
    mr = _ref(sl, m, 'material_references').content_add()
    mr.type = 1; mr.material_index = 0
    cams = _ref(sl, m, 'cameras', 3)
    for nm in ('CameraPortrait', 'CameraAvatar'):
        c = cams.content_add()
        c.use_vertical_fov = 1
        _ref(sl, c, 'name').content_from_string(nm)
    _ref(sl, m, 'cameras_addon').content += [0xFFFF, 0xFFFF]
    s = _ref(sl, m, 'sequences', 1).content_add()
    s.anim_ms_end = 1000
    s.bounding_sphere.radius = 1.0
    _ref(sl, s, 'name').content_from_string('Stand')
    g = _ref(sl, m, 'sequence_transformation_groups').content_add()
    _ref(sl, g, 'name').content_from_string('Stand')
    _ref(sl, g, 'stc_indices').content += [0]
    c = _ref(sl, m, 'sequence_transformation_collections', 4).content_add()
    _ref(sl, c, 'name').content_from_string('Stand')
    c.sts_index = 0
    ids = [0x1000, BOUNDS_ID]
    refs = [(2 << 16) | 0, (12 << 16) | 0]
    if hide_scale is not None:
        ids.append(0x2001)
        refs.append((2 << 16) | 1)
    _ref(sl, c, 'anim_ids').content += ids
    _ref(sl, c, 'anim_refs').content += refs
    t = _ref(sl, c, 'sd3v').content_add()
    t.fend = 1000
    _ref(sl, t, 'frames').content += [0, 1000]
    ks = _ref(sl, t, 'keys')
    ks.content_add(); ks.content_add()
    if hide_scale is not None:
        t = _sec(sl, 'SD3V').content_add()
        t.fend = 1000
        _ref(sl, t, 'frames').content += [0, 1000]
        ks = _ref(sl, t, 'keys')
        for _ in range(2):
            k = ks.content_add()
            k.x = k.y = k.z = hide_scale
    t = _ref(sl, c, 'sdmb').content_add()
    t.fend = 1000
    _ref(sl, t, 'frames').content += [0, 1000]
    ks = _ref(sl, t, 'keys')
    for _ in range(2):
        ks.content_add().radius = 1.0
    st = _ref(sl, m, 'sts').content_add()
    _ref(sl, st, 'anim_ids').content += ids
    if mutate:
        mutate(sl)
    sl.resolve()
    sl.save(path)


# --- one fault each (sections are addressed by tag because references are not resolved yet) ---

def bounds_ref_type_11(sl):
    """The crash case: the bounds anim_ref uses type index 11 (empty SDFG) instead of 12 (SDMB)."""
    _sec(sl, 'U32_', 2).content[1] = (11 << 16) | 0


def bounds_ref_type_11_with_sdfg(sl):
    bounds_ref_type_11(sl)
    _ref(sl, _sec(sl, 'STC_')[0], 'sdfg').content_add()


def cameras_addon_missing(sl):
    _sec(sl, 'U16_', 2).content.pop()


def cameras_addon_not_ffff(sl):
    _sec(sl, 'U16_', 2).content[1] = 0


def material_not_visible(sl):
    _sec(sl, 'MAT_')[0].flags = 0


def bone_not_skinned(sl):
    _sec(sl, 'BONE')[1].flags = 0


def region_root_bone(sl):
    _sec(sl, 'REGN')[0].root_bone = 1


def bone_default_scale_zero(sl):
    _sec(sl, 'BONE')[1].scale.default.x = 0.0


def unreferenced_track(sl):
    c = _sec(sl, 'STC_')[0]
    t = _sec(sl, 'SD3V').content_add()
    t.fend = 1000
    _ref(sl, t, 'frames').content += [0, 1000]
    ks = _ref(sl, t, 'keys')
    ks.content_add(); ks.content_add()


CASES = [
    # (name, mutate, hide_scale, expected FAIL substring or None for PASS)
    ('sound synthetic model passes', None, None, None),
    ('bounds track hidden with scale 0.001 passes', None, 0.001, None),
    ('bounds anim_ref type 11 (empty SDFG) instead of 12 fails', bounds_ref_type_11, None, 'points to SDFG[0] but SDFG has 0 entries'),
    ('bounds anim_ref type 11 pointing at an empty SDFG track fails', bounds_ref_type_11_with_sdfg, None, 'sdfg[0] frames/keys mismatch'),
    ('missing cameras_addon entry fails', cameras_addon_missing, None, 'cameras_addon'),
    ('cameras_addon entry other than 0xFFFF fails', cameras_addon_not_ffff, None, 'expected 0xFFFF'),
    ('MAT_ v17+ without geometry_visible fails', material_not_visible, None, 'geometry_visible'),
    ('bone lookup bone without skinned flag 0x800 fails', bone_not_skinned, None, 'skinned flag 0x800'),
    ('REGN.root_bone not the first lookup entry fails', region_root_bone, None, 'root_bone'),
    ('default bone scale exactly 0 fails', bone_default_scale_zero, None, 'default scale 0'),
    ('bone scale track key exactly 0 fails', None, 0.0, 'scale track'),
    ('unreferenced animation track fails', unreferenced_track, None, 'referenced 0 times'),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    failures = []

    def expect(name, cond, detail=''):
        if not cond:
            failures.append(name)
        print(('OK   ' if cond else 'FAIL ') + name + (f' -- {detail}' if detail and not cond else ''))

    expect('SD type order by name', SC.SD == ['sdev', 'sd2v', 'sd3v', 'sd4q', 'sdcc', 'sdr3', 'sdu8', 'sds6',
                                              'sdu6', 'sds3', 'sdu3', 'sdfg', 'sdmb']
           and SC.SD.index('sdfg') == 11 and SC.SD.index('sdmb') == 12)
    d = C.find_m3studio(a.m3studio)
    if not d:
        expect('m3studio io_m3 found', False, 'm3studio io_m3.py not found; fixtures cannot be written (see DEPENDENCIES.md)')
    else:
        io = C.load_io_m3(d)
        with tempfile.TemporaryDirectory(prefix='m3_struct_selftest_') as tmp:
            for i, (name, mutate, hide, want) in enumerate(CASES):
                path = os.path.join(tmp, 'fixture_%02d.m3' % i)
                try:
                    build(io, path, mutate, hide)
                    fails, warns = SC.check_file(io, path)
                except Exception as e:
                    expect(name, False, f'exception {e!r}')
                    continue
                if want is None:
                    expect(name, not fails, '; '.join(fails))
                else:
                    expect(name, bool(fails) and any(want in f for f in fails), '; '.join(fails) or 'no FAIL reported')
    if failures:
        print(f'\nSELFTEST M3 STRUCT FAILED ({len(failures)} failures)')
        return 1
    print('\nSELFTEST M3 STRUCT PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
