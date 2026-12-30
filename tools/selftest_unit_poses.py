"""Selftest for visible burrow poses and symmetric mode-switch animations, using generated M3 files."""
import contextlib, io as streamio, json, math, os, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'sc2model'), os.path.join(ROOT, 'tools')]
import m3common as C

B = 'GEN-MODEL-BURROW-01'
S = 'GEN-MODEL-SYMMETRY-01'


def make(io, path, sequence='Stand Burrow', above=2, left_end=(0.3, 0.0, 0.0), right_end=(-0.3, 0.0, 0.0),
         right_twist=0.0, generic=False):
    """Write a synthetic three-bone model. Animation collections are stored in reverse order on purpose."""
    sl = io.M3SectionList.new('PoseFixture', 23)
    m = sl.model

    def add(obj, field, *values, **kw):
        sec = sl.section_for_reference(obj, field, **kw)
        for v in values:
            sec.content_add(v)
        return sec

    def vec(v, values):
        for c, x in zip('xyzw', values):
            setattr(v, c, x)

    names = ['Root', 'Bone_001' if generic else 'Wing_L', 'Bone_002' if generic else 'Wing_R']
    positions = [(0, 0, 0), (0.5, 0, 0), (-0.5, 0, 0)]
    bones = sl.section_for_reference(m, 'bones', version=1)
    rests = sl.section_for_reference(m, 'bone_rests')
    bs = []
    for i, name in enumerate(names):
        b = bones.content_add()
        sl.section_for_reference(b, 'name').content_from_string(name)
        b.parent = -1 if i == 0 else 0
        for j, field in enumerate(('location', 'rotation', 'scale', 'batching')):
            getattr(b, field).header.id = 100 + i * 10 + j
            getattr(b, field).header.flags = 6
            getattr(b, field).header.interpolation = 1
        vec(b.location.default, positions[i])
        vec(b.rotation.default, (0, 0, 0, 1))
        vec(b.scale.default, (1, 1, 1))
        r = rests.content_add()
        for a in range(4):
            row = getattr(r.matrix, 'xyzw'[a])
            for c in range(4):
                setattr(row, 'xyzw'[c], 1.0 if a == c else 0.0)
        vec(r.matrix.w, [-positions[i][0], -positions[i][1], -positions[i][2], 1.0])
        bs.append(b)

    seqs = sl.section_for_reference(m, 'sequences', version=1)
    groups = sl.section_for_reference(m, 'sequence_transformation_groups', version=0)
    colls = sl.section_for_reference(m, 'sequence_transformation_collections', version=4)
    sequence_names = ['Stand', sequence]
    collections = [colls.content_add(), colls.content_add()]
    for i, name in enumerate(sequence_names):
        q = seqs.content_add()
        sl.section_for_reference(q, 'name').content_from_string(name)
        q.anim_ms_end = 1000
        g = groups.content_add()
        sl.section_for_reference(g, 'name').content_from_string(name)
        add(g, 'stc_indices', 1 - i)
        coll = collections[1 - i]
        sl.section_for_reference(coll, 'name').content_from_string(name + '_data')
        ids = sl.section_for_reference(coll, 'anim_ids')
        refs = sl.section_for_reference(coll, 'anim_refs')
        if i == 0:
            continue
        locs = sl.section_for_reference(coll, 'sd3v')
        rots = sl.section_for_reference(coll, 'sd4q')

        def track(section, attr, header, start, end):
            t = section.content_add()
            t.fend = 1000
            add(t, 'frames', 0, 1000)
            keys = sl.section_for_reference(t, 'keys', version=0)
            for value in (start, end):
                vec(keys.content_add(), value)
            ids.content_add(header.id)
            refs.content_add((3 if attr == 'sd4q' else 2) << 16 | (len(section) - 1))

        for j in (1, 2):
            end = left_end if j == 1 else right_end
            p = positions[j]
            track(locs, 'sd3v', bs[j].location.header, p, tuple(p[k] + end[k] for k in range(3)))
        angle = right_twist
        track(rots, 'sd4q', bs[2].rotation.header, (0, 0, 0, 1), (math.sin(angle / 2), 0, 0, math.cos(angle / 2)))
        # The root lowers the body. Hold the height of Stand Burrow constant across the loop.
        root_start = (0, 0, -1.0) if sequence == 'Stand Burrow' else (0, 0, 0)
        track(locs, 'sd3v', bs[0].location.header, root_start, (0, 0, -1.0))

    flags = 25297021
    desc = io.M3StructureDescription.get_vertex_description(flags)
    m.vertex_flags = flags
    raw = bytearray()
    spans = [(0, 2), (2, 2), (4, 2)]
    bones_of_regions = [1, 0, 2]
    for ri, (first, n) in enumerate(spans):
        for vi in range(first, first + n):
            bone = bones_of_regions[ri]
            z = 1.2 if vi < above else 0.2
            v = desc.instance(bytearray(desc.size), 0)
            vec(v.pos, (positions[bone][0], 0.0, z))
            v.weight0 = 255
            # Each region has its own lookup table, so every vertex can use local index 0.
            v.lookup0 = 0
            raw.extend(desc.instances_to_bytearray([v]))
    sl.section_for_reference(m, 'vertices').content_add(*list(raw))
    add(m, 'bone_lookup', *bones_of_regions)
    div = sl.section_for_reference(m, 'divisions', version=2).content_add()
    regions = sl.section_for_reference(div, 'regions', version=5)
    for idx, (first, n) in enumerate(spans):
        r = regions.content_add()
        r.id = idx
        r.first_vertex_index = first
        r.vertex_count = n
        r.bone_count = 1
        r.first_bone_lookup_index = idx
        r.bone_lookup_count = 1
        r.vertex_lookups_used = 4
    sl.resolve()
    sl.save(path)


def main():
    import argparse
    import unit_pose_check as U
    import portrait_check as P
    import selftest_portrait

    ap = argparse.ArgumentParser(description=__doc__)
    C.add_m3studio_arg(ap)
    a = ap.parse_args()
    io = C.load_io_m3(a.m3studio)
    results = []

    def expect(name, condition, detail=''):
        results.append(bool(condition))
        print(('PASS ' if condition else 'FAIL ') + name + ('' if condition else ': ' + str(detail)))

    with tempfile.TemporaryDirectory(prefix='unit_pose_selftest_') as tmp:
        path = os.path.join(tmp, 'Unit.m3')

        def run(exceptions=None, **kw):
            make(io, path, **kw)
            return U.run(io, path, exceptions=exceptions)

        def state(rows, rule):
            return [s for s, r, _ in rows if r == rule]

        rows = run()
        expect('partially visible burrow pose passes', state(rows, B) == ['PASS'], rows)
        expect('mirrored translations pass', state(rows, S) == ['PASS'], rows)
        poses = U.Poses(io, path)
        expect('sequence groups select the animation collection', abs(float(poses.world(0, 1.0)[0][3, 2])) < 1e-5
               and abs(float(poses.world(1, 1.0)[0][3, 2]) + 1.0) < 1e-5)
        expect('vertex bones use region-local lookup tables', list(poses.mesh.vidx[:, 0]) == [1, 1, 0, 0, 2, 2],
               poses.mesh.vidx)
        points = poses.skin(poses.world(1, 1.0))
        expect('skinned vertices use row-vector matrices', abs(float(points[0, 0]) - 0.8) < 1e-4
               and abs(float(points[0, 2]) - 0.2) < 1e-4, points)
        rows = run(above=0)
        expect('completely hidden burrow pose warns', state(rows, B) == ['WARN'], rows)
        rows = run(above=5)
        expect('mostly exposed burrow pose warns', state(rows, B) == ['WARN'], rows)
        for seq in ('Burrow',):
            rows = run(sequence=seq, above=0)
            expect(seq + ' hidden endpoint warns without Stand Burrow', state(rows, B) == ['WARN'], rows)
            rows = run(sequence=seq, above=2)
            expect(seq + ' visible endpoint passes without Stand Burrow', state(rows, B) == ['PASS'], rows)
        rows = run(sequence='Burrow', left_end=(0.3, 0, 0), right_end=(0.0, 0, 0))
        expect('one-sided translation warns', state(rows, S) == ['WARN'], rows)
        rows = run(sequence='Burrow', right_end=(0, 0, 0), exceptions=['Wing_L/Wing_R :: mutation changed the right wing'])
        expect('documented asymmetry is reported as information', state(rows, S) == ['PASS', 'INFO']
               and 'Wing_L/Wing_R :: mutation changed the right wing' in rows[-1][2], rows)
        rows = run(sequence='Burrow', exceptions=['Wing_L/Wing_R :: ok'])
        expect('exception without a specific reason fails', state(rows, B) == ['FAIL'], rows)
        rows = run(sequence='Siege', right_twist=math.pi / 2)
        expect('one-sided rotation warns', state(rows, S) == ['WARN'], rows)
        rows = run(sequence='Morph', generic=True, right_end=(0, 0, 0))
        expect('generic bone names are paired by mirrored positions', state(rows, S) == ['WARN']
               and any('Bone_001/Bone_002' in m for _, _, m in rows), rows)
        for seq in ('Unburrow', 'Transform', 'Uproot', 'Land', 'LiftOff'):
            rows = run(sequence=seq, right_twist=math.pi / 2)
            expect(seq + ' asymmetry warns', state(rows, S) == ['WARN'], rows)
        for seq in ('Attack', 'Walk', 'Death', 'Attack Burrow'):
            rows = run(sequence=seq, right_twist=math.pi / 2)
            expect(seq + ' is not treated as a mode switch', not rows, rows)

        make(io, path, right_end=(0, 0, 0))
        output = streamio.StringIO()
        with contextlib.redirect_stdout(output):
            rc = P.main([path, '--unit'])
        expect('portrait_check --unit reports pose warnings', S in output.getvalue() and B in output.getvalue(), output.getvalue())
        with contextlib.redirect_stdout(streamio.StringIO()) as buf:
            rc = U.main([path, '--json'])
        expect('standalone warnings do not block', rc == 0 and any(
            c['status'] == 'WARN' for c in json.loads(buf.getvalue())[0]['checks']), buf.getvalue())
        selftest_portrait._write_real_portrait(io, path, [('Stand', 0)], [('Body', 0, 1)])
        rows = U.run(io, path)
        expect('minimal model without mode switches adds no findings', rows == [], rows)
        make(io, path)
        sl = io.M3SectionList.load(path)
        model = sl[sl[0][0].model][0]
        group = sl[model.sequence_transformation_groups][1]
        sl[group.stc_indices].content = (99,)
        rows = U.run(io, path, sl=sl, model=model)
        expect('missing animation collection fails', len(rows) == 1 and rows[0][0] == 'FAIL'
               and 'missing transformation collection' in rows[0][2], rows)

    print('%d/%d passed' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
