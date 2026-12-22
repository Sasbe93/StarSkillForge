"""Shape numbers for no-base hero, infiltration and cave missions (docs/knowledge/sc2-hero-missions.md).

Derived from 13 Blizzard no-base missions (names and numbers only, nothing copied). `free_metrics` takes the walkable
mask of a map (cell resolution) and returns the corridor share (ground that a 13-wide square does not fit into) and the
wall-proximity share (ground within 4 cells of an unwalkable cell); `ramp_widths` reads the ramp widths from t3Terrain.xml."""
import re
import numpy as np
from scipy import ndimage as ndi

# Blizzard no-base missions (n = 13): outline straight share median .11 Q3 .30 max .48; box fill max .96; corridor share
# min .25 Q1 .50; wall-proximity min .33 Q1 .59; ramp width median max 3.4; supply ratio (enemy / start) min 9.2 (one tutorial 6.3);
# reveal calls min 6; ping calls min 7; doodad types min 22 Q1 42; cue props (alarm lights, searchlights, cameras) 6-60.
LIMITS = dict(
    straight_warn=0.30, straight_fail=0.55, fill_warn=0.85, fill_fail=0.97,
    corridor_warn=0.50, corridor_fail=0.20, wall4_warn=0.59, wall4_fail=0.28,
    ramp_w_max=3.4, cave_ramp_w=(1.4, 2.85),   # 2 diagonal cells = w 2.83 (Blizzard's measured 2.8 values)
    ratio_warn=14.0, ratio_fail=9.0,
    reveals_min=6, pings_min=7,
    cues_min=6,
    types_warn=42, types_fail=22,
    cave_wall4=0.60, cave_corridor=0.50)

def blocks(walk):
    """True walk (cell resolution) -> 2x2 blocks walkable when at least half their cells are: the same resolution as the
    Blizzard numbers, which come from the coarse cliff grid (one block = 2x2 cells). Compare like with like (Hollin Reach v2:
    cell-level true walk was compared against block-level Blizzard limits and the tunnels came out far too narrow)."""
    h, w = walk.shape
    return walk[:h // 2 * 2, :w // 2 * 2].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3)) >= 0.5

def _main(free, min_region):
    lab, n = ndi.label(free, np.ones((3, 3)))
    if not n: return None
    sizes = np.bincount(lab.ravel(), minlength=n + 1); keep = sizes >= min_region; keep[0] = False
    f = keep[lab]
    return f if f.any() else None

def free_metrics(walk, min_region=160):
    """walk: bool [y, x] at cell resolution, measured on 2x2 blocks like the Blizzard set. Regions below `min_region`
    cells are ignored (decor pockets). corridor = share of ground a 13-wide square (7x7 blocks = 14 cells) does not fit."""
    b = blocks(walk); free = _main(b, max(1, min_region // 4))
    if free is None: return dict(free=0, corridor=0.0, wall4=0.0)
    dt = ndi.distance_transform_edt(free) * 2
    opened = ndi.binary_opening(free, structure=np.ones((7, 7)))
    return dict(free=int(free.sum()) * 4, corridor=round(1.0 - float(opened.sum()) / free.sum(), 3),
                wall4=round(float((dt[free] <= 4.0).mean()), 3))

# MIS-HERO-13 corridor widths, 2x2-block method on both sides; 13 Blizzard no-base missions (derived numbers only):
# ridge share >= 8 wide min .32 (caves .40-.59), >= 12 min .07, widest chamber min 14.4, longest narrow (< 8) run max 42
# (median about 18), width CV min .38, share >= 16 non-PtS max .34, chambers >= 12 wide min about .85 per 1000 free cells.
WIDTH = dict(ge8_fail=0.32, ge8_warn=0.40, ge12_fail=0.07, maxw_fail=14.0, ch12_per_k=0.8, ch12_min=3,
             narrow_warn=28, narrow_fail=42, cv_fail=0.38, ge16_warn=0.30, ge16_fail=0.40)

def width_metrics(walk, min_region=160):
    """Corridor-width profile on 2x2 blocks: widths along the medial ridge (2 x distance to the nearest wall, cells)."""
    free = _main(blocks(walk), max(1, min_region // 4))
    if free is None: return None
    dt = ndi.distance_transform_edt(free) * 2
    ridge = free & (dt >= ndi.maximum_filter(dt, size=3) - 1e-9) & (dt > 0)
    w = 2 * dt[ridge]
    nar = ridge & (2 * dt < 8); l2, n2 = ndi.label(nar, np.ones((3, 3)))
    runs = np.bincount(l2.ravel())[1:] * 2 if n2 else np.array([0])
    _, nch = ndi.label(dt >= 6, np.ones((3, 3)))
    cells = int(free.sum()) * 4
    return dict(p10=round(float(np.percentile(w, 10)), 1), p50=round(float(np.percentile(w, 50)), 1),
                ge8=round(float((w >= 8).mean()), 3), ge12=round(float((w >= 12).mean()), 3), ge16=round(float((w >= 16).mean()), 3),
                cv=round(float(w.std() / w.mean()), 3), longest_narrow=int(runs.max()), maxw=round(float(w.max()), 1),
                chambers12=int(nch), free=cells, chambers12_per_k=round(nch * 1000.0 / max(cells, 1), 2))

def ramp_widths(xml):
    out = []
    for r in re.findall(r'<ramp [^>]*>', xml):
        w = re.search(r'base="[^"]*w=([0-9.e+-]+)', r)
        if w: out.append(float(w.group(1)))
    return out
