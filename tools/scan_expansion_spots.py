"""Offline solver for AI expansion town-hall spots at resource bases (GEN-AI-25).

  python3 tools/scan_expansion_spots.py map.SC2Map [--json] [--home X Y] [--spot X Y ...] [--check-starts]

The map may also be an unpacked component folder. --spot validates existing or planned town-hall positions against
the nearest base on the same cliff level. --check-starts validates every start location the same way.
Static approximation: doodads and live units are not considered; the engine makes the final placement decision.
Exit code 1 when a checked position is invalid.
"""
import argparse, collections, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, 'lib'), os.path.join(HERE, 'checks')):
    if p not in sys.path: sys.path.insert(0, p)
from sc2forge import analysis as A
from sc2forge.reader import read_map

HALL = 5
GAP_MIN = 2.75
GAP_MAX = 4.5
LINK = 9.0
HALL_TYPES = {'Hatchery', 'Lair', 'Hive', 'CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Nexus'}


def footprint(r):
    return (3.0, 3.0) if r.get('gas') else (2.0, 1.0)


def rect_gap(c, r, hall=HALL):
    """Distance between the edges of the town-hall footprint and the resource footprint."""
    fx, fy = footprint(r)
    dx = max(0.0, abs(c[0] - r['x']) - hall / 2.0 - fx / 2.0)
    dy = max(0.0, abs(c[1] - r['y']) - hall / 2.0 - fy / 2.0)
    return math.hypot(dx, dy)


def cluster_bases(resources, link=LINK, min_minerals=4):
    """Group nearby minerals and geysers into bases; small mineral decorations are ignored."""
    n = len(resources)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if math.hypot(resources[i]['x'] - resources[j]['x'], resources[i]['y'] - resources[j]['y']) <= link:
                a, b = root(i), root(j)
                if a != b: parent[max(a, b)] = min(a, b)
    groups = collections.OrderedDict()
    for i in range(n):
        groups.setdefault(root(i), []).append(resources[i])
    bases = []
    for g in groups.values():
        if sum(not r.get('gas') for r in g) < min_minerals: continue
        counts = collections.Counter(int(r['lvl']) for r in g)
        level = min(counts, key=lambda lv: (-counts[lv], lv))
        bases.append(dict(res=g, level=level, cx=sum(r['x'] for r in g) / len(g),
                          cy=sum(r['y'] for r in g) / len(g)))
    bases.sort(key=lambda b: (-b['cy'], b['cx']))
    return bases


class Terrain:
    def __init__(self, levels, walk, blockers=()):
        self.levels = np.asarray(levels)
        self.walk = np.asarray(walk, dtype=bool)
        if self.levels.shape != self.walk.shape or self.levels.ndim != 2:
            raise ValueError('levels and walk must be equally sized two-dimensional arrays')
        self.H, self.W = self.levels.shape
        self.blockers = list(blockers)   # (x, y, width, height)

    def footprint_result(self, c, level, resources=(), hall=HALL):
        x0 = int(math.floor(c[0] - hall / 2.0 + 1e-6))
        y0 = int(math.floor(c[1] - hall / 2.0 + 1e-6))
        if x0 < 0 or y0 < 0 or x0 + hall > self.W or y0 + hall > self.H:
            return 'off map'
        if (self.levels[y0:y0 + hall, x0:x0 + hall] != level).any():
            return 'different cliff level'
        if not self.walk[y0:y0 + hall, x0:x0 + hall].all():
            return 'unwalkable or cliff'
        for r in resources:
            fx, fy = footprint(r)
            if abs(c[0] - r['x']) < (hall + fx) / 2.0 - 1e-6 and abs(c[1] - r['y']) < (hall + fy) / 2.0 - 1e-6:
                return 'resource overlap'
        for bx, by, bw, bh in self.blockers:
            if abs(c[0] - bx) < (hall + bw) / 2.0 - 1e-6 and abs(c[1] - by) < (hall + bh) / 2.0 - 1e-6:
                return 'blocked'
        return None


def measure(c, base, hall=HALL):
    d = [math.hypot(c[0] - r['x'], c[1] - r['y']) for r in base['res']]
    gaps = [rect_gap(c, r, hall) for r in base['res']]
    return dict(position=[float(c[0]), float(c[1])], min_gap=round(min(gaps), 3),
                min_distance=round(min(d), 3), max_distance=round(max(d), 3),
                sum_distance=round(sum(d), 3))


def solve(base, terrain, resources=None, hall=HALL, gap_min=GAP_MIN, gap_max=GAP_MAX):
    """Best aligned town-hall centre: minimize the largest distance to any resource of this base."""
    if not isinstance(hall, int) or hall <= 0:
        raise ValueError('hall footprint must be a positive integer')
    g = base['res']
    if not g: return None
    resources = g if resources is None else resources
    offset = 0.5 if hall % 2 else 0.0
    xs = np.arange(math.floor(min(r['x'] for r in g) - 12), math.ceil(max(r['x'] for r in g) + 12) + 1) + offset
    ys = np.arange(math.floor(min(r['y'] for r in g) - 12), math.ceil(max(r['y'] for r in g) + 12) + 1) + offset
    xx, yy = np.meshgrid(xs, ys)
    cx = xx.ravel(); cy = yy.ravel()
    mins = np.full(cx.shape, np.inf)
    maxs = np.zeros(cx.shape)
    sums = np.zeros(cx.shape)
    for r in g:
        fx, fy = footprint(r)
        dx = np.maximum(0.0, np.abs(cx - r['x']) - hall / 2.0 - fx / 2.0)
        dy = np.maximum(0.0, np.abs(cy - r['y']) - hall / 2.0 - fy / 2.0)
        mins = np.minimum(mins, np.hypot(dx, dy))
        d = np.hypot(cx - r['x'], cy - r['y'])
        maxs = np.maximum(maxs, d)
        sums += d
    idx = np.nonzero((mins >= gap_min - 1e-6) & (mins <= gap_max + 1e-6))[0]
    order = sorted(idx.tolist(), key=lambda i: (round(float(maxs[i]), 6), round(float(sums[i]), 6),
                                               float(cx[i]), float(cy[i])))
    for i in order:
        c = (float(cx[i]), float(cy[i]))
        if terrain.footprint_result(c, base['level'], resources, hall) is None:
            return measure(c, base, hall)
    return None


def occupants(base, halls, terrain, reach=12.0):
    out = []
    for h in halls:
        x, y = int(math.floor(h[0])), int(math.floor(h[1]))
        if not (0 <= x < terrain.W and 0 <= y < terrain.H): continue
        if int(terrain.levels[y, x]) != base['level']: continue
        if any(math.hypot(h[0] - r['x'], h[1] - r['y']) <= reach for r in base['res']):
            out.append([float(h[0]), float(h[1])])
    return out


def select_next(report, home):
    """Nearest free base with a valid spot, skipping occupied and unusable bases."""
    ordered = sorted(report, key=lambda b: math.hypot(b['center'][0] - home[0], b['center'][1] - home[1]))
    skipped = []
    for b in ordered:
        if b['occupied']:
            skipped.append(dict(base=b['base'], reason='occupied'))
        elif b['spot'] is None:
            skipped.append(dict(base=b['base'], reason='no valid spot'))
        else:
            return dict(base=b['base'], position=b['spot']['position'], skipped=skipped)
    return dict(base=None, position=None, skipped=skipped)


def validate(c, bases, terrain, resources, hall=HALL):
    """Check one position against the bases around it."""
    nearby = []
    for i, b in enumerate(bases, 1):
        if any(math.hypot(c[0] - r['x'], c[1] - r['y']) <= 16.0 for r in b['res']):
            nearby.append((math.hypot(c[0] - b['cx'], c[1] - b['cy']), i, b))
    x, y = int(math.floor(c[0])), int(math.floor(c[1]))
    if 0 <= x < terrain.W and 0 <= y < terrain.H:
        level = int(terrain.levels[y, x])
        nearby.sort(key=lambda t: (t[2]['level'] != level, t[0]))
    else:
        nearby.sort(key=lambda t: t[0])
    if not nearby:
        return dict(position=[float(c[0]), float(c[1])], base=None, valid=False, reason='no nearby base')
    errors = []
    for _, i, b in nearby:
        reason = terrain.footprint_result(c, b['level'], resources, hall)
        m = measure(c, b, hall)
        if reason is None and m['min_gap'] < GAP_MIN - 1e-6: reason = 'too close to resources'
        if reason is None and m['min_gap'] > GAP_MAX: reason = 'too far from resources'
        if reason is None:
            m.update(base=i, valid=True, reason='ok')
            return m
        errors.append((i, reason))
    return dict(position=[float(c[0]), float(c[1])], base=errors[0][0], valid=False, reason=errors[0][1])


def load(path, min_minerals=4):
    from checks_ai_expansion import catalogs
    m = read_map(path)
    levels, height = m.heightmap()
    cl = A.cell_levels(levels)
    walk = A.walkable(levels, height).copy()
    H, W = cl.shape
    pnp = m.get('CellAttribute_Pnp')
    try:
        info = m.mapinfo()
        if pnp is not None and info['width'] == W and info['height'] == H and len(pnp) >= 4 + W * H:
            walk &= np.frombuffer(pnp[4:4 + W * H], dtype=np.uint8).reshape(H, W) == 0
    except Exception:
        pass
    halls_types, custom_resources, _ = catalogs({k: v for k, v in m.files.items()})
    hall_types = HALL_TYPES | halls_types
    resources = []; halls = []; starts = []
    for o in m.objects():
        pos = o.get('Position')
        if not pos: continue
        x, y = [float(v) for v in pos.split(',')[:2]]
        if o.tag == 'ObjectPoint' and o.get('Type') == 'StartLoc':
            starts.append((x, y))
        if o.tag != 'ObjectUnit': continue
        t = o.get('UnitType') or ''
        ix, iy = int(math.floor(x)), int(math.floor(y))
        gas = A.is_geyser(t) or t in ('Extractor', 'Refinery', 'Assimilator')
        custom_gas = t in custom_resources and 'geyser' in parent_chain(m.files, t)
        gas = gas or custom_gas
        if (A.is_mineral(t) or gas or t in custom_resources) and 0 <= ix < W and 0 <= iy < H:
            amount = o.get('Resources')
            resources.append(dict(x=x, y=y, gas=gas, lvl=int(cl[iy, ix])))
        elif t in hall_types:
            halls.append((x, y))
    terrain = Terrain(cl, walk)
    return dict(terrain=terrain, resources=resources, bases=cluster_bases(resources, min_minerals=min_minerals),
                halls=halls, starts=starts)


def parent_chain(files, uid):
    import xml.etree.ElementTree as ET
    parents = {}
    for name, data in files.items():
        if name.replace('/', '\\').lower().endswith('unitdata.xml'):
            try:
                for e in ET.fromstring(data):
                    if e.get('id') and e.get('parent'): parents[e.get('id')] = e.get('parent')
            except ET.ParseError:
                pass
    chain = []
    while uid and uid not in chain:
        chain.append(uid); uid = parents.get(uid)
    return ' '.join(chain).lower()


def analyze(path, home=None, spots=(), check_starts=False, hall=HALL, min_minerals=4):
    data = load(path, min_minerals=min_minerals)
    terrain, bases, resources = data['terrain'], data['bases'], data['resources']
    report = []
    occupied_points = list(data['halls']) + list(data['starts'])
    for i, b in enumerate(bases, 1):
        occ = occupants(b, occupied_points, terrain)
        if occ:
            # Report the intended spot of an occupied base for comparison.
            spot = solve(b, terrain, resources, hall=hall)
        else:
            blockers = terrain.blockers + [(h[0], h[1], float(hall), float(hall)) for h in occupied_points]
            spot = solve(b, Terrain(terrain.levels, terrain.walk, blockers), resources, hall=hall)
        report.append(dict(base=i, center=[round(b['cx'], 2), round(b['cy'], 2)], level=b['level'],
                           minerals=sum(not r.get('gas') for r in b['res']),
                           geysers=sum(bool(r.get('gas')) for r in b['res']),
                           occupied=bool(occ), occupants=occ, spot=spot))
    checked = [validate(tuple(p), bases, terrain, resources, hall) for p in spots]
    if check_starts:
        checked += [validate(p, bases, terrain, resources, hall) for p in data['starts']]
    result = dict(bases=report, checked=checked)
    if home is not None: result['next'] = select_next(report, home)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog='\n'.join(__doc__.split('\n')[2:]),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('map')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--home', nargs=2, type=float, metavar=('X', 'Y'))
    ap.add_argument('--spot', nargs=2, type=float, action='append', default=[], metavar=('X', 'Y'))
    ap.add_argument('--check-starts', action='store_true')
    ap.add_argument('--hall-size', type=int, default=HALL)
    ap.add_argument('--min-minerals', type=int, default=4)
    a = ap.parse_args(argv)
    r = analyze(a.map, a.home, a.spot, a.check_starts, a.hall_size, a.min_minerals)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        for b in r['bases']:
            s = b['spot']
            state = 'occupied' if b['occupied'] else 'free'
            if s:
                detail = 'spot (%.1f, %.1f), gap %.2f, resource distances %.2f-%.2f' % (
                    s['position'][0], s['position'][1], s['min_gap'], s['min_distance'], s['max_distance'])
            else:
                detail = 'no valid spot'
            print('base %d: level %d, %d minerals, %d geysers, %s, %s' % (
                b['base'], b['level'], b['minerals'], b['geysers'], state, detail))
        if 'next' in r:
            n = r['next']
            print('next: ' + ('none' if n['base'] is None else 'base %d at (%.1f, %.1f)' % (
                n['base'], n['position'][0], n['position'][1])))
        for c in r['checked']:
            print('%s (%.1f, %.1f): %s' % ('PASS' if c['valid'] else 'FAIL', c['position'][0], c['position'][1], c['reason']))
        print('Static approximation only; verify placement in game.')
    return 1 if any(not c['valid'] for c in r['checked']) else 0


if __name__ == '__main__':
    sys.exit(main())
