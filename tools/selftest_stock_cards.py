#!/usr/bin/env python3
"""Selftest for the derived stock command-card table: clean multiplayer layers, no duplicates, verified cards.

  python3 tools/selftest_stock_cards.py
"""
import gzip, json, os, sys
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'checks')]
TABLE = os.path.join(ROOT, 'tools', 'checks', 'data', 'stock_command_cards.json.gz')

# Verified against the clean multiplayer layers (core ... voidmulti, balancemulti on top).
EXPECTED = {
    'Roach': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
              ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('RapidRegeneration', 'Passive', '2', '1'),
              ('BurrowDown', 'AbilCmd', '2', '4'), ('Ravager', 'AbilCmd', '2', '0')],
    'Ultralisk': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
                  ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('BurrowDown', 'AbilCmd', '2', '4'),
                  ('Frenzied', 'Passive', '2', '0')],
    'Adept': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
              ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('AdeptPhaseShift', 'AbilCmd', '2', '0'),
              ('Rally', 'AbilCmd', '2', '4'), ('Cancel', 'AbilCmd', '2', '4'), ('AdeptPiercingUpgrade', 'Passive', '2', '1')],
    'HellionTank': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
                    ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('MorphToHellion', 'AbilCmd', '2', '0')],
    'Zealot': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
               ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('Rally', 'AbilCmd', '2', '4'),
               ('Charge', 'AbilCmd', '2', '0')],
    'Baneling': [('Move', 'AbilCmd', '0', '0'), ('Stop', 'AbilCmd', '0', '1'), ('MoveHoldPosition', 'AbilCmd', '0', '2'),
                 ('Attack', 'AbilCmd', '0', '4'), ('MovePatrol', 'AbilCmd', '0', '3'), ('Explode', 'AbilCmd', '2', '0'),
                 ('BurrowDown', 'AbilCmd', '2', '4'), ('EnableBuildingAttack', 'AbilCmd', '2', '1'),
                 ('DisableBuildingAttack', 'AbilCmd', '2', '2')],
}
ABSENT = {'Ultralisk': ('EvolveChitinousPlating', 'EvolveAnabolicSynthesis2'),
          'HellionTank': ('ResearchHighCapacityBarrels', 'ResearchSmartServos')}


def card(units, u):
    cards = units[u]['cards']
    return [(b.get('Face') or '', b.get('Type') or '', b.get('Row', '0'), b.get('Column', '0'))
            for b in cards[0] if b and b.get('Type') != 'Undefined']


def run_tests(ok):
    import scan_command_cards as S
    data = json.loads(gzip.decompress(open(TABLE, 'rb').read()).decode())
    units = data['stacks']['multiplayer']['units']
    for u, want in EXPECTED.items():
        got = card(units, u)
        ok(sorted(got) == sorted(want), 'stock card table %s matches the clean multiplayer card%s'
           % (u, '' if sorted(got) == sorted(want) else ': ' + repr(got)))
        for face in ABSENT.get(u, ()):
            ok(all(b[0] != face for b in got), 'stock card table %s has no %s button (only in a non-clean extract)' % (u, face))
    dups = []
    for stack, st in data['stacks'].items():
        for u, d in st['units'].items():
            for ci, c in enumerate(d['cards']):
                seen = set()
                for b in c:
                    if not b or not b.get('Face') or b.get('Face') in ('Cancel', 'CancelBuilding'):
                        continue
                    key = tuple(b.get(k) or '' for k in ('Face', 'Type', 'AbilCmd', 'Behavior'))
                    if key in seen:
                        dups.append((stack, u, ci, b.get('Face')))
                    seen.add(key)
    ok(not dups, 'stock card table has no repeated button on a card%s' % ('' if not dups else ': ' + repr(dups[:6])))
    layers = S.stock_layers('/ref', 'multiplayer')
    ok(all('/sdt/' in p and 'gd_extra' not in p for p in layers) and layers[-1].endswith('balancemulti.sc2mod'),
       'stock card table is generated from the clean sdt layers with balancemulti on top')

    # Merge semantics: a later layer that repeats an appended button replaces it instead of adding a duplicate.
    def unit(xml):
        return ET.fromstring(xml)
    cards = []
    S.merge_stock_cards(cards, unit('<CUnit id="X"><CardLayouts><LayoutButtons Face="A" Type="AbilCmd" AbilCmd="T,Train1" Row="0" Column="4"/>'
                                   '<LayoutButtons Face="B" Type="Passive" Row="2" Column="0"/></CardLayouts></CUnit>'))
    S.merge_stock_cards(cards, unit('<CUnit id="X"><CardLayouts index="0"><LayoutButtons Face="A" Type="AbilCmd" AbilCmd="T,Train1" Row="1" Column="1"/>'
                                   '<LayoutButtons Face="B" Type="Passive" Row="2" Column="0"/>'
                                   '<LayoutButtons Face="C" Type="AbilCmd" AbilCmd="T,Train2" Row="0" Column="1"/></CardLayouts></CUnit>'))
    faces = [(b.get('Face'), b.get('Row'), b.get('Column')) for b in cards[0]]
    ok(faces == [('A', '1', '1'), ('B', '2', '0'), ('C', '0', '1')],
       'stock card merge lets a repeated later button replace the earlier one' + ('' if faces == [('A', '1', '1'), ('B', '2', '0'), ('C', '0', '1')] else ': ' + repr(faces)))
    plain = []
    S.merge_cards(plain, unit('<CUnit id="X"><CardLayouts><LayoutButtons Face="A" Type="AbilCmd" AbilCmd="T,Train1"/></CardLayouts></CUnit>'))
    S.merge_cards(plain, unit('<CUnit id="X"><CardLayouts index="0"><LayoutButtons Face="A" Type="AbilCmd" AbilCmd="T,Train1"/></CardLayouts></CUnit>'))
    ok(len(plain[0]) == 2, 'map card merge keeps plain append semantics')


if __name__ == '__main__':
    fails = []
    def ok(cond, name):
        print(('PASS ' if cond else 'FAIL ') + name)
        if not cond:
            fails.append(name)
    run_tests(ok)
    print('%d FAIL' % len(fails))
    sys.exit(1 if fails else 0)
