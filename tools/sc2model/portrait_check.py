#!/usr/bin/env python3
"""Static quality checker for StarCraft II .m3 unit portrait models (pure Python, uses m3studio io_m3).

  python3 tools/sc2model/portrait_check.py model.m3 [more.m3 ...] [--unit] [--json]
      [--max-bones 120] [--max-verts 8000] [--max-bytes 1500000] [--m3studio DIR]

Checks rules GEN-PORTRAIT-01..09 from docs/knowledge/sc2-portrait-models.md:
  01 SEQS.flags bit 0x1 (not_looping): FAIL on any portrait sequence (or any Stand* seq with --unit).
  02 Background pattern: FAIL on filled emissive layer with uv_source_related < 0, or background
     material with both layer_diff and layer_emis1 filled; WARN on deviations from the stock pattern
     (4 verts, LAYR.flags 0xec, color_value (0,0,0,0), hdr_emis 1.0, blend_mode 0, plain MAT flags).
  03 Team colour: FAIL on TEAMEMIS (4) / TEAMDIFF (5) blend modes; FAIL on opaque (blend_mode 0)
     diffuse ARGB (1), because opaque diffuse alpha is read as the team-colour mask. ARGB on
     alpha-blended materials (blend_mode != 0) is allowed, where alpha is used for transparency.
  04 Lighting: WARN on LITE > 0 in portrait mode or missing layer_envi on non-background materials.
  05 Unique AnimationReferenceHeader.id across the model (ignores unset 0 and exporter default 1
     unless referenced by STC_.anim_ids): FAIL on duplicates.
  06 Layer aliasing and zeroed copies: FAIL when two distinct filled layers share a referenced
     CHAR/section index, or a filled LAYR has zeroed copy fields (flags==0, uv_tiling==(0,0),
     color_multiply==0).
  07 Animation track end: FAIL when a matched STC_ SD* track has fend != SEQS.anim_ms_end.
  08 Cameras: FAIL if no camera named CameraPortrait; WARN if no CameraAvatar; WARN if a camera has
     use_vertical_fov != 1 (stock portrait cameras use vertical FOV); WARN if the rest-pose -Z axis
     (forward) of a CameraPortrait/CameraAvatar bone, or of the camera bone of a portrait without a
     camera named CameraPortrait, points more than 45 deg away from the model bounding centre and from
     Ref_Head (stock portrait camera bones use +X right, +Y up, -Z forward).
  09 Complexity/size budget: WARN when bones, vertices, or file bytes exceed thresholds.

Exit code: 0 = no FAIL (WARN allowed); 1 = any FAIL or load error; 2 = m3studio not found.
Static checks do not prove the portrait loads or renders correctly in StarCraft II.
"""
import argparse, json, math, os, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C

SEQ_NOT_LOOPING = 0x1
MAT_TWO_SIDED = 0x8
MAT_BACKGROUND_OBJECT = 0x4000000
MAT_GEOMETRY_VISIBLE = 0x80000000
MAT_PLAIN_BG_ALLOWED = MAT_TWO_SIDED | MAT_BACKGROUND_OBJECT | MAT_GEOMETRY_VISIBLE
LAYR_STOCK_BG_FLAGS = 0xec  # 236: uv_wrap_x | uv_wrap_y | color_clamp | color_add | color_mult
TEAM_COLOR_BLENDS = {4: 'TEAMEMIS', 5: 'TEAMDIFF'}
CHANNEL_ARGB = 1

SD_TRACK_FIELDS = ('sdev', 'sd2v', 'sd3v', 'sd4q', 'sdcc', 'sdr3', 'sdu8', 'sds6', 'sdu6', 'sds3', 'sdu3', 'sdfg', 'sdmb')
MAT_LAYER_FIELDS = (
    'layer_diff', 'layer_decal', 'layer_spec', 'layer_gloss', 'layer_emis1', 'layer_emis2',
    'layer_envi', 'layer_envi_mask', 'layer_alpha1', 'layer_alpha2', 'layer_norm', 'layer_height',
    'layer_light', 'layer_ao', 'layer_norm_blend1_mask', 'layer_norm_blend2_mask',
    'layer_norm_blend1', 'layer_norm_blend2',
)


def _entries(val):
    """Return the entries of a dereferenced section as a list.

    In-memory fixtures return plain lists, but m3studio's io_m3 returns an M3Section for a real loaded
    .m3 file. An M3Section is neither a list nor a tuple, so it must be unwrapped through its content
    (it is also iterable); otherwise only the section object itself would be seen and every entry after
    the first would be skipped.
    """
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return list(val)
    content = getattr(val, 'content', None)
    if isinstance(content, (list, tuple)):
        return list(content)
    if hasattr(val, '__iter__') and not isinstance(val, (str, bytes, bytearray, dict)):
        return list(val)
    return [val]


def _deref(sl, ref):
    if ref is None:
        return []
    entries = getattr(ref, 'entries', None)
    idx = getattr(ref, 'index', None)
    if entries is None or idx is None:
        return []
    if not entries:
        return []
    try:
        val = sl[ref]
        return _entries(val)
    except Exception:
        return []


def _ref_key(ref):
    if ref is None:
        return None
    entries = getattr(ref, 'entries', None)
    idx = getattr(ref, 'index', None)
    if not entries or idx is None:
        return None
    return (int(idx), int(len(entries) if isinstance(entries, (list, tuple)) else entries))


def _is_filled_layer(sl, lay):
    if lay is None:
        return False
    bmp = C.text(getattr(lay, 'color_bitmap', None), sl) if hasattr(lay, 'color_bitmap') else ''
    return bool(bmp)


def _is_bg_material(name, flags):
    if flags & MAT_BACKGROUND_OBJECT:
        return True
    low = (name or '').strip().lower()
    if low == 'bg' or 'background' in low:
        return True
    tokens = [t for t in low.replace('-', '_').replace(' ', '_').split('_') if t]
    return 'bg' in tokens


def _color_tuple(col):
    if col is None:
        return None
    if all(hasattr(col, c) for c in ('r', 'g', 'b', 'a')):
        return (int(col.r), int(col.g), int(col.b), int(col.a))
    return None


def _vec2_tuple(v):
    if v is None:
        return None
    if hasattr(v, 'x') and hasattr(v, 'y'):
        return (float(v.x), float(v.y))
    return None


def _is_stand_seq(name):
    n = (name or '').strip().lower()
    return n == 'stand' or n.startswith('stand ')


def _collect_anim_ids_and_stc_ids(sl, model):
    """Collect (anim_id -> [paths]) across reachable structs and set of active ids in STC_.anim_ids."""
    active_ids = set()
    for stc in _deref(sl, getattr(model, 'sequence_transformation_collections', None)):
        for v in _deref(sl, getattr(stc, 'anim_ids', None)):
            if isinstance(v, int):
                active_ids.add(v)
            elif hasattr(v, 'value'):
                active_ids.add(int(v.value))

    seen_refs = set()
    seen_objs = set()
    id_locs = defaultdict(list)

    def walk(obj, path):
        if obj is None or isinstance(obj, (int, float, str, bytes, bytearray, bool)):
            return
        oid = id(obj)
        if oid in seen_objs:
            return
        seen_objs.add(oid)

        # Check AnimationReferenceHeader directly on this struct.
        hdr = getattr(obj, 'header', None)
        if hdr is not None and hasattr(hdr, 'id') and hasattr(hdr, 'interpolation'):
            aid = getattr(hdr, 'id', None)
            if isinstance(aid, int):
                id_locs[aid].append(path)

        # Recurse through public attributes (or __dict__ for io_m3 structs).
        attrs = getattr(obj, '__dict__', None)
        if attrs is None:
            return
        for k, v in attrs.items():
            if k.startswith('_') or k in ('desc', 'history', 'fields'):
                continue
            if hasattr(v, 'entries') and hasattr(v, 'index'):
                rk = _ref_key(v)
                if rk is None or rk in seen_refs:
                    continue
                # Skip raw vertex/face/index/byte/text arrays for speed.
                if k in ('vertices', 'faces', 'color_bitmap', 'name', 'anim_ids', 'anim_refs', 'frames', 'keys'):
                    continue
                seen_refs.add(rk)
                for i, item in enumerate(_deref(sl, v)):
                    walk(item, f'{path}.{k}[{i}]')
            elif isinstance(v, (list, tuple)):
                for i, item in enumerate(v):
                    if not isinstance(item, (int, float, str, bytes, bytearray, bool)):
                        walk(item, f'{path}.{k}[{i}]')
            elif not isinstance(v, (int, float, str, bytes, bytearray, bool)):
                walk(v, f'{path}.{k}')

    walk(model, 'model')
    return id_locs, active_ids


def _material_vertex_counts(sl, model):
    """Map material_standard index -> total unique vertex count summed across batches referencing it."""
    mat_refs = _deref(sl, getattr(model, 'material_references', None))
    counts = defaultdict(int)
    for dv in _deref(sl, getattr(model, 'divisions', None)):
        regions = _deref(sl, getattr(dv, 'regions', None))
        for b in _deref(sl, getattr(dv, 'batches', None)):
            ri = getattr(b, 'region_index', -1)
            mri = getattr(b, 'material_reference_index', -1)
            if 0 <= ri < len(regions) and 0 <= mri < len(mat_refs):
                mr = mat_refs[mri]
                if getattr(mr, 'type', -1) == 1:  # standard material
                    mi = getattr(mr, 'material_index', -1)
                    counts[mi] += int(getattr(regions[ri], 'vertex_count', 0))
    return counts


def _total_vertex_count(sl, model):
    total = 0
    for dv in _deref(sl, getattr(model, 'divisions', None)):
        vc = getattr(dv, 'vertex_count', None)
        if isinstance(vc, int) and vc > 0:
            total += vc
        else:
            total += sum(int(getattr(r, 'vertex_count', 0)) for r in _deref(sl, getattr(dv, 'regions', None)))
    return total



# GEN-PORTRAIT-08 camera bone orientation.
# Stock portrait camera bones use +X right, +Y up, -Z forward (the camera looks along its local -Z).
# A camera bone left in unrotated importer axes has +X forward instead.
CAM_FORWARD_MAX_ANGLE = 45.0  # degrees between the camera's -Z and the direction to the model
PORTRAIT_CAMERA_NAMES = ('CameraPortrait', 'CameraAvatar')


def _mat4(M):
    """4x4 matrix (list of rows) from an io_m3 MAT4 structure, or None."""
    try:
        return [[float(getattr(getattr(M, r), c)) for c in 'xyzw'] for r in 'xyzw']
    except Exception:
        return None


def _mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _mat_inv(A):
    """Inverse of a 4x4 matrix by Gauss-Jordan elimination, or None if singular."""
    n = 4
    M = [list(A[i]) + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None
        M[col], M[piv] = M[piv], M[col]
        p = M[col][col]
        M[col] = [v / p for v in M[col]]
        for r in range(n):
            if r != col and M[r][col] != 0.0:
                f = M[r][col]
                M[r] = [a - f * b for a, b in zip(M[r], M[col])]
    return [row[n:] for row in M]


def _quat_mat3_rows(q):
    x, y, z, w = q
    n = x * x + y * y + z * z + w * w
    if n <= 1e-12:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    s = 2.0 / n
    R = [[1 - s * (y * y + z * z), s * (x * y - z * w), s * (x * z + y * w)],
         [s * (x * y + z * w), 1 - s * (x * x + z * z), s * (y * z - x * w)],
         [s * (x * z - y * w), s * (y * z + x * w), 1 - s * (x * x + y * y)]]
    return [[R[j][i] for j in range(3)] for i in range(3)]  # transposed, row-vector convention


def _bone_local_matrix(b):
    """Rest local transform of a bone from its default location/rotation/scale (row-vector convention)."""
    loc = b.location.default
    rot = b.rotation.default
    scl = b.scale.default
    R = _quat_mat3_rows([float(rot.x), float(rot.y), float(rot.z), float(rot.w)])
    sc = [float(scl.x), float(scl.y), float(scl.z)]
    M = [[R[i][j] * sc[i] for j in range(3)] + [0.0] for i in range(3)]
    M.append([float(loc.x), float(loc.y), float(loc.z), 1.0])
    return M


def _bone_rest_world(sl, bones, rests, i):
    """World rest matrix of bone i: inverse of its inverse bind pose (IREF), else the rest transform chain."""
    if 0 <= i < len(rests):
        I = _mat4(getattr(rests[i], 'matrix', None))
        if I is not None:
            W = _mat_inv(I)
            if W is not None:
                return W
    try:
        W = None
        seen = set()
        j = i
        while 0 <= j < len(bones) and j not in seen:
            seen.add(j)
            L = _bone_local_matrix(bones[j])
            W = L if W is None else _mat_mul(W, L)
            j = int(getattr(bones[j], 'parent', -1))
        return W
    except Exception:
        return None


def _xyz(v):
    return [float(v.x), float(v.y), float(v.z)]


def _angle_deg(a, b):
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na < 1e-9 or nb < 1e-9:
        return None
    d = sum(x * y for x, y in zip(a, b)) / (na * nb)
    return math.degrees(math.acos(max(-1.0, min(1.0, d))))


def _camera_direction_rows(sl, model, T):
    """WARN rows for portrait camera bones whose rest -Z axis does not point at the model."""
    bones = _deref(sl, getattr(model, 'bones', None))
    rests = _deref(sl, getattr(model, 'bone_rests', None))
    cams = _deref(sl, getattr(model, 'cameras', None))
    if not bones or not cams:
        return []
    names = [T(getattr(b, 'name', '')).strip() for b in bones]

    # Targets: model bounding centre and the Ref_Head attachment bone.
    targets = []
    bb = getattr(model, 'boundings', None)
    if bb is not None and hasattr(bb, 'min') and hasattr(bb, 'max'):
        lo, hi = _xyz(bb.min), _xyz(bb.max)
        if any(abs(h - l) > 1e-6 for l, h in zip(lo, hi)):
            targets.append(('the model bounding centre', [(l + h) / 2.0 for l, h in zip(lo, hi)]))
    for a in _deref(sl, getattr(model, 'attachment_points', None)):
        if T(getattr(a, 'name', '')).strip() == 'Ref_Head':
            bi = int(getattr(a, 'bone', -1))
            W = _bone_rest_world(sl, bones, rests, bi) if 0 <= bi < len(bones) else None
            if W is not None:
                targets.append(('Ref_Head', list(W[3][:3])))
            break
    if not targets:
        return []

    # Camera bones: the bone of each CameraPortrait/CameraAvatar camera, bones of those names, and,
    # when the portrait has no camera named CameraPortrait, the bones of its other cameras.
    todo = []  # (bone index, label)
    cam_names = [T(getattr(c, 'name', '')).strip() for c in cams]
    for c, cn in zip(cams, cam_names):
        bi = getattr(c, 'bone', None)
        if bi is None:
            continue
        bi = int(bi)
        if cn in PORTRAIT_CAMERA_NAMES or 'CameraPortrait' not in cam_names:
            if 0 <= bi < len(bones):
                todo.append((bi, f'camera {cn!r} bone {names[bi]!r}'))
    for bi, bn in enumerate(names):
        if bn in PORTRAIT_CAMERA_NAMES:
            todo.append((bi, f'bone {bn!r}'))

    rows = []
    done = set()
    for bi, label in todo:
        if bi in done:
            continue
        done.add(bi)
        W = _bone_rest_world(sl, bones, rests, bi)
        if W is None:
            continue
        fwd = [-W[2][0], -W[2][1], -W[2][2]]  # local -Z in world space
        pos = list(W[3][:3])
        angles = []
        for tname, tpos in targets:
            ang = _angle_deg(fwd, [t - p for t, p in zip(tpos, pos)])
            if ang is not None:
                angles.append((tname, ang))
        if not angles:
            continue
        if min(a for _, a in angles) > CAM_FORWARD_MAX_ANGLE:
            px = [W[0][0], W[0][1], W[0][2]]
            px_angles = [_angle_deg(px, [t - p for t, p in zip(tpos, pos)]) for _, tpos in targets]
            px_angles = [a for a in px_angles if a is not None]
            hint = ''
            if px_angles and min(px_angles) <= CAM_FORWARD_MAX_ANGLE:
                hint = (f' Its local +X axis points at the model ({min(px_angles):.1f} deg), which is the '
                        'unrotated importer orientation.')
            desc = ', '.join(f'{a:.1f} deg from {t}' for t, a in angles)
            rows.append(('WARN', 'GEN-PORTRAIT-08',
                         f'{label}: the camera -Z axis (forward) in the rest pose is ({fwd[0]:.2f}, {fwd[1]:.2f}, '
                         f'{fwd[2]:.2f}), {desc}; more than {CAM_FORWARD_MAX_ANGLE:.0f} deg, so the camera does not '
                         'look at the model. Stock portrait camera bones use +X right, +Y up, -Z forward; rotate the '
                         'camera bone so its -Z axis points at the head/upper torso.' + hint))
    return rows

def check_portrait(sl, model, file_size=None, unit_mode=False, max_bones=120, max_verts=8000, max_bytes=1_500_000):
    """Run GEN-PORTRAIT-01..09 checks on a loaded (sl, model). Returns list of (status, rule_id, message)."""
    rows = []
    T = lambda ref: C.text(ref, sl)

    # GEN-PORTRAIT-01: Looping sequences.
    seqs = _deref(sl, getattr(model, 'sequences', None))
    non_loop = []
    for s in seqs:
        sname = T(getattr(s, 'name', ''))
        sflags = int(getattr(s, 'flags', 0))
        if sflags & SEQ_NOT_LOOPING:
            if not unit_mode or _is_stand_seq(sname):
                non_loop.append((sname, sflags))
    if non_loop:
        desc = ', '.join(f"{n!r} (flags=0x{fl:x})" for n, fl in non_loop)
        label = 'Stand sequence(s)' if unit_mode else 'portrait sequence(s)'
        rows.append(('FAIL', 'GEN-PORTRAIT-01', f'non-looping {label} (SEQS.flags bit 0x1 set): {desc}'))
    else:
        rows.append(('PASS', 'GEN-PORTRAIT-01', f'{len(seqs)} sequence(s) checked: required sequences loop'))

    # Gather standard materials & layer usage.
    mats = _deref(sl, getattr(model, 'materials_standard', None))
    mat_verts = _material_vertex_counts(sl, model)
    bg_fail = 0
    bg_warn = 0
    tc_fail = 0
    tc_warn = 0
    any_envi = False
    has_non_bg = False
    layer_ref_owners = defaultdict(list)  # (field, ref_key) -> [(mat_name, layer_field)]
    alias_fail = 0
    zero_fail = 0
    seen_layer_objs = set()

    for mi, mm in enumerate(mats):
        mname = T(getattr(mm, 'name', ''))
        mflags = int(getattr(mm, 'flags', 0))
        blend_mode = int(getattr(mm, 'blend_mode', 0))
        hdr_emis = float(getattr(mm, 'hdr_emis', 1.0))
        is_bg = _is_bg_material(mname, mflags)

        diff_list = _deref(sl, getattr(mm, 'layer_diff', None))
        emis1_list = _deref(sl, getattr(mm, 'layer_emis1', None))
        emis2_list = _deref(sl, getattr(mm, 'layer_emis2', None))
        envi_list = _deref(sl, getattr(mm, 'layer_envi', None))
        diff_lay = diff_list[0] if diff_list else None
        emis1_lay = emis1_list[0] if emis1_list else None
        diff_filled = _is_filled_layer(sl, diff_lay)
        emis1_filled = _is_filled_layer(sl, emis1_lay)

        if not is_bg:
            has_non_bg = True
            if _is_filled_layer(sl, envi_list[0] if envi_list else None):
                any_envi = True

        # GEN-PORTRAIT-02: Emissive uv_source_related < 0 (any material).
        for efield, elist in (('layer_emis1', emis1_list), ('layer_emis2', emis2_list)):
            if elist and _is_filled_layer(sl, elist[0]):
                uvsr = int(getattr(elist[0], 'uv_source_related', 0))
                if uvsr < 0:
                    bg_fail += 1
                    rows.append(('FAIL', 'GEN-PORTRAIT-02',
                                 f'material {mname!r} {efield} has uv_source_related={uvsr} (< 0); '
                                 'stock portrait emissive background uses uv_source_related=0'))

        # GEN-PORTRAIT-02: Background material pattern.
        if is_bg and not unit_mode:
            if diff_filled and emis1_filled:
                bg_fail += 1
                rows.append(('FAIL', 'GEN-PORTRAIT-02',
                             f'background material {mname!r} fills both layer_diff and layer_emis1; '
                             'stock pattern leaves layer_diff empty and uses only layer_emis1'))
            vc = mat_verts.get(mi)
            if vc is not None and vc > 0 and vc != 4:
                bg_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-02',
                             f'background material {mname!r} draws {vc} vertices (stock pattern: 1 quad = 4 verts)'))
            if blend_mode != 0:
                bg_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-02',
                             f'background material {mname!r} has blend_mode={blend_mode} (stock pattern: 0 Opaque)'))
            if not math.isclose(hdr_emis, 1.0, rel_tol=1e-4, abs_tol=1e-4):
                bg_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-02',
                             f'background material {mname!r} has hdr_emis={hdr_emis:g} (stock pattern: 1.0)'))
            extra_flags = mflags & ~MAT_PLAIN_BG_ALLOWED
            if extra_flags:
                bg_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-02',
                             f'background material {mname!r} has non-plain MAT flags 0x{mflags:x} '
                             f'(extra bits 0x{extra_flags:x})'))
            if emis1_filled:
                eflags = int(getattr(emis1_lay, 'flags', 0))
                if eflags != LAYR_STOCK_BG_FLAGS:
                    bg_warn += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-02',
                                 f'background material {mname!r} layer_emis1 LAYR.flags={eflags} '
                                 f'(0x{eflags:x}); stock pattern uses 236 (0xec)'))
                cv = getattr(emis1_lay, 'color_value', None)
                def_col = _color_tuple(getattr(cv, 'default', None)) if cv is not None else None
                if def_col is not None and def_col != (0, 0, 0, 0):
                    bg_warn += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-02',
                                 f'background material {mname!r} layer_emis1 color_value={def_col}; '
                                 'stock pattern uses (0,0,0,0)'))

        # GEN-PORTRAIT-03: No team colour in portraits.
        if not unit_mode:
            for bfield in ('blend_mode_emis1', 'blend_mode_emis2', 'blend_mode_layer'):
                bv = int(getattr(mm, bfield, 0))
                if bv in TEAM_COLOR_BLENDS:
                    tc_fail += 1
                    rows.append(('FAIL', 'GEN-PORTRAIT-03',
                                 f'material {mname!r} uses {bfield}={bv} ({TEAM_COLOR_BLENDS[bv]}); '
                                 'stock portraits use no team colour'))
            if blend_mode == 0 and diff_filled:
                ch = int(getattr(diff_lay, 'color_channels', 0))
                if ch == CHANNEL_ARGB:
                    tc_fail += 1
                    rows.append(('FAIL', 'GEN-PORTRAIT-03',
                                 f'opaque material {mname!r} layer_diff uses color_channels=1 (ARGB); '
                                 'opaque diffuse alpha is read as the team-colour mask, and stock portraits use no team colour '
                                 '(ARGB is allowed only on alpha-blended materials, blend_mode != 0)'))

        # GEN-PORTRAIT-06: CHAR/section aliasing between layers & zeroed LAYR copies.
        for lf in MAT_LAYER_FIELDS:
            lref = getattr(mm, lf, None)
            llist = _deref(sl, lref)
            if not llist:
                continue
            lay = llist[0]
            if not _is_filled_layer(sl, lay):
                continue
            bmp_ref = getattr(lay, 'color_bitmap', None)
            brk = _ref_key(bmp_ref)
            if brk is not None:
                layer_ref_owners[('color_bitmap', brk)].append((mname, lf))
            # Avoid double-reporting the exact same layer object via shared MAT layer ref.
            loid = id(lay)
            if loid in seen_layer_objs:
                continue
            seen_layer_objs.add(loid)
            lflags = int(getattr(lay, 'flags', 0))
            if lflags == 0:
                zero_fail += 1
                rows.append(('FAIL', 'GEN-PORTRAIT-06',
                             f'material {mname!r} {lf} is filled but LAYR.flags == 0 (looks like a zeroed copy)'))
            uv_til = getattr(lay, 'uv_tiling', None)
            if uv_til is not None:
                uv_null = _vec2_tuple(getattr(uv_til, 'null', None))
                if uv_null == (0.0, 0.0):
                    zero_fail += 1
                    rows.append(('FAIL', 'GEN-PORTRAIT-06',
                                 f'material {mname!r} {lf} has uv_tiling.null == (0, 0) (looks like a zeroed copy)'))
            cm = getattr(lay, 'color_multiply', None)
            if cm is not None and hasattr(cm, 'null'):
                if float(cm.null) == 0.0:
                    zero_fail += 1
                    rows.append(('FAIL', 'GEN-PORTRAIT-06',
                                 f'material {mname!r} {lf} has color_multiply.null == 0.0 (looks like a zeroed copy)'))

    if bg_fail == 0 and bg_warn == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-02', 'background material pattern and emissive uv_source_related OK'))
    if not unit_mode and tc_fail == 0 and tc_warn == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-03', 'no team-colour blend modes or ARGB diffuse masks in portrait'))

    for (field, rk), owners in layer_ref_owners.items():
        if len(owners) > 1:
            alias_fail += 1
            odesc = ', '.join(f'{mn}.{lf}' for mn, lf in owners)
            rows.append(('FAIL', 'GEN-PORTRAIT-06',
                         f'distinct layers alias the same {field} section ref {rk}: {odesc}'))
    if alias_fail == 0 and zero_fail == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-06', 'no layer CHAR/section aliasing or zeroed LAYR copies found'))

    # GEN-PORTRAIT-04: LITE lights and envi cubemap (portrait mode only).
    if not unit_mode:
        lights = _deref(sl, getattr(model, 'lights', None))
        light_issues = 0
        if lights:
            light_issues += 1
            rows.append(('WARN', 'GEN-PORTRAIT-04',
                         f'portrait defines {len(lights)} LITE light(s); stock portraits use 0 lights '
                         '(coloured lights cause shifting colours)'))
        if has_non_bg and not any_envi:
            light_issues += 1
            rows.append(('WARN', 'GEN-PORTRAIT-04',
                         'no non-background material defines layer_envi; stock portraits light via envi cubemap + envi_mask'))
        if light_issues == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-04', '0 LITE lights and layer_envi present'))

    # GEN-PORTRAIT-05: Unique AnimationReferenceHeader.id across the model.
    id_locs, active_ids = _collect_anim_ids_and_stc_ids(sl, model)
    dup_ids = []
    for aid, locs in sorted(id_locs.items()):
        if len(locs) <= 1:
            continue
        if aid == 0:
            continue
        if aid == 1 and aid not in active_ids:
            continue
        dup_ids.append((aid, locs))
    if dup_ids:
        parts = [f'0x{aid:x} ({len(locs)}x: {", ".join(locs[:3])})' for aid, locs in dup_ids[:5]]
        more = f' (+{len(dup_ids) - 5} more)' if len(dup_ids) > 5 else ''
        rows.append(('FAIL', 'GEN-PORTRAIT-05',
                     f'{len(dup_ids)} duplicate AnimationReferenceHeader.id value(s): {"; ".join(parts)}{more}'))
    else:
        rows.append(('PASS', 'GEN-PORTRAIT-05', 'all checked AnimationReferenceHeader.id values are unique'))

    # GEN-PORTRAIT-07: SD* track fend == SEQS.anim_ms_end.
    seq_by_name = {T(getattr(s, 'name', '')).strip(): s for s in seqs}
    stgs = _deref(sl, getattr(model, 'sequence_transformation_groups', None))
    stcs = _deref(sl, getattr(model, 'sequence_transformation_collections', None))
    fend_bad = []
    tracks_checked = 0
    for gi, stg in enumerate(stgs):
        gname = T(getattr(stg, 'name', '')).strip()
        seq = seq_by_name.get(gname)
        if seq is None and len(stgs) == len(seqs):
            seq = seqs[gi]
        if seq is None:
            continue
        seq_end = int(getattr(seq, 'anim_ms_end', 0))
        for si in _deref(sl, getattr(stg, 'stc_indices', None)):
            sidx = si if isinstance(si, int) else getattr(si, 'value', -1)
            if not (0 <= sidx < len(stcs)):
                continue
            stc = stcs[sidx]
            for tf in SD_TRACK_FIELDS:
                for ti, tr in enumerate(_deref(sl, getattr(stc, tf, None))):
                    fend = int(getattr(tr, 'fend', 0))
                    has_frames = bool(_deref(sl, getattr(tr, 'frames', None)))
                    if fend > 0 or has_frames:
                        tracks_checked += 1
                        if fend != seq_end:
                            fend_bad.append(f'{gname}.{tf}[{ti}] fend={fend} != seq_end={seq_end}')
    if fend_bad:
        sample = '; '.join(fend_bad[:5])
        more = f' (+{len(fend_bad) - 5} more)' if len(fend_bad) > 5 else ''
        rows.append(('FAIL', 'GEN-PORTRAIT-07',
                     f'{len(fend_bad)} animation track(s) do not end at sequence end: {sample}{more}'))
    else:
        rows.append(('PASS', 'GEN-PORTRAIT-07', f'{tracks_checked} animation track(s) match sequence end'))

    # GEN-PORTRAIT-08: CameraPortrait framing (portrait mode only).
    if not unit_mode:
        cam_objs = _deref(sl, getattr(model, 'cameras', None))
        cams = [T(getattr(c, 'name', '')).strip() for c in cam_objs]
        cam_issues = 0
        if 'CameraPortrait' in cams:
            rows.append(('PASS', 'GEN-PORTRAIT-08', f'CameraPortrait present (cameras: {", ".join(cams)})'))
        else:
            cam_issues += 1
            rows.append(('FAIL', 'GEN-PORTRAIT-08',
                         f'no CameraPortrait camera found (cameras: {", ".join(cams) or "none"}); '
                         'stock portraits use a camera named CameraPortrait on a bone of the same name; '
                         'frame like stock portraits: head and upper torso visible, whole head silhouette inside the frame'))
        if 'CameraAvatar' not in cams:
            cam_issues += 1
            rows.append(('WARN', 'GEN-PORTRAIT-08',
                         f'no CameraAvatar camera found (cameras: {", ".join(cams) or "none"}); '
                         'stock portraits include CameraAvatar next to CameraPortrait'))
        for c, cname in zip(cam_objs, cams):
            vfov = getattr(c, 'use_vertical_fov', None)
            if vfov is not None and int(vfov) != 1:
                cam_issues += 1
                rows.append(('WARN', 'GEN-PORTRAIT-08',
                             f'camera {cname!r} has use_vertical_fov={int(vfov)}; stock portrait cameras use '
                             'use_vertical_fov=1 (vertical FOV) for the tall in-game portrait frame (about 152:232)'))
        rows.extend(_camera_direction_rows(sl, model, T))

    # GEN-PORTRAIT-09: Complexity and file-size budget (portrait mode only).
    if not unit_mode:
        nbones = len(_deref(sl, getattr(model, 'bones', None)))
        nverts = _total_vertex_count(sl, model)
        bwarn = 0
        if nbones > max_bones:
            bwarn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-09',
                         f'portrait has {nbones} bones (threshold {max_bones}; stock ~60)'))
        if nverts > max_verts:
            bwarn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-09',
                         f'portrait has {nverts} vertices (threshold {max_verts}; stock ~2.2-2.6k)'))
        if file_size is not None and file_size > max_bytes:
            bwarn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-09',
                         f'portrait file is {file_size / 1e6:.2f} MB (threshold {max_bytes / 1e6:.2f} MB; stock ~0.4-0.6 MB)'))
        if bwarn == 0:
            sz = f', {file_size / 1e6:.2f} MB' if file_size is not None else ''
            rows.append(('PASS', 'GEN-PORTRAIT-09', f'within portrait budget ({nbones} bones, {nverts} verts{sz})'))

    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('models', nargs='+', help='.m3 file(s)')
    ap.add_argument('--unit', action='store_true', help='unit-model mode (only checks Stand looping, emissive uv_source_related, aliasing/zeroed layers, track fend)')
    ap.add_argument('--json', action='store_true', help='print JSON instead of text')
    ap.add_argument('--max-bones', type=int, default=120)
    ap.add_argument('--max-verts', type=int, default=8000)
    ap.add_argument('--max-bytes', type=int, default=1_500_000)
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)

    rc = 0
    out = []
    for p in a.models:
        try:
            sl = io.M3SectionList.load(p)
            model = sl[sl[0][0].model][0]
            rows = check_portrait(sl, model, file_size=os.path.getsize(p), unit_mode=a.unit,
                                  max_bones=a.max_bones, max_verts=a.max_verts, max_bytes=a.max_bytes)
            nf = sum(s == 'FAIL' for s, _, _ in rows)
            nw = sum(s == 'WARN' for s, _, _ in rows)
            if nf:
                rc = 1
            out.append({'file': p, 'fail': nf, 'warn': nw,
                        'checks': [{'status': s, 'rule': r, 'message': m} for s, r, m in rows]})
            if not a.json:
                print(f'FILE {p}')
                for s, r, m in rows:
                    print(f'  {s:<4} {r} {m}')
                verdict = 'FAIL' if nf else 'PASS'
                print(f'  PORTRAITCHECK {verdict} ({nf} FAIL, {nw} WARN) — static only, not in-game proof.')
        except Exception as e:
            rc = 1
            out.append({'file': p, 'error': f'{type(e).__name__}: {e}'})
            if not a.json:
                print(f'FILE {p}: LOAD FAILED {type(e).__name__}: {e}')
    if a.json:
        print(json.dumps(out, indent=2))
    return rc


if __name__ == '__main__':
    sys.exit(main())
