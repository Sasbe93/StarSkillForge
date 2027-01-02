"""Standard SC2 multiplayer tech trees (WoL, HotS, LotV x Terran, Zerg, Protoss) from data/techtrees.json.

Built by tools/scan_techtree.py from the game data. The library uses it like the BW and WC3 forges use their tech tables:
  tiers          tier(v, id)            'early' | 'middle' | 'top'  (curated lists in the JSON, tech_tiers style)
  generator      tech_level(v, race, level, drop, add)  -> deny lists for MapProject.tech (MapProject.tech_level calls it)
  measurement    available(v, race, deny_units, deny_upgrades, owned)  -> what the player can still build / research
  requirements   needs(v, id), chain(v, id), morphs(v, id), morph_sources(v, id)
  versions       version_for_stack(stack), differences(a, b)
All ids are catalog ids (data/sc2_ids.json); `v` is 'wol', 'hots' or 'lotv'."""
import json, os, re
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
VERSIONS = ('wol', 'hots', 'lotv')
RACES = ('Terran', 'Zerg', 'Protoss')
STACK_VERSION = {'multiplayer': 'lotv', 'liberty': 'wol', 'liberty campaign': 'wol', 'swarm': 'hots', 'swarm campaign': 'hots', 'void': 'lotv', 'void campaign': 'lotv'}
START = {'Terran': ('SCV', 'CommandCenter'), 'Zerg': ('Drone', 'Hatchery', 'Larva'), 'Protoss': ('Probe', 'Nexus')}
CAP = {'early': 1, 'mid': 2, 'late': 3, 'full': 3}
_doc = None

def doc():
    global _doc
    if _doc is None: _doc = json.load(open(os.path.join(ROOT, 'data', 'techtrees.json')))
    return _doc

def version_for_stack(stack):
    """Tech tree version a dependency stack plays with ('multiplayer' = current LotV multiplayer)."""
    return STACK_VERSION.get(str(stack or 'multiplayer').strip().lower(), 'lotv')

def race_data(v, race): return doc()['versions'][v]['races'][race]

def find(v, uid):
    """(race, entry) of a unit/building/form id in a version, or (None, None)"""
    for r in RACES:
        e = race_data(v, r)['entries'].get(uid)
        if e: return r, e
    return None, None

def race_of(v, uid): return find(v, uid)[0]

def roster(v, race, kinds=('unit', 'building', 'addon')):
    return sorted(k for k, e in race_data(v, race)['entries'].items() if e['kind'] in kinds)

def tier(v, uid):
    e = find(v, uid)[1]; return e['tier'] if e else None

def expand(uid):
    """requirement leaf -> the unit ids it stands for (Alias_Lair = Lair or Hive ...)"""
    return doc()['aliases'].get(uid, [uid])

def sat(tree, have_u, have_up=()):
    """evaluate a normalized requirement tree against the available units and upgrades"""
    if not tree: return True
    if 'unit' in tree: return any(x in have_u for x in expand(tree['unit']))
    if 'upgrade' in tree: return tree['upgrade'] in have_up
    if 'and' in tree: return all(sat(t, have_u, have_up) for t in tree['and'])
    if 'or' in tree: return any(sat(t, have_u, have_up) for t in tree['or'])
    return True

def needs(v, uid):
    """Direct options to get a unit/building: list of dict(producer, how, requires={units, upgrades, expr}). Empty for start entities."""
    e = find(v, uid)[1]
    if not e: raise KeyError('%s is not in the %s tech tree' % (uid, v))
    return [dict(producer=p['producer'], how=p['how'], ability=p['ability'], requires=p['requires']) for p in e['produced_by']]

def morphs(v, uid):
    """ids this unit/building can morph into in version v (Zergling -> Baneling, Hydralisk -> LurkerMP, Gateway -> WarpGate ...)"""
    e = find(v, uid)[1]
    return list(e['morphs_to']) if e else []

def morph_sources(v, uid):
    return sorted({p['producer'] for p in (find(v, uid)[1] or {'produced_by': []})['produced_by'] if p['how'] in ('morph', 'merge') or (p['how'] == 'train' and (find(v, p['producer'])[1] or {'kind': ''})['kind'] in ('unit', 'form') and p['producer'] != 'Larva')})

def morph_abilities(v, uid):
    """(ability id, target) of the morphs a unit has in version v - ties the tree to MORPHS_ALLOWED / TechTreeAbilityAllow"""
    r, e = find(v, uid)
    out = []
    for t in morphs(v, uid):
        for p in race_data(v, r)['entries'][t]['produced_by']:
            if p['producer'] == uid and p['how'] in ('morph', 'merge', 'train'): out.append((p['ability'], t))
    return out

def chain(v, uid, _seen=None):
    """Everything needed to get `uid` from the start units: ordered ids (first producer option, requirement units, recursively),
    upgrades listed as 'upgrade:<id>'. 'What does unit X need?'"""
    r, e = find(v, uid)
    if not e: raise KeyError('%s is not in the %s tech tree' % (uid, v))
    seen = _seen if _seen is not None else []
    if uid in START[r] or uid in seen: return seen
    seen.append(uid)
    ps = [p for p in e['produced_by'] if p['producer'] != uid]
    # prefer a producer that is not a transient form
    ps.sort(key=lambda p: (find(v, p['producer'])[1] or {'kind': 'unit'})['kind'] == 'form')
    if ps:
        p = ps[0]; chain(v, p['producer'], seen)
        for u in (p['requires'] or {}).get('units', []):
            chain(v, expand(u)[0], seen) if find(v, expand(u)[0])[1] else None
        for up in (p['requires'] or {}).get('upgrades', []): seen.append('upgrade:' + up)
    return seen

def chain_needs(v, uid):
    return [x for x in chain(v, uid) if x != uid]

def research(v, race): return race_data(v, race)['research']

def upgrade_family(uid):
    m = re.match(r'^(.*?)(?:Level)?(\d)$', uid)
    return (m.group(1), int(m.group(2))) if m and 'Level' in uid else (uid, 1)

def available(v, race, deny_units=(), deny_upgrades=(), owned=()):
    """Fixpoint of what a player of `race` can still produce/build/research: start units plus `owned` (placed or granted units, e.g. a building
    given at start), minus denied ids, with requirement and producer chains resolved. Returns dict(units, upgrades, levels{family: max level})."""
    R = race_data(v, race); E = R['entries']; du = set(deny_units); dup = set(deny_upgrades)
    have = {u for u in START[race] if u not in du} | {u for u in owned if u in E}
    up = set(); ch = True
    while ch:
        ch = False
        for uid, e in E.items():
            if uid in have or uid in du: continue
            for p in e['produced_by']:
                if p['producer'] in have and sat((p['requires'] or {}).get('tree'), have, up): have.add(uid); ch = True; break
        for uid, r in R['research'].items():
            if uid in up or uid in dup or r['researched_at'] not in have: continue
            if sat((r['requires'] or {}).get('tree'), have, up): up.add(uid); ch = True
    lv = {}
    for u in up:
        f, n = upgrade_family(u); lv[f] = max(lv.get(f, 0), n)
    return dict(units=have, upgrades=up, levels=lv)

def tier_cap_off(v, race, level):
    cap = CAP.get(level, 3); rank = {'early': 1, 'middle': 2, 'top': 3}
    return {k for k, e in race_data(v, race)['entries'].items() if e['kind'] in ('unit', 'building', 'addon') and rank[e['tier']] > cap}

def tech_level(v, race, level, drop=(), add=()):
    """Deny lists for a chapter's TECH_LEVEL (early: tier-1 only and upgrade level 1; mid: no top tier, level <= 2; late/full: everything), the
    same mechanism as the BW/WC3 tech_level tables. drop/add: extra ids to deny / to hand out anyway. Returns dict(deny_units, deny_upgrades)."""
    off = (tier_cap_off(v, race, level) | set(drop)) - set(add)
    R = race_data(v, race); cap = CAP.get(level, 3); dup = set()
    for uid, r in R['research'].items():
        if r['researched_at'] in off or upgrade_family(uid)[1] > cap and uid[-1].isdigit() and 'Level' in uid: dup.add(uid)
    # ABILITY_LINKS is defined below; resolved at call time
    _deny_unusable_research(v, race, off, dup)
    return dict(deny_units=sorted(off), deny_upgrades=sorted(dup - set(add)))

def differences(a, b):
    return doc()['differences']['%s_to_%s' % (a, b)]

def measure(v, race, deny_units=(), deny_upgrades=(), owned=()):
    """BW-style measurement of one player: counts and the top/middle tier ids still available."""
    av = available(v, race, deny_units, deny_upgrades, owned)
    E = race_data(v, race)['entries']; ros = [k for k, e in E.items() if e['kind'] in ('unit', 'building', 'addon') and k not in doc()['helpers']]
    got = [k for k in ros if k in av['units']]
    top = [k for k in ros if E[k]['tier'] == 'top']; mid = [k for k in ros if E[k]['tier'] == 'middle']
    allup = sum(max((upgrade_family(u)[1] for u in R if upgrade_family(u)[0] == f), default=0) for R in [race_data(v, race)['research']] for f in {upgrade_family(u)[0] for u in R})
    return dict(race=race, roster=ros, units=got, top=top, top_av=[k for k in top if k in av['units']], mid=mid, mid_av=[k for k in mid if k in av['units']],
                levels=av['levels'], upgrades=sorted(av['upgrades']), upgrades_all=len(race_data(v, race)['research']),
                full=(len(got) == len(ros) and len(av['upgrades']) == len(race_data(v, race)['research'])))

# ---------------------------------------------------------------- campaign outline and brief fields (mirrors BW/WC3 tech per chapter)
LEVELS = ('early', 'mid', 'late', 'full')
RACE_CODE = {'Terr': 'Terran', 'Terran': 'Terran', 'Zerg': 'Zerg', 'Prot': 'Protoss', 'Protoss': 'Protoss'}

def _ids(txt):
    return [x.strip().lstrip('+').strip() for x in re.split(r'[,;]', txt or '') if x.strip() and x.strip().lower() not in ('none', '-')]

def parse_outline(text):
    """Outline lines:  TECH_RACE: Zerg   TECH_VERSION: lotv
       TECH_CHAPTER: <n> :: <early|mid|late|full> :: +Id, +Id ... | none :: levels <1-3>
       ENEMY_TECH: <n> :: Id, Id ...        TECH_SAME_OK: <n> :: <reason>
    -> dict(race, version, chapters{n: dict(level, new, levels)}, enemy{n: ids}, same_ok{n: reason}, errors)"""
    o = dict(race=None, version='lotv', chapters={}, enemy={}, same_ok={}, errors=[])
    m = re.search(r'^TECH_RACE:\s*(\w+)', text, re.M); o['race'] = RACE_CODE.get(m.group(1)) if m else None
    m = re.search(r'^TECH_VERSION:\s*(\w+)', text, re.M); o['version'] = m.group(1).lower() if m else 'lotv'
    for m in re.finditer(r'^TECH_CHAPTER:\s*(\d+)\s*::\s*(\w+)\s*::\s*([^:\n]*?)\s*::\s*levels\s+(\d)\s*$', text, re.M):
        o['chapters'][int(m.group(1))] = dict(level=m.group(2).lower(), new=_ids(m.group(3)), levels=int(m.group(4)))
    for m in re.finditer(r'^TECH_CHAPTER:.*$', text, re.M):
        if not re.match(r'TECH_CHAPTER:\s*\d+\s*::\s*\w+\s*::\s*[^:\n]*?\s*::\s*levels\s+\d\s*$', m.group(0)): o['errors'].append('malformed line: ' + m.group(0)[:90])
    for m in re.finditer(r'^ENEMY_TECH:\s*(\d+)\s*::\s*(.+)$', text, re.M): o['enemy'][int(m.group(1))] = _ids(m.group(2))
    for m in re.finditer(r'^TECH_SAME_OK:\s*(\d+)\s*::\s*(.+)$', text, re.M): o['same_ok'][int(m.group(1))] = m.group(2).strip()
    return o

def allowed_ids(outline, n):
    """cumulative ids of chapters 1..n"""
    out = set()
    for k, c in sorted(outline['chapters'].items()):
        if k <= n: out |= set(c['new'])
    return out

def basics(v, race):
    """always available whatever the chapter says: start units, helpers (Larva, creep tumor ...)"""
    return set(START[race]) | set(doc()['helpers'])

# upgrade -> the unit it only improves: handed out only with that unit (a research button for a unit the chapter does not give would confuse)
UPGRADE_FOR = {'NeuralParasite': 'Infestor', 'InfestorEnergyUpgrade': 'Infestor', 'DiggingClaws': 'LurkerMP', 'CentrificalHooks': 'Baneling', 'ChitinousPlating': 'Ultralisk',
               'EvolveGroovedSpines': 'Hydralisk', 'EvolveMuscularAugments': 'Hydralisk', 'GlialReconstitution': 'Roach', 'TunnelingClaws': 'Roach',
               'overlordtransport': 'OverlordTransport', 'Stimpack': 'Marine', 'ShieldWall': 'Marine', 'PunisherGrenades': 'Marauder', 'PersonalCloaking': 'Ghost',
               'BansheeCloak': 'Banshee', 'BansheeSpeed': 'Banshee', 'HighCapacityBarrels': 'Hellion', 'DrillClaws': 'WidowMine', 'SmartServos': 'Hellion',
               'CycloneRapidFireLaunchers': 'Cyclone', 'LiberatorMorph': 'Liberator', 'LiberatorAGRangeUpgrade': 'Liberator', 'MedivacIncreaseSpeedBoost': 'Medivac',
               'Charge': 'Zealot', 'BlinkTech': 'Stalker', 'PsiStormTech': 'HighTemplar', 'WarpGateResearch': 'Gateway', 'ExtendedThermalLance': 'Colossus',
               'GraviticDrive': 'WarpPrism', 'ObserverGraviticBooster': 'Observer', 'AdeptPiercingAttack': 'Adept', 'PhoenixRangeUpgrade': 'Phoenix',
               'CarrierLaunchSpeedUpgrade': 'Carrier', 'DarkTemplarBlinkUpgrade': 'DarkTemplar'}

# Ability links: ability -> unit/building that uses it, research that unlocks or improves it
# (None = innate), building the research sits at. Derived data-driven from the stock ability
# arrays (tools/lib/sc2forge/data/abil_arrays.json) for every roster unit of all three races,
# plus curated passive/improvement abilities that have no button in the array. The research
# building is read from data/techtrees.json, never hand-written. The tree must show the whole
# chain ability -> unit -> research -> building: a research handed out while none of its
# affected units is handed out is a dead button (Warp Gate research buyable, morph denied).
_ABILITY_RESEARCH = {
    # Protoss
    'UpgradeToWarpGate': 'WarpGateResearch', 'Charge': 'Charge', 'Blink': 'BlinkTech',
    'PsiStorm': 'PsiStormTech', 'Hallucination': 'haltech', 'ResonatingGlaives': 'AdeptPiercingAttack',
    'DarkTemplarBlink': 'DarkTemplarBlinkUpgrade', 'PhoenixRangeUpgrade': 'PhoenixRangeUpgrade',
    'ExtendedThermalLance': 'ExtendedThermalLance', 'GraviticDrive': 'GraviticDrive',
    'ObserverGraviticBooster': 'ObserverGraviticBooster', 'GravitonCatapult': 'CarrierLaunchSpeedUpgrade',
    # Terran
    'Stimpack': 'Stimpack', 'StimpackMarauder': 'Stimpack', 'CombatShield': 'ShieldWall',
    'ConcussiveShells': 'PunisherGrenades', 'GhostCloak': 'PersonalCloaking',
    'BansheeCloak': 'BansheeCloak', 'HyperflightRotors': 'BansheeSpeed',
    'Yamato': 'BattlecruiserEnableSpecializations', 'Hyperjump': 'BattlecruiserEnableSpecializations',
    'MedivacSpeedBoost': 'MedivacIncreaseSpeedBoost', 'LiberatorMorphtoAG': 'LiberatorMorph',
    'InfernalPreIgniter': 'HighCapacityBarrels', 'MagFieldAccelerator': 'CycloneRapidFireLaunchers',
    'AdvancedBallistics': 'LiberatorAGRangeUpgrade', 'CaduceusReactor': 'MedivacCaduceusReactor',
    'CorvidReactor': 'RavenCorvidReactor', 'MoebiusReactor': 'GhostMoebiusReactor',
    'DurableMaterials': 'DurableMaterials', 'WidowMineBurrow': 'DrillClaws', 'SmartServos': 'SmartServos', 'NitroPacks': 'ReaperSpeed',
    'NeosteelFrame': 'NeosteelFrame', 'HiSecAutoTracking': 'HiSecAutoTracking',
    'TerranBuildingArmor': 'TerranBuildingArmor',
    # Zerg
    'MetabolicBoost': 'zerglingmovementspeed', 'AdrenalGlands': 'zerglingattackspeed',
    'CentrifugalHooks': 'CentrificalHooks', 'GlialReconstitution': 'GlialReconstitution',
    'TunnelingClaws': 'TunnelingClaws', 'GroovedSpines': 'EvolveGroovedSpines',
    'MuscularAugments': 'EvolveMuscularAugments', 'NeuralParasite': 'NeuralParasite',
    'PathogenGlands': 'InfestorEnergyUpgrade', 'ChitinousPlating': 'ChitinousPlating',
    'DiggingClaws': 'DiggingClaws', 'PneumatizedCarapace': 'overlordspeed',
    'MorphToTransportOverlord': 'overlordtransport',
}
# passive/improvement abilities with no button in the stock array: ability -> unit
_ABILITY_EXTRA = {
    'ResonatingGlaives': 'Adept', 'PhoenixRangeUpgrade': 'Phoenix', 'ExtendedThermalLance': 'Colossus',
    'GraviticDrive': 'WarpPrism', 'ObserverGraviticBooster': 'Observer', 'GravitonCatapult': 'Carrier',
    'CombatShield': 'Marine', 'ConcussiveShells': 'Marauder', 'HyperflightRotors': 'Banshee',
    'InfernalPreIgniter': 'Hellion', 'MagFieldAccelerator': 'Cyclone', 'AdvancedBallistics': 'Liberator',
    'CaduceusReactor': 'Medivac', 'CorvidReactor': 'Raven', 'MoebiusReactor': 'Ghost',
    'DurableMaterials': 'Raven', 'SmartServos': 'Hellion', 'NitroPacks': 'Reaper', 'NeosteelFrame': 'CommandCenter',
    'HiSecAutoTracking': 'MissileTurret', 'TerranBuildingArmor': 'CommandCenter',
    'MetabolicBoost': 'Zergling', 'AdrenalGlands': 'Zergling', 'CentrifugalHooks': 'Baneling',
    'GlialReconstitution': 'Roach', 'TunnelingClaws': 'Roach', 'GroovedSpines': 'Hydralisk',
    'MuscularAugments': 'Hydralisk', 'PathogenGlands': 'Infestor', 'ChitinousPlating': 'Ultralisk',
    'DiggingClaws': 'LurkerMP', 'PneumatizedCarapace': 'Overlord',
}
# generic research -> affected units (weapon/armor/shield levels and other race-wide upgrades);
# unit-specific research gets its units from the ability links instead
_RESEARCH_UNITS = {
    'SmartServos': ['Hellion', 'HellionTank', 'Thor', 'VikingFighter'],
    'TerranInfantryWeaponsLevel': ['Marine', 'Marauder', 'Reaper', 'Ghost'],
    'TerranInfantryArmorsLevel': ['Marine', 'Marauder', 'Reaper', 'Ghost'],
    'TerranVehicleWeaponsLevel': ['Hellion', 'HellionTank', 'WidowMine', 'Cyclone', 'SiegeTank', 'Thor'],
    'TerranShipWeaponsLevel': ['VikingFighter', 'Medivac', 'Liberator', 'Banshee', 'Raven', 'Battlecruiser'],
    'TerranVehicleAndShipArmorsLevel': ['Hellion', 'HellionTank', 'WidowMine', 'Cyclone', 'SiegeTank', 'Thor',
                                        'VikingFighter', 'Medivac', 'Liberator', 'Banshee', 'Raven', 'Battlecruiser'],
    'ZergMeleeWeaponsLevel': ['Zergling', 'Baneling', 'Roach', 'Ravager', 'Ultralisk'],
    'ZergMissileWeaponsLevel': ['Queen', 'Hydralisk', 'LurkerMP', 'Mutalisk'],
    'ZergGroundArmorsLevel': ['Zergling', 'Baneling', 'Roach', 'Ravager', 'Hydralisk', 'LurkerMP', 'Infestor', 'SwarmHostMP', 'Ultralisk', 'Queen'],
    'ZergFlyerWeaponsLevel': ['Mutalisk', 'Corruptor', 'BroodLord', 'Viper'],
    'ZergFlyerArmorsLevel': ['Overlord', 'Overseer', 'Mutalisk', 'Corruptor', 'BroodLord', 'Viper'],
    'ProtossGroundWeaponsLevel': ['Zealot', 'Adept', 'Stalker', 'Sentry', 'HighTemplar', 'DarkTemplar', 'Archon', 'Immortal', 'Colossus', 'Disruptor'],
    'ProtossGroundArmorsLevel': ['Zealot', 'Adept', 'Stalker', 'Sentry', 'HighTemplar', 'DarkTemplar', 'Archon', 'Immortal', 'Colossus', 'Disruptor'],
    'ProtossAirWeaponsLevel': ['Phoenix', 'Oracle', 'VoidRay', 'Tempest', 'Carrier', 'Mothership', 'WarpPrism', 'Observer'],
    'ProtossAirArmorsLevel': ['Phoenix', 'Oracle', 'VoidRay', 'Tempest', 'Carrier', 'Mothership', 'WarpPrism', 'Observer'],
    'ProtossShieldsLevel': ['Probe', 'Zealot', 'Adept', 'Stalker', 'Sentry', 'HighTemplar', 'DarkTemplar', 'Archon',
                            'Immortal', 'Colossus', 'Disruptor', 'Observer', 'WarpPrism', 'Phoenix', 'Oracle',
                            'VoidRay', 'Tempest', 'Carrier', 'Mothership'],
}
_GENERIC_ABILITIES = {'stop', 'attack', 'move', 'Warpable', 'ProgressRally', 'Mergeable', 'BuildInProgress',
                      'BuildinProgressNydusCanal', 'Rally', 'RallyCommand', 'RallyHatchery', 'RallyNexus',
                      'SprayTerran', 'SprayZerg', 'SprayProtoss', 'WorkerStopIdleAbilityVespene',
                      'SCVHarvest', 'DroneHarvest', 'ProbeHarvest', 'TerranBuild', 'ZergBuild', 'ProtossBuild',
                      'QueenBuild', 'stopProtossBuilding', 'BattlecruiserStop', 'BattlecruiserAttack',
                      'BattlecruiserMove', 'GhostHoldFire', 'GhostWeaponsFree', 'LockOnCancel',
                      'AdeptPhaseShiftCancel', 'VoidRaySwarmDamageBoostCancel', 'UltraliskWeaponCooldown'}
_abil_arrays = None

def _ability_units(v):
    """ability -> [roster units that carry it] from the stock ability arrays, generic orders dropped"""
    global _abil_arrays
    if _abil_arrays is None:
        _abil_arrays = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'abil_arrays.json')))['units']
    out = {}
    for race in RACES:
        for unit in roster(v, race):
            for ab in _abil_arrays.get(unit, []):
                if not ab or ab in _GENERIC_ABILITIES or ab.startswith(('que', 'Hallucination')) and ab != 'Hallucination':
                    if ab.startswith('Hallucination'): ab = 'Hallucination'
                    else: continue
                if ab.endswith(('Research', 'Train', 'research')) or any(x in ab for x in ('Redirect', 'Queue', 'Hangar', 'Train', 'PurifyMorph', 'Invulnerability')) or ab.endswith(('LiftOff', 'AddOns', 'Free')): continue
                out.setdefault(ab, [])
                if unit not in out[ab]: out[ab].append(unit)
    for ab, unit in _ABILITY_EXTRA.items():
        out.setdefault(ab, [])
        if unit not in out[ab]: out[ab].append(unit)
    # Protoss abilities outside the captured ability arrays: multiplayer Barrier and passive traits.
    protoss = {
        'CarrierHangar': 'Carrier',          # builds Interceptors; hangar queues remain excluded
        'PermanentlyCloaked': 'DarkTemplar',
        'Detector11': 'Observer',
        'CliffWalk': 'Colossus',
    }
    if v == 'lotv':
        protoss['ImmortalOverload'] = 'Immortal'
    for ab, unit in protoss.items():
        if unit in roster(v, 'Protoss'):
            out.setdefault(ab, [])
            if unit not in out[ab]:
                out[ab].append(unit)
    # burrow buttons are per-unit ids of the one Burrow research
    for ab in list(out):
        if ab.startswith('Burrow') and ab.endswith('Down'): _ABILITY_RESEARCH.setdefault(ab, 'Burrow')
    return out

def _research_building(v, race, res):
    r = race_data(v, race)['research'].get(res) if res else None
    return r['researched_at'] if r else None

def ability_links(v=None, race=None):
    """ability -> dict(unit, research, building): the ability/unit/research/building chain.
    unit is the primary carrier (the morph target for UpgradeToWarpGate); research/building are
    None for innate abilities. Filtered to one race when race is given."""
    v = v or 'lotv'; out = {}
    for ab, units in sorted(_ability_units(v).items()):
        unit = 'WarpGate' if ab == 'UpgradeToWarpGate' else units[0]
        r = find(v, unit)[0]
        if race and r != race: continue
        res = _ABILITY_RESEARCH.get(ab)
        out[ab] = dict(unit=unit, research=res, building=_research_building(v, r, res) if r else None)
    return out

def research_links(v=None, race=None):
    """research -> dict(building, units, abilities): every research of a race with the building it
    sits at, the units it affects and the abilities it unlocks or improves."""
    v = v or 'lotv'; out = {}
    au = _ability_units(v)
    for r in ([race] if race else RACES):
        for res, e in sorted(race_data(v, r)['research'].items()):
            abilities = sorted(ab for ab, x in _ABILITY_RESEARCH.items() if x == res)
            units = []
            for ab in abilities:
                for u in au.get(ab, []):
                    if u not in units: units.append(u)
            if res == 'WarpGateResearch': units = ['WarpGate']  # the morph target is the affected unit, not the Gateway
            fam = re.sub(r'\d+$', '', res)
            for u in _RESEARCH_UNITS.get(fam, []):
                if u not in units: units.append(u)
            out[res] = dict(building=e['researched_at'], units=units, abilities=abilities)
    return out

def _deny_unusable_research(v, race, off, dup):
    """A research none of whose affected units is handed out is itself denied (dead button)."""
    for res, link in research_links(v, race).items():
        if link['units'] and all(u in off for u in link['units']): dup.add(res)
    return dup

def tech_chapter(v, race, outline, n, drop_upgrades=()):
    """Deny lists that make a player's tech exactly the outline's cumulative list for chapter n (like the BW/WC3 per-chapter tech)."""
    ch = outline['chapters'][n]; ok = allowed_ids(outline, n) | basics(v, race)
    E = race_data(v, race)['entries']
    off = {k for k, e in E.items() if e['kind'] in ('unit', 'building', 'addon') and k not in ok}
    dup = set(drop_upgrades)
    for uid, r in race_data(v, race)['research'].items():
        f, lvl = upgrade_family(uid)
        if r['researched_at'] in off or UPGRADE_FOR.get(uid) in off or ('Level' in uid and lvl > ch['levels']): dup.add(uid)
    _deny_unusable_research(v, race, off, dup)
    return dict(deny_units=sorted(off), deny_upgrades=sorted(dup))

def parse_brief_tech(text):
    """TECH_LEVEL: <level> :: <chapter, e.g. M2 of 8, or stand-alone> :: <what the player gets and why>  -> dict or None"""
    m = re.search(r'^TECH_LEVEL:[ \t]*(early|mid|middle|late|full)\b[ \t]*(?:::[ \t]*([^:\n]*?)[ \t]*(?:::[ \t]*(.*))?)?$', text or '', re.I | re.M)
    if not m: return None
    lv = m.group(1).lower(); lv = 'mid' if lv == 'middle' else lv
    ch = (m.group(2) or '').strip(); n = re.search(r'(?:M|chapter\s*)(\d+)\s*of\s*(\d+)', ch, re.I)
    return dict(level=lv, chapter=ch, n=int(n.group(1)) if n else None, total=int(n.group(2)) if n else None, why=(m.group(3) or '').strip(), raw=m.group(0).strip())
