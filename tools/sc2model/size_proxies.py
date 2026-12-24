#!/usr/bin/env python3
"""Size-reference proxies (simplified Zergling-like, Hydralisk-like, Ultralisk-like creatures) for size sheets of new unit models.

  python3 tools/sc2model/size_proxies.py sheet --out sheet.png [--three-quarter] [--model model.obj|model.glb --model-name Name]
        [--model-radius R] [--model-selection S] [--px-per-unit 220]
  python3 tools/sc2model/size_proxies.py write-assets      # regenerate the committed OBJ proxies and side-view SVG
  python3 tools/sc2model/size_proxies.py check            # committed assets match data/unit_size_proxies.json

The proxies are own simplified low-poly reference creatures built from primitives, with the stock heights and radii
from data/unit_size_proxies.json. They contain no model data. Plain Python only (Pillow for PNG output); no Blender.
Axes follow the model convention: -Y forward, +Z up, feet at z = 0; 1 unit = 1 world unit.
"""
import argparse, json, math, os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, 'data', 'unit_size_proxies.json')
ASSET_DIR = os.path.join(ROOT, 'tools', 'sc2model', 'size_proxies')


def load():
    with open(DATA, encoding='utf8') as f:
        return json.load(f)


# ---------------------------------------------------------------- geometry (pure Python)
# Primitive builders: ellipsoids, tapered tubes swept along a polyline, cones. Everything below is authored by hand
# from primitive parameters; nothing is traced or measured from any model file.
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _norm(a):
    l = math.sqrt(_dot(a, a)) or 1.0
    return _mul(a, 1.0 / l)


class _Mesh:
    def __init__(self):
        self.v, self.f, self.part = [], [], []

    def add(self, verts, faces, part='body'):
        o = len(self.v)
        self.v.extend(verts)
        self.f.extend(tuple(i + o for i in f) for f in faces)
        self.part.extend([part] * len(faces))


def _ellipsoid(c, r, seg=10, rings=6, rot=None):
    """Low-poly ellipsoid; rot is an optional function applied to local offsets."""
    verts, faces = [], []
    def put(p):
        if rot: p = rot(p)
        verts.append(_add(c, p))
    put((0, 0, r[2]))
    rows = []
    for i in range(1, rings):
        a = math.pi * i / rings
        row = []
        for s in range(seg):
            t = 2 * math.pi * s / seg
            row.append(len(verts)); put((r[0] * math.sin(a) * math.cos(t), r[1] * math.sin(a) * math.sin(t), r[2] * math.cos(a)))
        rows.append(row)
    bot = len(verts); put((0, 0, -r[2]))
    for s in range(seg):
        faces.append((0, rows[0][s], rows[0][(s + 1) % seg]))
    for a, b in zip(rows, rows[1:]):
        for s in range(seg):
            n = (s + 1) % seg
            faces.append((a[s], b[s], b[n], a[n]))
    for s in range(seg):
        faces.append((bot, rows[-1][(s + 1) % seg], rows[-1][s]))
    return verts, faces


def _catmull(points, n):
    """Smooth polyline through the control points (Catmull-Rom), n samples per span."""
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(n):
            t = k / n
            q = []
            for d in range(3):
                q.append(0.5 * ((2 * p1[d]) + (-p0[d] + p2[d]) * t + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t * t
                                + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t ** 3))
            out.append(tuple(q))
    out.append(tuple(points[-1]))
    return out


def _sweep(path, radii, seg=8, flat=1.0, up=(0, 0, 1), caps=True, flat_axis='normal'):
    """Tapered tube swept along a polyline. radii: one radius per path point. flat < 1 flattens the cross-section
    along the local 'up' axis (blades). Returns verts, faces."""
    n = len(path)
    verts, faces = [], []
    rings = []
    ref = up
    for i in range(n):
        if i == 0: tg = _sub(path[1], path[0])
        elif i == n - 1: tg = _sub(path[-1], path[-2])
        else: tg = _sub(path[i + 1], path[i - 1])
        tg = _norm(tg)
        side = _cross(tg, ref)
        if _dot(side, side) < 1e-8: side = _cross(tg, (1, 0, 0))
        side = _norm(side)
        nrm = _norm(_cross(side, tg))
        r = radii[i]
        if r <= 1e-6:
            rings.append([len(verts)] * seg); verts.append(tuple(path[i])); continue
        idx = []
        for s in range(seg):
            t = 2 * math.pi * s / seg
            if flat_axis == 'side':   # flattened sideways: broad in the plane of the curve (blades seen from the side)
                off = _add(_mul(side, r * flat * math.cos(t)), _mul(nrm, r * math.sin(t)))
            else:
                off = _add(_mul(side, r * math.cos(t)), _mul(nrm, r * flat * math.sin(t)))
            idx.append(len(verts)); verts.append(_add(path[i], off))
        rings.append(idx)
    for a, b in zip(rings, rings[1:]):
        for s in range(seg):
            m = (s + 1) % seg
            uniq = []
            for q in (a[s], a[m], b[m], b[s]):
                if q not in uniq: uniq.append(q)
            if len(uniq) >= 3: faces.append(tuple(uniq))
    if caps:
        for ring, p, flip in ((rings[0], path[0], True), (rings[-1], path[-1], False)):
            if len(set(ring)) == 1: continue
            c = len(verts); verts.append(tuple(p))
            for s in range(seg):
                m = (s + 1) % seg
                faces.append((c, ring[m], ring[s]) if flip else (c, ring[s], ring[m]))
    return verts, faces


def _limb(m, pts, radii, part='limb', seg=7, flat=1.0, smooth=4, up=(0, 0, 1), flat_axis='normal'):
    path = _catmull(pts, smooth) if len(pts) > 2 else [tuple(p) for p in pts]
    # resample radii along the smoothed path
    rs = []
    total = len(path) - 1
    for i in range(len(path)):
        u = i / total * (len(radii) - 1)
        k = min(int(u), len(radii) - 2)
        rs.append(radii[k] + (radii[k + 1] - radii[k]) * (u - k))
    m.add(*_sweep(path, rs, seg=seg, flat=flat, up=up, flat_axis=flat_axis), part=part)


def _mirror(pts):
    return [(-p[0], p[1], p[2]) for p in pts]


def _blade(m, pts, widths, thick=0.22, part='blade'):
    """Flat curved blade in a vertical plane: broad along the curve, thin sideways, tapering to a point."""
    _limb(m, pts, widths, part=part, seg=6, flat=thick, smooth=6, flat_axis='side')


def _rot_y(pitch):
    c, s = math.cos(pitch), math.sin(pitch)
    return lambda p: (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)


def creature_zergling():
    """Small, low, forward-leaning six-legged critter with raised scythe blades on the back and a small jawed head."""
    m = _Mesh()
    m.add(*_ellipsoid((0, 0.16, 0.24), (0.15, 0.24, 0.12), seg=10, rings=6), part='body')       # abdomen
    m.add(*_ellipsoid((0, -0.10, 0.27), (0.13, 0.15, 0.11), seg=10, rings=6), part='body')      # thorax
    m.add(*_ellipsoid((0, -0.31, 0.21), (0.085, 0.11, 0.075), seg=8, rings=5), part='head')     # head
    # jaws: upper jaw and open lower jaw pointing forward (-Y)
    _limb(m, [(0.0, -0.36, 0.225), (0.0, -0.47, 0.20)], [0.055, 0.012], part='jaw', seg=6)
    _limb(m, [(0.0, -0.35, 0.17), (0.0, -0.45, 0.135)], [0.04, 0.01], part='jaw', seg=6)
    # six legs: front, middle, rear pairs
    for y0, fwd in ((-0.16, -0.10), (-0.02, 0.0), (0.16, 0.10)):
        leg = [(0.10, y0, 0.24), (0.20, y0 + fwd * 0.5, 0.17), (0.19, y0 + fwd, 0.03)]
        _limb(m, leg, [0.045, 0.035, 0.018], part='leg', seg=6)
        _limb(m, _mirror(leg), [0.045, 0.035, 0.018], part='leg', seg=6)
    # raised scythe blades on the back, sweeping up and forward
    bl = [(0.07, 0.10, 0.32), (0.10, 0.22, 0.46), (0.11, 0.20, 0.60), (0.10, 0.04, 0.67), (0.08, -0.16, 0.62)]
    _blade(m, bl, [0.04, 0.10, 0.12, 0.09, 0.004], thick=0.18)
    _blade(m, _mirror(bl), [0.04, 0.10, 0.12, 0.09, 0.004], thick=0.18)
    # short tail spike
    _limb(m, [(0, 0.36, 0.25), (0, 0.50, 0.30)], [0.04, 0.005], part='tail', seg=6)
    return m


def creature_hydralisk():
    """Upright serpentine body rising from a coiled tail, broad hood with spines, two forward scythe arms."""
    m = _Mesh()
    # coiled tail lying on the ground: spiral tube
    coil = []
    steps = 22
    for i in range(steps + 1):
        t = i / steps
        a = -0.4 + t * 2.2 * 2 * math.pi * 0.5
        rr = 0.30 - 0.16 * t
        coil.append((rr * math.cos(a), 0.10 + rr * math.sin(a), 0.07 + 0.05 * t))
    radii = [0.035 + 0.045 * (i / steps) for i in range(steps + 1)]
    m.add(*_sweep(coil, radii, seg=8), part='coil')
    # serpentine body rising up and leaning forward
    body = [(0.0, 0.10, 0.10), (0.0, 0.20, 0.40), (0.0, 0.16, 0.70), (0.0, 0.02, 0.95), (0.0, -0.10, 1.08)]
    _limb(m, body, [0.085, 0.11, 0.12, 0.11, 0.09], part='body', seg=10, smooth=6)
    # head
    m.add(*_ellipsoid((0, -0.19, 1.12), (0.09, 0.15, 0.075), seg=8, rings=5), part='head')
    _limb(m, [(0.0, -0.28, 1.09), (0.0, -0.40, 1.05)], [0.045, 0.008], part='jaw', seg=6)
    # broad hood / head crest: flattened wide shell behind the head, tilted back
    m.add(*_ellipsoid((0, 0.02, 1.16), (0.30, 0.07, 0.22), seg=12, rings=6, rot=_rot_y(-0.35)), part='hood')
    # spines on the hood edge
    for sx, sz, dx in ((-0.27, 1.08, -0.10), (0.27, 1.08, 0.10), (-0.22, 1.27, -0.07), (0.22, 1.27, 0.07),
                       (-0.10, 1.36, -0.03), (0.10, 1.36, 0.03), (0.0, 1.39, 0.0)):
        _limb(m, [(sx * 0.8, 0.04, sz - 0.06), (sx + dx, 0.12, sz + 0.08)], [0.03, 0.004], part='spine', seg=5, smooth=1)
    # two forward scythe arms
    for sgn in (1, -1):
        arm = [(sgn * 0.09, -0.04, 0.92), (sgn * 0.17, -0.16, 0.84)]
        _limb(m, arm, [0.04, 0.03], part='arm', seg=6)
        sc = [(sgn * 0.17, -0.16, 0.84), (sgn * 0.19, -0.32, 0.78), (sgn * 0.18, -0.48, 0.84), (sgn * 0.15, -0.56, 0.98)]
        _blade(m, sc, [0.045, 0.085, 0.065, 0.004], thick=0.22, part='arm')
    return m


def creature_ultralisk():
    """Huge bulky beast on thick legs, low-slung armoured back plates, two large curved sickle tusks sweeping forward."""
    m = _Mesh()
    m.add(*_ellipsoid((0, 0.15, 0.95), (0.62, 0.85, 0.55), seg=12, rings=7), part='body')
    # armoured back plates, overlapping along the spine
    for y, z, rx, ry in ((0.70, 1.36, 0.50, 0.30), (0.35, 1.45, 0.56, 0.30), (0.0, 1.46, 0.56, 0.28), (-0.32, 1.38, 0.48, 0.26)):
        m.add(*_ellipsoid((0, y, z), (rx, ry, 0.16), seg=10, rings=5), part='plate')
    # head, low and forward
    m.add(*_ellipsoid((0, -0.78, 0.78), (0.36, 0.34, 0.30), seg=10, rings=6), part='head')
    _limb(m, [(0.0, -1.02, 0.66), (0.0, -1.22, 0.58)], [0.16, 0.05], part='jaw', seg=6)
    # four thick legs
    for y0, fwd in ((-0.35, -0.12), (0.55, 0.15)):
        for sgn in (1, -1):
            leg = [(sgn * 0.48, y0, 0.80), (sgn * 0.70, y0 + fwd * 0.5, 0.45), (sgn * 0.66, y0 + fwd, 0.08)]
            _limb(m, leg, [0.22, 0.17, 0.15], part='leg', seg=8)
    # two very large curved sickle tusks from the sides of the head, sweeping forward and inward
    for sgn in (1, -1):
        tk = [(sgn * 0.34, -0.72, 0.86), (sgn * 0.62, -1.05, 0.80), (sgn * 0.66, -1.45, 0.95),
              (sgn * 0.50, -1.78, 1.20), (sgn * 0.30, -1.90, 1.42)]
        _blade(m, tk, [0.13, 0.15, 0.12, 0.08, 0.006], thick=0.45, part='tusk')
    # small tail
    _limb(m, [(0, 0.95, 0.95), (0, 1.25, 0.85)], [0.14, 0.03], part='tail', seg=6)
    return m


CREATURES = {'zergling_like': creature_zergling, 'hydralisk_like': creature_hydralisk, 'ultralisk_like': creature_ultralisk}


def proxy_mesh(p):
    """Creature mesh scaled uniformly so its top is exactly p['height'] and its lowest point is z = 0."""
    m = CREATURES[p['shape']]()
    top = max(q[2] for q in m.v); bot = min(q[2] for q in m.v)
    s = p['height'] / (top - bot)
    verts = [(round(q[0] * s, 5) + 0.0, round(q[1] * s, 5) + 0.0, round((q[2] - bot) * s, 5) + 0.0) for q in m.v]
    # rounding can move the extremes by a tiny amount; pin them exactly
    zt = max(q[2] for q in verts); zb = min(q[2] for q in verts)
    verts = [(x, y, 0.0 if z == zb else (p['height'] if z == zt else z)) for x, y, z in verts]
    return verts, m.f, m.part


def obj_text(p):
    verts, faces, part = proxy_mesh(p)
    out = ['# %s: simplified %s reference creature, height %.3f world units. Own low-poly primitive creation, no model data.' % (p['label'], p['shape'].replace('_', '-'), p['height']),
           '# Axes: -Y forward, +Z up, feet at z = 0. Generated by tools/sc2model/size_proxies.py write-assets.',
           'o %s_proxy' % p['id']]
    for x, y, z in verts:
        out.append('v %.5f %.5f %.5f' % (x, y, z))
    last = None
    for f, pt in zip(faces, part):
        if pt != last:
            out.append('g ' + pt); last = pt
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


# ---------------------------------------------------------------- views and shading (Pillow / SVG)
PART_COLOURS = {'body': (150, 120, 100), 'head': (160, 125, 100), 'leg': (120, 95, 80), 'jaw': (205, 195, 175),
                'blade': (205, 200, 185), 'tail': (130, 100, 85), 'coil': (140, 110, 90), 'hood': (170, 130, 100),
                'spine': (205, 200, 185), 'arm': (195, 185, 165), 'plate': (108, 92, 82), 'tusk': (210, 205, 190)}
MODEL_COLOUR = (110, 190, 130)
LIGHT = (-0.35, -0.45, 0.82)     # from upper front-left, in view space (right, up, towards camera)


def _view(yaw_deg=90.0, pitch_deg=0.0):
    """Orthographic view: returns (screen right, screen up, depth towards camera). yaw 90 = side view with the
    front (-Y) on the left, yaw 0 = front view, yaw 55 / pitch 18 = three-quarter view from the front left."""
    y, pch = math.radians(yaw_deg), math.radians(pitch_deg)
    cy, sy, cp, sp = math.cos(y), math.sin(y), math.cos(pch), math.sin(pch)
    def f(v):
        x1 = v[0] * cy + v[1] * sy
        y1 = -v[0] * sy + v[1] * cy
        return (x1, v[2] * cp + y1 * sp, v[2] * sp - y1 * cp)
    return f


VIEWS = {'side': (90.0, 0.0), 'front': (0.0, 0.0), 'three-quarter': (55.0, 18.0)}


def _shaded_faces(verts, faces, parts, view, base_override=None, levels=None):
    """Faces in painter order (far first) with a flat shaded colour."""
    f = _view(*VIEWS[view])
    P = [f(v) for v in verts]
    out = []
    for i, fc in enumerate(faces):
        a, b, c = verts[fc[0]], verts[fc[1]], verts[fc[2]]
        n = _norm(_cross(_sub(b, a), _sub(c, a)))
        nv = _sub(f(n), f((0, 0, 0)))
        lam = abs(_dot(nv, LIGHT))          # two-sided: primitive winding is not guaranteed
        sh = 0.50 + 0.50 * lam
        base = base_override or PART_COLOURS.get(parts[i] if parts else 'body', (150, 120, 100))
        if levels:   # quantised shading: fewer distinct colours, smaller SVG
            sh = round(sh * (levels - 1)) / (levels - 1)
        col = tuple(int(min(255, ch * sh + 14)) for ch in base)
        depth = sum(P[k][2] for k in fc) / len(fc)
        out.append((depth, [(P[k][0], P[k][1]) for k in fc], col))
    out.sort(key=lambda t: t[0])
    return out


def _extent(verts, view):
    f = _view(*VIEWS[view])
    xs = [f(v)[0] for v in verts]
    return min(xs), max(xs)


def _draw_item(d, it, cx, gy, S, view, edges=True):
    faces = _shaded_faces(it['verts'], it['faces'], it.get('parts'), view, MODEL_COLOUR if it['kind'] == 'model' else None)
    a, b = _extent(it['verts'], view)
    mid = (a + b) / 2
    for depth, pts, col in faces:
        pp = [(cx + (x - mid) * S, gy - z * S) for x, z in pts]
        d.polygon(pp, fill=col, outline=tuple(int(c * 0.55) for c in col) if edges else col)


def render_sheet(out, model=None, model_name='New model', model_scale=1.0, model_radius=None, model_selection=None,
                 px_per_unit=220, view='side', three_quarter=False):
    from PIL import Image, ImageDraw
    data = load()
    items = []
    for p in data['proxies']:
        v, f, parts = proxy_mesh(p)
        items.append(dict(kind='proxy', name=p['label'], faces=f, verts=v, parts=parts, h=p['height'],
                          radius=p['radius'], inner=p['inner_radius'], sel=p['selection_radius_x_scale']))
    if model:
        v, f = read_model(model)
        v = [(x * model_scale, y * model_scale, z * model_scale) for x, y, z in v]
        if not v: raise SystemExit('no vertices found in %s' % model)
        zmin = min(p[2] for p in v)
        items.append(dict(kind='model', name=model_name, faces=f, verts=v, parts=None, zmin=zmin,
                          h=max(p[2] for p in v) - min(0.0, zmin), radius=model_radius, inner=None, sel=model_selection))
    S = float(px_per_unit)
    top_h = max(max(it['h'] for it in items), 2.5)
    bar_max = math.ceil(top_h / 0.25) * 0.25
    margin_l, bar_w, gap = 40, 110, 70
    head = 150
    label_h = 160
    ell_h = 70            # space below ground line for selection ellipses
    cols = []
    for it in items:
        a, b = _extent(it['verts'], view)
        half_sel = max([it['sel'] or 0, it['radius'] or 0])
        cols.append(max((b - a) * S, 2 * half_sel * S, 250) + 60)   # + room for the height marker
    W = int(margin_l + bar_w + gap + sum(c + gap for c in cols) + 20)
    GY = int(head + bar_max * S + 10)
    H = int(GY + ell_h + label_h)
    tq_h = int(2.5 * S * 0.72 * 0.95 + 60 + 80) if three_quarter else 0
    img = Image.new('RGB', (W, H + tq_h), (34, 36, 42))
    d = ImageDraw.Draw(img)
    FG, MUT, GRID = (235, 235, 238), (165, 168, 178), (70, 73, 84)
    PROXY, MODEL, SEL, RAD = (205, 180, 150), (120, 215, 140), (240, 200, 90), (120, 190, 240)
    fT, fH, fN, fS = _font(26, True), _font(20), _font(24, True), _font(19)
    d.text((margin_l, 24), 'Unit size references: simplified reference creatures (%s view, one shared scale)' % view, font=fT, fill=FG)
    d.text((margin_l, 64), 'Heights in world units from ground z = 0. Own simplified creations, not the stock models.', font=fH, fill=MUT)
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
    centres = []
    for it, cw in zip(items, cols):
        cx = x + (cw - 60) / 2
        centres.append((cx, cw))
        a, b = _extent(it['verts'], view)
        mid = (a + b) / 2
        col = PROXY if it['kind'] == 'proxy' else MODEL
        _draw_item(d, it, cx, gy=GY, S=S, view=view)
        # height marker
        yt = GY - it['h'] * S
        xr = cx + max((b - a) / 2, it['sel'] or 0, it['radius'] or 0) * S + 14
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
        name = it['name']
        if it['kind'] == 'proxy':
            d.text((cx, ly), name + '-sized', font=fN, fill=col, anchor='ma')
            d.text((cx, ly + 30), 'reference creature', font=fS, fill=col, anchor='ma')
            ly += 30
        else:
            d.text((cx, ly), name, font=fN, fill=col, anchor='ma')
        lines = ['Height %.3f' % it['h']]
        if it['kind'] == 'model': lines.append('Scale x%.3f' % model_scale)
        lines.append('Radius %s' % ('%.3f' % it['radius'] if it['radius'] else 'not set'))
        if it['kind'] == 'proxy' and it['inner']: lines.append('InnerRadius %.3f' % it['inner'])
        lines.append('Selection r %s' % (('~%.3f' % it['sel']) if it['sel'] else 'not set'))
        for i, ln in enumerate(lines):
            d.text((cx, ly + 38 + i * 25), ln, font=fS, fill=FG if i == 0 else MUT, anchor='ma')
        x += cw + gap
    if three_quarter:
        # small three-quarter row below, same order, for judging the shapes (not for measuring heights)
        y0 = H
        d.line([(margin_l, y0), (W - 20, y0)], fill=GRID, width=2)
        d.text((margin_l, y0 + 12), 'Three-quarter view (front left), smaller scale, for judging the shapes only', font=fH, fill=MUT)
        tq_scale = S * 0.72
        gy2 = y0 + 60 + 2.5 * tq_scale * 0.95
        d.line([(margin_l, gy2), (W - 20, gy2)], fill=FG, width=2)
        for it, (cx, cw) in zip(items, centres):
            _draw_item(d, it, cx, gy2, tq_scale, 'three-quarter')
            nm = it['name'] + ('-sized reference creature' if it['kind'] == 'proxy' else '')
            d.text((cx, gy2 + 34), nm, font=fS, fill=PROXY if it['kind'] == 'proxy' else MODEL, anchor='ma')
    img.save(out)
    return out


# ---------------------------------------------------------------- SVG side view of the proxies
def svg_text():
    """Side view of the three reference creatures, faces shaded in three levels and merged per colour."""
    data = load()
    S = 200.0
    GY = 80 + 2.5 * S
    cols = []
    for p in data['proxies']:
        v, f, parts = proxy_mesh(p)
        a, b = _extent(v, 'side')
        cols.append((p, v, f, parts, a, b))
    width = 60 + 100
    for p, v, f, parts, a, b in cols:
        width += max((b - a) * S, 2 * p['radius'] * S, 250) + 60
    H = GY + 160
    parts_out = []
    o = parts_out.append
    o('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="DejaVu Sans, sans-serif">' % (width, H, width, H))
    o('<title>Size reference creatures: Zergling-sized, Hydralisk-sized, Ultralisk-sized (side view)</title>')
    o('<rect width="100%" height="100%" fill="#22242a"/>')
    o('<text x="30" y="36" fill="#ebebee" font-size="22" font-weight="bold">Size reference creatures (side view, world units)</text>')
    o('<text x="30" y="60" fill="#a5a8b2" font-size="15">Own simplified creations with stock heights and radii; not the stock models. Selection radius approx., not verified in game.</text>')
    bx = 110
    o('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#ebebee" stroke-width="2"/>' % (bx, GY, bx, GY - 2.5 * S))
    k = 0
    while k * 0.25 <= 2.5 + 1e-9:
        z = k * 0.25; y = GY - z * S
        big = abs(z - round(z)) < 1e-9
        o('<line x1="%.1f" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="%d"/>' % (bx - (16 if big else 9), y, bx + 6, y, '#ebebee' if big else '#a5a8b2', 2 if big else 1))
        if big:
            o('<text x="%.1f" y="%.1f" fill="#ebebee" font-size="14" text-anchor="end">%.2f</text>' % (bx - 22, y + 5, z))
            if z > 0: o('<line x1="%d" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#464954" stroke-width="1"/>' % (bx + 6, y, width - 20, y))
        k += 1
    o('<line x1="20" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#ebebee" stroke-width="2"/>' % (GY, width - 20, GY))
    x = bx + 70
    for p, v, f, parts, a, b in cols:
        cw = max((b - a) * S, 2 * p['radius'] * S, 250)
        cx = x + cw / 2
        mid = (a + b) / 2
        # painter order; merge consecutive faces with the same colour into one path
        # filled faces in painter order (far first), merged into runs of one colour; relative integer
        # coordinates keep the file small
        groups = []
        for depth, pts, col in _shaded_faces(v, f, parts, 'side', levels=3):
            ip = [(int(round(cx + (px - mid) * S)), int(round(GY - pz * S))) for px, pz in pts]
            clean = [ip[0]]
            for q in ip[1:]:
                if q != clean[-1]: clean.append(q)
            if len(clean) < 3: continue
            sub = 'M%d %d' % clean[0]
            px0, py0 = clean[0]
            for qx, qy in clean[1:]:
                dx, dy = qx - px0, qy - py0
                sub += 'l' + ('%d' % dx) + ('' if dy < 0 else ' ') + ('%d' % dy)
                px0, py0 = qx, qy
            sub += 'z'
            hexcol = '#%02x%02x%02x' % col
            if groups and groups[-1][0] == hexcol: groups[-1][1].append(sub)
            else: groups.append([hexcol, [sub]])
        for hexcol, subs in groups:
            o('<path d="%s" fill="%s"/>' % ("".join(subs), hexcol))
        ey = 0.28
        r = p['radius'] * S
        o('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="none" stroke="#78bef0" stroke-width="1.5"/>' % (cx, GY + 6, r, r * ey))
        r = p['selection_radius_x_scale'] * S
        o('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="none" stroke="#f0c85a" stroke-width="2.5"/>' % (cx, GY, r, r * ey))
        ly = GY + 70
        o('<text x="%.1f" y="%.1f" fill="#cdb496" font-size="20" font-weight="bold" text-anchor="middle">%s-sized</text>' % (cx, ly, p['label']))
        o('<text x="%.1f" y="%.1f" fill="#cdb496" font-size="15" text-anchor="middle">reference creature</text>' % (cx, ly + 22))
        lab = ['Height %.3f' % p['height'], 'Radius %.3f' % p['radius']]
        if p['inner_radius']: lab.append('InnerRadius %.3f' % p['inner_radius'])
        lab.append('Selection r ~%.3f' % p['selection_radius_x_scale'])
        for i, t in enumerate(lab):
            o('<text x="%.1f" y="%.1f" fill="#d0d2d8" font-size="14" text-anchor="middle">%s</text>' % (cx, ly + 46 + i * 18, t))
        x += cw + 60
    o('</svg>')
    return '\n'.join(parts_out) + '\n'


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
    s.add_argument('--three-quarter', action='store_true', help='add a small three-quarter row below the sheet')
    sub.add_parser('write-assets', help='regenerate committed OBJ proxies and SVG')
    sub.add_parser('check', help='verify committed assets match the data file')
    a = ap.parse_args(argv)
    if a.cmd == 'sheet':
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        print('SHEET', render_sheet(a.out, a.model, a.model_name, a.model_scale, a.model_radius, a.model_selection, a.px_per_unit, a.view, a.three_quarter))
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
        v, f, _parts = proxy_mesh(p)
        top = max(q[2] for q in v); bot = min(q[2] for q in v)
        ok = abs(top - p['height']) < 1e-6 and abs(bot) < 1e-6
        print('OK  ' if ok else 'FAIL', '%s proxy height %.3f, bottom %.3f' % (p['id'], top, bot)); bad += not ok
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
