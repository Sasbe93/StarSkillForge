#!/usr/bin/env python3
"""Rebuild tools/checks/data/stock_command_cards.json.gz: derived stock command-card positions for both dependency stacks.
No Blizzard file is copied.

  python3 tools/scan_command_cards.py [/path/to/sc2/ref]
"""
import copy, gzip, io, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'checks'), os.path.join(HERE, 'lib')]
import scan_unit_actors as S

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
            merge_cards(units[i]['cards'], e)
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


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    stacks = {name: scan(fn(ref)) for name, fn in S.STACK_LAYERS.items()}
    raw = json.dumps({'note': 'Derived stock command-card positions and unit abilities; rebuild with tools/scan_command_cards.py.',
                      'stacks': stacks}, separators=(',', ':'), sort_keys=True).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(raw)
    with open(OUT, 'wb') as f:
        f.write(buf.getvalue())
    print(', '.join('%s: %d units' % (k, len(v['units'])) for k, v in stacks.items()))


if __name__ == '__main__':
    main()
