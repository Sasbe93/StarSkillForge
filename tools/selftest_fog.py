#!/usr/bin/env python3
"""Selftest: campaign black-mask fog (MIS-FOG-01) known-bad/known-good."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'checks')); sys.path.insert(0, os.path.join(HERE, 'lib'))
import checks_fog as R
from sc2forge import mapinfo

def files(fog):
    m = mapinfo.new(64, 64, [8, 8, 56, 56], 'Aiur', [{'id': 1, 'control': 'user'}], fog=fog)
    return {'MapInfo': mapinfo.write(m)}
GOOD = ('void vsf_MissionInit () {\n'
        '    CinematicFade(false, 0.0, c_fadeStyleNormal, ColorWithAlpha(0.0,0.0,0.0,0.0), 0.0, true);\n'
        '    vsf_DifficultyDialog();\n}\n'
        'void vsf_MainSpoilerApply () {\n    VisRevealArea(1, RegionEntireMap(), 0.0, false);\n}\n')
def fails(f, s):
    return [m for st, m in R.fog_findings(f, s) if st == 'FAIL']
def run_tests(ok):
    cases = [
        ('black fog + black opening good', not fails(files('Black'), GOOD)),
        ('black-no-unhide fog good', not fails(files('BlackNoUnhide'), GOOD)),
        ('dark fog bad (playtest regression)', any('not black mask' in m for m in fails(files('Dark'), GOOD))),
        ('grey fog bad', any('not black mask' in m for m in fails(files('Grey'), GOOD))),
        ('missing MapInfo bad', bool(fails({}, GOOD))),
        ('no black opening cover bad', any('open all black' in m for m in fails(files('Black'), 'void vsf_MissionInit () {\n    vsf_DifficultyDialog();\n}\n'))),
        ('whole-map reveal bad', any('entire map' in m for m in fails(files('Black'), GOOD + 'void x () { VisRevealArea(1, RegionEntireMap(), 0.0, false); }\n'))),
        ('mask disable bad', any('disables mask/fog' in m for m in fails(files('Black'), GOOD + 'void x () { VisEnable(c_visTypeMask, false); }\n'))),
    ]
    # MIS-DUR-01 duration evidence: range text alone must not pass.
    man = {'size': [128, 128]}
    script = 'UnitIssueOrder(u, Order(AbilityCommand("PulseScan", 0))); '
    script += 'BlinkTech; vsf_FlankWave();'
    good_brief = ('ESTIMATED_DURATION: 22-28 min :: escort route\n'
                  'MAP_SIZE: 128x128\n'
                  'DURATION_EVIDENCE: route_units=540 objective_speed=1.0 travel_min=9 '
                  'event_min=6 combat_min=9\n'
                  'ABILITY_EVENTS: PulseScan :: reveals burrowed ambushers at checkpoints; '
                  'Blink :: crosses the broken bridge under fire; '
                  'FlankWaves marker=vsf_FlankWave :: timed flank waves pressure the escort')
    def dfails(brief, manifest=man, scr=script):
        return [m for st, m in R.duration_findings(brief, manifest, scr) if st == 'FAIL']
    cases += [
        ('duration evidence good', not dfails(good_brief)),
        ('duration hold_min variant good', not dfails(good_brief.replace('event_min=6', 'hold_min=6'))),
        ('duration range-only claim bad (playtest regression)',
         any('DURATION_EVIDENCE' in m for m in dfails('ESTIMATED_DURATION: 22-28 min :: route'))),
        ('duration missing bad', bool(dfails(''))),
        ('duration short range bad', any('below the campaign norm' in m for m in dfails(
            good_brief.replace('22-28', '8-10')))),
        ('duration components sum below 20 bad', any('sum to 12.0 min, below' in m for m in dfails(
            good_brief.replace('travel_min=9 event_min=6 combat_min=9',
                               'travel_min=3 event_min=4 combat_min=5')
                      .replace('route_units=540', 'route_units=180')))),
        ('duration components outside declared range bad', any('outside the declared' in m
            for m in dfails(good_brief.replace('combat_min=9', 'combat_min=2')))),
        ('duration travel inconsistent with route/speed bad', any('inconsistent' in m
            for m in dfails(good_brief.replace('route_units=540', 'route_units=180')))),
        ('duration fictional slow speed bad', any('fictional speed' in m for m in dfails(
            good_brief.replace('objective_speed=1.0', 'objective_speed=0.1')))),
        ('duration map size mismatch bad', any('does not match the manifest' in m
            for m in dfails(good_brief.replace('MAP_SIZE: 128x128', 'MAP_SIZE: 256x256')))),
        ('duration map size missing bad', any('no MAP_SIZE' in m for m in dfails(
            good_brief.replace('MAP_SIZE: 128x128\n', '')))),
        ('duration manifest size missing bad', any('manifest carries no size' in m
            for m in dfails(good_brief, manifest={}))),
        ('duration ability events missing bad', any('no ABILITY_EVENTS' in m for m in dfails(
            good_brief.split('ABILITY_EVENTS')[0]))),
        ('duration ability events only two bad', any('only 2 distinct' in m for m in dfails(
            good_brief.replace('; FlankWaves marker=vsf_FlankWave :: timed flank waves pressure the escort', '')))),
        ('duration ability events duplicate bad', any('repeats PulseScan' in m for m in dfails(
            good_brief.replace('Blink :: crosses', 'PulseScan :: crosses')))),
        ('duration ability event not in script bad', any('not traceable in the script' in m
            for m in dfails(good_brief, scr='PulseScan Blink'))),
        ('duration ability event without purpose bad', any('event purpose' in m for m in dfails(
            good_brief.replace('PulseScan :: reveals burrowed ambushers at checkpoints', 'PulseScan')))),
        ('duration long with exception good', not dfails(
            good_brief.replace('22-28', '30-36').replace('combat_min=9', 'combat_min=17')
            + '\nDURATION_EXCEPTION: finale mission with three full phases by design')),
        ('duration long without exception bad', any('exceeds the campaign norm' in m
            for m in dfails(good_brief.replace('22-28', '30-36')
                            .replace('combat_min=9', 'combat_min=17')))),
        # End-to-end wiring: mission_duration reads brief+manifest+script from ctx,
        # falling back to the MapInfo size when the manifest carries none.
        ('duration check wiring good', not [m for st, m in R.mission_duration(
            type('C', (), {'manifest': {}, 'mi': {'width': 128, 'height': 128},
                           'script': script,
                           'text': lambda self, name: good_brief})()) if st == 'FAIL']),
        ('duration check wiring range-only bad', bool([m for st, m in R.mission_duration(
            type('C', (), {'manifest': {'size': [128, 128]},
                           'mi': {'width': 128, 'height': 128}, 'script': script,
                           'text': lambda self, name: 'ESTIMATED_DURATION: 22-28 min'})())
            if st == 'FAIL'])),
        ('tech unresearched blink bad', bool([m for st, m in R.tech_availability_findings('<Objects><Unit Player="1" UnitType="Stalker"/></Objects>', '', '') if st == 'FAIL'])),
        ('tech granted blink good', not [m for st, m in R.tech_availability_findings('<Objects><Unit Player="1" UnitType="Stalker"/></Objects>', 'TechTreeUpgradeAddLevel(1, "BlinkTech", 1);', '') if st == 'FAIL']),
    ]
    import io
    from PIL import Image
    def tga(colors):
        im=Image.new('RGB',(100,100))
        px=[]
        for c,n in colors: px += [c]*n
        im.putdata(px[:10000]); b=io.BytesIO(); im.save(b,format='TGA'); return {'Minimap.tga':b.getvalue()}
    flat=tga([((104,116,78),9000),((24,48,84),1000)])
    varied=tga([((72,104,58),2500),((178,170,146),1500),((82,62,42),1200),((146,116,78),1000),((132,146,150),900),((104,116,128),800),((190,164,112),700),((92,62,96),600),((24,48,84),800)])
    cases += [
        ('minimap flat sheet bad', any('flat terrain sheet' in m for m in [x for st,x in R.minimap_readability_findings(flat,224) if st=='FAIL'])),
        ('minimap varied terrain good', not [x for st,x in R.minimap_readability_findings(varied,224) if st=='FAIL']),
        ('minimap missing bad', bool([x for st,x in R.minimap_readability_findings({},224) if st=='FAIL'])),
    ]
    for name, cond in cases:
        ok(cond, 'fog: %s' % name)
    return all(c for _, c in cases)
def main():
    results = []
    run_tests(lambda cond, msg: results.append((cond, msg)) or print(('PASS ' if cond else 'FAIL ') + msg))
    bad = [m for c, m in results if not c]
    print('selftest_fog: %d FAIL of %d' % (len(bad), len(results)))
    return 1 if bad else 0
if __name__ == '__main__':
    sys.exit(main())
