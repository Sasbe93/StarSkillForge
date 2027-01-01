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

def texture_color(name):
    n=(name or '').lower()
    rules=[('jungle',(72,104,58)),('grass',(86,118,62)),('dirtdark',(82,62,42)),
           ('dirt',(146,116,78)),('sand',(190,164,112)),('protossbase',(178,170,146)),
           ('shakurascity6',(132,146,150)),('shakurascity7',(104,116,128)),
           ('shakurascity',(92,104,118)),('city',(128,132,136)),('temple',(166,154,122)),
           ('stone',(126,124,116)),('rock',(104,98,90)),('creep',(92,62,96)),
           ('lava',(150,62,34)),('snow',(214,222,226)),('ice',(164,198,214)),
           ('void',(54,48,82)),('endion',(112,126,88))]
    for k,c in rules:
        if k in n: return c
    return (112,116,92)

def _terrain_image(cl,hg,textures=None,top=None,weights=None):
    H,W=cl.shape; img=np.zeros((H,W,3),float)
    for k,c in LEVEL_COL.items(): img[cl==k]=c
    if weights is not None and textures:
        cols=np.array([texture_color(n) for n in textures],float)
        # weights are vertex-grid; sample cell centres.
        w=weights[:,:H,:W]
        tex=np.tensordot(w,cols,axes=(0,0))
        land=cl>0; img[land]=tex[land]
    elif top is not None and textures:
        th,tw=min(H,top.shape[0]),min(W,top.shape[1])
        cols=np.array([texture_color(n) for n in textures],float)
        idx=np.clip(top[:th,:tw],0,len(cols)-1); tex=cols[idx]
        land=cl[:th,:tw]>0; img[:th,:tw][land]=tex[land]
    # Level tint + cliff-edge darkening make plateaus/coast read at minimap size.
    for k in (2,3,4): img[cl==k]*=1.0+0.07*(k-1)
    edge=np.zeros((H,W),bool); edge[:-1]|=cl[:-1]!=cl[1:]; edge[1:]|=cl[:-1]!=cl[1:]
    edge[:,:-1]|=cl[:,:-1]!=cl[:,1:]; edge[:,1:]|=cl[:,:-1]!=cl[:,1:]
    img[edge]*=0.48
    gy,gx=np.gradient(hg[:H,:W]); shade=np.clip(1.0+(gx-gy)*0.28,0.62,1.28)
    return img*shade[:,:,None]

def render_map(m, out, scale=4, labels=True):
    mi = m.mapinfo(); W, H = mi['width'], mi['height']
    lv, hg = m.heightmap(); cl = A.cell_levels(lv)
    textures, top = m.texture_grid() if hasattr(m,'texture_grid') else ([],None)
    img = _terrain_image(cl,hg,textures,top)
    play = np.zeros((H, W), bool); L, B, R, T = mi['playable']; play[B:T, L:R] = True
    img[~play] *= 0.45
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)[::-1]).resize((W*scale, H*scale), Image.NEAREST)
    d = ImageDraw.Draw(im)
    def P(x, y): return x*scale, (H - y)*scale
    for o in m.objects():
        t = o.get('UnitType') or o.get('Type') or ''; x, y = [float(v) for v in o.get('Position').split(',')[:2]]
        if o.tag == 'ObjectDoodad':
            px, py = P(x, y); d.ellipse((px-1,py-1,px+1,py+1), fill=(46,72,44)); continue
        if A.is_mineral(t): c, r = (90, 170, 255), 0.9
        elif A.is_geyser(t): c, r = (60, 220, 90), 1.5
        elif A.is_tower(t): c, r = (255, 255, 255), 1.2
        elif t.startswith('Destructible'): c, r = (200, 120, 60), 1.2
        elif o.tag == 'ObjectPoint' and t == 'StartLoc': c, r = (255, 60, 60), 2.5
        elif o.tag == 'ObjectUnit' and o.get('Player'):
            c=(40,220,255) if o.get('Player')=='1' else (255,64,54) if o.get('Player')=='2' else (210,210,210)
            r=1.7 if t in ('Pylon','PhotonCannon','ShieldBattery','Hatchery','Nexus','CommandCenter','SpawningPool','RoachWarren','SpineCrawler','SporeCrawler') else 0.8
        else: continue
        px, py = P(x, y); d.ellipse((px - r*scale, py - r*scale, px + r*scale, py + r*scale), fill=c)
    if labels:
        d.rectangle((6,6,292,48),fill=(12,16,20),outline=(220,220,220))
        d.text((12,10),'cyan=player  red=enemy  blue=minerals  green=gas',fill=(240,240,240))
        d.text((12,28),'pale route/aprons, dark nests/ravine, blue water/void',fill=(240,240,240))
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
    img = _terrain_image(cl,h,terrain.textures,weights=terrain.blend_weights())
    for u in units:
        if A.is_mineral(u['type']): c=(90,170,255)
        elif A.is_geyser(u['type']): c=(60,220,90)
        elif u['type'] in ('Pylon','PhotonCannon','ShieldBattery','Hatchery','Nexus','CommandCenter'):
            c=(40,220,255) if u.get('player')==1 else (255,64,54) if u.get('player')==2 else None
        else: c=None
        if c:
            x,y=int(u['x']),int(u['y']); img[max(0,y-1):y+2,max(0,x-1):x+2]=c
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
