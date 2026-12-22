"""Camera occlusion by tall doodads (MIS-VIEW-01). SC2's camera looks north at a pitch of about 56 degrees, so a tall object
hides about 0.67 x its height of ground north of its base. No doodad heights are stored: a doodad counts as tall by name or
by a solid radius of 1.6 cells or more, height 3 x radius. Used by the check doodad_occlusion and by
MapProject.clear_occluders."""
import math
from . import mission as M

TALL_WORDS = ('Tall', 'Tower', 'Spire', 'Spike', 'Pillar', 'Column', 'Tree', 'Mountain', 'Stalag', 'Antenna', 'Upright', 'Large', 'Mast', 'Icicle', 'Obelisk')
CAM_RISE = 0.67      # SC2 camera pitch about 56 degrees: an object of height h hides about 0.67 h of ground north of its base

def _tall(t, sc):
    """(radius, height) of a doodad that can hide things behind it, else None. Heuristic from the type name and the solid
    radius (no doodad heights are stored): tall words or a solid radius of 1.6 cells or more; height = 3 x radius."""
    r = M.solid_radius(t, sc)
    if any(w in t for w in TALL_WORDS) or r >= 1.6:
        if any(w in t for w in M.FLAT_WORDS) and r < 1.6: return None
        return r, 3.0 * r
    return None

def hidden_by(doodads, x, y):
    """Tall doodads whose camera shadow (south of the point, camera looks north) covers (x, y)."""
    out = []
    for d in doodads:
        k = _tall(d['type'], d.get('scale', 1.0) if 'scale' in d else (d['el'].get('Scale', '1,1,1').split(',')[0] if d.get('el') is not None else 1.0))
        if not k: continue
        r, h = k; dx = x - d['x']; dy = y - d['y']
        if abs(dx) <= 0.9 * r and -0.5 * r <= dy <= r + CAM_RISE * h - 0.0 and math.hypot(dx, dy) > 0.5 * r: out.append(d['type'])
    return out

