#!/usr/bin/env python3
"""Rebuild tools/checks/data/stock_command_cards.json.gz: derived stock command-card positions for both dependency stacks.
No Blizzard file is copied.

  python3 tools/scan_command_cards.py [/path/to/sc2/ref]

Stock layers come from the clean extracts under <ref>/sdt (mods core, liberty, libertymulti, swarm, swarmmulti, void,
voidmulti, and balancemulti on top for multiplayer; core, liberty and campaigns/liberty.sc2campaign for the Liberty
campaign). <ref>/gd_extra is not used: its copies differ from the clean extracts and its voidmulti UnitData.xml adds
card entries that no clean layer has (see tools/checks/data/README.md).

Card merge for the stock table: an indexed LayoutButtons edits that slot. An unindexed LayoutButtons appends, unless the
card already holds a button with the same Face, Type, AbilCmd and Behavior; later stock layers repeat such additions
(sometimes with a new position or requirement), so the later entry replaces the earlier button in its slot instead of
adding a duplicate. Map data is merged with merge_cards, which keeps plain append semantics.
"""
import copy, gzip, io, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'checks'), os.path.join(HERE, 'lib')]

OUT = os.path.join(HERE, 'checks', 'data', 'stock_command_cards.json.gz')
FIELDS = ('Face', 'Type', 'AbilCmd', 'Row', 'Column', 'Requirements', 'SubmenuCardId', 'Behavior')


def index(value):
    if not str(value).isdigit() or int(value) > 255:
        raise ValueError('invalid command-card array index %r' % value)
    return int(value)


def merge_cards(cards, elem):
    """Unindexed array entries append; indexed entries edit the slot and keep unspecified attributes."""
    for c in elem.findall('CardLayouts'):
        ci = c.get('index')
        if ci is None:
            cards.append([])
            idx = len(cards) - 1
        else:
            idx = index(ci)
            while len(cards) <= idx:
                cards.append([])
        if c.get('removed') == '1':
            cards[idx] = []
            continue
        card = cards[idx]
        for b in c.findall('LayoutButtons'):
            bi = b.get('index')
            if bi is None:
                card.append({k: b.get(k) for k in FIELDS if b.get(k) is not None})
                continue
            j = index(bi)
            while len(card) <= j:
                card.append(None)
            if b.get('removed') == '1':
                card[j] = None
            else:
                cur = dict(card[j] or {})
                for k in FIELDS:
                    if b.get(k) is not None:
                        cur[k] = b.get(k)
                card[j] = cur
    return cards


def _identity(b):
    return tuple(b.get(k) or '' for k in ('Face', 'Type', 'AbilCmd', 'Behavior'))


def merge_stock_cards(cards, elem):
    """merge_cards, but an unindexed button that repeats an existing button replaces it in its slot."""
    for c in elem.findall('CardLayouts'):
        ci = c.get('index')
        if ci is None:
            cards.append([])
            idx = len(cards) - 1
        else:
            idx = index(ci)
            while len(cards) <= idx:
                cards.append([])
        if c.get('removed') == '1':
            cards[idx] = []
            continue
        card = cards[idx]
        for b in c.findall('LayoutButtons'):
            bi = b.get('index')
            if bi is None:
                nb = {k: b.get(k) for k in FIELDS if b.get(k) is not None}
                same = [j for j, x in enumerate(card) if x and _identity(x) == _identity(nb)]
                if same and nb.get('Face'):
                    card[same[0]] = nb
                else:
                    card.append(nb)
                continue
            j = index(bi)
            while len(card) <= j:
                card.append(None)
            if b.get('removed') == '1':
                card[j] = None
            else:
                cur = dict(card[j] or {})
                for k in FIELDS:
                    if b.get(k) is not None:
                        cur[k] = b.get(k)
                card[j] = cur
    return cards


def dedupe_stock_cards(cards):
    """Drop an earlier slot that holds the same button as a later slot at the same position.

    A later layer can write a button into a new index while the same button, appended earlier, stays in its old slot
    (Oracle OracleWeaponOn, Raven Detector). The later slot is the effective one."""
    for ci, card in enumerate(cards):
        for j, b in enumerate(card):
            if not b or not b.get('Face') or b.get('Face') in ('Cancel', 'CancelBuilding'):
                continue
            for k in range(j + 1, len(card)):
                o = card[k]
                if o and _identity(o) == _identity(b) and (o.get('Row', '0'), o.get('Column', '0')) == (b.get('Row', '0'), b.get('Column', '0')):
                    card[j] = None
                    break
    return cards


def merge_abilities(abils, elem):
    for a in elem.findall('AbilArray'):
        idx = a.get('index')
        if idx is None:
            if a.get('removed') == '1':
                link = a.get('Link')
                abils[:] = ['' if x == link else x for x in abils]
            else:
                abils.append(a.get('Link') or '')
            continue
        j = index(idx)
        while len(abils) <= j:
            abils.append('')
        if a.get('removed') == '1':
            abils[j] = ''
        elif a.get('Link') is not None:
            abils[j] = a.get('Link')
    return abils


def scan(layers):
    units = {}
    extra = set()
    for layer in layers:
        path = None
        for folder in ('base.sc2data', 'Base.SC2Data'):
            candidate = os.path.join(layer, folder, 'GameData', 'UnitData.xml')
            if os.path.isfile(candidate):
                path = candidate
                break
        if not path:
            continue
        for e in ET.parse(path).getroot():
            if e.tag != 'CUnit' or not e.get('id'):
                continue
            i = e.get('id')
            if i not in units:
                p = e.get('parent')
                units[i] = copy.deepcopy(units.get(p, {'cards': [], 'abils': []})) if p else {'cards': [], 'abils': []}
            merge_stock_cards(units[i]['cards'], e)
            dedupe_stock_cards(units[i]['cards'])
            merge_abilities(units[i]['abils'], e)
        # Abilities granted by behaviours are not listed on the unit itself.
        gd = os.path.dirname(path)
        for fn in sorted(os.listdir(gd)):
            if not fn.endswith('.xml') or fn == 'UnitData.xml':
                continue
            try:
                root = ET.parse(os.path.join(gd, fn)).getroot()
            except ET.ParseError:
                continue
            for e in root:
                if not e.tag.startswith('CBehavior'):
                    continue
                for x in e.iter():
                    if x.tag in ('AbilArray', 'AbilLink', 'Abil'):
                        v = x.get('Link') or x.get('value') or x.get('Abil')
                        if v:
                            extra.add(v)
    return {'units': {i: d for i, d in units.items() if d['cards'] or d['abils']}, 'granted': sorted(extra)}


def stock_layers(ref, name):
    """Clean stock layers (ref/sdt) in dependency order; never ref/gd_extra."""
    sdt = os.path.join(ref, 'sdt')
    mod = lambda m: os.path.join(sdt, 'mods', m + '.sc2mod')
    if name == 'liberty_campaign':
        return [mod('core'), mod('liberty'), os.path.join(sdt, 'campaigns', 'liberty.sc2campaign')]
    return [mod(m) for m in ('core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti', 'balancemulti')]


STOCK_STACKS = ('multiplayer', 'liberty_campaign')


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    stacks = {name: scan(stock_layers(ref, name)) for name in STOCK_STACKS}
    raw = json.dumps({'note': 'Derived stock command-card positions and unit abilities; rebuild with tools/scan_command_cards.py.',
                      'stacks': stacks}, separators=(',', ':'), sort_keys=True).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(raw)
    with open(OUT, 'wb') as f:
        f.write(buf.getvalue())
    print(', '.join('%s: %d units' % (k, len(v['units'])) for k, v in stacks.items()))


INFO_OUT = os.path.join(HERE, 'checks', 'data', 'stock_unit_info.json.gz')

EFFECT_FIELDS = {
    'Effect', 'EffectArray', 'PeriodicEffect', 'PeriodicEffectArray', 'InitialEffect', 'FinalEffect',
    'ExpireEffect', 'ImpactEffect', 'SpawnEffect', 'LaunchEffect', 'FinishEffect', 'CaseDefault',
    'AreaArray', 'CaseArray', 'Behavior', 'BehaviorLink', 'BehaviorArray', 'DamageResponse', 'DeathResponse',
    'Handled', 'DisplayEffect',
}


def links(tag, c):
    """Typed effect or behaviour links of one catalog child."""
    out = []
    if c.tag not in EFFECT_FIELDS:
        return out
    for k in ('value', 'Effect', 'Link', 'Handled', 'Behavior'):
        v = c.get(k)
        if not v:
            continue
        if k == 'Behavior' or c.tag in ('Behavior', 'BehaviorLink', 'BehaviorArray'):
            kind = 'behavior'
        else:
            kind = 'effect'
        out.append([kind, v])
    return out


def apply_info(d, e):
    for c in e:
        if c.tag in ('Duration', 'InfoIcon', 'Name', 'Amount', 'Period', 'EditorCategories', 'Tip', 'Icon'):
            d[c.tag] = '' if c.get('removed') == '1' else (c.get('value') or '')
        elif c.tag == 'InfoFlags' and c.get('index') == 'Hidden':
            d['Hidden'] = c.get('removed') != '1' and c.get('value') == '1'
        elif c.tag == 'BehaviorFlags' and c.get('index') == 'Permanent':
            d['Permanent'] = c.get('removed') != '1' and c.get('value') == '1'
        else:
            found = links(c.tag, c)
            if not found:
                # A removed indexed link still needs to clear its previous slot.
                if c.tag in EFFECT_FIELDS and c.get('index') is not None and c.get('removed') == '1':
                    d.setdefault('links', {}).pop(c.tag + '[' + c.get('index') + ']', None)
                continue
            ls = d.setdefault('links', {})
            if c.get('index') is not None:
                key = c.tag + '[' + c.get('index') + ']'
            elif c.tag.endswith('Array'):
                if c.get('removed') == '1':
                    for key in list(ls):
                        if key.startswith(c.tag + '[') and ls[key] == found:
                            del ls[key]
                    continue
                n = 0
                while c.tag + '[%d]' % n in ls:
                    n += 1
                key = c.tag + '[%d]' % n
            else:
                key = c.tag
            if c.get('removed') == '1':
                ls.pop(key, None)
            else:
                ls[key] = found
    return d


def family_info(tag):
    if tag.startswith('CBehavior'):
        return 'behavior'
    if tag.startswith('CEffect'):
        return 'effect'
    if tag.startswith('CWeapon'):
        return 'weapon'
    return None


def add_info(store, e, own=None):
    f = family_info(e.tag)
    i = e.get('id')
    if not f or not i:
        return
    items = store[f]
    key = i.lower()
    if key not in items:
        p = (e.get('parent') or '').lower()
        items[key] = copy.deepcopy(items.get(p, {})) if p else {}
        items[key]['tag'] = e.tag
        items[key]['id'] = i
    elif own is not None and (f, key) not in own:
        items[key] = copy.deepcopy(items[key])
    if own is not None:
        own.add((f, key))
    apply_info(items[key], e)


def merge_behaviors(bs, elem):
    for a in elem.findall('BehaviorArray'):
        idx = a.get('index')
        if idx is None:
            if a.get('removed') == '1':
                link = a.get('Link')
                bs[:] = ['' if x == link else x for x in bs]
            else:
                bs.append(a.get('Link') or '')
        else:
            j = index(idx)
            while len(bs) <= j:
                bs.append('')
            if a.get('removed') == '1':
                bs[j] = ''
            elif a.get('Link') is not None:
                bs[j] = a.get('Link')
    return bs


def scan_info(layers):
    units = {}
    store = {'behavior': {}, 'effect': {}, 'weapon': {}}
    for layer in layers:
        path = None
        for folder in ('base.sc2data', 'Base.SC2Data'):
            candidate = os.path.join(layer, folder, 'GameData')
            if os.path.isdir(candidate):
                path = candidate
                break
        if not path:
            continue
        for fn in ('UnitData.xml', 'BehaviorData.xml', 'EffectData.xml', 'WeaponData.xml'):
            p = os.path.join(path, fn)
            if not os.path.isfile(p):
                continue
            for e in ET.parse(p).getroot():
                if e.tag == 'CUnit' and e.get('id'):
                    i = e.get('id')
                    if i not in units:
                        parent = e.get('parent')
                        units[i] = list(units.get(parent, [])) if parent else []
                    merge_behaviors(units[i], e)
                else:
                    add_info(store, e)
    # Keep only stock nodes that can lead to damage or provide behaviour display data.
    store.pop('weapon')
    memo = {}

    def damages(kind, name, seen):
        key = (kind, name.lower())
        if key in memo:
            return memo[key]
        if key in seen:
            return False
        d = store.get(kind, {}).get(key[1])
        if not d:
            return False
        seen = seen | {key}
        result = d.get('tag') == 'CEffectDamage'
        for ls in d.get('links', {}).values():
            for k, v in ls:
                if damages(k, v, seen):
                    result = True
        memo[key] = result
        return result

    compact = {'units': {i: b for i, b in units.items()}, 'behavior': {}, 'effect': {}}
    for f in ('behavior', 'effect'):
        for key, d in store[f].items():
            dm = damages(f, d.get('id', key), frozenset())
            if f == 'effect' and not dm:
                continue
            if f == 'behavior' and not dm and not any(d.get(k) for k in ('Duration', 'InfoIcon', 'Hidden', 'Permanent')):
                continue
            x = dict(d)
            if 'links' in x:
                x['links'] = {k: [[a, b] for a, b in ls if damages(a, b, frozenset())] for k, ls in x['links'].items()}
                x['links'] = {k: v for k, v in x['links'].items() if v}
                if not x['links']:
                    del x['links']
            compact[f][key] = x
    return compact


_base_main = main


def main():
    _base_main()
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    stacks = {name: scan_info(stock_layers(ref, name)) for name in STOCK_STACKS}
    raw = json.dumps({'note': 'Derived stock unit behaviours, behaviour display fields and damage links; rebuild with tools/scan_command_cards.py.',
                      'stacks': stacks}, separators=(',', ':'), sort_keys=True).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(raw)
    with open(INFO_OUT, 'wb') as f:
        f.write(buf.getvalue())
    print(', '.join('%s info: %d units' % (k, len(v['units'])) for k, v in stacks.items()))


if __name__ == '__main__':
    main()
