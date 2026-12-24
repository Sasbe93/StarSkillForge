"""Pathing measurements shared by checks and build scripts (approximation: walkable = analysis.walkable, i.e. all
four vertices on a walkable level and height spread <= 0.9; StarSkillForge maps paint no pathing layer, so for them
this IS the ground pathing apart from doodad footprints).

* ramp_clusters: walkable cells whose corner heights differ by more than 0.3 (slopes), 8-connected; width = 2 x the
  largest distance to an unwalkable cell inside the cluster. Calibrated on the 2025 pool: Blizzard main ramps measure
  4.0 (14 cells, rampList w=1.414); rampList w 2.83 / 4.24 / 5.66 measure 6.32 / 8.94 / 11.66.
* islands: walkable components (8-connected) not linked to the largest one, with resources blocking except mineral
  walls (MineralField450 / MineralField10: they are mined out, so the ground behind them is reachable)."""
import math, re
import numpy as np
from scipy import ndimage as ndi
from . import analysis as A

# measured width of a StarSkillForge ramp per rampList w (tools/lib/sc2forge/terrain.py carve; see docs/format/terrain.md)
LIBRARY_RAMP_WIDTH = {1.414: 4.0, 2.828: 6.0, 4.243: 6.32}
MINERAL_WALL = ('MineralField450', 'MineralField10')

def is_wall_mineral(t): return t in MINERAL_WALL

def walk_grid(lv, h, res, playable, walls_open=True, pnp=None):
    """pnp: optional bool [y, x] of cells painted unpathable (CellAttribute_Pnp, Ctx.pnp()); they are not walkable."""
    keep = [u for u in res if not (walls_open and is_wall_mineral(u['type']))]
    w = A.block_footprints(A.walkable(lv, h), keep)
    if pnp is not None and pnp.shape == w.shape: w &= ~pnp
    L, B, R, T = playable; pl = np.zeros_like(w); pl[B:T, L:R] = True
    return w & pl

def ramp_clusters(walk, h, min_cells=6):
    hs = np.stack([h[:-1, :-1], h[1:, :-1], h[:-1, 1:], h[1:, 1:]]); sp = hs.max(0) - hs.min(0)
    lab, n = ndi.label(walk & (sp > 0.3), structure=np.ones((3, 3)))
    dt = ndi.distance_transform_edt(np.pad(walk, 1))[1:-1, 1:-1]; out = []
    for i in range(1, n + 1):
        m = lab == i
        if m.sum() < min_cells: continue
        ys, xs = np.nonzero(m)
        out.append(dict(width=round(2 * float(dt[m].max()), 2), cells=int(m.sum()), x=float(xs.mean() + 0.5), y=float(ys.mean() + 0.5)))
    return out

def ramp_list(terrain_xml):
    out = []
    for r in re.findall(r'<ramp [^>]*/>', terrain_xml):
        mid = re.search(r'mid="[^"]*c=\(([-\d.e+]+), ([-\d.e+]+)\) w=([-\d.e+]+)', r)
        if mid: out.append(dict(x=float(mid.group(1)), y=float(mid.group(2)), w=float(mid.group(3)), dir=int(re.search(r'dir="(\d+)"', r).group(1))))
    return out

def islands(walk, res, near=3.0):
    """Unreachable walkable components; components that lie entirely within `near` cells of a resource footprint
    (the gap behind a mineral line) are ignored. Returns [(cells, x, y)]."""
    lab, n = ndi.label(walk, structure=np.ones((3, 3)))
    if n <= 1: return []
    sz = np.bincount(lab.ravel()); sz[0] = 0; big = int(sz.argmax())
    rm = np.zeros(walk.shape, bool)
    for u in res:
        if is_wall_mineral(u['type']): continue
        fw, fh = (3, 3) if A.is_geyser(u['type']) else (2, 1)
        x0, y0 = int(math.floor(u['x'] - fw / 2)), int(math.floor(u['y'] - fh / 2)); rm[max(0, y0):y0 + fh, max(0, x0):x0 + fw] = True
    dres = ndi.distance_transform_edt(~rm)
    out = []
    for i in range(1, n + 1):
        if i == big: continue
        m = lab == i
        if (dres[m] <= near).all(): continue
        ys, xs = np.nonzero(m); out.append((int(m.sum()), round(float(xs.mean()) + 0.5, 1), round(float(ys.mean()) + 0.5, 1)))
    return sorted(out, reverse=True)

SYMMETRIES = ('rotational', 'mirror-x', 'mirror-y', 'mirror-diag', 'mirror-anti')

def mirror_fn(sym, cx, cy):
    return {'rotational': lambda x, y: (2 * cx - x, 2 * cy - y), 'mirror-x': lambda x, y: (2 * cx - x, y),
            'mirror-y': lambda x, y: (x, 2 * cy - y), 'mirror-diag': lambda x, y: (cx + y - cy, cy + x - cx),
            'mirror-anti': lambda x, y: (cx - (y - cy), cy - (x - cx))}[sym]

def symmetry_of(c, points):
    """(mirror function, name) for a ladder map: the manifest's symmetry for forge maps, otherwise the candidate about
    the midpoint of the start locations that maps the most `points` (x, y) onto each other."""
    st = [u for u in c.units if u['type'] == 'StartLocation']
    if len(st) == 2: cx, cy = (st[0]['x'] + st[1]['x']) / 2, (st[0]['y'] + st[1]['y']) / 2
    else: L, B, R, T = c.mi['playable']; cx, cy = (L + R) / 2, (B + T) / 2
    if c.manifest.get('tool'): name = c.manifest.get('symmetry') or 'rotational'; return mirror_fn(name, cx, cy), name
    best = None
    for name in SYMMETRIES:
        f = mirror_fn(name, cx, cy)
        if len(st) == 2 and math.hypot(*(a - b for a, b in zip(f(st[0]['x'], st[0]['y']), (st[1]['x'], st[1]['y'])))) > 3: continue
        hit = sum(any(math.hypot(qx - mx, qy - my) <= 2 for qx, qy in points) for mx, my in (f(x, y) for x, y in points))
        if best is None or hit > best[0]: best = (hit, name, f)
    return (best[2], best[1]) if best else (mirror_fn('rotational', cx, cy), 'rotational')
