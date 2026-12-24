import re
"""Known-bad mutations for the safety, speaker and remake checks (checks_safety.py; playtest feedback)."""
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
        'WARN: 3 vespene geysers (incl. Rich) in player main base without MAIN_BASE_RESOURCES': ('main_base_resources', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: (lambda m: t.replace('</PlacedObjects>', '<ObjectUnit Id="99993" UnitType="VespeneGeyser" Position="%.1f,%.1f,0"/><ObjectUnit Id="99994" UnitType="VespeneGeyser" Position="%.1f,%.1f,0"/><ObjectUnit Id="99995" UnitType="RichVespeneGeyser" Position="%.1f,%.1f,0"/></PlacedObjects>' % (float(m.group(1))+6, float(m.group(2)), float(m.group(1))-6, float(m.group(2)), float(m.group(1)), float(m.group(2))+6)))(re.search(r'UnitType="(?:StartLocation|Nexus|CommandCenter|Hatchery)"[^>]*Position="(-?[\d.]+),(-?[\d.]+)', t) or re.search(r'Position="(-?[\d.]+),(-?[\d.]+)', t)))),
        'stacked mineral fields at the same coordinates': ('colocated_placements', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: t.replace('</PlacedObjects>', '<ObjectUnit Id="99990" UnitType="MineralField" Position="10,10,0"/><ObjectUnit Id="99991" UnitType="MineralField" Position="10.2,10,0"/></PlacedObjects>'))),
        'hostile Mutalisk with no reachable player anti-air': ('enemy_answers', lambda: rewrite(os.path.join(c, 'Objects'), lambda t: t.replace('UnitType="Nexus"', 'UnitType="Zealot"').replace('</PlacedObjects>', '<ObjectUnit Id="99992" Player="2" UnitType="Mutalisk" Position="30,30,0"/></PlacedObjects>'))),
        'objective completed followed by silent 35 s Wait': ('dead_pauses', lambda: rewrite(S, lambda t: t + '\nvoid vsf_DeadPauseFixture() { ObjectiveSetState(1, c_objectiveStateCompleted); Wait(35.0, c_timeGame); }\n')),
        'Dark Shrine clone left Unpowered (Long Dusk rift gate, playtest feedback)': ('custom_power', man(lambda d: d.setdefault('custom', []).append(
            {'kind': 'unit', 'id': 'VSF_FixtureShrine', 'parent': 'DarkShrine', 'removed_behaviors': [], 'stats': 'life, armour, weapons, speed, cost, abilities'}))),
    }
