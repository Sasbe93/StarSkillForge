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


ROW = [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (1, 0)]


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

    import inspect, checks as CK, check_mod as CM
    ok('command_card_layout' in CK.REGISTRY, 'GEN-UI-02 is wired into the map checks')
    ok('checks_command_cards' in inspect.getsource(CM.run), 'GEN-UI-02 is called by check_mod.py')


if __name__ == '__main__':
    res = []

    def ok(c, m):
        res.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)

    run_tests(ok)
    print('%d/%d passed' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
