import re
"""Known-bad mutations and unit tests for the safety, speaker and remake checks (checks_safety.py; playtest feedback)."""
import json, os

def mutations(c, sub, rewrite):
    S = os.path.join(c, 'MapScript.galaxy'); MF = os.path.join(c, 'StarSkillForge', 'manifest.json')
    def man(fn):
        def go():
            d = json.load(open(MF)); fn(d); json.dump(d, open(MF, 'w'))
        return go
    def lines(key, val):
        def f(d):
            for l in d.get('lines') or []: l[key] = val
        return f
    def spk(key, val):
        def f(d):
            for sp in d.get('speakers') or []: sp[key] = val
        return f
    def spk_del(*keys):
        def f(d):
            for sp in d.get('speakers') or []:
                for k in keys: sp.pop(k, None)
        return f
    def one_line(key, val):
        def f(d): d['lines'][0][key] = val
        return f
    def unknown_portrait(d):
        for sp in d.get('speakers') or []: sp['unit'] = 'VSF_NoSuchPortrait'
        for l in d.get('lines') or []: l['unit'] = 'VSF_NoSuchPortrait'
    def ally3(d):
        ut = [p['team'] for p in d['players'] if p.get('control') == 'user'][0]
        for p in d['players']:
            if int(p['id']) == 3: p['team'] = ut
    def stats_off(d):
        for m in d.get('custom') or []:
            if m.get('kind') == 'unit': m['stats'] = ''
    def easy_as_normal(d):
        ev = d['wave_budget']['timelines'][0]['events']; ev['1'] = json.loads(json.dumps(ev['2']))
    def brutal_low(d):
        for e in d['wave_budget']['timelines'][0]['events']['4']: e[2] = [[u, 1] for u, n in e[2]]
    return {
        'Easy waves as large as Normal (Long Dusk playtest feedback)': ('wave_budget', man(easy_as_normal)),
        'Brutal gentler than Hard': ('wave_budget', man(brutal_low)),
        'melee AI attacking on top of the budgeted waves (Long Dusk playtest feedback)': ('wave_budget', lambda: sub(S, 'CampaignInitAI();', 'MeleeInitAI();')),
        'speaker portrait and voice of the wrong gender (Long Dusk v1: women through Marine/SCV portraits)': ('speaker_gender', man(lines('gender', 'female'))),
        'allied scripted player beside enemy units (Long Dusk v1 survivors)': ('rescue_safety', man(ally3)),
        'repair target among enemy units, no wreck model (Long Dusk v1 Halberd)': ('repair_site', man(lambda d: d.setdefault('safety', []).append(
            {'kind': 'repair', 'name': 'Fixture wreck', 'center': [73.5, 22.5], 'guards': [], 'wreck_model': 'WreckedBattlecruiserNeverCreated'}))),
        'custom unit without documented stats (Long Dusk v1 Halberd)': ('custom_stats', man(stats_off)),
        'remake plateau far above the source (Long Dusk v2: 125-148 %)': ('remake_area', man(lambda d: d.setdefault('remake', []).append(
            {'name': 'Fixture plateau', 'kind': 'disc', 'center': [48.0, 48.0], 'r': 6, 'src_walk': 10}))),
        'portrait stands still while the line plays (playtest feedback)': ('speaker_talk_anim', lambda: sub(S, 'vsf_PortraitTalk(vsf_sayPortrait, true);', '')),
        'speaker unit without a talking portrait': ('speaker_talk_anim', man(lines('unit', 'VSF_NoTalkingPortrait'))),
        'speaker portrait of the wrong race (a Zerg broodmother through a Terran pilot portrait)': ('speaker_registry', man(spk('race', 'zerg'))),
        'speaker portrait of the wrong faction (Khalai character, Nerazim portrait)': ('speaker_registry', man(spk('faction', 'khalai'))),
        'major speaker without an introduction beat': ('speaker_registry', man(spk('intro', 'none'))),
        'minor extra speaking more than two lines': ('speaker_registry', man(lambda d: [sp.update(importance='minor', intro='none') for sp in d.get('speakers') or []])),
        'line spoken by a speaker nobody declared': ('speaker_registry', man(one_line('speaker', 'Ghost Voice'))),
        'one character speaking through two portraits': ('speaker_registry', man(one_line('unit', 'Marine'))),
        'speaker portrait with no known race': ('speaker_registry', man(unknown_portrait)),
        'speaker without race/importance/intro registry fields': ('speaker_registry', man(spk_del('race', 'importance', 'intro'))),
        'WARN: 3 vespene geysers (incl. Rich) in player main base without MAIN_BASE_RESOURCES': ('main_base_resources', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: (lambda m: t.replace('</PlacedObjects>', '<ObjectUnit Id="99993" UnitType="VespeneGeyser" Position="%.1f,%.1f,0"/><ObjectUnit Id="99994" UnitType="VespeneGeyser" Position="%.1f,%.1f,0"/><ObjectUnit Id="99995" UnitType="RichVespeneGeyser" Position="%.1f,%.1f,0"/></PlacedObjects>' % (float(m.group(1))+6, float(m.group(2)), float(m.group(1))-6, float(m.group(2)), float(m.group(1)), float(m.group(2))+6)))(re.search(r'UnitType="(?:StartLocation|Nexus|CommandCenter|Hatchery)"[^>]*Position="(-?[\d.]+),(-?[\d.]+)', t) or re.search(r'Position="(-?[\d.]+),(-?[\d.]+)', t)))),
        'stacked mineral fields at the same coordinates': ('colocated_placements', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: t.replace('</PlacedObjects>', '<ObjectUnit Id="99990" UnitType="MineralField" Position="10,10,0"/><ObjectUnit Id="99991" UnitType="MineralField" Position="10.2,10,0"/></PlacedObjects>'))),
        'hostile Mutalisk with no reachable player anti-air': ('enemy_answers', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: t.replace('UnitType="Nexus"', 'UnitType="Zealot"').replace('</PlacedObjects>', '<ObjectUnit Id="99992" Player="2" UnitType="Mutalisk" Position="30,30,0"/></PlacedObjects>'))),
        'objective completed followed by silent 35 s Wait': ('dead_pauses', lambda: rewrite(S, lambda t: t + '\nvoid vsf_DeadPauseFixture() { ObjectiveSetState(1, c_objectiveStateCompleted); Wait(35.0, c_timeGame); }\n')),
        'Dark Shrine clone left Unpowered (Long Dusk rift gate, playtest feedback)': ('custom_power', man(lambda d: d.setdefault('custom', []).append(
            {'kind': 'unit', 'id': 'VSF_FixtureShrine', 'parent': 'DarkShrine', 'removed_behaviors': [], 'stats': 'life, armour, weapons, speed, cost, abilities'}))),
    }

def run_tests(ok):
    """Speaker registry (MIS-VOICE-06): known-good and known-bad manifests, each asserted on its own."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'lib'))
    from sc2forge import safety as S
    def manifest(speakers, lines, silent_nerath=False):
        # Nerath speaks after the broodmother; only the stale-entry case leaves him silent.
        if any(sp.get('name') == 'Executor Nerath' for sp in speakers) and not silent_nerath:
            lines = list(lines) + [line('N01', 'DarkTemplar', 'Executor Nerath', 'My fleet holds the northern approach.')]
        return {'speakers': speakers, 'lines': lines, 'custom': []}
    def spk(name, unit, race, faction='-', importance='major', intro='none', **kw):
        d = dict(name=name, unit=unit, voice='af_sky', gender='female', race=race, faction=faction,
                 importance=importance, intro=intro)
        d.update(kw); return d
    def line(lid, unit, speaker, text):
        return dict(id='VSF_' + lid, unit=unit, speaker=speaker, text=text)
    queen = spk('Broodmother Skarra', 'Queen', 'zerg', 'swarm', 'major', 'dialogue:Q01', age='ancient', role='broodmother', fx='zerg')
    intro_line = line('Q01', 'Queen', 'Broodmother Skarra', 'I am Broodmother Skarra. Speak carefully.')
    thalor = spk('Executor Nerath', 'DarkTemplar', 'protoss', 'nerazim', 'major', 'briefing:Nerath opens the briefing and names his fleet', voice='am_adam', gender='male', age='ancient', role='executor', fx='protoss')
    good_lines = [intro_line, line('Q02', 'Queen', 'Broodmother Skarra', 'Executor. We kept your words warm.')]
    brief = ('SPEAKERS: Broodmother Skarra :: race=zerg :: faction=swarm :: importance=major :: portrait=Queen :: intro=dialogue:Q01 :: gender=female :: voice=af_sky :: age=ancient :: role=broodmother :: fx=zerg\n'
             'SPEAKERS: Executor Nerath :: race=protoss :: faction=nerazim :: importance=major :: portrait=DarkTemplar :: intro=briefing:Nerath opens the briefing and names his fleet :: gender=male :: voice=am_adam :: age=ancient :: role=executor :: fx=protoss\n')
    ok(S.voice_fit_problems('zerg', 'ancient', 'broodmother', 'none') != [], 'voice_fit rejects unprocessed human voice for a broodmother')
    ok(S.voice_fit_problems('protoss', 'adult', 'phase-smith', 'protoss') == [], 'voice_fit accepts Protoss echo for a Protoss engineer')
    ok(S.voice_fit_problems('terran', 'adult', 'captain', 'zerg') != [], 'voice_fit rejects Zerg growl for a Terran')
    probs = S.speaker_registry_problems(manifest([queen, thalor], good_lines), brief)
    ok(probs == [], 'speaker_registry accepts a broodmother on a Queen portrait, introduced by name before her first line (%s)' % probs)
    # the reported defect: same character through a Terran Banshee pilot portrait
    bad = dict(queen, unit='Banshee')
    probs = S.speaker_registry_problems(manifest([bad, thalor],
        [dict(intro_line, unit='Banshee'), line('Q02', 'Banshee', 'Broodmother Skarra', 'Executor. We kept your words warm.')]), None)
    ok(len(probs) == 1 and 'portrait Banshee is terran, the character is zerg' in probs[0],
       'speaker_registry fails a Zerg broodmother speaking through a Terran Banshee portrait (%s)' % probs)
    # deliberate mismatch with a story reason in speaker() and the brief passes; a short reason does not
    exc = dict(bad, portrait_exception='she speaks through a captured Terran pilot she is puppeteering, shown on screen')
    exc_brief = brief.replace('portrait=Queen', 'portrait=Banshee') + \
        'SPEAKER_PORTRAIT_OK: Broodmother Skarra :: she puppeteers a captured Terran pilot, shown in the intro shot\n'
    probs = S.speaker_registry_problems(manifest([exc, thalor],
        [dict(intro_line, unit='Banshee'), line('Q02', 'Banshee', 'Broodmother Skarra', 'Executor. We kept your words warm.')]), exc_brief)
    ok(probs == [], 'speaker_registry accepts a declared, story-explained portrait mismatch (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([dict(bad, portrait_exception='intended'), thalor],
        [dict(intro_line, unit='Banshee'), line('Q02', 'Banshee', 'Broodmother Skarra', 'Executor.')]),
        exc_brief.replace('she puppeteers a captured Terran pilot, shown in the intro shot', 'intended'))
    ok(any('SPEAKER_PORTRAIT_OK needs a story reason' in p for p in probs) and
       any('portrait Banshee is terran' in p for p in probs),
       'speaker_registry rejects a portrait exception without a concrete story reason (%s)' % probs)
    # introduction variants
    probs = S.speaker_registry_problems(manifest([dict(queen, intro='dialogue:Q02'), thalor], good_lines), None)
    ok(len(probs) == 1 and 'does not name them' in probs[0],
       'speaker_registry fails an intro line that never names the character (%s)' % probs)
    late = [line('Q01', 'Queen', 'Broodmother Skarra', 'Executor.'),
            line('Q02', 'Queen', 'Broodmother Skarra', 'I am Broodmother Skarra, executor.')]
    probs = S.speaker_registry_problems(manifest([dict(queen, intro='dialogue:Q02'), thalor], late), None)
    ok(len(probs) == 1 and 'comes after their first line' in probs[0],
       'speaker_registry fails an introduction that lands after the first line (%s)' % probs)
    probs = S.speaker_registry_problems(manifest(
        [dict(queen, importance='recurring', intro='previous:chapter 1 introduced her at the drowned spires'), thalor],
        good_lines), None)
    ok(probs == [], 'speaker_registry accepts a returning character introduced in an earlier chapter (%s)' % probs)
    minor = spk('Dockhand Pell', 'SCV', 'terran', '-', 'minor', 'none')
    probs = S.speaker_registry_problems(manifest([minor],
        [line('M01', 'SCV', 'Dockhand Pell', 'Crane is stuck.'), line('M02', 'SCV', 'Dockhand Pell', 'Try it now.')]), None)
    ok(probs == [], 'speaker_registry exempts a minor extra with two lines from the introduction (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([minor],
        [line('M0%d' % i, 'SCV', 'Dockhand Pell', 'Line %d.' % i) for i in (1, 2, 3)]), None)
    ok(len(probs) == 1 and 'declared minor but speaks 3 lines' in probs[0],
       'speaker_registry fails a minor extra with a third line (%s)' % probs)
    # registry agreement and completeness
    probs = S.speaker_registry_problems(manifest([queen, thalor], good_lines),
                                        brief.replace('race=zerg', 'race=terran'))
    ok(len(probs) == 1 and 'brief SPEAKERS says race=terran' in probs[0],
       'speaker_registry fails when brief registry and speaker() disagree (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([queen, thalor], good_lines), 'TITLE: no registry here\n')
    ok(any('no SPEAKERS registry' in p for p in probs),
       'speaker_registry fails a brief without a SPEAKERS registry (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([spk('Broodmother', 'Queen', 'zerg', 'swarm', 'major',
        'visual:the broodmother rises over the nest in the opening shot', age='ancient', role='broodmother', fx='zerg')],
        [line('Q01', 'Queen', 'Broodmother', 'Executor.')]), None)
    ok(len(probs) == 1 and 'generic' in probs[0],
       'speaker_registry fails a bare role as the subtitle name (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([queen, thalor], [intro_line], silent_nerath=True), None)
    ok(any('declared but never speaks' in p for p in probs),
       'speaker_registry fails a stale registry entry that never speaks (%s)' % probs)
    probs = S.speaker_registry_problems(manifest([queen, thalor], good_lines),
                                        brief + 'SPEAKER_PORTRAIT_OK: Nobody Here :: a reason that belongs to another map entirely\n')
    ok(len(probs) == 1 and 'not a declared speaker' in probs[0],
       'speaker_registry fails an exemption naming a speaker of another map (%s)' % probs)
    # skin variants and custom parents resolve to a race/faction
    ok(S.portrait_race('Adept_Purifier_Collection_') == {'race': 'protoss', 'faction': 'purifier'} and
       S.portrait_race('Baneling_Primal_') == {'race': 'zerg', 'faction': 'primal'} and
       S.portrait_race('VSF_BroodQueen', {'VSF_BroodQueen': 'Queen'}) == {'race': 'zerg'} and
       S.portrait_race('VSF_NoSuchPortrait') is None,
       'portrait_race resolves skin factions and custom parents, unknown stays unknown')
