"""Top-down render of a map: hill-shaded height, cliff levels, resources, start locations, towers, rocks."""
import math
import numpy as np
from PIL import Image, ImageDraw
from . import analysis as A

# Campaign minimap palette: level 0 is water/void (deep blue, never black holes in
# playable terrain), low ground muted green-tan, plateaus lighter warm rock - the
# engine minimap shows terrain texture colours under black-mask fog (unexplored
# black, explored grey, visible colour), so the delivery preview must read as
# terrain, not one flat tan sheet.
LEVEL_COL = {0: (24, 48, 84), 1: (104, 116, 78), 2: (138, 128, 92), 3: (172, 156, 116), 4: (198, 184, 146)}

def render_map(m, out, scale=4, labels=True):
    mi = m.mapinfo(); W, H = mi['width'], mi['height']
    lv, hg = m.heightmap(); cl = A.cell_levels(lv)
    img = np.zeros((H, W, 3), float)
    for k, c in LEVEL_COL.items(): img[cl == k] = c
    gy, gx = np.gradient(hg[:-1, :-1]); shade = np.clip(1.0 + (gx - gy) * 0.35, 0.55, 1.35)
    img *= shade[:, :, None]
    play = np.zeros((H, W), bool); L, B, R, T = mi['playable']; play[B:T, L:R] = True
    img[~play] *= 0.45
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)[::-1]).resize((W*scale, H*scale), Image.NEAREST)
    d = ImageDraw.Draw(im)
    def P(x, y): return x*scale, (H - y)*scale
    for o in m.objects():
        t = o.get('UnitType') or o.get('Type') or ''; x, y = [float(v) for v in o.get('Position').split(',')[:2]]
        if o.tag == 'ObjectDoodad':
            px, py = P(x, y); d.point((px, py), fill=(70, 90, 60)); continue
        if A.is_mineral(t): c, r = (90, 170, 255), 0.9
        elif A.is_geyser(t): c, r = (60, 220, 90), 1.5
        elif A.is_tower(t): c, r = (255, 255, 255), 1.2
        elif t.startswith('Destructible'): c, r = (200, 120, 60), 1.2
        elif o.tag == 'ObjectPoint' and t == 'StartLoc': c, r = (255, 60, 60), 2.5
        elif o.tag == 'ObjectUnit' and o.get('Player'): c, r = (250, 200, 40), 1.0
        else: continue
        px, py = P(x, y); d.ellipse((px - r*scale, py - r*scale, px + r*scale, py + r*scale), fill=c)
    for rp in m.ramps():
        import re
        mm = re.search(r'mid="[^"]*c=\(([-\d.e+]+), ([-\d.e+]+)\)', rp)
        if mm:
            px, py = P(float(mm.group(1)), float(mm.group(2))); d.rectangle((px-3, py-3, px+3, py+3), outline=(255, 0, 255))
    im.save(out)
    return out

def minimap_array(terrain, units, size=256, playable=None):
    """Minimap preview (size x size RGB, top row first) of the playable area, fitted and centred on black like
    Blizzard's Minimap.tga."""
    lv, f1, rampm, h = terrain.grids(); cl = A.cell_levels(lv); H, W = cl.shape
    img = np.zeros((H, W, 3), float)
    for k, c in LEVEL_COL.items(): img[cl == k] = c
    gy, gx = np.gradient(h[:-1, :-1]); img *= np.clip(1.0 + (gx - gy) * 0.35, 0.55, 1.35)[:, :, None]
    for u in units:
        c = (90, 170, 255) if A.is_mineral(u['type']) else (60, 220, 90) if A.is_geyser(u['type']) else None
        if c: img[int(u['y']), int(u['x'])] = c
    L, B, R, T = playable or (0, 0, W, H)
    crop = np.clip(img[B:T, L:R], 0, 255).astype(np.uint8)[::-1]
    pw, ph = R - L, T - B; k = size / max(pw, ph)
    im = Image.fromarray(crop).resize((max(1, round(pw * k)), max(1, round(ph * k))), Image.BILINEAR)
    out = Image.new('RGB', (size, size)); out.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
    return np.array(out)


def render_bounds(m, out, scale=4):
    """Top-down render with the playable bounds drawn as a cyan frame and the outside dimmed (delivery preview)."""
    render_map(m, out, scale=scale)
    im = Image.open(out); d = ImageDraw.Draw(im); mi = m.mapinfo(); H = mi['height']; L, B, R, T = mi['playable']
    d.rectangle((L * scale, (H - T) * scale, R * scale - 1, (H - B) * scale - 1), outline=(0, 230, 255), width=2)
    d.text((L * scale + 4, (H - T) * scale + 4), 'playable %d,%d - %d,%d' % (L, B, R, T), fill=(0, 230, 255))
    im.save(out); return out
