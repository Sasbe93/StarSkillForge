"""Selftest for GEN-MISSILE-01: projectile models, missile actors, launch units and attack actions."""
import inspect, os, runpy, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib'), os.path.join(ROOT, 'tools')]

GOOD = {
    'unit': '<CUnit id="VSF_ShotUnit" parent="MISSILE"/>',
    'model': '<CModel id="VSF_ShotModel" parent="NeedleSpinesWeapon"/>',
    'effect': '<CEffectLaunchMissile id="VSF_ShotLaunch"><AmmoUnit value="VSF_ShotUnit"/></CEffectLaunchMissile>',
    'actor': '<CActorMissile id="VSF_ShotActor" parent="GenericAttackMissile" unitName="VSF_ShotUnit"><Model value="VSF_ShotModel"/></CActorMissile>',
    'action': '<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"><Missile value="VSF_ShotActor"/></CActorAction>',
    'melee': '<CActorAction id="VSF_MeleeAction" parent="GenericAttack" effectLaunch="VSF_MeleeDamage"/>'
             '<CEffectDamage id="VSF_MeleeDamage"><Amount value="5"/></CEffectDamage>',
}


def xml(parts=None):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n<!-- <CEffectLaunchMissile id="VSF_CommentOnly"/> -->\n'
            + '\n'.join((GOOD if parts is None else parts).values()) + '\n</Catalog>\n')


def put(comp, content):
    p = os.path.join(comp, 'Base.SC2Data', 'GameData', 'MissileFixture.xml')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(content.encode('utf-8-sig'))


def mutations(c, sub, rewrite):
    bad = dict(GOOD)
    bad['model'] = '<CModel id="VSF_ShotModel" parent="VSF_NoSuchProjectileModel"/>'
    return {'projectile model parent does not exist': ('missile_data', lambda: put(c, xml(bad)))}


def run_tests(ok):
    import checks as K
    import check_mod as CM
    import checks_missiles as C

    def change(**kw):
        d = dict(GOOD)
        for k, v in kw.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = v
        return d

    cases = [
        ('custom projectile passes', GOOD, None),
        ('no projectile data passes', {}, None),
        ('stock projectile clone inherits its unit', {'effect': '<CEffectLaunchMissile id="VSF_Clone" parent="NeedleSpinesLaunchMissile"/>',
                                                     'action': '<CActorAction id="VSF_CloneAction" parent="HydraliskAttack" effectLaunch="VSF_Clone"/>'}, None),
        ('default AmmoUnit that launches another unit than the action fails', change(effect='<CEffectLaunchMissile id="VSF_ShotLaunch"/>',
                                                             unit='<CUnit id="VSF_ShotUnit" parent="MISSILE"/><CUnit id="VSF_ShotLaunchWeapon" parent="MISSILE"/>'),
         'Missile VSF_ShotActor is bound to unit'),
        ('explicit token AmmoUnit passes', change(
            unit=GOOD['unit'] + '<CUnit id="VSF_TokenLaunchWeapon" parent="MISSILE"/>',
            effect=GOOD['effect'] + '<CEffectLaunchMissile id="VSF_TokenLaunch"><AmmoUnit value="##id##Weapon"/></CEffectLaunchMissile>'), None),
        ('default AmmoUnit resolves to existing default unit', change(
            unit=GOOD['unit'] + '<CUnit id="VSF_DefaultLaunchWeapon" parent="MISSILE"/>',
            effect=GOOD['effect'] + '<CEffectLaunchMissile id="VSF_DefaultLaunch"/>'), None),
        ('default AmmoUnit without that unit fails', change(effect='<CEffectLaunchMissile id="VSF_ShotLaunch"/>'),
         'AmmoUnit resolves to VSF_ShotLaunchWeapon'),
        ('empty AmmoUnit fails', change(effect='<CEffectLaunchMissile id="VSF_ShotLaunch"><AmmoUnit value=""/></CEffectLaunchMissile>'),
         'AmmoUnit is empty'),
        ('unknown AmmoUnit fails', change(effect='<CEffectLaunchMissile id="VSF_ShotLaunch"><AmmoUnit value="VSF_NoUnit"/></CEffectLaunchMissile>'),
         'AmmoUnit resolves to VSF_NoUnit'),
        ('model id used as AmmoUnit fails', change(effect='<CEffectLaunchMissile id="VSF_ShotLaunch"><AmmoUnit value="VSF_ShotModel"/></CEffectLaunchMissile>'),
         'AmmoUnit resolves to VSF_ShotModel'),
        ('missile model parent fails', change(model='<CModel id="VSF_ShotModel" parent="VSF_NoSuchProjectileModel"/>'),
         'parent VSF_NoSuchProjectileModel'),
        ('missile actor id used as model parent fails', change(model='<CModel id="VSF_ShotModel" parent="HydraliskAttackMissile"/>'),
         'parent HydraliskAttackMissile'),
        ('local missile model parent passes', change(model=GOOD['model'] + '<CModel id="VSF_ShotModelChild" parent="VSF_ShotModel"/>'), None),
        ('missile actor parent fails', change(actor='<CActorMissile id="VSF_ShotActor" parent="VSF_NoActor" unitName="VSF_ShotUnit"><Model value="VSF_ShotModel"/></CActorMissile>'),
         'parent VSF_NoActor'),
        ('wrong actor class as parent fails', change(actor='<CActorMissile id="VSF_ShotActor" parent="GenericAttack" unitName="VSF_ShotUnit"><Model value="VSF_ShotModel"/></CActorMissile>'),
         'not a missile actor'),
        ('missile actor model fails', change(actor='<CActorMissile id="VSF_ShotActor" parent="GenericAttackMissile" unitName="VSF_ShotUnit"><Model value="VSF_NoModel"/></CActorMissile>'),
         'Model resolves to VSF_NoModel'),
        ('implicit model from unit name passes', change(
            actor='<CActorMissile id="VSF_ShotActor" parent="GenericAttackMissile" unitName="VSF_ShotUnit"/>',
            model='<CModel id="VSF_ShotUnit" parent="NeedleSpinesWeapon"/>'), None),
        ('missing action Missile fails', change(action='<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"/>'),
         'Missile resolves to VSF_ShotActionMissile'),
        ('default action Missile naming an existing actor passes', change(
            actor='<CActorMissile id="VSF_ShotActionMissile" parent="GenericAttackMissile" unitName="VSF_ShotUnit"><Model value="VSF_ShotModel"/></CActorMissile>',
            action='<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"/>'), None),
        ('cleared action Missile fails', change(action='<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"><Missile value=""/></CActorAction>'),
         'but Missile is empty'),
        ('action Missile of another projectile fails', change(action='<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"><Missile value="HydraliskAttackMissile"/></CActorAction>'),
         'Missile HydraliskAttackMissile is bound to unit NeedleSpinesWeapon'),
        ('action Missile naming a non-actor unit fails', change(action='<CActorAction id="VSF_ShotAction" parent="GenericAttack" effectLaunch="VSF_ShotLaunch"><Missile value="VSF_ShotUnit"/></CActorAction>'),
         'Missile resolves to VSF_ShotUnit'),
        ('parent cycle fails', change(model='<CModel id="VSF_ShotModel" parent="VSF_Loop"><Model value="Assets\Effects\Test\Shot.m3"/></CModel><CModel id="VSF_Loop" parent="VSF_ShotModel"/>'),
         'contains a cycle'),
    ]
    expected_counts = {name: 1 for name, _, needle in cases if needle}
    expected_counts['unknown AmmoUnit fails'] = 1

    with tempfile.TemporaryDirectory(prefix='missile_selftest_') as tmp:
        good = os.path.join(tmp, 'Fixture.SC2Map')
        runpy.run_path(os.path.join(ROOT, 'tests', 'fixtures', 'good_mission.py'))['make']().build(good)
        comp = os.path.join(tmp, 'Fixture_components')
        for name, parts, needle in cases:
            put(comp, xml(parts))
            rows = K.REGISTRY['missile_data']['fn'](K.Ctx(comp))
            fails = [m for s, m in rows if s == 'FAIL']
            if needle is None:
                passed = len(fails) == 0 and any(s == 'PASS' for s, _ in rows)
            else:
                passed = len(fails) == expected_counts[name] and needle in fails[0]
            ok(passed, 'GEN-MISSILE-01 ' + name + ('' if passed else ': ' + repr(rows)))
        put(comp, '<Catalog><CModel></Catalog>')
        rows = C.check_map(K.Ctx(comp))
        ok(sum(s == 'FAIL' and 'does not parse' in m for s, m in rows) == 1, 'GEN-MISSILE-01 malformed XML fails')

        # The mod gate calls the same check.
        src = inspect.getsource(CM.run)
        ok('CMS.check_files(files)' in src and 'out += CMS.check_files(files)' in src, 'GEN-MISSILE-01 is called by check_mod.py')

        from sc2forge import reader, mpq
        base = reader.read_folder(comp)
        key = 'Base.SC2Data\\GameData\\MissileFixture.xml'
        runner = os.path.join(ROOT, 'tools', 'checks', 'run_all.py')
        for label, parts, want in (
            ('valid', GOOD, 0),
            ('invalid', change(model='<CModel id="VSF_ShotModel" parent="VSF_NoSuchProjectileModel"/>'), 1),
        ):
            base[key] = xml(parts).encode()
            path = os.path.join(tmp, label + '.SC2Map')
            write = mpq.write
            write(path, base)
            res = subprocess.run([sys.executable, runner, path, '--map-only', '--json', os.path.join(tmp, label + '.json')],
                                 capture_output=True, text=True)
            import json
            with open(os.path.join(tmp, label + '.json'), encoding='utf-8') as f:
                report = json.load(f)
            found = [r for r in report if r['check'] == 'missile_data' and r['status'] == 'FAIL']
            passed = len(found) == want and (want == 0 or (res.returncode == 1 and 'parent VSF_NoSuchProjectileModel' in found[0]['msg']))
            ok(passed, 'GEN-MISSILE-01 run_all.py on a generated %s archive reports %d missile failure(s)' % (label, want)
               + ('' if passed else ': ' + repr(found) + res.stderr[-300:]))


if __name__ == '__main__':
    results = []

    def show(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)

    run_tests(show)
    print('%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
