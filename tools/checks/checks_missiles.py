"""GEN-MISSILE-01: custom projectiles resolve their missile actor, model, launch unit and attack action."""
import functools, gzip, json, os, sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib')) if p not in sys.path]
import scan_missiles as S
import checks_morph_unlocks as M

RULE = 'GEN-MISSILE-01'


@functools.lru_cache(maxsize=1)
def stock():
    with gzip.open(S.OUT, 'rt', encoding='utf-8') as f:
        return json.load(f)['stacks']


def entries(files):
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


class Data:
    def __init__(self, files):
        self.base = stock()[M.stack_name(files)]
        self.d = {f: {} for f in self.base}
        self.local = {}
        es, self.errors = entries(files)
        for f in self.base:
            self.d[f] = dict(self.base[f])
        self.changed = set()
        for p, e in es:
            f, i = S.family(e.tag), e.get('id')
            if f not in self.d or not i:
                continue
            k = (f, i)
            if k not in self.changed:
                old = self.d[f].get(i)
                self.d[f][i] = dict(old) if isinstance(old, dict) else ({'tag': old} if old else {'tag': e.tag})
                self.changed.add(k)
            S.apply(self.d[f][i], e)
            self.local.setdefault(k, p)

    def get(self, f, i):
        d = self.d[f].get(i)
        if d is None:
            return None
        return {'tag': d} if isinstance(d, str) else d

    def chain(self, f, i):
        out, seen = [], set()
        while i and i not in seen:
            seen.add(i)
            d = self.get(f, i)
            if d is None:
                break
            out.append((i, d))
            i = d.get('parent')
        return out

    def raw(self, f, i, field):
        ch = self.chain(f, i)
        for pos, (j, d) in enumerate(ch):
            if field in d:
                return d[field] or '', ch, pos
        return None, ch, None

    def resolve(self, f, i, field, default=None):
        v, ch, pos = self.raw(f, i, field)
        if v is None:
            if default is None:
                return ''
            v = default
        # A concrete ancestor has already resolved the tokens of its templates.
        owner = i
        if v and '##' in v:
            end = len(ch) - 1 if pos is None else pos
            concrete = [j for j, d in ch[:end + 1] if d.get('default') != '1']
            if concrete:
                owner = concrete[-1]
        if '##' in v:
            v = v.replace('##id##', owner)
            if '##unitName##' in v and f == 'CActor':
                un = self.resolve(f, i, 'unitName')
                if un:
                    v = v.replace('##unitName##', un)
        return v.strip()

    def custom(self, f, i):
        return (f, i) in self.local and i not in self.base[f]

    def where(self, f, i):
        return '%s: %s %s' % (self.local.get((f, i), 'GameData'), (self.get(f, i) or {}).get('tag', f), i)


def judge(files):
    D = Data(files)
    rows = list(D.errors)

    def fail(f, i, msg):
        rows.append(('FAIL', '%s %s: %s' % (RULE, D.where(f, i), msg)))

    def has(f, i):
        return bool(i) and i in D.d[f]

    def parent_exists(f, i, kind):
        ch = D.chain(f, i)
        for j, d in ch:
            p = d.get('parent')
            if p and not has(f, p):
                fail(f, i, 'parent %s of %s does not exist as a %s in stock or local data; set parent to an existing %s id from the same catalog'
                     % (p, j, kind, kind))
                return
        if ch:
            last = ch[-1][1].get('parent')
            if last and any(last == j for j, _ in ch):
                fail(f, i, 'parent chain contains a cycle at %s; remove the cyclic parent link' % last)

    def missile_model(i):
        return any(j == 'MissileFX' for j, _ in D.chain('CModel', i))

    launches = sorted(i for f, i in D.local if f == 'CEffect' and D.get(f, i).get('tag') == 'CEffectLaunchMissile'
                      and (D.custom(f, i) or any(k in D.get(f, i) for k in ('AmmoUnit',))))
    missile_actors = sorted(i for f, i in D.local if f == 'CActor' and D.get(f, i).get('tag') == 'CActorMissile')

    # Missile units launched by custom effects also identify stock-like missile units.
    ammo_of = {}
    for i in launches:
        if has('CEffect', i):
            ammo_of[i] = D.resolve('CEffect', i, 'AmmoUnit', '##id##Weapon')

    checked_models = set()
    models = set()
    for f, i in D.local:
        if f == 'CModel' and D.custom(f, i) and missile_model(i):
            models.add(i)

    for i, ammo in sorted(ammo_of.items()):
        parent_exists('CEffect', i, 'CEffect')
        if not ammo:
            fail('CEffect', i, 'AmmoUnit is empty; set <AmmoUnit value="<missile unit>"/> to an existing missile unit')
        elif not has('CUnit', ammo):
            fail('CEffect', i, 'AmmoUnit resolves to %s, which is not an existing unit; set <AmmoUnit value="<missile unit>"/> '
                 '(without an explicit value it defaults to ##id##Weapon = %sWeapon)' % (ammo, i))

    for i in missile_actors:
        parent_exists('CActor', i, 'CActor')
        p = D.get('CActor', i).get('parent')
        if p and has('CActor', p) and D.get('CActor', p).get('tag') not in ('CActorMissile', 'CActor'):
            fail('CActor', i, 'parent %s is a %s, not a missile actor; use a CActorMissile parent such as GenericAttackMissile'
                 % (p, D.get('CActor', p).get('tag')))
        unit = D.resolve('CActor', i, 'unitName')
        if unit and not has('CUnit', unit):
            fail('CActor', i, 'unitName %s is not an existing unit; bind the missile actor to the unit named by AmmoUnit' % unit)
        model = D.resolve('CActor', i, 'Model')
        if model:
            if not has('CModel', model):
                fail('CActor', i, 'Model resolves to %s, which is not an existing CModel; set Model or unitName so it names an existing model' % model)
            else:
                models.add(model)
        elif D.custom('CActor', i):
            fail('CActor', i, 'has no Model; set Model to the projectile CModel')

    for i in sorted(models):
        checked_models.add(i)
        if ('CModel', i) in D.local:
            parent_exists('CModel', i, 'CModel')
            if D.custom('CModel', i):
                asset = D.resolve('CModel', i, 'Model')
                parent = D.get('CModel', i).get('parent')
                # A parent is valid only if the inherited asset or an explicit asset exists.
                # Ids known only from the names catalog have no stored asset details.
                unknown = any(isinstance(D.base['CModel'].get(j), str) for j, _ in D.chain('CModel', i))
                if not asset and not unknown and (not parent or has('CModel', parent)):
                    fail('CModel', i, 'neither this model nor its parents define a model asset; set <Model value="..."/> or use a projectile parent such as NeedleSpinesWeapon')

    actions = 0
    for f, i in sorted(D.local):
        if f != 'CActor' or D.get(f, i).get('tag') != 'CActorAction':
            continue
        launch = D.resolve('CActor', i, 'effectLaunch')
        is_launch = has('CEffect', launch) and D.get('CEffect', launch).get('tag') == 'CEffectLaunchMissile'
        missile = D.resolve('CActor', i, 'Missile')
        if not is_launch:
            continue
        actions += 1
        if not missile:
            fail('CActor', i, 'launches %s but Missile is empty; set <Missile value="<CActorMissile id>"/>' % launch)
        elif not has('CActor', missile) or D.get('CActor', missile).get('tag') not in ('CActorMissile', 'CActor'):
            fail('CActor', i, 'Missile resolves to %s, which is not an existing CActorMissile; set <Missile value="<CActorMissile id>"/> '
                 '(the inherited stock default is ##id##Missile)' % missile)
        else:
            ammo = D.resolve('CEffect', launch, 'AmmoUnit', '##id##Weapon')
            unit = D.resolve('CActor', missile, 'unitName')
            if unit and ammo and has('CUnit', ammo) and unit != ammo:
                fail('CActor', i, 'Missile %s is bound to unit %s, but launch effect %s launches %s; point Missile at the CActorMissile of that unit'
                     % (missile, unit, launch, ammo))

    if not any(s == 'FAIL' for s, _ in rows):
        rows.append(('PASS', '%s %d launch effects, %d missile actors, %d projectile models and %d attack actions checked'
                     % (RULE, len(launches), len(missile_actors), len(checked_models), actions)))
    return list(dict.fromkeys(rows))


def check_files(files):
    try:
        return judge(files)
    except Exception as ex:
        return [('FAIL', '%s missile data could not be checked: %s: %s; fix the projectile data and rerun' % (RULE, type(ex).__name__, ex))]


def check_map(c):
    return check_files(c.files)


if __name__ == '__main__':
    import checks_upgrade_icons as U
    if len(sys.argv) != 2:
        print('usage: python3 tools/checks/checks_missiles.py <map | mod | folder>')
        sys.exit(2)
    result = check_files(U.load_path(sys.argv[1]))
    for status, message in result:
        print('%-4s %s' % (status, message))
    sys.exit(1 if any(s == 'FAIL' for s, _ in result) else 0)
