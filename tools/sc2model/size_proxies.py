#!/usr/bin/env python3
"""Size-reference sprites (simplified Zergling, Hydralisk, Ultralisk silhouettes) for size sheets of new unit models.

  python3 tools/sc2model/size_proxies.py sheet --out sheet.png [--model model.obj|model.glb --model-name Name]
        [--model-scale S] [--model-radius R] [--model-selection S] [--px-per-unit 220] [--light]
  python3 tools/sc2model/size_proxies.py check            # committed sprites and data file are consistent

The proxies are simplified 2D side-view silhouettes traced from the stock models, minimally altered (single-colour PNG with alpha) in tools/sc2model/size_proxies/, drawn at the stock
heights and with the stock radii from data/unit_size_proxies.json. They are not the stock models and contain no model
data. Plain Python only (Pillow for PNG output); no Blender.
The new model, if given, is drawn as a shaded side view (front -Y on the left); the sprites face right.
"""
import argparse, json, math, os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, 'data', 'unit_size_proxies.json')
ASSET_DIR = os.path.join(ROOT, 'tools', 'sc2model', 'size_proxies')
ALPHA_MIN = 8          # alpha above which a pixel counts as part of the sprite


def load():
    with open(DATA, encoding='utf8') as f:
        return json.load(f)


def sprite_path(p):
    return os.path.join(ROOT, p['png'])


def load_sprite(p):
    from PIL import Image
    im = Image.open(sprite_path(p)).convert('RGBA')
    bb = im.getchannel('A').point(lambda v: 255 if v > ALPHA_MIN else 0).getbbox()
    return im, bb


def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _norm(a):
    l = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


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


def _font(size, bold=False):
    from PIL import ImageFont
    for name in (['DejaVuSans-Bold.ttf'] if bold else ['DejaVuSans.ttf']):
        for d in ('/usr/share/fonts/truetype/dejavu/', '/usr/share/fonts/dejavu/', ''):
            try: return ImageFont.truetype(d + name, size)
            except OSError: pass
    return ImageFont.load_default()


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




# ---------------------------------------------------------------- model side view (shaded)
MODEL_COLOUR = (110, 190, 130)
LIGHT = (-0.35, -0.45, 0.82)


def _side(v):
    """Side view: screen right = +Y (front -Y on the left), screen up = +Z, depth towards camera = +X."""
    return (v[1], v[2], v[0])


def _shaded_model(verts, faces):
    P = [_side(v) for v in verts]
    out = []
    for fc in faces:
        a, b, c = verts[fc[0]], verts[fc[1]], verts[fc[2]]
        n = _norm(_cross(_sub(b, a), _sub(c, a)))
        nv = _sub(_side(n), _side((0, 0, 0)))
        sh = 0.50 + 0.50 * abs(_dot(nv, LIGHT))
        col = tuple(int(min(255, ch * sh + 14)) for ch in MODEL_COLOUR)
        out.append((sum(P[k][2] for k in fc) / len(fc), [(P[k][0], P[k][1]) for k in fc], col))
    out.sort(key=lambda t: t[0])
    return out


def _font(size, bold=False):
    from PIL import ImageFont
    for name in (['DejaVuSans-Bold.ttf'] if bold else ['DejaVuSans.ttf']):
        for d in ('/usr/share/fonts/truetype/dejavu/', '/usr/share/fonts/dejavu/', ''):
            try: return ImageFont.truetype(d + name, size)
            except OSError: pass
    return ImageFont.load_default()


def _dashed_ellipse(d, box, fill, width=3, dash=14, gap=9):
    x0, y0, x1, y1 = box
    a, b = (x1 - x0) / 2, (y1 - y0) / 2
    per = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
    n = max(int(per), 64)
    ang = 0.0
    on = dash / per * 360
    off = gap / per * 360
    while ang < 360:
        d.arc(box, ang, min(ang + on, 360), fill=fill, width=width)
        ang += on + off


# ---------------------------------------------------------------- sheet
def render_sheet(out, model=None, model_name='New model', model_scale=1.0, model_radius=None, model_selection=None,
                 px_per_unit=220, light=False):
    from PIL import Image, ImageDraw
    data = load()
    items = []
    for p in data['proxies']:
        im, bb = load_sprite(p)
        items.append(dict(kind='proxy', name=p['label'], sprite=im, bbox=bb, h=p['height'],
                          radius=p['radius'], inner=p['inner_radius'], sel=p['selection_radius_x_scale']))
    if model:
        v, f = read_model(model)
        v = [(x * model_scale, y * model_scale, z * model_scale) for x, y, z in v]
        if not v: raise SystemExit('no vertices found in %s' % model)
        zmin = min(p[2] for p in v)
        items.append(dict(kind='model', name=model_name, verts=v, faces=f,
                          h=max(p[2] for p in v) - min(0.0, zmin), radius=model_radius, inner=None, sel=model_selection))
    S = float(px_per_unit)
    top_h = max(max(it['h'] for it in items), 2.5)
    bar_max = math.ceil(top_h / 0.25) * 0.25
    margin_l, bar_w, gap = 40, 110, 70
    head = 150
    ell_h = 70            # space below ground line for selection ellipses
    label_h = 190         # labels below the ellipses, with margin at the bottom
    fS = _font(19)
    cols, widths = [], []
    for it in items:
        if it['kind'] == 'proxy':
            bb = it['bbox']
            w_units = (bb[2] - bb[0]) / float(bb[3] - bb[1]) * it['h']
        else:
            ys = [q[1] for q in it['verts']]
            w_units = max(ys) - min(ys)
        widths.append(w_units)
        half_sel = max([it['sel'] or 0, it['radius'] or 0])
        cols.append(max(w_units * S, 2 * half_sel * S, 250) + 70)   # + room for the height marker
    W = int(margin_l + bar_w + gap + sum(c + gap for c in cols) + 20)
    GY = int(head + bar_max * S + 10)
    H = int(GY + ell_h + label_h)
    if light:
        BG, FG, MUT, GRID = (236, 236, 238), (30, 30, 36), (90, 92, 102), (200, 202, 210)
        PROXY, MODEL, SEL, RAD = (110, 70, 130), (30, 130, 60), (190, 140, 20), (30, 110, 180)
    else:
        BG, FG, MUT, GRID = (34, 36, 42), (235, 235, 238), (165, 168, 178), (70, 73, 84)
        PROXY, MODEL, SEL, RAD = (205, 180, 150), (120, 215, 140), (240, 200, 90), (120, 190, 240)
    img = Image.new('RGBA', (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    fT, fH, fN = _font(26, True), _font(20), _font(24, True)
    d.text((margin_l, 24), 'Unit size references: simplified stock-unit silhouettes (side view, one shared scale)', font=fT, fill=FG)
    d.text((margin_l, 64), 'Heights in world units from ground z = 0. Simplified silhouettes traced from the stock models, minimally altered.', font=fH, fill=MUT)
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
    for it, cw, w_units in zip(items, cols, widths):
        cx = x + (cw - 70) / 2
        col = PROXY if it['kind'] == 'proxy' else MODEL
        if it['kind'] == 'proxy':
            im, bb = it['sprite'], it['bbox']
            px_h = it['h'] * S                                   # visible sprite height in pixels
            sc = px_h / float(bb[3] - bb[1])
            nw, nh = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
            rs = im.resize((nw, nh), Image.LANCZOS)
            # visible bottom (bb[3]) on the ground line, visible centre on cx
            left = cx - ((bb[0] + bb[2]) / 2.0) * sc
            top = GY - bb[3] * sc
            img.alpha_composite(rs, (int(round(left)), int(round(top))))
        else:
            ys = [q[1] for q in it['verts']]
            mid = (max(ys) + min(ys)) / 2
            for depth, pts, c in _shaded_model(it['verts'], it['faces']):
                d.polygon([(cx + (px - mid) * S, GY - pz * S) for px, pz in pts], fill=c)
        # height marker
        yt = GY - it['h'] * S
        xr = cx + max(w_units / 2, it['sel'] or 0, it['radius'] or 0) * S + 14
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
        if it['kind'] == 'proxy':
            d.text((cx, ly), it['name'], font=fN, fill=col, anchor='ma')
            d.text((cx, ly + 30), 'simplified silhouette', font=fS, fill=col, anchor='ma')
            ly += 30
        else:
            d.text((cx, ly), it['name'], font=fN, fill=col, anchor='ma')
        lines = ['Height %.3f' % it['h']]
        if it['kind'] == 'model': lines.append('Scale x%.3f' % model_scale)
        lines.append('Radius %s' % ('%.3f' % it['radius'] if it['radius'] else 'not set'))
        if it['kind'] == 'proxy' and it['inner']: lines.append('InnerRadius %.3f' % it['inner'])
        lines.append('Selection r %s' % (('~%.3f' % it['sel']) if it['sel'] else 'not set'))
        for i, ln in enumerate(lines):
            d.text((cx, ly + 38 + i * 25), ln, font=fS, fill=FG if i == 0 else MUT, anchor='ma')
        x += cw + gap
    img.convert('RGB').save(out)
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
    s.add_argument('--light', action='store_true', help='light background (for checking sprite edges)')
    sub.add_parser('check', help='verify committed sprites and data file')
    a = ap.parse_args(argv)
    if a.cmd == 'sheet':
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        print('SHEET', render_sheet(a.out, a.model, a.model_name, a.model_scale, a.model_radius, a.model_selection, a.px_per_unit, a.light))
        return 0
    bad = 0
    data = load()
    ids = [p['id'] for p in data['proxies']]
    ok = ids == ['Zergling', 'Hydralisk', 'Ultralisk']
    print('OK  ' if ok else 'FAIL', 'proxy ids %s' % ids); bad += not ok
    for p, h in zip(data['proxies'], (0.554, 1.358, 2.318)):
        ok = abs(p['height'] - h) < 1e-9
        print('OK  ' if ok else 'FAIL', '%s height %.3f' % (p['id'], p['height'])); bad += not ok
        path = sprite_path(p)
        if not os.path.isfile(path):
            print('FAIL', 'missing sprite %s' % p['png']); bad += 1; continue
        from PIL import Image
        im = Image.open(path)
        has_alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
        im = im.convert('RGBA')
        al = im.getchannel('A')
        bb = al.point(lambda v: 255 if v > ALPHA_MIN else 0).getbbox()
        corners = [al.getpixel(c) for c in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1))]
        transp = sum(1 for v in al.tobytes() if v <= ALPHA_MIN) / float(im.width * im.height)
        tight = bb is not None and bb[0] <= 3 and bb[1] <= 3 and im.width - bb[2] <= 3 and im.height - bb[3] <= 3
        ok = has_alpha and max(corners) <= ALPHA_MIN and transp > 0.2 and tight and im.height <= 512
        print('OK  ' if ok else 'FAIL', '%s sprite %dx%d, alpha %s, transparent %.0f %%, corners %s, tight %s' % (
            p['id'], im.width, im.height, has_alpha, transp * 100, corners, tight)); bad += not ok
        size = os.path.getsize(path)
        ok = size <= 200_000
        print('OK  ' if ok else 'FAIL', '%s sprite file %.0f KB' % (p['id'], size / 1024.0)); bad += not ok
    leftovers = [f for f in os.listdir(ASSET_DIR) if f.endswith(('.obj', '.svg'))]
    if leftovers:
        print('WARN', 'retired proxy files still present: %s' % ', '.join(sorted(leftovers)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
