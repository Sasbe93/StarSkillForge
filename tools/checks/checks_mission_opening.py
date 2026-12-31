"""Story opening, objective arming, preplaced enemy bases and mission test run checks (MIS-SD-05, MIS-SD-06,
MIS-OBJ-03, MIS-BASE-02, MIS-TEST-01). Static only; the mission test run itself is played in game."""
import math, os, re
from checks import check, P, F, TOWNHALLS, WORKERS

STRUCTURES = {'SpawningPool','RoachWarren','HydraliskDen','EvolutionChamber','SpineCrawler','SporeCrawler',
              'CreepTumorBurrowed','Extractor','BanelingNest','InfestationPit','NydusNetwork','UltraliskCavern',
              'Barracks','Factory','Starport','EngineeringBay','Armory','Bunker','MissileTurret','Refinery',
              'Gateway','WarpGate','CyberneticsCore','Forge','PhotonCannon','Assimilator','Stargate','RoboticsFacility',
              'TwilightCouncil','TemplarArchive','DarkShrine','FleetBeacon','RoboticsBay'}
COMBAT = {'Zergling','Roach','Hydralisk','Queen','Baneling','Mutalisk','Corruptor','Infestor','Ultralisk','Ravager',
          'Marine','Marauder','Reaper','Hellion','SiegeTank','Cyclone','Thor','VikingFighter','Banshee','Liberator',
          'Zealot','Stalker','Adept','Sentry','Immortal','Colossus','Phoenix','VoidRay','Carrier','HighTemplar','DarkTemplar'}

def _strings(c):
    raw = c.files.get(r'enUS.SC2Data\LocalizedData\GameStrings.txt', b'').decode('utf-8-sig', 'replace')
    return dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)

def _fns(script):
    return {m.group(1): m.group(2) for m in re.finditer(r'^(?:bool|void|int|fixed|string|text|unit|unitgroup|point|timer|trigger)\s+(\w+)\s*\([^)]*\)\s*\{\n(.*?)^\}', script, re.S | re.M)}

@check('story_opening', ['MIS-SD-05', 'MIS-SD-06'], 'static', kinds=('mission',))
def story_opening(c):
    out = []
    meta = (c.manifest.get('loading_screen') or {}) if isinstance(c.manifest, dict) else {}
    if meta.get('source') not in ('composed', 'custom'):
        out.append(F('story mission loading screen source is %r; a chapter needs a composed or custom story image, not a ranked/minimap presentation (MIS-SD-05)' % meta.get('source')))
    body = _strings(c).get('LoadingScreen/TextBody', '').strip()
    if len(body) < 40:
        out.append(F('story mission loading screen needs chapter TextBody of 40+ characters naming place/conflict/mood, got %d (MIS-SD-05)' % len(body)))
    s = c.script
    init = _fns(s).get('vsf_MissionInit', '')
    fade = init.find('CinematicFade(false, 0.0')
    dialog = init.find('vsf_DifficultyDialog()')
    if fade < 0 or (0 <= dialog < fade):
        out.append(F('screen is not covered black at map init before the difficulty dialog/game view; fade to black first in vsf_MissionInit (MIS-SD-06)'))
    for name, body_fn in _fns(s).items():
        if name.startswith('vsf_Cine_') and 'Wait(' in body_fn and 'c_timeGame' in body_fn:
            out.append(F('cinematic %s waits in game time while the world is paused; use c_timeReal so the scene cannot stall after a line (MIS-SD-06)' % name))
    intro = None
    ms = _fns(s).get('vsf_MissionStart', '')
    m = re.search(r'vsf_PlayCinematic_(\w+)\(\)', ms)
    if m: intro = _fns(s).get('vsf_Cine_' + m.group(1), '')
    if intro:
        lines = intro.splitlines()
        first = next((i for i, l in enumerate(lines) if 'vsf_SayCine(' in l), None)
        if first is not None:
            for l in lines[first + 1:first + 4]:
                w = re.search(r'Wait\(([0-9.]+),', l)
                if w and float(w.group(1)) > 2.0:
                    out.append(F('intro stalls %.1f s right after the first line; keep the next beat within 2 s (MIS-SD-06)' % float(w.group(1))))
                    break
    return out or [P('story loading chapter text, black cover before gameplay, cinematic waits in real time')]

@check('objective_guard', ['MIS-OBJ-03'], 'static', kinds=('mission',))
def objective_guard(c):
    out = []; s = c.script
    for name, body in _fns(s).items():
        for kind in ('Victory', 'Defeat'):
            if 'c_gameOver' + kind not in body: continue
            before = body.split('c_gameOver' + kind)[0]
            guarded = bool(re.search(r'\b\w*(?:Armed|SetupComplete|ObjectivesReady|objReady)\w*\b', before)) \
                or bool(re.search(r'\b\w*(?:Done|Killed|Completed|Destroyed)\w*\s*>=\s*[1-9]', before)) \
                or name.startswith('vsf_Expire_') or bool(re.search(r'(\w+)\s*=\s*TriggerCreate\("%s"\);[^}]*TriggerAddEventTimer\(\1,' % name, s, re.S))
            empty = bool(re.search(r'(?:==\s*0|<=\s*0|<\s*1)', before))
            if empty and not guarded:
                out.append(F('%s can fire %s from an empty remaining-count before targets are registered; arm objectives only after a known non-empty setup and require positive completion (MIS-OBJ-03)' % (name, kind.lower())))
            elif not guarded and not empty:
                out.append(F('%s fires %s without an armed/setup guard or positive completion proof (MIS-OBJ-03)' % (name, kind.lower())))
    return out or [P('victory/defeat guarded by armed objectives and positive completion')]

@check('enemy_bases_preplaced', ['MIS-BASE-02'], 'static', kinds=('mission',))
def enemy_bases_preplaced(c):
    brief = c.brief() or {}
    if brief.get('ENEMY_PREPLACED_OK'):
        return [P('preplaced enemy exception documented: %s' % brief['ENEMY_PREPLACED_OK'][:80])]
    out = []; players = c.manifest.get('players') or []
    humans = {str(p['id']) for p in players if p.get('control') == 'user'}
    for p in players:
        if p.get('control') not in ('computer', 'scripted') or str(p['id']) in humans: continue
        pid = str(p['id']); halls = [u for u in c.units if u['player'] == pid and u['type'] in TOWNHALLS]
        for h in halls:
            near = [u for u in c.units if u['player'] == pid and math.hypot(u['x'] - h['x'], u['y'] - h['y']) <= 18]
            structs = [u for u in near if u['type'] in STRUCTURES]
            combat = [u for u in near if u['type'] in COMBAT]
            workers = [u for u in near if u['type'] in WORKERS]
            if len(structs) < 3 or len(combat) < 4 or len(workers) < 6:
                out.append(F('enemy base P%s %s at %.0f,%.0f is not campaign-challenging in the editor: %d extra structures (need 3), %d defenders (need 4), %d workers (need 6); preplace economy, production/tech, static defence and defenders, or document ENEMY_PREPLACED_OK with a cinematic reason (MIS-BASE-02)'
                             % (pid, h['type'], h['x'], h['y'], len(structs), len(combat), len(workers))))
    return out or [P('enemy bases preplaced with structures, defenders and workers')]

@check('mission_test_run', ['MIS-TEST-01'], 'static', scope='delivery', kinds=('mission',))
def mission_test_run(c):
    brief = c.brief() or {}; spec = brief.get('MISSION_TEST_RUN', '')
    if not spec:
        return [F('brief lacks MISSION_TEST_RUN: <test map file> :: <what it proves> (MIS-TEST-01)')]
    parts = [p.strip() for p in spec.split('::')]
    if len(parts) < 2 or len(parts[1]) < 60:
        return [F('MISSION_TEST_RUN must name the test map and state its purpose in 60+ characters (MIS-TEST-01)')]
    purpose = parts[1].lower(); missing = [k for k in ('opening', 'do-nothing', 'objective', 'victory', 'defeat') if k not in purpose]
    if missing:
        return [F('MISSION_TEST_RUN purpose does not cover: %s (MIS-TEST-01)' % ', '.join(missing))]
    path = parts[0] if os.path.isabs(parts[0]) else os.path.join(c.dir, parts[0])
    if not os.path.exists(path):
        return [F('mission test run map %s not found beside the mission; it must run on the mission map itself (MIS-TEST-01)' % parts[0])]
    return [P('mission test run on the mission map: %s' % parts[0])]
