"""Playable outline, map edges, out-of-bounds dressing and mineral backing (docs/knowledge/sc2-map-edges.md).

Measurements behind every threshold are in docs/knowledge/sc2-map-edges.md and docs/knowledge/sc2-mineral-backing.md
(derived statistics of Blizzard campaign missions and ladder pool maps; no Blizzard map data is stored here).

Metrics work on the cliff-cell grid of t3Terrain.xml (2x2-cell blocks that carry cliff geometry), the only terrain data
every Blizzard campaign map ships with, so our maps are measured exactly like the references:
  outer region = cliff-free blocks connected to the map border; inner = the largest remaining component (holes filled).
"""
import json, math, os, re, random
import numpy as np
from scipy import ndimage as ndi

# ---------------------------------------------------------------- thresholds (derived, see docs/knowledge)
MIS_STRAIGHT_FAIL = 0.80      # Blizzard campaign max 0.75, p90 0.53
MIS_STRAIGHT_WARN = 0.53
MIS_FILL_WARN = 0.87          # Blizzard campaign fill of the bounding box p90 0.87
LAD_STRAIGHT_FAIL = 0.92      # Blizzard ladder maps with a cliff ring reach 0.88
LAD_FILL_FAIL = 0.90
RUN_BLOCKS = 8                # a "straight" boundary run is at least 8 blocks (16 cells) on one H/V/45-degree line
RING_MIN = 0.02               # outer share below this = no outer ring (some ladder maps): fall back to the lane check
OOB_HSTD_MIN = 0.8            # out-of-bounds height spread; Blizzard ladder flat cases only on space/platform maps
OOB_DOODADS_MIN = 1.8         # out-of-bounds doodads per 100 cells (richer than the Blizzard campaign median 1.36: sparse bands still read as empty); both height and dressing required, empty scenery fails
SPACE_TILESETS = ('Space', 'Starship', 'Platform', 'Blueshift', 'Orbital', 'Station', 'TheVoid', 'Char')
BACK_MIS_MAIN = 0.5           # every player main: at least half of the fields backed (campaign p10 0.50, median 1.00)
BACK_MIS_SHARE = 0.75         # missions: at least 75 % of bases with >= 0.5 (Blizzard campaign 91 %)
BACK_LAD_SHARE = 0.35         # ladder: WARN below 35 % of bases with >= 0.5 (pool 53 %, 7 of 25 maps below); FAIL at 0
EDGE_BAND = 3.0               # wall band: walkable cells within 3 cells of the outer unpathable region
CLUMP_LINK = 3.0              # large non-edge-set doodads closer than this form a clump
CLUMP_MAX = 4                 # more than 4 large non-edge doodads in one tight clump on the wall = FAIL (Blizzard pool max 4)
EDGE_TYPES_MIN = 5            # out-of-bounds + wall-band dressing: at least 5 types when >= 15 doodads
EDGE_TOP_SHARE = 0.60         # and no type above 60 % (Blizzard pool: up to 54 % besides force-field/curtain walls)

_EDGE = None
def edge_doodads():
    global _EDGE
    if _EDGE is None: _EDGE = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'edge_doodads.json')))
    return _EDGE
def is_edge_type(t):
    return t in edge_doodads()['types']
WALL_PIECES = ('Curtain', 'ForceField', 'Invisible', 'CliffDoodad', 'Cliff_Doodad')
def is_wall_piece(t):
    """Doodads made to sit on a map edge (curtains, force-field walls, cliff doodad sets): never a clump defect."""
    return any(w in t for w in WALL_PIECES)

# ---------------------------------------------------------------- outline metrics
def cliff_grid(xml):
    m = re.search(r'<heightMap[^>]*dim="(\d+) (\d+)', xml)
    if not m: return None
    dx, dy = int(m.group(1)), int(m.group(2)); cw, ch = (dx - 1) // 2, (dy - 1) // 2; g = np.zeros((ch, cw), bool)
    for i, _f in re.findall(r'<cc i="(\d+)" f="(\d+)"', xml):
        i = int(i)
        if i < cw * ch: g[i // cw, i % cw] = True
    return g

def _mark_runs(b, dy, dx, L):
    H, W = b.shape; out = np.zeros_like(b)
    if dy == 0: starts = [(y, 0) for y in range(H)]
    elif dx == 0: starts = [(0, x) for x in range(W)]
    elif dx == 1: starts = [(0, x) for x in range(W)] + [(y, 0) for y in range(1, H)]
    else: starts = [(0, x) for x in range(W)] + [(y, W - 1) for y in range(1, H)]
    for y0, x0 in starts:
        y, x = y0, x0; seg = []
        while 0 <= y < H and 0 <= x < W:
            if b[y, x]: seg.append((y, x))
            else:
                if len(seg) >= L:
                    for p in seg: out[p] = True
                seg = []
            y += dy; x += dx
        if len(seg) >= L:
            for p in seg: out[p] = True
    return out

def regions(g):
    """(outer, inner) bool masks on the block grid."""
    lab, _ = ndi.label(~g)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    outer = np.isin(lab, list(border)); inner = ndi.binary_fill_holes(~outer)
    l2, k = ndi.label(inner)
    if k == 0: return outer, inner
    sz = ndi.sum(inner, l2, range(1, k + 1)); inner = l2 == (1 + int(np.argmax(sz)))
    return outer, inner

def outline_metrics(g):
    """Shape of the playable outline: share of the map inside, fill of its bounding box, straightness (share of
    boundary blocks on straight H/V/45-degree runs of >= RUN_BLOCKS), solidity, outer share."""
    if g is None or not g.any(): return dict(share=1.0, fill_bbox=1.0, straight=1.0, solidity=1.0, outer_share=0.0)
    outer, inner = regions(g)
    ys, xs = np.nonzero(inner)
    if not len(xs): return dict(share=0.0, fill_bbox=0.0, straight=0.0, solidity=0.0, outer_share=float(outer.mean()))
    bbox = (xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1)
    b = inner & ~ndi.binary_erosion(inner); on = np.zeros_like(b)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)): on |= _mark_runs(b, dy, dx, RUN_BLOCKS)
    from scipy.spatial import ConvexHull
    try: sol = inner.sum() / max(ConvexHull(np.c_[xs, ys]).volume, 1)
    except Exception: sol = 1.0
    r = lambda v: round(float(v), 3)
    return dict(share=r(inner.mean()), fill_bbox=r(inner.sum() / bbox), straight=r(on[b].mean()), solidity=r(min(sol, 1.0)), outer_share=r(outer.mean()))

def outline_verdict(m, kind):
    """('FAIL'|'WARN'|'PASS', reason)."""
    if m['outer_share'] <= RING_MIN:
        if kind == 'mission': return 'FAIL', 'no outer cliff/void ring: the playable area runs to the map edge (all 48 measured Blizzard campaign missions have one)'
        return 'PASS', 'no outer ring (ladder; the lane check outline_shape judges this map)'
    if kind == 'mission':
        if m['straight'] > MIS_STRAIGHT_FAIL: return 'FAIL', 'outline is %.0f %% straight H/V/45-degree runs: a rectangle or octagon (Blizzard campaign median 17 %%, max 75 %%; limit %.0f %%)' % (100 * m['straight'], 100 * MIS_STRAIGHT_FAIL)
        if m['straight'] > MIS_STRAIGHT_WARN and m['fill_bbox'] > MIS_FILL_WARN: return 'WARN', 'outline is %.0f %% straight runs and fills %.0f %% of its bounding box (Blizzard p90 53 %% / 87 %%)' % (100 * m['straight'], 100 * m['fill_bbox'])
    else:
        if m['straight'] > LAD_STRAIGHT_FAIL and m['fill_bbox'] > LAD_FILL_FAIL: return 'FAIL', 'outline is %.0f %% straight runs and fills %.0f %% of its box: a plain rectangle (Blizzard pool max 88 %% / 95 %%)' % (100 * m['straight'], 100 * m['fill_bbox'])
    return 'PASS', 'organic outline: %.0f %% straight runs, fills %.0f %% of its bounding box, solidity %.2f' % (100 * m['straight'], 100 * m['fill_bbox'], m['solidity'])

# ---------------------------------------------------------------- generator: organic outline
def _noise1(n, rng, scale):
    v = np.array([rng.random() for _ in range(n + 2 * int(scale) + 4)])
    v = ndi.gaussian_filter1d(v, scale / 2.5)[int(scale) + 2:int(scale) + 2 + n]
    return (v - v.min()) / (np.ptp(v) or 1)

def organic_outline(t, playable, protect=(), inset=(3, 14), lobes=3, seed=None, level=0, apply=True):
    """Carve an organic outline into terrain `t` (sc2forge.terrain.Terrain): along each side of the playable bounds a
    smooth noisy band of unpathable ground (cliff level `level`, 0 = chasm/void low ground) 3-14 cells deep, plus a few
    larger bites (lobes) and rounded corners, so the walkable area never reads as a rectangle or octagon.
    protect: list of (x, y, radius) circles that must stay as they are (bases, starts, ramps, objectives, paths).
    Returns the cliff-corner mask (applied unless apply=False, e.g. to symmetrize it first)."""
    rng = random.Random(seed if seed is not None else t.rng.random())
    L, B, R, T = playable; xs, ys = t._corners(); Hc, Wc = xs.shape
    mask = np.zeros(xs.shape, bool)
    for side in range(4):
        if side < 2:   # left / right: depth varies along y
            d = inset[0] + _noise1(Hc, rng, 10.0) * (inset[1] - inset[0])
            mask |= ((xs - L) if side == 0 else (R - xs)) < d[:, None]
        else:          # bottom / top: depth varies along x
            d = inset[0] + _noise1(Wc, rng, 10.0) * (inset[1] - inset[0])
            mask |= ((ys - B) if side == 2 else (T - ys)) < d[None, :]
    # rounded corners of random size (no 45-degree chamfer)
    for cx, cy in ((L, B), (R, B), (L, T), (R, T)):
        r = rng.uniform(12, 24); ox = cx + (r if cx == L else -r) * 0.55; oy = cy + (r if cy == B else -r) * 0.55
        corner = (np.abs(xs - cx) < r * 0.55) & (np.abs(ys - cy) < r * 0.55)
        mask |= corner & (np.hypot(xs - ox, ys - oy) > r * 0.55)
    # lobes: larger bites into the sides
    for _ in range(lobes):
        side = rng.randrange(4); f = rng.uniform(0.2, 0.8); r = rng.uniform(8, 16)
        cx, cy = [(L, B + f * (T - B)), (R, B + f * (T - B)), (L + f * (R - L), B), (L + f * (R - L), T)][side]
        mask |= np.hypot(xs - cx, ys - cy) < r
    for (px, py, pr) in protect:
        mask &= ~(np.hypot(xs - px, ys - py) < pr)
    mask = ndi.binary_opening(mask, iterations=1) | ~_inside_rect(xs, ys, playable)
    if apply: t.cl[mask] = level
    return mask

def _inside_rect(xs, ys, playable):
    L, B, R, T = playable
    return (xs >= L) & (xs <= R) & (ys >= B) & (ys <= T)

# ---------------------------------------------------------------- generator: out-of-bounds dressing
def dress_outside(t, playable, layers=(1, 2), amp=1.6, scale=10.0, keep=3.0):
    """Give the area outside the walkable outline terrain like Blizzard's: height variation on the unpathable low
    ground (fine heights only, cliff levels unchanged, nothing within `keep` cells of a cliff so the cliff mesh stays
    clean) and noise-painted texture layers so it is no flat stretched band. Doodads: place_edge_doodads()."""
    lv = t.vertex_levels(); low = lv == 0
    dist = ndi.distance_transform_edt(low)
    n = ndi.gaussian_filter(np.array([[t.rng.random() for _ in range(t.W + 1)] for _ in range(t.H + 1)]), scale / 2)
    n = (n - n.mean()) / (n.std() or 1)
    ramp = np.clip((dist - keep) / 4.0, 0, 1)
    t.fine += n * amp * ramp
    for i, layer in enumerate(layers):
        t.noise_paint(layer, scale=10.0 + 6 * i, threshold=0.45 + 0.1 * i, strength=1.0)
    return low

def edge_types_for(tileset, known=None, k=12):
    """Doodad types Blizzard uses outside the outline on this tileset (names from data/edge_doodads.json), optionally
    filtered by a set of types known to exist (e.g. the footprint catalog)."""
    d = edge_doodads(); names = d['by_tileset'].get(tileset) or []
    if known is not None: names = [n for n in names if n in known]
    return names[:k]

# ---------------------------------------------------------------- mineral backing
def mineral_clusters(res, link=4.5):
    pts = [(r['x'], r['y']) for r in res]; n = len(pts); lab = list(range(n))
    def f(i):
        while lab[i] != i: i = lab[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) <= link: lab[f(i)] = f(j)
    g = {}
    for i in range(n): g.setdefault(f(i), []).append(res[i])
    return [v for v in g.values() if sum(1 for r in v if 'Mineral' in r['type']) >= 4]

def backing(res, halls, blocked, depth=(1.5, 5.0)):
    """Per mineral line: share of its resources with unpathable terrain (blocked[y, x]) 1.5-5 cells behind them, on the
    side away from the nearest town hall (or the line's centre). Returns [{x, y, n, backed}]."""
    out = []
    for cl in mineral_clusters(res):
        mins = [r for r in cl if 'Mineral' in r['type'] and int(r.get('amount') or 1000) > 100]
        if len(mins) < 4: continue
        cx = float(np.mean([r['x'] for r in cl])); cy = float(np.mean([r['y'] for r in cl]))
        h = min(halls, key=lambda h: math.hypot(h[0] - cx, h[1] - cy)) if halls else None
        ox, oy = (h if h and math.hypot(h[0] - cx, h[1] - cy) < 12 else (cx, cy))
        b = 0
        for r in cl:
            dx, dy = r['x'] - ox, r['y'] - oy; d = math.hypot(dx, dy) or 1; dx /= d; dy /= d; hit = False
            for tt in np.arange(depth[0], depth[1] + 0.01, 0.5):
                for side in (-0.7, 0, 0.7):
                    x = r['x'] + dx * tt - dy * side; y = r['y'] + dy * tt + dx * side; j, i = int(y), int(x)
                    if 0 <= j < blocked.shape[0] and 0 <= i < blocked.shape[1] and blocked[j, i]: hit = True
            b += hit
        out.append(dict(x=round(cx, 1), y=round(cy, 1), n=len(cl), backed=round(b / len(cl), 2), hall=h))
    return out

def footprint_buildable(lv, cx, cy, w, level):
    """Same rule as check base_spots_clear (GEN-RES-06) on a vertex-level grid: a w x w footprint centred on (cx, cy) is
    buildable when all its vertices are on `level` (>= 1) and none of the 2x2 cliff blocks it touches has differing
    corner levels (such a block flags all four of its cells unbuildable)."""
    x0, y0 = int(round(cx - w / 2.0)), int(round(cy - w / 2.0))
    if x0 < 0 or y0 < 0 or y0 + w >= lv.shape[0] or x0 + w >= lv.shape[1]: return False
    v = lv[y0:y0 + w + 1, x0:x0 + w + 1]
    if not (v.min() == v.max() == level and level >= 1): return False
    for by in range(y0 // 2, (y0 + w - 1) // 2 + 1):
        for bx in range(x0 // 2, (x0 + w - 1) // 2 + 1):
            b = lv[2 * by:2 * by + 3, 2 * bx:2 * bx + 3]
            if b.size and b.min() != b.max(): return False
    return True

def back_mineral_line(t, hall, resources, band=(2.5, 5.5), keep_res=2.0, keep_hall=7.0, protect=()):
    """Put a mineral line's back against unpathable terrain, as on Blizzard maps: cliff corners in a band 2.5-5.5 cells
    behind the resources (away from the hall) that still sit on the hall's level are raised one level (a cliff wall),
    or lowered to a chasm (level 0) when the hall is on the top level. Corners within keep_res of a resource, keep_hall
    of the hall, or inside a protect circle (x, y, r) are left alone, so the hall spot and the worker paths stay open."""
    hx, hy = hall; xs, ys = t._corners(); hl = t.level_at(hx, hy)
    new = hl + 1 if hl < 3 else 0
    m = np.zeros(xs.shape, bool)
    for (rx, ry) in resources:
        dx, dy = rx - hx, ry - hy; d = math.hypot(dx, dy) or 1; ux, uy = dx / d, dy / d
        px, py = xs - rx, ys - ry; along = px * ux + py * uy; side = np.abs(-px * uy + py * ux)
        m |= (along >= band[0]) & (along <= band[1]) & (side <= 2.2)
    # a cliff corner flags every cell within 2 cells of it (t3CellFlags), so a footprint half-size 1.5 (geyser) or 1.0
    # (mineral) needs the corner at least 2 cells beyond its edge: keep Chebyshev distance >= 4.0 from every resource
    for (rx, ry) in resources: m &= np.maximum(np.abs(xs - rx), np.abs(ys - ry)) >= max(keep_res, 4.0)
    m &= np.hypot(xs - hx, ys - hy) > keep_hall
    for (px, py, pr) in protect: m &= np.hypot(xs - px, ys - py) > pr
    m &= t.cl == hl
    t.cl[m] = new
    return m
