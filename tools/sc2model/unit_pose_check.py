#!/usr/bin/env python3
"""Warnings for visible burrow poses and left/right symmetry of StarCraft II unit mode-switch animations."""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BURROW_RULE = 'GEN-MODEL-BURROW-01'
SYMMETRY_RULE = 'GEN-MODEL-SYMMETRY-01'
ANIM_TYPES = ['sdev', 'sd2v', 'sd3v', 'sd4q', 'sdcc', 'sdr3', 'sdu8', 'sds6', 'sdu6', 'sds3', 'sdu3', 'sdfg', 'sdmb']
MODE_WORDS = {'burrow', 'burrowed', 'unburrow', 'siege', 'sieged', 'unsiege', 'morph', 'morphing',
              'transform', 'transformed', 'uproot', 'uprooted', 'root', 'rooted', 'land', 'landing',
              'liftoff', 'lift', 'deploy', 'deployed', 'undeploy', 'alternate', 'lower', 'lowered', 'raise'}
EXCLUDE_WORDS = {'death', 'attack', 'walk', 'run', 'spell', 'decay', 'portrait', 'talk'}
POSITION_TOLERANCE = 0.05
ORIENTATION_TOLERANCE = 0.35


def tokens(name):
    return [t.lower() for t in re.findall('[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+', name or '')]


def mode_sequence(name):
    ts = tokens(name)
    if any(t in EXCLUDE_WORDS for t in ts):
        return False
    for a, b in zip(ts, ts[1:]):
        if (a, b) in {('stand', 'left'), ('stand', 'right')}:
            return False
    return any(t in MODE_WORDS for t in ts)


def side_key(name):
    parts = re.findall('[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+', name or '')
    sides = []
    out = []
    for p in parts:
        low = p.lower()
        if low in ('l', 'left', 'lft', 'lt'):
            sides.append('L')
            out.append('#')
        elif low in ('r', 'right', 'rt'):
            sides.append('R')
            out.append('#')
        else:
            out.append(low)
    if len(sides) == 1:
        return sides[0], '_'.join(out)
    return None, None


class Poses:
    def __init__(self, io, path=None, sl=None, model=None):
        import numpy as np
        import facing_check as F
        self.np, self.F = np, F
        if sl is None:
            sl = io.M3SectionList.load(path)
        self.sl = sl
        self.model = sl[sl[0][0].model][0] if model is None else model

        # Reuse the existing skinner with the already loaded sections.
        class Loaded:
            pass

        class Loader:
            @staticmethod
            def load(_):
                return sl

        class IO:
            M3SectionList = Loader
            M3StructureDescription = io.M3StructureDescription

        self.mesh = F.M3Model(IO, path or '')
        # Vertex bone indices address the lookup table of their own mesh region.
        mesh = self.mesh
        divisions = list(self.entries(self.model.divisions))
        if divisions and len(mesh.pos) and len(mesh.vidx):
            raw = bytes(bytearray(mesh.sl[self.model.vertices].content))
            desc = io.M3StructureDescription.get_vertex_description(self.model.vertex_flags)
            lookup = list(self.entries(self.model.bone_lookup))
            for region in self.entries(divisions[0].regions):
                first = int(region.first_vertex_index)
                offset = int(region.first_bone_lookup_index)
                for vi in range(first, min(first + int(region.vertex_count), len(mesh.pos))):
                    v = desc.instance(raw, vi * desc.size)
                    for k in range(4):
                        if mesh.weights[vi, k] > 0 and hasattr(v, 'lookup%d' % k):
                            idx = offset + int(getattr(v, 'lookup%d' % k))
                            if idx >= len(lookup) or int(lookup[idx]) >= len(mesh.bones):
                                raise ValueError('vertex %d refers to a missing bone' % vi)
                            mesh.vidx[vi, k] = int(lookup[idx])
            sums = mesh.weights.sum(axis=1)
            valid = sums > 0
            mesh.weights[valid] /= sums[valid, None]

        self.collections = []
        colls = list(self.entries(self.model.sequence_transformation_collections))
        groups = list(self.entries(self.model.sequence_transformation_groups))
        seqs = list(self.entries(self.model.sequences))
        if len(groups) != len(seqs):
            raise ValueError('sequence_transformation_groups has %d entries for %d sequences' % (len(groups), len(seqs)))
        for i, g in enumerate(groups):
            ids = [int(x) for x in self.entries(g.stc_indices)]
            if any(x < 0 or x >= len(colls) for x in ids):
                raise ValueError('sequence %s refers to a missing transformation collection' % self.mesh.sequences[i])
            self.collections.append([colls[x] for x in ids])

    def entries(self, ref):
        if ref is None:
            return []
        if hasattr(ref, 'entries') and not ref.entries:
            return []
        return self.sl[ref]

    def world(self, seq_index, fraction):
        np, F = self.np, self.F
        table = {}
        for coll in self.collections[seq_index]:
            for aid, ref in zip(self.entries(coll.anim_ids), self.entries(coll.anim_refs)):
                table.setdefault(int(aid), (coll, int(ref)))
        s = list(self.entries(self.model.sequences))[seq_index]
        t = s.anim_ms_start + (s.anim_ms_end - s.anim_ms_start) * fraction

        def value(anim):
            default = anim.default
            dv = np.array([getattr(default, c) for c in 'xyzw' if hasattr(default, c)], dtype=float)
            hit = table.get(int(anim.header.id))
            if hit is None:
                return dv
            coll, ref = hit
            kind = ref >> 16
            if kind >= len(ANIM_TYPES):
                raise ValueError('unknown animation track type %d' % kind)
            sd = self.entries(getattr(coll, ANIM_TYPES[kind]))[ref & 0xffff]
            frames = list(self.entries(sd.frames))
            keys = [np.array([getattr(k, c) for c in 'xyzw' if hasattr(k, c)], dtype=float)
                    for k in self.entries(sd.keys)]
            if not frames or not keys:
                return dv
            return F._interp(frames, keys, t, ANIM_TYPES[kind] == 'sd4q')

        bones = self.mesh.bones
        local = [F._trs(value(b.location), value(b.rotation), value(b.scale)) for b in bones]
        out = [None] * len(bones)

        def get(i, chain):
            if out[i] is not None:
                return out[i]
            if i in chain:
                raise ValueError('cycle in bone hierarchy at %s' % self.mesh.bone_names[i])
            p = int(self.mesh.parent[i])
            out[i] = local[i] if p < 0 or p >= len(bones) else local[i] @ get(p, chain | {i})
            return out[i]

        return [get(i, frozenset()) for i in range(len(bones))]

    def skin(self, world):
        np = self.np
        m = self.mesh
        if not len(m.pos):
            return np.zeros((0, 3))
        transforms = np.array([m.inv_bind[i] @ world[i] for i in range(len(world))])
        points = np.hstack([m.pos, np.ones((len(m.pos), 1))])
        out = np.zeros_like(m.pos)
        for k in range(4):
            w = m.weights[:, k]
            selected = transforms[m.vidx[:, k]]
            # Row vectors: [x, y, z, 1] multiplied by the bone's skinning matrix.
            transformed = np.einsum('ni,nij->nj', points, selected)
            out += w[:, None] * transformed[:, :3]
        return out


def rest_worlds(poses):
    """World transforms of the bones' initial values, independent of inverse-bind data."""
    np, F = poses.np, poses.F
    mesh = poses.mesh
    out = [None] * len(mesh.bones)

    def vec(a):
        return np.array([getattr(a.default, c) for c in 'xyzw' if hasattr(a.default, c)], dtype=float)

    def get(i, chain=frozenset()):
        if out[i] is None:
            if i in chain:
                raise ValueError('cycle in bone hierarchy')
            b = mesh.bones[i]
            local = F._trs(vec(b.location), vec(b.rotation), vec(b.scale))
            p = int(mesh.parent[i])
            out[i] = local if p < 0 or p >= len(mesh.bones) else local @ get(p, chain | {i})
        return out[i]
    return [get(i) for i in range(len(mesh.bones))]


def size_of(poses, rest):
    np = poses.np
    pts = poses.mesh.pos
    if not len(pts):
        pts = np.array([r[3, :3] for r in rest]) if rest else np.zeros((0, 3))
    if not len(pts):
        return 1.0
    size = float(np.max(pts.max(axis=0) - pts.min(axis=0)))
    return size if size > 1e-8 else 1.0


def relevant_bones(mesh):
    used = set()
    for ids, ws in zip(mesh.vidx, mesh.weights):
        for i, w in zip(ids, ws):
            if w > 0 and 0 <= int(i) < len(mesh.bones):
                used.add(int(i))
    for i in list(used):
        p = int(mesh.parent[i])
        seen = set()
        while 0 <= p < len(mesh.bones) and p not in seen:
            seen.add(p)
            used.add(p)
            p = int(mesh.parent[p])
    if not len(mesh.pos):
        used = set(range(len(mesh.bones)))
    return {i for i in used if not mesh.bone_names[i].lower().startswith(('ref_', 'hittest', 'vol_'))}


def mirror_pairs(poses, rest, size):
    """Pair bones by left/right names, then by mirrored initial positions for generic bone names."""
    np = poses.np
    mesh = poses.mesh
    ids = sorted(relevant_bones(mesh))
    mirror = np.array([-1.0, 1.0, 1.0])
    pairs, used = [], set()
    left, right = {}, {}
    sides = {}
    for i in ids:
        side, key = side_key(mesh.bone_names[i])
        sides[i] = side
        if side == 'L':
            left.setdefault(key, []).append(i)
        elif side == 'R':
            right.setdefault(key, []).append(i)
    for key, ls in left.items():
        rs = right.get(key, [])
        if len(ls) == 1 and len(rs) == 1:
            pairs.append((ls[0], rs[0]))
            used.update((ls[0], rs[0]))

    # Generic names such as Bone_012 carry no side. Match only unambiguous mirrored initial positions.
    candidates = []
    generic = [i for i in ids if i not in used and sides[i] is None]
    for i in generic:
        a = rest[i][3, :3]
        if a[0] <= size * 0.01:
            continue
        for j in generic:
            b = rest[j][3, :3]
            if b[0] >= -size * 0.01:
                continue
            d = float(np.linalg.norm(a * mirror - b))
            if d <= size * 0.015:
                candidates.append((d, i, j))
    for d, i, j in sorted(candidates):
        if i not in used and j not in used:
            pairs.append((i, j))
            used.update((i, j))
    return sorted(pairs)


def pair_error(np, i, j, rest, world, size):
    mirror = np.diag([-1.0, 1.0, 1.0])
    a, b = world[i][3, :3], world[j][3, :3]
    pos = float(np.linalg.norm(a * np.array([-1.0, 1.0, 1.0]) - b)) / size
    try:
        da = np.linalg.inv(rest[i][:3, :3]) @ world[i][:3, :3]
        db = np.linalg.inv(rest[j][:3, :3]) @ world[j][:3, :3]
    except np.linalg.LinAlgError:
        return pos, float('inf')
    # A hidden part scaled to zero is still compared with its partner.
    orient = float(np.linalg.norm(mirror @ da @ mirror - db) / np.sqrt(3.0))
    return pos, orient


def allowed_pairs(entries):
    out = {}
    for e in entries or []:
        if '::' not in e:
            raise ValueError('asymmetry exception must be "<left bone>/<right bone> :: <specific reason>"')
        key, reason = [x.strip() for x in e.split('::', 1)]
        if '/' not in key or len(reason.split()) < 3 or not all(x.strip() for x in key.split('/', 1)):
            raise ValueError('asymmetry exception must be "<left bone>/<right bone> :: <specific reason>"')
        out[key] = reason
    return out


def check(poses, exceptions=None):
    np = poses.np
    mesh = poses.mesh
    exceptions = allowed_pairs(exceptions)
    rows = []
    for i, name in enumerate(mesh.sequences):
        ts = tokens(name)
        if len(ts) >= 2 and ts[0] == 'stand' and ts[1] in ('burrow', 'burrowed'):
            measurements = []
            for f in (0.0, 0.5, 1.0):
                pts = poses.skin(poses.world(i, f))
                if not len(pts):
                    continue
                frac = float(np.count_nonzero(pts[:, 2] > 0.0)) / len(pts)
                measurements.append((f, frac, float(pts[:, 2].max())))
            if not measurements:
                rows.append(('WARN', BURROW_RULE, '%s: no mesh vertices to measure' % name))
                continue
            bad = [m for m in measurements if m[1] <= 0.0 or m[1] > 0.5]
            if bad:
                f, frac, z = max(bad, key=lambda m: max(0.0 - m[1], abs(m[1] - 0.275)))
                why = 'completely hidden below the ground' if frac <= 0 else 'too much of the body remains above the ground'
                if frac == 0:
                    why = 'completely at or below the ground (z = 0)'
                rows.append(('WARN', BURROW_RULE,
                             '%s at %d%%: %.1f%% of vertices above z = 0, max z %.3f; %s. Aim for roughly 20-35%% above the ground '
                             '(stock reference: about +0.15 to +0.4), in one compact group'
                             % (name, round(f * 100), frac * 100, z, why)))
            else:
                fs = [m[1] * 100 for m in measurements]
                rows.append(('PASS', BURROW_RULE, '%s: %.1f-%.1f%% of vertices above z = 0, highest z %.3f'
                             % (name, min(fs), max(fs), max(m[2] for m in measurements))))

    burrows = [n for n in mesh.sequences if len(tokens(n)) >= 2 and tokens(n)[0] == 'stand'
               and tokens(n)[1] in ('burrow', 'burrowed')]
    if not burrows:
        fallback = [(i, 1.0) for i, n in enumerate(mesh.sequences) if n.strip().lower() == 'burrow']
        if not fallback:
            fallback = [(i, 0.0) for i, n in enumerate(mesh.sequences) if n.strip().lower() == 'unburrow']
        for i, f in fallback[:1]:
            name = mesh.sequences[i]
            pts = poses.skin(poses.world(i, f))
            if not len(pts):
                rows.append(('WARN', BURROW_RULE, '%s: no mesh vertices to measure' % name))
                continue
            frac = float(np.count_nonzero(pts[:, 2] > 0.0)) / len(pts)
            status = 'WARN' if frac <= 0.0 or frac > 0.5 else 'PASS'
            rows.append((status, BURROW_RULE,
                         '%s at %d%%: %.1f-%.1f%% of vertices above z = 0, highest z %.3f; burrowed endpoint used because '
                         'the model has no Stand Burrow sequence' % (name, round(f * 100), frac * 100, frac * 100,
                                                                     float(pts[:, 2].max()))))

    modes = [i for i, n in enumerate(mesh.sequences) if mode_sequence(n)]
    if not modes:
        return rows
    rest = rest_worlds(poses)
    size = size_of(poses, rest)
    pairs = mirror_pairs(poses, rest, size)
    if not pairs:
        rows.append(('INFO', SYMMETRY_RULE,
                     'no mirrored bone pairs found; review mode-switch sequences in front and top-down renders'))
        return rows
    for si in modes:
        name = mesh.sequences[si]
        worst = {}
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            world = poses.world(si, f)
            for i, j in pairs:
                pos, orient = pair_error(np, i, j, rest, world, size)
                score = max(pos / POSITION_TOLERANCE, orient / ORIENTATION_TOLERANCE)
                if not np.isfinite(score):
                    score = float('inf')
                if score > 1.0:
                    key = mesh.bone_names[i] + '/' + mesh.bone_names[j]
                    if key not in worst or score > worst[key][0]:
                        worst[key] = (score, f, pos, orient)
        allowed = {k: v for k, v in worst.items() if k in exceptions}
        bad = {k: v for k, v in worst.items() if k not in exceptions}
        if bad:
            ordered = sorted(bad.items(), key=lambda kv: -kv[1][0])
            details = '; '.join('%s at %d%% (position difference %.1f%% of model size, orientation difference %.2f)'
                                % (k, round(v[1] * 100), v[2] * 100, v[3]) for k, v in ordered[:6])
            more = '; and %d more pair(s)' % (len(ordered) - 6) if len(ordered) > 6 else ''
            rows.append(('WARN', SYMMETRY_RULE,
                         '%s: %d of %d mirrored bone pair(s) are asymmetric: %s%s. Mirror the animation, unless the design '
                         'explains the asymmetry (mutation, damage or a deliberately one-sided limb); document such an exception '
                         'in the design note' % (name, len(bad), len(pairs), details, more)))
        else:
            rows.append(('PASS', SYMMETRY_RULE, '%s: %d mirrored bone pair(s) checked, no undocumented asymmetry'
                         % (name, len(pairs))))
        for k in sorted(allowed):
            rows.append(('INFO', SYMMETRY_RULE, '%s: documented asymmetry %s :: %s' % (name, k, exceptions[k])))
    return rows


def run(io, path=None, sl=None, model=None, exceptions=None):
    try:
        allowed_pairs(exceptions)
        import m3common as C
        if sl is None:
            sl = io.M3SectionList.load(path)
        if model is None:
            model = sl[sl[0][0].model][0]
        seqref = model.sequences
        seqs = list(sl[seqref]) if getattr(seqref, 'entries', 1) else []
        names = [C.text(q.name, sl) for q in seqs]
        relevant = [n for n in names if mode_sequence(n) or n.strip().lower().startswith('stand burrow')]
        if not relevant:
            return []
        return check(Poses(io, path, sl, model), exceptions)
    except ImportError as ex:
        return [('FAIL', BURROW_RULE, 'unit pose check needs numpy: %s' % ex)]
    except Exception as ex:
        return [('FAIL', BURROW_RULE, 'unit pose check could not evaluate the model: %s: %s' % (type(ex).__name__, ex))]


def main(argv=None):
    import m3common as C
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('models', nargs='+')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--allow-asymmetry', action='append', default=[], metavar='LEFT/RIGHT :: REASON')
    C.add_m3studio_arg(ap)
    a = ap.parse_args(argv)
    io = C.load_io_m3(a.m3studio)
    rc = 0
    out = []
    for p in a.models:
        rows = run(io, p, exceptions=a.allow_asymmetry)
        rc = max(rc, int(any(s == 'FAIL' for s, _, _ in rows)))
        out.append({'file': p, 'checks': [{'status': s, 'rule': r, 'message': m} for s, r, m in rows]})
        if not a.json:
            print('FILE', p)
            for s, r, m in rows:
                print('  %-4s %s %s' % (s, r, m))
    if a.json:
        print(json.dumps(out, indent=2))
    return rc


if __name__ == '__main__':
    sys.exit(main())
