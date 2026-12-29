"""Rebuild tools/checks/data/stock_morph_actors.json.gz: derived names of stock unit-actor creation events and morph
and build ability flags and targets. No Blizzard file is copied.

  python3 tools/scan_morph_actors.py /path/to/sc2/ref
"""
import gzip, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scan_unit_actors as S

OUT = os.path.join(HERE, 'checks', 'data', 'stock_morph_actors.json.gz')
ABILITY_TAGS = ('CAbilMorph', 'CAbilMorphPlacement', 'CAbilBuild')


def abilities(layers):
    out = {}
    for layer in layers:
        path = os.path.join(layer, 'base.sc2data', 'GameData', 'AbilData.xml')
        if not os.path.exists(path):
            continue
        for e in ET.parse(path).getroot():
            aid = e.get('id')
            if e.tag not in ABILITY_TAGS or not aid:
                continue
            if aid not in out:
                parent = e.get('parent')
                base = out.get(parent, {}) if parent else {}
                out[aid] = dict(tag=e.tag, parent=parent, birth=base.get('birth', False), produce=base.get('produce', False),
                                key=base.get('key'), info=[list(x) for x in base.get('info', [])])
            d = out[aid]
            for c in e:
                if c.tag == 'Flags' and c.get('index') in ('Birth', 'Produce'):
                    d[c.get('index').lower()] = c.get('value') == '1'
                elif c.tag == 'ActorKey':
                    d['key'] = c.get('value')
                elif c.tag in ('InfoArray', 'InfoArrayUnmorph'):
                    merge_info(d['info'], c)
    return out


def merge_info(info, c):
    """Merge an ability InfoArray entry; entries are [kind, index, unit or '']."""
    kind = c.tag
    idx = c.get('index')
    if idx is None and kind == 'InfoArray':
        pos = None
    else:
        pos = next((n for n, x in enumerate(info) if x[0] == kind and x[1] == idx), None)
    unit = c.get('Unit')
    if c.get('removed') == '1':
        if pos is not None:
            info[pos][2] = ''
        return
    if pos is not None:
        if unit is not None:
            info[pos][2] = unit
    else:
        info.append([kind, idx if idx is not None else str(sum(1 for x in info if x[0] == kind)) if kind == 'InfoArray' else '0', unit or ''])


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    result = dict(note='Derived stock data for morph_actor_creation: unit-actor creation events and morph and build ability targets. Rebuild with tools/scan_morph_actors.py.', stacks={})
    facts = {}
    for name in ('multiplayer', 'liberty_campaign'):
        layers = S.STACK_LAYERS[name](ref)
        actors = {}
        pools = []
        lookup = {}
        for aid, d in sorted(S._merge_actors(layers).items()):
            ev = {}
            for n, e in enumerate(d['on']):
                if not e:
                    continue
                send = (e.get('Send') or '').strip()
                terms = e.get('Terms') or ''
                if not terms or e.get('Target'):
                    continue
                if send == 'Create' or (send == 'Destroy' and terms.startswith('AbilMorph')):
                    ev[str(n)] = [terms, send]
            key = json.dumps(ev, sort_keys=True, separators=(',', ':'))
            if key not in lookup:
                lookup[key] = len(pools)
                pools.append(ev)
            actors[aid] = [d.get('unitName') or '', 1 if d['default'] else 0, lookup[key], len(d['on'])]
        ab = abilities(layers)
        slim = {}
        for aid, d in sorted(ab.items()):
            row = dict(tag=d['tag'])
            if d['birth']:
                row['birth'] = 1
            if d.get('produce'):
                row['produce'] = 1
            if d.get('key'):
                row['key'] = d['key']
            info = [x for x in d['info'] if x[2]]
            if info:
                row['info'] = info
            slim[aid] = row
        result['stacks'][name] = dict(actors=actors, events=pools, abilities=slim)
    raw = json.dumps(result, sort_keys=True, separators=(',', ':')).encode()
    with open(OUT, 'wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as z:
            z.write(raw)
    print(OUT, len(raw), os.path.getsize(OUT))


if __name__ == '__main__':
    main()
