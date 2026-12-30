#!/usr/bin/env python3
"""Static quality checker for StarCraft II .m3 unit portrait models (pure Python, uses m3studio io_m3).

  python3 tools/sc2model/portrait_check.py model.m3 [more.m3 ...] [--unit] [--json]
      [--max-bones 120] [--max-verts 8000] [--max-bytes 1500000] [--m3studio DIR]

Checks rules GEN-PORTRAIT-01..09 and 15..20 from docs/knowledge/sc2-portrait-models.md:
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
     Ref_Head (stock portrait camera bones use +X right, +Y up, -Z forward). Headroom: the rest-pose
     subject (standard materials that are not background) is skinned and projected through
     CameraPortrait into the tall 152:232 frame and rasterised; WARN when the empty space above the
     topmost subject pixel is > 8% of the frame height (target <= 5%) or an empty square anchored at a
     top corner has a side >= 25% of the frame height. When the projection fails a plausibility check
     (a projected triangle larger than half the frame, subject covering >= 98% of the frame, nothing
     inside the frame, or missing data) the result is INFO: measure on a render instead.
  09 Complexity/size budget: WARN when bones, vertices, or file bytes exceed thresholds.
  15 SEQS bounding sphere (portrait mode): FAIL on any radius <= 0 or min == max.
  16 REGN bone lookup count (portrait mode): WARN when bone_lookup_count > 40 ("split the region").
  17 Textured layer_emis1 (portrait mode): FAIL on any AnimRef id of 0 or duplicated within the model;
     WARN on m3 version >= 29 (known portrait crash pattern; suggest diffuse/unlit layer).
  18 Empty diffuse ref / zero triplanar scale (portrait mode): WARN on entries=0 diffuse bitmap in a
     used material, and on a textured layer with uv_triplanar_scale (0,0,0) on m3 version >= 29.
  19 Camera bone tracks (portrait mode): WARN when a camera bone has animated bit 0x200 or valid
     loc/rot/scale AnimRef flags (0x6) without a matching STC track.
  20 Clipping & texture budget (portrait mode): WARN when >10% of rest-pose vertices lie outside
     [near, far] of CameraPortrait or behind it, and when resolved portrait .dds textures exceed
     1024x1024 or total >4 MB (missing textures are skipped silently).
  30 Talk sequence length (only with --sound-data): WARN when a sound asset's FacialAnim or PortraitAnim
     names a sequence of the model that is longer than that sound's length minus 0.1 s. Sound lengths are
     read from WAV, Ogg Vorbis and Ogg Opus. A sound file that is not found gives INFO
     "sound file not found, length unknown".

Exit code: 0 = no FAIL (WARN allowed); 1 = any FAIL or load error; 2 = m3studio not found.
Static checks do not prove the portrait loads or renders correctly in StarCraft II.
"""
import argparse, json, math, os, struct, sys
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
MAX_REGN_BONE_LOOKUPS = 40
M3_V29_VERSION = 29
BONE_ANIMATED = 0x200
ANIMREF_VALID_FLAGS = 0x6
MAX_CLIP_OUTSIDE_FRACTION = 0.10
MAX_PORTRAIT_TEX_DIM = 1024
MAX_PORTRAIT_TEX_TOTAL_BYTES = 4 * 1024 * 1024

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


def _vec3_tuple(v):
    if v is None:
        return None
    if all(hasattr(v, c) for c in ('x', 'y', 'z')):
        return (float(v.x), float(v.y), float(v.z))
    return None


def _used_material_indices(sl, model):
    """Set of standard material indices referenced by at least one division batch."""
    mat_refs = _deref(sl, getattr(model, 'material_references', None))
    used = set()
    for dv in _deref(sl, getattr(model, 'divisions', None)):
        for b in _deref(sl, getattr(dv, 'batches', None)):
            mri = getattr(b, 'material_reference_index', -1)
            if 0 <= mri < len(mat_refs):
                mr = mat_refs[mri]
                if getattr(mr, 'type', -1) == 1:
                    used.add(int(getattr(mr, 'material_index', -1)))
    return used


def _layer_anim_headers(lay):
    """Yield (field_name, aid) for every AnimRef header directly on a LAYR struct."""
    attrs = getattr(lay, '__dict__', None)
    if not isinstance(attrs, dict):
        return
    for k, v in attrs.items():
        if k.startswith('_'):
            continue
        hdr = getattr(v, 'header', None)
        if hdr is not None and hasattr(hdr, 'id'):
            aid = getattr(hdr, 'id', None)
            if isinstance(aid, int):
                yield k, aid


def _model_version(model):
    desc = getattr(model, 'desc', None)
    ver = getattr(desc, 'version', None)
    return ver if isinstance(ver, int) else None


def _candidate_texture_dirs(model_path, textures_dir=None):
    dirs = []
    if textures_dir:
        dirs.append(os.path.abspath(textures_dir))
    if model_path:
        base = os.path.dirname(os.path.abspath(model_path))
        dirs.append(os.path.abspath(os.path.join(base, '..', 'Textures')))
        dirs.append(os.path.abspath(os.path.join(base, '..', '..', 'Textures')))
        cur = base
        while True:
            dirs.append(os.path.join(cur, 'Assets', 'Textures'))
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    seen = set()
    out = []
    for d in dirs:
        if d not in seen and os.path.isdir(d):
            seen.add(d)
            out.append(d)
    return out


def _find_texture_file(tex_ref, search_dirs, dir_indexes):
    norm = (tex_ref or '').replace('\\', '/').strip()
    if not norm:
        return None
    name = os.path.basename(norm)
    low = name.lower()
    for d in search_dirs:
        exact = os.path.join(d, name)
        if os.path.isfile(exact):
            return os.path.abspath(exact)
        idx = dir_indexes.get(d)
        if idx is None:
            try:
                idx = {fn.lower(): fn for fn in os.listdir(d)}
            except OSError:
                idx = {}
            dir_indexes[d] = idx
        hit = idx.get(low)
        if hit:
            fp = os.path.join(d, hit)
            if os.path.isfile(fp):
                return os.path.abspath(fp)
    return None


def _dds_dimensions(path):
    try:
        with open(path, 'rb') as f:
            hdr = f.read(20)
        if len(hdr) >= 20 and hdr[:4] == b'DDS ':
            h, w = struct.unpack_from('<II', hdr, 12)
            return int(w), int(h)
    except OSError:
        pass
    return None


def _camera_clip_stats(sl, model, T, io_m3=None):
    """Return (total_verts, outside_count, near, far) for CameraPortrait rest-pose vertices, or None."""
    cam_objs = _deref(sl, getattr(model, 'cameras', None))
    cam = None
    for c in cam_objs:
        if T(getattr(c, 'name', '')).strip() == 'CameraPortrait':
            cam = c
            break
    if cam is None:
        return None
    bi = getattr(cam, 'bone', None)
    if bi is None:
        return None
    bi = int(bi)
    bones = _deref(sl, getattr(model, 'bones', None))
    rests = _deref(sl, getattr(model, 'bone_rests', None))
    if not (0 <= bi < len(bones)):
        return None
    W = _bone_rest_world(sl, bones, rests, bi)
    if W is None:
        return None
    Wi = _mat_inv(W)
    if Wi is None:
        return None
    vref = getattr(model, 'vertices', None)
    if vref is None or not getattr(vref, 'entries', 0):
        return None
    vsec = None
    try:
        vsec = sl[vref]
    except Exception:
        return None
    raw_content = getattr(vsec, 'content', None)
    if raw_content is None:
        return None
    raw = bytes(bytearray(raw_content))
    if not raw:
        return None
    vflags = getattr(model, 'vertex_flags', None)
    if vflags is None:
        return None
    stride = None
    if io_m3 is not None:
        desc = io_m3.M3StructureDescription.get_vertex_description(vflags)
        stride = desc.size
    else:
        try:
            io_m3 = C.load_io_m3()
            desc = io_m3.M3StructureDescription.get_vertex_description(vflags)
            stride = desc.size
        except SystemExit:
            return None
        except Exception:
            return None
    if not stride or stride < 12:
        return None
    n = len(raw) // stride
    if n <= 0:
        return None
    nc = getattr(cam, 'near_clip', None)
    fc = getattr(cam, 'far_clip', None)
    if nc is None or fc is None:
        return None
    near = float(getattr(nc, 'default', 0.0))
    far = float(getattr(fc, 'default', 0.0))
    outside = 0
    w02, w12, w22, w32 = Wi[0][2], Wi[1][2], Wi[2][2], Wi[3][2]
    for i in range(n):
        x, y, z = struct.unpack_from('<3f', raw, i * stride)
        d = -(x * w02 + y * w12 + z * w22 + w32)
        if d <= 0.0 or d < near or d > far:
            outside += 1
    return (n, outside, near, far)


# GEN-PORTRAIT-08 headroom: empty space above the head in the tall portrait frame (about 152:232).
HEADROOM_ASPECT = 152.0 / 232.0
HEADROOM_GRID = (152, 232)
HEADROOM_OK = 0.05          # <= 5 % empty headroom is the target
HEADROOM_WARN = 0.08        # > 8 % empty headroom -> WARN
HEADROOM_CORNER_WARN = 0.25  # empty square anchored at a top corner, side >= 25 % of frame height -> WARN
HEADROOM_MAX_TRI_AREA = 0.5  # a single projected subject triangle larger than half the frame -> implausible
HEADROOM_MAX_FILL = 0.98     # subject covering >= 98 % of the frame -> implausible


def _bone_chain_world(bones, i):
    """World rest matrix of bone i from the rest transform chain (row-vector convention)."""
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


def _fill_triangle(mask, W, H, pts):
    """Mark pixels whose centre lies inside triangle pts (pixel coordinates) in mask (list of bytearrays)."""
    (x0, y0), (x1, y1), (x2, y2) = pts
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if abs(area) < 1e-12:
        return
    ymin = max(0, int(math.floor(min(y0, y1, y2) - 0.5)) )
    ymax = min(H - 1, int(math.ceil(max(y0, y1, y2) - 0.5)))
    xmin = max(0, int(math.floor(min(x0, x1, x2) - 0.5)))
    xmax = min(W - 1, int(math.ceil(max(x0, x1, x2) - 0.5)))
    if ymin > ymax or xmin > xmax:
        return
    sgn = 1.0 if area > 0 else -1.0
    for y in range(ymin, ymax + 1):
        py = y + 0.5
        row = mask[y]
        for x in range(xmin, xmax + 1):
            if row[x]:
                continue
            px = x + 0.5
            e0 = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) * sgn
            e1 = ((x2 - x1) * (py - y1) - (px - x1) * (y2 - y1)) * sgn
            e2 = ((x0 - x2) * (py - y2) - (px - x2) * (y0 - y2)) * sgn
            if e0 >= -1e-9 and e1 >= -1e-9 and e2 >= -1e-9:
                row[x] = 1


def measure_portrait_headroom(sl, model, T, io_m3=None):
    """Project the rest-pose subject through CameraPortrait into the tall 152:232 frame.

    Returns a dict with keys: status ('ok', 'implausible', 'unavailable'), reason, headroom,
    corner_tl, corner_tr, fill, max_tri_area. Headroom is the fraction of the frame height between the
    top edge and the topmost covered subject pixel. Corners are the side (fraction of frame height) of
    the largest empty square anchored at the top-left / top-right corner.
    """
    res = {'status': 'unavailable', 'reason': ''}
    cam = None
    for c in _deref(sl, getattr(model, 'cameras', None)):
        if T(getattr(c, 'name', '')).strip() == 'CameraPortrait':
            cam = c
            break
    if cam is None:
        res['reason'] = 'no CameraPortrait camera'
        return res
    bones = _deref(sl, getattr(model, 'bones', None))
    rests = _deref(sl, getattr(model, 'bone_rests', None))
    bi = int(getattr(cam, 'bone', -1))
    if not (0 <= bi < len(bones)):
        res['reason'] = 'CameraPortrait bone missing'
        return res
    Wc = _bone_chain_world(bones, bi)
    Wi = _mat_inv(Wc) if Wc is not None else None
    if Wi is None:
        res['reason'] = 'CameraPortrait transform not invertible'
        return res
    try:
        fov = float(cam.field_of_view.default)
    except Exception:
        res['reason'] = 'CameraPortrait FOV missing'
        return res
    if not (0.0 < fov < math.pi):
        res['reason'] = f'CameraPortrait FOV {fov:g} out of range'
        return res
    vfov = int(getattr(cam, 'use_vertical_fov', 1) or 0)
    if vfov:
        th = math.tan(fov / 2.0)
        tw = th * HEADROOM_ASPECT
    else:
        tw = math.tan(fov / 2.0)
        th = tw / HEADROOM_ASPECT

    vref = getattr(model, 'vertices', None)
    if vref is None or not getattr(vref, 'entries', 0):
        res['reason'] = 'no vertex data'
        return res
    try:
        raw = bytes(bytearray(sl[vref].content))
    except Exception:
        res['reason'] = 'vertex data unreadable'
        return res
    vflags = int(getattr(model, 'vertex_flags', 0) or 0)
    try:
        if io_m3 is None:
            io_m3 = C.load_io_m3()
        stride = io_m3.M3StructureDescription.get_vertex_description(vflags).size
    except SystemExit:
        res['reason'] = 'm3studio not available for vertex layout'
        return res
    except Exception:
        res['reason'] = 'vertex layout unknown'
        return res
    if not stride or stride < 20 or not (vflags & 0x1):
        # need position + 4 weights + 4 lookups at offsets 12 and 16
        res['reason'] = 'vertex format without bone weights'
        return res
    divs = _deref(sl, getattr(model, 'divisions', None))
    if not divs:
        res['reason'] = 'no divisions'
        return res
    dv = divs[0]
    regs = _deref(sl, dv.regions)
    faces = list(_deref(sl, dv.faces))
    lut = [int(x) for x in _deref(sl, getattr(model, 'bone_lookup', None))]
    refs = _deref(sl, getattr(model, 'material_references', None))
    std = _deref(sl, getattr(model, 'materials_standard', None))

    # subject regions: standard-material batches that are not background
    subject = set()
    for b in _deref(sl, dv.batches):
        mri = int(getattr(b, 'material_reference_index', -1))
        if not (0 <= mri < len(refs)):
            continue
        mr = refs[mri]
        if int(getattr(mr, 'type', -1)) != 1:
            continue
        mi = int(getattr(mr, 'material_index', -1))
        if not (0 <= mi < len(std)):
            continue
        nm = T(getattr(std[mi], 'name', '')).lower()
        flags = int(getattr(std[mi], 'flags', 0) or 0)
        if (flags & MAT_BACKGROUND_OBJECT) or 'bg' in nm or 'background' in nm or 'backdrop' in nm:
            continue
        subject.add(int(b.region_index))
    if not subject:
        res['reason'] = 'no subject regions (only background or non-standard materials)'
        return res

    rest_world = {}

    def bone_world(i):
        if i not in rest_world:
            rest_world[i] = _bone_chain_world(bones, i)
        return rest_world[i]

    GW, GH = HEADROOM_GRID
    mask = [bytearray(GW) for _ in range(GH)]
    tris = []
    n_behind = 0
    for ri in sorted(subject):
        if not (0 <= ri < len(regs)):
            continue
        r = regs[ri]
        fv = int(r.first_vertex_index)
        nv = int(r.vertex_count)
        fbl = int(getattr(r, 'first_bone_lookup_index', 0))
        nbl = int(getattr(r, 'bone_lookup_count', 0))
        cache = {}

        def project(i):
            if i in cache:
                return cache[i]
            off = i * stride
            if off + 20 > len(raw):
                cache[i] = None
                return None
            x, y, z = struct.unpack_from('<3f', raw, off)
            w = raw[off + 12:off + 16]
            lk = raw[off + 16:off + 20]
            acc = [0.0, 0.0, 0.0]
            tws = 0.0
            for k in range(4):
                if w[k] == 0:
                    continue
                li = fbl + lk[k]
                if lk[k] >= nbl or li >= len(lut):
                    continue
                bj = lut[li]
                if not (0 <= bj < len(bones)):
                    continue
                B = bone_world(bj)
                if B is None:
                    continue
                v = [x, y, z, 1.0]
                if 0 <= bj < len(rests):
                    I = _mat4(getattr(rests[bj], 'matrix', None))
                else:
                    I = None
                if I is not None:
                    v = [sum(v[q] * I[q][c] for q in range(4)) for c in range(3)] + [1.0]
                o = [sum(v[q] * B[q][c] for q in range(4)) for c in range(3)]
                for c in range(3):
                    acc[c] += w[k] * o[c]
                tws += w[k]
            X = ([a / tws for a in acc] if tws else [x, y, z]) + [1.0]
            cx, cy, cz = (sum(X[k] * Wi[k][c] for k in range(4)) for c in range(3))
            d = -cz
            if d <= 1e-4:
                cache[i] = None
                return None
            cache[i] = (0.5 + 0.5 * (cx / d) / tw, 0.5 - 0.5 * (cy / d) / th)
            return cache[i]

        ff = int(r.first_face_index)
        fc = int(r.face_count)
        for f in range(ff, min(ff + fc, len(faces)) - 2, 3):
            t = [project(fv + int(faces[f + k])) for k in range(3)]
            if any(q is None for q in t):
                n_behind += 1
                continue
            tris.append(t)
    if not tris:
        res['reason'] = 'no subject triangles in front of CameraPortrait'
        return res
    max_area = 0.0
    for t in tris:
        (x0, y0), (x1, y1), (x2, y2) = t
        max_area = max(max_area, abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) / 2.0)
        _fill_triangle(mask, GW, GH, [(q[0] * GW, q[1] * GH) for q in t])
    covered = sum(sum(row) for row in mask)
    fill = covered / float(GW * GH)
    top_row = next((y for y in range(GH) if any(mask[y])), GH)
    headroom = top_row / float(GH)

    def empty_corner(right):
        best = 0
        for s in range(1, GW // 2 + 1):
            xs = range(GW - s, GW) if right else range(0, s)
            if all(mask[y][x] == 0 for y in range(s) for x in xs):
                best = s
            else:
                break
        return best / float(GH)

    res.update({'headroom': headroom, 'corner_tl': empty_corner(False), 'corner_tr': empty_corner(True),
                'fill': fill, 'max_tri_area': max_area, 'triangles': len(tris)})
    if max_area > HEADROOM_MAX_TRI_AREA:
        res['status'] = 'implausible'
        res['reason'] = (f'a projected subject triangle covers {max_area:.2f} of the frame area '
                         f'(limit {HEADROOM_MAX_TRI_AREA:g}); the rest-pose projection does not match a portrait view')
    elif fill >= HEADROOM_MAX_FILL:
        res['status'] = 'implausible'
        res['reason'] = f'the projected subject covers {fill * 100:.0f}% of the frame'
    elif covered == 0:
        res['status'] = 'implausible'
        res['reason'] = 'the projected subject lies completely outside the frame'
    else:
        res['status'] = 'ok'
    return res


def _headroom_rows(sl, model, T, io_m3=None):
    m = measure_portrait_headroom(sl, model, T, io_m3=io_m3)
    render_hint = ('measure on a render of the CameraPortrait view at the tall aspect (about 152:232) '
                   'side by side with a stock portrait render at the same aspect')
    if m['status'] == 'unavailable':
        if m['reason'] == 'no CameraPortrait camera':
            return []  # already a FAIL above
        return [('INFO', 'GEN-PORTRAIT-08', f"headroom not measured ({m['reason']}); {render_hint}")]
    nums = (f"headroom {m['headroom'] * 100:.1f}%, empty top-left corner {m['corner_tl'] * 100:.1f}%, "
            f"empty top-right corner {m['corner_tr'] * 100:.1f}% of frame height")
    if m['status'] == 'implausible':
        return [('INFO', 'GEN-PORTRAIT-08',
                 f"headroom measurement not reliable ({m['reason']}; rest-pose projection gives {nums}); {render_hint}")]
    issues = []
    if m['headroom'] > HEADROOM_WARN:
        issues.append(f"empty headroom {m['headroom'] * 100:.1f}% above the head (WARN above {HEADROOM_WARN * 100:.0f}%, target <= {HEADROOM_OK * 100:.0f}%)")
    for key, label in (('corner_tl', 'top-left'), ('corner_tr', 'top-right')):
        if m[key] >= HEADROOM_CORNER_WARN:
            issues.append(f"large empty {label} corner (empty square side {m[key] * 100:.1f}% of frame height, WARN from {HEADROOM_CORNER_WARN * 100:.0f}%)")
    if issues:
        return [('WARN', 'GEN-PORTRAIT-08',
                 'portrait framing leaves empty space: ' + '; '.join(issues) +
                 f' ({nums}). Zoom in or move the camera so the head reaches the top edge like stock portraits '
                 f'(stock Hydralisk portrait: headroom about 0%), without cutting the head off; then {render_hint}')]
    note = ''
    if m['headroom'] > HEADROOM_OK:
        note = f' (above the {HEADROOM_OK * 100:.0f}% target, below the {HEADROOM_WARN * 100:.0f}% WARN threshold)'
    return [('PASS', 'GEN-PORTRAIT-08',
             f'headroom from rest-pose projection: {nums}{note}; static estimate only, confirm on a render at the tall aspect against a stock portrait render')]



# New portrait look rules (GEN-PORTRAIT-21..27).
MAT_UNSHADED = 0x10
BLEND_ADDITIVE = 2
ALPHA_CHANNEL = 2  # LAYR.color_channels: alpha of the referenced bitmap
IDLE_MIN_MS = 3000
IDLE_MAX_MS = 6000


def _layer0(sl, mm, field):
    lst = _deref(sl, getattr(mm, field, None))
    return lst[0] if lst else None


def _color_rgb(lay):
    try:
        c = lay.color_value.default
        return (int(c.r), int(c.g), int(c.b))
    except Exception:
        return None


def _look_rule_rows(sl, model, T):
    rows = []
    mats = _deref(sl, getattr(model, 'materials_standard', None))
    used = _used_material_indices(sl, model)

    # GEN-PORTRAIT-22: wet organic skin envi reflection + envi mask with Fresnel.
    env_warn = 0
    env_checked = 0
    for mi, mm in enumerate(mats):
        if used and mi not in used:
            continue
        mname = T(getattr(mm, 'name', ''))
        if _is_bg_material(mname, int(getattr(mm, 'flags', 0))) or 'eye' in mname.lower():
            continue
        if int(getattr(mm, 'blend_mode', 0)) != 0:
            continue
        if not _is_filled_layer(sl, _layer0(sl, mm, 'layer_diff')):
            continue
        env_checked += 1
        envi = _layer0(sl, mm, 'layer_envi')
        mask = _layer0(sl, mm, 'layer_envi_mask')
        if not _is_filled_layer(sl, envi):
            env_warn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-22',
                         f'material {mname!r} has no envi reflection layer (layer_envi); wet organic skin uses an '
                         'envi reflection plus an envi mask with Fresnel (stock Hydralisk portrait)'))
            continue
        if not _is_filled_layer(sl, mask):
            env_warn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-22',
                         f'material {mname!r} has an envi reflection but no envi mask (layer_envi_mask); stock uses '
                         'the diffuse alpha as envi mask with Fresnel (exp ~2.0, min 0.1, max offset 0.9)'))
            continue
        ftype = int(getattr(mask, 'fresnel_type', 0) or 0) or int(getattr(envi, 'fresnel_type', 0) or 0)
        if ftype == 0:
            env_warn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-22',
                         f'material {mname!r} envi mask has fresnel_type 0 (no Fresnel); stock Hydralisk portrait '
                         'envi mask uses Fresnel exp ~2.0, min 0.1, max offset 0.9'))
        mch = int(getattr(mask, 'color_channels', 0) or 0)
        if mch != ALPHA_CHANNEL:
            rows.append(('INFO', 'GEN-PORTRAIT-22',
                         f'material {mname!r} envi mask uses color_channels {mch}, not the alpha channel (2) of its '
                         'bitmap; stock takes the envi mask from the diffuse alpha'))
    if env_checked and env_warn == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-22', f'{env_checked} opaque textured material(s) have envi reflection and envi mask with Fresnel'))

    # GEN-PORTRAIT-23: material flag bits (documentation rule); INFO lists unshaded non-background materials.
    unshaded = []
    for mi, mm in enumerate(mats):
        if used and mi not in used:
            continue
        mname = T(getattr(mm, 'name', ''))
        fl = int(getattr(mm, 'flags', 0))
        if not _is_bg_material(mname, fl) and (fl & MAT_UNSHADED):
            unshaded.append(mname)
    if unshaded:
        rows.append(('INFO', 'GEN-PORTRAIT-23',
                     'unshaded (material flags 0x10) non-background material(s): ' + ', '.join(repr(n) for n in unshaded) +
                     '; flag bits: 0x4 unfogged, 0x8 two_sided, 0x10 unshaded; check that unshaded is intended'))

    # GEN-PORTRAIT-24: eyes as additive emissive layer.
    eye_seen = 0
    eye_warn = 0
    for mi, mm in enumerate(mats):
        if used and mi not in used:
            continue
        mname = T(getattr(mm, 'name', ''))
        if 'eye' not in mname.lower():
            continue
        eye_seen += 1
        blend = int(getattr(mm, 'blend_mode', 0))
        emis = _layer0(sl, mm, 'layer_emis1')
        emis_on = False
        if emis is not None:
            col = _color_rgb(emis)
            emis_on = _is_filled_layer(sl, emis) or (col is not None and max(col) > 0)
        if blend != BLEND_ADDITIVE and not (blend == 0 and emis is not None and _is_filled_layer(sl, emis)):
            eye_warn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-24',
                         f'eye material {mname!r}: blend_mode {blend}, emissive layer '
                         f'{"present" if emis_on else "missing or black"}; glowing eyes use an additive (blend_mode 2) '
                         'emissive layer, not an opaque dark bitmap; this applies only to designs that have eyes, '
                         'never add eyes the reference lacks'))
    if eye_seen and eye_warn == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-24', f'{eye_seen} eye material(s) use additive blending with an emissive layer'))

    # GEN-PORTRAIT-26: baked internal lights.
    lights = _deref(sl, getattr(model, 'lights', None))
    if lights:
        rows.append(('WARN', 'GEN-PORTRAIT-26',
                     f'portrait defines {len(lights)} internal LITE light(s); baked lights can flatten the portrait '
                     'into one hue; stock portraits use 0 internal lights and a varied palette'))
    else:
        rows.append(('PASS', 'GEN-PORTRAIT-26', '0 internal LITE lights'))

    # GEN-PORTRAIT-27: idle loop length 3-6 s.
    idle_warn = 0
    idle_seen = 0
    for s in _deref(sl, getattr(model, 'sequences', None)):
        sname = T(getattr(s, 'name', '')).strip()
        if not sname.lower().startswith('stand'):
            continue
        idle_seen += 1
        dur = int(getattr(s, 'anim_ms_end', 0)) - int(getattr(s, 'anim_ms_start', 0))
        if dur > IDLE_MAX_MS:
            rows.append(('INFO', 'GEN-PORTRAIT-27',
                         f'idle sequence {sname!r} lasts {dur / 1000:.2f} s (longer than 6 s); check that the motion stays clearly visible'))
        elif dur < IDLE_MIN_MS:
            idle_warn += 1
            rows.append(('WARN', 'GEN-PORTRAIT-27',
                         f'idle sequence {sname!r} lasts {dur / 1000:.2f} s; idle loops should last 3-6 s with clearly '
                         'visible motion (not about 2 s with only 2-4 degrees of motion)'))
    if idle_seen and idle_warn == 0:
        rows.append(('PASS', 'GEN-PORTRAIT-27', f'{idle_seen} idle (Stand) sequence(s) last 3-6 s; visible motion is a visual review'))
    return rows


def check_portrait(sl, model, file_size=None, unit_mode=False, max_bones=120, max_verts=8000, max_bytes=1_500_000, model_path=None, textures_dir=None, io_m3=None):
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
                         'frame like stock portraits: zoom in on the face so the head fills most of the tall frame, face readable in a slight half-profile, whole head silhouette inside the frame and centred'))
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
        rows.extend(_headroom_rows(sl, model, T, io_m3=io_m3))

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


    # GEN-PORTRAIT-15..20: Portrait-mode crash and rendering guards.
    if not unit_mode:
        model_ver = _model_version(model)

        # GEN-PORTRAIT-15: SEQS bounding sphere must be non-zero.
        bad_bounds = []
        for s in seqs:
            bs = getattr(s, 'bounding_sphere', None)
            if bs is None:
                continue
            rad = float(getattr(bs, 'radius', 0.0))
            mn = _vec3_tuple(getattr(bs, 'min', None))
            mx = _vec3_tuple(getattr(bs, 'max', None))
            if rad <= 0.0 or (mn is not None and mx is not None and mn == mx):
                sname = T(getattr(s, 'name', ''))
                bad_bounds.append(f'{sname!r} (radius={rad:g}, min==max={mn == mx})')
        if bad_bounds:
            sample = '; '.join(bad_bounds[:5])
            more = f' (+{len(bad_bounds) - 5} more)' if len(bad_bounds) > 5 else ''
            rows.append(('FAIL', 'GEN-PORTRAIT-15',
                         f'{len(bad_bounds)} sequence(s) have zero/degenerate SEQS bounding sphere: {sample}{more}'))
        else:
            rows.append(('PASS', 'GEN-PORTRAIT-15', f'{len(seqs)} sequence(s) checked: bounding spheres non-zero'))

        # GEN-PORTRAIT-16: REGN bone_lookup_count > 40 ("split the region").
        regn_warn = 0
        for di, dv in enumerate(_deref(sl, getattr(model, 'divisions', None))):
            for ri, r in enumerate(_deref(sl, getattr(dv, 'regions', None))):
                blc = int(getattr(r, 'bone_lookup_count', 0))
                if blc > MAX_REGN_BONE_LOOKUPS:
                    regn_warn += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-16',
                                 f'division {di} region {ri} has bone_lookup_count={blc} '
                                 f'(threshold {MAX_REGN_BONE_LOOKUPS}); split the region'))
        if regn_warn == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-16',
                         f'all regions have bone_lookup_count <= {MAX_REGN_BONE_LOOKUPS}'))

        # GEN-PORTRAIT-17: Textured layer_emis1 AnimRef id validity and v29 crash pattern.
        e17_fail = 0
        e17_warn = 0
        for mm in mats:
            mname = T(getattr(mm, 'name', ''))
            for lay in _deref(sl, getattr(mm, 'layer_emis1', None)):
                if not _is_filled_layer(sl, lay):
                    continue
                zero_fields = []
                dup_fields = []
                for fname, aid in _layer_anim_headers(lay):
                    if aid == 0:
                        zero_fields.append(fname)
                    elif len(id_locs.get(aid, ())) > 1:
                        dup_fields.append(f'{fname}=0x{aid:x}')
                if zero_fields or dup_fields:
                    e17_fail += 1
                    parts = []
                    if zero_fields:
                        parts.append(f'{len(zero_fields)} AnimRef id(s) at 0 ({", ".join(zero_fields[:4])})')
                    if dup_fields:
                        parts.append(f'{len(dup_fields)} duplicate AnimRef id(s) ({", ".join(dup_fields[:4])})')
                    rows.append(('FAIL', 'GEN-PORTRAIT-17',
                                 f'material {mname!r} textured layer_emis1 has invalid AnimRef id(s): '
                                 + '; '.join(parts)))
                if model_ver is not None and model_ver >= M3_V29_VERSION:
                    e17_warn += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-17',
                                 f'material {mname!r} uses a textured layer_emis1 on m3 version {model_ver}; '
                                 'this is a known portrait crash pattern — consider a diffuse/unlit layer instead'))
        if e17_fail == 0 and e17_warn == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-17', 'no invalid textured layer_emis1 AnimRef ids or v29 crash pattern'))

        # GEN-PORTRAIT-18: Empty diffuse bitmap entries=0 in used materials, and v29 uv_triplanar_scale (0,0,0).
        used_mats = _used_material_indices(sl, model)
        e18_warn = 0
        for mi, mm in enumerate(mats):
            mname = T(getattr(mm, 'name', ''))
            if mi in used_mats:
                for diff_lay in _deref(sl, getattr(mm, 'layer_diff', None)):
                    bmp_ref = getattr(diff_lay, 'color_bitmap', None)
                    if bmp_ref is not None and int(getattr(bmp_ref, 'entries', 0)) == 0:
                        e18_warn += 1
                        rows.append(('WARN', 'GEN-PORTRAIT-18',
                                     f'used material {mname!r} layer_diff has color_bitmap.entries=0 '
                                     '(stock stores an empty diffuse bitmap as an empty-string ref with entries=1)'))
            if model_ver is not None and model_ver >= M3_V29_VERSION:
                for lf in MAT_LAYER_FIELDS:
                    for lay in _deref(sl, getattr(mm, lf, None)):
                        if not _is_filled_layer(sl, lay):
                            continue
                        tri = getattr(lay, 'uv_triplanar_scale', None)
                        if tri is None:
                            continue
                        tv = getattr(tri, 'default', tri)
                        tup = _vec3_tuple(tv)
                        if tup == (0.0, 0.0, 0.0):
                            e18_warn += 1
                            rows.append(('WARN', 'GEN-PORTRAIT-18',
                                         f'material {mname!r} textured {lf} has uv_triplanar_scale=(0,0,0) '
                                         f'on m3 version {model_ver} (expected (1,1,1))'))
        if e18_warn == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-18',
                         'no entries=0 diffuse bitmaps in used materials or zero v29 uv_triplanar_scale'))

        # GEN-PORTRAIT-19: Camera bone animated bit 0x200 or valid loc/rot/scale AnimRef without STC track.
        cam_objs_19 = _deref(sl, getattr(model, 'cameras', None))
        bones_19 = _deref(sl, getattr(model, 'bones', None))
        cam_track_warn = 0
        seen_cam_bones = set()
        for c in cam_objs_19:
            bi = getattr(c, 'bone', None)
            if bi is None:
                continue
            bi = int(bi)
            if bi in seen_cam_bones or not (0 <= bi < len(bones_19)):
                continue
            seen_cam_bones.add(bi)
            b = bones_19[bi]
            bname = T(getattr(b, 'name', ''))
            cname = T(getattr(c, 'name', '')).strip()
            bflags = int(getattr(b, 'flags', 0))
            is_anim = bool(bflags & BONE_ANIMATED)
            missing = []
            for attr in ('location', 'rotation', 'scale'):
                tr = getattr(b, attr, None)
                hdr = getattr(tr, 'header', None)
                if hdr is None:
                    continue
                hflags = int(getattr(hdr, 'flags', 0))
                hid = int(getattr(hdr, 'id', 0))
                valid_ref = bool(hflags & ANIMREF_VALID_FLAGS)
                if (is_anim or valid_ref) and hid not in active_ids:
                    missing.append(f'{attr} (flags=0x{hflags:x}, id={hid})')
            if missing:
                cam_track_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-19',
                             f'camera {cname!r} bone {bname!r} (flags=0x{bflags:x}) has no matching STC track for: '
                             + ', '.join(missing)))
        if cam_track_warn == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-19',
                         'no camera bone has animated flag or valid loc/rot/scale refs without STC track'))

        # GEN-PORTRAIT-20: Rest-pose vertex clipping (>10% outside CameraPortrait [near, far]) & texture budget.
        e20_warn = 0
        clip_stats = _camera_clip_stats(sl, model, T, io_m3=io_m3)
        if clip_stats is not None:
            ntot, nout, near, far = clip_stats
            frac = nout / ntot if ntot else 0.0
            if frac > MAX_CLIP_OUTSIDE_FRACTION:
                e20_warn += 1
                rows.append(('WARN', 'GEN-PORTRAIT-20',
                             f'{nout}/{ntot} ({frac * 100:.1f}%) rest-pose vertices lie outside CameraPortrait '
                             f'[near={near:g}, far={far:g}] or behind camera (threshold {MAX_CLIP_OUTSIDE_FRACTION * 100:.0f}%)'))

        tex_dirs = _candidate_texture_dirs(model_path, textures_dir=textures_dir)
        if tex_dirs:
            tex_refs = []
            seen_refs_low = set()
            for mm in mats:
                for lf in MAT_LAYER_FIELDS:
                    for lay in _deref(sl, getattr(mm, lf, None)):
                        bmp = T(getattr(lay, 'color_bitmap', None)) if hasattr(lay, 'color_bitmap') else ''
                        key = os.path.basename(bmp.replace('\\', '/')).lower()
                        if bmp and key and key not in seen_refs_low:
                            seen_refs_low.add(key)
                            tex_refs.append(bmp)
            dir_indexes = {}
            found_paths = {}
            for ref in tex_refs:
                fp = _find_texture_file(ref, tex_dirs, dir_indexes)
                if fp and fp not in found_paths:
                    found_paths[fp] = os.path.basename(ref.replace('\\', '/'))
            if found_paths:
                total_tex_bytes = 0
                for fp, label in sorted(found_paths.items(), key=lambda kv: kv[1].lower()):
                    try:
                        total_tex_bytes += os.path.getsize(fp)
                    except OSError:
                        continue
                    dims = _dds_dimensions(fp)
                    if dims is not None:
                        tw, th = dims
                        if tw > MAX_PORTRAIT_TEX_DIM or th > MAX_PORTRAIT_TEX_DIM:
                            e20_warn += 1
                            rows.append(('WARN', 'GEN-PORTRAIT-20',
                                         f'portrait texture {label!r} is {tw}x{th} (threshold {MAX_PORTRAIT_TEX_DIM}x{MAX_PORTRAIT_TEX_DIM})'))
                if total_tex_bytes > MAX_PORTRAIT_TEX_TOTAL_BYTES:
                    e20_warn += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-20',
                                 f'resolved portrait textures total {total_tex_bytes / (1024 * 1024):.2f} MB '
                                 f'({len(found_paths)} file(s); threshold {MAX_PORTRAIT_TEX_TOTAL_BYTES // (1024 * 1024)} MB)'))
        if e20_warn == 0:
            rows.append(('PASS', 'GEN-PORTRAIT-20', 'CameraPortrait clipping and resolved portrait textures within limits'))

    if not unit_mode:
        rows.extend(_look_rule_rows(sl, model, T))

    return rows



# ------------------------------------------------------------------ GEN-PORTRAIT-30: talk sequence length vs voice sound length
TALK_END_MARGIN_S = 0.1


def _ogg_duration(data):
    """Duration in seconds of an Ogg Vorbis or Ogg Opus stream from its last page granule position, or None."""
    import struct
    i = data.find(b'\x01vorbis')
    if 0 <= i < 65536:
        rate = struct.unpack('<I', data[i + 12:i + 16])[0]
        pre_skip = 0
    else:
        i = data.find(b'OpusHead')
        if not (0 <= i < 65536):
            return None
        rate = 48000
        pre_skip = struct.unpack('<H', data[i + 10:i + 12])[0]
    j = data.rfind(b'OggS')
    if j < 0 or not rate:
        return None
    granule = struct.unpack('<q', data[j + 6:j + 14])[0]
    if granule < 0:
        return None
    return max(0, granule - pre_skip) / float(rate)


def audio_duration_seconds(data):
    """Duration in seconds of WAV (PCM), Ogg Vorbis or Ogg Opus bytes; None when it cannot be read."""
    import io, wave
    if not data:
        return None
    if data[:4] == b'RIFF':
        try:
            with wave.open(io.BytesIO(data)) as w:
                rate = w.getframerate()
                return w.getnframes() / float(rate) if rate else None
        except Exception:
            return None
    if data[:4] == b'OggS':
        return _ogg_duration(data)
    return None


def _norm_asset(p):
    return p.replace('\\', '/').replace('//', '/').strip('/').lower()


class _SoundSource:
    """SoundData.xml plus the audio files of a map/mod: an .SC2Map archive, an unpacked folder, or a SoundData.xml file."""

    def __init__(self, path, sounds_dir=None):
        self.path = path
        self.files = None      # archive/folder contents: normalized name -> bytes
        self.roots = []        # folders to search for audio files
        self.xmls = []         # SoundData xml bytes
        if os.path.isdir(path):
            for dp, _dn, fns in os.walk(path):
                for fn in fns:
                    if fn.lower().endswith('sounddata.xml'):
                        self.xmls.append(open(os.path.join(dp, fn), 'rb').read())
            self.roots.append(path)
        elif path.lower().endswith('.xml'):
            self.xmls.append(open(path, 'rb').read())
            d = os.path.dirname(os.path.abspath(path))
            for _ in range(4):
                self.roots.append(d)
                d = os.path.dirname(d)
        else:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
            from sc2forge import reader
            files = reader.read_archive(path)
            self.files = {_norm_asset(n): d for n, d in files.items()}
            self.xmls = [d for n, d in self.files.items() if n.endswith('sounddata.xml') and d]
        if sounds_dir:
            self.roots.insert(0, sounds_dir)
        if not self.xmls:
            raise ValueError('no SoundData.xml found in %s' % path)

    def audio(self, ref):
        key = _norm_asset(ref)
        if self.files is not None:
            if key in self.files:
                return self.files[key]
            base = key.rsplit('/', 1)[-1]
            hits = [d for n, d in self.files.items() if n.rsplit('/', 1)[-1] == base]
            return hits[0] if len(hits) == 1 else None
        for root in self.roots:
            cand = os.path.join(root, *key.split('/'))
            if os.path.isfile(cand):
                return open(cand, 'rb').read()
            # case-insensitive fallback
            cur = root
            ok = True
            for part in key.split('/'):
                try:
                    names = {n.lower(): n for n in os.listdir(cur)}
                except OSError:
                    ok = False
                    break
                if part not in names:
                    ok = False
                    break
                cur = os.path.join(cur, names[part])
            if ok and os.path.isfile(cur):
                return open(cur, 'rb').read()
        if self.roots:
            base = key.rsplit('/', 1)[-1]
            hits = []
            for root in self.roots[:1] if len(self.roots) == 1 else self.roots[-1:]:
                for dp, _dn, fns in os.walk(root):
                    hits += [os.path.join(dp, fn) for fn in fns if fn.lower() == base]
            if len(hits) == 1:
                return open(hits[0], 'rb').read()
        return None


def _sound_assets(xml_bytes):
    """[(sound id, asset file, [animation names from FacialAnim/PortraitAnim])] for assets that name an animation."""
    import xml.etree.ElementTree as ET
    out = []
    root = ET.fromstring(xml_bytes.lstrip(b'\xef\xbb\xbf'))
    for snd in root.iter('CSound'):
        sid = snd.get('id') or '?'
        for asset in snd.findall('AssetArray'):
            f = asset.get('File')
            anims = [asset.get('FacialAnim'), asset.get('PortraitAnim')]
            for child in asset:
                if child.tag == 'File' and not f:
                    f = child.get('value')
                if child.tag in ('FacialAnim', 'PortraitAnim'):
                    anims.append(child.get('value'))
            names = []
            for a in anims:
                if a and a.strip() and a.strip() not in names:
                    names.append(a.strip())
            if f and names:
                out.append((sid, f, names))
    return out


def talk_length_rows(sl, model, T, source):
    """GEN-PORTRAIT-30: WARN when a sound asset's FacialAnim/PortraitAnim names a sequence of this model that is
    longer than the asset's sound length minus 0.1 s. Returns rows (status, rule, message)."""
    seqs = {}
    for s in _deref(sl, getattr(model, 'sequences', None)):
        name = T(getattr(s, 'name', '')).strip()
        seqs[name] = (int(getattr(s, 'anim_ms_end', 0)) - int(getattr(s, 'anim_ms_start', 0))) / 1000.0
    rows = []
    checked = 0
    warned = 0
    missing = []
    unreadable = []
    unmatched = set()
    seen = set()
    for xml in source.xmls:
        for sid, f, names in _sound_assets(xml):
            for anim in names:
                if anim not in seqs:
                    unmatched.add(anim)
                    continue
                key = (sid, _norm_asset(f), anim)
                if key in seen:
                    continue
                seen.add(key)
                data = source.audio(f)
                dur = audio_duration_seconds(data) if data is not None else None
                if data is None:
                    missing.append(os.path.basename(f.replace('\\', '/')))
                    continue
                if dur is None:
                    unreadable.append(os.path.basename(f.replace('\\', '/')))
                    continue
                checked += 1
                seq_len = seqs[anim]
                limit = dur - TALK_END_MARGIN_S
                if seq_len > limit + 1e-6:
                    warned += 1
                    rows.append(('WARN', 'GEN-PORTRAIT-30',
                                 'sound %s: sequence %r is %.3f s, longer than its sound %.3f s minus %.1f s (limit %.3f s); '
                                 'the engine cuts the talk animation when the sound ends, so fit the sequence to this line'
                                 % (sid, anim, seq_len, dur, TALK_END_MARGIN_S, max(limit, 0.0))))
    if checked and not warned:
        rows.append(('PASS', 'GEN-PORTRAIT-30',
                     '%d sound asset/sequence pair(s) checked: every named talk sequence ends at least %.1f s before its sound'
                     % (checked, TALK_END_MARGIN_S)))
    elif not checked and not warned and not missing and not unreadable:
        rows.append(('INFO', 'GEN-PORTRAIT-30', 'no sound asset names a sequence of this model via FacialAnim/PortraitAnim'))
    if missing:
        rows.append(('INFO', 'GEN-PORTRAIT-30',
                     '%d sound asset(s): sound file not found, length unknown: %s'
                     % (len(missing), ', '.join(sorted(set(missing))[:8]))))
    if unreadable:
        rows.append(('INFO', 'GEN-PORTRAIT-30',
                     '%d sound asset(s) skipped because the audio length could not be read (WAV, Ogg Vorbis and Ogg Opus are read): %s'
                     % (len(unreadable), ', '.join(sorted(set(unreadable))[:8]))))
    if unmatched:
        rows.append(('INFO', 'GEN-PORTRAIT-30',
                     'animation name(s) in FacialAnim/PortraitAnim that are not sequences of this model (not checked): %s'
                     % ', '.join(sorted(unmatched)[:12])))
    return rows

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('models', nargs='+', help='.m3 file(s)')
    ap.add_argument('--unit', action='store_true', help='unit-model mode (checks Stand looping, emissive uv_source_related, aliasing/zeroed layers, track fend, burrow visibility and mode-switch symmetry)')
    ap.add_argument('--json', action='store_true', help='print JSON instead of text')
    ap.add_argument('--max-bones', type=int, default=120)
    ap.add_argument('--max-verts', type=int, default=8000)
    ap.add_argument('--max-bytes', type=int, default=1_500_000)
    ap.add_argument('--textures-dir', default=None, help='optional extra directory to resolve portrait .dds textures')
    ap.add_argument('--sound-data', default=None,
                    help='GEN-PORTRAIT-30: SoundData.xml, unpacked map/mod folder, or .SC2Map/.SC2Mod archive; WARNs when a '
                         'sound asset names (FacialAnim/PortraitAnim) a sequence of the model that is longer than the sound minus 0.1 s')
    ap.add_argument('--sounds-dir', default=None,
                    help='optional folder that holds the audio files named in --sound-data (when they are not beside it)')
    ap.add_argument('--allow-asymmetry', action='append', default=[], metavar='LEFT/RIGHT :: REASON',
                    help='unit mode: documented designed asymmetry of one bone pair (GEN-MODEL-SYMMETRY-01)')
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)
    if a.allow_asymmetry and not a.unit:
        print('--allow-asymmetry needs --unit')
        return 1

    sound_source = None
    if a.sound_data:
        try:
            sound_source = _SoundSource(a.sound_data, a.sounds_dir)
        except Exception as e:
            print(f'--sound-data {a.sound_data}: cannot read sound data: {type(e).__name__}: {e}')
            return 1
    elif a.sounds_dir:
        print('--sounds-dir needs --sound-data')
        return 1

    rc = 0
    out = []
    for p in a.models:
        try:
            sl = io.M3SectionList.load(p)
            model = sl[sl[0][0].model][0]
            rows = check_portrait(sl, model, file_size=os.path.getsize(p), unit_mode=a.unit,
                                  max_bones=a.max_bones, max_verts=a.max_verts, max_bytes=a.max_bytes,
                                  model_path=p, textures_dir=a.textures_dir, io_m3=io)
            if a.unit:
                import unit_pose_check
                rows = list(rows) + unit_pose_check.run(io, p, sl=sl, model=model, exceptions=a.allow_asymmetry)
            if sound_source is not None:
                rows = list(rows) + talk_length_rows(sl, model, lambda ref: C.text(ref, sl), sound_source)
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
