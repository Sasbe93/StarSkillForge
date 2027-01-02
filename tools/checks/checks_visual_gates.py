"""Visible impassable terrain, composed chambers, ability gates, bounded mission tests and creep removal."""
import collections
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np

from checks import check, P, F, ROOT
from sc2forge import analysis as A, reader

SOLID = re.compile(
    r'Rock|Cliff|Formation|Boulder|Chunks|Stalagmite|Spire|Pillar|Column|Crystal|Spike|Glacier|Shard|Mountain|'
    r'Icicle|Stalactite|Mesa|Sheared|Tower|Ruin|Wall|Building|Tree|Trunk|Wreck|Structure|Barrier|Fence|Hulk|'
    r'Stockpile|Container|Crates|Dock|Arch|Temple|Monolith|BonesLarge|Ship', re.I)
FLAT = re.compile(r'Small|Debris|Pebble|Crack|Dirt|Decal|Rubble|Gravel|Sand|Puddle|Ground|Floor|Light', re.I)
PROTECT = ('Invulnerable', 'Untargetable', 'Unselectable')


def entries(c, key):
    text = c.text('Design_Brief.md') or ''
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    return [m.group(1).strip() for m in re.finditer(
        r'^\s*(?:[-*]\s+)?' + re.escape(key) + r'\s*:\s*(.*?)\s*$', text, re.M)]


def regions(c):
    raw = c.files.get('Regions')
    out = {}
    if not raw:
        return out
    root = ET.fromstring(raw)
    for r in root.findall('region'):
        n = r.find('name')
        name = n.get('value', '') if n is not None else ''
        for sh in r.findall('shape'):
            if (sh.get('negative') or '').lower() in ('1', 'true'):
                continue
            q = sh.find('quad')
            if q is not None:
                x0, y0, x1, y1 = [float(v) for v in q.get('value').split(',')]
                out.setdefault(name, []).append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
                continue
            center, radius = sh.find('center'), sh.find('radius')
            if center is not None and radius is not None:
                x, y = [float(v) for v in center.get('value').split(',')[:2]]
                rr = float(radius.get('value'))
                out.setdefault(name, []).append((x - rr, y - rr, x + rr, y + rr))
    return out


def area(c, value, known):
    value = value.strip()
    if value in known:
        return known[value]
    for k, v in known.items():
        if k.lower() == value.lower():
            return v
    p = [x.strip() for x in value.split(',')]
    if len(p) == 4:
        try:
            x0, y0, x1, y1 = map(float, p)
        except ValueError:
            return None
        if 0 <= x0 < x1 <= c.mi['width'] and 0 <= y0 < y1 <= c.mi['height']:
            return [(x0, y0, x1, y1)]
    return None


def inside(o, rects):
    return any(x0 <= o['x'] <= x1 and y0 <= o['y'] <= y1 for x0, y0, x1, y1 in rects)


def scale(o):
    el = o.get('el')
    s = el.get('Scale') if el is not None else None
    if not s:
        return 1.0
    p = [float(v) for v in s.split(',')]
    return max(p[:2])


_FP = None


def footprint(t):
    global _FP
    if _FP is None:
        with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'doodad_footprints.json'), encoding='utf8') as f:
            _FP = json.load(f)['types']
    return (_FP.get(t) or {}).get('footprint') or ''


def paint_box(mask, x, y, w, h):
    H, W = mask.shape
    x0, x1 = max(0, int(math.floor(x - w / 2 + 0.5))), min(W, int(math.ceil(x + w / 2 - 0.5)))
    y0, y1 = max(0, int(math.floor(y - h / 2 + 0.5))), min(H, int(math.ceil(y + h / 2 - 0.5)))
    if x1 <= x0:
        x0, x1 = max(0, int(x)), min(W, int(x) + 1)
    if y1 <= y0:
        y0, y1 = max(0, int(y)), min(H, int(y) + 1)
    mask[y0:y1, x0:x1] = True


@check('visual_impassable', ['GEN-TER-16'], 'static', kinds=('mission', 'ladder', 'mod'))
def visual_impassable(c):
    from scipy import ndimage as ndi
    from sc2forge.mission import solid_disc
    pnp = c.pnp()
    if pnp is None or not pnp.any():
        return [P('no painted no-pathing cells')]
    lv, h = c.map.heightmap()
    lv = np.asarray(lv, int)
    natural = A.walkable(lv, h)
    H, W = natural.shape
    if pnp.shape != natural.shape:
        return [F('CellAttribute_Pnp does not match the terrain size (GEN-TER-16)')]
    # A narrow belt beside cliffs, gorges and low terrain.
    covered = ndi.distance_transform_edt(natural) <= 2.0 if (~natural).any() else np.zeros_like(natural)
    if c.files.get('t3Water'):
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import measure_liquid as ML
        liquid = ML.measure_files(c.map)
        deep = liquid['liquid_mask'] & (liquid['depth'] > 0.6)
        covered |= deep
    for d in c.doodads:
        t = d['type']
        if not SOLID.search(t) or FLAT.search(t):
            continue
        sc = scale(d)
        fp = footprint(t)
        m = re.search(r'(\d+)x(\d+)', fp)
        if m:
            paint_box(covered, d['x'], d['y'], float(m.group(1)) * sc, float(m.group(2)) * sc)
        else:
            for i, j in solid_disc(t, d['x'], d['y'], sc, (H, W)):
                covered[j, i] = True
    facts = _facts()
    for u in c.units:
        t = u['type']
        f = facts.get(t) or {}
        if A.is_mineral(t):
            paint_box(covered, u['x'], u['y'], 2, 1)
        elif A.is_geyser(t):
            paint_box(covered, u['x'], u['y'], 3, 3)
        elif f.get('structure') or re.search(r'DestructibleRock|DestructibleDebris|DestructibleCity|Unbuildable', t):
            fp = str(f.get('footprint') or '')
            m = re.search(r'(\d+)x(\d+)', t) or re.search(r'(\d+)x(\d+)', fp)
            w, hh = (float(m.group(1)), float(m.group(2))) if m else (2.0, 2.0)
            paint_box(covered, u['x'], u['y'], w, hh)

    L, B, R, T = c.mi['playable']
    play = np.zeros((H, W), bool)
    play[int(B):int(T), int(L):int(R)] = True
    exposed = pnp & natural & play & ~covered
    lab, n = ndi.label(exposed, structure=np.ones((3, 3), bool))
    bad = []
    if n:
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        for k in range(1, n + 1):
            # Single-cell fringe mismatches are tolerated; broad interiors and long invisible walls are not.
            if sizes[k] < 4:
                continue
            ys, xs = np.nonzero(lab == k)
            bad.append((int(sizes[k]), int(xs[0]), int(ys[0])))
    bad.sort(reverse=True)
    return [F('%d painted no-pathing cells near (%d,%d) lie on flat walkable-looking ground without a visible obstacle; '
              'clear the paint or cover the whole area with deep water, a gorge, cliffs or solid rocks and ruins (GEN-TER-16)'
              % b) for b in bad] or [P('painted no-pathing is confined to cliff belts and visible obstacles')]


_FACTS = None


def _facts():
    global _FACTS
    if _FACTS is None:
        with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'unit_facts.json'), encoding='utf8') as f:
            _FACTS = json.load(f)['units']
    return _FACTS


@check('composed_chambers', ['GEN-DOOD-04'], 'static', kinds=('mission',))
def composed_chambers(c):
    known = regions(c)
    chambers = []
    out = []
    declared_areas = set()
    for v in entries(c, 'CHAMBER'):
        p = [x.strip() for x in v.split('::')]
        if len(p) != 3 or not all(p) or any(re.search(r'<[^>]*>', x) for x in p):
            out.append(F('invalid CHAMBER %r; use CHAMBER: <name> :: <region or x0,y0,x1,y1> :: <composition> (GEN-DOOD-04)' % v))
            continue
        rects = area(c, p[1], known)
        if not rects:
            out.append(F('CHAMBER %s refers to unknown or invalid area %r (GEN-DOOD-04)' % (p[0], p[1])))
            continue
        declared_areas.add(p[1].lower())
        chambers.append((p[0], rects, p[2]))
    for name, rects in known.items():
        if re.match(r'^(chamber|cavern room|playable chamber)\b', name, re.I) and name.lower() not in declared_areas:
            chambers.append((name, rects, ''))
    names = collections.Counter(n.lower() for n, _, _ in chambers)
    for name, rects, composition in chambers:
        if names[name.lower()] > 1 or re.fullmatch(r'(chamber|room|area|place|cavern room|playable chamber)[ _-]*\d*', name, re.I):
            out.append(F('chamber %r needs its own descriptive name; declare CHAMBER in the brief (GEN-DOOD-04)' % name))
        ds = [d for d in c.doodads if inside(d, rects)]
        types = {d['type'] for d in ds}
        grouped = any(a['type'] != b['type'] and math.hypot(a['x'] - b['x'], a['y'] - b['y']) <= 4.0
                      for i, a in enumerate(ds) for b in ds[i + 1:])
        if len(ds) < 3 or len(types) < 2 or not grouped:
            out.append(F('chamber %s has %d doodads of %d types%s; compose a group of coast, ruin, vegetation or waymark doodads around a landmark while keeping the route clear (GEN-DOOD-04)'
                         % (name, len(ds), len(types), '' if grouped or not ds else ' and no grouped different props')))
    return out or [P('%d chambers are named and have composed doodads' % len(chambers))]


def strip_comments(s):
    rx = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
    return rx.sub(lambda m: m.group(0) if m.group(0).startswith('"') else ' ', s or '')


def closing(s, i, op='(', cl=')'):
    depth = 0
    quote = False
    esc = False
    for j in range(i, len(s)):
        ch = s[j]
        if quote:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                quote = False
            continue
        if ch == '"':
            quote = True
        elif ch == op:
            depth += 1
        elif ch == cl:
            depth -= 1
            if depth == 0:
                return j
    return len(s) - 1


def split_args(s):
    out, start, depth, quote, esc = [], 0, 0, False, False
    for i, ch in enumerate(s):
        if quote:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                quote = False
            continue
        if ch == '"':
            quote = True
        elif ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        elif ch == ',' and depth == 0:
            out.append(s[start:i].strip())
            start = i + 1
    if s.strip():
        out.append(s[start:].strip())
    return out


def calls(s, name):
    out = []
    for m in re.finditer(r'\b' + name + r'\s*\(', s):
        i = m.end() - 1
        j = closing(s, i)
        out.append((m.start(), split_args(s[i + 1:j])))
    return out


def functions(script):
    s = strip_comments(script)
    out = {}
    rx = re.compile(r'\b(?:void|bool|int|fixed|string|text|unit|unitgroup|point|timer|trigger|region|bank|doodad|actor|order)\s+(\w+)\s*\([^;{}]*?\)\s*\{')
    end = 0
    for m in rx.finditer(s):
        if m.start() < end:
            continue
        i = m.end() - 1
        j = closing(s, i, '{', '}')
        out[m.group(1)] = s[i + 1:j]
        end = j + 1
    return out


def no_strings(s):
    return re.sub(r'"(?:\\.|[^"\\])*"', '""', s)


def callees(body, fns):
    return [n for n in dict.fromkeys(re.findall(r'\b(\w+)\s*\(', no_strings(body))) if n in fns]


def reach(starts, fns, triggers=None):
    seen, stack = [], list(starts)
    while stack:
        n = stack.pop(0)
        if n in seen or n not in fns:
            continue
        seen.append(n)
        stack.extend(callees(fns[n], fns))
        if triggers:
            for _, a in calls(fns[n], 'TriggerExecute'):
                if len(a) >= 3 and a[2] == 'true' and a[0] in triggers:
                    stack.append(triggers[a[0]])
    return seen


def catalog(c, tag):
    out = {}
    for name, raw in sorted(c.files.items()):
        low = name.replace('\\', '/').lower()
        if not (low.endswith('.xml') and '/gamedata/' in low and raw):
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        for e in root:
            if tag(e.tag) and e.get('id'):
                key = e.get('id')
                d = out.setdefault(key, {'parent': None, 'flags': {}, 'el': [], 'tag': e.tag})
                if e.get('parent'):
                    d['parent'] = e.get('parent')
                for ch in e:
                    if ch.tag == 'FlagArray' and ch.get('index'):
                        d['flags'][ch.get('index')] = (ch.get('value') or '').lower() in ('1', 'true')
                    d['el'].append(ch)
    return out


def gates(c):
    known = regions(c)
    out, errs = [], []
    used = set()
    for v in entries(c, 'ABILITY_GATE'):
        p = [x.strip() for x in v.split('::')]
        if len(p) != 5 or not all(p) or p[3].lower() not in ('protected', 'destruction') or any(re.search(r'<[^>]*>', x) for x in p):
            errs.append(F('invalid ABILITY_GATE %r; use ABILITY_GATE: <name> :: <region or x0,y0,x1,y1> :: <ability> :: <protected|destruction> :: <how it opens and blends into scenery> (MIS-GATE-01)' % v))
            continue
        rects = area(c, p[1], known)
        if not rects:
            errs.append(F('ABILITY_GATE %s refers to unknown or invalid area %r (MIS-GATE-01)' % (p[0], p[1])))
            continue
        used.add(p[1].lower())
        out.append(dict(name=p[0], rects=rects, ability=p[2], mode=p[3].lower(), scenery=p[4]))
    for name, rects in known.items():
        if re.match(r'^ability[ _-]*gate\b', name, re.I) and name.lower() not in used:
            out.append(dict(name=name, rects=rects, ability='', mode='protected', scenery=''))
    return out, errs


def unit_flags(t, units, seen=()):
    if t in seen:
        return {}
    d = units.get(t)
    if d is None:
        if t.upper() in ('PATHINGBLOCKER', 'PLACEHOLDER') or t.endswith('CreepBlocker1x1') or t in ('PermanentCreepBlocker1x1',):
            return {k: True for k in PROTECT}
        return {}
    flags = unit_flags(d['parent'], units, seen + (t,)) if d['parent'] else {}
    flags.update(d['flags'])
    return flags


@check('gate_blockers', ['MIS-GATE-01'], 'static', kinds=('mission',))
def gate_blockers(c):
    gs, out = gates(c)
    units = catalog(c, lambda t: t == 'CUnit')
    s = strip_comments(c.script)
    setup = (c.manifest or {}).get('unit_setup') or []
    for g in gs:
        if g['mode'] == 'destruction':
            if len(re.findall(r'[A-Za-z]+', g['scenery'])) < 4:
                out.append(F('ability gate %s allows destruction without explaining why this is the intended route (MIS-GATE-01)' % g['name']))
            continue
        objects = [o for o in c.units + c.doodads if inside(o, g['rects'])]
        for o in objects:
            t = o['type']
            oid = str(o.get('id'))
            if o.get('tag') == 'ObjectDoodad':
                # Decorative flat doodads do not seal a passage.
                blocks = bool(footprint(t)) or bool(SOLID.search(t) and not FLAT.search(t))
                if not blocks:
                    continue
                if re.search(r'(?:^|[^A-Za-z])(?:Destructible|Breakable)', t, re.I):
                    out.append(F('ability gate %s is sealed by destructible doodad %s at (%g,%g); replace it with terrain or a protected blocker (MIS-GATE-01)'
                                 % (g['name'], t, o['x'], o['y'])))
                continue
            flags = unit_flags(t, units)
            refs = ['UnitFromId(%s)' % oid]
            for _ in range(3):
                for m in re.finditer(r'\b(\w+)\s*=\s*([^;]+);', s):
                    if m.group(2).strip() in refs and m.group(1) not in refs:
                        refs.append(m.group(1))
            for _, a in calls(s, 'UnitSetState'):
                if len(a) == 3 and a[0] in refs or (len(a) == 3 and re.sub(r'\s+', '', a[0]) == 'UnitFromId(%s)' % oid):
                    for k in PROTECT:
                        if a[1] == 'c_unitState' + {'Invulnerable': 'Invulnerable', 'Untargetable': 'Targetable', 'Unselectable': 'Selectable'}[k]:
                            on = a[2] == 'true'
                            flags[k] = on if k == 'Invulnerable' else not on
            for u in setup:
                if isinstance(u, list) and len(u) > 2 and str(u[0]) == oid and u[2]:
                    flags['Invulnerable'] = True
            missing = [k for k in PROTECT if not flags.get(k)]
            if missing:
                out.append(F('ability gate %s has blocker %s at (%g,%g) without %s; protect it on every point or use terrain, a cliff or a gorge (MIS-GATE-01)'
                             % (g['name'], t, o['x'], o['y'], ', '.join(missing))))
            elif t.upper() == 'PATHINGBLOCKER' or flags.get('NoDraw'):
                near = [d for d in c.doodads if SOLID.search(d['type']) and not FLAT.search(d['type'])
                        and math.hypot(d['x'] - o['x'], d['y'] - o['y']) <= 3.0]
                if not near:
                    out.append(F('ability gate %s uses invisible blocker %s at (%g,%g); integrate it into visible solid scenery (MIS-GATE-01)'
                                 % (g['name'], t, o['x'], o['y'])))
    return out or [P('%d ability gates use protected blockers, terrain or declared destruction' % len(gs))]


def resolve_text(expr, strings):
    m = re.search(r'StringExternal\s*\(\s*"([^"]+)"', expr)
    if m:
        return strings.get(m.group(1), m.group(1))
    m = re.search(r'"((?:\\.|[^"\\])*)"', expr)
    if m:
        v = m.group(1)
        return strings.get(v, v)
    return ''


GATE_TITLE = re.compile(
    r'\b(?:open|unlock|clear|remove|break|destroy|burn|melt|unseal|pass|cross|lower|disable|use)\b.*'
    r'\b(?:ability gate|barrier|barricade|blockade|obstacle|seal|force ?field|energy gate|shortcut gate)\b'
    r'|^(?:use|cast|activate|apply)\b', re.I)


@check('ability_objectives', ['MIS-OBJ-05'], 'static', kinds=('mission',))
def ability_objectives(c):
    gs, _ = gates(c)
    s = strip_comments(c.script)
    raw = c.files.get('enUS.SC2Data\\LocalizedData\\GameStrings.txt', b'').decode('utf-8-sig', 'replace')
    strings = dict(l.split('=', 1) for l in raw.splitlines() if '=' in l)
    core = [v.split('::')[0].strip().lower() for v in entries(c, 'ABILITY_CORE')
            if '::' in v and len(re.findall(r'[A-Za-z]+', v.split('::', 1)[1])) >= 4]
    promoted = {a[0] for _, a in calls(s, 'ObjectiveSetPrimary') if len(a) == 2 and a[1] == 'true'}
    out = []
    objectives = []
    for name, idx in (('ObjectiveCreate', 3), ('ObjectiveCreateForPlayers', 3)):
        for pos, a in calls(s, name):
            if len(a) <= idx:
                continue
            prefix = s[max(0, s.rfind(';', 0, pos) + 1):pos]
            m = re.search(r'(\w+)\s*=\s*$', prefix)
            if a[idx] == 'true' or (m and m.group(1) in promoted):
                objectives.append(resolve_text(a[0], strings))

    for title in objectives:
        clean = re.sub(r'<[^>]*>', '', title).strip()
        low = clean.lower()
        matched = None
        for g in gs:
            gn = g['name'].lower()
            if re.search(r'\b' + re.escape(gn) + r'\b', low) and re.search(
                    r'\b(open|unlock|clear|remove|break|burn|melt|unseal|pass|cross|lower|disable|use|destroy)\b', low):
                matched = g
                break
        ability_match = None
        for g in gs:
            if g['ability'] and re.search(r'\b' + re.escape(g['ability'].lower()) + r'\b', low) and re.match(r'(?:use|cast|activate|apply)\b', low):
                ability_match = g
        generic = bool(GATE_TITLE.search(clean)) and (
            re.search(r'\b(ability|barrier|barricade|blockade|obstacle|seal|force ?field|energy gate)\b', low)
            or (gs and re.match(r'(?:use|cast|activate|apply)\b', low)))
        if not (matched or ability_match or generic):
            continue
        g = matched or ability_match
        if g and g['ability'].lower() in core:
            continue
        if not g and core and (any(k in low for k in core) or len(core) == len(gs) > 0):
            continue
        out.append(F('main objective %r makes an ability obstacle the goal; state the mission outcome and present the gate as a hint or secondary objective. '
                     'Only when the ability itself is central, declare ABILITY_CORE: <ability> :: <why it is the core of this mission> (MIS-OBJ-05)' % clean))
    return out or [P('main objectives describe mission outcomes rather than ability obstacles')]


def loops(body):
    out = []
    for m in re.finditer(r'\bwhile\s*\(', body):
        i = m.end() - 1
        j = closing(body, i)
        cond = body[i + 1:j].strip()
        k = j + 1
        while k < len(body) and body[k].isspace():
            k += 1
        if k < len(body) and body[k] == '{':
            lb = body[k + 1:closing(body, k, '{', '}')]
        else:
            e = body.find(';', k)
            lb = body[k:e + 1] if e >= 0 else body[k:]
        out.append((cond, lb))
    return out


def bounded(cond, body):
    # A condition limited by an increasing/decreasing counter.
    for v in set(re.findall(r'\b([A-Za-z_]\w*)\s*(?:\+=|-=|\+\+|--|=(?!=))', body)):
        assignment = re.search(r'\b' + re.escape(v) + r'\s*(?:\+=|-=|\+\+|--|=(?!=)\s*' + re.escape(v) + r'\s*[+-])', body)
        if assignment and re.search(r'\b' + re.escape(v) + r'\b\s*(?:<|<=|>|>=)|(?:<|<=|>|>=)\s*\b' + re.escape(v) + r'\b', cond):
            return True
    clock = r'(?:GameGetMissionTime|TimerGetElapsed|TimerGetRemaining|TimerGetRemainingTime|TimerGetTime|GameTime|TimerRemaining)'
    if re.search(clock, cond) and re.search(r'[<>]=?', cond):
        return True
    # Break statements guarded by a timeout or counter.
    for m in re.finditer(r'\bif\s*\(', body):
        i = m.end() - 1
        j = closing(body, i)
        test = body[i + 1:j]
        k = j + 1
        while k < len(body) and body[k].isspace():
            k += 1
        if k < len(body) and body[k] == '{':
            branch = body[k:closing(body, k, '{', '}') + 1]
        else:
            e = body.find(';', k)
            branch = body[k:e + 1]
        if re.search(r'\bbreak\b', branch) and re.search(r'[<>]=?', test):
            if re.search(clock, test):
                return True
            for v in re.findall(r'\b[A-Za-z_]\w*\b', test):
                if re.search(r'\b' + re.escape(v) + r'\s*(?:\+=|-=|\+\+|--|=(?!=)\s*' + re.escape(v) + r'\s*[+-])', body):
                    return True
            if re.search(r'\b\w*(?:deadline|timeout|endtime|limit|elapsed)\w*\b', test, re.I) and re.search(
                    clock, body):
                return True
    # Condition compares a variable that stores elapsed time.
    for v in re.findall(r'\b\w+\b', cond):
        if re.search(r'\b' + re.escape(v) + r'\s*=(?!=)[^;]*' + clock, body):
            return True
    return False


def test_script(c):
    """Return the MainRun script: the declared separate test map, or the map itself."""
    from sc2forge import reader as R
    spec = entries(c, 'MISSION_TEST_RUN')
    if spec:
        rel = spec[0].split('::')[0].strip()
        path = rel if os.path.isabs(rel) else os.path.join(c.dir, rel)
        if os.path.exists(path):
            if os.path.abspath(path) == os.path.abspath(c.path):
                return c.script
            return R.read_map(path).files.get('MapScript.galaxy', b'').decode('utf-8', 'replace')
    return c.script


def numeric(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def mainrun_problems(script):
    fns = functions(script)
    roots = [n for n in fns if re.fullmatch(r'(?:\w+_)?MainRun', n, re.I) or n == 'vsf_MainRun']
    if not roots:
        return []
    clean = strip_comments(script)
    triggers = {}
    for m in re.finditer(r'\b(\w+)\s*=\s*TriggerCreate\s*\(\s*"(\w+)"', clean):
        triggers[m.group(1)] = m.group(2)
    reached = reach(roots, fns, triggers)
    out = []
    for n in reached:
        body = fns[n]
        for cond, lb in loops(body):
            waits = re.search(r'\bWait(?:Until\w*)?\s*\(', lb)
            wave = re.search(r'UnitIsAlive|UnitGroupCount|UnitGroupEmpty|wave|enemy|enemies|alive|remaining', cond, re.I)
            infinite = cond == 'true'
            if (waits or wave or infinite) and (wave or infinite) and not bounded(cond, lb):
                out.append('%s waits without a time limit (while (%s)); spawn and order units without blocking, then assert with a bounded timeout (MIS-TEST-01)'
                           % (n, ' '.join(cond.split())))
        if re.search(r'\b(?:libNtve_gf_WaitUntilCondition|WaitUntil)\s*\(', body):
            out.append('%s synchronously waits for an external condition without a timeout; use a bounded polling loop (MIS-TEST-01)' % n)

    for root in roots:
        body = fns[root]
        idx = body.rfind('"summary"')
        summary = None
        if idx >= 0:
            summary = idx
        else:
            for mm in re.finditer(r'\b(\w*Summary)\s*\(', body, re.I):
                summary = mm.start()
        if summary is None:
            out.append('%s has no final summary; write the summary after all stages, including failed or timed-out stages (MIS-TEST-01)' % root)
            continue
        before = body[:summary]
        for ret in re.finditer(r'\breturn\b[^;]*;', no_strings(before)):
            line = before[before.rfind(';', 0, ret.start()) + 1:ret.end()]
            out.append('%s can return before its final summary (%s); record the failure and continue to the summary (MIS-TEST-01)'
                       % (root, ' '.join(line.split())[-120:]))

    # Stage dialogs: global dialogs named for MainRun/stage, and dialogs created by reachable functions.
    dialogs = []
    seen = set()
    def collect(text):
        for m in re.finditer(r'(?:\b(\w+)\s*=\s*)?\bDialogCreate\s*\(', text):
            j = text.find('(', m.start() + (len(m.group(0)) - 1))
            end = closing(text, j)
            a = split_args(text[j + 1:end])
            dialogs.append((m.group(1) or '', a))

    reachable_bodies = [fns[n] for n in reached]
    for b in reachable_bodies:
        collect(b)
    outside = clean
    for b in fns.values():
        if b:
            outside = outside.replace(b, '', 1)
    for text in [outside] + [b for n, b in fns.items() if n not in reached]:
        for m in re.finditer(r'\b(\w*(?:Main|Stage|Test)\w*Dialog\w*|\w*(?:Main|Stage|Test)Dialog)\s*=\s*DialogCreate\s*\(', text, re.I):
            j = m.end() - 1
            dialogs.append((m.group(1), split_args(text[j + 1:closing(text, j)])))

    counters = []
    for m in re.finditer(r'\b(\w*(?:counter|timer|objective)\w*)\s*=\s*DialogCreate\s*\(', clean, re.I):
        j = m.end() - 1
        a = split_args(clean[j + 1:closing(clean, j)])
        if len(a) >= 5 and a[2] in ('c_anchorTop', 'c_anchorTopLeft', 'c_anchorTopRight'):
            vals = [numeric(a[i]) for i in (0, 1, 3, 4)]
            if None not in vals:
                counters.append((a[2], vals))

    positions = {}
    for b in [clean]:
        for _, a in calls(b, 'DialogSetPosition'):
            if len(a) >= 4:
                positions.setdefault(a[0], []).append(a[1:4])

    def check_dialog(name, w, h, anchor, x, y):
        wh = [numeric(w), numeric(h), numeric(x), numeric(y)]
        if None in wh:
            return
        w, h, x, y = wh
        key = (name, w, h, anchor, x, y)
        if key in seen:
            return
        seen.add(key)
        label = name or 'stage dialog'
        msg = None
        if anchor in ('c_anchorTop', 'c_anchorTopLeft', 'c_anchorTopRight'):
            left = x if anchor == 'c_anchorTopLeft' else (1920 - x - w if anchor == 'c_anchorTopRight' else 960 + x - w / 2)
            top = y
            if top < 100:
                msg = 'overlaps the mission counter area at the top'
            for ca, (cw, ch, cx, cy) in counters:
                cl = cx if ca == 'c_anchorTopLeft' else (1920 - cx - cw if ca == 'c_anchorTopRight' else 960 + cx - cw / 2)
                if left < cl + cw and cl < left + w and top < cy + ch and cy < top + h:
                    msg = 'overlaps a mission counter dialog'
        elif anchor in ('c_anchorBottom', 'c_anchorBottomLeft', 'c_anchorBottomRight'):
            left = x if anchor.endswith('Left') else (1920 - x - w if anchor.endswith('Right') else 960 + x - w / 2)
            top = 1200 - y - h
        elif anchor in ('c_anchorCenter', 'c_anchorCenterLeft', 'c_anchorCenterRight'):
            left = x if anchor.endswith('Left') else (1920 - x - w if anchor.endswith('Right') else 960 + x - w / 2)
            top = 600 + y - h / 2
        else:
            return
        if left < 0 or top < 0 or left + w > 1920 or top + h > 1200 or w <= 0 or h <= 0:
            msg = 'extends outside the screen'
        if msg:
            out.append('%s %s (%g x %g, %s, %g, %g); keep the stage dialog within the screen and below mission counters (MIS-TEST-01)'
                       % (label, msg, w, h, anchor, x, y))

    for name, a in dialogs:
        if len(a) < 5:
            continue
        check_dialog(name, a[0], a[1], a[2], a[3], a[4])
        for p in positions.get(name, []) if name else []:
            check_dialog(name, a[0], a[1], p[0], p[1], p[2])
    return list(dict.fromkeys(out))


@check('mainrun_blocking_helpers', ['MIS-TEST-01'], 'static', scope='delivery', kinds=('mission',))
def mainrun_blocking_helpers(c):
    scripts = [c.script]
    t = test_script(c)
    if t != c.script:
        scripts.append(t)
    out = []
    for s in scripts:
        out.extend(mainrun_problems(s))
    return [F(x) for x in dict.fromkeys(out)] or [P('MainRun waits are bounded, reaches its summary and keeps stage dialogs clear of counters')]


def removals(body):
    out = set()
    for _, a in calls(body, 'CreepModify'):
        if len(a) == 4:
            add = a[2].strip().lower()
            permanent = a[3].strip().lower()
            if add in ('false', '0'):
                if permanent in ('true', '1'):
                    out.add('permanent')
                elif permanent in ('false', '0'):
                    out.add('normal')
                else:
                    out.add('dynamic')
    return out


def asserts_no_creep(body):
    if re.search(r'!\s*\(?\s*CreepIsPresent\s*\(', body):
        return True
    for pos, a in calls(body, 'CreepIsPresent'):
        m = re.compile(r'CreepIsPresent\s*\(').match(body, pos)
        if not m:
            continue
        j = closing(body, m.end() - 1)
        if re.match(r'\s*\)?\s*==\s*(?:false|0)\b', body[j + 1:]):
            return True
        before = body[max(0, pos - 160):pos]
        am = re.search(r'\b(\w+)\s*=\s*$', before)
        if am and re.search(r'(?:!\s*' + re.escape(am.group(1)) + r'\b|\b' + re.escape(am.group(1)) + r'\s*==\s*false)', body[j + 1:]):
            return True
    return False


@check('creep_removal', ['MIS-CREEP-01'], 'static', scope='delivery', kinds=('mission', 'ladder', 'mod'))
def creep_removal(c):
    fns = functions(c.script)
    ts = test_script(c)
    tfns = functions(ts)
    roots = [n for n in tfns if re.search(r'MainRun$', n, re.I)]
    # Tests may also use separately named unit-test functions.
    test_roots = roots + [n for n in tfns if re.search(r'(?:UnitTest|TestCreep|CreepTest)', n, re.I)]
    test_reached = reach(test_roots, tfns, None)
    if not any(asserts_no_creep(tfns[n]) for n in test_reached):
        extra = [n for n in tfns if re.search(r'test', n, re.I)]
        test_reached = list(dict.fromkeys(test_reached + reach(extra, tfns)))

    is_test = lambda n: re.search(r'MainRun|MainStage|(?:^|_)Test|UnitTest|CreepTest', n, re.I) is not None
    targets = []
    out = []
    for v in entries(c, 'CREEP_REMOVAL'):
        p = [x.strip() for x in v.split('::')]
        if len(p) != 2 or not all(p):
            out.append(F('invalid CREEP_REMOVAL; use CREEP_REMOVAL: <ability> :: <Galaxy function> (MIS-CREEP-01)'))
        elif p[1] not in fns:
            out.append(F('CREEP_REMOVAL %s names missing function %s (MIS-CREEP-01)' % (p[0], p[1])))
        else:
            targets.append(p[1])

    # Ability descriptions in localized strings can identify a declared ability without a brief entry.
    direct = [n for n, b in fns.items() if removals(b) and not is_test(n)]
    for n in direct:
        combined = removals(fns[n])
        callee = reach([n], fns)
        for k in callee:
            combined |= removals(fns[k])
        full = {'normal', 'permanent'} <= combined
        if full:
            targets.append(n)
            continue
        # Separate helper functions may remove one kind each for a common ability handler.
        parents = []
        for p in fns:
            if p != n and not is_test(p) and n in callees(fns[p], fns):
                union = set()
                for k in reach([p], fns):
                    union |= removals(fns[k])
                if {'normal', 'permanent'} <= union:
                    parents.append(p)
        targets.extend(parents or [n])

    for n in dict.fromkeys(targets):
        union = set()
        for k in reach([n], fns):
            union |= removals(fns[k])
        missing = [k for k in ('normal', 'permanent') if k not in union]
        if missing:
            out.append(F('creep removal %s does not remove %s creep; call CreepModify(point, radius, false, false) and CreepModify(point, radius, false, true) over the target area (MIS-CREEP-01)'
                         % (n, ' and '.join(missing))))
        checked = False
        for t in test_reached:
            path = reach([t], tfns)
            if asserts_no_creep(tfns[t]) and (n in path or removals(tfns[t])):
                checked = True
                break
        if not checked:
            out.append(F('creep removal %s has no test asserting CreepIsPresent is false; add normal and permanent creep in the mission test, use the ability and assert !CreepIsPresent(point) (MIS-CREEP-01)' % n))
    return out or [P('%d creep-removal handlers remove both creep types and are tested' % len(set(targets)))]


def mod_creep_findings(files):
    """Standalone mod libraries remove both kinds of creep; the map carrying the mod runs the assertion test."""
    libs = {n: (b.decode('utf-8', 'replace') if isinstance(b, bytes) else b)
            for n, b in files.items() if n.replace('/', '\\').lower().endswith('.galaxy')}
    if not any('CreepModify' in s for s in libs.values()):
        return []
    fns = {}
    for _, s in sorted(libs.items()):
        fns.update(functions(s))
    out = []
    for n, body in fns.items():
        if not removals(body):
            continue
        combined = set()
        for k in reach([n], fns):
            combined |= removals(fns[k])
        full = {'normal', 'permanent'} <= combined
        if not full:
            for parent, pb in fns.items():
                if parent != n and n in callees(pb, fns):
                    union = set()
                    for k in reach([parent], fns):
                        union |= removals(fns[k])
                    if {'normal', 'permanent'} <= union:
                        full = True
                        break
        if not full:
            missing = ', '.join(k for k in ('normal', 'permanent') if k not in combined)
            out.append(F('mod function %s does not remove %s creep; call CreepModify at the same target and radius for normal and permanent creep (MIS-CREEP-01)' % (n, missing)))
    return out or [P('mod libraries remove normal and permanent creep (MIS-CREEP-01)')]
