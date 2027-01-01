"""Known-bad mutations for the tech checks in tools/checks/checks_tech.py (merged into selftest.mutations / run in selftest section 3b)."""
import os, re, json, sys

def mutations(c, sub, rewrite):
    O = os.path.join(c, 'Objects'); MF = os.path.join(c, 'StarSkillForge', 'manifest.json')
    obj = lambda rows: sub(O, '</PlacedObjects>', ''.join(rows) + '</PlacedObjects>')
    def brief(txt): open(os.path.join(os.path.dirname(os.path.abspath(c)), 'Design_Brief.md'), 'w', encoding='utf-8').write(txt)
    def unrestricted():
        d = json.load(open(MF)); d['tech'] = {k: dict(v, deny_units=[], deny_upgrades=[]) for k, v in d['tech'].items()}; json.dump(d, open(MF, 'w'))
        brief('TECH_LEVEL: mid :: stand-alone :: claims a restricted tree\n')
    return {
        'enemy Terran player owns a Protoss Zealot (wrong race)': ('enemy_tech', lambda: obj(['    <ObjectUnit Id="940101" Position="70.5,26.5,0" Rotation="1.0" UnitType="Zealot" Player="2"/>\n'])),
        'enemy Cyclone in a WoL tech version (Cyclone arrives with LotV)': ('enemy_tech', lambda: (brief('TECH_VERSION: wol\nTECH_LEVEL: mid :: stand-alone :: x\n'), obj(['    <ObjectUnit Id="940102" Position="70.5,26.5,0" Rotation="1.0" UnitType="Cyclone" Player="2"/>\n']))),
        'whole tree available but TECH_LEVEL mid': ('tech_level', unrestricted),
    }

def delivery_tests(ok, fails, dm, dd, good_txt, brief_with, tmp):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
    import checks as K
    from sc2forge import techtree as TT
    ok(not fails(dm, 'tech_level')[0], 'check tech_level passes on the fixture brief')
    line = [l for l in good_txt.splitlines() if l.startswith('TECH_LEVEL:')][0]
    brief_with(good_txt.replace(line, '')); ok(fails(dm, 'tech_level')[0], 'check tech_level fails when the brief has no TECH_LEVEL line')
    brief_with(good_txt.replace(line, 'TECH_LEVEL: early :: stand-alone :: starter tech'))
    ok(fails(dm, 'tech_level')[0], 'check tech_level fails on early while top-tier tech is available')
    brief_with(good_txt.replace(line, 'TECH_LEVEL: full :: stand-alone ::'))
    ok(fails(dm, 'tech_level')[0], 'check tech_level fails on full without a reason')
    brief_with(good_txt.replace(line, 'TECH_VERSION: hots\n' + line)); ok(not fails(dm, 'tech_level')[0], 'check tech_level accepts a declared TECH_VERSION')
    brief_with(good_txt.replace(line, 'TECH_VERSION: tbc\n' + line)); ok(fails(dm, 'tech_level')[0], 'check tech_level fails on an unknown TECH_VERSION')
    brief_with(good_txt + '\nNO_BASE: the squad has no base and nothing to build in this raid through the station\n' ); ok(not fails(dm, 'tech_level')[0], 'check tech_level exempts a NO_BASE mission')
    # chapter fit: an outline whose chapter 2 lists exactly what the fixture player can make
    ctx = K.Ctx(dm); from sc2forge import techtree as T
    p = [q for q in ctx.manifest['players'] if q['control'] == 'user'][0]; t = ctx.manifest['tech'][str(p['id'])]
    m = T.measure('lotv', 'Protoss', t['deny_units'], t['deny_upgrades'], {u['type'] for u in ctx.units if str(u['player']) == str(p['id'])})
    ids = sorted(k for k in m['units'] if k not in T.basics('lotv', 'Protoss'))
    hi = max(m['levels'].values() or [0])
    outl = os.path.join(tmp, 'fixture_outline.md')
    def outline(level='mid', lv=None, drop=None, extra=''):
        use = [i for i in ids if i != drop]
        open(outl, 'w', encoding='utf-8').write('TECH_RACE: Protoss\nTECH_VERSION: lotv\nTECH_CHAPTER: 1 :: early :: +Zealot :: levels 1\nTECH_CHAPTER: 2 :: %s :: %s :: levels %d\n%s' % (level, ', '.join('+' + i for i in use), lv or hi, extra))
    chap = good_txt.replace(line, 'CAMPAIGN_OUTLINE: %s\nTECH_LEVEL: mid :: M2 of 7 :: the fixture chapter list' % outl)
    outline(); brief_with(chap); ok(not fails(dm, 'tech_chapter_fit')[0], 'check tech_chapter_fit passes when the tech equals the outline chapter %s' % fails(dm, 'tech_chapter_fit')[1])
    outline(level='late'); ok(fails(dm, 'tech_chapter_fit')[0], 'check tech_chapter_fit fails when the brief level differs from the outline')
    outline(drop=ids[-2]); ok(fails(dm, 'tech_chapter_fit')[0], 'check tech_chapter_fit fails when the map offers tech the outline chapter does not list')
    outline(lv=max(hi - 1, 0)); ok(fails(dm, 'tech_chapter_fit')[0], 'check tech_chapter_fit fails on an upgrade level above the chapter cap')
    brief_with(chap.replace('M2 of 7', 'M5 of 7')); outline(); ok(fails(dm, 'tech_chapter_fit')[0], 'check tech_chapter_fit fails when the outline has no line for the chapter')
    # progression on outline texts
    TP = K.REGISTRY['tech_progression']['fn']; base = 'TECH_RACE: Zerg\nTECH_VERSION: lotv\nTECH_CHAPTER: 1 :: early :: +Zergling, +Roach :: levels 1\nTECH_CHAPTER: 2 :: mid :: +Hydralisk, +HydraliskDen, +Lair :: levels 2\n'
    bad = lambda txt: any(s == 'FAIL' for s, _ in TP(None, {'t': txt}))
    ok(not bad(base), 'check tech_progression passes on a rising outline')
    ok(bad('TECH_RACE: Zerg\n'), 'check tech_progression fails on an outline without TECH_CHAPTER lines')
    ok(bad(base.replace('+Hydralisk, +HydraliskDen, +Lair :: levels 2', '+Roach :: levels 1')), 'check tech_progression fails when a chapter adds nothing')
    ok(not bad(base.replace('+Hydralisk, +HydraliskDen, +Lair :: levels 2', 'none :: levels 1') + 'TECH_SAME_OK: 2 :: interlude with a story-placed squad, no new tech to build\n'), 'check tech_progression accepts TECH_SAME_OK with a reason')
    ok(bad(base.replace('+Hydralisk,', '+Marauder,')), 'check tech_progression fails on an id that is not in the race tree')
    ok(bad(base.replace(':: mid ::', ':: early ::').replace('TECH_CHAPTER: 1 :: early', 'TECH_CHAPTER: 1 :: late')), 'check tech_progression fails when the level falls')
        # ability -> unit -> research -> building links, all three races
    for race in T.RACES:
        rl = T.research_links('lotv', race); al = T.ability_links('lotv', race)
        ok(all(v['units'] and v['building'] for v in rl.values()), 'research_links %s: every research names affected units and its building' % race)
        ok(len(al) >= 40, 'ability_links %s: %d abilities documented' % (race, len(al)))
        ok(all(v['building'] for v in al.values() if v['research']), 'ability_links %s: researched abilities name the research building' % race)
    ok(T.ability_links('lotv', 'Protoss')['Blink'] == dict(unit='Stalker', research='BlinkTech', building='TwilightCouncil'), 'ability chain Blink -> Stalker -> BlinkTech -> TwilightCouncil')
    ok(T.ability_links('lotv', 'Terran')['Stimpack'] == dict(unit='Marine', research='Stimpack', building='BarracksTechLab'), 'ability chain Stimpack -> Marine -> Stimpack -> BarracksTechLab')
    ok(T.research_links('lotv', 'Zerg')['Burrow']['building'] == 'Lair' and 'Roach' in T.research_links('lotv', 'Zerg')['Burrow']['units'], 'research chain Burrow -> Lair, Roach among affected units')
    ok('WarpGateResearch' in T.tech_level('lotv', 'Protoss', 'full', drop=['WarpGate'])['deny_upgrades'], 'tech_level denies Warp Gate research while the morph target is denied')
    brief_with(good_txt)
