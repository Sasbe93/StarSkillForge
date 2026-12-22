"""Design-coherence checks for StarCraft II maps (GEN-COH-01, GEN-COH-02, MIS-COH-01, MIS-COH-02).

Imported by checks.py so run_all.py and deliver.py run them automatically.
Note: unexplained invulnerable targets are already checked by invulnerable_cue (MIS-INVULN-01) in checks_units.py.
"""
import json
import math
import os
import re

import checks as K
from checks import check, F, W, P

UNIT_FACTS_PATH = os.path.join(K.ROOT, 'tools', 'lib', 'sc2forge', 'data', 'unit_facts.json')
_UF = None


def _unit_facts():
    global _UF
    if _UF is None:
        _UF = json.load(open(UNIT_FACTS_PATH, encoding='utf-8')).get('units', {})
    return _UF


MINERAL_RE = re.compile(r'^(Rich)?MineralField', re.I)
GEYSER_RE = re.compile(r'^(Rich)?VespeneGeyser|SpacePlatformGeyser|ProtossVespeneGeyser|PurifierVespeneGeyser|ShakurasVespeneGeyser', re.I)
GAS_BLD = {'Refinery', 'Extractor', 'Assimilator', 'RefineryRich', 'ExtractorRich', 'AssimilatorRich'}
ADDONS = {'TechLab', 'Reactor', 'BarracksTechLab', 'BarracksReactor', 'FactoryTechLab', 'FactoryReactor', 'StarportTechLab', 'StarportReactor'}

AIR_UNITS = {
    'Banshee', 'Battlecruiser', 'Dropship', 'Liberator', 'LiberatorAG', 'Medivac', 'Raven', 'ScienceVessel',
    'Valkyrie', 'VikingFighter', 'Wraith', 'BroodLord', 'Corruptor', 'Devourer', 'Guardian', 'Mutalisk',
    'Overlord', 'OverlordTransport', 'Overseer', 'QueenClassic', 'Scourge', 'Viper', 'Arbiter', 'Carrier',
    'Corsair', 'Interceptor', 'Mothership', 'MothershipCore', 'Observer', 'Oracle', 'Phoenix', 'Scout',
    'Tempest', 'VoidRay', 'WarpPrism', 'WarpPrismPhasing',
}
INNATE_CLOAK = {'DarkTemplar', 'DarkTemplarShakuras', 'LurkerBurrowed', 'Observer', 'WidowMineBurrowed', 'SwarmHostBurrowed'}
ANTI_AIR_UNITS = {
    'Marine', 'Ghost', 'Goliath', 'Cyclone', 'WidowMine', 'Thor', 'ThorAP', 'VikingFighter', 'Banshee',
    'Liberator', 'Battlecruiser', 'MissileTurret', 'Wraith', 'Valkyrie', 'Bunker',
    'Hydralisk', 'Queen', 'Mutalisk', 'Corruptor', 'Scourge', 'Devourer', 'SporeCrawler', 'Infestor', 'Viper',
    'Stalker', 'Sentry', 'HighTemplar', 'Archon', 'Phoenix', 'VoidRay', 'Carrier', 'Tempest', 'Mothership',
    'Scout', 'Corsair', 'PhotonCannon',
}
DETECTORS = {'MissileTurret', 'OrbitalCommand', 'Raven', 'ScienceVessel', 'Overseer', 'SporeCrawler', 'Observer', 'PhotonCannon'}
# Base production buildings that imply reachable anti-air / detector tech in a base mission
AA_TECH_BLD = {'CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Barracks', 'Hatchery', 'Lair', 'Hive', 'SpawningPool', 'Nexus', 'Gateway', 'WarpGate'}
DET_TECH_BLD = {'CommandCenter', 'OrbitalCommand', 'EngineeringBay', 'Hatchery', 'Lair', 'Hive', 'EvolutionChamber', 'Nexus', 'Forge', 'RoboticsFacility'}

SKIP_UNIT_TYPES = {'Point', 'StartLocation', 'Beacon_Terran', 'Beacon_Protoss', 'Beacon_Zerg'}
FEEDBACK_RE = re.compile(
    r'\b(TransmissionSend|UIDisplayMessage|TextTagCreate|PingCreate|CameraPan|GameOver|ObjectiveCreate|'
    r'TimerWindowCreate|SoundPlay|vsf_Say|vsf_SayFrom|TriggerExecute)\s*\('
)
COMPLETE_RE = re.compile(r'ObjectiveSetState\s*\([^;]*c_objectiveStateCompleted')
WAIT_RE = re.compile(r'\bWait\s*\(\s*(\d+(?:\.\d+)?)')
TIMER_START_RE = re.compile(r'\bTimerStart\s*\([^,]+,\s*(\d+(?:\.\d+)?)')
FUNC_RE = re.compile(r'^(?:bool|void)\s+(\w+)\s*\([^)]*\)\s*\{', re.M)


def _brief_ok(c, tag):
    t = c.text('Design_Brief.md') or ''
    m = re.search(r'^' + re.escape(tag) + r':\s*(.*)$', t, re.M)
    if not m:
        return None
    why = m.group(1).strip()
    return why if len(why) >= 25 and '<' not in why else None


def _is_gas_on_geyser(a, b):
    return (a['type'] in GAS_BLD and GEYSER_RE.match(b['type'])) or (b['type'] in GAS_BLD and GEYSER_RE.match(a['type']))


@check('colocated_placements', ['GEN-COH-01'], 'structural')
def colocated_placements(c):
    """Catch overlapping resources, structures, or same-owner units placed on the same coordinates."""
    uf = _unit_facts()
    items = [u for u in c.units if u['type'] not in SKIP_UNIT_TYPES and not u['type'].startswith('Beacon_')]
    items.sort(key=lambda u: u['x'])
    ok_why = _brief_ok(c, 'COLOCATED_OK')
    fails, warns = [], []
    seen = set()
    for i in range(len(items)):
        a = items[i]
        a_min = bool(MINERAL_RE.match(a['type']))
        a_gey = bool(GEYSER_RE.match(a['type'])) or a['type'] in GAS_BLD
        a_res = a_min or a_gey
        a_str = bool(uf.get(a['type'], {}).get('structure')) and not a_res
        for j in range(i + 1, len(items)):
            b = items[j]
            dx = b['x'] - a['x']
            if dx > 2.8:
                break
            dy = abs(b['y'] - a['y'])
            if _is_gas_on_geyser(a, b):
                continue
            d = math.hypot(dx, dy)
            b_min = bool(MINERAL_RE.match(b['type']))
            b_gey = bool(GEYSER_RE.match(b['type'])) or b['type'] in GAS_BLD
            b_res = b_min or b_gey
            b_str = bool(uf.get(b['type'], {}).get('structure')) and not b_res
            key = (a['type'], b['type'], round((a['x'] + b['x']) / 2), round((a['y'] + b['y']) / 2))
            if key in seen:
                continue
            if a_res and b_res:
                overlap = (d < 0.95) if (a_min and b_min) else (abs(dx) < 2.8 and dy < 2.8 if (a_gey and b_gey) else d < 1.8)
                if overlap:
                    seen.add(key)
                    msg = f"colocated_resource: {a['type']} and {b['type']} at ({a['x']:.1f},{a['y']:.1f}) are {d:.2f} cells apart"
                    (warns if ok_why else fails).append(msg + (f' [COLOCATED_OK: {ok_why}]' if ok_why else ''))
            elif a_str and b_str and d < 1.0 and a['type'] not in ADDONS and b['type'] not in ADDONS:
                seen.add(key)
                msg = f"colocated_building: {a['type']} and {b['type']} at ({a['x']:.1f},{a['y']:.1f}) are {d:.2f} cells apart"
                (warns if ok_why else fails).append(msg + (f' [COLOCATED_OK: {ok_why}]' if ok_why else ''))
            elif not a_str and not b_str and not a_res and not b_res and a['player'] == b['player'] and a['player'] is not None and d < 0.35:
                seen.add(key)
                warns.append(f"colocated_unit: P{a['player']} {a['type']} and {b['type']} at ({a['x']:.1f},{a['y']:.1f}) are {d:.2f} cells apart")
    out = [F(m) for m in fails] + [W(m) for m in warns]
    if not fails and not warns:
        out.append(P(f'{len(items)} placements checked, no overlapping resources, structures or units'))
    elif not fails:
        out.append(P(f'{len(items)} placements checked, 0 FAIL, {len(warns)} WARN'))
    return out


def _player_roles(c):
    user_p = {str(p['id']) for p in (c.manifest.get('players') or []) if p.get('control') == 'user'}
    if not user_p:
        user_p = {'1'}
    user_teams = {p.get('team') for p in (c.manifest.get('players') or []) if str(p['id']) in user_p}
    hostile_p = {str(p['id']) for p in (c.manifest.get('players') or []) if p.get('control') == 'computer' and p.get('team') not in user_teams}
    if not hostile_p:
        hostile_p = {str(u['player']) for u in c.units if u['player'] not in (None, '0') and str(u['player']) not in user_p}
    return user_p, hostile_p


@check('enemy_answers', ['MIS-COH-01'], 'static', kinds=('mission',))
def enemy_answers(c):
    """Hostile air or innately cloaked/burrowed units require a reachable player answer (anti-air, detection)."""
    user_p, hostile_p = _player_roles(c)
    enemy_air, enemy_cloak, player_pool = set(), set(), set()

    for u in c.units:
        p = str(u['player']) if u['player'] is not None else ''
        t = u['type']
        if p in user_p:
            player_pool.add(t)
        elif p in hostile_p:
            if t in AIR_UNITS:
                enemy_air.add(t)
            if t in INNATE_CLOAK:
                enemy_cloak.add(t)

    # Also read UnitCreate("Type", ..., player, ...) calls from MapScript.galaxy
    for m in re.finditer(r'\bUnitCreate\s*\(\s*\d+\s*,\s*"([^"]+)"\s*,\s*[^,]+,\s*(\d+)', c.script):
        t, p = m.group(1), m.group(2)
        if p in user_p:
            player_pool.add(t)
        elif p in hostile_p:
            if t in AIR_UNITS:
                enemy_air.add(t)
            if t in INNATE_CLOAK:
                enemy_cloak.add(t)

    has_aa = bool(player_pool & ANTI_AIR_UNITS) or bool(player_pool & AA_TECH_BLD)
    has_det = bool(player_pool & DETECTORS) or bool(player_pool & DET_TECH_BLD)
    ok_why = _brief_ok(c, 'ENEMY_ANSWER_OK')

    out = []
    if enemy_air and not has_aa:
        msg = f"no_anti_air: hostile air unit(s) {sorted(enemy_air)} present with no reachable player anti-air"
        out.append(W(msg + f' [ENEMY_ANSWER_OK: {ok_why}]') if ok_why else F(msg))
    if enemy_cloak and not has_det:
        msg = f"no_detection: hostile cloaked/burrowed unit(s) {sorted(enemy_cloak)} present with no reachable player detector"
        out.append(W(msg + f' [ENEMY_ANSWER_OK: {ok_why}]') if ok_why else F(msg))
    if not out:
        out.append(P(f'enemy answers OK (air={len(enemy_air)}, cloaked={len(enemy_cloak)}, player_pool={len(player_pool)})'))
    return out


def _func_bodies(script):
    bodies = []
    for m in FUNC_RE.finditer(script):
        name = m.group(1)
        start = m.end() - 1
        depth = 0
        end = start
        for idx in range(start, len(script)):
            ch = script[idx]
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        bodies.append((name, script[start:end]))
    return bodies


@check('dead_pauses', ['MIS-COH-02'], 'static', kinds=('mission',))
def dead_pauses(c):
    """Completing an objective must not be followed by a >20 s Wait or TimerStart without immediate player feedback."""
    s = K._code_only(c.script) if hasattr(K, '_code_only') else c.script
    ok_why = _brief_ok(c, 'DEAD_PAUSE_OK')
    out = []
    sites = 0
    for name, body in _func_bodies(s):
        if not COMPLETE_RE.search(body):
            continue
        waits = [float(x) for x in WAIT_RE.findall(body)]
        timers = [float(x) for x in TIMER_START_RE.findall(body)]
        longest = max(waits + timers + [0.0])
        if longest <= 20.0:
            continue
        sites += 1
        if not FEEDBACK_RE.search(body):
            msg = f'dead_pause_after_objectives: {name} completes an objective then waits/starts a {longest:.0f} s timer without player feedback'
            out.append(W(msg + f' [DEAD_PAUSE_OK: {ok_why}]') if ok_why else F(msg))
    if not out:
        out.append(P(f'{sites} post-objective wait site(s) checked, no silent dead pauses'))
    return out

HALLS = {'CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'Hatchery', 'Lair', 'Hive', 'Nexus'}
MAIN_BASE_RADIUS = 18.0
MAIN_BASE_GEYSER_THRESHOLD = 3
_WORD_RE = re.compile(r"[A-Za-z][\w'-]+")


def _brief_reason(c, tag):
    for fname in ('Design_Brief.md', 'Design_Note.md'):
        t = c.text(fname) or ''
        m = re.search(r'^\s*' + re.escape(tag) + r':\s*(.*)$', t, re.M)
        if m:
            why = m.group(1).strip()
            if '<' not in why and len(_WORD_RE.findall(why)) >= 4:
                return why
    return None


@check('main_base_resources', ['GEN-COH-02'], 'structural')
def main_base_resources(c):
    """WARN (never FAIL) when the player's main base has 3+ vespene geysers (incl. Rich) without MAIN_BASE_RESOURCES."""
    units = list(c.units)
    anchors = [u for u in units if u['type'] == 'StartLocation' and str(u.get('player')) == '1']
    if not anchors:
        anchors = [u for u in units if u['type'] in HALLS and str(u.get('player')) == '1']
    if not anchors:
        anchors = [u for u in units if u['type'] == 'StartLocation'][:1]
    if not anchors:
        return [P('no player start location or main town hall found')]

    ax, ay = anchors[0]['x'], anchors[0]['y']
    geysers = [
        u for u in units
        if GEYSER_RE.match(u['type']) and math.hypot(u['x'] - ax, u['y'] - ay) <= MAIN_BASE_RADIUS
    ]
    gas_blds = [
        u for u in units
        if u['type'] in GAS_BLD and math.hypot(u['x'] - ax, u['y'] - ay) <= MAIN_BASE_RADIUS
    ]
    # Deduplicate gas buildings sitting on top of a geyser (within 1.5 cells)
    sites = [(u['x'], u['y'], u['type']) for u in geysers]
    for g in gas_blds:
        if not any(math.hypot(g['x'] - sx, g['y'] - sy) <= 1.5 for sx, sy, _ in sites):
            sites.append((g['x'], g['y'], g['type']))

    if len(sites) >= MAIN_BASE_GEYSER_THRESHOLD:
        why = _brief_reason(c, 'MAIN_BASE_RESOURCES')
        coords = ', '.join(f"{t}({x:.0f},{y:.0f})" for x, y, t in sites)
        if why:
            return [P(f'{len(sites)} vespene geysers in main base within {MAIN_BASE_RADIUS:.0f} cells justified (MAIN_BASE_RESOURCES: {why})')]
        return [W(
            f'main_base_resources: player main base at ({ax:.0f},{ay:.0f}) has {len(sites)} vespene geysers '
            f'within {MAIN_BASE_RADIUS:.0f} cells (threshold {MAIN_BASE_GEYSER_THRESHOLD}+): {coords} '
            f"(add 'MAIN_BASE_RESOURCES: <reason>' in Design_Brief.md if intentional)"
        )]
    return [P(f'{len(sites)} vespene geyser(s) in main base within {MAIN_BASE_RADIUS:.0f} cells (threshold {MAIN_BASE_GEYSER_THRESHOLD}+)')]
