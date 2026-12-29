"""Rebuild tools/checks/data/stock_morph_unlocks.json.gz: derived stock building, morph, production, research and
requirement links. No Blizzard file is copied.

  python3 tools/scan_morph_unlocks.py /path/to/sc2/ref
"""
import gzip, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks'))
import checks_morph_unlocks as C

OUT = os.path.join(HERE, 'checks', 'data', 'stock_morph_unlocks.json.gz')


def layers(ref, name):
    sdt = os.path.join(ref, 'sdt')
    mod = lambda m: os.path.join(sdt, 'mods', m + '.sc2mod')
    if name == 'liberty_campaign':
        return [mod('core'), mod('liberty'), os.path.join(sdt, 'campaigns', 'liberty.sc2campaign')]
    return [mod(m) for m in ('core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti', 'balancemulti')]


def compact(cat):
    """Drop data that cannot affect building morphs, without changing the result of the check."""
    out = C.empty()
    # Keep every unit: a custom unit can inherit from any stock unit.
    for u, d in cat['unit'].items():
        abilities = d.get('abil') or {}
        kept = {k: (a if a and (cat['abil'].get(a) or {}).get('tag') in
                    C.MORPHS + ('CAbilTrain', 'CAbilWarpTrain', 'CAbilBuild', 'CAbilResearch') else '')
                for k, a in abilities.items()}
        # Preserve full index length so appended arrays still get the right index.
        row = {'tag': 'CUnit'}
        if d.get('structure'):
            row['structure'] = True
        if d.get('aliases'):
            row['aliases'] = d['aliases']
        if any(kept.values()):
            row['abil'] = kept
        out['unit'][u] = row

    wanted_req = set()
    for aid, a in cat['abil'].items():
        info = {k: v for k, v in (a.get('info') or {}).items()}
        useful = any(v.get('target') or v.get('req') or v.get('req2') for v in info.values())
        if useful or a.get('cmd') or a['tag'] in C.MORPHS:
            row = {'tag': a['tag']}
            if info:
                row['info'] = info
            if a.get('cmd'):
                row['cmd'] = a['cmd']
            out['abil'][aid] = row
        else:
            # Keep the id so that a local inheritance from this ability still knows it exists.
            out['abil'][aid] = {'tag': a['tag']}

    out['req'] = cat['req']
    out['node'] = cat['node']
    return out


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    result = dict(note='Derived stock data for morph_keeps_unlocks. Rebuild with tools/scan_morph_unlocks.py.', stacks={})
    for name in ('multiplayer', 'liberty_campaign'):
        cat = C.empty()
        for layer in layers(ref, name):
            d = os.path.join(layer, 'base.sc2data', 'GameData')
            if not os.path.isdir(d):
                raise SystemExit('missing stock layer: ' + d)
            for f in ('UnitData.xml', 'AbilData.xml', 'RequirementData.xml', 'RequirementNodeData.xml'):
                p = os.path.join(d, f)
                if os.path.exists(p):
                    for e in ET.parse(p).getroot():
                        C.apply(cat, e)
        result['stacks'][name] = compact(cat)
    raw = json.dumps(result, sort_keys=True, separators=(',', ':')).encode()
    with open(OUT, 'wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as z:
            z.write(raw)
    print(OUT, len(raw), os.path.getsize(OUT))


if __name__ == '__main__':
    main()
