#!/usr/bin/env python3
"""Inspect a StarCraft II .m3 model and report a load/save round-trip check (pure Python, uses m3studio io_m3).

  python3 tools/sc2model/m3_inspect.py model.m3 [more.m3 ...] [--json] [--strict] [--no-roundtrip]

Prints bones, attachment points (e.g. Ref_Head), animation sequences with their per-sequence bounding sphere,
mesh divisions/regions/batches, material references, standard materials (flags, blend mode, diffuse texture path
and channels) and model bounds.

Round trip: the file is loaded with io_m3 and saved again to a temporary file. The report says IDENTICAL or
DIFFERENT (with the first differing byte offset and both sizes). Some files, e.g. certain stock models, are
re-saved differently although they load fine, so a DIFFERENT result is reported, not treated as an error,
unless --strict is given. Nothing is written next to the input file.

Exit code: 0 = loaded (and round trip identical or not strict); 1 = load failed, or DIFFERENT with --strict;
2 = m3studio not found.
"""
import argparse, json, os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m3common as C

MAT_TWO_SIDED = 0x8
MAT_GEOMETRY_VISIBLE = 0x80000000
SEQ_NOT_LOOPING = 0x1


def roundtrip(io, path):
    data = open(path, 'rb').read()
    fd, tmp = tempfile.mkstemp(suffix='.m3')
    os.close(fd)
    try:
        sl = io.M3SectionList.load(path)
        sl.save(tmp)
        out = open(tmp, 'rb').read()
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    res = {'identical': out == data, 'size_in': len(data), 'size_out': len(out)}
    if out != data:
        n = min(len(data), len(out))
        first = next((i for i in range(n) if data[i] != out[i]), n)
        res['first_difference_offset'] = first
    return res


def inspect(io, path, do_roundtrip=True):
    sl = io.M3SectionList.load(path)
    m = sl[sl[0][0].model][0]
    T = lambda ref: C.text(ref, sl)
    info = {'file': path, 'size': os.path.getsize(path), 'model_name': T(m.name) if hasattr(m, 'name') else ''}
    info['bones'] = [{'name': T(b.name), 'parent': b.parent} for b in sl[m.bones]]
    info['attachments'] = [{'name': T(a.name), 'bone': info['bones'][a.bone]['name'] if 0 <= a.bone < len(info['bones']) else a.bone}
                           for a in sl[m.attachment_points]]
    seqs = []
    for s in sl[m.sequences]:
        bs = s.bounding_sphere
        seqs.append({'name': T(s.name), 'start_ms': s.anim_ms_start, 'end_ms': s.anim_ms_end,
                     'looping': not bool(s.flags & SEQ_NOT_LOOPING),
                     'bounds_min': [round(bs.min.x, 4), round(bs.min.y, 4), round(bs.min.z, 4)],
                     'bounds_max': [round(bs.max.x, 4), round(bs.max.y, 4), round(bs.max.z, 4)],
                     'bounds_radius': round(bs.radius, 4), 'bounds_empty': bs.radius <= 0})
    info['sequences'] = seqs
    info['vertex_flags'] = hex(m.vertex_flags)
    divs = []
    for di, dv in enumerate(sl[m.divisions]):
        regions = [{'first_vertex': r.first_vertex_index, 'vertices': r.vertex_count,
                    'first_face_index': r.first_face_index, 'faces': r.face_count // 3} for r in sl[dv.regions]]
        batches = [{'region': b.region_index, 'material_reference': b.material_reference_index} for b in sl[dv.batches]]
        divs.append({'division': di, 'vertices': dv.vertex_count if hasattr(dv, 'vertex_count') else None,
                     'faces': len(sl[dv.faces]) // 3, 'regions': regions, 'batches': batches})
    info['divisions'] = divs
    info['material_references'] = [{'type': r.type, 'index': r.material_index} for r in sl[m.material_references]]
    mats = []
    for mm in sl[m.materials_standard]:
        d = {'name': T(mm.name), 'flags': hex(mm.flags), 'blend_mode': mm.blend_mode,
             'alpha_test_threshold': mm.alpha_test_threshold, 'two_sided': bool(mm.flags & MAT_TWO_SIDED),
             'geometry_visible': bool(mm.flags & MAT_GEOMETRY_VISIBLE)}
        L = mm.layer_diff
        if L.entries:
            lay = sl[L][0]
            d['diffuse_path'] = T(lay.color_bitmap) if hasattr(lay, 'color_bitmap') else None
            d['diffuse_channels'] = getattr(lay, 'color_channels', None)
        mats.append(d)
    info['materials_standard'] = mats
    for coll in ('materials_composite', 'materials_terrain', 'materials_volume', 'materials_hair',
                 'materials_creep', 'materials_volume_noise', 'materials_stb', 'materials_reflection'):
        if hasattr(m, coll):
            try:
                n = len(sl[getattr(m, coll)])
            except Exception:
                n = 0
            if n:
                info.setdefault('other_materials', {})[coll] = n
    b = m.boundings
    info['model_bounds'] = {'min': [round(b.min.x, 4), round(b.min.y, 4), round(b.min.z, 4)],
                            'max': [round(b.max.x, 4), round(b.max.y, 4), round(b.max.z, 4)], 'radius': round(b.radius, 4)}
    if do_roundtrip:
        info['roundtrip'] = roundtrip(io, path)
    return info


def report(info):
    print(f"FILE {info['file']} ({info['size']} bytes) model={info['model_name']!r} vertex_flags={info['vertex_flags']}")
    print(f"  bones ({len(info['bones'])}): " + ', '.join(b['name'] for b in info['bones']))
    print(f"  attachments ({len(info['attachments'])}): " + ', '.join(f"{a['name']}@{a['bone']}" for a in info['attachments']))
    print(f"  sequences ({len(info['sequences'])}):")
    for s in info['sequences']:
        print(f"    {s['name']!r} {s['start_ms']}-{s['end_ms']} ms {'loop' if s['looping'] else 'once'} "
              f"bounds radius {s['bounds_radius']}" + ('  EMPTY BOUNDS' if s['bounds_empty'] else ''))
    for d in info['divisions']:
        print(f"  division {d['division']}: {d['faces']} faces, {len(d['regions'])} regions, batches "
              + ', '.join(f"region {b['region']}->matref {b['material_reference']}" for b in d['batches']))
    print(f"  material references: " + ', '.join(f"type {r['type']} index {r['index']}" for r in info['material_references']))
    for mm in info['materials_standard']:
        print(f"  material {mm['name']!r}: flags {mm['flags']} blend {mm['blend_mode']} alpha_test {mm['alpha_test_threshold']} "
              f"two_sided {mm['two_sided']} diffuse {mm.get('diffuse_path')!r} channels {mm.get('diffuse_channels')}")
    if 'other_materials' in info:
        print(f"  other materials: {info['other_materials']}")
    mb = info['model_bounds']
    print(f"  model bounds: min {mb['min']} max {mb['max']} radius {mb['radius']}")
    if 'roundtrip' in info:
        r = info['roundtrip']
        if r['identical']:
            print(f"  ROUNDTRIP IDENTICAL ({r['size_in']} bytes)")
        else:
            print(f"  ROUNDTRIP DIFFERENT (in {r['size_in']} bytes, out {r['size_out']} bytes, first difference at byte "
                  f"{r['first_difference_offset']}); re-saving this file changes bytes - do not re-save it without need")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('models', nargs='+', help='.m3 file(s)')
    ap.add_argument('--json', action='store_true', help='print JSON instead of text')
    ap.add_argument('--strict', action='store_true', help='exit 1 if the round trip is not byte-identical')
    ap.add_argument('--no-roundtrip', action='store_true', help='skip the load/save round-trip check')
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)
    rc = 0
    results = []
    for p in a.models:
        try:
            info = inspect(io, p, not a.no_roundtrip)
        except Exception as e:
            info = {'file': p, 'error': f'{type(e).__name__}: {e}'}
            rc = 1
        if a.strict and info.get('roundtrip', {}).get('identical') is False:
            rc = 1
        results.append(info)
        if not a.json:
            if 'error' in info:
                print(f"FILE {p}: LOAD FAILED {info['error']}")
            else:
                report(info)
    if a.json:
        print(json.dumps(results, indent=2))
    return rc


if __name__ == '__main__':
    sys.exit(main())
