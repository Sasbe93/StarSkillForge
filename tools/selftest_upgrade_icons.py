#!/usr/bin/env python3
"""Selftest for GEN-UPGRADE-01 (tools/checks/checks_upgrade_icons.py).

Known-good: a custom melee unit whose weapon and actor carry the level 0 icons of the melee attack and ground armor
lines, whose level upgrades set the level icons, and whose leader upgrades raise its damage and armor (and its burrowed
form). Known-bad: missing weapon icon, missing armor icon, level icon not set, damage not raised, armor not raised,
burrowed form not raised, icon outside every line. Also: design-note exemption, exemption for another id, hidden helper
units, and stock weapons inherited unchanged that stock itself leaves outside the attack lines.

  python3 tools/selftest_upgrade_icons.py
Static only: does not prove icons or upgrade effects in game."""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools', 'checks'), os.path.join(ROOT, 'tools', 'lib')]
import checks_upgrade_icons as C

T = 'Assets\\Textures\\'
def catalog(parts):
    files = {}
    for name, x in parts.items():
        files['Base.SC2Data\\GameData\\%s.xml' % name] = ('<?xml version="1.0" encoding="utf-8"?><Catalog>' + x + '</Catalog>').encode()
    return files

def good(weapon_icon=T + 'btn-upgrade-zerg-meleeattacks-level0.dds', armor_icon=T + 'btn-upgrade-zerg-groundcarapace-level0.dds',
          level_icons=True, armor_level_icons=True, damage=True, armor=True, burrow_armor=True, extra_units='', extra_up=''):
    w = '<CWeaponLegacy id="VSF_TestClaws"><Effect value="VSF_TestClawsHit"/><Options index="Melee" value="1"/>' + ('<Icon value="%s"/>' % weapon_icon if weapon_icon else '') + '</CWeaponLegacy>'
    units = ('<CUnit id="VSF_TestFighter" parent="Zergling"><WeaponArray index="0" Link="VSF_TestClaws"/>'
             '<AbilArray Link="VSF_TestBurrowDown"/></CUnit>'
             '<CUnit id="VSF_TestFighterBurrowed" parent="ZerglingBurrowed"/>' + extra_units)
    actors = '<CActorUnit id="VSF_TestFighter" parent="GenericBurrowerStandard" unitName="VSF_TestFighter">' + ('<LifeArmorIcon value="%s"/>' % armor_icon if armor_icon else '') + '</CActorUnit>'
    abil = '<CAbilMorph id="VSF_TestBurrowDown" parent="BurrowZerglingDown"><InfoArray index="0" Unit="VSF_TestFighterBurrowed"/></CAbilMorph>'
    up = ''
    if damage: up += '<CUpgrade id="ZergMeleeWeapons"><EffectArray Reference="Effect,VSF_TestClawsHit,Amount" Value="1"/></CUpgrade>'
    ga = ''
    if armor: ga += '<EffectArray Reference="Unit,VSF_TestFighter,LifeArmor" Value="1"/>'
    if burrow_armor: ga += '<EffectArray Reference="Unit,VSF_TestFighterBurrowed,LifeArmor" Value="1"/>'
    if ga: up += '<CUpgrade id="ZergGroundArmors">' + ga + '</CUpgrade>'
    for n in (1, 2, 3):
        s = ''
        if level_icons: s += '<EffectArray Operation="Set" Reference="Weapon,VSF_TestClaws,Icon" Value="%sbtn-upgrade-zerg-meleeattacks-level%d.dds"/>' % (T, n)
        if s: up += '<CUpgrade id="ZergMeleeWeaponsLevel%d">%s</CUpgrade>' % (n, s)
        s = ''
        if armor_level_icons: s += '<EffectArray Operation="Set" Reference="Actor,VSF_TestFighter,LifeArmorIcon" Value="%sbtn-upgrade-zerg-groundcarapace-level%d.dds"/>' % (T, n)
        if s: up += '<CUpgrade id="ZergGroundArmorsLevel%d">%s</CUpgrade>' % (n, s)
    eff = '<CEffectDamage id="VSF_TestClawsHit"><Amount value="5"/></CEffectDamage>'
    return catalog({'WeaponData': w, 'UnitData': units, 'ActorData': actors, 'AbilData': abil, 'UpgradeData': up + extra_up, 'EffectData': eff})

def mutations(c, sub, rewrite):
    p = os.path.join(c, 'Base.SC2Data', 'GameData', 'UpgradeData.xml')
    icon = '<EffectArray Operation="Set" Reference="Actor,VSF_FixtureWarden,LifeArmorIcon" Value="%sbtn-upgrade-protoss-groundarmorlevel2.dds"/>' % T
    armor = '<EffectArray Reference="Unit,VSF_FixtureWarden,LifeArmor" Value="1"/>'
    return {
        'custom unit armor icon does not change at upgrade level 2': ('upgrade_icons', lambda: sub(p, icon, '')),
        'armor upgrade does not raise the custom unit armor': ('upgrade_icons', lambda: sub(p, armor, '')),
    }


def run_tests(ok):
    failed = lambda rows: [m for s, m in rows if s == 'FAIL']
    rows = C.check_files(good())
    ok(not failed(rows), 'GEN-UPGRADE-01 known-good custom melee unit passes (%s)' % '; '.join(failed(rows))[:300])
    cases = [
        ('missing weapon icon', good(weapon_icon=None), 'has no weapon icon'),
        ('default missing weapon icon', good(weapon_icon=T + 'btn-missing-kaeo.dds'), 'has no weapon icon'),
        ('weapon icon outside every upgrade line', good(weapon_icon=T + 'btn-custom-unknown-icon.dds'), 'not the level 0 icon of an upgrade line'),
        ('level icons not set', good(level_icons=False), 'does not set its icon to the level icon'),
        ('missing armor icon', good(armor_icon=None), 'has no armor icon'),
        ('armor level icons not set', good(armor_level_icons=False), 'does not set its armor icon'),
        ('attack upgrade does not raise damage', good(damage=False), 'does not raise its damage'),
        ('armor upgrade does not raise armor', good(armor=False), 'does not raise its LifeArmor'),
        ('burrowed form not raised', good(burrow_armor=False), 'burrowed form VSF_TestFighterBurrowed'),
    ]
    for name, fx, needle in cases:
        f = failed(C.check_files(fx))
        ok(any(needle in m for m in f), 'GEN-UPGRADE-01 known-bad: %s fails (%s)' % (name, '; '.join(f)[:200]))
    rows = C.check_files(good(weapon_icon=None), ['UPGRADE_ICON_OK: VSF_TestClaws :: weapon panel hidden by design for this test unit'])
    ok(not failed(rows) and any('exempt by design note' in m for s, m in rows), 'GEN-UPGRADE-01 design-note exemption passes')
    rows = C.check_files(good(weapon_icon=None), ['UPGRADE_ICON_OK: VSF_Other :: weapon panel hidden by design for this test unit'])
    ok(bool(failed(rows)), 'GEN-UPGRADE-01 exemption for another id does not exempt')
    hidden = '<CUnit id="VSF_TestHelper" parent="Larva"><FlagArray index="NoDraw" value="1"/><FlagArray index="Unselectable" value="1"/></CUnit>'
    rows = C.check_files(good(extra_units=hidden))
    ok(not any('VSF_TestHelper' in m for m in failed(rows)), 'GEN-UPGRADE-01 hidden helper unit is not judged')
    spore = '<CUnit id="VSF_TestSpore" parent="SporeCrawler"/>'
    rows = C.check_files(good(extra_units=spore))
    ok(not any('VSF_TestSpore weapon' in m for m in failed(rows)), 'GEN-UPGRADE-01 inherited stock weapon that stock leaves outside the attack lines passes')
    rows = C.check_files(catalog({}))
    ok(not failed(rows), 'GEN-UPGRADE-01 map without custom units passes')
    import inspect, checks as CK, check_mod as CM
    ok('checks_upgrade_icons' in inspect.getsource(CK), 'GEN-UPGRADE-01 is wired into the map checks')
    ok('CUI.check_files' in inspect.getsource(CM.run), 'GEN-UPGRADE-01 is called by check_mod.py')

if __name__ == '__main__':
    res = []
    def ok(c, m):
        res.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    run_tests(ok)
    print('%d/%d passed' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
