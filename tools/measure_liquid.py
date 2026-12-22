#!/usr/bin/env python3
"""Measure the VISIBLE liquid of SC2 maps (rendered-water rule): share of the playable area where the water surface is
actually drawn above the terrain, split into shallow liquid (over walkable ground: ground AND naval units, Sasbe
2026-12-15) and deep liquid (over unwalkable ground: naval only), plus the central share and the largest bodies.
Reads the maps in place; writes nothing into the repository except the optional JSON report.

  python3 tools/measure_liquid.py <map.SC2Map>... [--json out.json]
  python3 tools/measure_liquid.py --stock-json tools/lib/sc2forge/data/cwater_heights.json   regenerate the stock table

Rule (decoded from the map files, playtest feedback: Ephemeron showed NO shallow water although the old parser said 19.1 %):
  1. Liquid can only appear inside t3Water rectangles ('WATR', version, count, 20 zero bytes; 56-byte records: CWater
     id (16 bytes), 24 bytes of saved pointers, float32 x0, y0, x1, y1 in cells).
  2. One absolute surface height per CWater id (<State index="0"><Height>): the map's own WaterData.xml, else the
     stock layers core, liberty, swarm, void, voidmulti following parent=, else core's default entry (9.0). Parsed
     with a real XML parser: self-closing <CWater id="X"/> entries carry no height. (The old regex read past such an
     entry, gave Ephemeron's Shakuras 4.0 to HavenCreep and let Shakuras fall back to 9.0 - above the level-1 ground.)
  3. A cell shows water when it lies inside a rectangle of that id and the surface is more than EPS (0.05) above the
     MEAN of its four corner heights. shallow = visible & walkable (analysis.walkable minus painted no-pathing,
     CellAttribute_Pnp >= 128), deep = visible & not walkable. 'Central' = the middle 40 % box of the playable area.
Static model of the water plane; the editor's water view and the game are the reference."""
import os, sys, json, struct, argparse
import xml.etree.ElementTree as ET
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
from sc2forge import reader, analysis as A

GD = os.environ.get('SC2_GAMEDATA', '/workspace/starcraft2/ref/sdt/mods')
STACK = ('core', 'liberty', 'swarm', 'void', 'voidmulti')
EPS = 0.05

def parse_water(xml):
    """({id: {'parent', 'height'}}, default height or None) from one WaterData.xml text/bytes (self-closing safe)."""
    out, default = {}, None
    if not xml: return out, default
    try: root = ET.fromstring(xml.encode('utf-8') if isinstance(xml, str) else xml)
    except ET.ParseError: return out, default
    for e in root.iter('CWater'):
        h = None
        for st in e.findall('State'):
            if st.get('index', '0') in ('0', ''):
                hv = st.find('Height')
                if hv is not None and hv.get('value') is not None: h = float(hv.get('value'))
        if e.get('default') == '1' and not e.get('id'):
            if h is not None: default = h
            continue
        i = e.get('id')
        if not i: continue
        r = out.setdefault(i, {'parent': None, 'height': None})
        if e.get('parent'): r['parent'] = e.get('parent')
        if h is not None: r['height'] = h
    return out, default

_STOCK = None
def stock_water():
    global _STOCK
    if _STOCK is None:
        merged, default = {}, 9.0
        for layer in STACK:
            p = os.path.join(GD, layer + '.sc2mod', 'base.sc2data', 'GameData', 'WaterData.xml')
            if not os.path.exists(p): continue
            d, dflt = parse_water(open(p, 'rb').read())
            if dflt is not None: default = dflt
            for k, v in d.items():
                r = merged.setdefault(k, {'parent': None, 'height': None})
                if v['parent']: r['parent'] = v['parent']
                if v['height'] is not None: r['height'] = v['height']
        _STOCK = (merged, default)
    return _STOCK

def resolve(wid, layers, default, depth=0):
    """Surface height of CWater wid: first layer (map) wins, then stock, following parent=, else the default."""
    for d in layers:
        r = d.get(wid)
        if r and r['height'] is not None: return r['height']
    for d in layers:
        r = d.get(wid)
        if r and r['parent'] and depth < 8: return resolve(r['parent'], layers, default, depth + 1)
    return default

def stock_heights():
    st, dflt = stock_water()
    return {k: resolve(k, [st], dflt) for k in sorted(st)}

def map_heights(map_water_xml):
    """{id: height} for every id the map or the stock defines, map entries first."""
    st, dflt = stock_water(); mw, _ = parse_water(map_water_xml)
    return {k: resolve(k, [mw, st], dflt) for k in sorted(set(st) | set(mw))}, (mw, st, dflt)

def water_records(blob):
    if not blob or len(blob) < 12: return []
    n = struct.unpack('<I', blob[8:12])[0]; off = 32; recs = []
    for _ in range(n):
        if off + 56 > len(blob): break
        name = blob[off:off + 16].split(b'\0')[0].decode('latin-1'); r = struct.unpack('<4f', blob[off + 40:off + 56])
        recs.append((name, r)); off += 56
    return recs

def pnp_mask(m, W, H):
    d = m.get('CellAttribute_Pnp')
    if not d or len(d) < 4 + W * H: return np.zeros((H, W), bool)
    return np.frombuffer(d[4:4 + W * H], np.uint8).reshape(H, W) >= 128

def _big(msk):
    lab, k = ndi.label(msk, structure=np.ones((3, 3)))
    return int(np.bincount(lab.ravel())[1:].max()) if k else 0

def measure_files(m):
    """m: a reader map object (read_map or read_folder wrapper). Returns shares and masks."""
    _, (mw, st, dflt) = map_heights(m.text('Base.SC2Data\\GameData\\WaterData.xml'))
    lv, hv = m.heightmap(); H, W = hv.shape[0] - 1, hv.shape[1] - 1
    corners = np.stack([hv[:-1, :-1], hv[1:, :-1], hv[:-1, 1:], hv[1:, 1:]]); mean = corners.mean(0)
    L, B, R, T = m.mapinfo()['playable']
    pm = np.zeros((H, W), bool); pm[B:T, L:R] = True
    vis = np.zeros((H, W), bool); rectm = np.zeros((H, W), bool); depth = np.zeros((H, W)); types = {}; invisible = []
    for k, (name, (x0, y0, x1, y1)) in enumerate(water_records(m.get('t3Water'))):
        S = resolve(name, [mw, st], dflt); types[name] = S
        box = np.zeros((H, W), bool); box[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = True
        rectm |= box; wet = box & (mean < S - EPS)
        if not wet.any(): invisible.append((k, name, (x0, y0, x1, y1), S))
        vis |= wet; depth = np.where(wet, np.maximum(depth, S - mean), depth)
    walk = A.walkable(np.asarray(lv, int), hv) & ~pnp_mask(m, W, H)
    vis &= pm; shallow = vis & walk; deep = vis & ~walk
    cw, ch = R - L, T - B; cm = np.zeros((H, W), bool); cm[int(B + 0.3 * ch):int(B + 0.7 * ch), int(L + 0.3 * cw):int(L + 0.7 * cw)] = True
    n = float(pm.sum()); nc = float(max(cm.sum(), 1))
    return dict(size=[W, H], playable_cells=int(n), liquid_types=sorted(types), surface=types,
                liquid_share=round(float(vis.sum()) / n, 3), open_liquid_share=round(float(deep.sum()) / n, 3),
                shallow_liquid_share=round(float(shallow.sum()) / n, 3), central_shallow_share=round(float((shallow & cm).sum()) / nc, 3),
                largest_open_body=_big(deep), largest_liquid_body=_big(vis), largest_shallow_body=_big(shallow),
                invisible_records=invisible, liquid_mask=vis, open_mask=deep, shallow_mask=shallow, rect_mask=rectm & pm, depth=depth)

def read_any(path):
    return reader.read_map(path)          # archive or unpacked folder

def measure(path, stock=None):
    r = measure_files(read_any(path)); r['map'] = os.path.basename(path.rstrip('/')); return r

MASKS = ('liquid_mask', 'open_mask', 'shallow_mask', 'rect_mask', 'depth')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('maps', nargs='*'); ap.add_argument('--json'); ap.add_argument('--stock-json'); a = ap.parse_args()
    if a.stock_json:
        json.dump(dict(note='Stock CWater surface heights of the multiplayer stack (core, Liberty, Swarm, Void, Void Multi WaterData.xml, '
                       'parent= followed, default entry for ids without a height); derived values only, generated by '
                       'tools/measure_liquid.py --stock-json (XML parser; self-closing entries carry no height)', heights=stock_heights()),
                  open(a.stock_json, 'w'), indent=1, sort_keys=True); print('wrote', a.stock_json)
    rows = []
    for p in a.maps:
        try: r = measure(p); [r.pop(k) for k in MASKS]; r.pop('invisible_records'); rows.append(r)
        except Exception as e: rows.append(dict(map=os.path.basename(p), error=str(e)))
    rows.sort(key=lambda r: -r.get('liquid_share', -1))
    for r in rows:
        if 'error' in r: print('%-32s ERROR %s' % (r['map'], r['error'])); continue
        print('%-32s visible %5.1f %%  deep %5.1f %%  shallow %5.1f %% (central %5.1f %%)  largest body %5d (shallow %5d)  %s' % (r['map'], 100 * r['liquid_share'], 100 * r['open_liquid_share'], 100 * r['shallow_liquid_share'], 100 * r['central_shallow_share'], r['largest_liquid_body'], r['largest_shallow_body'], ','.join(r['liquid_types'])))
    if a.json: json.dump(rows, open(a.json, 'w'), indent=1)
