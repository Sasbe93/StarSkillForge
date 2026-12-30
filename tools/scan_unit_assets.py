#!/usr/bin/env python3
"""Rebuild tools/checks/data/stock_unit_assets.json.gz: derived stock portrait model ids, icon file names, sound ids
and the stock unit whose death sound each death sound is. No Blizzard file is copied.

  python3 tools/scan_unit_assets.py /path/to/sc2/ref
The reference folder is required: pass it as the first argument or set the SC2_REF environment variable.

Uses the clean stock layers under <ref>/sdt (see tools/checks/data/README.md), never <ref>/gd_extra."""
import gzip, io, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from scan_command_cards import stock_layers

OUT = os.path.join(HERE, 'checks', 'data', 'stock_unit_assets.json.gz')


def base(p):
    return (p or '').replace('/', '\\').split('\\')[-1].lower()


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('SC2_REF')
    if not ref:
        sys.exit('Pass the SC2 reference folder as the first argument or set SC2_REF.')
    portraits, icons, sounds, death = set(), set(), set(), {}
    actor_fields, sound_files, unit_actor = {}, {}, {}
    layers = []
    for name in ('multiplayer', 'liberty_campaign'):
        for l in stock_layers(ref, name):
            if l not in layers:
                layers.append(l)
    for layer in layers:
        gd = os.path.join(layer, 'base.sc2data', 'GameData')
        if not os.path.isdir(gd):
            continue
        for fn in sorted(os.listdir(gd)):
            if not fn.endswith('.xml'):
                continue
            try:
                root = ET.parse(os.path.join(gd, fn)).getroot()
            except ET.ParseError:
                continue
            for e in root:
                i = e.get('id')
                if not i:
                    continue
                if e.tag == 'CSound':
                    sounds.add(i)
                    fs = sound_files.setdefault(i, {'p': e.get('parent'), 'f': []})
                    if e.get('parent'):
                        fs['p'] = e.get('parent')
                    fs['f'] += [c.get('File') for c in e.findall('AssetArray') if c.get('File')]
                if e.tag == 'CActorUnit':
                    d = actor_fields.setdefault(i, {})
                    if e.get('parent'):
                        d['p'] = e.get('parent')
                    unit_actor[e.get('unitName') or i] = i
                    for c in e:
                        if c.tag in ('UnitIcon', 'PortraitModel', 'Model', 'BuildModel', 'PlacementModel') and c.get('value') is not None:
                            d[c.tag] = c.get('value')
                        if c.tag in ('Wireframe', 'GroupIcon'):
                            im = c.find('Image')
                            if im is not None and im.get('value'):
                                d[c.tag] = im.get('value')
                        if c.tag == 'SoundArray' and c.get('index') in ('Ready', 'What', 'Yes', 'Attack', 'Pissed'):
                            d['s_' + c.get('index')] = '' if c.get('removed') == '1' else (c.get('value') or '')
                        if c.tag == 'DeathArray' and c.get('index') == 'Normal':
                            d['death'] = '' if c.get('removed') == '1' else (c.get('SoundLink') or '')
                if e.tag.startswith('CModel') and 'Portrait' in i:
                    portraits.add(i)
                if e.tag.startswith('CActor'):
                    for c in e:
                        if c.tag == 'PortraitModel' and c.get('value'):
                            portraits.add(c.get('value'))
                        if c.tag in ('UnitIcon', 'HeroIcon') and c.get('value'):
                            icons.add(base(c.get('value')))
                        if c.tag in ('Wireframe', 'GroupIcon'):
                            im = c.find('Image')
                            if im is not None and im.get('value'):
                                icons.add(base(im.get('value')))
                        if c.tag == 'DeathArray' and c.get('index') == 'Normal' and c.get('SoundLink'):
                            death[c.get('SoundLink')] = e.get('unitName') or i
    data = {'note': 'Derived stock portrait models, icon files, sound ids and death sound owners; rebuild with tools/scan_unit_assets.py.',
            'portrait_models': sorted(portraits), 'icons': sorted(icons), 'sounds': sorted(sounds),
            'sound_owner': dict(sorted(death.items())),
            'actors': {k: v for k, v in sorted(actor_fields.items())}, 'unit_actor': dict(sorted(unit_actor.items())),
            'sound_files': {k: v for k, v in sorted(sound_files.items())}}
    raw = json.dumps(data, separators=(',', ':'), sort_keys=True).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(raw)
    open(OUT, 'wb').write(buf.getvalue())
    print('%d portrait models, %d icons, %d sounds, %d death sounds' % (len(portraits), len(icons), len(sounds), len(death)))


if __name__ == '__main__':
    main()
