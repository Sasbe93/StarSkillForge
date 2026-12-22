"""Loose natural unit groups (MIS-PLACE-02, check natural_grouping).

Blizzard's campaign maps never stand pre-placed armies in straight rows or grids with one facing (49 maps: at most
3.8 % of army units in regular clusters, at most 8 in one). loose_group scatters a squad inside a disc that grows with
the unit count, keeps a minimum gap of about one unit diameter, and turns each unit a little away from the group's
main facing."""
import math, random
from . import custom as CU

def loose_group(n, x, y, *, unit=None, radius=None, facing=270.0, spread=40.0, seed=0, gap=None):
    """n positions [(x, y, facing)] around (x, y). unit: stock unit id (its Radius sets the gap); radius: disc radius
    (default grows with sqrt(n)); facing: main facing in degrees, each unit varies by up to +-spread."""
    r_unit = (CU.unit_facts()['units'].get(unit, {}).get('radius', 0.5) if unit else 0.5)
    gap = gap or max(0.9, 2.2 * r_unit)
    R = radius or max(1.5, gap * math.sqrt(n) * 0.85)
    rng = random.Random(hash((n, round(x, 2), round(y, 2), seed)) & 0xffffffff)
    pts = []
    for _ in range(n * 200):
        if len(pts) == n: break
        a = rng.uniform(0, 2 * math.pi); d = R * math.sqrt(rng.random())
        px, py = x + d * math.cos(a), y + d * math.sin(a)
        if all(math.hypot(px - qx, py - qy) >= gap for qx, qy, _ in pts):
            pts.append((round(px, 2), round(py, 2), (facing + rng.uniform(-spread, spread)) % 360))
    if len(pts) < n: return loose_group(n, x, y, unit=unit, radius=R * 1.25, facing=facing, spread=spread, seed=seed + 1, gap=gap)
    return pts

def place_group(m, utype, n, x, y, player, **kw):
    """Place n units of utype as a loose group through m.unit; returns the object ids."""
    return [m.unit(utype, px, py, player, facing=f) for px, py, f in loose_group(n, x, y, unit=utype, **kw)]
