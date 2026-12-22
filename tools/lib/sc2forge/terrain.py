"""Terrain with cliff levels, ramps and texture painting, written as editor-format t3 files.

Encoding (measured on Blizzard ladder maps, see docs/format/terrain.md):
* t3HeightMap vertex = (fine height f0 ~ 8, cliff offset f1 = (level-1)*2, level 0 = -8; ramps interpolate, cliff level)
* t3SyncHeightMap = (level << 16) | int16(height * 256)        (matches 100 % of vertex levels on real maps)
* t3SyncCliffLevel = max(0, 64 + 32 * f1) of the cell's lower-left vertex (matches ~95 %, rest is editor smoothing)
* cliffCellList: one <cc> per 2x2 cliff cell whose vertex levels differ (f=1) or that holds a ramp (f=2)
* rampList: diagonal ramps (dir 4..7, as on every measured ladder map); geometry derived from measured ramps.
UNVERIFIED in the editor: cliff mesh appearance after the editor regenerates it, cell flags, ramp entry details."""
import json, math, os, struct, random
import numpy as np

QB, QS, STD = 9.003357, 2.746127e-04, 8.0
TILESETS = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'tilesets.json')))
DIRS = {7: (1, 1), 5: (1, -1), 4: (-1, -1), 6: (-1, 1)}   # ramp dir -> uphill direction (sign of u)

def _quantize_15(w):
    """Quantize weights (layers, ...) that sum to 1 into 0..15 nibbles that sum to exactly 15 (largest remainder)."""
    w = np.clip(w, 0, None); s = w.sum(0); s[s == 0] = 1; x = w / s * 15
    f = np.floor(x).astype(np.int16); rem = (15 - f.sum(0)).astype(np.int16); frac = x - f
    order = np.argsort(-frac, axis=0)
    for k in range(8):
        idx = order[k]; add = (rem > k).astype(np.int16)
        np.put_along_axis(f, idx[None], np.take_along_axis(f, idx[None], 0) + add[None], 0)
    return f.astype(np.uint8)

def cliff_cell_defects(lv, f1):
    """Cliff cells (origin vertex x, y, reason) whose shape no Blizzard map uses; measured on 34 Blizzard maps:
    * 'height above level': a walkable vertex whose cliff offset reaches the next level's offset (Blizzard: 0 of ~927k
      vertices; ramps keep the low level only while the height is below the high level);
    * 'spike/notch': an edge midpoint outside the range of its two corners or a centre outside the range of the four
      corners (Blizzard: 22 cells in 34 maps, 0-4 per map, all symmetric decorations far from ramps).
    Both render as black squares along cliffs and ramp sides in editor and game."""
    lv = np.asarray(lv, int); f1 = np.asarray(f1, float); Hh, Wh = lv.shape
    off_next = np.where(lv >= 1, lv * 2.0, np.inf)
    high = (lv >= 1) & (f1 >= off_next - 1e-3)
    out = []
    for j in range(0, Hh - 2, 2):
        for i in range(0, Wh - 2, 2):
            b = lv[j:j + 3, i:i + 3]
            if high[j:j + 3, i:i + 3].any(): out.append((i, j, 'height above level')); continue
            if b.min() == b.max(): continue
            c = (b[0, 0], b[0, 2], b[2, 0], b[2, 2])
            e = ((b[0, 1], b[0, 0], b[0, 2]), (b[2, 1], b[2, 0], b[2, 2]), (b[1, 0], b[0, 0], b[2, 0]), (b[1, 2], b[0, 2], b[2, 2]))
            if any(m > max(a, z) or m < min(a, z) for m, a, z in e) or not min(c) <= b[1, 1] <= max(c): out.append((i, j, 'spike/notch'))
    return out


SQ2 = math.sqrt(2.0)

def side_piece_cells(W, H, frames):
    """Bool cell mask [H, W]: the three outer 2x2 cliff cells around each ramp side piece centre (leftLo = mid - n*(sy, -sx),
    rightLo = mid + n*(sy, -sx)); the cliff cell that points to the ramp centre is left out. On Blizzard ladder maps these
    are exactly the ramp cells that carry bit 0 in t3CellFlags (98.5-100 %% of ramp cells on 33 maps).
    frames: iterable of (cx, cy, d, n, ...)."""
    m = np.zeros((H, W), bool)
    for fr in frames:
        cx, cy, d, n = fr[:4]; sx, sy = DIRS[d]
        for px, py in ((cx - n * sy, cy + n * sx), (cx + n * sy, cy - n * sx)):
            px, py = int(round(px)), int(round(py))
            for ox in (-2, 0):
                for oy in (-2, 0):
                    x0, y0 = px + ox, py + oy
                    if (x0 + 1 - px) * (cx - px) > 0 and (y0 + 1 - py) * (cy - py) > 0: continue
                    if 0 <= x0 < W and 0 <= y0 < H: m[y0:y0 + 2, x0:x0 + 2] = True
    return m

def ramp_n(width):
    """Width index n of a diagonal ramp (rampList w = n * sqrt(2), n = 1..6 on every measured Blizzard ramp)."""
    n = int(round(float(width) / SQ2))
    if not 1 <= n <= 6: raise ValueError('ramp width %.3f: Blizzard diagonal ramps use w = n * 1.414 with n = 1..6' % width)
    return n

def snap_ramp_centre(x, y, n):
    """Nearest vertex with the parity Blizzard uses for width index n (odd/odd for odd n, even/even for even n);
    ties go to the smaller (x, y), so a symmetric partner must be mirrored from the snapped centre."""
    p = n % 2; best = None
    for a in range(int(math.floor(x)) - 2, int(math.ceil(x)) + 3):
        if a % 2 != p: continue
        for b in range(int(math.floor(y)) - 2, int(math.ceil(y)) + 3):
            if b % 2 != p: continue
            k = (round((a - x) ** 2 + (b - y) ** 2, 9), a, b)
            if best is None or k < best: best = k
    return best[1], best[2]

def ramp_template(n, stamp=False):
    """Measured Blizzard ramp template in ramp coordinates. u = sx*dx + sy*dy (uphill, steps of one vertex in x or y),
    v = sx*dx - sy*dy (across), V = 2n. Measured on 729 diagonal ramps of 33 Blizzard ladder maps (100 %% of the
    ramps agree on every position returned with stamp=False):
    * surface: |u| <= 3, |v| <= V -> low level, cliff offset raised by (u + 4) / 8 of the level step
      (1/8 .. 7/8; the vertex at u = 4 is already the high level, never a capped low vertex);
    * side gutters: |u| <= 3, |v| > V, (|v| - V) + |u| <= 4 -> low level at its plain offset (the plateau never touches
      the slope from the side; a slope vertex only meets the high level across its top edge);
    * foot: -6 <= u <= -4, |v| <= V -> low level; top: 4 <= u <= 6, |v| <= V -> high level.
    stamp=True widens foot (|v| <= V + 2) and top (|v| <= V + 1) to the positions Blizzard uses on >90 %% of ramps.
    Returns a list of (u, v, kind, k) with kind 'raised' (k = 1..7), 'low' or 'high'."""
    V = 2 * n; out = []; R = V + 8
    for u in range(-R, R + 1):
        for v in range(-R, R + 1):
            if (u + v) % 2: continue
            a = abs(v)
            if abs(u) <= 3 and a <= V: out.append((u, v, 'raised', u + 4))
            elif abs(u) <= 3 and (a - V) + abs(u) <= 4: out.append((u, v, 'low', 0))
            elif -6 <= u <= -4 and a <= (V + 2 if stamp else V): out.append((u, v, 'low', 0))
            elif 4 <= u <= 6 and a <= (V + 1 if stamp else V): out.append((u, v, 'high', 0))
    return out

def ramp_vertices(cx, cy, d, n, stamp=False):
    """Template positions as map vertices: list of (x, y, kind, k)."""
    sx, sy = DIRS[d]; out = []
    for u, v, kind, k in ramp_template(n, stamp):
        dx = (u + v) // 2 * sx; dy = (u - v) // 2 * sy      # u = sx*dx + sy*dy, v = sx*dx - sy*dy
        out.append((int(cx) + dx, int(cy) + dy, kind, k))
    return out


class Terrain:
    def __init__(self, width, height, tileset='MarSaraEx2', base_level=1, seed=1):
        assert width % 8 == 0 and height % 8 == 0, 'map size must be a multiple of 8'
        assert tileset in TILESETS, 'unknown tileset %s (known: %s)' % (tileset, ', '.join(TILESETS))
        self.W, self.H, self.tileset = width, height, tileset
        if TILESETS[tileset].get('unverified'):
            import warnings; warnings.warn('tileset %s is unverified (%s); check terrain_ids_verified will FAIL' % (tileset, TILESETS[tileset]['unverified']))
        self.textures = TILESETS[tileset]['textures']; self.cliffset = TILESETS[tileset]['cliffs'][0]
        self.lighting = TILESETS[tileset]['lighting'] or tileset
        self.cl = np.full((height // 2 + 1, width // 2 + 1), base_level, int)   # levels on cliff-cell corners
        self.fine = np.zeros((height + 1, width + 1))
        self.weights = np.zeros((8, height + 1, width + 1)); self.weights[0] = 1.0
        self.ramps = []; self.ramp_snaps = []; self.rng = random.Random(seed)
        self.no_pathing = np.zeros((height, width), bool)   # cells painted unpathable (CellAttribute_Pnp), see paint_no_pathing
        self.water = None                                   # set_water(): liquid surface over level-0 ground (t3Water)

    # ---------- shapes (coordinates in cells) ----------
    def _corners(self):
        ys, xs = np.mgrid[0:self.H // 2 + 1, 0:self.W // 2 + 1]; return xs * 2.0, ys * 2.0
    def _verts(self):
        ys, xs = np.mgrid[0:self.H + 1, 0:self.W + 1]; return xs.astype(float), ys.astype(float)
    @staticmethod
    def _inside(shape, x, y):
        k = shape[0]
        if k == 'rect':
            _, x0, y0, x1, y1 = shape; return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        if k == 'circle':
            _, cx, cy, r = shape; return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
        if k == 'blob':   # circle with a smooth irregular rim
            _, cx, cy, r, rough, ph = shape; a = np.arctan2(y - cy, x - cx)
            rr = r * (1 + rough * (0.6 * np.sin(3 * a + ph[0]) + 0.3 * np.sin(5 * a + ph[1]) + 0.2 * np.sin(7 * a + ph[2])))
            return np.hypot(x - cx, y - cy) <= rr
        if k == 'poly':
            pts = shape[1]; inside = np.zeros(x.shape, bool); j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]; xj, yj = pts[j]
                cond = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi)
                inside ^= cond; j = i
            return inside
        raise ValueError(k)
    def blob(self, cx, cy, r, rough=0.15):
        return ('blob', cx, cy, r, rough, [self.rng.uniform(0, 6.28) for _ in range(3)])

    def level(self, shape, level):
        """Set the cliff level (0 = unpathable low ground, 1..3 walkable) inside a shape."""
        x, y = self._corners(); self.cl[self._inside(shape, x, y)] = level
    def paint(self, shape, layer, strength=1.0, soft=2.0):
        """Paint texture layer 1..7 (0 is the base) inside a shape with a soft edge (in cells)."""
        x, y = self._verts(); m = self._inside(shape, x, y).astype(float)
        if soft > 0:
            from scipy.ndimage import gaussian_filter
            m = gaussian_filter(m, soft)
        self.weights[layer] = np.maximum(self.weights[layer], m * strength)
    def paint_mask(self, mask, layer, strength=1.0, soft=2.0):
        """Paint texture layer 1..7 on a vertex mask (bool array [H+1, W+1], e.g. derived from vertex_levels())."""
        m = np.asarray(mask, float)
        assert m.shape == (self.H + 1, self.W + 1), 'paint_mask needs a vertex-grid mask of shape (H+1, W+1)'
        if soft > 0:
            from scipy.ndimage import gaussian_filter
            m = gaussian_filter(m, soft)
        self.weights[layer] = np.maximum(self.weights[layer], np.clip(m, 0, 1) * strength)
    def noise_paint(self, layer, scale=12.0, threshold=0.55, strength=1.0):
        """Organic patches of a texture layer over the whole map (breaks up flat areas)."""
        from scipy.ndimage import gaussian_filter
        n = gaussian_filter(np.array([[self.rng.random() for _ in range(self.W + 1)] for _ in range(self.H + 1)]), scale / 3)
        n = (n - n.min()) / (np.ptp(n) or 1)
        self.weights[layer] = np.maximum(self.weights[layer], np.clip((n - threshold) / 0.15, 0, 1) * strength)
    def roughen(self, amp=0.35, scale=6.0):
        """Small height variation of the ground surface (does not change cliff levels)."""
        from scipy.ndimage import gaussian_filter
        n = gaussian_filter(np.array([[self.rng.random() for _ in range(self.W + 1)] for _ in range(self.H + 1)]), scale / 2)
        n = (n - n.mean()) / (n.std() or 1); self.fine += n * amp
    def ramp(self, x, y, direction, width=4.24):
        """Diagonal ramp centred at (x, y); direction 4..7 = uphill towards (-,-) (+,-) (-,+) (+,+) as in rampList.
        The two cliff levels are read from the terrain on both sides; the ramp is stamped between them with the
        measured Blizzard ramp template (see ramp_template()). Measured on 729 diagonal ramps of 33 Blizzard ladder
        maps: the width is always n * sqrt(2) (n = 1..6) and the centre lies on odd/odd vertices for odd n and on
        even/even vertices for even n. Other widths are snapped to the nearest n, other centres to the nearest valid
        vertex (recorded in self.ramp_snaps). Returns the centre actually used."""
        assert direction in DIRS, 'only diagonal ramps (dir 4..7) are supported, as used on all measured ladder maps'
        n = ramp_n(width); cx, cy = snap_ramp_centre(x, y, n)
        if (cx, cy) != (x, y) or abs(n * SQ2 - width) > 1e-3: self.ramp_snaps.append(((x, y, width), (cx, cy, n * SQ2)))
        self.ramps.append((float(cx), float(cy), direction, n * SQ2))
        return cx, cy

    # ---------- derived grids ----------
    def vertex_levels(self, cl=None):
        cl = self.cl if cl is None else cl; H, W = self.H, self.W
        lv = np.zeros((H + 1, W + 1), int)
        # Measured on Blizzard ladder maps (docs/format/terrain.md, "Cliff vertex rule"): inside a 2x2 cliff cell the
        # edge midpoints take the HIGHER corner level and the centre takes the second-highest of the four corners
        # (straight edge 111/111/000, outer corner 110/100/000, inner corner 111/111/110). The old min rule produced
        # the inverse shapes, which the engine cannot mesh (black stepped holes along every cliff).
        lv[0::2, 0::2] = cl
        lv[1::2, 0::2] = np.maximum(cl[:-1], cl[1:])
        lv[0::2, 1::2] = np.maximum(cl[:, :-1], cl[:, 1:])
        q = np.sort(np.stack([cl[:-1, :-1], cl[1:, :-1], cl[:-1, 1:], cl[1:, 1:]]), axis=0)
        lv[1::2, 1::2] = q[2]
        return lv
    def _ramp_levels(self, lv0):
        """Per ramp: (cx, cy, d, n, lo, hi); lo/hi are read from the unstamped levels 8 vertex steps down/up the slope."""
        out = []
        for (cx, cy, d, w) in self.ramps:
            sx, sy = DIRS[d]; n = ramp_n(w); cx, cy = int(cx), int(cy)
            lo = int(lv0[np.clip(cy - 4 * sy, 0, self.H), np.clip(cx - 4 * sx, 0, self.W)])
            hi = int(lv0[np.clip(cy + 4 * sy, 0, self.H), np.clip(cx + 4 * sx, 0, self.W)])
            if hi <= lo or lo < 1: raise ValueError('ramp at %.1f,%.1f dir %d does not connect a lower walkable level to a higher one (lo=%d hi=%d)' % (cx, cy, d, lo, hi))
            if hi != lo + 1: raise ValueError('ramp at %.1f,%.1f dir %d spans %d levels; every measured ladder ramp spans exactly one (2-1 or 3-2)' % (cx, cy, d, hi - lo))
            out.append((cx, cy, d, n, lo, hi))
        return out

    def grids(self):
        """Return (level per vertex, cliff offset f1 per vertex, ramp mask per vertex, absolute height).

        Ramps are stamped with the measured Blizzard ramp template (ramp_template(), 729 ramps on 33 ladder maps):
        cliff-cell corners inside the template take its level, every other vertex level follows the cliff vertex rule,
        then the template vertices are written as they are (ramp cells do not follow the rule on Blizzard maps either).
        The old carve cut the slope into the plateau so the high level touched the slope from the side and capped
        several low vertices at 7/8: no Blizzard ramp has that, the engine draws those cells black (Rimegate LE)."""
        lv0 = self.vertex_levels(); frames = self._ramp_levels(lv0)
        cl = self.cl.copy(); Hc, Wc = cl.shape; stamps = []; core = {}
        for (cx, cy, d, n, lo, hi) in frames:      # strict template positions of two ramps must not disagree
            for (x, y, kind, k) in ramp_vertices(cx, cy, d, n):
                val = (hi, 0) if kind == 'high' else (lo, k)
                if (x, y) in core and core[(x, y)][0] != val:
                    raise ValueError('ramps at %s and %d,%d overlap at vertex %d,%d: Blizzard ramp templates need about 2 x (2n + 6) vertices between ramp centres; move one ramp' % (core[(x, y)][1], cx, cy, x, y))
                core[(x, y)] = (val, '%d,%d' % (cx, cy))
        for (cx, cy, d, n, lo, hi) in frames:
            strict = set((x, y) for (x, y, _, _) in ramp_vertices(cx, cy, d, n))
            pts = [(x, y, kind, k) for (x, y, kind, k) in ramp_vertices(cx, cy, d, n, stamp=True)
                   if 0 <= x <= self.W and 0 <= y <= self.H and ((x, y) in strict or (x, y) not in core)]   # widened rim yields to another ramp's template
            stamps.append((lo, hi, pts))
            for (x, y, kind, k) in pts:
                if x % 2 == 0 and y % 2 == 0: cl[y // 2, x // 2] = hi if kind == 'high' else lo
        lv = self.vertex_levels(cl); rampm = np.zeros(lv.shape, bool)
        f1 = np.where(lv == 0, -8.0, (lv - 1) * 2.0)
        for (lo, hi, pts) in stamps:
            lo_off, hi_off = (lo - 1) * 2.0, (hi - 1) * 2.0
            for (x, y, kind, k) in pts:
                if kind == 'high': lv[y, x] = hi; f1[y, x] = hi_off
                else:
                    lv[y, x] = lo; f1[y, x] = lo_off + (hi_off - lo_off) * k / 8.0
                    if kind == 'raised': rampm[y, x] = True
        h = STD + self.fine + f1
        return lv, f1, rampm, h

    def blend_weights(self):
        """Per-vertex texture weights that sum to 1: later layers are painted over earlier ones."""
        w = np.clip(self.weights, 0, 1); out = np.zeros_like(w); rest = np.ones(w.shape[1:])
        for l in range(7, 0, -1):
            out[l] = w[l] * rest; rest = rest - out[l]
        out[0] = rest
        return out

    # ---------- file writers ----------
    def paint_no_pathing(self, mask):
        """Paint cells unpathable (CellAttribute_Pnp, value 255 per cell, like Blizzard's no-pathing brush). Use it for
        walkable-level ground that must look and act like a wall: unreachable plateau mass (cave walls, ice walls) and the
        ground under solid doodads. mask: bool [y, x] over cells. Format measured on 34 Blizzard maps (docs/format/terrain.md):
        u32 header w*h*8, then one byte per cell, row 0 = y 0; painted cells are 255 (partial brush edges use other bytes)."""
        m = np.asarray(mask, bool); assert m.shape == self.no_pathing.shape, 'mask must be [H, W] cells'
        self.no_pathing |= m; return int(m.sum())

    def files(self, blocked_cells=None):
        W, H = self.W, self.H; lv, f1, rampm, h = self.grids(); f0 = STD + self.fine
        q = lambda a: np.clip(np.round((a + QB) / QS), 0, 65535).astype('<u2')
        hm = np.stack([q(f0), q(f1), lv.astype('<u2')], axis=-1)
        out = {'t3HeightMap': b'HMAP' + struct.pack('<III', 101, W + 1, H + 1) + b'\0' * 16 + hm.tobytes()}
        hi16 = (np.round(h * 256).astype(np.int64) & 0xFFFF).astype(np.uint32)
        smap = ((lv.astype(np.uint32) << 16) | hi16).astype('<u4')
        sh = bytearray(64); sh[0:4] = b'SMAP'; struct.pack_into('<III', sh, 4, 102, W + 1, H + 1); struct.pack_into('<III', sh, 28, 4096, 4096, 4096)
        out['t3SyncHeightMap'] = bytes(sh) + smap.tobytes()
        clif = np.clip(np.round(64 + 32 * f1[:-1, :-1]), 0, 65535).astype('<u2')
        out['t3SyncCliffLevel'] = b'CLIF' + struct.pack('<III', 100, W, H) + b'\0' * 16 + clif.tobytes()
        # t3CellFlags (GEN-TER-14/15), measured on 33 Blizzard ladder maps: default 2; bit 0 on all four cells of every
        # non-ramp cliff cell and on the three outer 2x2 cliff cells around each ramp side piece (leftLo/rightLo), never on
        # the other ramp cells. The old rule set bit 0 on every cell whose corners differ, which put a one-cell diagonal
        # staircase of flagged cells along each ramp's top edge: black strips on every ramp (Kessel's Rest).
        flags = np.full((H, W), 2, np.uint8)
        flags[side_piece_cells(W, H, self._ramp_levels(self.vertex_levels()))] |= 1
        # cliff cells
        ccs = []; cw = W // 2
        for cy in range(H // 2):
            for cx in range(cw):
                blk = lv[cy * 2:cy * 2 + 3, cx * 2:cx * 2 + 3]
                if rampm[cy * 2:cy * 2 + 3, cx * 2:cx * 2 + 3].any(): ccs.append((cy * cw + cx, 2))
                elif blk.min() != blk.max():
                    ccs.append((cy * cw + cx, 1))
                    # measured on 33 Blizzard ladder maps: all four cells of a (non-ramp) cliff cell carry bit 1 in
                    # t3CellFlags (98.7-100 %); we used to flag only the cells whose own corners differ (2 of 4)
                    flags[cy * 2:cy * 2 + 2, cx * 2:cx * 2 + 2] |= 1
        out['t3CellFlags'] = b'LFCT' + struct.pack('<I', 102) + b'\0' * 16 + struct.pack('<II', W, H) + flags.tobytes()
        self.cliff_cell_count = len(ccs)
        bad = cliff_cell_defects(lv, f1)
        if bad: raise ValueError('%d cliff cells have shapes Blizzard maps never use (black squares in game), e.g. %s' % (len(bad), bad[:4]))
        # textures
        w = self.blend_weights()
        top = np.argmax(w[:, :-1, :-1], axis=0)
        rt = b'RTXT' + struct.pack('<IIII', 101, W, H, 1) + b''.join(n.encode() + b'\0' for n in self.textures)
        out['t3SyncTextureInfo'] = rt + b''.join(struct.pack('<II', int(v), 0) for v in top.ravel())
        MW, MH = W * 8, H * 8
        from scipy.ndimage import zoom
        masks = bytearray(b'MASK' + struct.pack('<IIII', 102, 0, MW, MH) + b'\0' * 44)
        big = np.stack([zoom(w[l], (MH / (H + 1), MW / (W + 1)), order=1)[:MH, :MW] for l in range(8)])
        q15 = _quantize_15(big)          # every mask pixel sums to exactly 15, as on all measured Blizzard maps
        for l in range(8):
            m = q15[l]
            for ty in range(MH // 64):
                for tx in range(MW // 64):
                    t = m[ty * 64:(ty + 1) * 64, tx * 64:(tx + 1) * 64]
                    masks += ((t[:, 0::2] << 4) | t[:, 1::2]).astype(np.uint8).tobytes()
        out['t3TextureMasks'] = bytes(masks)
        vc = [struct.pack('<ii4fiiI', 0, 1, bx * 4.0, by * 4.0, bx * 4.0 + 4, by * 4.0 + 4, 0, 0, 25) + b'\xff' * 25
              for by in range(H // 4) for bx in range(W // 4)]
        out['t3VertCol'] = b'VTCL' + struct.pack('<II', 104, len(vc)) + b'\0' * 20 + b''.join(vc)
        out['t3Water'] = self.water_bytes()
        out['t3HardTile'] = b'HRDT' + struct.pack('<I', 102) + b'\0' * 20
        out['t3FluffDoodad'] = b'DLFT' + struct.pack('<I', 103) + b'\0' * 20
        # No CellAttribute_* paint layers: the old CellAttribute_Vur came from a 64x64 template with a fixed header
        # (0x8000 = 64*64*8) and painted the bottom rows of larger maps (dark, unbuildable strip). Blizzard's empty map
        # has none; the painted_layers check fails any layer whose header is not width*height*8. The only layer written is
        # CellAttribute_Pnp (paint_no_pathing) with the full-size header.
        if self.no_pathing.any():       # the one painted layer the forge writes: no-pathing (correct header, every cell)
            out['CellAttribute_Pnp'] = struct.pack('<I', W * H * 8) + np.where(self.no_pathing, 255, 0).astype(np.uint8).tobytes()
        out['t3Terrain.xml'] = self._xml(ccs).encode()
        return out

    # ---------- liquid (water, acid, lava) ----------
    def set_water(self, wtype, height, mask=None):
        """Liquid surface over the level-0 ground (or over a cell mask [H, W]). wtype: a stock CWater id of the map's
        dependency stack (e.g. ZerusPool, CharAcid, Char2 lava); height: absolute surface height. Blizzard ladder maps
        put the surface between level 0 (about 0) and level 1 (8): Port Aleksander Tarsonis 6.95, Cerulean Fall
        ZerusPool 7.0, King's Cove ZerusPool 7.65 (their own WaterData overrides). Liquid never changes pathing: the
        level-0 ground under it stays unpathable for ground units (naval units are a later feature).
        t3Water format (measured on 9 ladder maps): 'WATR', u32 110, u32 count, 20 zero bytes, then per record the CWater
        id (16 bytes, zero padded), 24 bytes of saved runtime pointers (written as zeros here) and the rectangle
        x0, y0, x1, y1 (float, multiples of 8 cells). UNVERIFIED in the editor: zero pointer bytes."""
        self.water = dict(type=wtype, height=float(height), mask=mask)

    def water_mask(self):
        """Cell mask [H, W] of the liquid: the given mask, else every cell whose four corners are level 0."""
        if not self.water: return np.zeros((self.H, self.W), bool)
        if self.water.get('mask') is not None: return np.asarray(self.water['mask'], bool)
        lv = self.vertex_levels()
        return (lv[:-1, :-1] == 0) & (lv[1:, :-1] == 0) & (lv[:-1, 1:] == 0) & (lv[1:, 1:] == 0)

    def water_rects(self):
        """8x8-cell blocks that hold liquid, merged into rectangles (row runs, then equal runs stacked)."""
        m = self.water_mask(); B = 8; runs = {}
        for by in range(0, self.H, B):
            xs = [bx for bx in range(0, self.W, B) if m[by:by + B, bx:bx + B].any()]
            row = []
            for bx in xs:
                if row and row[-1][1] == bx: row[-1][1] = bx + B
                else: row.append([bx, bx + B])
            runs[by] = [tuple(r) for r in row]
        rects = []; open_ = {}
        for by in range(0, self.H + B, B):
            cur = set(runs.get(by, []))
            for k in list(open_):
                if k not in cur: x0, x1 = k; rects.append((x0, open_.pop(k), x1, by))
            for k in cur:
                if k not in open_: open_[k] = by
        return sorted(rects)

    def water_bytes(self):
        if not self.water: return b'WATR' + struct.pack('<I', 110) + b'\0' * 24
        recs = self.water_rects(); name = self.water['type'].encode()[:15]
        body = b''.join(name.ljust(16, b'\0') + b'\0' * 24 + struct.pack('<4f', *map(float, r)) for r in recs)
        return b'WATR' + struct.pack('<II', 110, len(recs)) + b'\0' * 20 + body

    def water_data_xml(self):
        """Map-data override of the CWater surface height (Blizzard maps ship the same override in their WaterData)."""
        if not self.water: return None
        return ('<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n    <CWater id="%s">\n        <State index="0">\n'
                '            <Height value="%.6f"/>\n        </State>\n    </CWater>\n</Catalog>\n') % (self.water['type'], self.water['height'])

    def _ramp_xml(self, cx, cy, d, w):
        sx, sy = DIRS[d]; s2 = 0.7071068
        u = (sx * s2, sy * s2); r = (u[1], -u[0])
        # lo cliff pieces are axis aligned; rotate the measured dir-7 piece frame (u=(0,1), r=(1,0)) with the ramp
        rot = {7: ((0, 1), (1, 0)), 5: ((1, 0), (0, -1)), 4: ((0, -1), (-1, 0)), 6: ((-1, 0), (0, 1))}[d]
        n = ramp_n(w)   # measured on all 729 Blizzard diagonal ramps: leftLo/rightLo = mid -/+ w * r = mid -/+ n * (sy, -sx), base = mid + 2 * (sx, sy)
                        # (the old offset w/2 + 2.12 fitted only w = 4.24, so 1.414 and 2.83 ramps had their side pieces 1.4 and 0.7 cells off)
        f = lambda v: '%.6e' % v
        def piece(uu, rr, c, pw, ph): return 'u(%s, %s) r(%s, %s) c=(%s, %s) w=%s h=%s' % (f(uu[0]), f(uu[1]), f(rr[0]), f(rr[1]), f(c[0]), f(c[1]), f(pw), f(ph))
        lhc = (-2 * rot[1][0] + 2 * rot[0][0], -2 * rot[1][1] + 2 * rot[0][1]); rhc = (-lhc[0], -lhc[1])
        return ('<ramp dir="%d" hi="%d" lo="%d" leftLo="%s" leftHi="%s" rightLo="%s" rightHi="%s" base="%s" mid="%s" cid="0" '
                'leftLoVar="0" leftHiVar="4294967295" rightLoVar="0" rightHiVar="4294967295"/>') % (
            d, self._hi, self._lo, piece(rot[0], rot[1], (cx - n * sy, cy + n * sx), 2, 2), piece((0, 0), (0, 0), lhc, 0, 0),
            piece(rot[0], rot[1], (cx + n * sy, cy - n * sx), 2, 2), piece((0, 0), (0, 0), rhc, 0, 0),
            piece(u, r, (cx + 2 * sx, cy + 2 * sy), w, 0), piece(u, r, (cx, cy), w, 2.828427))

    def _xml(self, ccs):
        W, H = self.W, self.H; ramps = []
        for (cx, cy, d, n, lo, hi) in self._ramp_levels(self.vertex_levels()):
            self._lo, self._hi = lo, hi
            ramps.append('            ' + self._ramp_xml(cx, cy, d, n * SQ2) + '\n')
        tl = ''.join('            <texture i="%d" name="%s"/>\n' % (i, self.textures[i] if i < len(self.textures) else '') for i in range(64))
        ts = ''.join('            <textureSet i="%d" name="%s"/>\n' % (i, self.tileset if i == 0 else '') for i in range(8))
        nb = (W // 8) * (H // 8)   # one entry per 8x8-cell block (measured: 128x128 -> 256, 200x176 -> 550)
        bt = ''.join('            <blockTextureSet i="%d" tileSet="0"/>\n' % i for i in range(nb))
        cc = ''.join('            <cc i="%d" f="%d" cid="0" cvar="0"/>\n' % c for c in ccs)
        return ('<?xml version="1.0" encoding="us-ascii"?>\n<terrain version="114">\n'
                '    <heightMap tileSet="%s" uvtiling="6.000000 6.000000 0.000000 0.000000 " dim="%d %d " offset="0.000000 0.000000 0.000000 " scale="1.000000e+00 1.000000e+00 1.000000e+00 ">\n'
                '        <cliffSetList num="1">\n            <cliffSet i="0" name="%s"/>\n        </cliffSetList>\n'
                '        <vertData quantizeBias="%e" quantizeScale="%e" standardHeight="8.000000e+00" name="t3HeightMap"/>\n'
                '        <masks name="t3TextureMasks"/>\n        <textureSetList num="8">\n%s        </textureSetList>\n'
                '        <textureList num="64">\n%s        </textureList>\n        <blockTextureSetList num="%d">\n%s        </blockTextureSetList>\n'
                '        <rampList num="%d">\n%s        </rampList>\n'
                '        <cliffCellList num="%d" numOccupied="%d">\n%s        </cliffCellList>\n    </heightMap>\n</terrain>\n') % (
            self.tileset, W + 1, H + 1, self.cliffset, QB, QS, ts, tl, nb, bt, len(ramps), ''.join(ramps), (W // 2) * (H // 2), len(ccs), cc)

    def height_at(self, x, y):
        _, _, _, h = self.grids(); xi, yi = min(int(x), self.W), min(int(y), self.H); return float(h[yi, xi])
    def level_at(self, x, y):
        return int(self.vertex_levels()[min(int(round(y)), self.H), min(int(round(x)), self.W)])
