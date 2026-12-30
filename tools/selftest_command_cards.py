#!/usr/bin/env python3
"""Selftest for GEN-UI-02: compact command cards and unique button slots for every player or hero.

  python3 tools/selftest_command_cards.py
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_command_cards as C


def fixture(positions, extra='', requirements=None, script='', declaration=None):
    requirements = requirements or {}
    abilities = ['<CAbilTrain id="VSF_SharedTrain">']
    buttons = []
    for n, (r, c) in enumerate(positions, 1):
        req = requirements.get(n)
        button = '<Button Requirements="%s"/>' % req if req else ''
        abilities.append('<InfoArray index="Train%d"><Unit value="VSF_Unit%d"/>%s</InfoArray>' % (n, n, button))
        buttons.append('<LayoutButtons Face="VSF_Face%d" Type="AbilCmd" AbilCmd="VSF_SharedTrain,Train%d" Row="%d" Column="%d"/>'
                       % (n, n, r, c))
    abilities.append('</CAbilTrain>')
    buttons.append('<LayoutButtons Face="Cancel" Type="CancelSubmenu" Row="2" Column="4"/>')
    xml = (''.join(abilities) + '<CUnit id="VSF_Shared"><AbilArray Link="VSF_SharedTrain"/><CardLayouts index="0">'
           + ''.join(buttons) + '</CardLayouts></CUnit>' + extra)
    files = {'Base.SC2Data\\GameData\\CommandCardFixture.xml': ('<Catalog>' + xml + '</Catalog>').encode()}
    if script:
        files['MapScript.galaxy'] = script.encode()
    if declaration is not None:
        files['StarSkillForge\\command_cards.json'] = json.dumps(declaration).encode()
    return files


ROW = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]


def show(i, node, mode='Show'):
    return '<CRequirement id="%s"><NodeArray index="%s" Link="%s"/></CRequirement>' % (i, mode, node)


def mutations(c, sub, rewrite):
    def broken():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'CommandCardFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(next(iter(fixture([(0, 0), (1, 0)]).values())))
    return {'command card button sits below free slots': ('command_card_layout', broken)}


def run_tests(ok):
    def test(name, rows, expected=None, kind='FAIL'):
        bad = [m for s, m in rows if s == 'FAIL']
        if expected is None:
            good = not any(s in ('FAIL', 'WARN') for s, _ in rows)
        else:
            good = any(s == kind and expected in m for s, m in rows)
        ok(good, 'GEN-UI-02 ' + name + ('' if good else ': ' + repr(rows[:8])))

    test('compact shared card passes', C.check_files(fixture(ROW)))

    shared = [(0, 0), (0, 1), (0, 1)]
    per = {'players': {'1': {'hidden_units': ['VSF_Unit3']}, '2': {'hidden_units': ['VSF_Unit2']}}}
    test('different players may reuse a slot', C.check_files(fixture(shared, declaration=per)))
    test('overlapping buttons for one player fail', C.check_files(fixture(shared)), 'both visible at row 0 column 1')

    gap = fixture(ROW, declaration={'players': {
        '1': {},
        '2': {'cards': {'VSF_Shared': {'hidden': ['VSF_Face5', 'Cancel']}}}}})
    test('hidden button leaves a gap for one player', C.check_files(gap), 'player/hero 2: button VSF_Face6 is visible at row 1')

    script = 'void Init () { TechTreeUnitAllow(2, "VSF_Unit5", false); }\n'
    test('literal script restriction is checked per player', C.check_files(fixture(ROW, script=script)),
         'player/hero 2: button VSF_Face6')
    commented = '// TechTreeUnitAllow(2, "VSF_Unit5", false);\n'
    test('commented script restriction is ignored', C.check_files(fixture(ROW, script=commented)))
    reenabled = script + 'void Later () { TechTreeUnitAllow(2, "VSF_Unit5", true); }\n'
    rows = C.check_files(fixture(ROW, script=reenabled))
    ok(not any('player/hero 2: button VSF_Face6' in m for _, m in rows),
       'GEN-UI-02 a restriction that the script can lift does not permanently hide the button')

    nodes = ('<CRequirementCountUpgrade id="VSF_Red"><Count Link="VSF_RedUpgrade"/></CRequirementCountUpgrade>'
             '<CRequirementNot id="VSF_NotRed"><OperandArray value="VSF_Red"/></CRequirementNot>')
    reqs = nodes + show('VSF_ShowRed', 'VSF_Red') + show('VSF_ShowBlue', 'VSF_NotRed')
    test('opposite Show requirements allow one shared slot',
         C.check_files(fixture(shared, extra=reqs, requirements={2: 'VSF_ShowRed', 3: 'VSF_ShowBlue'})))
    decl = {'players': {'1': {'requirements': {'VSF_ShowRed': False}}}}
    test('requirement false for a player hides its button',
         C.check_files(fixture(ROW, extra=reqs, requirements={5: 'VSF_ShowRed'}, declaration=decl)),
         'player/hero 1: button VSF_Face6')
    use = nodes + show('VSF_UseRed', 'VSF_Red', 'Use')
    test('unmet Use requirement keeps the disabled button visible',
         C.check_files(fixture(ROW, extra=use, requirements={5: 'VSF_UseRed'},
                               declaration={'players': {'1': {'requirements': {'VSF_Red': False}}}})))

    nums = ('<CRequirementCountBehavior id="VSF_Count"><Count Link="VSF_Buff"/></CRequirementCountBehavior>'
            '<CRequirementGT id="VSF_GT"><OperandArray value="VSF_Count"/><OperandArray value="0"/></CRequirementGT>'
            '<CRequirementEq id="VSF_EQ"><OperandArray value="VSF_Count"/><OperandArray value="0"/></CRequirementEq>')
    # Constant nodes are part of the stock requirements or written locally.
    nums += show('VSF_Active', 'VSF_GT') + show('VSF_Inactive', 'VSF_EQ')
    test('complementary numeric Show requirements allow one shared slot',
         C.check_files(fixture(shared, extra=nums, requirements={2: 'VSF_Active', 3: 'VSF_Inactive'})))

    note = ('COMMAND_CARD_VISIBLE: VSF_Shared :: HeroA :: VSF_Face1, VSF_Face2\n'
            'COMMAND_CARD_VISIBLE: VSF_Shared :: HeroB :: VSF_Face1, VSF_Face3\n')
    test('design note visibility per hero', C.check_files(fixture(shared), note))
    note2 = 'COMMAND_CARD_HIDDEN: VSF_Shared :: 2 :: VSF_Face5\n'
    test('design note hidden buttons', C.check_files(fixture(ROW), note2), 'player/hero 2: button VSF_Face6')

    inherited = fixture(ROW, extra='<CUnit id="VSF_Child" parent="VSF_Shared"><CardLayouts index="0">'
                        '<LayoutButtons index="1" removed="1"/></CardLayouts></CUnit>')
    test('removing an inherited button is checked on the child', C.check_files(inherited), 'VSF_Child card 0')
    other = fixture([(0, 0)], extra='<CUnit id="VSF_Child" parent="VSF_Shared"><CardLayouts index="0">'
                    '<LayoutButtons index="0" removed="1"/><LayoutButtons Face="Cancel" Type="AbilCmd" '
                    'AbilCmd="que1,CancelLast" Row="2" Column="4"/></CardLayouts></CUnit>')
    test('cancel buttons may share the cancel slot', C.check_files(other))

    tiers = {'tiers': {'VSF_Face1': 2, 'VSF_Face2': 1}}
    test('declared tech order fails when reversed', C.check_files(fixture([(0, 0), (0, 1)], declaration=tiers)), 'tech tier')
    test('declared tech order passes', C.check_files(fixture([(0, 0), (0, 1)],
         declaration={'tiers': {'VSF_Face1': 1, 'VSF_Face2': 2}})))
    test('gap inside a row warns', C.check_files(fixture([(0, 0), (0, 2)])), 'leaves column 1 empty', 'WARN')
    test('button outside the card fails', C.check_files(fixture([(0, 0), (3, 0)])), 'outside the 3 x 5')
    test('invalid declaration fails', C.check_files(fixture(ROW, declaration={'players': {'1': {'hidden_unit': []}}})), 'invalid')

    bad = fixture([(0, 0), (1, 0)])
    rows = C.check_files(bad, 'COMMAND_CARD_OK: VSF_Shared/0 :: this card deliberately separates the two groups')
    test('documented exception for the same card passes', rows)
    test('exception for another card does not exempt', 
         C.check_files(bad, 'COMMAND_CARD_OK: VSF_Other/0 :: this card deliberately separates the two groups'), 'VSF_Shared card 0')
    test('unchanged stock data passes', C.check_files({}))

    # A stock card changed only through availability must also be checked.
    stock = C.check_files({}, availability={'players': {'2': {'hidden_units': ['Drone']}}})
    test('availability change warns about a gap on an unchanged stock card', stock, 'Larva card 0, player/hero 2', 'WARN')
    edited = {'Base.SC2Data/GameData/UnitData.xml': b'<Catalog><CUnit id="Larva"><CardLayouts index="0"><LayoutButtons index="1" Row="0" Column="4"/></CardLayouts></CUnit></Catalog>'}
    test('edited stock card with a gap for one player fails',
         C.check_files(edited, availability={'players': {'2': {'hidden_units': ['Drone']}}}), 'Larva card 0, player/hero 2')

    pure = C.check_card_layout([{'Face': 'A', 'Row': '0', 'Column': '0'}, {'Face': 'B', 'Row': '1', 'Column': '0'}],
                               {'1': ['A', 'B'], '2': ['A']})
    ok([x[:2] for x in pure] == [('gap', '1')], 'GEN-UI-02 layout function evaluates the supplied player access lists: %r' % (pure,))

    with tempfile.TemporaryDirectory() as d:
        mp = os.path.join(d, 'Test.SC2Map')
        for n, b in fixture(ROW).items():
            p = os.path.join(mp, *n.split('\\'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(b)
        tool = os.path.join(ROOT, 'tools', 'checks', 'checks_command_cards.py')
        good = subprocess.run([sys.executable, tool, mp], capture_output=True, text=True)
        broken = mutations(mp, None, None)
        next(iter(broken.values()))[1]()
        bad_run = subprocess.run([sys.executable, tool, mp], capture_output=True, text=True)
        ok(good.returncode == 0 and bad_run.returncode == 1,
           'GEN-UI-02 command line reads a map folder and fails a bad card: ' + good.stdout + bad_run.stdout + good.stderr + bad_run.stderr)

    info_tests(ok)
    import inspect, checks as CK, check_mod as CM
    ok('command_card_layout' in CK.REGISTRY, 'GEN-UI-02 is wired into the map checks')
    ok('checks_command_cards' in inspect.getsource(CM.run), 'GEN-UI-02 is called by check_mod.py')


def info_fixture(passive_row=1, passive_type='Passive', hidden=True, duration=None, button=True,
                 damage=False, display=None, weapon_hidden=False, helper=False, carrier_extra=''):
    icon = 'Assets/Textures/btn-test-passive.dds'
    carrier = '<CBehaviorBuff id="VSF_Carrier">'
    if not helper:
        carrier += '<InfoIcon value="%s"/>' % icon
    if hidden:
        carrier += '<InfoFlags index="Hidden" value="1"/>'
    if duration is not None:
        carrier += '<Duration value="%s"/>' % duration
    if damage:
        carrier += '<Period value="1"/><PeriodicEffect value="VSF_Search"/>'
    carrier += carrier_extra + '</CBehaviorBuff>'
    xml = carrier
    xml += '<CBehaviorBuff id="VSF_Timed"><Duration value="1"/><InfoIcon value="Assets/Textures/btn-test-timed.dds"/></CBehaviorBuff>'
    if damage:
        xml += ('<CEffectEnumArea id="VSF_Search"><AreaArray Radius="2" Effect="VSF_Damage"/></CEffectEnumArea>'
                '<CEffectDamage id="VSF_Damage"><Amount value="5"/></CEffectDamage>')
    card = '<LayoutButtons Face="Move" Type="AbilCmd" AbilCmd="move,Move" Row="0" Column="0"/>'
    if button:
        card += ('<LayoutButtons Face="VSF_Carrier" Type="%s" Behavior="VSF_Carrier" Row="%d" Column="0"/>'
                 % (passive_type, passive_row))
    weapon = ''
    if display:
        weapon = '<WeaponArray Link="VSF_Display"/>'
        xml += ('<CWeaponLegacy id="VSF_Display"><DisplayEffect value="%s"/><Effect value=""/>%s</CWeaponLegacy>'
                % (display, '<Options index="Hidden" value="1"/>' if weapon_hidden else ''))
    xml += ('<CUnit id="VSF_PassiveUnit"><AbilArray Link="move"/><BehaviorArray Link="VSF_Carrier"/>'
            '<BehaviorArray Link="VSF_Timed"/>%s<CardLayouts index="0">%s</CardLayouts></CUnit>' % (weapon, card))
    return {'Base.SC2Data/GameData/UnitData.xml': ('<Catalog>' + xml + '</Catalog>').encode()}


def info_tests(ok):
    def run(name, files, needle=None, level='FAIL', notes=''):
        rows = C.check_files(files, notes)
        relevant = [(s, m) for s, m in rows if s in ('FAIL', 'WARN')]
        if needle is None:
            good = not relevant
        else:
            good = any(s == level and needle in m for s, m in relevant)
        ok(good, name + ('' if good else ': ' + repr(relevant[:6])))

    run('GEN-UI-03 hidden permanent carrier, passive button in row 1 and timed buff pass', info_fixture())
    run('GEN-UI-03 passive button in row 2 fails', info_fixture(passive_row=2), 'passive button VSF_Carrier is in Row 2')
    run('GEN-UI-03 passive button in row 0 fails', info_fixture(passive_row=0), 'passive button VSF_Carrier is in Row 0')
    run('GEN-UI-03 visible permanent buff icon fails', info_fixture(hidden=False), 'permanent behaviour VSF_Carrier')
    run('GEN-UI-03 zero-duration buff icon fails', info_fixture(hidden=False, duration=0), 'permanent behaviour VSF_Carrier')
    run('GEN-UI-03 timed visible buff icon passes', info_fixture(hidden=False, duration=5, button=False))

    inherited = info_fixture(hidden=False, duration=5, button=False)
    k = next(iter(inherited))
    text = inherited[k].decode()
    text = text.replace('</Catalog>', '<CBehaviorBuff id="VSF_ChildCarrier" parent="VSF_Carrier"><Duration value="0"/></CBehaviorBuff></Catalog>')
    text = text.replace('<BehaviorArray Link="VSF_Carrier"/>', '<BehaviorArray Link="VSF_ChildCarrier"/>')
    run('GEN-UI-03 inherited icon on a permanent child fails', {k: text.encode()}, 'permanent behaviour VSF_ChildCarrier')

    missing = info_fixture(button=False)
    run('GEN-UI-03 hidden passive carrier without a passive button is flagged', missing, 'has no matching passive command-card button', 'WARN')
    run('GEN-UI-03 visible passive without a passive button fails', info_fixture(button=False, hidden=False),
        'has no matching passive command-card button')
    run('GEN-UI-03 active-type button does not replace a passive button', info_fixture(button=True, hidden=False, passive_type='AbilCmd'),
        'shows it as a non-passive button')
    run('GEN-UI-03 hidden internal helper needs no passive button', info_fixture(button=False, helper=True))
    declared = 'PASSIVE_ABILITY: VSF_PassiveUnit :: VSF_Carrier :: VSF_OtherFace\n'
    run('GEN-UI-03 declared passive without its button fails', info_fixture(button=False, helper=True),
        'passive ability VSF_Carrier has no matching', notes=declared)
    run('GEN-UI-03 declared passive with its button passes', info_fixture(helper=True),
        notes='PASSIVE_ABILITY: VSF_PassiveUnit :: VSF_Carrier :: VSF_Carrier\n')

    removed = info_fixture(button=False, hidden=False)
    k = next(iter(removed))
    removed[k] = removed[k].replace(b'<BehaviorArray Link="VSF_Carrier"/>', b'<BehaviorArray Link="VSF_Carrier"/><BehaviorArray index="0" removed="1"/>')
    run('GEN-UI-03 removed permanent behaviour is not checked', removed)

    run('GEN-UI-03 documented exception passes', info_fixture(button=False, hidden=False),
        notes='PASSIVE_OK: VSF_PassiveUnit/VSF_Carrier :: this fixture unit is never selectable by players\n')

    child = info_fixture()
    k = next(iter(child))
    child[k] = child[k].replace(b'</Catalog>',
        b'<CUnit id="VSF_PassiveChild" parent="VSF_PassiveUnit"><CardLayouts index="0"><LayoutButtons index="1" removed="1"/></CardLayouts></CUnit></Catalog>')
    run('GEN-UI-03 child removing an inherited passive button is flagged', child, 'VSF_PassiveChild: passive ability VSF_Carrier', 'WARN')

    stock = {'Base.SC2Data/GameData/UnitData.xml': b'<Catalog><CUnit id="Marine"><CardLayouts index="0"><LayoutButtons Face="Detector" Type="Passive" Row="2" Column="4"/></CardLayouts></CUnit></Catalog>'}
    rows = C.check_files(stock)
    ok(any(s == 'FAIL' and 'GEN-UI-03 Marine' in m for s, m in rows), 'GEN-UI-03 passive button added to a stock unit is checked')

    run('GEN-UI-04 periodic damage without a display weapon fails', info_fixture(damage=True), 'leads to damage effect VSF_Damage')
    run('GEN-UI-04 display-only weapon showing the damage passes', info_fixture(damage=True, display='VSF_Damage'))
    run('GEN-UI-04 hidden weapon does not display the damage', info_fixture(damage=True, display='VSF_Damage', weapon_hidden=True),
        'leads to damage effect VSF_Damage')
    run('GEN-UI-04 weapon displaying another effect fails', info_fixture(damage=True, display='VSF_OtherDamage'),
        'leads to damage effect VSF_Damage')
    run('GEN-UI-04 documented damage display exception passes', info_fixture(damage=True),
        notes='DAMAGE_DISPLAY_OK: VSF_PassiveUnit/VSF_Damage :: this damage is shown by a separate mission interface\n')

    aura = info_fixture(damage=True)
    k = next(iter(aura))
    aura[k] = aura[k].replace(b'<CEffectDamage id="VSF_Damage"><Amount value="5"/></CEffectDamage>',
        b'<CEffectApplyBehavior id="VSF_Damage"><BehaviorLink value="VSF_Applied"/></CEffectApplyBehavior>'
        b'<CBehaviorBuff id="VSF_Applied"><Duration value="2"/><PeriodicEffect value="VSF_AppliedDamage"/></CBehaviorBuff>'
        b'<CEffectDamage id="VSF_AppliedDamage"><Amount value="2"/></CEffectDamage>')
    run('GEN-UI-04 damage through an applied behaviour fails', aura, 'leads to damage effect VSF_AppliedDamage')


if __name__ == '__main__':
    res = []

    def ok(c, m):
        res.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)

    run_tests(ok)
    print('%d/%d passed' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
