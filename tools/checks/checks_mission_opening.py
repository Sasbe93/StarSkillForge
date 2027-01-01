"""Story opening, objective arming, preplaced enemy bases, readable places and mission test run checks
(MIS-SD-05, MIS-SD-06, MIS-OBJ-03, MIS-BASE-02, GEN-DOOD-04, MIS-TEST-01). Static only; the mission
test run itself is played in game."""
import collections, math, os, re, subprocess, tempfile
from checks import check, P, F, TOWNHALLS, WORKERS, galaxy_illegal_escapes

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
    say = _fns(s).get('vsf_SayFrom', '')
    if say and ('vsf_HidePortraits' not in say or 'TransmissionClearAll' not in say):
        out.append(F('vsf_SayFrom cleanup hides only the portrait id; the cinematic portrait frame stays standing at the left edge in normal play - clear transmissions and hide every cinematic portrait position when the dialogue queue empties, then hide again after a short wait so a restore/transmission re-show cannot leave it standing (MIS-SD-02)'))
    if say and 'PortraitWaitForLoad(' in say:
        out.append(F('speech path vsf_SayFrom waits unbounded in PortraitWaitForLoad: a portrait that never finishes loading stalls the cinematic (intro ends only on manual skip) with the portrait standing - drop it and end every line with a bounded c_timeReal wait (MIS-SD-06)'))
    if say and ('c_timeGame' in say or 'TransmissionWait(' in say):
        out.append(F('speech path vsf_SayFrom waits in game time or unbounded TransmissionWait while a cinematic pauses the world; the intro then ends only on a manual skip - use bounded c_timeReal waits so every cinematic ends by itself (MIS-SD-06)'))
    brief = c.brief() or {}
    if brief and not re.search(r'generated|custom art|composed art', brief.get('LOADING_ART', ''), re.I):
        out.append(F('brief LOADING_ART must declare generated/custom chapter art showing the campaign characters, place and objective like a Blizzard per-mission loading screen; code-drawn shapes/gradients are not loading art (MIS-SD-05)'))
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
            guarded = bool(re.search(r'\b\w*(?:Armed|SetupComplete|ObjectivesReady|objReady|won|Won|victoryPending|VictoryPending)\w*\b', before)) \
                or bool(re.search(r'\b\w*(?:Done|Killed|Completed|Destroyed)\w*\s*>=\s*[1-9]', before)) \
                or name.startswith('vsf_Expire_') or bool(re.search(r'(\w+)\s*=\s*TriggerCreate\("%s"\);[^}]*TriggerAddEventTimer\(\1,' % name, s, re.S))
            empty = bool(re.search(r'(?:==\s*0|<=\s*0|<\s*1)', before))
            if empty and not guarded:
                out.append(F('%s can fire %s from an empty remaining-count before targets are registered; arm objectives only after a known non-empty setup and require positive completion (MIS-OBJ-03)' % (name, kind.lower())))
            elif not guarded and not empty:
                out.append(F('%s fires %s without an armed/setup guard or positive completion proof (MIS-OBJ-03)' % (name, kind.lower())))
    # Objective identity (MIS-OBJ-03): counting targets by unit type alone miscounts when the
    # same type also stands as non-objective content (base static defence, waves): arming then
    # fails and victory stays unreachable while those units live. Count the placed objective
    # units by identity (position/unit set/dedicated type), one set for arming/counter/victory.
    # Position re-identification at death time miscounts movable/uprootable targets: they die
    # away from their spawn point, the kill is never counted and manual victory never fires,
    # although a test run killing them in place passes. Register the placed unit set at setup.
    for name, body in _fns(s).items():
        if re.search(r'IsObjective|ObjectiveUnit', name) and 'DistanceBetweenPoints' in body:
            out.append(F('%s re-identifies objective targets by spawn position; movable targets die elsewhere and victory never fires in manual play - capture the placed objective unit set at setup and count that set by identity (MIS-OBJ-03)' % name))
    if not re.search(r'IsObjective|Objective\w*Left|objectiveUnits|ObjectiveUnit', s):
        for typ, pid in re.findall(r'UnitGroup\(\s*"(\w+)"\s*,\s*(\d+)\s*,\s*RegionEntireMap', s):
            placed = sum(1 for u in c.units if u['type'] == typ and u['player'] == pid)
            nums = [int(n) for n in re.findall(r'(?:Killed|killed|Destroyed|destroyed)\w*\s*>=\s*(\d+)', s)]
            nums += [int(n) for n in re.findall(r'c_unitCountAlive\)\s*==\s*(\d+)', s)]
            if nums and placed > max(nums):
                out.append(F('objective targets counted by unit type alone: %d %s placed for player %s but the objective expects %d; same-type non-objective units inflate the count, arming fails and victory is unreachable - count the placed objective units by identity (position/unit set/dedicated type) for arming, counter and victory (MIS-OBJ-03)' % (placed, typ, pid, max(nums))))
                break
    return out or [P('victory/defeat guarded by armed objectives and positive completion, targets counted by identity')]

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

POWERED = {'Gateway','WarpGate','CyberneticsCore','Forge','PhotonCannon','ShieldBattery','Stargate',
           'RoboticsFacility','TwilightCouncil','TemplarArchive','DarkShrine','FleetBeacon','RoboticsBay'}

@check('powered_start', ['MIS-TECH-04'], 'static', kinds=('mission',))
def powered_start(c):
    """Preplaced Protoss buildings that need power stand inside a placed pylon field (radius 6.5);
    a start Gateway just outside the field is unpowered at minute one."""
    out = []
    pylons = {}
    for u in c.units:
        if u['type'] == 'Pylon': pylons.setdefault(str(u['player']), []).append(u)
    for u in c.units:
        if u['type'] not in POWERED: continue
        ps = pylons.get(str(u['player']), [])
        if not ps: continue
        d = min(math.hypot(u['x'] - p['x'], u['y'] - p['y']) for p in ps)
        if d > 6.5:
            out.append(F('preplaced %s at %.1f,%.1f is %.1f from the nearest own pylon, outside its power field; move it or the pylon so the start building is powered (MIS-TECH-04)' % (u['type'], u['x'], u['y'], d)))
    return out or [P('preplaced powered buildings inside a pylon field')]

@check('place_readability', ['GEN-DOOD-04'], 'static', kinds=('mission',))
def place_readability(c):
    """Readable places, not doodad mush: a mission with many doodads uses at least 28 types (Blizzard
    campaign p10) and no single type dominates; a delivered brief names at least five places."""
    ds = getattr(c, 'doodads', []) or []
    if len(ds) < 150:
        return [P('%d doodads, place readability not measured' % len(ds))]
    cnt = collections.Counter(d['type'] for d in ds); top, tk = cnt.most_common(1)[0]
    out = []
    if len(cnt) < 28:
        out.append(F('only %d doodad types for %d doodads (need 28+, Blizzard campaign p10): the same few props everywhere read as mush, not as places; compose named places from many fitting types (GEN-DOOD-04)' % (len(cnt), len(ds))))
    if tk > 0.25 * len(ds):
        out.append(F('doodad type %s is %.0f %% of all doodads (limit 25 %%): one repeated prop dominates every place (GEN-DOOD-04)' % (top, 100.0 * tk / len(ds))))
    # Landmarks are singular, not scatter (GEN-DOOD-04): shrines/statues/pillars/columns/walls/
    # gates/spires repeated dozens of times read as monolith/ruin piles however many types mix,
    # and solid props on walkable ground paint editor-visible no-pathing patches.
    landmark = {t: n for t, n in cnt.items() if re.search(r'Shrine|Statue|Pillar|Column|Wall|GatePiece|Monolith|HexColumns|Spire|Archway', t)}
    lm_total = sum(landmark.values())
    if landmark and max(landmark.values()) > 12:
        lt = max(landmark, key=landmark.get)
        out.append(F('landmark doodad %s placed %d times (limit 12): shrines, statues, pillars, walls and gates are singular composed landmarks, not a scatter family - repeating one reads as a monolith/ruin pile; compose one landmark per named place and dress it with small/flat props (GEN-DOOD-04)' % (lt, landmark[lt])))
    if lm_total > max(24, 0.06 * len(ds)):
        out.append(F('%d landmark doodads (shrines/statues/pillars/columns/walls/gates/spires, limit %d): landmark piles are not places; keep one composed landmark per named place, routes and bases clear with flat markers only (GEN-DOOD-04)' % (lm_total, max(24, int(0.06 * len(ds))))))
    brief = c.brief() or {}
    # Pile cap counts inside the playable bounds: outside scenery is budgeted separately
    # by GEN-EDGE-02 (rich dressing required), so counting it here would punish exactly
    # the outside richness that rule demands. Without bounds data every doodad counts.
    play = (getattr(c, 'mi', None) or {}).get('playable')
    if play and all('x' in d and 'y' in d for d in ds):
        inside = sum(1 for d in ds if play[0] <= d['x'] <= play[2] and play[1] <= d['y'] <= play[3])
    else:
        inside = len(ds)
    if inside > 650:
        out.append(F('%d doodads inside the playable bounds is pile density, not composed places (limit 650; outside scenery is budgeted by GEN-EDGE-02): cut scattered props, keep sparse place-specific families and clear routes/bases (GEN-DOOD-04)' % inside))
    if brief:
        places = [p.strip() for p in re.split(r'[;,]', brief.get('PLACES', '')) if len(p.strip()) >= 4]
        if len(places) < 5:
            out.append(F('brief PLACES names %d places (need 5+ named places with landmark/route/base identity, e.g. shore, corridor, nest): terrain must read as places, not scattered decoration (GEN-DOOD-04)' % len(places)))
    # Expansion budget (GEN-DOOD-04): every free mineral cluster reads as an expansion the
    # player expects to take or fight over; clusters beyond the brief's declared EXPANSIONS
    # (default 2: one per side) are empty map filler.
    minerals = [u for u in c.units if 'Mineral' in u['type']]
    halls = [u for u in c.units if u['type'] in TOWNHALLS]
    clusters = []
    for u in minerals:
        if not any(math.hypot(u['x'] - cx, u['y'] - cy) <= 12 for cx, cy in clusters):
            clusters.append((u['x'], u['y']))
    free = [cl for cl in clusters if not any(math.hypot(cl[0] - h['x'], cl[1] - h['y']) <= 14 for h in halls)]
    declared = 2
    m_exp = re.match(r'\s*(\d+)', brief.get('EXPANSIONS', '')) if brief else None
    if m_exp: declared = int(m_exp.group(1))
    if len(free) > declared:
        out.append(F('%d free expansion clusters but brief EXPANSIONS declares %d: empty expansions with no base or fight read as filler - remove clusters or declare and design each expansion (GEN-DOOD-04)' % (len(free), declared)))
    return out or [P('%d doodad types, top type %s %.0f %%, named places declared' % (len(cnt), top, 100.0 * tk / len(ds)))]


def _galaxy_errors(script):
    """Compile a test artifact script with the same Galaxy checker as the mission map (MIS-TEST-01).
    Marker strings in a script that does not compile prove nothing: in game the whole script never runs."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    plax = os.environ.get('VSF_PLAXTONY') or os.path.join(root, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    libs = os.environ.get('VSF_TRIGGERLIBS') or os.path.join(root, 'external', 'TriggerLibs')
    if not (os.path.isdir(plax) and os.path.isdir(libs)):
        return ['Galaxy checker not installed']
    with tempfile.NamedTemporaryFile('w', suffix='.galaxy', delete=False) as t:
        t.write(script); name = t.name
    try:
        r = subprocess.run(['node', os.path.join(root, 'tools', 'checks', 'galaxy', 'gcheck.js'), plax, libs, name],
                           capture_output=True, text=True, timeout=300)
    finally:
        os.unlink(name)
    errs = [l for l in r.stdout.splitlines() if ' ERROR ' in l]
    if r.returncode != 0 or errs:
        return errs[:6] or [r.stderr[-300:]]
    return []

@check('mission_test_run', ['MIS-TEST-01'], 'static', scope='delivery', kinds=('mission',))
def mission_test_run(c):
    brief = c.brief() or {}; spec = brief.get('MISSION_TEST_RUN', '')
    if not spec:
        return [F('brief lacks MISSION_TEST_RUN: <test map file> :: <what it proves> (MIS-TEST-01)')]
    parts = [p.strip() for p in spec.split('::')]
    if len(parts) < 2 or len(parts[1]) < 60:
        return [F('MISSION_TEST_RUN must name the test map and state its purpose in 60+ characters (MIS-TEST-01)')]
    purpose = parts[1].lower()
    missing = [k for k in ('automated', 'opening', 'do-nothing', 'objective', 'event', 'dialogue', 'victory', 'defeat') if k not in purpose]
    if missing:
        return [F('MISSION_TEST_RUN purpose does not cover: %s; a MainRun drives the whole mission automatically (MIS-TEST-01)' % ', '.join(missing))]
    path = parts[0] if os.path.isabs(parts[0]) else os.path.join(c.dir, parts[0])
    if not os.path.exists(path):
        return [F('mission test run map %s not found beside the mission; it must run on the mission map itself (MIS-TEST-01)' % parts[0])]
    try:
        from sc2forge import reader
        script = reader.read_map(path).files.get('MapScript.galaxy', b'').decode('utf-8', 'replace')
        if not script: raise ValueError('no MapScript.galaxy')
    except Exception as e:
        return [F('mission test run map %s cannot be read as a map archive: %s (MIS-TEST-01)' % (parts[0], e))]
    out = []
    if 'vsf_MainRun' not in script:
        out.append(F('test map has no vsf_MainRun: the MainRun must drive quests, events, dialogue and victory automatically, not wait for the player (MIS-TEST-01)'))
    if re.search(r'TriggerAddEventChatMessage\([^)]*testrun', script, re.I):
        out.append(F('MainRun starts from a chat command; it must start automatically after the opening with no manual step (MIS-TEST-01)'))
    for marker in ('MAINRUN PASS', 'MAINRUN FAIL', 'BankSave'):
        if marker not in script:
            out.append(F('MainRun script lacks %s: every stage logs PASS/FAIL on screen and to a bank file (MIS-TEST-01)' % marker))
    stages = [s for s in ('opening', 'do-nothing', 'objective', 'event', 'dialogue', 'wave', 'victory')
              if ('mainrun stage ' + s) in script.lower() or ('vsf_mainstage("' + s + '"') in script.lower()]
    if len(stages) < 6:
        out.append(F('MainRun covers only stages %s; it must drive opening, do-nothing, objective, event, dialogue, wave (where the mission has waves) and victory stages (MIS-TEST-01)' % (', '.join(stages) or 'none')))
    # Spoiler/MainRun setup must run at MAP INIT, before the difficulty dialog:
    # setup inside MissionStart (after the difficulty pick) meant a pick path
    # that never fired left no black cover, no MainRun, no cinematic and no
    # objectives - the whole script looked dead in game (MIS-TEST-01).
    init_body = _fns(script).get('vsf_MissionInit', '')
    _sp = [i for i in (init_body.find('vsf_MainSpoilerSetup()'), init_body.find('vsf_SetSpoilerSuppress(true)')) if i >= 0]
    spoiler_at = min(_sp) if _sp else -1
    dialog_at = init_body.find('vsf_DifficultyDialog()')
    if spoiler_at < 0 or (0 <= dialog_at < spoiler_at):
        out.append(F('spoiler/MainRun setup does not run at map init before the difficulty dialog: anti-spoiler black cover and MainRun autostart must not depend on the difficulty pick (setup inside MissionStart = no spoiler protection and a dead-looking TestRun when the pick path never fires) (MIS-TEST-01)'))
    if 'vsf_StartWatchdog' not in script:
        out.append(F('no mission-start watchdog: objectives/cinematic/MainRun must start even if the difficulty pick/timeout path never fires (MIS-TEST-01)'))
    for _ln, _esc in galaxy_illegal_escapes(script)[:4]:
        out.append(F('TestRun MapScript.galaxy illegal escape sequence %s at line %d: script load fails in game, '
                     'so no init/spoiler/MainRun; double backslashes in asset paths or use forward slashes (MIS-TEST-01)' % (_esc, _ln)))
    # The delivered TestRun script itself must Galaxy-compile (plaxtony), not
    # only the mission script: a compile error means no init, no spoiler, no
    # MainRun in game while every marker-string check stays green.
    _root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
    _plax = os.environ.get('VSF_PLAXTONY') or os.path.join(_root, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    _libs = os.environ.get('VSF_TRIGGERLIBS') or os.path.join(_root, 'external', 'TriggerLibs')
    if os.path.isdir(_plax) and os.path.isdir(_libs):
        with tempfile.NamedTemporaryFile('w', suffix='.galaxy', delete=False) as _t:
            _t.write(script); _tn = _t.name
        try:
            _r = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'galaxy', 'gcheck.js'), _plax, _libs, _tn],
                                capture_output=True, text=True, timeout=300)
            _errs = [l for l in _r.stdout.splitlines() if ' ERROR ' in l]
            if _r.returncode or _errs:
                out.append(F('TestRun MapScript.galaxy does not Galaxy-compile: %s (MIS-TEST-01)' % ('; '.join(_errs[:4]) or _r.stderr[-200:])))
        finally:
            os.unlink(_tn)
    started = bool(re.search(r'TriggerExecute\s*\(\s*TriggerCreate\s*\(\s*"vsf_MainRun"', script)) or \
        bool(re.search(r'(\w+)\s*=\s*TriggerCreate\s*\(\s*"vsf_MainRun"\s*\)\s*;[^}]*TriggerExecute\s*\(\s*\1\b', script, re.S))
    if not started:
        out.append(F('vsf_MainRun is defined but never started from map init/mission start (no TriggerCreate + TriggerExecute): a MainRun that never runs is a normal controllable mission (MIS-TEST-01)'))
    if not re.search(r'(?:libNtve_gf_)?CinematicMode\s*\(\s*true', script) and \
            not ('CameraLockInput' in script and 'UnitClearSelection' in script):
        out.append(F('MainRun does not block player input (no CinematicMode(true, ...) or camera-lock plus selection-clear lock): a controllable normal mission is not an automated test run, and the lock must not block the -spoiler chat command (MIS-TEST-01)'))
    # Spoiler protection: black by default; the bare -spoiler chat command alone
    # toggles sight (first use reveals, second re-hides). Argument forms of the
    # command are not accepted or documented anywhere in the test script.
    if re.search(r'-spoiler[ \t]+(?:on|off)\b', script):
        out.append(F('MainRun registers or documents an argument form of the -spoiler command: only the bare -spoiler toggle is accepted - first use reveals the mission, typing it again returns to black (MIS-TEST-01)'))
    if not re.search(r'TriggerAddEventChatMessage\([^)]*"-spoiler"\s*,\s*true\s*\)', script):
        out.append(F('MainRun has no exact-match "-spoiler" chat handler: a campaign test run stays black by default and the bare -spoiler command toggles sight (MIS-TEST-01)'))
    fns = _fns(script)
    spoiler_fns = {n: b for n, b in fns.items() if 'spoiler' in n.lower() or 'mainblack' in n.lower()}
    if not any(re.search(r'\b(\w+)\s*=\s*!\s*\1\s*;', b) for b in spoiler_fns.values()):
        out.append(F('-spoiler handler does not flip the spoiler state (no <state> = !<state> assignment): the same bare command must reveal on first use and re-hide on second use, not set one fixed state (MIS-TEST-01)'))
    if re.search(r'bool\s+vsf_spoilerOn\s*=\s*true', script):
        out.append(F('spoiler state defaults to revealed (vsf_spoilerOn = true): the MainRun screen must stay black by default until the first -spoiler (MIS-TEST-01)'))
    if not any('CinematicFade(false' in b for b in spoiler_fns.values()):
        out.append(F('MainRun never covers the screen black in its spoiler handling: the automated run (intro included) must not spoil places, events or objectives (MIS-TEST-01)'))
    if not any('CinematicFade(true' in b for b in spoiler_fns.values()):
        out.append(F('revealing with -spoiler does not fade the screen back in: the toggle must reveal the map, not only register a chat command (MIS-TEST-01)'))
    if not any('while' in b and 'Wait(' in b and 'CinematicFade(false' in b for b in spoiler_fns.values()):
        out.append(F('black cover is not re-applied during the MainRun: a cinematic restore fade-in would uncover the mission mid-run, so a loop must re-cover while spoiler protection is on (MIS-TEST-01)'))
    # Visible current-stage display + real assertions (MIS-TEST-01): a counts-only label or a
    # transient subtitle does not tell the tester what is being tested right now.
    stage_calls = re.findall(r'vsf_MainStage\s*\(\s*"([a-z-]+)"', script)
    if len(set(stage_calls) & {'opening','do-nothing','objective','event','dialogue','wave','victory'}) < 6:
        out.append(F('MainRun does not show the current stage persistently: call vsf_MainStage("<stage>", "<what it proves>") before each stage so the dialog over the black screen names what is being tested now, not only PASS/FAIL totals (MIS-TEST-01)'))
    stage_fn = _fns(script).get('vsf_MainStage', '')
    if 'DialogControlSetPropertyAsText' not in stage_fn or 'MAINRUN STAGE' not in stage_fn:
        out.append(F('vsf_MainStage does not write "MAINRUN STAGE ..." into a dialog control: subtitle messages under the black fade are not a visible stage display (MIS-TEST-01)'))
    if re.search(r'\w*MainLog\s*\([^,]+,\s*true\s*,', script):
        out.append(F('a MainRun stage logs PASS with a literal true: every stage must assert measured state (units, counters, objective state, movement), never a constant (MIS-TEST-01)'))
    if not re.search(r'while[^}]*vsf_MainStage\s*\(\s*"do-nothing"', script, re.S):
        out.append(F('do-nothing phase shows no progress: update the stage display inside the wait loop (countdown/remaining) so a long wait does not read as nothing being tested (MIS-TEST-01)'))
    # Fluid stage-drive + complete log (MIS-TEST-01): events/waves/objective steps are driven
    # immediately in sequence, not in mission real time; repeated stages keep unique bank keys;
    # the visible log location is the .SC2Bank file path, not only the bank name.
    main_fn = _fns(script).get('vsf_MainRun', '')
    long_waits = [float(w) for w in re.findall(r'Wait\(([0-9.]+),', main_fn) if float(w) > 10.0]
    if long_waits:
        out.append(F('MainRun waits %.0f s in one stage: stage-drive fluidly - trigger events, waves and objective steps immediately, compress do-nothing/travel/timers (drive, teleport or fast-forward) and keep every MainRun wait at 10 s or less so every stage reaches the log (MIS-TEST-01)' % max(long_waits)))
    if re.search(r'BankValueSetFromString\([^,]+,\s*"[^"]+",\s*(?:stage|name)\s*,', script):
        out.append(F('MainRun bank key is the bare stage name: repeated stages (objective 1-3, event, wave) overwrite each other and log lines are lost - use a unique sequence key per stage instance, cleared at start and saved incrementally (MIS-TEST-01)'))
    if not re.search(r'BankValueSetFromString\([^;]*(?:Seq|seq|Index|index|Counter|counter)', script):
        out.append(F('MainRun bank log has no unique sequence key: every stage instance needs its own key so no PASS/FAIL line overwrites another (MIS-TEST-01)'))
    if '.SC2Bank' not in script or 'Documents' not in script or 'Banks' not in script:
        out.append(F('MainRun shows only a bank name, not the log location: state <BankName>.SC2Bank under Documents\\StarCraft II\\Accounts\\<account>\\<region>\\Banks\\<author-id>\\ in the stage dialog and delivery notes (MIS-TEST-01)'))
    # No freeze, final-only summary, dialog clear of mission UI (MIS-TEST-01): an unbounded
    # while loop without a Wait or a progressing counter can spin forever (e.g. repeatedly
    # killing the first entry of a unit group while any member is alive) and freeze the run
    # mid-stage; a summary rewritten after every stage then masquerades as a complete result.
    for m in re.finditer(r'while\s*\(', main_fn):
        depth, i = 1, m.end()
        while i < len(main_fn) and depth:
            depth += {'(': 1, ')': -1}.get(main_fn[i], 0); i += 1
        while i < len(main_fn) and main_fn[i] in ' \t\n': i += 1
        if i >= len(main_fn) or main_fn[i] != '{': continue
        depth, i = 1, i + 1
        while i < len(main_fn) and depth:
            depth += {'{': 1, '}': -1}.get(main_fn[i], 0); i += 1
        body = main_fn[m.end():i - 1]
        if 'Wait(' not in body and not re.search(r'\+=|-=|\+\+', body):
            out.append(F('MainRun has an unbounded while loop with no Wait and no progressing counter: it can spin forever and freeze the run mid-stage - iterate by index or bound the loop so every stage reaches the log (MIS-TEST-01)'))
            break
    log_fn = _fns(script).get('vsf_MainLog', '')
    if '"summary"' in log_fn:
        out.append(F('MainRun summary is rewritten after every stage: a stalled run then shows a green-looking summary over partial stages - write the summary once, after the last stage, with true totals over all stages (MIS-TEST-01)'))
    if '"summary"' not in main_fn:
        out.append(F('MainRun never writes a final summary after its last stage: the bank log must end with true PASS/FAIL totals over every stage, objective steps, defeat and victory included (MIS-TEST-01)'))
    for m in re.finditer(r'mainDialog\s*=\s*DialogCreate\(\s*\d+\s*,\s*\d+\s*,\s*c_anchorTop\s*,\s*(-?\d+)\s*,\s*(-?\d+)', script, re.I):
        if int(m.group(2)) < 100:
            out.append(F('MainRun stage dialog is anchored at the top centre over the mission counter panels: place it clear of mission UI (below the counter stack) so stage text and counters do not overlap (MIS-TEST-01)'))
            break
    # Stable MainRun camera (MIS-TEST-01): pans with unset (-1, -1) velocity parameters drift
    # and jump; reset to the default camera once and move instantly or with runtime shot
    # parameters (-1, 10.0) to the stage target.
    if re.search(r'CameraPan\([^;]*,\s*-1(?:\.0)?\s*,\s*-1(?:\.0)?\s*,', main_fn):
        out.append(F('MainRun camera pans with unset (-1, -1) velocity parameters: the view drifts and jumps between stages - reset CameraApplyInfo/CameraInfoDefault once, lock input, and pan instantly or with runtime shot parameters (-1, 10.0) to each stage target (MIS-TEST-01)'))
    if 'CameraPan(' in main_fn and 'CameraInfoDefault' not in script and 'vsf_Shot(' not in main_fn:
        out.append(F('MainRun pans the camera without resetting to the default camera: leftover cinematic distance/pitch/yaw makes the run view unstable and dark - CameraApplyInfo with CameraInfoDefault before the stages (MIS-TEST-01)'))
    if 'PortraitVisible' not in main_fn:
        out.append(F('MainRun never asserts portrait visibility: calling a hide function is not proof the video portrait closed - assert PortraitVisible(...) == false for the cinematic portrait positions after dialogue/cinematic sequences (MIS-TEST-01)'))
    if 'vsf_cineCompleted' not in main_fn.split('vsf_MainLog("opening"')[0]:
        out.append(F('MainRun does not wait for intro completion before its stages: objectives are armed before the cinematic, so an arming-only wait runs portrait/cinematic/custom/attack stages during the paused intro and they fail on a working mission - wait for vsf_cineCompleted && vsf_objArmed in the opening watchdog (MIS-TEST-01)'))
    if not re.search(r'vsf_MainLog\(\s*"cinematic"[^;]*vsf_cineCompleted', main_fn):
        out.append(F('MainRun has no cinematic stage asserting the intro actually completed (vsf_cineCompleted): cinematics can silently vanish after a change while stage markers still pass - log a cinematic PASS/FAIL from measured completion state (MIS-TEST-01)'))
    if not re.search(r'vsf_MainStage\(\s*"manual', main_fn):
        out.append(F('MainRun has no manual-path stage: killing objective targets in place with script kills does not prove manual play - move/morph an objective target away from its spawn point, kill it through unit orders/damage, and assert counter/objective/victory fire (MIS-TEST-01)'))
    # Spoiler-off is source suppression, not only a black fade (MIS-TEST-01): a fade
    # covers the world, but character video portraits, voices and plot/mission text
    # (subtitles, objective/counter panels) render over black. The spoiler handling
    # must switch suppression on/off and the speech path must honor it.
    if not any('vsf_SetSpoilerSuppress' in b for b in spoiler_fns.values()):
        out.append(F('spoiler-off only fades black: character video portraits, voices and plot/mission text still show/hear over the black screen - spoiler handling must call vsf_SetSpoilerSuppress(!spoilerOn) so transmissions are not sent, dialogue/voice channels are muted and objective/counter UI is hidden while spoilers are off (MIS-TEST-01)'))
    say_fn = _fns(script).get('vsf_SayFrom', '')
    if say_fn and 'vsf_spoilerSuppress' not in say_fn:
        out.append(F('vsf_SayFrom ignores spoiler suppression: it sends portrait, voice and subtitle even with spoilers off - return without a transmission while vsf_spoilerSuppress is on (MIS-TEST-01)'))
    # The minimap spoils too (MIS-TEST-01): layout, explored areas and unit dots stay
    # visible over the black fade unless spoiler suppression hides the minimap panel
    # and covers the bottom-left minimap area with the black "?" dialog.
    # Revealing restores sight AND control (MIS-TEST-01): minimap panel back, cover
    # hidden, camera input unlocked so the tester can watch freely; re-hiding re-locks.
    if 'CameraLockInput(1, false)' not in script and 'CameraLockInput(1,false)' not in script:
        out.append(F('TestRun never unlocks camera input: after -spoiler reveals the mission the tester must have camera control (CameraLockInput(1, false) in the reveal handling, re-locked when -spoiler hides it again) (MIS-TEST-01)'))
    _restore = _fns(script).get('vsf_CineRestore', '')
    if _restore and 'c_syncFrameTypeMinimapPanel, true' not in _restore:
        out.append(F('cinematic restore does not re-show the minimap panel: cinematic mode hides every UI frame and restore brings back the pre-cinematic (spoiler-off: minimap hidden) state, so with spoilers revealed the minimap stays invisible after a cinematic - UISetFrameVisible c_syncFrameTypeMinimapPanel true and hide vsf_spoilerMinimapCover in the non-suppressed branch of vsf_CineRestore (MIS-TEST-01)'))
    _apply = _fns(script).get('vsf_MainSpoilerApply', '')
    if _apply and 'c_syncFrameTypeMinimapPanel, true' not in _apply:
        out.append(F('reveal handling does not explicitly restore the minimap panel in vsf_MainSpoilerApply: relying on suppression-off alone leaves the minimap hidden when a cinematic or frame restore intervened - hide the cover and UISetFrameVisible c_syncFrameTypeMinimapPanel true in the revealed branch (MIS-TEST-01)'))
    if 'c_syncFrameTypeMinimapPanel, true' not in script:
        out.append(F('revealing does not restore the minimap panel (UISetFrameVisible c_syncFrameTypeMinimapPanel true): with spoilers revealed the minimap must be visible again (MIS-TEST-01)'))
    for marker in ('vsf_spoilerMinimapCover', 'c_syncFrameTypeMinimapPanel'):
        if marker not in script:
            out.append(F('spoiler-off leaves the minimap visible (test script lacks %s): hide the minimap panel (UISetFrameVisible c_syncFrameTypeMinimapPanel false) and show the black "?" cover dialog vsf_spoilerMinimapCover over the bottom-left minimap area while spoilers are off outside cinematics, restoring both when -spoiler reveals (MIS-TEST-01)' % marker))
    # Real victory proof (MIS-TEST-01): a MainRun that suppresses the mission
    # GameOver and calls GameOver itself at the end proves nothing about manual
    # play. The mission victory condition must fire in mission code (pending/won
    # flag asserted by the victory stage); the MainRun only releases it after
    # the summary/log.
    if 'GameOver(' in main_fn:
        out.append(F('MainRun calls GameOver itself: a self-triggered end proves nothing about the real victory condition in manual play - let the mission victory path fire (objective completed + won/pending flag), assert that flag in the victory stage, write the summary, then release the pending mission victory (MIS-TEST-01)'))
    if not re.search(r'MainLog\(\s*"victory"[^;]*(?:victoryPending|vsf_won|VictoryPending)', main_fn):
        out.append(F('victory stage does not assert the mission victory condition fired (won/victoryPending flag): counting dead targets is not proof the game ends in manual play - assert the mission-owned victory flag before the summary (MIS-TEST-01)'))
    errs = _galaxy_errors(script)
    if errs:
        out.append(F('test map script does not compile, so no MainRun stage, cinematic or bank log can run in game: %s (MIS-TEST-01)' % '; '.join(errs)))
    return out or [P('fully automated MainRun on the mission map: %s (stages %s, script compiles, auto-started, input locked, black by default, bare -spoiler toggles sight)' % (parts[0], ', '.join(stages)))]
