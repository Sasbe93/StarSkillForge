"""Rebuild tools/checks/data/stock_ability_requirements.json.gz: derived stock ability requirements and command indices. No Blizzard file is copied."""
import copy, gzip, json, os, re, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'checks', 'data', 'stock_ability_requirements.json.gz')


def empty():
    return {'abil': {}, 'req': {}, 'node': {}, 'unit': {}}


def fam(tag):
    if tag.startswith('CAbil'):
        return 'abil'
    if tag == 'CRequirement':
        return 'req'
    if tag.startswith('CRequirement'):
        return 'node'
    if tag == 'CUnit':
        return 'unit'
    return None


def array(d, c, key, value):
    a = d.setdefault(key, {})
    idx = c.get('index')
    if idx is None:
        if c.get('removed') == '1':
            for k, v in list(a.items()):
                if v == value:
                    del a[k]
            return
        n = len(a)
        while str(n) in a:
            n += 1
        idx = str(n)
    if c.get('removed') == '1':
        a.pop(idx, None)
    else:
        a[idx] = value


def apply(cat, e):
    f, i = fam(e.tag), e.get('id')
    if not f or not i:
        return
    items = cat[f]
    if i not in items:
        p = e.get('parent')
        items[i] = copy.deepcopy(items[p]) if p in items else {'tag': e.tag}
        items[i].pop('parent', None)
        items[i]['tag'] = e.tag
        if p:
            items[i]['parent'] = p
    else:
        items[i] = copy.deepcopy(items[i])
        if e.get('parent'):
            items[i]['parent'] = e.get('parent')
    d = items[i]
    if f == 'abil':
        for c in e:
            if c.tag == 'CmdButtonArray':
                k = 'CmdButtonArray[' + (c.get('index') or 'Execute') + ']'
                reqs = d.setdefault('req', {})
                if c.get('removed') == '1':
                    reqs.pop(k, None)
                elif c.get('Requirements') is not None:
                    reqs[k] = c.get('Requirements')
            elif c.tag == 'InfoArray':
                k = 'InfoArray[' + (c.get('index') or '0') + '].Button'
                reqs = d.setdefault('req', {})
                if c.get('removed') == '1':
                    reqs.pop(k, None)
                for b in c.findall('Button'):
                    if b.get('Requirements') is not None:
                        reqs[k] = b.get('Requirements')
            elif c.tag == 'Requirements' and c.get('value') is not None:
                d.setdefault('req', {})['Requirements'] = c.get('value')
            elif c.tag == 'ValidatorArray':
                array(d, c, 'validators', c.get('value') or '')
    elif f == 'req':
        for c in e.findall('NodeArray'):
            k = c.get('index') or 'Use'
            nodes = d.setdefault('nodes', {})
            if c.get('removed') == '1':
                nodes.pop(k, None)
            elif c.get('Link') is not None:
                nodes[k] = c.get('Link')
    elif f == 'node':
        for c in e:
            if c.tag == 'Count':
                d['link'] = c.get('Link') or ''
                d['state'] = c.get('State') or ''
            elif c.tag == 'Link':
                d['link'] = c.get('value') or ''
            elif c.tag == 'OperandArray':
                array(d, c, 'ops', c.get('value') or '')
    elif f == 'unit':
        for c in e:
            if c.tag == 'AbilArray':
                array(d, c, 'abil', c.get('Link') or '')
            elif c.tag == 'BehaviorArray':
                array(d, c, 'beh', c.get('Link') or '')
            elif c.tag == 'TechAliasArray':
                array(d, c, 'alias', c.get('value') or '')
            elif c.tag == 'Attributes' and c.get('index') == 'Structure':
                d['structure'] = c.get('value') == '1'


def layers(ref, name):
    sdt = os.path.join(ref, 'sdt')
    mod = lambda m: os.path.join(sdt, 'mods', m + '.sc2mod')
    if name == 'liberty_campaign':
        return [mod('core'), mod('liberty'), os.path.join(sdt, 'campaigns', 'liberty.sc2campaign')]
    return [mod(m) for m in ('core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti', 'void', 'voidmulti', 'balancemulti')]


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: python3 tools/scan_ability_requirements.py /path/to/sc2/ref')
    ref = sys.argv[1]
    result = {'note': 'Derived stock ability requirements, local caster conditions and command indices only. Rebuild with tools/scan_ability_requirements.py.', 'stacks': {}}
    for name in ('multiplayer', 'liberty_campaign'):
        cat = empty()
        for L in layers(ref, name):
            for fn in ('UnitData.xml', 'AbilData.xml', 'RequirementData.xml', 'RequirementNodeData.xml'):
                p = os.path.join(L, 'base.sc2data', 'GameData', fn)
                if os.path.exists(p):
                    for e in ET.parse(p).getroot():
                        apply(cat, e)
        # Compact: keep only requirements used by abilities.
        for f in ('req', 'abil'):
            for i, d in cat[f].items():
                if 'req' in d:
                    d['req'] = {k: v for k, v in d['req'].items() if v}
        used = set()
        for d in cat['abil'].values():
            for v in (d.get('req') or {}).values():
                used.update(x.strip() for x in v.split(',') if x.strip())
        cat['req'] = {k: v for k, v in cat['req'].items() if k in used}
        todo = [n for d in cat['req'].values() for n in (d.get('nodes') or {}).values()]
        seen = set()
        while todo:
            n = todo.pop()
            if n in seen or n not in cat['node']:
                continue
            seen.add(n)
            todo.extend((cat['node'][n].get('ops') or {}).values())
        cat['node'] = {k: v for k, v in cat['node'].items() if k in seen}
        for i, d in list(cat['abil'].items()):
            cat['abil'][i] = {k: v for k, v in d.items() if v}
        for i, d in list(cat['unit'].items()):
            cat['unit'][i] = {k: v for k, v in d.items() if v}
        result['stacks'][name] = cat
    gp = os.path.join(ref, 'sdt', 'mods', 'core.sc2mod', 'base.sc2data', 'TriggerLibs', 'GameData', 'Abil.galaxy')
    commands = {}
    with open(gp, encoding='utf-8', errors='replace') as fh:
        text = fh.read()
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    for line in text.splitlines():
        m = re.match(r'\s*const int c_abil(\w+?)Cmd(\w+)\s*=\s*(\d+)\s*;', line)
        if m:
            commands.setdefault('CAbil' + m.group(1), {})[m.group(3)] = m.group(2)
    result['commands'] = commands
    raw = json.dumps(result, sort_keys=True, separators=(',', ':')).encode()
    with open(OUT, 'wb') as f:
        with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as z:
            z.write(raw)
    print(OUT, os.path.getsize(OUT), 'command classes', len(commands))


if __name__ == '__main__':
    main()
