#!/usr/bin/env python3
"""Selftest for tools/sc2model/portrait_check.py.

  python3 tools/selftest_portrait.py [--m3studio DIR]

Part 1 uses synthetic in-memory fixtures (no m3studio needed). Part 2 writes real .m3 files with m3studio's
io_m3 (located through tools/sc2model/m3common.py; no Blender needed), loads them back and runs the checker on
the loaded data, so a bug that only shows on real M3Section objects cannot hide behind mock-only fixtures.
If m3studio is not found, part 2 is reported as FAIL.
"""
import argparse, copy, os, sys, tempfile
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sc2model'))
import m3common as C
import portrait_check as PC


class FakeRef:
    def __init__(self, entries=None, index=0):
        self.entries = entries if entries is not None else 0
        self.index = index


class FakeSectionList:
    def __init__(self):
        self._data = {}
        self._next = 1

    def add(self, items):
        key = self._next
        self._next += 1
        self._data[key] = list(items)
        return FakeRef(len(items), key)

    def empty(self):
        return FakeRef(0, 0)

    def __getitem__(self, ref):
        if isinstance(ref, FakeRef):
            if not ref.entries:
                return []
            return self._data[ref.index]
        return self._data[ref]


def _col(r=0, g=0, b=0, a=0):
    return SimpleNamespace(r=r, g=g, b=b, a=a)


def _anim_hdr(aid, interp=1, flags=0):
    return SimpleNamespace(id=aid, interpolation=interp, flags=flags)


def _make_layer(sl, bmp, flags=0xec, uv_source_related=0, color_channels=0, color_val=(0, 0, 0, 0),
                uv_tiling=(1.0, 1.0), color_mult=1.0, bmp_ref=None, hdr_id=None):
    if bmp_ref is None:
        bmp_ref = sl.add(list(bmp.encode('ascii')) + [0]) if bmp else sl.empty()
    lay = SimpleNamespace(
        color_bitmap=bmp_ref,
        flags=flags,
        uv_source_related=uv_source_related,
        color_channels=color_channels,
        color_value=SimpleNamespace(
            header=_anim_hdr(hdr_id if hdr_id is not None else 0),
            default=_col(*color_val),
        ),
        uv_tiling=SimpleNamespace(
            header=_anim_hdr((hdr_id + 0x100) if hdr_id else 0),
            null=SimpleNamespace(x=uv_tiling[0], y=uv_tiling[1]),
        ),
        color_multiply=SimpleNamespace(
            header=_anim_hdr((hdr_id + 0x200) if hdr_id else 0),
            null=color_mult,
        ),
    )
    return lay


def _make_mat(sl, name, flags=0x80000000, blend_mode=0, hdr_emis=1.0,
              blend_mode_emis1=0, blend_mode_emis2=0, blend_mode_layer=0, **layers):
    kw = dict(
        name=sl.add(list(name.encode('ascii')) + [0]),
        flags=flags,
        blend_mode=blend_mode,
        hdr_emis=hdr_emis,
        blend_mode_emis1=blend_mode_emis1,
        blend_mode_emis2=blend_mode_emis2,
        blend_mode_layer=blend_mode_layer,
    )
    for lf in PC.MAT_LAYER_FIELDS:
        kw[lf] = layers.get(lf, sl.empty())
    return SimpleNamespace(**kw)


def build_good_portrait():
    sl = FakeSectionList()
    stand_seq = SimpleNamespace(name=sl.add(list(b'Stand\0')), flags=0, anim_ms_start=0, anim_ms_end=2000)
    talk_seq = SimpleNamespace(name=sl.add(list(b'Talk 01\0')), flags=0, anim_ms_start=0, anim_ms_end=1500)
    body_diff = _make_layer(sl, 'Assets\\Textures\\Unit_Diff.dds', flags=0xec, color_channels=0, hdr_id=0x1001)
    body_envi = _make_layer(sl, 'Assets\\Textures\\Unit_Envi.dds', flags=0xec, color_channels=0, hdr_id=0x1002)
    bg_emis = _make_layer(sl, 'Assets\\Textures\\UnitBG_Emis.dds', flags=0xec, uv_source_related=0,
                          color_val=(0, 0, 0, 0), hdr_id=0x1003)

    body_mat = _make_mat(sl, 'BodyMat', flags=0x80000000, layer_diff=sl.add([body_diff]),
                         layer_envi=sl.add([body_envi]))
    bg_mat = _make_mat(sl, 'BackgroundMat', flags=0x84000000, blend_mode=0, hdr_emis=1.0,
                       layer_emis1=sl.add([bg_emis]))

    regions = sl.add([
        SimpleNamespace(vertex_count=2400),
        SimpleNamespace(vertex_count=4),
    ])
    batches = sl.add([
        SimpleNamespace(region_index=0, material_reference_index=0),
        SimpleNamespace(region_index=1, material_reference_index=1),
    ])
    mat_refs = sl.add([
        SimpleNamespace(type=1, material_index=0),
        SimpleNamespace(type=1, material_index=1),
    ])
    div = SimpleNamespace(regions=regions, batches=batches, vertex_count=2404)

    sd_ok = SimpleNamespace(fend=2000, frames=sl.add([0, 2000]))
    stc_stand = SimpleNamespace(anim_ids=sl.add([0x2001]), sd3v=sl.add([sd_ok]))
    for tf in PC.SD_TRACK_FIELDS:
        if not hasattr(stc_stand, tf):
            setattr(stc_stand, tf, sl.empty())
    stg_stand = SimpleNamespace(name=sl.add(list(b'Stand\0')), stc_indices=sl.add([0]))

    bones = sl.add([SimpleNamespace(name=sl.add(list(f'Bone{i}\0'.encode('ascii')))) for i in range(60)])
    cams = sl.add([
        SimpleNamespace(name=sl.add(list(b'CameraPortrait\0')), use_vertical_fov=1),
        SimpleNamespace(name=sl.add(list(b'CameraAvatar\0')), use_vertical_fov=1),
    ])

    model = SimpleNamespace(
        sequences=sl.add([stand_seq, talk_seq]),
        sequence_transformation_groups=sl.add([stg_stand]),
        sequence_transformation_collections=sl.add([stc_stand]),
        materials_standard=sl.add([body_mat, bg_mat]),
        material_references=mat_refs,
        divisions=sl.add([div]),
        bones=bones,
        lights=sl.empty(),
        cameras=cams,
    )
    return sl, model


def _by_rule(rows, rule_id):
    return [(s, m) for s, r, m in rows if r == rule_id]


def _set_valid_bounds(bs):
    bs.min.x, bs.min.y, bs.min.z = -1.0, -1.0, 0.0
    bs.max.x, bs.max.y, bs.max.z = 1.0, 1.0, 2.0
    bs.radius = 1.8


def _write_real_portrait(io, path, sequences, materials, cameras=(), valid_bounds=True, m3_version=23):
    """Write a real .m3 with io_m3: sequences [(name, flags)], materials [(name, blend_mode, diff_channels)],
    cameras [(name, use_vertical_fov)]."""
    sl = io.M3SectionList.new('SelftestPortrait', m3_version)
    model = sl.model
    seqs = sl.section_for_reference(model, 'sequences', version=1)
    for name, flags in sequences:
        s = seqs.content_add()
        s.flags = flags
        s.anim_ms_end = 1000
        if valid_bounds:
            _set_valid_bounds(s.bounding_sphere)
        sl.section_for_reference(s, 'name').content_from_string(name)
    mats = sl.section_for_reference(model, 'materials_standard', version=15)
    for name, blend, channels in materials:
        mm = mats.content_add()
        mm.flags = 0x80000000
        mm.blend_mode = blend
        sl.section_for_reference(mm, 'name').content_from_string(name)
        lay = sl.section_for_reference(mm, 'layer_diff', version=22).content_add()
        lay.flags = 0xec
        lay.color_channels = channels
        lay.uv_tiling.null.x = 1.0
        lay.uv_tiling.null.y = 1.0
        lay.color_multiply.null = 1.0
        sl.section_for_reference(lay, 'color_bitmap').content_from_string('Assets/Textures/%s_Diffuse.dds' % name)
        for layer_name, suffix in (('layer_norm', 'Normal'), ('layer_spec', 'Specular')):
            extra = sl.section_for_reference(mm, layer_name, version=22).content_add()
            extra.flags = 0xec
            extra.uv_tiling.null.x = 1.0
            extra.uv_tiling.null.y = 1.0
            extra.color_multiply.null = 1.0
            sl.section_for_reference(extra, 'color_bitmap').content_from_string(
                'Assets/Textures/%s_%s.dds' % (name, suffix))
    if cameras:
        cams = sl.section_for_reference(model, 'cameras', version=3)
        for name, vfov in cameras:
            c = cams.content_add()
            c.use_vertical_fov = vfov
            sl.section_for_reference(c, 'name').content_from_string(name)
    sl.resolve()
    sl.save(path)


def real_file_tests(expect, m3studio=None):
    """Load real saved .m3 files back and check multi-entry sections are fully inspected."""
    d = C.find_m3studio(m3studio)
    if not d:
        expect('real .m3 file tests (m3studio io_m3 found)', False,
               'm3studio io_m3.py not found; real-file tests cannot run (see DEPENDENCIES.md)')
        return
    io = C.load_io_m3(d)
    with tempfile.TemporaryDirectory(prefix='portrait_selftest_') as tmp:
        bad = os.path.join(tmp, 'SelftestBad.m3')
        good = os.path.join(tmp, 'SelftestGood.m3')
        # Bad entry is NOT the first entry, so a deref that only sees one object misses it.
        _write_real_portrait(io, bad, [('Stand', 0), ('Talk 01', 0x1), ('Talk 02', 0)],
                             [('Body', 0, 0), ('Skin', 0, 1), ('Eyes', 1, 1)])
        _write_real_portrait(io, good, [('Stand', 0), ('Talk 01', 0), ('Talk 02', 0)],
                             [('Body', 0, 0), ('Skin', 0, 0), ('Eyes', 1, 1)],
                             cameras=[('CameraPortrait', 1), ('CameraAvatar', 1)])
        cam_bad = os.path.join(tmp, 'SelftestCameraBad.m3')
        _write_real_portrait(io, cam_bad, [('Stand', 0), ('Talk 01', 0)],
                             [('Body', 0, 0), ('Skin', 0, 0)],
                             cameras=[('Portrait', 0), ('Extra', 1)])

        sl = io.M3SectionList.load(bad)
        model = sl[sl[0][0].model][0]
        seqs = PC._deref(sl, model.sequences)
        mats = PC._deref(sl, model.materials_standard)
        expect('real .m3: loaded SEQS section has 3 entries and deref returns all of them',
               len(sl[model.sequences]) == 3 and len(seqs) == 3 and all(hasattr(s, 'flags') for s in seqs),
               f'deref returned {len(seqs)} item(s)')
        expect('real .m3: loaded MAT_ section has 3 entries and deref returns all of them',
               len(sl[model.materials_standard]) == 3 and len(mats) == 3 and all(hasattr(x, 'blend_mode') for x in mats),
               f'deref returned {len(mats)} item(s)')
        rows = PC.check_portrait(sl, model, file_size=os.path.getsize(bad))
        r01 = _by_rule(rows, 'GEN-PORTRAIT-01')
        r03 = _by_rule(rows, 'GEN-PORTRAIT-03')
        expect('real .m3: non-looping second sequence FAIL (GEN-PORTRAIT-01)',
               any(s == 'FAIL' and 'Talk 01' in msg for s, msg in r01), str(r01))
        expect('real .m3: opaque ARGB diffuse on second material FAIL (GEN-PORTRAIT-03)',
               any(s == 'FAIL' and "'Skin'" in msg for s, msg in r03), str(r03))

        sl = io.M3SectionList.load(good)
        model = sl[sl[0][0].model][0]
        rows = PC.check_portrait(sl, model, file_size=os.path.getsize(good))
        r01 = _by_rule(rows, 'GEN-PORTRAIT-01')
        r03 = _by_rule(rows, 'GEN-PORTRAIT-03')
        expect('real .m3: all-looping sequences PASS and 3 sequences counted (GEN-PORTRAIT-01)',
               len(r01) == 1 and r01[0][0] == 'PASS' and r01[0][1].startswith('3 sequence'), str(r01))
        expect('real .m3: RGB opaque diffuse and ARGB on alpha-blended material PASS (GEN-PORTRAIT-03)',
               len(r03) == 1 and r03[0][0] == 'PASS', str(r03))
        r08 = _by_rule(rows, 'GEN-PORTRAIT-08')
        expect('real .m3: stock-like cameras (CameraPortrait, CameraAvatar, vertical FOV) PASS (GEN-PORTRAIT-08)',
               len([x for x in r08 if 'headroom' not in x[1]]) == 1 and [x for x in r08 if 'headroom' not in x[1]][0][0] == 'PASS', str(r08))
        expect('real .m3: clean file has no FAIL at all',
               not any(s == 'FAIL' for s, _, _ in rows), str([r for r in rows if r[0] == 'FAIL']))

        sl = io.M3SectionList.load(cam_bad)
        model = sl[sl[0][0].model][0]
        rows = PC.check_portrait(sl, model, file_size=os.path.getsize(cam_bad))
        r08 = _by_rule(rows, 'GEN-PORTRAIT-08')
        expect('real .m3: single camera named Portrait FAIL (GEN-PORTRAIT-08 CameraPortrait missing)',
               any(s == 'FAIL' and 'CameraPortrait' in msg for s, msg in r08), str(r08))
        expect('real .m3: missing CameraAvatar WARN (GEN-PORTRAIT-08)',
               any(s == 'WARN' and 'CameraAvatar' in msg for s, msg in r08), str(r08))
        expect('real .m3: camera with use_vertical_fov=0 WARN (GEN-PORTRAIT-08)',
               any(s == 'WARN' and "'Portrait'" in msg and 'use_vertical_fov=0' in msg for s, msg in r08), str(r08))




def _inv4(A):
    n = 4
    M = [list(A[i]) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        p = M[col][col]
        M[col] = [v / p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0.0:
                f = M[r][col]
                M[r] = [a - f * b for a, b in zip(M[r], M[col])]
    return [row[n:] for row in M]


def _set_mat(dst, src):
    for k, row in zip('xyzw', src):
        for c, v in zip('xyzw', row):
            setattr(getattr(dst, k), c, float(v))


# Row-vector world rest matrices (rows = local axes in world, last row = position).
# Stock-like: camera on the -Y side at (0,-3,1), +X right, +Y up, -Z forward toward the model (+Y).
CAM_WORLD_STOCK_AXES = [[1.0, 0.0, 0.0, 0.0],
                        [0.0, 0.0, 1.0, 0.0],
                        [0.0, -1.0, 0.0, 0.0],
                        [0.0, -3.0, 1.0, 1.0]]
# Unrotated importer axes: +X forward toward the model (+Y), -Z down.
CAM_WORLD_IMPORTER_AXES = [[0.0, 1.0, 0.0, 0.0],
                          [-1.0, 0.0, 0.0, 0.0],
                          [0.0, 0.0, 1.0, 0.0],
                          [0.0, -3.0, 1.0, 1.0]]
IDENTITY4 = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]


def _write_real_camera_portrait(io, path, cameras, head_parent=None):
    """Write a real .m3 with bones, inverse bind poses (IREF), bounds and cameras.

    cameras: [(camera name, bone name, world rest matrix of the bone)].
    Bone 0 is the model root at the origin; bone 1 is Ref_Head at (0, 0, 1), optionally a child of bone 0.
    Model bounds: (-1,-1,0)..(1,1,2), centre (0, 0, 1)."""
    sl = io.M3SectionList.new('SelftestPortraitCamera', 23)
    model = sl.model
    seqs = sl.section_for_reference(model, 'sequences', version=1)
    s = seqs.content_add()
    s.flags = 0
    s.anim_ms_end = 1000
    _set_valid_bounds(s.bounding_sphere)
    sl.section_for_reference(s, 'name').content_from_string('Stand')
    for attr, val in (('x', -1.0), ('y', -1.0), ('z', 0.0)):
        setattr(model.boundings.min, attr, val)
    for attr, val in (('x', 1.0), ('y', 1.0), ('z', 2.0)):
        setattr(model.boundings.max, attr, val)
    model.boundings.radius = 1.8

    bones_spec = [('Root', -1, IDENTITY4), ('Head', -1 if head_parent is None else head_parent,
                                            [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0],
                                             [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0]])]
    for _cn, bn, W in cameras:
        bones_spec.append((bn, -1, W))
    bs = sl.section_for_reference(model, 'bones', version=1)
    rs = sl.section_for_reference(model, 'bone_rests', version=0)
    for name, parent, W in bones_spec:
        b = bs.content_add()
        b.parent = parent
        sl.section_for_reference(b, 'name').content_from_string(name)
        b.location.default.x, b.location.default.y, b.location.default.z = W[3][0], W[3][1], W[3][2]
        b.rotation.default.w = 1.0
        b.scale.default.x = b.scale.default.y = b.scale.default.z = 1.0
        r = rs.content_add()
        _set_mat(r.matrix, _inv4(W))
    at = sl.section_for_reference(model, 'attachment_points', version=1)
    a = at.content_add()
    a.bone = 1
    sl.section_for_reference(a, 'name').content_from_string('Ref_Head')
    cs = sl.section_for_reference(model, 'cameras', version=3)
    for idx, (cn, _bn, _W) in enumerate(cameras):
        c = cs.content_add()
        c.bone = 2 + idx
        c.use_vertical_fov = 1
        sl.section_for_reference(c, 'name').content_from_string(cn)
    sl.resolve()
    sl.save(path)


def _direction_warns(rows):
    return [m for s, r, m in rows if r == 'GEN-PORTRAIT-08' and s == 'WARN' and 'does not look at the model' in m]


def camera_direction_tests(expect, m3studio=None):
    """GEN-PORTRAIT-08 camera bone orientation on real saved and reloaded .m3 files."""
    d = C.find_m3studio(m3studio)
    if not d:
        expect('camera direction tests (m3studio io_m3 found)', False, 'm3studio io_m3.py not found')
        return
    io = C.load_io_m3(d)

    def run(path):
        sl = io.M3SectionList.load(path)
        model = sl[sl[0][0].model][0]
        return PC.check_portrait(sl, model, file_size=os.path.getsize(path))

    with tempfile.TemporaryDirectory(prefix='portrait_camdir_') as tmp:
        good = os.path.join(tmp, 'SelftestCamStockAxes.m3')
        _write_real_camera_portrait(io, good, [('CameraPortrait', 'CameraPortrait', CAM_WORLD_STOCK_AXES),
                                              ('CameraAvatar', 'CameraAvatar', CAM_WORLD_STOCK_AXES)])
        rows = run(good)
        r08 = _by_rule(rows, 'GEN-PORTRAIT-08')
        expect('real .m3: stock camera axes (+X right, +Y up, -Z forward toward the model) no direction WARN',
               not _direction_warns(rows) and len([x for x in r08 if 'headroom' not in x[1]]) == 1 and [x for x in r08 if 'headroom' not in x[1]][0][0] == 'PASS', str(r08))

        bad = os.path.join(tmp, 'SelftestCamImporterAxes.m3')
        _write_real_camera_portrait(io, bad, [('CameraPortrait', 'CameraPortrait', CAM_WORLD_IMPORTER_AXES),
                                             ('CameraAvatar', 'CameraAvatar', CAM_WORLD_IMPORTER_AXES)])
        rows = run(bad)
        w = _direction_warns(rows)
        expect('real .m3: camera bones in unrotated importer axes (+X forward) WARN for both cameras',
               len(w) == 2 and all('importer' in m for m in w), str(_by_rule(rows, 'GEN-PORTRAIT-08')))

        renamed = os.path.join(tmp, 'SelftestCamRenamed.m3')
        _write_real_camera_portrait(io, renamed, [('Portrait', 'PortraitCamera', CAM_WORLD_IMPORTER_AXES)])
        rows = run(renamed)
        expect('real .m3: portrait without a camera named CameraPortrait, camera bone in importer axes WARN',
               len(_direction_warns(rows)) == 1, str(_by_rule(rows, 'GEN-PORTRAIT-08')))

        avatar_bad = os.path.join(tmp, 'SelftestCamAvatarBad.m3')
        _write_real_camera_portrait(io, avatar_bad, [('CameraPortrait', 'CameraPortrait', CAM_WORLD_STOCK_AXES),
                                                    ('CameraAvatar', 'CameraAvatar', CAM_WORLD_IMPORTER_AXES)])
        w = _direction_warns(run(avatar_bad))
        expect('real .m3: only CameraAvatar in importer axes WARN names CameraAvatar',
               len(w) == 1 and 'CameraAvatar' in w[0], str(w))

        head_child = os.path.join(tmp, 'SelftestCamHeadChild.m3')
        _write_real_camera_portrait(io, head_child, [('CameraPortrait', 'CameraPortrait', CAM_WORLD_STOCK_AXES)],
                                    head_parent=0)
        rows = run(head_child)
        expect('real .m3: stock camera axes with Ref_Head on a child bone no direction WARN',
               not _direction_warns(rows), str(_by_rule(rows, 'GEN-PORTRAIT-08')))




def _write_minimal_dds(path, width, height, total_bytes=128):
    import struct
    hdr = bytearray(max(128, total_bytes))
    hdr[:4] = b'DDS '
    struct.pack_into('<III', hdr, 4, 124, 0x1007, height)
    struct.pack_into('<I', hdr, 16, width)
    with open(path, 'wb') as f:
        f.write(hdr)


def real_crash_black_tests(expect, m3studio=None):
    """Real saved .m3 fixtures for GEN-PORTRAIT-15..20 (io_m3)."""
    d = C.find_m3studio(m3studio)
    if not d:
        expect('real .m3 GEN-PORTRAIT-15..20 tests (m3studio io_m3 found)', False,
               'm3studio io_m3.py not found')
        return
    io = C.load_io_m3(d)
    with tempfile.TemporaryDirectory(prefix='portrait_selftest_new_') as tmp:
        # 1. Zero SEQS bounding sphere -> FAIL GEN-PORTRAIT-15.
        zpath = os.path.join(tmp, 'ZeroBounds.m3')
        _write_real_portrait(io, zpath, [('Stand', 0)], [('Body', 0, 0)],
                             cameras=[('CameraPortrait', 1), ('CameraAvatar', 1)], valid_bounds=False)
        sl = io.M3SectionList.load(zpath)
        model = sl[sl[0][0].model][0]
        r15 = _by_rule(PC.check_portrait(sl, model, file_size=os.path.getsize(zpath)), 'GEN-PORTRAIT-15')
        expect('real .m3: zero SEQS bounding sphere FAIL (GEN-PORTRAIT-15)',
               any(s == 'FAIL' and 'Stand' in msg for s, msg in r15), str(r15))

        # 2. REGN bone_lookup_count > 40 -> WARN GEN-PORTRAIT-16.
        rpath = os.path.join(tmp, 'HighBoneLookup.m3')
        sl = io.M3SectionList.new('SelftestRegn', 23)
        model = sl.model
        s = sl.section_for_reference(model, 'sequences', version=1).content_add()
        s.flags = 0; s.anim_ms_end = 1000; _set_valid_bounds(s.bounding_sphere)
        sl.section_for_reference(s, 'name').content_from_string('Stand')
        dv = sl.section_for_reference(model, 'divisions', version=2).content_add()
        reg = sl.section_for_reference(dv, 'regions', version=4).content_add()
        reg.bone_lookup_count = 45
        sl.resolve(); sl.save(rpath)
        sl = io.M3SectionList.load(rpath)
        model = sl[sl[0][0].model][0]
        r16 = _by_rule(PC.check_portrait(sl, model, file_size=os.path.getsize(rpath)), 'GEN-PORTRAIT-16')
        expect('real .m3: REGN bone_lookup_count > 40 WARN (GEN-PORTRAIT-16)',
               any(s == 'WARN' and '45' in msg and 'split' in msg.lower() for s, msg in r16), str(r16))

        # 3. Textured layer_emis1 with zero AnimRef ids on v29 -> FAIL + WARN GEN-PORTRAIT-17,
        #    plus empty diffuse entries=0 in used mat and triplanar (0,0,0) -> WARN GEN-PORTRAIT-18.
        epath = os.path.join(tmp, 'EmisZeroIds.m3')
        sl = io.M3SectionList.new('SelftestEmis', 29)
        model = sl.model
        s = sl.section_for_reference(model, 'sequences', version=1).content_add()
        s.flags = 0; s.anim_ms_end = 1000; _set_valid_bounds(s.bounding_sphere)
        sl.section_for_reference(s, 'name').content_from_string('Stand')
        mm = sl.section_for_reference(model, 'materials_standard', version=20).content_add()
        mm.flags = 0x80000000; mm.blend_mode = 0
        sl.section_for_reference(mm, 'name').content_from_string('BG')
        dl = sl.section_for_reference(mm, 'layer_diff', version=26).content_add()
        dl.flags = 0xec; dl.uv_tiling.null.x = 1.0; dl.uv_tiling.null.y = 1.0; dl.color_multiply.null = 1.0
        el = sl.section_for_reference(mm, 'layer_emis1', version=26).content_add()
        el.flags = 0xec; el.uv_tiling.null.x = 1.0; el.uv_tiling.null.y = 1.0; el.color_multiply.null = 1.0
        sl.section_for_reference(el, 'color_bitmap').content_from_string('Assets/Textures/BG.dds')
        if hasattr(el, 'uv_triplanar_scale') and hasattr(el.uv_triplanar_scale, 'default'):
            el.uv_triplanar_scale.default.x = 0.0
            el.uv_triplanar_scale.default.y = 0.0
            el.uv_triplanar_scale.default.z = 0.0
        mr = sl.section_for_reference(model, 'material_references', version=0).content_add()
        mr.type = 1; mr.material_index = 0
        dv = sl.section_for_reference(model, 'divisions', version=2).content_add()
        sl.section_for_reference(dv, 'regions', version=4).content_add().vertex_count = 4
        b = sl.section_for_reference(dv, 'batches', version=1).content_add()
        b.region_index = 0; b.material_reference_index = 0
        sl.resolve(); sl.save(epath)
        sl = io.M3SectionList.load(epath)
        model = sl[sl[0][0].model][0]
        rows = PC.check_portrait(sl, model, file_size=os.path.getsize(epath))
        r17 = _by_rule(rows, 'GEN-PORTRAIT-17')
        r18 = _by_rule(rows, 'GEN-PORTRAIT-18')
        expect('real .m3: textured layer_emis1 zero AnimRef ids FAIL (GEN-PORTRAIT-17)',
               any(s == 'FAIL' and '0' in msg for s, msg in r17), str(r17))
        expect('real .m3: textured layer_emis1 on v29 crash WARN (GEN-PORTRAIT-17)',
               any(s == 'WARN' and 'crash' in msg.lower() for s, msg in r17), str(r17))
        expect('real .m3: used material diff entries=0 WARN (GEN-PORTRAIT-18)',
               any(s == 'WARN' and 'entries=0' in msg for s, msg in r18), str(r18))
        expect('real .m3: v29 textured layer uv_triplanar_scale=(0,0,0) WARN (GEN-PORTRAIT-18)',
               any(s == 'WARN' and 'uv_triplanar_scale' in msg for s, msg in r18), str(r18))

        # 4. Camera bone with animated bit 0x200 / AnimRef flags 0x6 without STC track -> WARN GEN-PORTRAIT-19.
        cpath = os.path.join(tmp, 'CamTrackMissing.m3')
        sl = io.M3SectionList.new('SelftestCamTrack', 23)
        model = sl.model
        s = sl.section_for_reference(model, 'sequences', version=1).content_add()
        s.flags = 0; s.anim_ms_end = 1000; _set_valid_bounds(s.bounding_sphere)
        sl.section_for_reference(s, 'name').content_from_string('Stand')
        b = sl.section_for_reference(model, 'bones', version=1).content_add()
        b.parent = -1; b.flags = 0x200
        b.location.header.flags = 0x6; b.location.header.id = 9001
        b.rotation.header.flags = 0x6; b.rotation.header.id = 9002
        b.scale.header.flags = 0x6; b.scale.header.id = 9003
        b.rotation.default.w = 1.0; b.scale.default.x = b.scale.default.y = b.scale.default.z = 1.0
        sl.section_for_reference(b, 'name').content_from_string('CameraPortrait')
        c = sl.section_for_reference(model, 'cameras', version=3).content_add()
        c.bone = 0; c.use_vertical_fov = 1
        sl.section_for_reference(c, 'name').content_from_string('CameraPortrait')
        sl.resolve(); sl.save(cpath)
        sl = io.M3SectionList.load(cpath)
        model = sl[sl[0][0].model][0]
        r19 = _by_rule(PC.check_portrait(sl, model, file_size=os.path.getsize(cpath)), 'GEN-PORTRAIT-19')
        expect('real .m3: camera bone animated/valid refs without STC track WARN (GEN-PORTRAIT-19)',
               any(s == 'WARN' and 'location' in msg and 'scale' in msg for s, msg in r19), str(r19))

        # 5. Oversized textures (>1024x1024 and >4 MB total) -> WARN GEN-PORTRAIT-20.
        tdir = os.path.join(tmp, 'Assets', 'Textures')
        os.makedirs(tdir, exist_ok=True)
        _write_minimal_dds(os.path.join(tdir, 'Body_Diffuse.dds'), 2048, 2048, total_bytes=2_500_000)
        _write_minimal_dds(os.path.join(tdir, 'Skin_Diffuse.dds'), 1024, 1024, total_bytes=2_500_000)
        tpath = os.path.join(tmp, 'Assets', 'Portraits', 'BigTex.m3')
        os.makedirs(os.path.dirname(tpath), exist_ok=True)
        _write_real_portrait(io, tpath, [('Stand', 0)], [('Body', 0, 0), ('Skin', 0, 0)],
                             cameras=[('CameraPortrait', 1), ('CameraAvatar', 1)])
        sl = io.M3SectionList.load(tpath)
        model = sl[sl[0][0].model][0]
        r20 = _by_rule(PC.check_portrait(sl, model, file_size=os.path.getsize(tpath), model_path=tpath, io_m3=io),
                       'GEN-PORTRAIT-20')
        expect('real .m3: oversized texture dim >1024 WARN (GEN-PORTRAIT-20)',
               any(s == 'WARN' and '2048x2048' in msg for s, msg in r20), str(r20))
        expect('real .m3: portrait textures >4 MB total WARN (GEN-PORTRAIT-20)',
               any(s == 'WARN' and 'total' in msg.lower() for s, msg in r20), str(r20))



def _write_headroom_portrait(io, path, top_v, left_u=0.15, right_u=0.85, bottom_v=1.3, huge=False, fov=0.73):
    """Synthetic real .m3: identity camera at the origin looking down -Z, one bone-0 skinned quad (or a
    huge triangle) placed in camera space so its projected top edge is at frame height top_v."""
    import math
    sl = io.M3SectionList.new('SelftestHeadroom', 23)
    model = sl.model
    model.vertex_flags = 0x182007d
    bs = sl.section_for_reference(model, 'bones', version=1)
    rs = sl.section_for_reference(model, 'bone_rests', version=0)
    for name in ('Root', 'CameraPortrait'):
        b = bs.content_add()
        b.parent = -1
        sl.section_for_reference(b, 'name').content_from_string(name)
        b.rotation.default.w = 1.0
        b.scale.default.x = b.scale.default.y = b.scale.default.z = 1.0
        rr = rs.content_add()
        _set_mat(rr.matrix, IDENTITY4)
    cs = sl.section_for_reference(model, 'cameras', version=3)
    for name in ('CameraPortrait', 'CameraAvatar'):
        c = cs.content_add()
        c.bone = 1
        c.use_vertical_fov = 1
        c.field_of_view.default = fov
        c.near_clip.default = 0.1
        c.far_clip.default = 7.6
        sl.section_for_reference(c, 'name').content_from_string(name)
    sl.section_for_reference(model, 'bone_lookup', version=0).content_add(0)
    mats = sl.section_for_reference(model, 'materials_standard', version=15)
    mm = mats.content_add()
    mm.flags = 0x80000000
    sl.section_for_reference(mm, 'name').content_from_string('Body')
    mr = sl.section_for_reference(model, 'material_references', version=0).content_add()
    mr.type = 1
    mr.material_index = 0
    th = math.tan(fov / 2.0)
    tw = th * 152.0 / 232.0
    d = 2.0

    def pt(u, v):
        return ((2 * u - 1) * tw * d, (1 - 2 * v) * th * d, -d)

    if huge:
        verts = [pt(-3.0, top_v), pt(4.0, top_v), pt(0.5, 6.0)]
        faces = [0, 1, 2]
    else:
        verts = [pt(left_u, top_v), pt(right_u, top_v), pt(right_u, bottom_v), pt(left_u, bottom_v)]
        faces = [0, 1, 2, 0, 2, 3]
    desc = io.M3StructureDescription.get_vertex_description(model.vertex_flags)
    data = bytearray()
    for x, y, z in verts:
        v = desc.instance()
        v.pos.x, v.pos.y, v.pos.z = x, y, z
        v.weight0 = 255
        v.lookup0 = 0
        buf = bytearray(desc.size)
        v.to_buffer(buf, 0)
        data += buf
    vs = sl.section_for_reference(model, 'vertices', version=0)
    vs.content += list(data)
    model.vertices.entries = len(data)
    dv = sl.section_for_reference(model, 'divisions', version=2).content_add()
    sl.section_for_reference(dv, 'faces', version=0).content += faces
    rg = sl.section_for_reference(dv, 'regions', version=2).content_add()
    rg.first_vertex_index = 0
    rg.vertex_count = len(verts)
    rg.first_face_index = 0
    rg.face_count = len(faces)
    rg.first_bone_lookup_index = 0
    rg.bone_lookup_count = 1
    bt = sl.section_for_reference(dv, 'batches', version=1).content_add()
    bt.region_index = 0
    bt.material_reference_index = 0
    sl.resolve()
    sl.save(path)


def headroom_tests(expect, m3studio=None):
    """GEN-PORTRAIT-08 headroom: synthetic real .m3 files only."""
    try:
        io = C.load_io_m3(m3studio)
    except SystemExit:
        expect('headroom tests: m3studio io_m3 available', False, 'm3studio not found')
        return

    def headroom_row(path):
        sl = io.M3SectionList.load(path)
        model = sl[sl[0][0].model][0]
        return [x for x in PC.check_portrait(sl, model, model_path=path, io_m3=io)
                if x[1] == 'GEN-PORTRAIT-08' and 'headroom' in x[2]]

    with tempfile.TemporaryDirectory() as td:
        cases = {
            'low': dict(top_v=0.01),
            'mid': dict(top_v=0.065),
            'high': dict(top_v=0.20),
            'corner': dict(top_v=0.0, left_u=0.0, right_u=0.45),
            'huge': dict(top_v=0.0, huge=True),
        }
        got = {}
        for name, kw in cases.items():
            path = os.path.join(td, 'headroom_' + name + '.m3')
            _write_headroom_portrait(io, path, **kw)
            got[name] = headroom_row(path)
        r = got['low']
        expect('real .m3: head reaching the top edge (about 1% headroom) PASS (GEN-PORTRAIT-08 headroom)',
               len(r) == 1 and r[0][0] == 'PASS' and 'headroom 0.' in r[0][2], str(r))
        r = got['mid']
        expect('real .m3: headroom between 5% and 8% PASS with target note (GEN-PORTRAIT-08 headroom)',
               len(r) == 1 and r[0][0] == 'PASS' and 'above the 5% target' in r[0][2], str(r))
        r = got['high']
        expect('real .m3: about 20% empty headroom WARN (GEN-PORTRAIT-08 headroom)',
               len(r) == 1 and r[0][0] == 'WARN' and 'empty headroom' in r[0][2], str(r))
        r = got['corner']
        expect('real .m3: head at top edge but large empty top-right corner WARN (GEN-PORTRAIT-08 headroom)',
               len(r) == 1 and r[0][0] == 'WARN' and 'top-right corner' in r[0][2]
               and 'empty headroom' not in r[0][2], str(r))
        r = got['huge']
        expect('real .m3: implausible projection (oversized triangle) INFO, no WARN (GEN-PORTRAIT-08 headroom)',
               len(r) == 1 and r[0][0] == 'INFO' and 'not reliable' in r[0][2], str(r))
    sl, m = build_good_portrait()
    r = [x for x in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08') if 'headroom' in x[1]]
    expect('fixture without geometry: headroom INFO asks to measure on a render',
           len(r) == 1 and r[0][0] == 'INFO' and 'measure on a render' in r[0][1], str(r))



def look_rule_tests(expect, m3studio=None):
    """GEN-PORTRAIT-22, 23, 24, 26, 27: synthetic real .m3 files only."""
    try:
        io = C.load_io_m3(m3studio)
    except SystemExit:
        expect('look rule tests: m3studio io_m3 available', False, 'm3studio not found')
        return

    def build(path, mats, seqs=(('Stand', 4000),), lights=0):
        sl = io.M3SectionList.new('SelftestLook', 23)
        model = sl.model
        sq = sl.section_for_reference(model, 'sequences', version=1)
        for name, dur in seqs:
            s = sq.content_add()
            s.flags = 0
            s.anim_ms_end = dur
            _set_valid_bounds(s.bounding_sphere)
            sl.section_for_reference(s, 'name').content_from_string(name)
        ms = sl.section_for_reference(model, 'materials_standard', version=15)
        for spec in mats:
            mm = ms.content_add()
            mm.flags = spec.get('flags', 0x80000004)
            mm.blend_mode = spec.get('blend', 0)
            sl.section_for_reference(mm, 'name').content_from_string(spec['name'])
            for field, val in spec.get('layers', {}).items():
                lay = sl.section_for_reference(mm, field, version=22).content_add()
                lay.flags = 0xec
                lay.uv_tiling.null.x = 1.0
                lay.uv_tiling.null.y = 1.0
                lay.color_multiply.null = 1.0
                if val.get('bmp'):
                    sl.section_for_reference(lay, 'color_bitmap').content_from_string(val['bmp'])
                lay.color_channels = val.get('ch', 0)
                if 'fresnel' in val:
                    lay.fresnel_type = val['fresnel']
                if 'color' in val:
                    lay.color_value.default.r, lay.color_value.default.g, lay.color_value.default.b = val['color']
        if lights:
            ls = sl.section_for_reference(model, 'lights', version=7)
            for i in range(lights):
                ls.content_add()
        sl.resolve()
        sl.save(path)

    def rows_for(path, rule):
        sl = io.M3SectionList.load(path)
        model = sl[sl[0][0].model][0]
        return [(s, m) for s, r, m in PC.check_portrait(sl, model, model_path=path, io_m3=io) if r == rule]

    D = 'Assets/Textures/Body_Diffuse.dds'
    with tempfile.TemporaryDirectory() as td:
        p = lambda n: os.path.join(td, n + '.m3')
        # GEN-PORTRAIT-22
        build(p('env_good'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}, 'layer_envi': {'bmp': 'Assets/Textures/Refl.dds'},
                                                          'layer_envi_mask': {'bmp': D, 'ch': 2, 'fresnel': 1}}}])
        r = rows_for(p('env_good'), 'GEN-PORTRAIT-22')
        expect('real .m3: envi reflection + envi mask with Fresnel PASS (GEN-PORTRAIT-22)',
               len(r) == 1 and r[0][0] == 'PASS', str(r))
        build(p('env_none'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}}}])
        r = rows_for(p('env_none'), 'GEN-PORTRAIT-22')
        expect('real .m3: no envi reflection WARN (GEN-PORTRAIT-22)',
               any(s == 'WARN' and 'no envi reflection' in m for s, m in r), str(r))
        build(p('env_nomask'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}, 'layer_envi': {'bmp': 'Assets/Textures/Refl.dds'}}}])
        r = rows_for(p('env_nomask'), 'GEN-PORTRAIT-22')
        expect('real .m3: envi reflection without envi mask WARN (GEN-PORTRAIT-22)',
               any(s == 'WARN' and 'no envi mask' in m for s, m in r), str(r))
        build(p('env_nofres'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}, 'layer_envi': {'bmp': 'Assets/Textures/Refl.dds'},
                                                            'layer_envi_mask': {'bmp': D, 'ch': 2, 'fresnel': 0}}}])
        r = rows_for(p('env_nofres'), 'GEN-PORTRAIT-22')
        expect('real .m3: envi mask without Fresnel WARN (GEN-PORTRAIT-22)',
               any(s == 'WARN' and 'fresnel_type 0' in m for s, m in r), str(r))
        # GEN-PORTRAIT-23
        build(p('unshaded'), [{'name': 'Body', 'flags': 0x80000014, 'layers': {'layer_diff': {'bmp': D}}}])
        r = rows_for(p('unshaded'), 'GEN-PORTRAIT-23')
        expect('real .m3: unshaded non-background material INFO listing flag meanings (GEN-PORTRAIT-23)',
               len(r) == 1 and r[0][0] == 'INFO' and '0x4 unfogged, 0x8 two_sided, 0x10 unshaded' in r[0][1], str(r))
        # GEN-PORTRAIT-24
        build(p('eye_good'), [{'name': 'Eyes', 'blend': 2, 'layers': {'layer_emis1': {'color': (255, 119, 0)}}}])
        r = rows_for(p('eye_good'), 'GEN-PORTRAIT-24')
        expect('real .m3: additive eye with emissive colour PASS (GEN-PORTRAIT-24)',
               len(r) == 1 and r[0][0] == 'PASS', str(r))
        build(p('eye_bad'), [{'name': 'Eye', 'blend': 0, 'layers': {'layer_diff': {'bmp': 'Assets/Textures/Eye.dds'}}}])
        r = rows_for(p('eye_bad'), 'GEN-PORTRAIT-24')
        expect('real .m3: opaque eye without emissive WARN (GEN-PORTRAIT-24)',
               any(s == 'WARN' and "'Eye'" in m for s, m in r), str(r))
        # GEN-PORTRAIT-26
        build(p('lights'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}}}], lights=2)
        r = rows_for(p('lights'), 'GEN-PORTRAIT-26')
        expect('real .m3: 2 internal lights WARN (GEN-PORTRAIT-26)',
               len(r) == 1 and r[0][0] == 'WARN' and '2 internal LITE' in r[0][1], str(r))
        r = rows_for(p('env_good'), 'GEN-PORTRAIT-26')
        expect('real .m3: 0 internal lights PASS (GEN-PORTRAIT-26)', len(r) == 1 and r[0][0] == 'PASS', str(r))
        # GEN-PORTRAIT-27
        build(p('idle_short'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}}}], seqs=(('Stand', 2000),))
        r = rows_for(p('idle_short'), 'GEN-PORTRAIT-27')
        expect('real .m3: 2 s idle loop WARN (GEN-PORTRAIT-27)',
               any(s == 'WARN' and '2.00 s' in m for s, m in r), str(r))
        build(p('idle_ok'), [{'name': 'Body', 'layers': {'layer_diff': {'bmp': D}}}], seqs=(('Stand', 4000), ('Stand 01', 8500)))
        r = rows_for(p('idle_ok'), 'GEN-PORTRAIT-27')
        expect('real .m3: 4 s idle PASS and 8.5 s idle INFO (GEN-PORTRAIT-27)',
               any(s == 'PASS' for s, m in r) and any(s == 'INFO' and '8.50 s' in m for s, m in r)
               and not any(s == 'WARN' for s, m in r), str(r))



def _write_wav(path, seconds, rate=8000):
    import wave
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b'\x00\x00' * int(round(seconds * rate)))


def talk_length_tests(expect):
    """GEN-PORTRAIT-30: synthetic in-memory portrait plus synthetic SoundData.xml and WAV files."""
    sl = FakeSectionList()
    seqs = [('Stand', 4000), ('Talk', 1900), ('Talk B', 900), ('Talk C', 1500)]
    model = SimpleNamespace(sequences=sl.add([
        SimpleNamespace(name=sl.add(list(n.encode('ascii')) + [0]), flags=0, anim_ms_start=0, anim_ms_end=ms)
        for n, ms in seqs]))
    T = lambda ref: C.text(ref, sl)
    xml = '''<?xml version="1.0" encoding="utf-8"?>
<Catalog>
  <CSound id="Unit_What">
    <AssetArray File="Assets\\Sounds\\Unit_What00.wav" FacialAnim="Talk" PortraitAnim="Talk"/>
  </CSound>
  <CSound id="Unit_Yes">
    <AssetArray File="Assets\\Sounds\\Unit_Yes00.wav" FacialAnim="Talk B" PortraitAnim="Talk B"/>
  </CSound>
  <CSound id="Unit_Pissed">
    <AssetArray>
      <File value="Assets\\Sounds\\Unit_Pissed00.wav"/>
      <FacialAnim value="Talk C"/>
    </AssetArray>
    <AssetArray File="Assets\\Sounds\\Unit_Gone00.wav" FacialAnim="Talk B"/>
    <AssetArray File="Assets\\Sounds\\Unit_Other00.wav" FacialAnim="Happy"/>
  </CSound>
</Catalog>
'''
    with tempfile.TemporaryDirectory() as td:
        gd = os.path.join(td, 'Base.SC2Data', 'GameData')
        sd = os.path.join(td, 'Assets', 'Sounds')
        os.makedirs(gd)
        os.makedirs(sd)
        open(os.path.join(gd, 'SoundData.xml'), 'w', encoding='utf-8').write(xml)
        _write_wav(os.path.join(sd, 'Unit_What00.wav'), 2.0)     # Talk 1.9 s <= 1.9 s: ok
        _write_wav(os.path.join(sd, 'Unit_Yes00.wav'), 1.2)      # Talk B 0.9 s <= 1.1 s: ok
        _write_wav(os.path.join(sd, 'Unit_Pissed00.wav'), 1.55)  # Talk C 1.5 s > 1.45 s: WARN
        rows = PC.talk_length_rows(sl, model, T, PC._SoundSource(td))
        warns = [m for s, r, m in rows if s == 'WARN' and r == 'GEN-PORTRAIT-30']
        expect('talk length: sequence longer than sound minus 0.1 s WARN (GEN-PORTRAIT-30)',
               len(warns) == 1 and "'Talk C'" in warns[0] and 'Unit_Pissed' in warns[0], str(rows))
        expect('talk length: sequences within sound minus 0.1 s give no WARN (GEN-PORTRAIT-30)',
               not any("'Talk'" in m or "'Talk B'" in m for m in warns), str(rows))
        expect('talk length: missing sound file is INFO "sound file not found, length unknown" (GEN-PORTRAIT-30)',
               any(s == 'INFO' and 'sound file not found, length unknown' in m and 'Unit_Gone00.wav' in m
                   for s, r, m in rows) and not any(s == 'FAIL' for s, r, m in rows), str(rows))
        expect('talk length: animation name that is not a sequence of the model is INFO only (GEN-PORTRAIT-30)',
               any(s == 'INFO' and 'Happy' in m for s, r, m in rows), str(rows))
        # boundary: exactly sound minus 0.1 s is allowed
        _write_wav(os.path.join(sd, 'Unit_Pissed00.wav'), 1.6)
        rows = PC.talk_length_rows(sl, model, T, PC._SoundSource(os.path.join(gd, 'SoundData.xml')))
        expect('talk length: sequence equal to sound minus 0.1 s passes, XML file input (GEN-PORTRAIT-30)',
               any(s == 'PASS' for s, r, m in rows if r == 'GEN-PORTRAIT-30')
               and not any(s == 'WARN' for s, r, m in rows), str(rows))
        # a long shared talk sequence on a short line
        _write_wav(os.path.join(sd, 'Unit_What00.wav'), 1.0)
        rows = PC.talk_length_rows(sl, model, T, PC._SoundSource(td))
        expect('talk length: shared long talk sequence on a short line WARN (GEN-PORTRAIT-30)',
               any(s == 'WARN' and "'Talk'" in m and 'Unit_What' in m for s, r, m in rows), str(rows))
    # default checker output is unchanged without --sound-data
    sl2, m2 = build_good_portrait()
    expect('talk length: not run without --sound-data',
           not any(r == 'GEN-PORTRAIT-30' for s, r, m in PC.check_portrait(sl2, m2, file_size=500_000)))

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    failures = []

    def expect(name, cond, detail=''):
        if not cond:
            failures.append(f'{name}: {detail}')
        print(f"{'OK  ' if cond else 'FAIL'} {name}" + (f' -- {detail}' if detail and not cond else ''))

    # 1. Known-good portrait: 0 FAIL, 0 WARN.
    sl, m = build_good_portrait()
    rows = PC.check_portrait(sl, m, file_size=500_000)
    expect('good portrait has no FAIL/WARN',
           all(s == 'PASS' or s == 'INFO' or r in ('GEN-PORTRAIT-22', 'GEN-PORTRAIT-27') for s, r, m in rows),
           str([x for x in rows if x[0] != 'PASS']))

    # 2. GEN-PORTRAIT-01: non-looping Stand 01 fails in portrait mode and --unit mode.
    sl, m = build_good_portrait()
    sl[m.sequences].append(SimpleNamespace(name=sl.add(list(b'Stand 01\0')), flags=0x1, anim_ms_start=0, anim_ms_end=1000))
    expect('portrait rejects non-looping Stand 01',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-01')))
    expect('unit mode rejects non-looping Stand 01',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m, unit_mode=True), 'GEN-PORTRAIT-01')))

    # 2b. Unit mode allows non-looping Attack.
    sl, m = build_good_portrait()
    sl[m.sequences].append(SimpleNamespace(name=sl.add(list(b'Attack\0')), flags=0x1, anim_ms_start=0, anim_ms_end=1000))
    expect('portrait rejects non-looping Attack',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-01')))
    expect('unit mode allows non-looping Attack',
           all(s == 'PASS' for s, _ in _by_rule(PC.check_portrait(sl, m, unit_mode=True), 'GEN-PORTRAIT-01')))

    # 3. GEN-PORTRAIT-02: crash anti-pattern (diff+emis1, uv_source_related=-1, flags=204, color_value=255, multi-quad).
    sl, m = build_good_portrait()
    bg_mat = sl[m.materials_standard][1]
    bad_diff = _make_layer(sl, 'Assets\\Textures\\BadBG_Diff.dds', flags=0xcc, hdr_id=0x2010)
    bad_emis = _make_layer(sl, 'Assets\\Textures\\BadBG_Emis.dds', flags=0xcc, uv_source_related=-1,
                           color_val=(255, 255, 255, 255), hdr_id=0x2011)
    bg_mat.layer_diff = sl.add([bad_diff])
    bg_mat.layer_emis1 = sl.add([bad_emis])
    bg_mat.hdr_emis = 2.0
    bg_mat.blend_mode = 2
    bg_mat.flags = 0x84000010  # extra unshaded bit
    sl[sl[m.divisions][0].regions][1].vertex_count = 20
    r02 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-02')
    expect('BG dual diff+emis1 & uvsr=-1 FAIL', sum(s == 'FAIL' for s, _ in r02) >= 2, str(r02))
    expect('BG deviations WARN (verts/flags/color/hdr/blend/mat)', sum(s == 'WARN' for s, _ in r02) >= 5, str(r02))

    # 4. GEN-PORTRAIT-03: team colour blend mode FAIL & opaque ARGB diffuse FAIL.
    sl, m = build_good_portrait()
    body_mat = sl[m.materials_standard][0]
    body_mat.blend_mode_emis1 = 4  # TEAMEMIS
    sl[body_mat.layer_diff][0].color_channels = 1  # ARGB
    r03 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-03')
    expect('TEAMEMIS blend mode FAIL', any(s == 'FAIL' for s, _ in r03), str(r03))
    expect('opaque ARGB diffuse FAIL', any(s == 'FAIL' and 'ARGB' in msg for s, msg in r03), str(r03))
    expect('opaque ARGB diffuse no longer WARN', not any(s == 'WARN' for s, _ in r03), str(r03))

    # 4b. GEN-PORTRAIT-03: ARGB on an alpha-blended material (blend_mode != 0) is allowed.
    sl, m = build_good_portrait()
    body_mat = sl[m.materials_standard][0]
    body_mat.blend_mode = 1  # alpha blend: diffuse alpha is transparency
    sl[body_mat.layer_diff][0].color_channels = 1  # ARGB
    r03b = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-03')
    expect('ARGB on alpha-blended material allowed', r03b and all(s == 'PASS' for s, _ in r03b), str(r03b))

    # 4c. GEN-PORTRAIT-03: opaque ARGB alone (no team blend mode) makes the checker fail.
    sl, m = build_good_portrait()
    sl[sl[m.materials_standard][0].layer_diff][0].color_channels = 1
    rows03 = PC.check_portrait(sl, m)
    expect('opaque ARGB alone yields FAIL', any(s == 'FAIL' and r == 'GEN-PORTRAIT-03' for s, r, _ in rows03), str(_by_rule(rows03, 'GEN-PORTRAIT-03')))

    # 5. GEN-PORTRAIT-04: LITE lights > 0 & missing envi WARN.
    sl, m = build_good_portrait()
    m.lights = sl.add([SimpleNamespace(shape=0)])
    sl[m.materials_standard][0].layer_envi = sl.empty()
    r04 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-04')
    expect('LITE>0 and missing envi WARN', sum(s == 'WARN' for s, _ in r04) == 2, str(r04))

    # 6. GEN-PORTRAIT-05: duplicate AnimationReferenceHeader.id FAIL (including active placeholder 1).
    sl, m = build_good_portrait()
    sl[sl[m.materials_standard][1].layer_emis1][0].color_value.header.id = 0x1001
    expect('duplicate non-placeholder anim header id FAIL',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-05')))

    sl, m = build_good_portrait()
    sl[sl[m.materials_standard][0].layer_diff][0].color_value.header.id = 1
    sl[sl[m.materials_standard][1].layer_emis1][0].color_value.header.id = 1
    sl[sl[m.sequence_transformation_collections][0].anim_ids].append(1)
    expect('duplicate active placeholder id=1 FAIL',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-05')))

    # 7. GEN-PORTRAIT-06: CHAR aliasing & zeroed LAYR copy FAIL.
    sl, m = build_good_portrait()
    shared_bmp = sl[sl[m.materials_standard][0].layer_diff][0].color_bitmap
    sl[sl[m.materials_standard][1].layer_emis1][0].color_bitmap = shared_bmp
    expect('layer color_bitmap aliasing FAIL',
           any(s == 'FAIL' and 'alias' in msg for s, msg in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-06')))

    sl, m = build_good_portrait()
    lay = sl[sl[m.materials_standard][0].layer_diff][0]
    lay.flags = 0
    lay.uv_tiling.null.x = 0.0
    lay.uv_tiling.null.y = 0.0
    lay.color_multiply.null = 0.0
    r06 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-06')
    expect('zeroed LAYR copy fields FAIL', sum(s == 'FAIL' for s, _ in r06) == 3, str(r06))

    # 8. GEN-PORTRAIT-07: mismatched SD* track fend FAIL.
    sl, m = build_good_portrait()
    sl[sl[m.sequence_transformation_collections][0].sd3v][0].fend = 1000
    expect('mismatched track fend FAIL',
           any(s == 'FAIL' for s, _ in _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-07')))

    # 9. GEN-PORTRAIT-08: missing CameraPortrait FAIL; missing CameraAvatar WARN; use_vertical_fov != 1 WARN.
    sl, m = build_good_portrait()
    m.cameras = sl.add([SimpleNamespace(name=sl.add(list(b'CameraAvatar\0')), use_vertical_fov=1)])
    r08 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08')
    expect('missing CameraPortrait FAIL', any(s == 'FAIL' and 'CameraPortrait' in msg for s, msg in r08), str(r08))

    sl, m = build_good_portrait()
    m.cameras = sl.add([SimpleNamespace(name=sl.add(list(b'Portrait\0')), use_vertical_fov=1)])
    r08 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08')
    expect('camera named only Portrait: CameraPortrait FAIL and CameraAvatar WARN',
           any(s == 'FAIL' and 'CameraPortrait' in msg for s, msg in r08)
           and any(s == 'WARN' and 'CameraAvatar' in msg for s, msg in r08), str(r08))

    sl, m = build_good_portrait()
    m.cameras = sl.add([SimpleNamespace(name=sl.add(list(b'CameraPortrait\0')), use_vertical_fov=1)])
    r08 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08')
    expect('missing CameraAvatar WARN',
           any(s == 'WARN' and 'CameraAvatar' in msg for s, msg in r08)
           and not any(s == 'FAIL' for s, _ in r08), str(r08))

    sl, m = build_good_portrait()
    sl[m.cameras][0].use_vertical_fov = 0
    r08 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08')
    expect('use_vertical_fov=0 WARN',
           any(s == 'WARN' and 'use_vertical_fov=0' in msg for s, msg in r08), str(r08))

    sl, m = build_good_portrait()
    r08 = _by_rule(PC.check_portrait(sl, m), 'GEN-PORTRAIT-08')
    r08_cam = [x for x in r08 if 'headroom' not in x[1]]
    expect('stock-like cameras PASS (GEN-PORTRAIT-08)', len(r08_cam) == 1 and r08_cam[0][0] == 'PASS', str(r08))

    # 10. GEN-PORTRAIT-09: over-budget bones/verts/bytes WARN.
    sl, m = build_good_portrait()
    m.bones = sl.add([SimpleNamespace(name=sl.add(list(b'B\0'))) for _ in range(150)])
    sl[m.divisions][0].vertex_count = 12000
    r09 = _by_rule(PC.check_portrait(sl, m, file_size=3_400_000), 'GEN-PORTRAIT-09')
    expect('over-budget bones/verts/bytes WARN', sum(s == 'WARN' for s, _ in r09) == 3, str(r09))

    # 11. Real saved and reloaded .m3 files with multi-entry sections (not mocks).
    real_file_tests(expect, a.m3studio)
    camera_direction_tests(expect, a.m3studio)
    real_crash_black_tests(expect, a.m3studio)
    headroom_tests(expect, a.m3studio)
    look_rule_tests(expect, a.m3studio)
    talk_length_tests(expect)

    if failures:
        print(f'\nSELFTEST PORTRAIT FAILED ({len(failures)} failures)')
        sys.exit(1)
    print('\nSELFTEST PORTRAIT PASS')


if __name__ == '__main__':
    main()
