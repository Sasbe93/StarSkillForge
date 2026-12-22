"""Ladder measurements shared by the checks and the generator: main build space, central attack routes and the
playable outline. Calibrated on 33 Blizzard ladder maps (2017-2025 pools, local study only; no Blizzard data in the
repository, docs/ladder-map-design.md lists the figures). Static analysis of terrain and objects, not a game test.

    walk = lanes.walk_cells(lv, hg, res, playable)          # walkable cells, resource footprints blocked
    routes = lanes.central_routes(walk, s1, s2)              # one dict per route across the midline
    lanes.main_mask(lv, hg, start)                           # the main's build plateau"""
import math, heapq
import numpy as np
from scipy import ndimage as ndi
from . import analysis as A

# Doodad types that lie flat on the ground (decals, trims, logos, splats ...). Blizzard mains carry only these in their
# build space: on 33 ladder maps at most 3 other doodads lie deeper than 3 cells inside a main (2025 pool: at most 1).
FLAT_KEYS = ('Decal', 'Trim', 'Logo', 'Inlay', 'Line', 'Road', 'InvisibleWalkable', 'Window', 'Plate', 'Floor', 'Tile',
             'Grate', 'Puddle', 'Crack', 'Splat', 'Crater', 'Curb', 'Light', 'Sunray', 'Rain', 'Shadow', 'Weeds')
MAIN_DEPTH = 3.0          # cells from the main's edge; deeper = build space
MAIN_SOLID_MAX = 4        # solid doodads allowed in one main's build space (Blizzard max 3 on 33 maps)
ROUTE_MIN = 8.0           # narrowest point of the widest central route (Blizzard min 8 on 33 maps)
ROUTE_GOOD = 10.0         # 2025 pool: widest route 8-14, median 11.5
MIS_ROUTE_MIN = 14.0     # campaign missions: main attack routes at least 14 wide outside named chokes (owner rule, Rimegate feedback)
MIS_MAIN_DENSITY = 6.0   # campaign missions: at most 6 non-flat doodads per 100 cells of the player main
VOID_DRESS = 3.0          # small inner void pits must carry a doodad within this many cells (all Blizzard pits do)

def is_flat_doodad(t): return any(k in t for k in FLAT_KEYS)

BASE_SPACE_R = 14.0       # radius around a town hall for the build-space measure
BASE_SPACE_MIN = 120      # free cells; Blizzard pool mains (73 starts) min 96, p10 146, median 216 (Kessel's Rest enemy bases 49-85)

def base_build_space(lv, hg, walk, x, y, units, res, doodads, foot):
    """Free build cells within BASE_SPACE_R of a town hall: the hall's connected level region, minus building and
    resource footprints (foot: type -> size), the hall-to-resource gaps and non-flat doodads. Returns (region, free)."""
    cl = A.cell_levels(lv); H, W = cl.shape
    jj, ii = np.mgrid[0:H, 0:W]; disk = (ii + 0.5 - x) ** 2 + (jj + 0.5 - y) ** 2 <= BASE_SPACE_R ** 2
    reg = disk & (cl == cl[int(y), int(x)]) & walk
    lab, _ = ndi.label(reg); k = lab[int(y), int(x)]
    if k: reg = lab == k
    occ = np.zeros_like(reg)
    for o in units:
        f = foot(o['type'])
        if f: occ[max(0, int(o['y'] - f / 2 - 0.5)):int(o['y'] + f / 2 + 0.5) + 1, max(0, int(o['x'] - f / 2 - 0.5)):int(o['x'] + f / 2 + 0.5) + 1] = True
    for o in res:
        if math.hypot(o['x'] - x, o['y'] - y) > BASE_SPACE_R: continue
        for t in np.linspace(0, 1, max(2, int(math.hypot(o['x'] - x, o['y'] - y)) * 2)):
            occ[min(H - 1, int(y + (o['y'] - y) * t)), min(W - 1, int(x + (o['x'] - x) * t))] = True
    for d in doodads:
        if not is_flat_doodad(d['type']): occ[max(0, int(d['y'] - 1)):int(d['y']) + 2, max(0, int(d['x'] - 1)):int(d['x']) + 2] = True
    return int(reg.sum()), int((reg & ~occ).sum())

def walk_cells(lv, hg, res, playable, pnp=None):
    """Walkable cells inside the playable bounds; mineral and geyser footprints blocked (mineral walls too); cells
    painted no-pathing (pnp, bool [y, x], Ctx.pnp()) are walls."""
    lv = np.asarray(lv); L, B, R, T = playable
    w = A.block_footprints(A.walkable(lv, hg), res)
    if pnp is not None and pnp.shape == w.shape: w = w & ~pnp
    play = np.zeros_like(w); play[B:T, L:R] = True
    return w & play

def main_mask(lv, hg, start):
    """The main: walkable cells connected to the start location on its cliff level (ramps excluded)."""
    cl = A.cell_levels(np.asarray(lv)); walk = A.walkable(np.asarray(lv), hg)
    x, y = int(start[0]), int(start[1]); comp, _ = ndi.label(walk & (cl == cl[y, x]))
    return comp == comp[y, x] if comp[y, x] else np.zeros_like(walk)

def main_solid_doodads(main, doodads):
    """(type, x, y, depth) of solid (non-flat) doodads in the main's build space (deeper than MAIN_DEPTH)."""
    depth = ndi.distance_transform_edt(main); H, W = main.shape; out = []
    for t, x, y in doodads:
        i, j = int(x), int(y)
        if 0 <= i < W and 0 <= j < H and main[j, i] and depth[j, i] > MAIN_DEPTH and not is_flat_doodad(t): out.append((t, x, y, float(depth[j, i])))
    return out

def thickness(walk):
    """Local width per walkable cell: diameter of the largest disc (on the cell grid) that covers the cell."""
    dt = ndi.distance_transform_edt(np.pad(walk, 1))[1:-1, 1:-1]; th = np.zeros(walk.shape)
    for r in np.arange(1.0, 24.5, 0.5):
        core = dt >= r
        if not core.any(): break
        R = int(math.ceil(r)); yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
        th[ndi.binary_dilation(core, (xx * xx + yy * yy) <= r * r) & walk] = 2 * r
    return th, dt

_STEPS = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))
def distances(walk, s, cost=None):
    """Ground distance (8-connected, no corner cutting) from s; optional per-cell cost multiplier."""
    H, W = walk.shape; d = np.full((H, W), np.inf); x, y = int(s[0]), int(s[1])
    if not walk[y, x]:
        ys, xs = np.nonzero(walk); k = np.argmin((xs - x) ** 2 + (ys - y) ** 2); x, y = int(xs[k]), int(ys[k])
    d[y, x] = 0; q = [(0.0, x, y)]
    while q:
        c, a, b = heapq.heappop(q)
        if c > d[b, a]: continue
        for dx, dy, w in _STEPS:
            u, v = a + dx, b + dy
            if 0 <= u < W and 0 <= v < H and walk[v, u] and (not (dx and dy) or (walk[b, u] and walk[v, a])):
                nc = c + (w if cost is None else w * 0.5 * (cost[b, a] + cost[v, u]))
                if nc < d[v, u]: d[v, u] = nc; heapq.heappush(q, (nc, u, v))
    return d

def _descend(d, start):
    x, y = start; path = [start]; H, W = d.shape
    while True:
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                u, v = x + dx, y + dy
                if 0 <= u < W and 0 <= v < H and d[v, u] < d[y, x] and (best is None or d[v, u] < d[best[1], best[0]]): best = (u, v)
        if best is None: return path
        x, y = best; path.append(best)

def central_routes(walk, s1, s2, band=6.0, base_r=40.0, slack=1.15):
    """Attack routes across the midline between two starts. A route is a walkable component of the band where both
    ground distances are equal within +-band; its army path keeps to the middle of the lane (cost 1 + 6/clearance^2).
    Per route: len (ground length via the route), min / med (local width along the path, bases excluded: both
    distances >= base_r), n8 (path cells with width <= 8) and run8 (longest such stretch). Only routes no longer than
    slack x the shortest one are returned (the routes players actually take)."""
    d1 = distances(walk, s1); d2 = distances(walk, s2); th, dt = thickness(walk)
    cost = 1 + 6.0 / np.maximum(dt, 0.5) ** 2
    e1 = distances(walk, s1, cost); e2 = distances(walk, s2, cost)
    with np.errstate(invalid='ignore'): diff = d1 - d2
    fin = np.isfinite(diff); lab, n = ndi.label(walk & fin & (np.abs(np.where(fin, diff, 1e9)) <= band), structure=np.ones((3, 3)))
    out = []
    for i in range(1, n + 1):
        cm = lab == i
        if cm.sum() < 10: continue
        ys, xs = np.nonzero(cm); k = int(np.argmin((e1 + e2)[cm])); c = (int(xs[k]), int(ys[k]))
        path = _descend(e1, c)[::-1] + _descend(e2, c)[1:]
        seg = np.array([th[y, x] for x, y in path if d1[y, x] >= base_r and d2[y, x] >= base_r])
        if not len(seg): continue
        run = best = 0
        for v in seg: run = run + 1 if v <= 8 else 0; best = max(best, run)
        out.append(dict(x=c[0], y=c[1], len=round(float(d1[c[1], c[0]] + d2[c[1], c[0]]), 1), min=float(seg.min()),
                        med=float(np.median(seg)), n8=int((seg <= 8).sum()), run8=best, cells=int(len(seg))))
    out.sort(key=lambda r: r['len'])
    return [r for r in out if r['len'] <= slack * out[0]['len']] if out else []

def farthest_starts(starts):
    return max(((a, b) for a in starts for b in starts if a != b), key=lambda ab: (ab[0][0] - ab[1][0]) ** 2 + (ab[0][1] - ab[1][1]) ** 2)

def outline(lv, hg, walk, playable, doodads):
    """Playable outline: walkable share of the playable rectangle, void (level 0) share connected to the border, and
    small inner void pits (< 40 cells) without any doodad within VOID_DRESS cells (undressed black holes)."""
    lv = np.asarray(lv); cl = A.cell_levels(lv); L, B, R, T = playable; H, W = cl.shape
    play = np.zeros((H, W), bool); play[B:T, L:R] = True
    l0 = (cl == 0) & play; lab, n = ndi.label(l0, structure=np.ones((3, 3)))
    border = np.zeros_like(play); border[B, L:R] = border[T - 1, L:R] = True; border[B:T, L] = border[B:T, R - 1] = True
    bl = set(np.unique(lab[border & l0]).tolist()) - {0}; pits = []
    for i in range(1, n + 1):
        if i in bl: continue
        cm = lab == i; k = int(cm.sum())
        if k >= 40: continue
        ys, xs = np.nonzero(cm); x0, x1, y0, y1 = xs.min() - VOID_DRESS, xs.max() + 1 + VOID_DRESS, ys.min() - VOID_DRESS, ys.max() + 1 + VOID_DRESS
        if not any(x0 <= x <= x1 and y0 <= y <= y1 for _, x, y in doodads): pits.append((int(xs.mean()), int(ys.mean()), k))
    pc = float(play.sum())
    return dict(walkable=round(walk.sum() / pc, 3), border_void=round(float(np.isin(lab, list(bl)).sum()) / pc if bl else 0.0, 3), bare_pits=pits)

def mission_route(walk, a, b, exclude=(), end_r=12.0):
    """Army path from a to b that keeps to the middle of lanes (cost 1 + 6/clearance^2) and the local width along it.
    exclude: (x, y, r) discs (ramp mouths r = 4 + w, named chokes) left out of the width; the first/last end_r cells (the bases) too.
    Returns dict(min, x, y, len, path) - min is the narrowest local width outside the excluded spots."""
    th, dt = thickness(walk); cost = 1 + 6.0 / np.maximum(dt, 0.5) ** 2
    e = distances(walk, a, cost); d = distances(walk, a)
    bx, by = int(b[0]), int(b[1])
    if not np.isfinite(e[by, bx]):
        ys, xs = np.nonzero(np.isfinite(e)); k = np.argmin((xs - bx) ** 2 + (ys - by) ** 2); bx, by = int(xs[k]), int(ys[k])
    path = _descend(e, (bx, by)); total = float(d[by, bx]) if np.isfinite(d[by, bx]) else 0.0
    best = None
    for (x, y) in path:
        if math.hypot(x + 0.5 - a[0], y + 0.5 - a[1]) < end_r or math.hypot(x + 0.5 - b[0], y + 0.5 - b[1]) < end_r: continue
        if any(math.hypot(x + 0.5 - ex, y + 0.5 - ey) <= er for ex, ey, er in exclude): continue
        if best is None or th[y, x] < best[0]: best = (float(th[y, x]), x, y)
    if best is None: return dict(min=float('inf'), x=-1, y=-1, len=total, path=path)
    return dict(min=best[0], x=best[1], y=best[2], len=round(total, 1), path=path)
