"""Encounters of pre-placed enemy forces and the player's force strength (MIS-DIFF-03/04, Hollin Reach v2 feedback:
'Easy plays like impossible'). An encounter is a single-link cluster of hostile combat units (link distance 6 cells).
Strength is measured in supply equivalents; a campaign hero counts life / 87.5 (a Queen: 175 life = 2 supply)."""
import numpy as np

LINK = 6.0
HERO_LIFE_PER_SUPPLY = 87.5
# design limits (not Blizzard-derived; Blizzard campaign encounter data is not measured yet):
EASY_SHARE_MAX = 0.80          # Easy pre-placed enemy supply at most 80 % of Normal, the largest Easy encounter too
EASY_ENC_MAX = 1.0             # on Easy no encounter outweighs the player's start force (hero-weighted)
NORMAL_ENC_MAX = 1.6           # on Normal the largest encounter at most 1.6 x the start force

def clusters(pts, link=LINK):
    """pts: list of (x, y, payload). Returns a list of lists of payloads (single-link clusters)."""
    n = len(pts); par = list(range(n))
    def f(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    if n:
        a = np.array([(p[0], p[1]) for p in pts])
        for i in range(n):
            d = np.hypot(a[i + 1:, 0] - a[i, 0], a[i + 1:, 1] - a[i, 1])
            for j in np.nonzero(d <= link)[0]: par[f(i)] = f(i + 1 + j)
    g = {}
    for i in range(n): g.setdefault(f(i), []).append(pts[i][2])
    return list(g.values())

def easy_tier(units, supply_of, share=0.3, protect=()):
    """Pick about `share` of every encounter's supply (largest units first, never protected ids) to remove on Easy.
    units: dicts with id, x, y, type. Returns ids."""
    out = []
    for enc in clusters([(u['x'], u['y'], u) for u in units if u['id'] not in protect and supply_of(u['type']) > 0]):
        tot = sum(supply_of(u['type']) for u in enc); goal = share * tot; got = 0.0
        for u in sorted(enc, key=lambda u: -supply_of(u['type'])):
            s = supply_of(u['type'])
            if got + s > goal + 0.25 * s: continue
            out.append(u['id']); got += s
            if got >= goal: break
    return out
