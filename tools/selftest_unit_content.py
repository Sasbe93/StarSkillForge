"""Selftest for restored stock sizes, friendly force attacks and behaviour display."""
import os, sys, json, tempfile, types
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_unit_content as C

def _files(xml, strings=''):
    return {'Base.SC2Data\\GameData\\UnitContentFixture.xml': ('<Catalog>' + xml + '</Catalog>').encode(),
            'enUS.SC2Data\\LocalizedData\\GameStrings.txt': strings.encode()}

SIZE_BAD = '<CUnit id="VSF_Hall" parent="Hatchery"><Footprint value="VSF_BigFootprint"/><PlacementFootprint value="VSF_BigPlacement"/></CUnit><CFootprint id="VSF_BigFootprint"/><CFootprint id="VSF_BigPlacement"/>'
WEAPON_BAD = '<CWeaponLegacy id="VSF_Gun"><TargetFilters value="Visible;Player,Ally,Missile,Stasis,Dead,Hidden,Invulnerable"/></CWeaponLegacy>'
BEH_BAD = '<CBehaviorBuff id="VSF_Timer"><Duration value="5"/></CBehaviorBuff>'

def mutations(c, sub, rewrite):
    def fixture(xml, note=''):
        def run():
            files = _files(xml)
            p = os.path.join(c, 'Base.SC2Data', 'GameData', 'UnitContentFixture.xml')
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(next(iter(files.values())))
            if note:
                # Store the note inside the mutated map so it cannot leak into another mutation.
                with open(os.path.join(c, 'Design_Note.md'), 'w', encoding='utf-8') as f:
                    f.write(note)
        return run
    # The runner copies components; a note beside them is written by a separate helper below.
    def size():
        fixture(SIZE_BAD)()
        with open(os.path.join(os.path.dirname(c), 'Design_Note.md'), 'w', encoding='utf-8') as f:
            f.write('VSF_Hall was restored to stock size.\n')
    return {
        'restored building keeps a custom footprint': ('restored_stock_size', size),
        'WARN: custom weapon excludes friendly force attacks': ('force_attack_filters', fixture(WEAPON_BAD)),
        'visible behaviour has no name, tooltip or icon': ('behavior_display', fixture(BEH_BAD)),
    }

def run_tests(ok):
    def has(rows, status):
        return any(s == status for s, _ in rows)
    note = 'VSF_Hall was restored to stock size.'
    ok(len(C.size_findings(_files(SIZE_BAD), note)) == 2, 'GEN-SIZE-01 restored building with custom footprint and placement footprint fails')
    good = '<CUnit id="VSF_Hall" parent="Hatchery"/>'
    ok(not C.size_findings(_files(good), note), 'GEN-SIZE-01 restored building inheriting stock footprints passes')
    ok(not C.size_findings(_files(SIZE_BAD), ''), 'GEN-SIZE-01 does not flag custom footprints without a restoration note')
    inherited = SIZE_BAD + '<CUnit id="VSF_Child" parent="VSF_Hall"/>'
    ok(has(C.size_findings(_files(inherited), 'VSF_Child is back to normal size.'), 'FAIL'), 'GEN-SIZE-01 detects a custom footprint inherited from a local parent')
    ok(has(C.size_findings(_files(SIZE_BAD), 'SIZE_RESTORED: VSF_Hall :: Hatchery'), 'FAIL'), 'GEN-SIZE-01 reads an explicit SIZE_RESTORED line')
    stock = C.DATA['footprints']['Hatchery']
    same = '<CUnit id="VSF_Hall" parent="Hatchery"><Footprint value="%s"/><PlacementFootprint value="%s"/></CUnit>' % tuple(stock)
    ok(not C.size_findings(_files(same), note), 'GEN-SIZE-01 explicit stock footprints pass')
    ok(has(C.weapon_findings(_files(WEAPON_BAD), ''), 'WARN'), 'GEN-FORCE-01 custom weapon excluding Player or Ally warns')
    friendly = '<CWeaponLegacy id="VSF_Gun"><TargetFilters value="Visible;Missile,Stasis,Dead,Hidden,Invulnerable"/></CWeaponLegacy>'
    ok(not C.weapon_findings(_files(friendly), ''), 'GEN-FORCE-01 stock-style weapon filter passes')
    ok(not has(C.weapon_findings(_files(WEAPON_BAD), 'FORCE_ATTACK_OK: VSF_Gun :: this defensive tower must never target friendly units'), 'WARN'), 'GEN-FORCE-01 documented exception passes')
    child = WEAPON_BAD + '<CWeaponLegacy id="VSF_Gun2" parent="VSF_Gun"/>'
    ok(len(C.weapon_findings(_files(child), '')) == 2, 'GEN-FORCE-01 inherited custom weapon filter warns')
    ok(has(C.behavior_findings(_files(BEH_BAD)), 'FAIL'), 'GEN-BUFF-01 visible behaviour without display data fails')
    hidden = '<CBehaviorBuff id="VSF_Timer"><InfoFlags index="Hidden" value="1"/></CBehaviorBuff>'
    ok(not C.behavior_findings(_files(hidden)), 'GEN-BUFF-01 hidden internal behaviour passes')
    ok(not C.behavior_findings(_files('<CBehaviorBuff id="VSF_Timer" parent="TimedLife"/>')), 'GEN-BUFF-01 behaviour inheriting stock Hidden passes')
    shown = '<CBehaviorBuff id="VSF_Buff"><InfoIcon value="Assets/Textures/btn-ability.dds"/></CBehaviorBuff>'
    st = 'Behavior/Name/VSF_Buff=Guard\nBehavior/Tooltip/VSF_Buff=Reduces damage.\n'
    ok(not C.behavior_findings(_files(shown, st)), 'GEN-BUFF-01 visible behaviour with name, tooltip and icon passes')
    ok(has(C.behavior_findings(_files(shown, st.replace('Guard', 'Unknown (VSF_Buff)'))), 'FAIL'), 'GEN-BUFF-01 Unknown behaviour name fails')
    ok(has(C.behavior_findings(_files('<CBehaviorBuff id="VSF_Buff"/>', st)), 'FAIL'), 'GEN-BUFF-01 visible behaviour without icon fails')
    ok(has(C.behavior_findings(_files(shown, 'Behavior/Name/VSF_Buff=Guard\n')), 'FAIL'), 'GEN-BUFF-01 visible behaviour without tooltip fails')

if __name__ == '__main__':
    rows = []
    def ok(c, m):
        rows.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    sys.exit(0 if all(rows) else 1)
