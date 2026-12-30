"""Positive and negative fixtures for destroying every actor and attachment on morph (GEN-MORPH-05)."""
import os, sys, types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks'))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_morph_attachments as M

FAILS = []


def ok(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def xml(s):
    return ('<Catalog>' + s + '</Catalog>').encode()


def on(t, s, target=None, index=None):
    return '<On Terms="%s" Send="%s"%s%s/>' % (
        t, s, ' Target="%s"' % target if target else '', ' index="%s"' % index if index is not None else '')


FIN = 'AbilMorph.*.Finish; MorphFrom Base; MorphTo Advanced'
ALL = ['Part', 'Glow', 'Aura', 'SpellEffect', 'Cocoon', 'Nested', 'Ambience']


def fixture(old_finish='Destroy', keep=(), cancel=True, conditional=False, stock_source=False):
    src = 'Hatchery' if stock_source else 'Base'
    dst = 'Lair' if stock_source else 'Advanced'
    fin = 'AbilMorph.*.Finish; MorphFrom %s; MorphTo %s' % (src, dst)
    start = 'AbilMorph.*.Start; MorphFrom ' + src
    ev = [
        on('ActorCreation', 'Create Part'),
        on('ActorCreation', 'Create SoundEmitter Ambience'),
        on('Behavior.Active.On', 'Create Glow'),
        on('AbilEffectInstant.Spell.Start', 'Create SpellEffect'),
        on(start, 'Create Cocoon'),
    ]
    if old_finish:
        ev.append(on(fin + ('; ValidateUnit Condition' if conditional else ''), old_finish))
    target = [on(fin, 'Create')]
    for c in ALL:
        if c not in keep:
            target.append(on(fin, 'Destroy', c))
    if cancel:
        ev.append(on('AbilMorph.*.Cancel; MorphFrom ' + src, 'Destroy', 'Cocoon'))
    actors = ''.join([
        '<CActorUnit id="%s" unitName="%s">%s</CActorUnit>' % (src, src, ''.join(ev)),
        '<CActorUnit id="%s" unitName="%s">%s</CActorUnit>' % (dst, dst, ''.join(target)),
        '<CActorModel id="Part" parent="ModelAddition">' + on('ActorCreation', 'Create Nested') + '</CActorModel>',
        '<CActorModel id="Nested" parent="ModelAddition"/>',
        '<CActorModel id="Glow" parent="ModelAddition"/>',
        '<CActorModel id="Aura" parent="ModelAddition">' + on('Behavior.Active.On', 'Create') + on('Behavior.Active.Off', 'Destroy') + '</CActorModel>',
        '<CActorModel id="SpellEffect" parent="ModelAddition"/>',
        '<CActorModel id="Cocoon" parent="ModelAddition"/>',
        '<CActorSoundEmitter id="Ambience"/>',
    ])
    units = '<CUnit id="%s"><AbilArray Link="%s"/><AbilArray Link="Spell"/><BehaviorArray Link="Active"/></CUnit>' % (
        src, 'UpgradeToLair' if stock_source else 'Upgrade')
    return {
        'Base.SC2Data/GameData/UnitData.xml': xml(units),
        'Base.SC2Data/GameData/AbilData.xml': xml('' if stock_source else '<CAbilMorph id="Upgrade"><InfoArray index="0" Unit="Advanced"/></CAbilMorph>'),
        'Base.SC2Data/GameData/BehaviorData.xml': xml('<CBehaviorBuff id="Active"/>'),
        'Base.SC2Data/GameData/ActorData.xml': xml(actors),
    }


def bad(rows):
    return [m for s, m in rows if s == 'FAIL']


def main():
    r = M.findings(fixture(), use_stock=False)
    ok(not r, 'complete morph cleanup passes')
    r = M.findings(fixture(old_finish='SetOpacity 0'), use_stock=False)
    ok(any('old actor Base' in m and 'not enough' in m for m in bad(r)), 'hiding the old actor with opacity 0 fails')
    r = M.findings(fixture(old_finish=''), use_stock=False)
    ok(any('old actor Base' in m for m in bad(r)), 'missing destruction of the old actor fails')
    r = M.findings(fixture(conditional=True), use_stock=False)
    ok(any('old actor Base' in m for m in bad(r)), 'conditional destruction does not guarantee cleanup')
    r = M.findings(fixture(keep=tuple(ALL)), use_stock=False)
    for c in ALL:
        ok(any('attachment %s of' % c in m and 'morph finish' in m for m in bad(r)),
           'missing morph-finish destruction of %s fails' % c)
    r = M.findings(fixture(cancel=False), use_stock=False)
    ok(any('Cocoon is not destroyed when the morph is cancelled' in m for m in bad(r)),
       'transition actor left behind on cancel fails')

    f = fixture()
    f['Base.SC2Data/GameData/ActorData.xml'] = f['Base.SC2Data/GameData/ActorData.xml'].replace(
        on(FIN, 'Destroy').encode(), on('AbilMorph.*.Start; MorphFrom Base', 'Destroy').encode())
    r = M.findings(f, use_stock=False)
    ok(any('Base is removed or hidden' in m for m in bad(r)), 'actor destroyed at morph start must be restored on cancel')

    f = fixture(keep=('Aura',), stock_source=True)
    r = M.findings(f, use_stock=True)
    ok(any('Hatchery -> Lair' in m and 'attachment Aura' in m for m in bad(r)),
       'overridden stock morph checks behaviour-created self-creating additions')
    r = M.findings(fixture(stock_source=True), use_stock=True)
    ok(not bad(r), 'overridden stock morph with complete cleanup passes')

    card_only = {'Base.SC2Data/GameData/UnitData.xml': xml('<CUnit id="Hatchery"><CardLayouts index="0"/></CUnit>')}
    ok(not M.findings(card_only, use_stock=True), 'changing only a stock unit command card does not recheck its stock morph')
    ok(not M.findings({}, use_stock=True), 'untouched stock morphs are not reported')

    f = fixture(keep=('Aura',))
    f['Base.SC2Data/GameData/UnitData.xml'] = xml('<CUnit id="Base"><BehaviorArray Link="Active"/></CUnit>')
    ok(not M.findings(f, use_stock=False), 'unit without a morph needs no morph cleanup')

    import checks
    checks_mod = sys.modules['checks']
    ok('morph_attachment_cleanup' in checks_mod.REGISTRY, 'morph attachment check is registered')
    c = types.SimpleNamespace(files=fixture(keep=('Glow',)))
    ok(bool(bad(checks_mod.REGISTRY['morph_attachment_cleanup']['fn'](c))), 'registered check reports leftover glow')

    print('selftest_morph_attachments: %d FAIL' % len(FAILS))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
