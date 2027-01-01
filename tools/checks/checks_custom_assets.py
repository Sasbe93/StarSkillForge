#!/usr/bin/env python3
"""GEN-ASSET-01: every custom unit or building has its own extra assets.

  python3 tools/checks/checks_custom_assets.py <map.SC2Map | mod.SC2Mod | folder> [--notes Design_Note.md ...]

For every custom (non-stock) unit or building that players can see, the check resolves the unit actor through its
parent chain and reports FAIL when
  - the button icon (UnitIcon) is missing, is not shipped in the map or mod, is not 76x76, or has no transparent
    background (a stock icon, or a dark opaque crop, is not an own icon),
  - the wireframe or the group icon is missing, not shipped, or not 140x140 (the stock size of every race; DXT5 without mipmaps recommended),
  - the portrait model is missing or is a stock portrait model,
  - a building has no placement model, no construction model (BuildModel) or no footprint,
  - the selection responses (Ready, What, Yes, Attack, Pissed) resolve to a stock unit's sounds or to no sound,
  - the death sound is missing or is another unit's death sound,
  - the name or tooltip string is missing.
Weapon and armor icons are checked by GEN-UPGRADE-01; weapon launch and impact sounds by GEN-SOUND-01.
A documented exception is CUSTOM_ASSET_OK: <unit>/<asset or *> :: <reason> in Design_Brief.md or Design_Note.md.
A shared stock building portrait needs such a documented decision.
Static only: a pass does not prove the assets look right in game."""
import gzip, io, json, os, re, struct, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
RULE = 'GEN-ASSET-01'
NOTE_RE = re.compile(r'^\s*(?:[-*]\s*)?CUSTOM_ASSET_OK:\s*([^/\s]+)/(\S+)\s*::\s*(\S.*?)\s*$', re.M)
NOTE_FILES = ('Design_Brief.md', 'Design_Note.md')
RESPONSES = ('Ready', 'What', 'Yes', 'Attack', 'Pissed')


def norm(p):
    return (p or '').replace('/', '\\').lower()


def base(p):
    return norm(p).split('\\')[-1]


def fam(t):
    for p in ('CUnit', 'CActor', 'CModel', 'CSound', 'CFootprint'):
        if t.startswith(p):
            return p
    return t


class Cat:
    def __init__(self):
        self.e = {}
        self.local = set()

    def add(self, el, local):
        i = el.get('id')
        if not i:
            return
        k = (fam(el.tag), i)
        if k not in self.e:
            self.e[k] = ET.Element(el.tag, {'id': i})
        d = self.e[k]
        for a, v in el.attrib.items():
            if a != 'id':
                d.set(a, v)
        for ch in el:
            idx = ch.get('index')
            if idx is not None:
                for old in list(d):
                    if old.tag == ch.tag and old.get('index') == idx:
                        d.remove(old)
            import copy
            d.append(copy.deepcopy(ch))
        if local:
            self.local.add(k)

    def chain(self, f, i):
        out, seen = [], set()
        while i and (f, i) in self.e and i not in seen:
            seen.add(i)
            out.append(self.e[(f, i)])
            i = self.e[(f, i)].get('parent')
        return out

    def parents_to_stock_end(self, f, i):
        """Parent ids including stock parents that are not in the table."""
        out = []
        seen = set()
        while i and i not in seen:
            seen.add(i)
            out.append(i)
            e = self.e.get((f, i))
            i = e.get('parent') if e is not None else None
        return out


def load_stock(cat):
    t = json.loads(gzip.decompress(open(os.path.join(HERE, 'data', 'stock_upgrade_icons.json.gz'), 'rb').read()).decode())
    units = set(t['units'])
    actors = {}   # actor id -> unit
    for i, d in t['actors'].items():
        el = ET.Element('CActorUnit', {'id': i})
        if d.get('p'):
            el.set('parent', d['p'])
        if d.get('u'):
            el.set('unitName', d['u'])
        cat.add(el, False)
        actors[i] = d.get('u') or i
    for i, d in t['units'].items():
        el = ET.Element('CUnit', {'id': i})
        if d.get('p'):
            el.set('parent', d['p'])
        for kd in d.get('k', []):
            kd = dict(kd)
            tg = kd.pop('t')
            ET.SubElement(el, tg, kd)
        cat.add(el, False)
    extra = os.path.join(HERE, 'data', 'stock_unit_assets.json.gz')
    assets = json.loads(gzip.decompress(open(extra, 'rb').read()).decode()) if os.path.exists(extra) else {}
    for i, d in assets.get('actors', {}).items():
        el = ET.Element('CActorUnit', {'id': i})
        if d.get('p'):
            el.set('parent', d['p'])
        for k in ('UnitIcon', 'PortraitModel', 'Model', 'BuildModel', 'PlacementModel'):
            if k in d:
                ET.SubElement(el, k, {'value': d[k]})
        for k in ('Wireframe', 'GroupIcon'):
            if k in d:
                ET.SubElement(ET.SubElement(el, k), 'Image', {'value': d[k]})
        for r in RESPONSES:
            if 's_' + r in d:
                ET.SubElement(el, 'SoundArray', {'index': r, 'value': d['s_' + r]})
        if 'death' in d:
            ET.SubElement(el, 'DeathArray', {'index': 'Normal', 'SoundLink': d['death']})
        cat.add(el, False)
    for u, a in assets.get('unit_actor', {}).items():
        assets.setdefault('_unit_actor', {})[u] = a
    return units, assets


def dds_info(b):
    if len(b) < 128 or b[:4] != b'DDS ':
        return None
    h, w = struct.unpack_from('<II', b, 12)
    return w, h


def alpha_cutout(b):
    # Stock button icons and wireframes are cut out on transparency: measured
    # stock examples are 32-76% transparent. A render on an opaque backdrop
    # with a few transparent corners is not the stock style.
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(b)).convert('RGBA')
        px = list(im.getdata())
        return sum(1 for x in px if x[3] < 10) / len(px) >= 0.25
    except Exception:
        return None


def wireframe_style(b):
    # Stock wireframes are shaded monochrome silhouettes on transparency:
    # silver/grey (Protoss, Terran) or a single orange hue (Zerg). A
    # full-colour render is not a wireframe.
    try:
        import colorsys
        from PIL import Image
        im = Image.open(io.BytesIO(b)).convert('RGBA')
        hues = []
        for r, g, bl, a in im.getdata():
            if a <= 200:
                continue
            h, sat, _v = colorsys.rgb_to_hsv(r / 255, g / 255, bl / 255)
            if sat > 0.25:
                hues.append(int(h * 12) % 12)
        if len(hues) < 50:
            return True
        top = max(hues.count(h) for h in set(hues))
        return top / len(hues) >= 0.8
    except Exception:
        return None


def strings(files):
    out = {}
    for n, b in files.items():
        nn = n.replace('/', '\\')
        if nn.lower().endswith('localizeddata\\gamestrings.txt'):
            loc = nn.split('\\')[0]
            d = out.setdefault(loc, {})
            for line in b.decode('utf-8-sig', 'replace').splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    d[k.strip()] = v.strip()
    return out


def check_files(files, note_texts=()):
    files = {k.replace('/', '\\'): v for k, v in files.items()}
    shipped = {norm(k): v for k, v in files.items()}
    cat = Cat()
    stock_units, stock_assets = load_stock(cat)
    errs = []
    for n, b in sorted(files.items()):
        if n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml'):
            try:
                root = ET.fromstring(b)
            except ET.ParseError as ex:
                errs.append('%s: %s' % (n, ex))
                continue
            for el in root:
                cat.add(el, True)
    exempt = {}
    for t in note_texts:
        for m in NOTE_RE.finditer(t):
            exempt.setdefault(m.group(1), {})[m.group(2)] = m.group(3)
    rows = [('FAIL', '%s GameData XML does not parse: %s' % (RULE, e)) for e in errs]
    gs = strings(files)

    def ok_ex(u, asset):
        ex = exempt.get(u, {})
        return ex.get(asset) or ex.get('*')

    def F(u, asset, msg):
        r = ok_ex(u, asset)
        if r:
            rows.append(('PASS', '%s %s/%s exempt by design note: %s' % (RULE, u, asset, r)))
        else:
            rows.append(('FAIL', '%s %s: %s; or document CUSTOM_ASSET_OK: %s/%s :: <reason>' % (RULE, u, msg, u, asset)))

    def flag(uid, name):
        v = False
        for e in reversed(cat.chain('CUnit', uid)):
            for c in e.findall('FlagArray'):
                if c.get('index') == name:
                    v = c.get('value') == '1'
        return v

    def actor_field(aid, tag):
        for e in cat.chain('CActor', aid):
            v = None
            for c in e.findall(tag):
                if tag in ('Wireframe', 'GroupIcon', 'WireframeShield'):
                    # Stock form is a struct: <Wireframe><Image value="..."/></Wireframe>.
                    # A value attribute on the struct itself is ignored in game.
                    im = c.find('Image')
                    if im is not None and im.get('value'):
                        v = im.get('value')
                elif c.get('value') is not None:
                    v = c.get('value')
            if v is not None:
                return v, e.get('id')
        return None, None

    def sound_array(aid, tag, index):
        for e in cat.chain('CActor', aid):
            v = None
            found = False
            for c in e.findall(tag):
                if c.get('index') == index:
                    found = True
                    v = None if c.get('removed') == '1' else c.get('SoundLink') if tag == 'DeathArray' else c.get('value')
            if found:
                return v, e.get('id')
        return None, None

    def model_path(mid):
        for e in cat.chain('CModel', mid):
            for c in e.findall('Model'):
                if c.get('value'):
                    return c.get('value')
        return None

    actors = {}
    for (f, i), e in cat.e.items():
        if f == 'CActor' and e.tag == 'CActorUnit':
            actors.setdefault(e.get('unitName') or i, []).append(i)

    stock_portraits = set(stock_assets.get('portrait_models', []))
    stock_icons = {base(x) for x in stock_assets.get('icons', [])}
    stock_sounds = set(stock_assets.get('sounds', []))
    stock_sound_owner = stock_assets.get('sound_owner', {})
    sound_files = stock_assets.get('sound_files', {})

    def shared_sound(sid):
        seen = set()
        while sid and sid not in seen:
            seen.add(sid)
            d = sound_files.get(sid)
            if not d:
                return False
            if any('sharedeffects' in norm(f) for f in d.get('f', [])):
                return True
            sid = d.get('p')
        return False

    checked = 0
    _asset_hashes = {}
    custom_units = sorted(i for (f, i) in cat.local if f == 'CUnit' and i not in stock_units and cat.e[(f, i)].tag == 'CUnit')
    for uid in custom_units:
        if flag(uid, 'NoDraw') and flag(uid, 'Unselectable'):
            continue

        def resolved_flag(name):
            chain = cat.chain('CUnit', uid)
            value = 'MISSILE' in cat.parents_to_stock_end('CUnit', uid)
            for e in reversed(chain):
                for c in e.findall('FlagArray'):
                    if c.get('index') == name:
                        value = c.get('value') == '1'
            return value

        # Unselectable projectiles drawn only by a missile actor are not units the player selects.
        missile_actors = [e for (f, i), e in cat.e.items()
                          if f == 'CActor' and e.tag == 'CActorMissile' and (e.get('unitName') or i) == uid]
        if (not actors.get(uid) and missile_actors and resolved_flag('Missile')
                and resolved_flag('Unselectable') and not flag(uid, 'Structure')):
            continue
        acts = actors.get(uid) or ([uid] if ('CActor', uid) in cat.e else [])
        if not acts:
            # Burrowed forms and alternate forms are shown by the actor of their base unit.
            for suffix in ('Burrowed', 'Uprooted', 'Sieged', 'Phasing'):
                if uid.endswith(suffix):
                    base_u = uid[:-len(suffix)]
                    acts = actors.get(base_u) or []
                    if not acts and base_u in stock_assets.get('_unit_actor', {}):
                        acts = [stock_assets['_unit_actor'][base_u]]
            if not acts:
                F(uid, 'actor', 'custom unit has no unit actor, so it has no icon, wireframe or portrait of its own')
                continue
            if uid.endswith('Burrowed'):
                continue   # same actor and assets as the unburrowed unit, which is checked itself
        checked += 1
        building = flag(uid, 'Structure')
        aid = sorted(acts)[0]

        def texture(asset, label, size, cutout=False, wireframe=False):
            if asset in ('Wireframe', 'GroupIcon'):
                for e in cat.chain('CActor', aid):
                    for c in e.findall(asset):
                        if c.get('value') and c.find('Image') is None:
                            F(uid, asset, '%s is bound as <%s value="..."/>, which the game ignores; '
                              'stock actors bind it as a struct <%s><Image value="..."/></%s> on the unit actor'
                              % (label, asset, asset, asset))
                            return
            v, src = actor_field(aid, asset)
            if asset in ('Wireframe', 'GroupIcon') and not v and asset == 'GroupIcon':
                v, src = actor_field(aid, 'Wireframe')
            if not v:
                F(uid, asset, 'no %s is set on its actor' % label)
                return
            key = norm(v)
            if key not in shipped:
                F(uid, asset, '%s %s is not shipped in the map or mod (a stock %s of another unit)' % (label, base(v), label))
                return
            import hashlib as _hl
            _h = _hl.md5(shipped[key]).hexdigest()
            _prev = _asset_hashes.get((asset, _h))
            if _prev and _prev != uid:
                F(uid, asset, '%s is byte-identical to the %s of %s; every custom entity needs its own '
                  'icon/wireframe matching its model, not a shared copy' % (label, label, _prev))
            else:
                _asset_hashes[(asset, _h)] = uid
            if shipped[key][84:88] != b'DXT5':
                F(uid, asset, '%s %s is not DXT5 DDS like every stock icon/wireframe; uncompressed or '
                  'mis-encoded DDS can fail to resolve in game and show no wireframe/icon' % (label, base(v)))
            info = dds_info(shipped[key])
            if info and info != size:
                F(uid, asset, '%s %s is %dx%d, expected %dx%d' % (label, base(v), info[0], info[1], size[0], size[1]))
            if cutout:
                cut = alpha_cutout(shipped[key])
                if cut is False:
                    F(uid, asset, '%s %s has no transparent background; use the stock icon style, cut out on transparency'
                      % (label, base(v)))
            if wireframe and wireframe_style(shipped[key]) is False:
                F(uid, asset, '%s %s is a full-colour image, not a stock wireframe; use a shaded monochrome '
                  'silhouette on transparency (silver for Protoss/Terran, single orange hue for Zerg)'
                  % (label, base(v)))

        texture('UnitIcon', 'button icon', (76, 76), cutout=True)
        texture('HeroIcon', 'hero icon', (76, 76), cutout=True)
        texture('Wireframe', 'wireframe', (140, 140), cutout=True, wireframe=True)
        texture('GroupIcon', 'group icon', (140, 140), cutout=True, wireframe=True)

        pm, src = actor_field(aid, 'PortraitModel')
        if not pm:
            F(uid, 'PortraitModel', 'no portrait model is set on its actor')
        else:
            path = model_path(pm)
            own = ('CModel', pm) in cat.local and path and norm(path) in shipped
            if not own:
                F(uid, 'PortraitModel', 'portrait model %s is a stock portrait%s' % (pm, ' shared by stock buildings' if pm and 'Building' in pm else ''))

        if building:
            for tag, label in (('PlacementModel', 'placement model'), ('BuildModel', 'construction model')):
                v, _ = actor_field(aid, tag)
                if not v:
                    F(uid, tag, 'building has no %s' % label)
            fp = None
            for e in reversed(cat.chain('CUnit', uid)):
                for c in e.findall('Footprint'):
                    fp = c.get('value')
            if not fp:
                F(uid, 'Footprint', 'building has no footprint')

        # responses
        borrowed, missing = [], []
        for r in RESPONSES:
            v, src = sound_array(aid, 'SoundArray', r)
            if v is None:
                missing.append(r)
                continue
            sid = v.replace('##unitName##', uid).replace('##id##', aid)
            if ('CSound', sid) in cat.local:
                continue
            if sid in stock_sounds:
                borrowed.append('%s=%s' % (r, sid))
            else:
                missing.append(r)
        if borrowed:
            F(uid, 'responses', 'selection responses use stock sounds (%s)' % ', '.join(borrowed))
        if missing:
            F(uid, 'responses', 'selection responses %s have no sound of their own' % ', '.join(missing))

        dv, src = sound_array(aid, 'DeathArray', 'Normal')
        if not dv:
            F(uid, 'death', 'no death sound is set')
        elif ('CSound', dv) not in cat.local:
            owner = stock_sound_owner.get(dv)
            if owner and owner != uid and not shared_sound(dv):
                F(uid, 'death', 'death sound %s is the death sound of the stock unit %s' % (dv, owner))

        names = [d for d in gs.values()]
        if not any(d.get('Unit/Name/' + uid) for d in names):
            F(uid, 'strings', 'no Name string (Unit/Name/%s)' % uid)
        if not any(d.get('Unit/Description/' + uid) or d.get('Button/Tooltip/' + uid) for d in names):
            F(uid, 'strings', 'no tooltip or description string')
    if not any(s == 'FAIL' for s, _ in rows):
        rows.append(('PASS', '%s %d custom units and buildings checked for own assets' % (RULE, checked)))
    return rows


def load_path(path):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
    from sc2forge import reader
    return reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)


def notes_near(path, files):
    texts = []
    d = os.path.abspath(path)
    dirs = [d, os.path.dirname(d)] if os.path.isdir(path) else [os.path.dirname(d)]
    for dd in dirs:
        for n in NOTE_FILES:
            p = os.path.join(dd, n)
            if os.path.exists(p):
                texts.append(open(p, encoding='utf-8', errors='replace').read())
    for n, b in files.items():
        if n.replace('/', '\\').split('\\')[-1] in NOTE_FILES:
            texts.append(b.decode('utf-8', 'replace'))
    return texts


def check_map(c):
    files = {k.replace('/', '\\'): v for k, v in c.files.items()}
    return check_files(files, notes_near(c.path, files))


def main():
    args = sys.argv[1:]
    notes = []
    while '--notes' in args:
        i = args.index('--notes')
        notes.append(open(args[i + 1], encoding='utf-8', errors='replace').read())
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        sys.exit(2)
    files = load_path(args[0])
    rows = check_files(files, notes_near(args[0], files) + notes)
    for s, m in rows:
        print('%-4s %s' % (s, m))
    nf = sum(s == 'FAIL' for s, _ in rows)
    print('%d FAIL. Static only: does not prove the assets in game.' % nf)
    sys.exit(1 if nf else 0)


if __name__ == '__main__':
    main()
