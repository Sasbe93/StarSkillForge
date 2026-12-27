#!/usr/bin/env python3
"""Structural integrity check for hand-built or procedurally edited StarCraft II .m3 models (static, uses m3studio io_m3).

  python3 tools/sc2model/m3_struct_check.py model.m3 [more.m3 ...] [--json] [--m3studio DIR]

A hand-built .m3 can pass the portrait and model look checks and still crash StarCraft II when it is loaded
(for example a portrait when its unit is selected). This check looks for the structural faults behind such
crashes (docs/knowledge/sc2-m3-animation-design.md section 12):

  refs      every section reference is in range, its entry count matches the section, and an empty
            reference has index 0
  anim      STC anim_ref type index follows the fixed SD order by name: SDEV 0, SD2V 1, SD3V 2, SD4Q 3,
            SDCC 4, SDR3 5, SDU8 6, SDS6 7, SDU6 8, SDS3 9, SDU3 10, SDFG 11, SDMB 12. Every anim_ref
            points to an existing track of that type, every track is referenced exactly once, frames and
            keys match and frames increase, the bounds id 0x1f9bd2 is on SDMB and the event id 0x65bd3215
            on SDEV, and a track matches the type of the AnimationReference that owns its anim id
  cameras   cameras_addon has one entry per camera, and every entry is 0xFFFF
  attach    attachment_points_addon has one entry per attachment point
  bones     IREF count equals bone count, parents come before children, defaults are finite, rotations are
            unit quaternions, no default bone scale component is exactly 0, no bone scale track key is
            exactly 0 (hide with about 0.001 instead)
  skin      every bone in bone_lookup has the skinned flag 0x800, skin_bone_count > max bone_lookup,
            each REGN lookup range is valid, REGN.bone_count == bone_lookup_count, and REGN.root_bone is
            the first lookup entry of the region
  material  MAT_ version >= 17 standard materials used by a batch have geometry_visible (0x80000000);
            the unfogged + transparent_shadows combination (flags & 0x4004 == 0x4004) is rejected
  mesh      face and vertex ranges, vertex weights sum to 255, vertex bone indices inside the region lookup,
            batch indices in range, known crashing vertex_flags bits, vertex buffer multiple of 32
  seqs      SEQS/STG counts and names match, STG stc indices and STC sts index in range, STS anim ids
            equal the STC anim ids

SDEV tracks whose flags are not 1 are reported as WARN.

Exit code: 0 = no FAIL (WARN allowed); 1 = any FAIL or load error; 2 = m3studio not found.
Static checks do not prove that a model loads or renders correctly in StarCraft II.
"""
import argparse, collections, json, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C

# Fixed order of the SD* track sections; the high 16 bits of an STC anim_ref are the index in this list.
SD = ['sdev', 'sd2v', 'sd3v', 'sd4q', 'sdcc', 'sdr3', 'sdu8', 'sds6', 'sdu6', 'sds3', 'sdu3', 'sdfg', 'sdmb']
EXPECT = {'Vector3AnimationReference': 'sd3v', 'QuaternionAnimationReference': 'sd4q',
          'Vector2AnimationReference': 'sd2v', 'ColorAnimationReference': 'sdcc',
          'FloatAnimationReference': 'sdr3', 'BNDSAnimationReference': 'sdmb',
          'FlagAnimationReference': 'sdfg'}
BOUNDS_ANIM_ID = 0x1f9bd2
EVENT_ANIM_ID = 0x65bd3215
BONE_SKINNED = 0x800
MAT_GEOMETRY_VISIBLE = 0x80000000
CAMERA_ADDON_DEFAULT = 0xFFFF
CRASHING_VERTEX_FLAGS = 0x2 | 0x80 | 0x80000000
VERTEX_FLAGS_32 = 0x182007d


def isref(x):
    return hasattr(x, 'entries') and hasattr(x, 'index')


def check_sections(io, sl):
    """Run the structural checks on a loaded io_m3 section list. Returns (fails, warns)."""
    m = sl[sl[0][0].model][0]
    tag = lambda i: sl[i].desc.history.name
    txt = lambda r: bytes(sl[r].content).decode('latin1').rstrip('\0') if r.entries and 0 < r.index < len(sl) else ''
    fails, warns = [], []
    F = fails.append
    anims = {}

    def walk(x, p):
        for f in x.desc.fields:
            v = getattr(x, f)
            if isref(v):
                if v.entries == 0:
                    if v.index:
                        F(f'{p}.{f}: empty ref with index {v.index}')
                    continue
                if not (0 < v.index < len(sl)):
                    F(f'{p}.{f}: ref out of range')
                    continue
                if v.entries != len(sl[v.index].content):
                    F(f'{p}.{f}: entries mismatch')
            elif hasattr(v, 'desc'):
                if hasattr(v, 'header') and hasattr(v.header, 'id'):
                    anims.setdefault(v.header.id, []).append((p + '.' + f, v))
                walk(v, p + '.' + f)

    for i, s in enumerate(sl):
        if s.content and hasattr(s.content[0], 'desc'):
            for j, inst in enumerate(s.content):
                walk(inst, f'{tag(i)}#{i}[{j}]')

    def items(r):
        return list(sl[r]) if r.entries and 0 < r.index < len(sl) else []

    # cameras and attachment addons
    if m.cameras.entries != m.cameras_addon.entries:
        F(f'cameras={m.cameras.entries} but cameras_addon={m.cameras_addon.entries} (one 0xFFFF entry per camera)')
    for k, v in enumerate(items(m.cameras_addon)):
        if v != CAMERA_ADDON_DEFAULT:
            F(f'cameras_addon[{k}]={v:#x}, expected 0xFFFF')
    if m.attachment_points.entries != m.attachment_points_addon.entries:
        F('attachment_points_addon count mismatch')

    # bones
    bones = items(m.bones)
    if m.bone_rests.entries != len(bones):
        F('IREF count != bone count')
    for i, b in enumerate(bones):
        if b.parent >= i and b.parent != 0xFFFF and b.parent != -1:
            F(f'bone {i} parent {b.parent} not before child')
        for fld in ('location', 'rotation', 'scale'):
            d = getattr(b, fld).default
            vals = [getattr(d, a) for a in d.desc.fields]
            if not all(math.isfinite(v) for v in vals):
                F(f'bone {i} {fld} not finite')
        if min(b.scale.default.x, b.scale.default.y, b.scale.default.z) == 0:
            F(f'bone {i} default scale 0 (hide geometry with about 0.001, never exactly 0)')
        q = b.rotation.default
        if abs(math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w) - 1) > 1e-3:
            F(f'bone {i} rotation not unit')
    L = items(m.bone_lookup)
    for i in set(L):
        if i >= len(bones):
            F(f'bone_lookup {i} out of range')
            continue
        if not bones[i].flags & BONE_SKINNED:
            F(f'bone_lookup bone {i} lacks skinned flag 0x800')
    if L and m.skin_bone_count <= max(L):
        F('skin_bone_count <= max bone_lookup')

    # mesh and materials
    if m.vertex_flags & CRASHING_VERTEX_FLAGS:
        F('known crashing vertex_flags bit')
    if m.vertex_flags == VERTEX_FLAGS_32 and m.vertices.entries % 32:
        F('vertex buffer not multiple of 32')
    nv = m.vertices.entries // 32 if m.vertex_flags == VERTEX_FLAGS_32 else None
    vb = bytes(sl[m.vertices].content) if m.vertices.entries and 0 < m.vertices.index < len(sl) else b''
    mats = items(m.materials_standard)
    mrefs = items(m.material_references)
    if m.divisions.entries:
        d = sl[m.divisions][0]
        faces = items(d.faces)
        regs = items(d.regions)
        for ri, r in enumerate(regs):
            seg = L[r.first_bone_lookup_index:r.first_bone_lookup_index + r.bone_lookup_count]
            if len(seg) != r.bone_lookup_count:
                F(f'regn {ri} lookup range')
            if r.bone_count != r.bone_lookup_count:
                F(f'regn {ri} bone_count != bone_lookup_count')
            if seg and seg[0] != r.root_bone:
                F(f'regn {ri} root_bone {r.root_bone} != first lookup {seg[0]}')
            fs = faces[r.first_face_index:r.first_face_index + r.face_count]
            if len(fs) != r.face_count or (fs and max(fs) >= r.vertex_count):
                F(f'regn {ri} face index range')
            if nv is not None:
                if r.first_vertex_index + r.vertex_count > nv:
                    F(f'regn {ri} vertex range')
                for vi in range(r.first_vertex_index, r.first_vertex_index + r.vertex_count):
                    o = vi * 32
                    w = vb[o + 12:o + 16]
                    bi = vb[o + 16:o + 20]
                    if sum(w) != 255:
                        F(f'vertex {vi} weights {sum(w)}')
                        break
                    if any(w[k] and bi[k] >= r.bone_lookup_count for k in range(4)):
                        F(f'vertex {vi} bone index out of range')
                        break
        for bt in items(d.batches):
            if bt.region_index >= len(regs):
                F('batch region out of range')
            if bt.material_reference_index >= len(mrefs):
                F('batch matref out of range')
                continue
            if bt.bounds_index >= d.msec.entries:
                F('batch bounds_index out of range')
            mr = mrefs[bt.material_reference_index]
            if mr.type == 1:
                if mr.material_index >= len(mats):
                    F('matref out of range')
                    continue
                mt = mats[mr.material_index]
                if mt.desc.version >= 17 and not mt.flags & MAT_GEOMETRY_VISIBLE:
                    F(f'material {txt(mt.name)} lacks geometry_visible 0x80000000')
                if mt.desc.version >= 17 and (mt.flags & 0x4004) == 0x4004:
                    F('unfogged + transparent_shadows crash combo')

    # sequences and animation tracks
    seqs = items(m.sequences)
    stgs = items(m.sequence_transformation_groups)
    stcs = items(m.sequence_transformation_collections)
    sts = items(m.sts)
    if len(seqs) != len(stgs):
        F('SEQS/STG count mismatch')
    scale_ids = {b.scale.header.id for b in bones}
    for gi, g in enumerate(stgs):
        if gi < len(seqs) and txt(g.name) != txt(seqs[gi].name):
            F(f'STG {gi} name mismatch')
        for ci in items(g.stc_indices):
            if ci >= len(stcs):
                F('STG stc index out of range')
    for ci, c in enumerate(stcs):
        ids = items(c.anim_ids)
        refs = items(c.anim_refs)
        if len(ids) != len(refs):
            F(f'stc {ci} ids/refs length')
            continue
        if c.sts_index >= len(sts) or items(sts[c.sts_index].anim_ids) != ids:
            F(f'stc {ci} STS ids mismatch')
        used = collections.Counter()
        for aid, r in zip(ids, refs):
            t, n = r >> 16, r & 0xffff
            if t >= len(SD):
                F(f'stc {ci} anim type {t} invalid')
                continue
            sec = getattr(c, SD[t])
            if n >= sec.entries:
                hint = ''
                if aid == BOUNDS_ANIM_ID or any(v.desc.history.name.startswith('BNDS') for _, v in anims.get(aid, [])):
                    hint = ' (a bounds track belongs on SDMB, type index 12)'
                F(f'stc {ci}: anim_ref for id {aid:#x} points to {SD[t].upper()}[{n}] but {SD[t].upper()} has {sec.entries} entries{hint}')
                continue
            used[(SD[t], n)] += 1
            tr = sl[sec][n]
            fr = list(sl[tr.frames]) if tr.frames.entries and 0 < tr.frames.index < len(sl) else []
            if not fr or len(fr) != tr.keys.entries:
                F(f'stc {ci} {SD[t]}[{n}] frames/keys mismatch')
                continue
            if any(b <= a for a, b in zip(fr, fr[1:])):
                F(f'stc {ci} {SD[t]}[{n}] frames not increasing')
            if SD[t] == 'sdev' and tr.flags != 1:
                warns.append(f'stc {ci} SDEV flags={tr.flags} (expected 1)')
            if aid == BOUNDS_ANIM_ID and SD[t] != 'sdmb':
                F(f'stc {ci}: bounds id {aid:#x} is on {SD[t].upper()} (type index {t}), expected SDMB (type index 12)')
            if aid == EVENT_ANIM_ID and SD[t] != 'sdev':
                F('event id not on sdev')
            for p, ar in anims.get(aid, []):
                nm = ar.desc.history.name
                for k, e in EXPECT.items():
                    if nm.startswith(k) and e != SD[t]:
                        F(f'{p} expects {e.upper()} (type index {SD.index(e)}), track is {SD[t].upper()} (type index {t})')
        for nm in SD:
            for n in range(getattr(c, nm).entries):
                if used[(nm, n)] != 1:
                    F(f'stc {ci} {nm}[{n}] referenced {used[(nm, n)]} times')
        # scale keys of exactly 0 (checked separately so a frames/keys problem does not hide them)
        for aid, r in zip(ids, refs):
            t, n = r >> 16, r & 0xffff
            if t < len(SD) and SD[t] == 'sd3v' and aid in scale_ids and n < c.sd3v.entries:
                tr = sl[c.sd3v][n]
                if tr.keys.entries and 0 < tr.keys.index < len(sl) and any(min(v.x, v.y, v.z) == 0 for v in sl[tr.keys]):
                    F(f'stc {ci} scale track {aid:#x} has 0 key (hide geometry with about 0.001, never exactly 0)')
    return fails, warns


def check_file(io, path):
    sl = io.M3SectionList.load(path)
    return check_sections(io, sl)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('models', nargs='+', metavar='model.m3')
    ap.add_argument('--json', action='store_true', help='print the result as JSON')
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)
    out, bad = [], False
    for p in a.models:
        try:
            fails, warns = check_file(io, p)
        except Exception as e:  # unreadable or unknown structure
            fails, warns = [f'load error: {e}'], []
        bad = bad or bool(fails)
        out.append({'file': p, 'result': 'FAIL' if fails else 'PASS', 'fails': fails, 'warns': warns})
        if not a.json:
            print(p)
            for x in fails[:25]:
                print('  FAIL', x)
            if len(fails) > 25:
                print(f'  ... {len(fails) - 25} more')
            for x in warns[:25]:
                print('  WARN', x)
            print(f'M3STRUCT {"FAIL" if fails else "PASS"} ({len(fails)} FAIL, {len(warns)} WARN)')
    if a.json:
        print(json.dumps(out, indent=2))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
