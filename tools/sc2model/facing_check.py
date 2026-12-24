#!/usr/bin/env python3
"""Facing and visibility check for StarCraft II .m3 unit models (pure Python + numpy, uses m3studio io_m3).

  python3 tools/sc2model/facing_check.py model.m3 [--diffuse texture.dds|png] [--json] [--building]

StarCraft II models face -Y in M3 space (same axes as Blender; m3studio does not swap axes). A model built
facing +Y walks backwards in game.

FACING (units)
  - Stand (first frame): the Ref_Head attachment must be on the -Y side of the mesh centre, and the front end of
    the mesh (the vertices furthest along the direction from the centre to Ref_Head) must be on the -Y side.
  - Walk (if present): the head must stay in front of the mesh centre on every sampled frame.
  - Without a Ref_Head attachment the facing test cannot run: WARN for units, skipped with --building.
VISIBILITY
  - every mesh region is drawn by a batch whose material reference points to an existing material;
  - the material is visible (geometry_visible flag);
  - seen from a game-like camera (55 degrees down, from the front/-Y side) every large mesh part is drawn: less
    than 90 % visible fails; if the top-most surface is back-facing on more than half of the part and the
    material is single-sided, the upper side is culled and the check fails (thin wings/membranes: make the
    material two-sided or flip the normals);
  - with alpha blend or alpha test, the diffuse alpha is opacity: a region whose sampled texels are mostly below
    the threshold is reported as hidden (needs --diffuse; DDS uncompressed/DXT1/DXT3/DXT5, or PNG/TGA via Pillow).
    With opaque blending the diffuse alpha is the team-colour mask and never hides anything.

Prints FACINGCHECK PASS or FAIL plus details. Exit code 0 = PASS, 1 = FAIL, 2 = m3studio not found or unreadable file.
Static check only: it does not replace looking at rendered views or testing in StarCraft II.
"""
import argparse, json, os, struct, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C

FORWARD = np.array([0.0, -1.0, 0.0])
MIN_PART_FACES = 400
ANIM_TYPES = ['sdev', 'sd2v', 'sd3v', 'sd4q', 'sdcc', 'sdr3', 'sdu8', 'sds6', 'sdu6', 'sds3', 'sdu3', 'sdfg', 'sdmb']
MAT_TWO_SIDED = 0x8
MAT_GEOMETRY_VISIBLE = 0x80000000


def _matrix(M):
    return np.array([[getattr(getattr(M, r), c) for c in 'xyzw'] for r in 'xyzw'], dtype=float)


def _quat_matrix(q):
    x, y, z, w = q
    n = x * x + y * y + z * z + w * w
    s = 2.0 / n if n > 0 else 0.0
    return np.array([[1 - s * (y * y + z * z), s * (x * y - z * w), s * (x * z + y * w)],
                     [s * (x * y + z * w), 1 - s * (x * x + z * z), s * (y * z - x * w)],
                     [s * (x * z - y * w), s * (y * z + x * w), 1 - s * (x * x + y * y)]])


def _trs(loc, q, scale):
    M = np.eye(4)
    M[:3, :3] = _quat_matrix(q).T * np.asarray(scale)[:, None]
    M[3, :3] = loc
    return M


def _interp(frames, keys, t, rotation=False):
    j = int(np.searchsorted(frames, t, side='right') - 1)
    j = max(0, min(j, len(frames) - 1))
    if j + 1 < len(frames) and frames[j + 1] > frames[j] and t > frames[j]:
        a = (t - frames[j]) / (frames[j + 1] - frames[j])
        k0, k1 = keys[j], keys[j + 1]
        if rotation:
            if np.dot(k0, k1) < 0:
                k1 = -k1
            d = float(np.clip(np.dot(k0, k1), -1, 1))
            if d > 0.9995:
                r = k0 * (1 - a) + k1 * a
            else:
                th = np.arccos(d)
                r = (np.sin((1 - a) * th) * k0 + np.sin(a * th) * k1) / np.sin(th)
            return r / np.linalg.norm(r)
        return k0 * (1 - a) + k1 * a
    return keys[j]


class M3Model:
    def __init__(self, io, path):
        self.sl = io.M3SectionList.load(path)
        sl = self.sl
        self.m = sl[sl[0][0].model][0]
        m = self.m
        self.bones = list(sl[m.bones])
        self.bone_names = [C.text(b.name, sl) for b in self.bones]
        self.parent = [b.parent for b in self.bones]
        self.inv_bind = [_matrix(r.matrix) for r in sl[m.bone_rests]]
        raw = bytes(bytearray(sl[m.vertices].content))
        desc = io.M3StructureDescription.get_vertex_description(m.vertex_flags)
        verts = [desc.instance(raw, i * desc.size) for i in range(len(raw) // desc.size)]
        self.pos = np.array([[v.pos.x, v.pos.y, v.pos.z] for v in verts], dtype=float)
        self.has_uv = hasattr(verts[0], 'uv0') if verts else False
        self.uv = (np.array([[v.uv0.x / 2048.0, 1.0 - v.uv0.y / 2048.0] for v in verts], dtype=float)
                   if self.has_uv else None)
        lookup = list(sl[m.bone_lookup])
        skinned = bool(verts) and hasattr(verts[0], 'weight0')
        if skinned:
            self.weights = np.array([[getattr(v, 'weight%d' % k) / 255.0 for k in range(4)] for v in verts])
            self.vidx = np.array([[lookup[getattr(v, 'lookup%d' % k)] if getattr(v, 'lookup%d' % k) < len(lookup) else 0
                                   for k in range(4)] for v in verts])
        else:
            self.weights = np.zeros((len(verts), 4)); self.weights[:, 0] = 1.0
            self.vidx = np.zeros((len(verts), 4), dtype=int)
        self.sequences = [C.text(s.name, sl) for s in sl[m.sequences]]

    def find_sequence(self, name):
        for i, s in enumerate(self.sequences):
            if s == name or s.startswith(name + ' '):
                return i
        return None

    def bone_worlds(self, seq_index, step_frames=1, first_only=False):
        sl, m = self.sl, self.m
        coll = sl[m.sequence_transformation_collections][seq_index]
        table = {}
        for aid, ref in zip(sl[coll.anim_ids], sl[coll.anim_refs]):
            table.setdefault(aid, ref)

        def track(anim):
            default = anim.default
            dv = np.array([getattr(default, c) for c in 'xyzw' if hasattr(default, c)], dtype=float)
            ref = table.get(anim.header.id)
            if ref is None:
                return None, dv
            kind = ANIM_TYPES[ref >> 16]
            sd = sl[getattr(coll, kind)][ref & 0xffff]
            frames = list(sl[sd.frames])
            keys = []
            for k in sl[sd.keys]:
                if hasattr(k, 'x'):
                    keys.append(np.array([getattr(k, c) for c in 'xyzw' if hasattr(k, c)], dtype=float))
                else:
                    keys.append(dv)
            return (frames, keys) if frames else (None, dv)

        s = sl[m.sequences][seq_index]
        n = int(round((s.anim_ms_end - s.anim_ms_start) * 30 / 1000.0))
        frames_out = [0] if first_only else list(range(0, n + 1, step_frames))
        result = []
        tracks = [[track(getattr(b, p)) for p in ('location', 'rotation', 'scale')] for b in self.bones]
        for f in frames_out:
            t = s.anim_ms_start + f * 1000.0 / 30.0
            world = []
            for i, (tl, tr, ts) in enumerate(tracks):
                vals = []
                for (fr, v), rot in ((tl, False), (tr, True), (ts, False)):
                    vals.append(v if fr is None else _interp(fr, v, t, rot))
                L = _trs(*vals)
                world.append(L if self.parent[i] < 0 else L @ world[self.parent[i]])
            result.append(world)
        return result

    def rest_worlds(self):
        return [np.linalg.inv(M) for M in self.inv_bind]

    def skin(self, world):
        S = np.array([self.inv_bind[i] @ world[i] for i in range(len(self.bones))])
        P4 = np.hstack([self.pos, np.ones((len(self.pos), 1))])
        out = np.zeros_like(self.pos)
        for k in range(4):
            w = self.weights[:, k]
            if not (w > 0).any():
                continue
            out += w[:, None] * np.einsum('nij,nj->ni', S[self.vidx[:, k]], P4)[:, :3]
        return out

    def attachment_bone(self, name):
        for a in self.sl[self.m.attachment_points]:
            if C.text(a.name, self.sl) == name:
                return a.bone
        return None


def read_texture(path):
    if path.lower().endswith('.dds'):
        return _read_dds(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert('RGBA')).astype(int)


def _read_dds(path):
    b = open(path, 'rb').read()
    if b[:4] != b'DDS ':
        raise ValueError('not a DDS file')
    h, w = struct.unpack('<II', b[12:20])
    pf_flags = struct.unpack('<I', b[80:84])[0]
    fourcc = b[84:88]
    off = 128
    if fourcc == b'DX10':
        off = 148
        fourcc = {71: b'DXT1', 72: b'DXT1', 77: b'DXT5', 74: b'DXT3'}.get(struct.unpack('<I', b[128:132])[0], fourcc)
    out = np.zeros((h, w, 4), int)
    if pf_flags & 0x4 and fourcc in (b'DXT1', b'DXT3', b'DXT5'):
        block = 8 if fourcc == b'DXT1' else 16
        p = off

        def rgb565(c):
            return [((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31]
        for by in range(0, h, 4):
            for bx in range(0, w, 4):
                blk = b[p:p + block]
                p += block
                if len(blk) < block:
                    break
                if fourcc == b'DXT5':
                    a0, a1 = blk[0], blk[1]
                    bits = int.from_bytes(blk[2:8], 'little')
                    if a0 > a1:
                        table = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
                    else:
                        table = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
                    alphas = [table[(bits >> (3 * i)) & 7] for i in range(16)]
                    cb = blk[8:16]
                elif fourcc == b'DXT3':
                    ab = int.from_bytes(blk[0:8], 'little')
                    alphas = [((ab >> (4 * i)) & 15) * 17 for i in range(16)]
                    cb = blk[8:16]
                else:
                    alphas = [255] * 16
                    cb = blk
                c0, c1 = struct.unpack('<HH', cb[0:4])
                idx = struct.unpack('<I', cb[4:8])[0]
                p0, p1 = rgb565(c0), rgb565(c1)
                if c0 > c1 or fourcc != b'DXT1':
                    pal = [p0, p1, [(2 * p0[k] + p1[k]) // 3 for k in range(3)], [(p0[k] + 2 * p1[k]) // 3 for k in range(3)]]
                else:
                    pal = [p0, p1, [(p0[k] + p1[k]) // 2 for k in range(3)], [0, 0, 0]]
                for i in range(16):
                    y, x = by + i // 4, bx + i % 4
                    if y < h and x < w:
                        ci = (idx >> (2 * i)) & 3
                        out[y, x, :3] = pal[ci]
                        a = alphas[i]
                        if fourcc == b'DXT1' and c0 <= c1 and ci == 3:
                            a = 0
                        out[y, x, 3] = a
        return out
    if pf_flags & 0x40:
        bpp = struct.unpack('<I', b[88:92])[0] // 8
        arr = np.frombuffer(b[off:off + w * h * bpp], np.uint8).reshape(h, w, bpp).astype(int)
        out[..., 2] = arr[..., 0]
        out[..., 1] = arr[..., 1]
        out[..., 0] = arr[..., 2]
        out[..., 3] = arr[..., 3] if bpp == 4 else 255
        return out
    raise ValueError('unsupported DDS pixel format')


def connected_parts(P, F):
    """Connected triangle groups; vertices at identical positions are welded (UV seams split vertices)."""
    key, weld = {}, np.empty(len(P), np.int64)
    for i, p in enumerate(P):
        weld[i] = key.setdefault((round(float(p[0]), 5), round(float(p[1]), 5), round(float(p[2]), 5)), len(key))
    parent = list(range(len(key)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    Fw = weld[F]
    for f in Fw:
        a = find(f[0])
        for b in f[1:]:
            b = find(b)
            if a != b:
                parent[b] = a
    groups = {}
    for i, f in enumerate(Fw):
        groups.setdefault(find(f[0]), []).append(i)
    return [np.array(v) for v in sorted(groups.values(), key=len, reverse=True)]


def view_from_above(P, F, two_sided, elevation=55.0, width=700):
    """Rasterise triangles from a camera `elevation` degrees above, on the -Y side.
    Returns (covered pixels ignoring culling, pixels whose nearest surface is front-facing, pixels drawn with culling)."""
    e = np.radians(elevation)
    view = np.array([0.0, np.cos(e), -np.sin(e)])
    right = np.array([1.0, 0.0, 0.0])
    up = np.array([0.0, np.sin(e), np.cos(e)])
    S = np.stack([P @ right, P @ up], 1)
    mn, mx = S.min(0), S.max(0)
    sc = (width - 20) / max(float(max(mx - mn)), 1e-6)
    px = (S - mn) * sc + 10
    height = int((mx - mn)[1] * sc + 20)
    depth = P @ view
    normals = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    front = (normals @ view) < 0
    zb_all = np.full((height, width), np.inf)
    zb_front = np.full((height, width), np.inf)
    nearest_front = np.zeros((height, width), bool)
    for i, f in enumerate(F):
        t = px[f]
        x0, y0 = np.floor(t.min(0)).astype(int)
        x1, y1 = np.ceil(t.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, width - 1), min(y1, height - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = t
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < 1e-12:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / d
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / d
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        z = l1 * depth[f[0]] + l2 * depth[f[1]] + l3 * depth[f[2]]
        sub = zb_all[y0:y1 + 1, x0:x1 + 1]
        upd = inside & (z < sub)
        sub[upd] = z[upd]
        nf = nearest_front[y0:y1 + 1, x0:x1 + 1]
        nf[upd] = front[i]
        if front[i]:
            sf = zb_front[y0:y1 + 1, x0:x1 + 1]
            sf[inside & (z < sf)] = z[inside & (z < sf)]
    covered = int(np.isfinite(zb_all).sum())
    top_front = int(nearest_front[np.isfinite(zb_all)].sum())
    drawn = covered if two_sided else int(np.isfinite(zb_front).sum())
    return covered, top_front, drawn


def run(io, path, diffuse=None, building=False, head_attachment='Ref_Head'):
    M = M3Model(io, path)
    sl, m = M.sl, M.m
    fails, warns, info = [], [], {'file': path}
    si = M.find_sequence('Stand')
    worlds = M.bone_worlds(si, first_only=True)[0] if si is not None else M.rest_worlds()
    if si is None:
        warns.append('FACING: no Stand sequence; rest pose used')
    P_stand = M.skin(worlds)

    # ---- facing ----
    hi = M.attachment_bone(head_attachment)
    if building:
        info['facing'] = 'skipped (--building)'
    elif hi is None:
        warns.append(f'FACING: no {head_attachment} attachment; facing not checked statically - check rendered side views')
    else:
        centre = P_stand.mean(0)
        head = (np.array([0.0, 0.0, 0.0, 1.0]) @ worlds[hi])[:3]  # bone origin = attachment position
        off = float(np.dot(head[:2] - centre[:2], FORWARD[:2]))
        info['stand_head_forward_offset'] = round(off, 4)
        if off <= 0.02:
            fails.append(f'FACING: {head_attachment} is not in front (forward -Y) of the mesh centre in Stand (offset {off:.3f})')
        d = head[:2] - centre[:2]
        d = d / max(float(np.linalg.norm(d)), 1e-9)
        proj = (P_stand[:, :2] - centre[:2]) @ d
        tip = P_stand[proj > np.percentile(proj, 98)]
        tip_off = float(np.dot(tip[:, :2].mean(0) - centre[:2], FORWARD[:2]))
        info['stand_front_end_forward_offset'] = round(tip_off, 4)
        if tip_off <= 0:
            fails.append('FACING: the front end of the mesh (towards the head) is not on the -Y side in Stand')
        wi = M.find_sequence('Walk')
        if wi is not None:
            offs = []
            for w in M.bone_worlds(wi, step_frames=2):
                P = M.skin(w)
                c = P.mean(0)
                hp = (np.array([0.0, 0.0, 0.0, 1.0]) @ w[hi])[:3]
                offs.append(float(np.dot(hp[:2] - c[:2], FORWARD[:2])))
            info['walk_head_forward_offset_min'] = round(min(offs), 4)
            if min(offs) <= 0.02:
                fails.append(f'FACING: during Walk the head goes behind the mesh centre (walks/leans backwards), min offset {min(offs):.3f}')

    # ---- visibility ----
    tex = None
    if diffuse:
        try:
            tex = read_texture(diffuse)
        except Exception as e:
            info['diffuse_error'] = str(e)
    matrefs = list(sl[m.material_references])
    std = list(sl[m.materials_standard])
    regions_out = []
    needs_alpha = False
    for di, dv in enumerate(sl[m.divisions]):
        faces = np.array(list(sl[dv.faces]), dtype=np.int64).reshape(-1, 3)
        batches = list(sl[dv.batches])
        for ri, r in enumerate(sl[dv.regions]):
            rep = {'division': di, 'region': ri, 'faces': r.face_count // 3}
            bs = [b for b in batches if b.region_index == ri]
            if not bs:
                fails.append(f'VISIBILITY: division {di} region {ri} is not drawn by any batch')
                regions_out.append(rep)
                continue
            two_sided, mat_ok, mats = False, True, []
            for b in bs:
                if b.material_reference_index >= len(matrefs):
                    mat_ok = False
                    continue
                mr = matrefs[b.material_reference_index]
                if mr.type != 1:
                    rep['material_type'] = mr.type
                    continue
                if mr.material_index >= len(std):
                    mat_ok = False
                    continue
                mats.append(std[mr.material_index])
            if not mat_ok:
                fails.append(f'VISIBILITY: division {di} region {ri}: batch points to a missing material')
            for mat in mats:
                two_sided |= bool(mat.flags & MAT_TWO_SIDED)
                if not (mat.flags & MAT_GEOMETRY_VISIBLE):
                    fails.append(f'VISIBILITY: division {di} region {ri}: material lacks the geometry_visible flag')
                blend, at = mat.blend_mode, mat.alpha_test_threshold
                rep['blend_mode'], rep['alpha_test'] = blend, at
                if blend != 0 or at > 0:
                    needs_alpha = True
                    L = mat.layer_diff
                    if tex is not None and L.entries and M.uv is not None:
                        F = faces[r.first_face_index // 3:(r.first_face_index + r.face_count) // 3]
                        uv = M.uv[F].mean(1)
                        H, W = tex.shape[:2]
                        x = np.clip((uv[:, 0] % 1) * (W - 1), 0, W - 1).astype(int)
                        y = np.clip((1 - uv[:, 1] % 1) * (H - 1), 0, H - 1).astype(int)
                        frac = float((tex[y, x, 3] < (at if at > 0 else 8)).mean())
                        rep['alpha_below_threshold_fraction'] = round(frac, 3)
                        if frac > 0.5:
                            fails.append(f'VISIBILITY: division {di} region {ri} mostly hidden by diffuse alpha (blend {blend}, alpha test {at}, {100 * frac:.0f}% below)')
                    else:
                        rep['alpha_check'] = 'skipped (no readable --diffuse)'
            rep['two_sided'] = two_sided
            Fr = faces[r.first_face_index // 3:(r.first_face_index + r.face_count) // 3]
            parts = [np.arange(len(Fr))] + connected_parts(P_stand, Fr)
            rep['parts'] = []
            for pi, sel in enumerate(parts):
                Fp = Fr[sel]
                if len(Fp) < MIN_PART_FACES:
                    continue
                covered, top_front, drawn = view_from_above(P_stand, Fp, two_sided)
                if covered < 200:
                    continue
                rep['parts'].append({'part': 'region' if pi == 0 else pi - 1, 'faces': int(len(Fp)),
                                     'top_surface_front_facing': round(top_front / covered, 3),
                                     'visible_from_above': round(drawn / covered, 3)})
                label = 'region' if pi == 0 else f'part {pi - 1}'
                if drawn / covered < 0.9:
                    fails.append(f'VISIBILITY: division {di} region {ri} {label} ({len(Fp)} faces) not visible from above: only {100 * drawn / covered:.0f}% drawn (single-sided, faces point down)')
                elif not two_sided and top_front / covered < 0.5:
                    fails.append(f'VISIBILITY: division {di} region {ri} {label} ({len(Fp)} faces): surface seen from above is back-facing ({100 * top_front / covered:.0f}% front-facing), single-sided material')
            regions_out.append(rep)
    info['regions'] = regions_out
    if needs_alpha and diffuse and tex is None:
        fails.append('VISIBILITY: diffuse texture could not be read for the alpha check: ' + info.get('diffuse_error', ''))
    elif needs_alpha and not diffuse:
        warns.append('VISIBILITY: material uses alpha blend/test but no --diffuse given; alpha check skipped')
    info['warnings'] = warns
    return fails, info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', help='.m3 file')
    ap.add_argument('--diffuse', help='diffuse texture (.dds/.png/.tga) for the alpha visibility check')
    ap.add_argument('--building', action='store_true', help='skip the facing test (buildings, doodads)')
    ap.add_argument('--head-attachment', default='Ref_Head', help='attachment that marks the head (default Ref_Head)')
    ap.add_argument('--json', action='store_true', help='print JSON only')
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)
    try:
        fails, info = run(io, a.model, a.diffuse, a.building, a.head_attachment)
    except Exception as e:
        print(f'FACINGCHECK ERROR {type(e).__name__}: {e}')
        return 2
    if a.json:
        print(json.dumps({'result': 'FAIL' if fails else 'PASS', 'fails': fails, **info}, indent=2))
    else:
        print('FACINGCHECK', 'FAIL' if fails else 'PASS', a.model)
        for f in fails:
            print('  FAIL', f)
        for w in info['warnings']:
            print('  WARN', w)
        for k in ('stand_head_forward_offset', 'stand_front_end_forward_offset', 'walk_head_forward_offset_min', 'facing'):
            if k in info:
                print(f'  {k}: {info[k]}')
        for r in info['regions']:
            print(f"  region d{r['division']} r{r['region']}: {r['faces']} faces, two_sided={r.get('two_sided')}, parts={r.get('parts')}")
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
