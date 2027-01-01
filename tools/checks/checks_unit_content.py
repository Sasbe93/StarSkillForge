
"""Restored stock sizes (GEN-SIZE-01), force attacks on friendly targets (GEN-FORCE-01) and behaviour display
(GEN-BUFF-01). Static only; a pass does not prove the behaviour in game."""
import json, os, re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
with open(os.path.join(HERE, 'data', 'stock_unit_display.json'), encoding='utf-8') as _f:
    DATA = json.load(_f)
with open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json'), encoding='utf-8') as _f:
    REFS = json.load(_f)
STOCK_BEHAVIORS = set(REFS['behaviors']) | set(DATA['hidden_behaviors']) | set(DATA['behavior_display'])
STOCK_WEAPONS = set(REFS['weapons'])
HIDDEN = set(DATA['hidden_behaviors'])

NOTE_NAMES = ('Design_Brief.md', 'Design_Note.md', 'Self_Review.md', 'CHANGELOG.md', 'Changelog.md', 'changelog.md')

RESTORE = re.compile(
    r'\b(?:restor(?:e|ed|es)|reset|revert(?:ed|s)?|return(?:ed|s)?|set\s+back|went\s+back|go(?:es)?\s+back|back)\b'
    r'[^.\n;]{0,80}?\b(?:stock|normal|original|default|standard)\s+(?:size|scale)\b', re.I)


def decode(b):
    return b.decode('utf-8-sig', 'replace') if isinstance(b, (bytes, bytearray)) else str(b)


def catalog(files, prefix):
    """Local catalog entries merged by id, in file order."""
    out = {}
    for name in sorted(files):
        n = name.replace('\\', '/').lower()
        if not n.endswith('.xml') or '/gamedata/' not in '/' + n:
            continue
        try:
            root = ET.fromstring(files[name])
        except ET.ParseError:
            continue  # existing checks report malformed XML
        for e in root:
            i = e.get('id')
            if not i or not e.tag.startswith(prefix):
                continue
            d = out.setdefault(i, {'chain': [], 'parent': None})
            if e.get('parent'):
                d['parent'] = e.get('parent')
            d['chain'].extend(list(e))
    return out


def notes_for(path, files):
    texts = []
    if path:
        p = os.path.abspath(path)
        dirs = [os.path.dirname(p)]
        if os.path.isdir(p):
            dirs.insert(0, p)
        for d in dirs:
            for n in os.listdir(d) if os.path.isdir(d) else []:
                if n in NOTE_NAMES or re.match(r'(?:Design_Note|Design_Brief|CHANGELOG|Changelog)[_.-].*\.(?:md|txt)$', n):
                    fp = os.path.join(d, n)
                    if os.path.isfile(fp):
                        with open(fp, encoding='utf-8', errors='replace') as f:
                            texts.append(f.read())
    for n, b in files.items():
        base = n.replace('\\', '/').split('/')[-1]
        if base in NOTE_NAMES:
            texts.append(decode(b))
    return '\n'.join(texts)


def strings_of(files):
    out = {}
    for n in sorted(files):
        low = n.replace('\\', '/').lower()
        if low.endswith('gamestrings.txt'):
            target = out.setdefault(low, {})
            for line in decode(files[n]).splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    target[k.strip()] = v.strip()
    return out


def age_mentions(notes, units, files):
    """{unit id: explicit stock reference or None} for units declared restored to stock size."""
    names = {}
    allstr = {}
    for d in strings_of(files).values():
        allstr.update(d)
    for u, d in units.items():
        names.setdefault(u.lower(), set()).add(u)
        v = allstr.get('Unit/Name/' + u)
        if v and len(v.strip()) >= 3:
            names.setdefault(v.strip().lower(), set()).add(u)
    found = {}
    for line in notes.splitlines():
        m = re.match(r'[ \t]*(?:[-*][ \t]+)?SIZE_RESTORED:[ \t]*(\w+)(?:[ \t]*::[ \t]*(\w+))?', line)
        if m:
            found[m.group(1)] = m.group(2)
            continue
        for part in re.split(r'(?<=[.!?])\s+|;\s+', line):
            if not RESTORE.search(part):
                continue
            if re.search(r'\b(?:not|never)\s+(?:been\s+)?(?:restor|reset|revert|return)', part, re.I):
                continue
            low = part.lower()
            # Prefer exact catalog ids; fall back to displayed names.
            exact = [u for u in units if re.search(r'(?<!\w)' + re.escape(u) + r'(?!\w)', part)]
            if exact:
                # A sentence may also name the stock reference ("VSF_Hall restored to the stock size of Hatchery").
                custom = [u for u in exact if u not in DATA['footprints'] or units[u]['parent']]
                exact = custom or exact
                for u in exact:
                    found.setdefault(u, None)
                continue
            for name, ids in names.items():
                if re.search(r'(?<!\w)' + re.escape(name) + r'(?:s)?(?!\w)', low):
                    for u in ids:
                        found.setdefault(u, None)
    return found


def size_findings(files, notes):
    units = catalog(files, 'CUnit')
    units = {k: v for k, v in units.items()}
    fps = catalog(files, 'CFootprint')
    out = []
    for u, explicit in sorted(age_mentions(notes, units, files).items()):
        if u not in units:
            stock = DATA['footprints'].get(u)
            if stock is None:
                out.append(('FAIL', 'GEN-SIZE-01 %s is declared restored to stock size but is not found in UnitData or the stock footprint data' % u))
            continue
        chain = []
        cur = u
        while cur in units and cur not in chain and len(chain) < 30:
            chain.append(cur)
            par = units[cur]['parent']
            if par:
                cur = par
            else:
                cur = None
                break
        if not explicit and u in DATA['footprints'] and not units[u]['parent']:
            ref = u
        else:
            ref = explicit or cur
        expected = DATA['footprints'].get(ref) if ref else None
        for idx, field in enumerate(('Footprint', 'PlacementFootprint')):
            value = None
            source = None
            for c in chain:
                vals = [ch.get('value', '') for ch in units[c]['chain'] if ch.tag == field]
                if vals:
                    value, source = vals[-1], c
                    break
            if field == 'PlacementFootprint':
                # An unset placement footprint may use the unit's Footprint.
                if value is None:
                    continue
            if value is None:
                continue
            want = expected[idx] if expected else None
            overridden = value in fps
            if expected is not None:
                bad = value != want or overridden
            else:
                bad = bool(value) and (overridden or value not in {x for pair in DATA['footprints'].values() for x in pair if x})
            if bad:
                out.append(('FAIL', 'GEN-SIZE-01 %s is declared restored to stock size, but %s is %s%s (set on %s; stock %s: %s); restore every size-related field together'
                            % (u, field, value, ' (footprint definition changed locally)' if overridden else '', source,
                               ref or 'unknown', want if want is not None else 'none')))
    return out


def weapon_findings(files, notes):
    weapons = catalog(files, 'CWeapon')
    allowed = {}
    for line in notes.splitlines():
        m = re.match(r'[ \t]*(?:[-*][ \t]+)?FORCE_ATTACK_OK:[ \t]*(\w+)[ \t]*::[ \t]*(\S.*)$', line)
        if m and len(m.group(2).strip()) >= 10:
            allowed[m.group(1)] = m.group(2).strip()
    out = []
    for w in sorted(weapons):
        if w in STOCK_WEAPONS:
            continue
        value = None
        cur = w
        seen = set()
        while cur in weapons and cur not in seen:
            seen.add(cur)
            vals = [ch.get('value', '') for ch in weapons[cur]['chain'] if ch.tag == 'TargetFilters' and not ch.get('index')]
            if vals:
                value = vals[-1]
                break
            cur = weapons[cur]['parent']
        if value is None:
            continue
        required = [x.strip() for x in value.split(';', 1)[0].split(',')]
        if 'Ground' in required and 'Air' in required:
            # Required filters are AND: no unit is both planes, so the weapon
            # targets nothing (playtest: custom bolt never fired). Stock
            # both-planes weapons write plain 'Visible;...' with no plane.
            out.append(('FAIL', 'MIS-CUSTOM-07 custom weapon %s TargetFilters %r requires Ground AND Air; '
                        'required filters are AND, so it can target nothing - for both planes write '
                        "'Visible;Missile,Stasis,Dead,Hidden,Invulnerable' like stock PhotonCannon" % (w, value)))
            continue
        if ';' not in value:
            continue
        excluded = [x.strip() for x in value.split(';', 1)[1].split(',')]
        bad = [x for x in ('Player', 'Ally', 'Self', 'Neutral') if x in excluded]
        if not bad:
            continue
        level = 'WARN'
        msg = 'GEN-FORCE-01 custom weapon %s TargetFilters %r excludes %s; keep friendly targets available for force attacks like stock weapons' % (w, value, ', '.join(bad))
        if w in allowed:
            out.append(('PASS', 'GEN-FORCE-01 %s: documented exception :: %s' % (w, allowed[w])))
        else:
            out.append((level, msg + ' or write FORCE_ATTACK_OK: %s :: <reason>' % w))
    return out


def behavior_findings(files):
    beh = catalog(files, 'CBehavior')
    langs = strings_of(files)
    en = next((v for k, v in langs.items() if k.startswith('enus.sc2data/')), {})
    strings = {}
    if en:
        strings = en
    else:
        for v in langs.values():
            strings.update(v)
    out = []
    for b in sorted(beh):
        if b in STOCK_BEHAVIORS:
            continue
        chain = []
        cur = b
        while cur in beh and cur not in chain and len(chain) < 30:
            chain.append(cur)
            cur = beh[cur]['parent']
        stock = dict(DATA['behavior_display'].get(cur, {})) if cur else {}
        if cur in HIDDEN:
            stock['Hidden'] = '1'

        hidden = stock.get('Hidden') == '1'
        vals = {
            'Name': stock.get('Name') or 'Behavior/Name/' + b,
            'Tooltip': stock.get('Tooltip') or 'Behavior/Tooltip/' + b,
            'InfoIcon': stock.get('InfoIcon', ''),
        }
        inherited_stock = {k: k in stock for k in ('Name', 'Tooltip')}
        for c in reversed(chain):
            for ch in beh[c]['chain']:
                if ch.tag == 'InfoFlags' and ch.get('index') == 'Hidden':
                    hidden = ch.get('value') == '1'
                elif ch.tag in vals:
                    vals[ch.tag] = (ch.get('value') or '').replace('##id##', b)
                    if ch.tag in inherited_stock:
                        inherited_stock[ch.tag] = False
        if hidden:
            continue
        missing = []
        for k, label in (('Name', 'name'), ('Tooltip', 'tooltip')):
            key = vals[k]
            text = strings.get(key, '').strip()
            if text:
                if re.search(r'\bUnknown\s*\(', text):
                    missing.append(label + ' is an Unknown placeholder')
            elif not inherited_stock[k]:
                missing.append('%s string %s' % (label, key or '(empty)'))
        icon = vals['InfoIcon'].strip()
        if not icon or 'btn-missing' in icon.lower():
            missing.append('InfoIcon')
        if missing:
            out.append(('FAIL', 'GEN-BUFF-01 visible behaviour %s lacks %s; add a name, tooltip and icon, or hide an internal behaviour with InfoFlags Hidden'
                        % (b, ', '.join(missing))))
    return out


def result(rows, ok):
    return rows or [('PASS', ok)]


def mod_findings(files, path):
    notes = notes_for(path, files)
    return size_findings(files, notes) + weapon_findings(files, notes) + behavior_findings(files)


from checks import check  # noqa: E402


@check('restored_stock_size', ['GEN-SIZE-01'], 'static')
def restored_stock_size(c):
    """Units and buildings declared restored to stock size keep no custom footprint or placement footprint."""
    return size_findings(c.files, notes_for(c.path, c.files)) or [('PASS', 'no custom footprint on units or buildings declared restored to stock size')]


@check('force_attack_filters', ['GEN-FORCE-01'], 'static')
def force_attack_filters(c):
    """Custom weapons allow force attacks on own and allied targets unless a design note documents an exception."""
    return weapon_findings(c.files, notes_for(c.path, c.files)) or [('PASS', 'no undocumented custom weapon filter excluding friendly targets')]


@check('behavior_display', ['GEN-BUFF-01'], 'static')
def behavior_display(c):
    """Custom behaviours are hidden or have a name, a tooltip and an icon."""
    return behavior_findings(c.files) or [('PASS', 'custom behaviours are hidden or have a name, tooltip and icon')]
