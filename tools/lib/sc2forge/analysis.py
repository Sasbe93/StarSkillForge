"""Shared terrain/layout analysis used by the measurement tool and the checks (approximations are documented)."""
import math, collections
import numpy as np

FOOT = {'mineral': (2, 1), 'geyser': (3, 3), 'hall': (5, 5)}

def is_mineral(t): return 'MineralField' in t
def is_geyser(t): return 'Geyser' in t
def is_tower(t): return t.startswith('XelNagaTower')
def is_rock(t): return t.startswith('Destructible') or 'Rock' in t and t.startswith('Unbuildable')

def cell_levels(levels):
    """Per-cell cliff level = min of its 4 vertices (vertex grid -> cell grid)."""
    return np.minimum.reduce([levels[:-1, :-1], levels[1:, :-1], levels[:-1, 1:], levels[1:, 1:]])

def walkable(levels, height, max_step=0.9):
    """Approximate walkable cells: all 4 vertices on a walkable level (>=1) and height spread <= max_step
    (cliff edges jump 2.0, ramp cells change gradually). Doodad footprints are ignored (approximation)."""
    cl = cell_levels(levels)
    hs = np.stack([height[:-1, :-1], height[1:, :-1], height[:-1, 1:], height[1:, 1:]])
    return (cl >= 1) & ((hs.max(0) - hs.min(0)) <= max_step)

def block_footprints(walk, units):
    w = walk.copy()
    for u in units:
        t = u['type']
        if is_mineral(t): fx, fy = FOOT['mineral']
        elif is_geyser(t): fx, fy = FOOT['geyser']
        else: continue
        x0 = int(math.floor(u['x'] - fx/2 + 1e-6)); y0 = int(math.floor(u['y'] - fy/2 + 1e-6))
        w[max(0, y0):y0+fy, max(0, x0):x0+fx] = False
    return w

def path_distance(walk, a, b):
    """8-connected Dijkstra-like BFS distance in cells between points a and b (x, y). None if unreachable."""
    H, W = walk.shape
    def snap(p):
        x, y = int(p[0]), int(p[1])
        best = None
        for r in range(0, 8):
            for yy in range(y-r, y+r+1):
                for xx in range(x-r, x+r+1):
                    if 0 <= xx < W and 0 <= yy < H and walk[yy, xx]:
                        d = (xx-x)**2 + (yy-y)**2
                        if best is None or d < best[0]: best = (d, xx, yy)
            if best: return best[1], best[2]
        return None
    s, t = snap(a), snap(b)
    if not s or not t: return None
    import heapq
    dist = {s: 0.0}; q = [(0.0, s)]; D2 = math.sqrt(2)
    while q:
        d, (x, y) = heapq.heappop(q)
        if (x, y) == t: return d
        if d > dist.get((x, y), 1e18): continue
        for dx, dy, c in ((1,0,1),(-1,0,1),(0,1,1),(0,-1,1),(1,1,D2),(1,-1,D2),(-1,1,D2),(-1,-1,D2)):
            nx, ny = x+dx, y+dy
            if 0 <= nx < W and 0 <= ny < H and walk[ny, nx] and (dx == 0 or dy == 0 or (walk[y, nx] and walk[ny, x])):
                nd = d + c
                if nd < dist.get((nx, ny), 1e18): dist[(nx, ny)] = nd; heapq.heappush(q, (nd, (nx, ny)))
    return None

def cluster_resources(res, link=9.0):
    """Single-linkage clusters of resource units (dicts with x, y, type)."""
    n = len(res); parent = list(range(n))
    def f(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i in range(n):
        for j in range(i+1, n):
            if math.hypot(res[i]['x']-res[j]['x'], res[i]['y']-res[j]['y']) <= link: parent[f(i)] = f(j)
    g = collections.defaultdict(list)
    for i in range(n): g[f(i)].append(res[i])
    return [c for c in g.values() if sum(is_mineral(u['type']) for u in c) >= 4]

def overlaps(ax, ay, aw, ah, bx, by, bw, bh):
    return abs(ax - bx) * 2 < aw + bw and abs(ay - by) * 2 < ah + bh

def hall_spot(cluster, walk=None):
    """Find the town hall centre (x.5 grid) for a resource cluster: the spot whose mineral distances fit the measured
    standard band best without overlapping any resource footprint."""
    mx = np.mean([u['x'] for u in cluster]); my = np.mean([u['y'] for u in cluster])
    best = None
    for yy in np.arange(math.floor(my) - 12.5, my + 12.6, 1.0):
        for xx in np.arange(math.floor(mx) - 12.5, mx + 12.6, 1.0):
            bad = False; score = 0.0
            for u in cluster:
                fw, fh = FOOT['geyser'] if is_geyser(u['type']) else FOOT['mineral']
                # keep at least a 3-cell gap between hall footprint and resources (no-build zone)
                if overlaps(xx, yy, 5 + 6, 5 + 6, u['x'], u['y'], fw, fh): bad = True; break
                d = math.hypot(u['x'] - xx, u['y'] - yy)
                score += (d - (7.0 if is_geyser(u['type']) else 6.8)) ** 2
            if bad: continue
            if walk is not None:
                xi, yi = int(xx), int(yy)
                if not walk[max(0, yi-2):yi+3, max(0, xi-2):xi+3].all(): continue
            if best is None or score < best[0]: best = (score, float(xx), float(yy))
    return (best[1], best[2]) if best else None

def symmetry(points, W, H, tol=1.5):
    """Return 'rotational', 'mirror-x', 'mirror-y', 'diagonal' or 'none' for a list of (x, y)."""
    P = np.array(points)
    def match(Q):
        return all(np.min(np.hypot(*(Q - p).T)) <= tol for p in P)
    if match(np.c_[W - P[:, 0], H - P[:, 1]]): return 'rotational'
    if match(np.c_[W - P[:, 0], P[:, 1]]): return 'mirror-x'
    if match(np.c_[P[:, 0], H - P[:, 1]]): return 'mirror-y'
    if match(np.c_[P[:, 1], P[:, 0]]) or match(np.c_[H - P[:, 1], W - P[:, 0]]): return 'diagonal'
    return 'none'
