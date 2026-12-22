"""Ladder (melee) map builder on top of MapProject, with symmetry built in.

    from sc2forge.ladder import LadderProject
    m = LadderProject('Cinder Steps', 152, 152, tileset='VolcanoIsle', symmetry='rotational')
    m.sym_level(('circle', 30, 30, 16), 2)        # placed twice: original and its symmetric copy
    m.sym_ramp(41.5, 41.5, 4)
    m.sym_start((28.5, 28.5), 'SW')               # start location + standard main resources, both sides
    m.sym_base((52.5, 24.5), 'SE')
    m.sym_unit('XelNagaTower', 60, 90)
    m.build('output/CinderSteps/CinderSteps.SC2Map')
Melee initialization uses Blizzard's standard melee trigger (resources, units, AI, options), stored in Triggers."""
import numpy as np
from .mission import MapProject, FACING
from . import triggers

# Zone units measured on Blizzard ladder maps (Winter's Gate LE: InhibitorZoneSmall/Medium; 2025 pool:
# AccelerationZoneSmall/Medium/Large). Radii are not measured; special_objects_clear uses a conservative radius.
SPECIAL_ZONES = ('InhibitorZoneSmall', 'InhibitorZoneMedium',
                 'AccelerationZoneSmall', 'AccelerationZoneMedium', 'AccelerationZoneLarge')

FLIP = {'rotational': {'NW': 'SE', 'SE': 'NW', 'NE': 'SW', 'SW': 'NE'},
        'mirror-x': {'NW': 'NE', 'NE': 'NW', 'SW': 'SE', 'SE': 'SW'}}
RAMP_FLIP = {'rotational': {4: 7, 7: 4, 5: 6, 6: 5}, 'mirror-x': {4: 5, 5: 4, 6: 7, 7: 6}}

class LadderProject(MapProject):
    def __init__(self, title, width, height, tileset='MarSaraEx2', symmetry='rotational', seed=None, playable_margin=8):
        assert symmetry in FLIP, 'symmetry must be rotational or mirror-x'
        super().__init__(title, width, height, tileset, kind='ladder', seed=seed, playable_margin=playable_margin)
        self.symmetry = symmetry; self.next_player = 1

    def mirror(self, x, y):
        L, B, R, T = self.playable
        return (L + R - x, B + T - y) if self.symmetry == 'rotational' else (L + R - x, y)

    def _shape_mirror(self, s):
        k = s[0]
        if k == 'rect':
            (x0, y0), (x1, y1) = self.mirror(s[1], s[2]), self.mirror(s[3], s[4])
            return ('rect', min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if k == 'circle':
            x, y = self.mirror(s[1], s[2]); return (k, x, y) + tuple(s[3:])
        if k == 'blob':      # rim phases shift by pi under a 180-degree rotation (odd harmonics)
            x, y = self.mirror(s[1], s[2])
            if self.symmetry == 'rotational': return ('blob', x, y, s[3], s[4], [p + 3.14159265 for p in s[5]])
            return ('blob', x, y, s[3], s[4], [-p for p in s[5]])
        if k == 'poly': return ('poly', [self.mirror(x, y) for x, y in s[1]])
        raise ValueError(k)

    def sym_level(self, shape, level):
        self.terrain.level(shape, level); self.terrain.level(self._shape_mirror(shape), level)
    def sym_paint(self, shape, layer, strength=1.0, soft=2.0):
        self.terrain.paint(shape, layer, strength, soft); self.terrain.paint(self._shape_mirror(shape), layer, strength, soft)
    def sym_outline(self, shape, level=0):
        """Shape the playable outline (LAD-OUTLINE-01): every cliff corner outside the shape and outside its symmetric
        copy becomes `level` (0 = void, black on the minimap). Current pool maps leave 67-90 % of the playable
        rectangle walkable. Call it before levels and ramps that should stay, or re-level them afterwards."""
        t = self.terrain; x, y = t._corners()
        keep = t._inside(shape, x, y) | t._inside(self._shape_mirror(shape), x, y)
        t.cl[~keep] = level
    def shape_outline(self, inset=(3, 14), lobes=3, protect=(), level=0, apply=True):
        """Organic outline (MapProject.shape_outline) made symmetric: the carved mask is mirrored with the map's symmetry
        before it is applied, and the protected circles are mirrored too (GEN-EDGE-01, LAD-OUTLINE-01)."""
        prot = list(protect) + [(*self.mirror(x, y), r) for (x, y, r) in protect]
        mask = MapProject.shape_outline(self, inset, lobes, prot, level, apply=False)
        L, B, R, T = self.playable; Hc, Wc = mask.shape; jj, ii = np.mgrid[0:Hc, 0:Wc]
        mi = (L + R) // 2 - ii; mj = (B + T) // 2 - jj if self.symmetry == 'rotational' else jj
        ok = (mi >= 0) & (mi < Wc) & (mj >= 0) & (mj < Hc)
        m2 = np.zeros_like(mask); m2[ok] = mask[mj[ok], mi[ok]]
        # a symmetric copy must not cut into a protected area either: protected circles of the copy were added above
        full = mask | m2
        if apply: self.terrain.cl[full] = level
        return full
    def sym_ramp(self, x, y, direction, width=4.24):
        x, y = self.terrain.ramp(x, y, direction, width)      # snapped to the measured centre parity first, then mirrored
        mx, my = self.mirror(x, y); self.terrain.ramp(mx, my, RAMP_FLIP[self.symmetry][direction], width); return x, y
    def sym_base(self, hall, facing, rich=False, **kw):
        """kw: minerals, geysers, rich_gas (see MapProject.base)."""
        self.base(hall, facing, rich=rich, **kw); self.base(self.mirror(*hall), FLIP[self.symmetry][facing], rich=rich, **kw)
    def sym_start(self, hall, facing, race='Terr'):
        for h, f in ((hall, facing), (self.mirror(*hall), FLIP[self.symmetry][facing])):
            pid = self.next_player; self.next_player += 1
            self.players[pid] = dict(id=pid, control='user', team=-1, race='', color=0, name='Player %d' % pid, start=h)
            self.base(h, f)
    def sym_unit(self, utype, x, y, facing=0.0, resources=None):
        r2 = (facing + 180) % 360 if self.symmetry == 'rotational' else (180 - facing) % 360
        self.unit(utype, x, y, None, facing, force=True, resources=resources); mx, my = self.mirror(x, y); self.unit(utype, mx, my, None, r2, force=True, resources=resources)
    def sym_doodad(self, dtype, x, y, scale=1.0, rotation=0.0, variation=None):
        """One doodad and its symmetric copy (rotation turned with the symmetry)."""
        self.doodad(dtype, x, y, scale, rotation, variation); mx, my = self.mirror(x, y)
        r2 = (rotation + 180) % 360 if self.symmetry == 'rotational' else (180 - rotation) % 360
        self.doodad(dtype, mx, my, scale, r2, variation)
    def sym_zone(self, kind, x, y):
        """A Blizzard zone unit (InhibitorZoneSmall/Medium/Large, AccelerationZoneSmall/Medium/Large) and its copy.
        Checked by special_objects_clear: on walkable ground, off hall spots, mineral lines, geysers and ramps."""
        assert kind in SPECIAL_ZONES, 'unknown zone %s (known: %s)' % (kind, ', '.join(SPECIAL_ZONES))
        self.sym_unit(kind, x, y)
    def sym_sight_blocker(self, x, y, dress=None, scale=1.0, rotation=0.0):
        """Blizzard's PathingandSightBlocker2x2Doodad (blocks ground pathing and ground sight, as on Kairos Junction)
        plus an optional dressing doodad on the same spot, both mirrored."""
        self.sym_doodad('PathingandSightBlocker2x2Doodad', x, y, 1.0, 0.0)
        if dress: self.sym_doodad(dress, x, y, scale, rotation)
    def sym_doodads(self, types, count, where='edges', min_dist=3.0):
        """Decorate one half, then mirror every new doodad (so both sides look the same)."""
        before = len(self.doodads); self.decorate(types, count, where, min_dist)
        L, B, R, T = self.playable; new = self.doodads[before:]; keep = []
        for d in new:
            first_half = (d['x'] + d['y'] < (L + R + B + T) / 2) if self.symmetry == 'rotational' else d['x'] < (L + R) / 2
            if first_half: keep.append(d)
        self.doodads[before:] = keep
        for d in keep:
            x, y = self.mirror(d['x'], d['y']); self.doodad(d['type'], x, y, d['scale'], (d['rot'] + 180) % 360, d['var'])

    def symmetrize(self):
        """Make cliff levels and fine heights exactly symmetric. Polygon/blob rasterization on the cliff-corner grid is
        not invariant under the symmetry (corners that lie exactly on an edge go to one side only), which made the
        rotated copy of a ramp 4 instead of 6 cells wide on a test build. The half that holds player 1's start is kept
        and copied onto the other half (corners on the dividing line keep player 1's value). Called by build();
        call it yourself before measuring a project in memory."""
        import numpy as np
        t = self.terrain; L, B, R, T = self.playable
        assert (L + R) % 2 == 0 and (B + T) % 2 == 0, 'symmetric levels need an even playable centre'
        p1 = next((p['start'] for p in sorted(self.players.values(), key=lambda p: p['id'])), (L, T))
        cx, cy = (L + R) / 2.0, (B + T) / 2.0
        if self.symmetry == 'rotational': ax, ay = p1[0] - cx, p1[1] - cy          # keep the side facing player 1
        else: ax, ay = (p1[0] - cx) or -1.0, 0.0
        def fix(grid, step):
            Hh, Ww = grid.shape; jj, ii = np.mgrid[0:Hh, 0:Ww]; x, y = ii * step, jj * step
            mx, my = self.mirror(x, y)
            mi, mj = np.round(mx / step).astype(int), np.round(my / step).astype(int)
            ok = (mi >= 0) & (mi < Ww) & (mj >= 0) & (mj < Hh)
            side = (x - cx) * ax + (y - cy) * ay
            msid = (mx - cx) * ax + (my - cy) * ay
            # a point takes its mirror's value when the mirror lies on player 1's side; on the dividing line the
            # lexicographically smaller point of each pair wins
            tie = np.isclose(side, msid) & ((x > mx) | ((x == mx) & (y > my)))
            take = ok & ((side < msid - 1e-9) | tie)
            src = grid.copy(); out = grid.copy()
            out[take] = src[mj[take], mi[take]]
            return out
        t.cl = fix(t.cl, 2.0)
        t.fine = fix(t.fine, 1.0)
        return self

    def build(self, out_path, write_components=True, tts=False):
        self._melee = True
        self.symmetrize()
        return super().build(out_path, write_components, tts=False)
