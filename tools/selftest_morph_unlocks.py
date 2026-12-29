"""Selftest for GEN-MORPH-02: upgraded buildings keep the unlocks of the previous building."""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks  # noqa: F401  (initializes the registry)
import checks_morph_unlocks as C

STRUCTURE = '<Attributes index="Structure" value="1"/>'


def unit(i, body='', parent=''):
    if parent:
        return '<CUnit id="%s" parent="%s">%s</CUnit>' % (i, parent, body)
    return '<CUnit id="%s">%s%s</CUnit>' % (i, STRUCTURE, body)


def morph(i='VSF_Upgrade', target='VSF_Advanced'):
    return '<CAbilMorph id="%s"><InfoArray Unit="%s"/></CAbilMorph>' % (i, target)


ALIAS_A = '<TechAliasArray value="Alias_VSF_Tech"/>'
SOURCE = unit('VSF_Tech', ALIAS_A + '<AbilArray Link="VSF_Upgrade"/><AbilArray Link="VSF_Research"/>')
RESEARCH = '<CAbilResearch id="VSF_Research"><InfoArray index="Research1" Upgrade="VSF_Study"/></CAbilResearch>'
KEEP = '<AbilArray Link="VSF_Research"/>'
TARGET = unit('VSF_Advanced', KEEP)
FIXED = unit('VSF_Advanced', KEEP + ALIAS_A)
NODE = '<CRequirementCountUnit id="VSF_CountTech"><Count Link="Alias_VSF_Tech" State="CompleteOnly"/></CRequirementCountUnit>'
NODE_B = '<CRequirementCountUnit id="VSF_CountAdvanced"><Count Link="VSF_Advanced" State="CompleteOnly"/></CRequirementCountUnit>'


def req(i='VSF_HaveTech', node='VSF_CountTech', mode='Use'):
    return '<CRequirement id="%s"><NodeArray index="%s" Link="%s"/></CRequirement>' % (i, mode, node)


def train(r='VSF_HaveTech'):
    return '<CAbilTrain id="VSF_Train"><InfoArray index="Train1"><Unit value="VSF_Soldier"/><Button Requirements="%s"/></InfoArray></CAbilTrain>' % r


BASE = SOURCE + RESEARCH + morph() + NODE + req() + train()


def fixture(xml):
    return {os.path.join('Base.SC2Data', 'GameData', 'MorphUnlockFixture.xml'): ('<Catalog>' + xml + '</Catalog>').encode()}


def mutations(c, sub, rewrite):
    def broken():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'MorphUnlockFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(next(iter(fixture(BASE + TARGET).values())))
    return {'building morph loses the production unlock of the previous building': ('morph_keeps_unlocks', broken)}


def run_tests(ok):
    def st(xml, notes=''):
        return [s for s, _ in C.unlock_findings(fixture(xml), notes)]

    def check(name, xml, expected, notes=''):
        rows = C.unlock_findings(fixture(xml), notes)
        got = [s for s, _ in rows]
        ok(got == expected, 'GEN-MORPH-02 ' + name + ('' if got == expected else ': ' + repr(rows)))

    check('lost production unlock fails', BASE + TARGET, ['FAIL'])
    check('new form sharing the tech alias passes', BASE + FIXED, [])
    check('target cloned from the old building inherits its alias and research',
          BASE + unit('VSF_Advanced', parent='VSF_Tech'), [])
    check('removing an inherited tech alias fails',
          BASE + unit('VSF_Advanced', '<TechAliasArray index="0" removed="1"/>', parent='VSF_Tech'), ['FAIL'])

    direct = BASE.replace('Link="Alias_VSF_Tech"', 'Link="VSF_Tech"')
    check('direct unit count that misses the new form fails', direct + FIXED, ['FAIL'])
    check('sum counting both forms passes',
          direct + TARGET + NODE_B +
          '<CRequirementSum id="VSF_Sum"><OperandArray value="VSF_CountTech"/><OperandArray value="VSF_CountAdvanced"/></CRequirementSum>' +
          req(node='VSF_Sum'), [])
    check('or counting both forms passes',
          direct + TARGET + NODE_B +
          '<CRequirementOr id="VSF_Or"><OperandArray index="0" value="VSF_CountTech"/><OperandArray index="1" value="VSF_CountAdvanced"/></CRequirementOr>' +
          req(node='VSF_Or'), [])
    check('and with another form does not replace the lost unlock',
          direct + TARGET + NODE_B +
          '<CRequirementAnd id="VSF_And"><OperandArray value="VSF_CountTech"/><OperandArray value="VSF_CountAdvanced"/></CRequirementAnd>' +
          req(node='VSF_And'), ['FAIL'])
    check('alternative counting only buildings in progress warns',
          direct + TARGET + NODE_B.replace('CompleteOnly', 'InProgressOnly') +
          '<CRequirementSum id="VSF_Sum"><OperandArray value="VSF_CountTech"/><OperandArray value="VSF_CountAdvanced"/></CRequirementSum>' +
          req(node='VSF_Sum'), ['WARN'])

    research_gate = BASE.replace(train(), '<CAbilResearch id="VSF_Gated"><InfoArray index="Research1" Upgrade="VSF_Other"><Button Requirements="VSF_HaveTech"/></InfoArray></CAbilResearch>')
    check('lost research requirement warns', research_gate + TARGET, ['WARN'])
    check('lost research on the building itself warns', BASE + unit('VSF_Advanced', ALIAS_A), ['WARN'])
    check('equivalent research through another ability passes',
          BASE + RESEARCH.replace('VSF_Research', 'VSF_ResearchCopy') +
          unit('VSF_Advanced', ALIAS_A + '<AbilArray Link="VSF_ResearchCopy"/>'), [])
    check('lost direct production fails',
          BASE + unit('VSF_Tech', '<AbilArray Link="VSF_Train"/>') + FIXED, ['FAIL'])
    check('allow-unit requirement also needs the new form',
          SOURCE + RESEARCH + morph() + '<CRequirementAllowUnit id="VSF_Allow"><Link value="VSF_Tech"/></CRequirementAllowUnit>' +
          req(node='VSF_Allow') + train() + TARGET, ['FAIL'])
    check('changed negated requirement warns',
          BASE.replace(train(), '') +
          '<CRequirementNot id="VSF_Not"><OperandArray value="VSF_CountTech"/></CRequirementNot>' +
          req('VSF_WithoutTech', 'VSF_Not') + req('VSF_HaveTech', '') + TARGET, ['WARN'])
    check('unreferenced requirement node does not create a finding',
          SOURCE + RESEARCH + morph() + NODE + TARGET, [])

    chain = (BASE + FIXED + morph('VSF_Final', 'VSF_FinalBuilding') +
             unit('VSF_Advanced', '<AbilArray Link="VSF_Final"/>') +
             unit('VSF_FinalBuilding', KEEP))
    check('later form in a chain keeps the original unlocks', chain, ['FAIL', 'FAIL'])
    check('inherited custom morph is checked',
          BASE.replace(morph(), morph('VSF_BaseUpgrade')) +
          '<CAbilMorph id="VSF_Upgrade" parent="VSF_BaseUpgrade"/>' + TARGET, ['FAIL'])
    check('new target added to a stock morph is checked',
          '<CAbilMorph id="UpgradeToLair"><InfoArray index="0" Unit="VSF_Advanced"/></CAbilMorph>' +
          unit('VSF_Advanced'), ['FAIL', 'WARN', 'FAIL'])
    check('stock Hatchery and Lair override without relevant changes passes',
          '<CUnit id="Hatchery"/><CUnit id="Lair"/>', [])
    check('removing the stock Lair tech alias fails',
          '<CUnit id="Lair"><TechAliasArray index="0" removed="1"/></CUnit>', ['FAIL'])
    check('stock morph newly given to a custom building is checked',
          unit('VSF_CustomHall', '<AbilArray Link="UpgradeToLair"/>') +
          NODE.replace('Alias_VSF_Tech', 'VSF_CustomHall') + req() + train(),
          ['FAIL', 'FAIL'])
    stock_case = ('<CUnit id="HydraliskDen"><AbilArray Link="VSF_Upgrade"/></CUnit>' +
                  morph(target='LurkerDenMP'))
    stock_rows = C.unlock_findings(fixture(stock_case))
    ok(any(s == 'FAIL' and 'HaveHydraliskDen' in m for s, m in stock_rows) and bool(stock_rows),
       'GEN-MORPH-02 stock multiplayer target without the old tech alias fails')
    check('morphs between non-building units are outside this rule',
          '<CUnit id="VSF_UnitA"><AbilArray Link="VSF_Upgrade"/></CUnit><CUnit id="VSF_Advanced"/>' +
          morph() + NODE.replace('Alias_VSF_Tech', 'VSF_UnitA') + req() + train(), [])
    check('removed morph requirement is not reported',
          SOURCE + RESEARCH + '<CAbilMorph id="VSF_Upgrade"><InfoArray index="0" Unit="VSF_Advanced"/></CAbilMorph>' +
          '<CAbilMorph id="VSF_Upgrade"><InfoArray index="0" removed="1"/></CAbilMorph>' +
          NODE + req() + train() + TARGET, [])
    check('documented exception is reported as documented', BASE + TARGET,
          ['PASS'], 'MORPH_UNLOCKS_OK: VSF_Tech/VSF_Advanced/VSF_CountTech :: deliberate branch; the old unit is retired here')
    check('exception without a reason does not suppress the finding', BASE + TARGET,
          ['FAIL'], 'MORPH_UNLOCKS_OK: VSF_Tech/VSF_Advanced/VSF_CountTech :: short')
    ok(st('') == [], 'GEN-MORPH-02 empty catalog passes')
    ok('morph_keeps_unlocks' in checks.REGISTRY, 'GEN-MORPH-02 check is registered')


if __name__ == '__main__':
    rows = []
    def ok(c, m):
        rows.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    sys.exit(0 if all(rows) else 1)
