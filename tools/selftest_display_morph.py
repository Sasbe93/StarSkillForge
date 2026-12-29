"""Selftest for capped supply displays and actor creation after custom morphs and builds."""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_display_morph as C

MORPH = '<CAbilMorph id="VSF_Morph"><Flags index="Produce" value="1"/><InfoArray Unit="LurkerDenMP"/></CAbilMorph>'
SUPPLY = 'void VSF_Show(int p) { UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat, IntToText(PlayerGetPropertyInt(p, c_playerPropSuppliesMade))); }\n'


def files(xml):
    return {'Base.SC2Data\\GameData\\DisplayMorphFixture.xml': ('<Catalog>' + xml + '</Catalog>').encode()}


def actor(events, aid='VSF_Target', unit='VSF_Target', parent='GenericUnitBase'):
    return '<CActorUnit id="%s" parent="%s" unitName="%s">%s</CActorUnit>' % (
        aid, parent, unit, ''.join('<On %s/>' % e for e in events))


def mutations(c, sub, rewrite):
    def morph():
        p = os.path.join(c, 'Base.SC2Data', 'GameData', 'DisplayMorphFixture.xml')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            source = '<CUnit id="VSF_Source"><AbilArray Link="VSF_Morph"/></CUnit>'
            f.write(next(iter(files(MORPH + source).values())))

    def supply():
        p = os.path.join(c, 'MapScript.galaxy')
        with open(p, 'a', encoding='utf-8') as f:
            f.write('\n' + SUPPLY)
    return {
        'custom morph into stock unit has no actor creation event': ('morph_actor_creation', morph),
        'custom UI shows uncapped supplied supply': ('supply_display_cap', supply),
    }


def status(rows):
    return [s for s, _ in rows]


def run_tests(ok):
    source = ('<CUnit id="VSF_Source"><AbilArray Link="VSF_Morph"/><AbilArray Link="VSF_M"/>'
              '<AbilArray Link="VSF_Child"/></CUnit>')

    def mf(xml, notes=''):
        return status(C.morph_findings(files(xml), notes))

    ok(mf(MORPH + source) == ['FAIL'], 'GEN-MORPH-01 custom morph into stock unit without a matching create event fails')
    wired = '<CActorUnit id="LurkerDenMP"><On Terms="AbilMorph.VSF_Morph.Finish; MorphTo LurkerDenMP" Send="Create"/></CActorUnit>'
    ok(mf(MORPH + wired) == [], 'GEN-MORPH-01 actor creation wired to the custom morph passes')
    wrong = wired.replace('AbilMorph.VSF_Morph.', 'AbilMorph.VSF_Other.')
    ok(mf(MORPH + wrong + source) == ['FAIL'], 'GEN-MORPH-01 actor creation for another morph ability fails')
    attachment = wired.replace('Send="Create"', 'Send="Create SoundEmitter"')
    ok(mf(MORPH + attachment + source) == ['FAIL'], 'GEN-MORPH-01 creating only an attached effect does not count as creating the unit actor')
    birth = MORPH.replace('<Flags index="Produce" value="1"/>', '<Flags index="Produce" value="1"/><Flags index="Birth" value="1"/>')
    ok(mf(birth) == [], 'GEN-MORPH-01 morph with Birth flag and stock UnitBirth event passes')
    inherited = birth.replace('id="VSF_Morph"', 'id="VSF_Base"') + '<CAbilMorph id="VSF_Child" parent="VSF_Base"/>'
    ok(mf(inherited) == [], 'GEN-MORPH-01 inherited Birth flag and target are resolved')
    removed = birth + '<CActorUnit id="LurkerDenMP"><On index="1" removed="1"/></CActorUnit>'
    ok(mf(removed + source) == ['FAIL'], 'GEN-MORPH-01 removing the inherited UnitBirth creation event fails')

    custom = '<CAbilMorph id="VSF_M"><Flags index="Birth" value="1"/><InfoArray Unit="VSF_Target"/></CAbilMorph>'
    stale = actor([], aid='VSF_Target', parent='Hatchery')
    ok(mf(custom + stale + source) == ['FAIL'], 'GEN-MORPH-01 cloned actor still creating itself for the parent unit fails')
    own = actor(['Send="Create" Terms="UnitBirth.VSF_Target"'])
    ok(mf(custom + own) == [], 'GEN-MORPH-01 custom target actor on template UnitBirth passes')
    noactor = custom
    ok(mf(noactor + source) == ['FAIL'], 'GEN-MORPH-01 custom morph target without any actor fails')

    ok(mf(MORPH) == ['WARN'], 'GEN-MORPH-01 unknown morph source with conditional stock actor creation warns')
    ok(mf(MORPH + wrong) == ['WARN'], 'GEN-MORPH-01 unknown source is not passed by another ability event')
    ok(mf(MORPH + attachment) == ['WARN'], 'GEN-MORPH-01 unknown source is not passed by an attached effect')
    ok(mf(removed) == ['WARN'], 'GEN-MORPH-01 removing birth creation without a known source warns')
    ok(mf(noactor) == ['WARN'], 'GEN-MORPH-01 custom target without its own actor and unknown source warns')
    ok(mf(MORPH + wired + source) == [], 'GEN-MORPH-01 wired actor with a known source passes')
    ok(mf(custom + stale) == ['WARN'], 'GEN-MORPH-01 cloned stale actor with unknown source warns')
    conditional = ('<CActorUnit id="VSF_Target" unitName="VSF_Target">'
                   '<On Terms="UnitBirth.VSF_Target; SomeCondition" Send="Create"/></CActorUnit>')
    ok(mf(custom + conditional + source) == ['WARN'], 'GEN-MORPH-01 unknown actor creation condition warns')

    build = '<CAbilBuild id="VSF_Build"><InfoArray index="Build1" Unit="VSF_Target"/></CAbilBuild>'
    constr = actor(['Terms="UnitConstruction.VSF_Target.Start" Send="Create"'])
    ok(mf(build + constr) == [], 'GEN-MORPH-01 custom build with construction creation event passes')
    ok(mf(build + stale) == ['FAIL'], 'GEN-MORPH-01 custom build without a matching creation event fails')
    added = '<CAbilBuild id="ZergBuild"><InfoArray index="Build30" Unit="VSF_Target"/></CAbilBuild>'
    ok(mf(added + stale) == ['FAIL'], 'GEN-MORPH-01 new target added to a stock build ability is checked')
    ok(mf('<CAbilBuild id="ZergBuild"><Range value="10"/></CAbilBuild>') == [], 'GEN-MORPH-01 unrelated stock ability override is not rechecked')

    burrow = ('<CUnit id="VSF_Unit"><AbilArray Link="VSF_Burrow"/></CUnit>'
              '<CAbilMorph id="VSF_Burrow" parent="BurrowDroneDown"><InfoArray index="0" Unit="VSF_UnitBurrowed"/></CAbilMorph>'
              + actor([], aid='VSF_Unit', unit='VSF_Unit', parent='GenericBurrowerStandard'))
    ok(mf(burrow) == [], 'GEN-MORPH-01 burrow morph retaining a shared actor passes')
    prod = burrow.replace('<InfoArray', '<Flags index="Produce" value="1"/><InfoArray')
    ok(mf(prod) == ['FAIL'], 'GEN-MORPH-01 producing morph does not assume that the source actor remains')
    ok(mf(MORPH, 'MORPH_ACTOR_OK: VSF_Morph/LurkerDenMP :: actor is created by a verified script trigger') == ['PASS'],
       'GEN-MORPH-01 documented exception passes')

    def sf(src, notes=''):
        return status(C.supply_findings([('t.galaxy', src)], notes))
    ok(sf(SUPPLY) == ['FAIL'], 'GEN-SUPPLY-01 direct display of provided supply fails')
    good = SUPPLY.replace('PlayerGetPropertyInt(p, c_playerPropSuppliesMade)',
                          'MinI(PlayerGetPropertyInt(p, c_playerPropSuppliesMade), PlayerGetPropertyInt(p, c_playerPropSuppliesLimit))')
    ok(sf(good) == [], 'GEN-SUPPLY-01 MinI of provided supply and supply limit passes')
    clamped = ('void f(int p) { int x; int cap; x = PlayerGetPropertyInt(p, c_playerPropSuppliesMade); '
               'cap = PlayerGetPropertyInt(p, c_playerPropSuppliesLimit); if (x > cap) { x = cap; } '
               'DialogControlSetPropertyAsText(1, 1, null, IntToText(x)); }')
    ok(sf(clamped) == [], 'GEN-SUPPLY-01 conditional clamp to the supply limit passes')
    early = ('int f(int p) { int x; x = PlayerGetPropertyInt(p, c_playerPropSuppliesMade); '
             'if (x > PlayerGetPropertyInt(p, c_playerPropSuppliesLimit)) { return PlayerGetPropertyInt(p, c_playerPropSuppliesLimit); } return x; } '
             'void g(int p) { UIDisplayMessage(0, 0, IntToText(f(p))); }')
    ok(sf(early) == [], 'GEN-SUPPLY-01 helper returning the limit early passes')
    helper = ('int gv_supply[16]; void refresh(int p) { gv_supply[p] = PlayerGetPropertyInt(p, c_playerPropSuppliesMade); } '
              'text label(int p) { return IntToText(gv_supply[p]); } '
              'void g(int p) { UIDisplayMessage(0, 0, label(p)); }')
    ok(sf(helper) == ['FAIL'], 'GEN-SUPPLY-01 uncapped supply through a global and a helper fails')
    passed = 'void show(int x) { UIDisplayMessage(0, 0, IntToText(x)); } void g(int p) { show(PlayerGetPropertyInt(p, c_playerPropSuppliesMade)); }'
    ok(sf(passed) == ['FAIL'], 'GEN-SUPPLY-01 uncapped supply passed to a display helper fails')
    ai = ('// UIDisplayMessage(0, 0, IntToText(PlayerGetPropertyInt(p, c_playerPropSuppliesMade)));\n'
          'void f(int p) { if (PlayerGetPropertyInt(p, c_playerPropSuppliesMade) < 10) { UIDisplayMessage(0, 0, StringToText("c_playerPropSuppliesMade")); } }')
    ok(sf(ai) == [], 'GEN-SUPPLY-01 AI comparisons, comments and string literals pass')
    wrongmin = SUPPLY.replace('PlayerGetPropertyInt(p, c_playerPropSuppliesMade)',
                              'MaxI(PlayerGetPropertyInt(p, c_playerPropSuppliesMade), PlayerGetPropertyInt(p, c_playerPropSuppliesLimit))')
    ok(sf(wrongmin) == ['FAIL'], 'GEN-SUPPLY-01 MaxI does not count as capping')
    unrelated = SUPPLY.replace('UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat,',
                               'UIDisplayMessage(PlayerGroupAll(), c_messageAreaChat,')
    unrelated = 'void f(int p) { int lim; lim = PlayerGetPropertyInt(p, c_playerPropSuppliesLimit); UIDisplayMessage(0, 0, IntToText(PlayerGetPropertyInt(p, c_playerPropSuppliesMade))); }'
    ok(sf(unrelated) == ['FAIL'], 'GEN-SUPPLY-01 reading the limit without applying it still fails')


if __name__ == '__main__':
    rows = []
    def ok(c, m):
        rows.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    sys.exit(0 if all(rows) else 1)
