#!/usr/bin/env python3
"""Measure terrain and layout of local StarCraft II maps (archives or unpacked folders) for docs/terrain/.

  python3 tools/sc2/measure_maps.py external/maps/*.SC2Map --json data/ladder_measurements.json [--render docs/terrain/img]

Only numbers and own renders are written; the maps themselves stay local (never commit them).
"""
import os, sys, json, math, argparse, statistics
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import numpy as np
from sc2forge import reader, analysis as A

def units_of(m):
    out = []
    for o in m.objects():
        pos = [float(v) for v in o.get('Position', '0,0,0').split(',')]
        t = o.get('UnitType') or o.get('Type') or ''
        out.append({'kind': o.tag, 'type': t, 'x': pos[0], 'y': pos[1], 'z': pos[2], 'player': int(o.get('Player', 0))})
    return out

def measure(path):
    m = reader.read_map(path); mi = m.mapinfo()
    W, H = mi['width'], mi['height']; L, R = mi['playable'][0], mi['playable'][2]; B, T = mi['playable'][1], mi['playable'][3]
    lv, hg = m.heightmap(); cl = A.cell_levels(lv)
    play = np.zeros((H, W), bool); play[B:T, L:R] = True
    cells = int(play.sum())
    lvl_share = {int(k): round(float(((cl == k) & play).sum()) / cells, 4) for k in np.unique(cl[play])}
    walk_lv = {k: v for k, v in lvl_share.items() if k >= 1 and v >= 0.02}
    objs = units_of(m)
    units = [o for o in objs if o['kind'] == 'ObjectUnit']; doods = [o for o in objs if o['kind'] == 'ObjectDoodad']
    starts = [(o['x'], o['y']) for o in objs if o['kind'] == 'ObjectPoint' and o['type'] == 'StartLoc']
    res = [u for u in units if A.is_mineral(u['type']) or A.is_geyser(u['type'])]
    walk = A.block_footprints(A.walkable(lv, hg), res); walk &= play
    clusters = A.cluster_resources(res)
    bases = []
    for c in clusters:
        mins = [u for u in c if A.is_mineral(u['type'])]; gys = [u for u in c if A.is_geyser(u['type'])]
        cx = np.mean([u['x'] for u in c]); cy = np.mean([u['y'] for u in c])
        st = min(starts, key=lambda s: math.hypot(s[0]-cx, s[1]-cy)) if starts else None
        hall = st if st and math.hypot(st[0]-cx, st[1]-cy) < 12 else A.hall_spot(c, walk)
        b = {'minerals': len(mins), 'geysers': len(gys), 'start': bool(st and hall == st), 'hall': hall,
             'mineral_types': sorted({u['type'] for u in mins}),
             'rich': any('Rich' in u['type'] or 'Purifier' in u['type'] for u in mins)}
        if hall:
            b['mineral_dist'] = sorted(round(math.hypot(u['x']-hall[0], u['y']-hall[1]), 2) for u in mins)
            b['geyser_dist'] = sorted(round(math.hypot(u['x']-hall[0], u['y']-hall[1]), 2) for u in gys)
            b['mineral_offsets'] = sorted((round(u['x']-hall[0], 1), round(u['y']-hall[1], 1)) for u in mins)
            b['geyser_offsets'] = sorted((round(u['x']-hall[0], 1), round(u['y']-hall[1], 1)) for u in gys)
            xi, yi = int(hall[0]), int(hall[1]); b['level'] = int(cl[yi, xi])
        bases.append(b)
    # natural/third per start: nearest bases by ground distance
    rush = None; nat = []
    if len(starts) >= 2:
        rush = A.path_distance(walk, starts[0], starts[1])
    for s in starts:
        others = [b for b in bases if b['hall'] and not b['start']]
        ds = sorted(((A.path_distance(walk, s, b['hall']) or 1e9, b) for b in others), key=lambda t: t[0]) if others else []
        ds = [d for d in ds if d[0] < 1e9]
        if ds:
            nat.append({'natural': round(ds[0][0], 1), 'third': round(ds[1][0], 1) if len(ds) > 1 else None,
                        'main_level': next((b['level'] for b in bases if b['start'] and b['hall'] and math.hypot(b['hall'][0]-s[0], b['hall'][1]-s[1]) < 1), None),
                        'natural_level': ds[0][1].get('level')})
    fh = hg[B:T+1, L:R+1]
    pts = [b['hall'] for b in bases if b['hall']]
    return {'map': os.path.basename(path.rstrip('/')).replace('.SC2Map', ''), 'size': [W, H], 'playable': mi['playable'],
            'playable_cells': cells, 'playable_share': round(cells / (W*H), 3), 'tileset_lighting': mi['lighting'],
            'level_share': lvl_share, 'walkable_levels': len(walk_lv), 'largest_level_share': max(walk_lv.values()) if walk_lv else 1.0,
            'unwalkable_share_in_playable': round(1 - float(walk.sum()) / cells, 3),
            'ramps': len(m.ramps()), 'cliff_cells_occupied': len(m.cliff_cells()),
            'height_std': round(float(fh.std()), 3), 'doodads': len(doods), 'doodads_per_100_cells': round(100*len(doods)/cells, 2),
            'doodad_types': len({d['type'] for d in doods}),
            'textures': sum(1 for t in __import__('re').findall(r'<texture i="\d+" name="([^"]*)"', m.terrain_xml()) if t),
            'starts': len(starts), 'bases': len(bases), 'bases_detail': bases,
            'towers': sum(A.is_tower(u['type']) for u in units), 'rocks': sum(u['type'].startswith('Destructible') for u in units),
            'rush_distance': round(rush, 1) if rush else None, 'per_start': nat,
            'symmetry': A.symmetry(pts, L + R, B + T) if pts else 'none'}

def summarize(rows):
    def band(key, f=lambda r, k: r[k]):
        v = [f(r, key) for r in rows if f(r, key) is not None]
        return {'min': min(v), 'p10': round(float(np.percentile(v, 10)), 3), 'median': round(statistics.median(v), 3),
                'p90': round(float(np.percentile(v, 90)), 3), 'max': max(v), 'n': len(v)} if v else None
    md = [d for r in rows for b in r['bases_detail'] if b.get('mineral_dist') for d in b['mineral_dist']]
    gd = [d for r in rows for b in r['bases_detail'] if b.get('geyser_dist') for d in b['geyser_dist']]
    s = {k: band(k) for k in ('playable_cells', 'walkable_levels', 'largest_level_share', 'unwalkable_share_in_playable', 'ramps',
                              'height_std', 'doodads_per_100_cells', 'doodad_types', 'textures', 'bases', 'towers', 'rocks', 'rush_distance')}
    s['width'] = band(0, lambda r, k: r['size'][0]); s['height'] = band(0, lambda r, k: r['size'][1])
    s['natural_distance'] = band(0, lambda r, k: min((p['natural'] for p in r['per_start']), default=None))
    s['third_distance'] = band(0, lambda r, k: min((p['third'] for p in r['per_start'] if p['third']), default=None))
    s['mineral_dist'] = {'min': min(md), 'p5': round(float(np.percentile(md, 5)), 2), 'median': round(statistics.median(md), 2), 'p95': round(float(np.percentile(md, 95)), 2), 'max': max(md)}
    s['geyser_dist'] = {'min': min(gd), 'p5': round(float(np.percentile(gd, 5)), 2), 'median': round(statistics.median(gd), 2), 'p95': round(float(np.percentile(gd, 95)), 2), 'max': max(gd)}
    s['standard_bases_share'] = round(sum(1 for r in rows for b in r['bases_detail'] if b['minerals'] == 8 and b['geysers'] == 2) / max(1, sum(len(r['bases_detail']) for r in rows)), 3)
    s['symmetry'] = {k: sum(r['symmetry'] == k for r in rows) for k in {r['symmetry'] for r in rows}}
    s['main_higher_than_natural'] = sum(1 for r in rows for p in r['per_start'] if p['main_level'] and p['natural_level'] and p['main_level'] > p['natural_level'])
    s['starts_measured'] = sum(len(r['per_start']) for r in rows)
    return s

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('maps', nargs='+'); ap.add_argument('--json'); ap.add_argument('--render')
    a = ap.parse_args(); rows = []
    for p in a.maps:
        try: r = measure(p); rows.append(r); print('%-26s %sx%s lv=%d big=%.2f ramps=%d bases=%d rush=%s sym=%s' % (r['map'], r['size'][0], r['size'][1], r['walkable_levels'], r['largest_level_share'], r['ramps'], r['bases'], r['rush_distance'], r['symmetry']))
        except Exception as e: print('ERR', p, e)
        if a.render:
            from sc2forge import render
            render.render_map(reader.read_map(p), os.path.join(a.render, os.path.basename(p.rstrip('/')).replace('.SC2Map', '') + '.png'))
    out = {'source': 'Blizzard ladder maps measured locally with tools/sc2/measure_maps.py (maps not included)', 'maps': rows, 'summary': summarize(rows)}
    if a.json: json.dump(out, open(a.json, 'w'), indent=1)
    print(json.dumps(out['summary'], indent=1))

if __name__ == '__main__': main()
