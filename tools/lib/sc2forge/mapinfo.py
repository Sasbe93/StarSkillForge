"""MapInfo (version 39) reader and writer. Field order measured on editor-saved maps; see docs/format/components.md.
Round-trip tested byte-for-byte against editor-saved maps (tests/test_mapinfo_roundtrip.py, needs local maps)."""
import struct

class _R:
    def __init__(s, d): s.d = d; s.p = 0
    def take(s, n): v = s.d[s.p:s.p+n]; s.p += n; return v
    def u8(s): return s.take(1)[0]
    def u32(s): return struct.unpack('<I', s.take(4))[0]
    def i32(s): return struct.unpack('<i', s.take(4))[0]
    def u64(s): return struct.unpack('<Q', s.take(8))[0]
    def cs(s): e = s.d.index(b'\0', s.p); v = s.d[s.p:e].decode('latin-1'); s.p = e + 1; return v
    def lp(s):
        n = struct.unpack('<H', s.take(2))[0]
        if n == 0: return ''
        if s.d[s.p] == 0: s.p += 1; n = (n << 16) + struct.unpack('<H', s.take(2))[0]
        return s.take(n).decode('latin-1')

def _lp(v):
    b = v.encode('latin-1'); assert len(b) < 0x10000; return struct.pack('<H', len(b)) + b
def _cs(v): return v.encode('latin-1') + b'\0'

def integrity_hash(m):
    dx = m['playable'][2] - m['playable'][0]; dy = m['playable'][3] - m['playable'][1]
    return (len(m['lighting']) + 7*m['height'] + 2*(dx*dx + dy*dy) + 3*m['width'] - bin(m['flags'] & 0xFFFFFFFF).count('1') - 17) & 0xFFFFFFFFFFFFFFFF

def parse(d):
    r = _R(d); assert r.take(4) == b'IpaM', 'not a MapInfo'; v = r.u32(); assert v == 39, 'MapInfo version %d unsupported' % v
    m = {'hash': r.u64(), 'width': r.u32(), 'height': r.u32(), 'locale_mode': r.u32()}
    assert m['locale_mode'] != 2
    m['preview_type'] = r.u32(); assert m['preview_type'] != 2
    m['minimap_image'] = r.cs(); m['hover_image'] = r.cs(); m['minimap_res'] = r.u32(); m['difficulty'] = r.u32()
    m['fog'] = r.cs(); m['lighting'] = r.cs(); m['playable'] = [r.i32() for _ in range(4)]; m['base_height'] = r.i32()
    m['loading_type'] = r.u32(); m['loading_image'] = r.cs(); m['loading_bar'] = r.lp()
    m['loading_scale'] = r.u32(); m['loading_text'] = [r.i32() for _ in range(5)]
    m['layout'] = r.cs(); m['layout_key'] = r.lp(); m['str27'] = r.lp(); m['flags'] = r.u32(); m['speed'] = r.i32()
    m['sim_frame'] = r.u32(); m['sim_max'] = r.u32(); m['sim_a'] = r.u32(); m['sim_b'] = r.u32(); m['speed_below'] = r.u8()
    m['authors'] = [(r.cs(), r.u32(), r.u32(), r.u32()) for _ in range(r.u32())]
    m['music'] = r.lp()
    m['players'] = []
    for _ in range(r.u32()):
        m['players'].append({'id': r.u8(), 'control': r.i32(), 'team': r.i32(), 'race': r.cs(), 'color': r.i32(),
                             'start_loc': r.i32(), 'res_flags': r.u32(), 'decal': r.cs()})
    m['start_locs'] = [r.u32() for _ in range(r.u32())]
    nb = r.u32(); ni = r.u32(); m['alliance'] = (nb, ni, r.take((ni + 7)//8))
    m['team_slots'] = [r.u32() for _ in range(r.u32())]
    m['teams'] = [r.i32() for _ in range(r.u32())]
    nb = r.u32(); ni = r.u32(); m['enemy'] = (nb, ni, r.take((ni + 7)//8))
    lt = r.u32(); m['light_type'] = lt
    m['light_args'] = [r.u32() for _ in range({1: 2, 2: 1, 3: 2}.get(lt, 0))]
    m['camera_type'] = r.u32(); m['camera'] = [r.i32() for _ in range(4)]
    assert r.p == len(d), 'trailing MapInfo bytes'
    return m

def write(m):
    o = b'IpaM' + struct.pack('<IQIII', 39, integrity_hash(m), m['width'], m['height'], m['locale_mode'])
    o += struct.pack('<I', m['preview_type']) + _cs(m['minimap_image']) + _cs(m['hover_image'])
    o += struct.pack('<II', m['minimap_res'], m['difficulty']) + _cs(m['fog']) + _cs(m['lighting'])
    o += struct.pack('<4ii', *m['playable'], m['base_height']) + struct.pack('<I', m['loading_type']) + _cs(m['loading_image'])
    o += _lp(m['loading_bar']) + struct.pack('<I5i', m['loading_scale'], *m['loading_text'])
    o += _cs(m['layout']) + _lp(m['layout_key']) + _lp(m['str27']) + struct.pack('<Ii', m['flags'], m['speed'])
    o += struct.pack('<IIIIB', m['sim_frame'], m['sim_max'], m['sim_a'], m['sim_b'], m['speed_below'])
    o += struct.pack('<I', len(m['authors'])) + b''.join(_cs(a[0]) + struct.pack('<III', *a[1:]) for a in m['authors'])
    o += _lp(m['music']) + struct.pack('<I', len(m['players']))
    for p in m['players']:
        o += struct.pack('<Bii', p['id'], p['control'], p['team']) + _cs(p['race']) + struct.pack('<iiI', p['color'], p['start_loc'], p['res_flags']) + _cs(p['decal'])
    o += struct.pack('<I', len(m['start_locs'])) + b''.join(struct.pack('<I', x) for x in m['start_locs'])
    o += struct.pack('<II', *m['alliance'][:2]) + m['alliance'][2]
    o += struct.pack('<I', len(m['team_slots'])) + b''.join(struct.pack('<I', x) for x in m['team_slots'])
    o += struct.pack('<I', len(m['teams'])) + b''.join(struct.pack('<i', x) for x in m['teams'])
    o += struct.pack('<II', *m['enemy'][:2]) + m['enemy'][2]
    o += struct.pack('<I', m['light_type']) + b''.join(struct.pack('<I', x) for x in m['light_args'])
    o += struct.pack('<I4i', m['camera_type'], *m['camera'])
    return o

CONTROL = {'user': 1, 'computer': 2, 'neutral': 3, 'hostile': 4}

def new(width, height, playable, lighting, players, stamp=1733380000, fog='Black'):
    """players: list of dicts {id, control ('user'|'computer'|'neutral'|'hostile'), race ('Terr'|'Zerg'|'Prot'|''),
    team, color, start_loc}. Neutral (0) and hostile (15) are added when missing."""
    pl = {p['id']: p for p in players}
    pl.setdefault(0, {'id': 0, 'control': 'neutral'}); pl.setdefault(15, {'id': 15, 'control': 'hostile'})
    out = []
    for i in sorted(pl):
        p = pl[i]
        out.append({'id': i, 'control': CONTROL[p['control']], 'team': p.get('team', 0 if p['control'] in ('neutral', 'hostile') else -1),
                    'race': p.get('race', ''), 'color': p.get('color', 0), 'start_loc': p.get('start_loc', 0), 'res_flags': 0, 'decal': ''})
    return {'width': width, 'height': height, 'locale_mode': 1, 'preview_type': 1, 'minimap_image': '', 'hover_image': '',
            # fog = Unexplored Areas Fog-of-War data id: 'Black' Black Mask, 'BlackNoUnhide' reduced radius; 'Dark' is NOT black mask (grey-mask fallback)
            'minimap_res': 1, 'difficulty': 0, 'fog': fog, 'lighting': lighting, 'playable': list(playable),
            'base_height': 30720, 'loading_type': 0, 'loading_image': '', 'loading_bar': '', 'loading_scale': 0,
            'loading_text': [-1, 0, 0, 800, 600], 'layout': '', 'layout_key': '', 'str27': '', 'flags': 16384, 'speed': 0,
            'sim_frame': 0, 'sim_max': 8192, 'sim_a': stamp, 'sim_b': stamp, 'speed_below': 16, 'authors': [], 'music': '',
            'players': out, 'start_locs': [], 'alliance': (0, 0, b''), 'team_slots': [], 'teams': [], 'enemy': (0, 0, b''),
            'light_type': 3, 'light_args': [0, 2], 'camera_type': 0, 'camera': [0, 0, 0, 0]}
