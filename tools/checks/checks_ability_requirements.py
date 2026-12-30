"""GEN-CLONE-01: cloned abilities are reviewed for inherited requirements tied to the original caster."""
import functools, gzip, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
import scan_ability_requirements as S
import checks_morph_unlocks as M

RULE = 'GEN-CLONE-01'


@functools.lru_cache(maxsize=1)
def data():
    with gzip.open(S.OUT, 'rt', encoding='utf-8') as f:
        return json.load(f)


def game_entries(files):
    out, errors = [], []
    for n in sorted(files):
        p = n.replace(chr(92), '/')
        if not (p.lower().startswith('base.sc2data/gamedata/') and p.lower().endswith('.xml')):
            continue
        try:
            out.extend((p, e) for e in ET.fromstring(files[n]))
        except ET.ParseError as ex:
            errors.append(('FAIL', '%s %s does not parse: %s; fix the GameData XML' % (RULE, p, ex)))
    return out, errors


def load(files):
    base = data()['stacks'][M.stack_name(files)]
    cat = {f: dict(base[f]) for f in base}
    es, errors = game_entries(files)
    where = {}
    for p, e in es:
        f = S.fam(e.tag)
        i = e.get('id')
        if f and i:
            S.apply(cat, e)
            where.setdefault((f, i), p)
    return base, cat, where, errors


def reachable(cat, start):
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        if not n or n in seen or n not in cat['node']:
            continue
        seen.add(n)
        todo.extend((cat['node'][n].get('ops') or {}).values())
    return seen


def vals(d, k):
    return [v for v in (d.get(k) or {}).values() if v]


def judge(files, notes=''):
    from checks_display_morph import exceptions
    base, cat, where, rows = load(files)
    allowed = exceptions(notes or '', 'INHERITED_REQUIREMENT_OK')
    count = 0
    for (f, aid), path in sorted(where.items()):
        if f != 'abil' or aid in base['abil']:
            continue
        a = cat['abil'][aid]
        ancestor, seen = a.get('parent'), {aid}
        while ancestor and ancestor not in base['abil'] and ancestor not in seen:
            seen.add(ancestor)
            ancestor = (cat['abil'].get(ancestor) or {}).get('parent')
        if not ancestor or ancestor not in base['abil']:
            continue
        count += 1
        original = base['abil'][ancestor].get('req') or {}
        users = sorted(u for (uf, u) in where if uf == 'unit' and aid in vals(cat['unit'][u], 'abil'))
        for slot, reqs in sorted((a.get('req') or {}).items()):
            inherited = [r.strip() for r in (original.get(slot) or '').split(',') if r.strip()]
            for req in [r.strip() for r in (reqs or '').split(',') if r.strip()]:
                if req not in inherited:
                    continue
                conditions = []
                for node in (cat['req'].get(req, {}).get('nodes') or {}).values():
                    for n in sorted(reachable(cat, node)):
                        d = cat['node'][n]
                        state = d.get('state') or ''
                        if d.get('tag') in ('CRequirementCountUnit', 'CRequirementCountBehavior') and state.endswith('AtUnit'):
                            cond = (d['tag'], d.get('link') or '')
                            if cond[1] and cond not in conditions:
                                conditions.append(cond)
                for tag, link in conditions:
                    kind = 'unit form' if tag == 'CRequirementCountUnit' else 'behaviour'
                    affected = []
                    if users:
                        for u in users:
                            ud = cat['unit'][u]
                            own = {u} | set(vals(ud, 'alias')) if tag == 'CRequirementCountUnit' else set(vals(ud, 'beh'))
                            if link not in own:
                                affected.append(u)
                        if not affected:
                            continue
                    key = aid + '/' + req
                    subject = '%s %s: ability %s inherits %s from stock ability %s' % (RULE, path, aid, req, ancestor)
                    if key in allowed:
                        rows.append(('PASS', '%s: intentionally kept :: %s' % (subject, allowed[key])))
                        continue
                    who = (' (used by %s)' % ', '.join(affected)) if affected else ''
                    rows.append(('WARN', '%s in %s%s; this condition refers to the %s %s on the caster itself; clear it with Requirements="" on that entry or replace it with a condition that fits the new unit. If the condition is genuinely intended, document INHERITED_REQUIREMENT_OK: %s :: <reason>'
                                 % (subject, slot, who, kind, link, key)))
    if not any(s in ('FAIL', 'WARN') for s, _ in rows):
        rows.append(('PASS', '%s %d cloned abilities checked for inherited caster conditions' % (RULE, count)))
    return list(dict.fromkeys(rows))


def check_files(files, notes=''):
    try:
        return judge(files, notes)
    except Exception as ex:
        return [('FAIL', '%s ability requirements could not be checked: %s: %s; fix the ability data and rerun' % (RULE, type(ex).__name__, ex))]


def mod_findings(files, path):
    import checks_upgrade_icons as U
    return check_files(files, chr(10).join(U.notes_near(path, files)))


def check_map(c):
    return mod_findings(c.files, c.path)


if __name__ == '__main__':
    import checks_upgrade_icons as U
    if len(sys.argv) != 2:
        print('usage: python3 tools/checks/checks_ability_requirements.py <map | mod | folder>')
        sys.exit(2)
    result = mod_findings(U.load_path(sys.argv[1]), sys.argv[1])
    for status, message in result:
        print('%-4s %s' % (status, message))
    sys.exit(1 if any(s == 'FAIL' for s, _ in result) else 0)
