#!/usr/bin/env python3
"""Generic size-reference proxies (Zergling, Hydralisk, Ultralisk) for size sheets of new unit models.

  python3 tools/sc2model/size_proxies.py sheet --out sheet.png [--model model.obj|model.glb --model-name Name]
        [--model-radius R] [--model-selection S] [--px-per-unit 220]
  python3 tools/sc2model/size_proxies.py write-assets      # regenerate the committed OBJ proxies and side-view SVG
  python3 tools/sc2model/size_proxies.py check            # committed assets match data/unit_size_proxies.json

The proxies are abstract primitives (low capsule, upright capsule, wide mound) with the stock heights and radii
from data/unit_size_proxies.json. They contain no model data. Plain Python only (Pillow for PNG output); no Blender.
Axes follow the model convention: -Y forward, +Z up, feet at z = 0; 1 unit = 1 world unit.
"""
import argparse, json, math, os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, 'data', 'unit_size_proxies.json')
ASSET_DIR = os.path.join(ROOT, 'tools', 'sc2model', 'size_proxies')
SEG = 16          # segments around a proxy
RINGS = 6         # rings per capsule hemisphere / mound


def load():
    with open(DATA, encoding='utf8') as f:
        return json.load(f)


# ---------------------------------------------------------------- geometry (pure Python)
def _mesh_low_capsule(p):
    """Horizontal capsule along Y: tube radius = height / 2, total length = proxy_length."""
    r = p['height'] / 2.0
    half = max(p['proxy_length'] / 2.0 - r, 0.0)
    rx = p['proxy_width'] / 2.0
    verts, faces = [], []
    # rings along the axis: back hemisphere, tube, front hemisphere; cross-section ellipse (rx, r)
    stations = []
    for i in range(RINGS + 1):
        a = -math.pi / 2 + (math.pi / 2) * i / RINGS          # back cap: -90..0 deg
        stations.append((half + r * 0 + math.sin(0) , 0))
    stations = []
    for i in range(RINGS):
        a = math.pi / 2 * i / RINGS
        stations.append((half + r * math.sin(a), math.cos(a), +1))
    stations.append((half, 1.0, +1))
    stations.append((-half, 1.0, -1))
    for i in range(1, RINGS + 1):
        a = math.pi / 2 * i / RINGS
        stations.append((-half - r * math.sin(a), math.cos(a), -1))
    ring_idx = []
    for y, k, _ in stations:
        if k < 1e-6:
            verts.append((0.0, y, r)); ring_idx.append([len(verts) - 1] * SEG); continue
        idx = []
        for s in range(SEG):
            t = 2 * math.pi * s / SEG
            idx.append(len(verts)); verts.append((rx * k * math.cos(t), y, r + r * k * math.sin(t)))
        ring_idx.append(idx)
    for a, b in zip(ring_idx, ring_idx[1:]):
        for s in range(SEG):
            n = (s + 1) % SEG
            quad = [a[s], a[n], b[n], b[s]]
            uniq = []
            for q in quad:
                if q not in uniq: uniq.append(q)
            if len(uniq) >= 3: faces.append(tuple(uniq))
    return verts, faces


def _mesh_upright_capsule(p):
    r = p['proxy_width'] / 2.0
    h = p['height']
    zc0, zc1 = r, h - r
    verts, faces, rings = [], [], []
    stations = []
    for i in range(RINGS + 1):
        a = -math.pi / 2 + (math.pi / 2) * i / RINGS
        stations.append((zc0 + r * math.sin(a), math.cos(a)))
    for i in range(1, RINGS + 1):
        a = (math.pi / 2) * i / RINGS
        stations.append((zc1 + r * math.sin(a), math.cos(a)))
    for z, k in stations:
        if k < 1e-6:
            verts.append((0.0, 0.0, z)); rings.append([len(verts) - 1] * SEG); continue
        idx = []
        for s in range(SEG):
            t = 2 * math.pi * s / SEG
            idx.append(len(verts)); verts.append((r * k * math.cos(t), r * k * math.sin(t), z))
        rings.append(idx)
    for a, b in zip(rings, rings[1:]):
        for s in range(SEG):
            n = (s + 1) % SEG
            uniq = []
            for q in (a[s], a[n], b[n], b[s]):
                if q not in uniq: uniq.append(q)
            if len(uniq) >= 3: faces.append(tuple(uniq))
    return verts, faces


def _mesh_wide_mound(p):
    rx, ry, h = p['proxy_width'] / 2.0, p['proxy_length'] / 2.0, p['height']
    verts, faces, rings = [(0.0, 0.0, h)], [], []
    for i in range(1, RINGS + 1):
        a = (math.pi / 2) * i / RINGS          # from top to base
        k, z = math.sin(a), h * math.cos(a)
        idx = []
        for s in range(SEG):
            t = 2 * math.pi * s / SEG
            idx.append(len(verts)); verts.append((rx * k * math.cos(t), ry * k * math.sin(t), z))
        rings.append(idx)
    for s in range(SEG):
        faces.append((0, rings[0][s], rings[0][(s + 1) % SEG]))
    for a, b in zip(rings, rings[1:]):
        for s in range(SEG):
            n = (s + 1) % SEG
            faces.append((a[s], a[n], b[n], b[s]))
    base = rings[-1][:]
    c = len(verts); verts.append((0.0, 0.0, 0.0))
    for s in range(SEG):
        faces.append((c, base[(s + 1) % SEG], base[s]))
    return verts, faces


SHAPES = {'low_capsule': _mesh_low_capsule, 'upright_capsule': _mesh_upright_capsule, 'wide_mound': _mesh_wide_mound}


def proxy_mesh(p):
    return SHAPES[p['shape']](p)


def obj_text(p):
    verts, faces = proxy_mesh(p)
    out = ['# %s size proxy: abstract %s, height %.3f world units. Generic primitive, no model data.' % (p['label'], p['shape'], p['height']),
           '# Axes: -Y forward, +Z up, feet at z = 0. Generated by tools/sc2model/size_proxies.py write-assets.',
           'o %s_proxy' % p['id']]
    for x, y, z in verts:
        out.append('v %.5f %.5f %.5f' % (x + 0.0, y + 0.0, z + 0.0))
    for f in faces:
        out.append('f ' + ' '.join(str(i + 1) for i in f))
    return '\n'.join(out) + '\n'


# ---------------------------------------------------------------- model import (OBJ / GLB, plain Python)
def read_obj(path):
    verts, faces = [], []
    for ln in open(path, encoding='utf8', errors='replace'):
        t = ln.split()
        if not t: continue
        if t[0] == 'v': verts.append(tuple(float(v) for v in t[1:4]))
        elif t[0] == 'f':
            idx = [int(x.split('/')[0]) for x in t[1:]]
            idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
            faces.append(tuple(idx))
    return verts, faces


_COMP = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
_NUM = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def _glb_chunks(path):
    b = open(path, 'rb').read()
    magic, ver, length = struct.unpack_from('<III', b, 0)
    if magic != 0x46546C67: raise ValueError('not a GLB file: %s' % path)
    off, js, bin_ = 12, None, b''
    while off < length:
        clen, ctype = struct.unpack_from('<II', b, off)
        data = b[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A: js = json.loads(data.decode('utf8'))
        elif ctype == 0x004E4942: bin_ = data
        off += 8 + clen
    return js, bin_


def _accessor(g, bin_, i):
    a = g['accessors'][i]
    fmt, size = _COMP[a['componentType']]
    n = _NUM[a['type']]
    bv = g['bufferViews'][a['bufferView']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or size * n
    return [struct.unpack_from('<' + fmt * n, bin_, start + k * stride) for k in range(a['count'])]


def _mat_mul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


def _node_matrix(nd):
    if 'matrix' in nd:
        m = nd['matrix']
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    t = nd.get('translation', [0, 0, 0]); q = nd.get('rotation', [0, 0, 0, 1]); s = nd.get('scale', [1, 1, 1])
    x, y, z, w = q
    rot = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
           [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
           [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    m = [[rot[r][c] * s[c] for c in range(3)] + [t[r]] for r in range(3)]
    return m + [[0, 0, 0, 1]]


def read_glb(path):
    """Static meshes of a GLB in its rest pose (node transforms applied, glTF Y-up converted to Z-up)."""
    g, bin_ = _glb_chunks(path)
    verts, faces = [], []
    ident = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]

    def walk(ni, parent):
        nd = g['nodes'][ni]
        m = _mat_mul(parent, _node_matrix(nd))
        if 'mesh' in nd:
            for prim in g['meshes'][nd['mesh']].get('primitives', []):
                if prim.get('mode', 4) != 4 or 'POSITION' not in prim.get('attributes', {}): continue
                pos = _accessor(g, bin_, prim['attributes']['POSITION'])
                base = len(verts)
                for px, py, pz in pos:
                    wx = m[0][0] * px + m[0][1] * py + m[0][2] * pz + m[0][3]
                    wy = m[1][0] * px + m[1][1] * py + m[1][2] * pz + m[1][3]
                    wz = m[2][0] * px + m[2][1] * py + m[2][2] * pz + m[2][3]
                    verts.append((wx, -wz, wy))       # glTF +Y up -> Z up, glTF +Z -> -Y (forward)
                if 'indices' in prim:
                    ind = [v[0] for v in _accessor(g, bin_, prim['indices'])]
                else:
                    ind = list(range(len(pos)))
                for k in range(0, len(ind) - 2, 3):
                    faces.append((base + ind[k], base + ind[k + 1], base + ind[k + 2]))
        for c in nd.get('children', []):
            walk(c, m)

    scene = g.get('scenes', [{}])[g.get('scene', 0)]
    for ni in scene.get('nodes', range(len(g.get('nodes', [])))):
        walk(ni, ident)
    return verts, faces


def read_model(path):
    low = path.lower()
    if low.endswith('.obj'): return read_obj(path)
    if low.endswith('.glb'): return read_glb(path)
    raise SystemExit('unsupported model format %s: export the model as .obj or .glb first' % os.path.splitext(path)[1])


# ---------------------------------------------------------------- side-view sheet (Pillow)
def _font(size, bold=False):
    from PIL import ImageFont
    for name in (['DejaVuSans-Bold.ttf'] if bold else ['DejaVuSans.ttf']):
        for d in ('/usr/share/fonts/truetype/dejavu/', '/usr/share/fonts/dejavu/', ''):
            try: return ImageFont.truetype(d + name, size)
            except OSError: pass
    return ImageFont.load_default()


def _project(verts, view):
    """Orthographic projection to (horizontal, z). side: look along +X, front is -Y on the left."""
    if view == 'front': return [(v[0], v[2]) for v in verts]
    return [(-v[1], v[2]) for v in verts]


def _convex_hull(pts):
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) <= 2: return pts
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    up = []
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _dashed_ellipse(d, box, fill, width=3, dash=14, gap=9):
    x0, y0, x1, y1 = box
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    per = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
    n = max(int(per), 64)
    step = 360.0 / n
    ang = 0.0
    on = dash / per * 360
    off = gap / per * 360
    while ang < 360:
        d.arc(box, ang, min(ang + on, 360), fill=fill, width=width)
        ang += on + off


def render_sheet(out, model=None, model_name='New model', model_scale=1.0, model_radius=None, model_selection=None,
                 px_per_unit=220, view='side'):
    from PIL import Image, ImageDraw
    data = load()
    items = []
    for p in data['proxies']:
        v, f = proxy_mesh(p)
        items.append(dict(kind='proxy', name=p['label'], pts=_project(v, view), faces=f, verts=v, h=p['height'],
                          radius=p['radius'], inner=p['inner_radius'], sel=p['selection_radius_x_scale']))
    if model:
        v, f = read_model(model)
        v = [(x * model_scale, y * model_scale, z * model_scale) for x, y, z in v]
        if not v: raise SystemExit('no vertices found in %s' % model)
        zmin = min(p[2] for p in v)
        items.append(dict(kind='model', name=model_name, pts=_project(v, view), faces=f, verts=v, zmin=zmin,
                          h=max(p[2] for p in v) - min(0.0, zmin), radius=model_radius, inner=None, sel=model_selection))
    S = float(px_per_unit)
    top_h = max(max(it['h'] for it in items), 2.5)
    bar_max = math.ceil(top_h / 0.25) * 0.25
    margin_l, bar_w, gap = 40, 110, 70
    head = 150
    label_h = 150
    ell_h = 70            # space below ground line for selection ellipses
    # column widths from projected extents
    cols = []
    for it in items:
        xs = [q[0] for q in it['pts']]
        w = (max(xs) - min(xs)) * S
        half_sel = max([it['sel'] or 0, it['radius'] or 0]) * S
        cols.append(max(w, 2 * half_sel, 230))
    W = int(margin_l + bar_w + gap + sum(c + gap for c in cols) + 20)
    GY = int(head + bar_max * S + 10)
    H = int(GY + ell_h + label_h)
    img = Image.new('RGB', (W, H), (34, 36, 42))
    d = ImageDraw.Draw(img)
    FG, MUT, GRID = (235, 235, 238), (165, 168, 178), (70, 73, 84)
    PROXY, MODEL, SEL, RAD = (150, 170, 200), (120, 215, 140), (240, 200, 90), (120, 190, 240)
    fT, fH, fN, fS = _font(26, True), _font(20), _font(26, True), _font(19)
    d.text((margin_l, 24), 'Unit size references: generic proxies (%s view, one shared scale)' % view, font=fT, fill=FG)
    d.text((margin_l, 64), 'Heights in world units from ground z = 0. Proxies are abstract shapes, not the stock models.', font=fH, fill=MUT)
    d.text((margin_l, 94), 'Selection radius: approx., not verified in game. Radius = UnitData Radius.', font=fH, fill=MUT)
    # measuring bar
    bx = margin_l + 60
    d.line([(bx, GY), (bx, GY - bar_max * S)], fill=FG, width=3)
    k = 0
    while k * 0.25 <= bar_max + 1e-9:
        z = k * 0.25
        y = GY - z * S
        big = abs(z - round(z)) < 1e-9
        d.line([(bx - (22 if big else 12), y), (bx + 8, y)], fill=FG if big else MUT, width=3 if big else 2)
        if big:
            d.text((bx - 30, y), '%.2f' % z, font=fS, fill=FG, anchor='rm')
            if z > 0: d.line([(bx + 8, y), (W - 20, y)], fill=GRID, width=1)
        k += 1
    d.line([(margin_l, GY), (W - 20, GY)], fill=FG, width=3)   # ground line
    x = margin_l + bar_w + gap
    for it, cw in zip(items, cols):
        cx = x + cw / 2
        xs = [q[0] for q in it['pts']]
        mid = (max(xs) + min(xs)) / 2
        zbase = 0.0
        if it['kind'] == 'model':
            zbase = min(0.0, it['zmin'])
        def P(q): return (cx + (q[0] - mid) * S, GY - q[1] * S)
        col = PROXY if it['kind'] == 'proxy' else MODEL
        fill = tuple(int(c * 0.55 + 34 * 0.45) for c in col)
        if it['kind'] == 'proxy':
            for f in it['faces']:
                d.polygon([P(it['pts'][i]) for i in f], fill=fill, outline=fill)
            hull = _convex_hull(it['pts'])
            d.line([P(q) for q in hull] + [P(hull[0])], fill=col, width=3)
        else:
            for f in it['faces']:
                d.polygon([P(it['pts'][i]) for i in f], fill=fill)
            d.line([P(q) for q in _convex_hull(it['pts'])] + [P(_convex_hull(it['pts'])[0])], fill=col, width=2)
        # height marker
        top = max(q[1] for q in it['pts'])
        yt = GY - top * S
        xr = cx + max(max(xs) - mid, it['sel'] or 0, it['radius'] or 0) * S + 14
        d.line([(xr, GY), (xr, yt)], fill=col, width=2)
        d.line([(xr - 8, yt), (xr + 8, yt)], fill=col, width=2)
        d.text((xr + 6, yt - 4), '%.3f' % it['h'], font=fS, fill=col, anchor='lm')
        # ground ellipses: radius (blue, thin) and selection (yellow)
        ey = 0.28
        if it['radius']:
            r = it['radius'] * S
            d.ellipse([cx - r, GY - r * ey + 6, cx + r, GY + r * ey + 6], outline=RAD, width=2)
        if it['sel']:
            r = it['sel'] * S
            box = [cx - r, GY - r * ey, cx + r, GY + r * ey]
            if it['kind'] == 'model': _dashed_ellipse(d, box, SEL)
            else: d.ellipse(box, outline=SEL, width=3)
        # labels
        ly = GY + ell_h + 8
        d.text((cx, ly), it['name'], font=fN, fill=col, anchor='ma')
        lines = ['Height %.3f' % it['h']]
        if it['kind'] == 'model': lines.append('Scale x%.3f' % model_scale)
        lines.append('Radius %s' % ('%.3f' % it['radius'] if it['radius'] else 'not set'))
        if it['kind'] == 'proxy' and it['inner']: lines.append('InnerRadius %.3f' % it['inner'])
        lines.append('Selection r %s' % (('~%.3f' % it['sel']) if it['sel'] else 'not set'))
        for i, ln in enumerate(lines):
            d.text((cx, ly + 38 + i * 25), ln, font=fS, fill=FG if i == 0 else MUT, anchor='ma')
        x += cw + gap
    img.save(out)
    return out


# ---------------------------------------------------------------- SVG side view of the proxies
def svg_text():
    data = load()
    S = 200.0
    parts, x = [], 60.0
    GY = 80 + 2.5 * S
    cols = []
    for p in data['proxies']:
        v, f = proxy_mesh(p)
        pts = _project(v, 'side')
        xs = [q[0] for q in pts]
        cols.append((p, pts, f, min(xs), max(xs)))
    width = 60 + 100
    for p, pts, f, a, b in cols:
        width += max((b - a) * S, 2 * p['radius'] * S, 200) + 60
    H = GY + 150
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="DejaVu Sans, sans-serif">' % (width, H, width, H))
    parts.append('<title>Generic size proxies: Zergling, Hydralisk, Ultralisk (side view)</title>')
    parts.append('<rect width="100%" height="100%" fill="#22242a"/>')
    parts.append('<text x="30" y="36" fill="#ebebee" font-size="22" font-weight="bold">Generic size proxies (side view, world units)</text>')
    parts.append('<text x="30" y="60" fill="#a5a8b2" font-size="15">Abstract shapes with stock heights and radii; not the stock models. Selection radius approx., not verified in game.</text>')
    bx = 110
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ebebee" stroke-width="2"/>' % (bx, GY, bx, GY - 2.5 * S))
    k = 0
    while k * 0.25 <= 2.5 + 1e-9:
        z = k * 0.25; y = GY - z * S
        big = abs(z - round(z)) < 1e-9
        parts.append('<line x1="%.1f" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="%d"/>' % (bx - (16 if big else 9), y, bx + 6, y, '#ebebee' if big else '#a5a8b2', 2 if big else 1))
        if big:
            parts.append('<text x="%.1f" y="%.1f" fill="#ebebee" font-size="14" text-anchor="end">%.2f</text>' % (bx - 22, y + 5, z))
            if z > 0: parts.append('<line x1="%d" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#464954" stroke-width="1"/>' % (bx + 6, y, width - 20, y))
        k += 1
    parts.append('<line x1="20" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#ebebee" stroke-width="2"/>' % (GY, width - 20, GY))
    x = bx + 70
    for p, pts, f, a, b in cols:
        cw = max((b - a) * S, 2 * p['radius'] * S, 200)
        cx = x + cw / 2
        mid = (a + b) / 2
        def P(q): return (cx + (q[0] - mid) * S, GY - q[1] * S)
        for fc in f:
            pp = ' '.join('%.2f,%.2f' % P(pts[i]) for i in fc)
            parts.append('<polygon points="%s" fill="#5d6a7e" stroke="#5d6a7e" stroke-width="1"/>' % pp)
        hull = _convex_hull(pts)
        parts.append('<polygon points="%s" fill="none" stroke="#96aac8" stroke-width="2.5"/>' % ' '.join('%.2f,%.2f' % P(q) for q in hull))
        ey = 0.28
        r = p['radius'] * S
        parts.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="none" stroke="#78bef0" stroke-width="1.5"/>' % (cx, GY + 6, r, r * ey))
        r = p['selection_radius_x_scale'] * S
        parts.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="none" stroke="#f0c85a" stroke-width="2.5"/>' % (cx, GY, r, r * ey))
        ly = GY + 70
        parts.append('<text x="%.1f" y="%.1f" fill="#96aac8" font-size="20" font-weight="bold" text-anchor="middle">%s</text>' % (cx, ly, p['label']))
        lab = ['Height %.3f' % p['height'], 'Radius %.3f' % p['radius']]
        if p['inner_radius']: lab.append('InnerRadius %.3f' % p['inner_radius'])
        lab.append('Selection r ~%.3f' % p['selection_radius_x_scale'])
        for i, t in enumerate(lab):
            parts.append('<text x="%.1f" y="%.1f" fill="#d0d2d8" font-size="14" text-anchor="middle">%s</text>' % (cx, ly + 24 + i * 18, t))
        x += cw + 60
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'


def assets():
    out = {}
    for p in load()['proxies']:
        out[os.path.join(ASSET_DIR, os.path.basename(p['obj']))] = obj_text(p)
    out[os.path.join(ASSET_DIR, 'size_proxies_side.svg')] = svg_text()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sheet', help='render a PNG size sheet')
    s.add_argument('--out', required=True)
    s.add_argument('--model', help='new model as .obj or .glb (rest pose, Z up for OBJ)')
    s.add_argument('--model-name', default='New model')
    s.add_argument('--model-scale', type=float, default=1.0, help='factor applied to the model (e.g. its intended model scale)')
    s.add_argument('--model-radius', type=float)
    s.add_argument('--model-selection', type=float)
    s.add_argument('--px-per-unit', type=float, default=220)
    s.add_argument('--view', choices=['side', 'front'], default='side')
    sub.add_parser('write-assets', help='regenerate committed OBJ proxies and SVG')
    sub.add_parser('check', help='verify committed assets match the data file')
    a = ap.parse_args(argv)
    if a.cmd == 'sheet':
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        print('SHEET', render_sheet(a.out, a.model, a.model_name, a.model_scale, a.model_radius, a.model_selection, a.px_per_unit, a.view))
        return 0
    if a.cmd == 'write-assets':
        os.makedirs(ASSET_DIR, exist_ok=True)
        for path, txt in assets().items():
            with open(path, 'w', encoding='utf8') as f: f.write(txt)
            print('WROTE', os.path.relpath(path, ROOT))
        return 0
    bad = 0
    for path, txt in assets().items():
        ok = os.path.isfile(path) and open(path, encoding='utf8').read() == txt
        print('OK  ' if ok else 'DIFF', os.path.relpath(path, ROOT)); bad += not ok
    for p in load()['proxies']:
        v, f = proxy_mesh(p)
        top = max(q[2] for q in v); bot = min(q[2] for q in v)
        ok = abs(top - p['height']) < 1e-6 and abs(bot) < 1e-6
        print('OK  ' if ok else 'FAIL', '%s proxy height %.3f, bottom %.3f' % (p['id'], top, bot)); bad += not ok
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
