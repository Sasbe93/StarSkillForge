#!/usr/bin/env python3
"""Rebuild tools/lib/sc2forge/data/techtrees_raw.json (the machine-readable standard SC2 tech trees, derived from the
local Blizzard GameData: ids, names and requirement links only, nothing copied verbatim) per version:
  wol  = Core, Liberty, LibertyMulti                      (Wings of Liberty multiplayer)
  hots = + Swarm, SwarmMulti                              (Heart of the Swarm multiplayer)
  lotv = + Void, VoidMulti, BalanceMulti                  (Legacy of the Void multiplayer, current balance patch of the local data)
Merge rules as in scan_unit_actors.py: layers in dependency order; an entry starts from its parent's merged state; an
array element with index n edits slot n, one without index appends; removed="1" empties the slot.
The roster is found by walking from the worker/town hall/larva through every build, train, morph, warp and merge ability.
  python3 tools/scan_techtree.py [/workspace/starcraft2/ref]   (then tools/build_techtrees.py writes data/techtrees.json)"""
import os, re, sys, json, copy
import xml.etree.ElementTree as ET

STACKS = {
    'wol': ['core', 'liberty', 'libertymulti'],
    'hots': ['core', 'liberty', 'libertymulti', 'swarm', 'swarmmulti'],
    # LotV multiplayer does NOT take SwarmMulti: VoidMulti repoints the Carrier card button to Train3 which SwarmMulti blanks, and SwarmMulti's
    # combined Vehicle+Ship plating upgrades were split again in LotV (checked against the data, see docs/knowledge/sc2-techtrees.md)
    'lotv': ['core', 'liberty', 'libertymulti', 'swarm', 'void', 'voidmulti', 'balancemulti'],
}
FILES = ['UnitData', 'AbilData', 'UpgradeData', 'RequirementData', 'RequirementNodeData']
ARRAY_TAGS = {'AbilArray', 'InfoArray', 'NodeArray', 'OperandArray', 'CmdButtonArray', 'LayoutButtons', 'Attributes', 'FlagArray',
              'BehaviorArray', 'CostResource', 'EffectArray', 'ResourceCost', 'Resource', 'CardLayouts', 'Cost', 'UnitArray', 'Upgrade'}
INDEXED = {'InfoArray', 'CmdButtonArray', 'Attributes', 'FlagArray', 'CostResource', 'EffectArray', 'Cost', 'LayoutButtons', 'AbilArray', 'NodeArray', 'OperandArray'}

class N:
    __slots__ = ('tag', 'attrs', 'kids')
    def __init__(s, tag, attrs=None, kids=None): s.tag = tag; s.attrs = attrs or {}; s.kids = kids or []
def to_n(e):
    return N(e.tag, dict(e.attrib), [to_n(k) for k in e])
def key(n):
    i = n.attrs.get('index')
    return (n.tag, i) if i is not None else None
def merge_kids(dst, src):
    for k in src:
        kk = key(k)
        hit = None
        if kk:
            for d in dst:
                if key(d) == kk: hit = d; break
            if hit is None and kk[1] == '0':
                for d in dst:
                    if d.tag == k.tag and key(d) is None: hit = d; break
        elif k.tag not in ARRAY_TAGS:
            for d in dst:
                if d.tag == k.tag and key(d) is None: hit = d; break
        if hit is None: dst.append(clone(k))
        else:
            if k.attrs.get('removed') == '1': hit.attrs = dict(k.attrs); hit.kids = []; continue
            hit.attrs.update(k.attrs); merge_kids(hit.kids, k.kids)
def clone(n): return N(n.tag, dict(n.attrs), [clone(k) for k in n.kids])

class Catalog:
    def __init__(self, mods, base):
        self.raw = {}      # (class, id) -> list of N (one per layer, in order)
        self.strings = {}
        self.memo = {}
        for m in mods:
            d = os.path.join(base, 'sdt', 'mods', m + '.sc2mod')
            for f in FILES:
                p = os.path.join(d, 'base.sc2data', 'GameData', f + '.xml')
                if not os.path.exists(p): continue
                try: root = ET.parse(p).getroot()
                except ET.ParseError: continue
                for e in root:
                    if e.get('id') and not e.get('default') == '1' or (e.get('id') and e.get('default') == '1'):
                        self.raw.setdefault((e.tag, e.get('id')), []).append(to_n(e))
            gs = os.path.join(d, 'enus.sc2data', 'LocalizedData', 'GameStrings.txt')
            if os.path.exists(gs):
                for line in open(gs, encoding='utf-8', errors='replace'):
                    if '=' in line and (line.startswith('Unit/Name/') or line.startswith('Upgrade/Name/') or line.startswith('Abil/Name/')):
                        a, b = line.rstrip('\n').split('=', 1); self.strings[a] = b
    def get(self, cls, id_):
        k = (cls, id_)
        if k in self.memo: return self.memo[k]
        layers = self.raw.get(k)
        if not layers: self.memo[k] = None; return None
        self.memo[k] = None   # cycle guard
        res = N(cls, {'id': id_}, [])
        par = None
        for L in layers:
            if L.attrs.get('parent'): par = L.attrs['parent']
        if par and par != id_:
            pe = self.get(cls, par)
            if pe: res = clone(pe); res.attrs['id'] = id_
        for L in layers:
            merge_kids(res.kids, L.kids)
        res.attrs['parent'] = par or ''
        self.memo[k] = res
        return res
    def classes(self, prefix):
        return sorted({c for c, _ in self.raw if c.startswith(prefix)})
    def ids(self, cls): return sorted(i for c, i in self.raw if c == cls)

def val(n, tag, default=None):
    for k in n.kids:
        if k.tag == tag and 'value' in k.attrs: return k.attrs['value']
    return default
def sub(n, tag):
    for k in n.kids:
        if k.tag == tag: return k
    return None

def req_tree(C, rid, depth=0, seen=None):
    """CRequirement id -> expression: {'unit': id[, 'state']}, {'upgrade': id}, {'and': [...]}, {'or': [...]}, {'not': e}, {'other': tag}."""
    seen = seen or set()
    r = C.get('CRequirement', rid)
    if r is None or rid in seen: return None
    seen = seen | {rid}
    use = [k.attrs.get('Link') for k in r.kids if k.tag == 'NodeArray' and k.attrs.get('Link') and k.attrs.get('index') == 'Use']
    if not use: return None
    return node_tree(C, use[0], seen)
NODE_CLASSES = ['CRequirementCountUnit', 'CRequirementCountUpgrade', 'CRequirementAnd', 'CRequirementOr', 'CRequirementNot', 'CRequirementEq',
                'CRequirementCountBehavior', 'CRequirementConst', 'CRequirementLT', 'CRequirementGT', 'CRequirementGTE', 'CRequirementLTE',
                'CRequirementAllowUnit', 'CRequirementSum', 'CRequirementCountAbil', 'CRequirementNE']
def node_tree(C, nid, seen):
    for cls in NODE_CLASSES:
        n = C.get(cls, nid)
        if n is None: continue
        if cls == 'CRequirementCountUnit':
            c = sub(n, 'Count'); return {'unit': c.attrs.get('Link') if c else None, 'state': c.attrs.get('State') if c else None}
        if cls == 'CRequirementCountUpgrade':
            c = sub(n, 'Count'); return {'upgrade': c.attrs.get('Link') if c else None}
        if cls in ('CRequirementAnd', 'CRequirementOr'):
            ops = [node_tree(C, k.attrs['value'], seen) for k in n.kids if k.tag == 'OperandArray' and 'value' in k.attrs]
            return {'and' if cls.endswith('And') else 'or': [o for o in ops if o]}
        if cls == 'CRequirementNot':
            ops = [node_tree(C, k.attrs['value'], seen) for k in n.kids if k.tag == 'OperandArray' and 'value' in k.attrs]
            return {'not': ops[0] if ops else None}
        if cls in ('CRequirementEq', 'CRequirementLT', 'CRequirementGT', 'CRequirementGTE', 'CRequirementLTE', 'CRequirementNE', 'CRequirementSum'):
            ops = [node_tree(C, k.attrs['value'], seen) for k in n.kids if k.tag == 'OperandArray' and 'value' in k.attrs]
            return {'cmp': cls.replace('CRequirement', ''), 'of': [o for o in ops if o]}
        return {'other': cls.replace('CRequirement', '')}
    return None

def leaves(e, out=None, neg=False):
    out = out if out is not None else {'units': set(), 'upgrades': set()}
    if not e: return out
    if 'unit' in e and e['unit'] and not neg: out['units'].add(e['unit'])
    if 'upgrade' in e and e['upgrade'] and not neg: out['upgrades'].add(e['upgrade'])
    for k in ('and', 'or', 'of'):
        for x in e.get(k, []): leaves(x, out, neg)
    if 'not' in e: leaves(e['not'], out, True)
    return out

def unit_info(C, uid):
    u = C.get('CUnit', uid)
    if u is None: return None
    attrs = {k.attrs.get('index') for k in u.kids if k.tag == 'Attributes' and k.attrs.get('value') == '1'}
    abil = []
    for k in u.kids:
        if k.tag == 'AbilArray' and k.attrs.get('Link') and k.attrs.get('removed') != '1': abil.append(k.attrs['Link'])
    cost = {k.attrs.get('index'): float(k.attrs.get('value', 0)) for k in u.kids if k.tag == 'CostResource' and k.attrs.get('value')}
    race = val(u, 'Race')
    card = sorted({b.attrs.get('AbilCmd') for cl in u.kids if cl.tag == 'CardLayouts' for b in cl.kids
                   if b.tag == 'LayoutButtons' and b.attrs.get('AbilCmd')})
    return dict(card=card, race=race, attrs=sorted(a for a in attrs if a), abilities=abil, cost=cost, food=val(u, 'Food'),
                name=C.strings.get('Unit/Name/' + uid), parent=u.attrs.get('parent') or None,
                flags=sorted(k.attrs.get('index') for k in u.kids if k.tag == 'FlagArray' and k.attrs.get('value') == '1'))

def abil_edges(C, aid):
    """Edges of one ability: list of dict(kind, target, requirement, time, button)."""
    for cls in ('CAbilBuild', 'CAbilTrain', 'CAbilMorph', 'CAbilResearch', 'CAbilWarpTrain', 'CAbilArchonWarp', 'CAbilMergeable', 'CAbilTransform'):
        a = C.get(cls, aid)
        if a is None: continue
        out = []
        for k in a.kids:
            if k.tag != 'InfoArray' or k.attrs.get('removed') == '1': continue
            btn = sub(k, 'Button'); su = sub(k, 'Unit')
            tgt = k.attrs.get('Unit') or (su.attrs.get('value') if su is not None and su.attrs.get('removed') != '1' else None)
            up = k.attrs.get('Upgrade') or (sub(k, 'Upgrade').attrs.get('value') if sub(k, 'Upgrade') else None)
            req = (btn.attrs.get('Requirements') if btn else None) or k.attrs.get('Requirements')
            t = k.attrs.get('Time') or (sub(k, 'Time').attrs.get('value') if sub(k, 'Time') else None)
            if cls in ('CAbilMorph', 'CAbilTransform') and not req:
                for c in a.kids:
                    if c.tag == 'CmdButtonArray' and c.attrs.get('index') in ('Execute', None) and c.attrs.get('Requirements'): req = c.attrs['Requirements']
            out.append(dict(index=k.attrs.get('index'), kind=cls[5:], target=tgt, upgrade=up, requirement=req, time=float(t) if t else None,
                            state=(btn.attrs.get('State') if btn else None), face=(btn.attrs.get('DefaultButtonFace') if btn else None)))
        if cls == 'CAbilArchonWarp' and not out:
            out.append(dict(index='Execute', kind='ArchonWarp', target='Archon', upgrade=None, requirement=None, time=None, state=None, face=None))
        return cls[5:], out
    return None, []

def scan(base):
    result = {}
    for ver, mods in STACKS.items():
        C = Catalog(mods, base)
        units = {u: unit_info(C, u) for u in C.ids('CUnit')}
        # ability -> units carrying it
        carriers = {}
        for u, i in units.items():
            if not i: continue
            for a in i['abilities']: carriers.setdefault(a, []).append(u)
        edges = []
        for aid in sorted({a for (c, a) in C.raw if c in ('CAbilBuild', 'CAbilTrain', 'CAbilMorph', 'CAbilResearch', 'CAbilWarpTrain', 'CAbilArchonWarp', 'CAbilMergeable')}):
            kind, es = abil_edges(C, aid)
            for e in es:
                for p in carriers.get(aid, []):
                    card = set(units[p]['card'])
                    vis = ('%s,%s' % (aid, e['index'])) in card or ((e['index'] is None or kind in ('Morph', 'Transform')) and ('%s,Execute' % aid) in card)
                    edges.append(dict(producer=p, ability=aid, visible=vis, **e))
        reqs = {}
        for rid in C.ids('CRequirement'):
            t = req_tree(C, rid)
            if t: reqs[rid] = t
        # abilities with research/building requirements on their command buttons (unit abilities that need tech)
        gated = []
        for cls in C.classes('CAbil'):
            for aid in C.ids(cls):
                a = C.get(cls, aid)
                for k in a.kids:
                    if k.tag == 'CmdButtonArray' and k.attrs.get('Requirements') and carriers.get(aid):
                        gated.append(dict(ability=aid, cmd=k.attrs.get('index'), face=k.attrs.get('DefaultButtonFace'), requirement=k.attrs['Requirements'], units=sorted(carriers[aid])))
        upgrades = {}
        for uid in C.ids('CUpgrade'):
            up = C.get('CUpgrade', uid)
            upgrades[uid] = dict(name=C.strings.get('Upgrade/Name/' + uid), race=val(up, 'Race'), parent=up.attrs.get('parent') or None)
        result[ver] = dict(units={u: i for u, i in units.items() if i}, edges=edges, requirements=reqs, gated=gated, upgrades=upgrades,
                           layers=mods)
    return result

RACES = {'Terr': 'Terran', 'Zerg': 'Zerg', 'Prot': 'Protoss'}
START = {'Terr': ['SCV', 'CommandCenter'], 'Zerg': ['Drone', 'Hatchery', 'Larva'], 'Prot': ['Probe', 'Nexus']}
BUILD_KINDS = ('Build', 'Train', 'Morph', 'WarpTrain', 'Merge')
# present in the shipped data but not part of the standard multiplayer version (checked against the card: the card still shows them)
EXCLUDE = {
    'WarHound': (('wol', 'hots', 'lotv'), 'Warhound: beta/campaign leftover that never shipped in standard multiplayer (replaced by the Cyclone in LotV)'),
    'MothershipCore': (('lotv',), 'Mothership Core was removed with Legacy of the Void; the Mothership needs only a Fleet Beacon again (data kept for Co-op/legacy)'),
}
# upgrade ids whose research button is still on the Armory card in a later layer but replaced by the combined upgrade of that version
UPGRADE_EXCLUDE = {
    'hots': ['TerranVehicleWeaponsLevel2', 'TerranVehicleWeaponsLevel3', 'TerranShipWeaponsLevel1', 'TerranShipWeaponsLevel2', 'TerranShipWeaponsLevel3'],
    'lotv': ['TerranVehicleArmorsLevel1', 'TerranVehicleArmorsLevel2', 'TerranVehicleArmorsLevel3', 'TerranShipArmorsLevel1', 'TerranShipArmorsLevel2', 'TerranShipArmorsLevel3'],
}
# research entries kept in the data with a caveat (checked against the local button and requirement links, 2026-12-09)
RESEARCH_NOTES = {
    ('lotv', 'ReaperSpeed'): 'Nitro Packs: the Barracks Tech Lab card button (MercCompoundResearch, state Restricted) and the requirement link (needs a Factory) are intact in the layered data, so it stays in the tree; the data cannot show whether a later balance patch pulled it from ladder play',
    ('lotv', 'LiberatorMorph'): 'Liberator defender-mode research: the Starport Tech Lab card button (face ResearchLiberatorAGMode) exists and the requirement link resolves to no extra building; the data cannot show whether a later patch removed the research from ladder play',
}
# transient forms (modes, burrowed/sieged/uprooted states, cocoons) - they are reached by morphing, not built or trained
FORM_SUFFIX = ('Burrowed', 'Sieged', 'Uprooted', 'Lowered', 'Phasing', 'Cocoon', 'AP', 'Assault', 'Fighter', 'AG', 'SiegeMode', 'Egg', 'Overcharged', 'Trap', 'BurrowedMP')
NOT_FORM = {'VikingFighter'}   # real unit although the id ends like a mode name
# curated tier tables (BW tech_tiers style): top = held back until the finale, middle = held back in early chapters
ALIASES = {  # requirement leaves that mean 'this building or any of its upgraded / lifted variants'
    'Alias_Barracks': ['Barracks', 'BarracksFlying'], 'Alias_CommandCenter': ['CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'CommandCenterFlying', 'OrbitalCommandFlying'],
    'Alias_Factory': ['Factory', 'FactoryFlying'], 'Alias_Starport': ['Starport', 'StarportFlying'], 'Alias_SupplyDepot': ['SupplyDepot', 'SupplyDepotLowered'],
    'Alias_TechLab': ['BarracksTechLab', 'FactoryTechLab', 'StarportTechLab'], 'Alias_Gateway': ['Gateway', 'WarpGate'],
    'Alias_Hatchery': ['Hatchery', 'Lair', 'Hive'], 'Alias_Lair': ['Lair', 'Hive'], 'Alias_Spire': ['Spire', 'GreaterSpire'], 'Alias_HydraliskDen': ['HydraliskDen'],
}
TIERS = {
    'Terran': {'top': ['FusionCore', 'GhostAcademy', 'Ghost', 'Battlecruiser', 'Thor', 'ThorAP', 'Liberator', 'LiberatorAG', 'Raven'],
               'middle': ['Factory', 'Starport', 'Armory', 'FactoryTechLab', 'FactoryReactor', 'StarportTechLab', 'StarportReactor', 'SiegeTank', 'SiegeTankSieged', 'Cyclone', 'WidowMine', 'WidowMineBurrowed', 'HellionTank', 'Medivac', 'VikingFighter', 'VikingAssault', 'Banshee', 'SensorTower', 'PlanetaryFortress', 'OrbitalCommand']},
    'Zerg': {'top': ['Hive', 'InfestationPit', 'GreaterSpire', 'UltraliskCavern', 'Ultralisk', 'BroodLord', 'Viper', 'Infestor', 'NydusNetwork', 'NydusCanal', 'SwarmHostMP'],
             'middle': ['Lair', 'HydraliskDen', 'Hydralisk', 'Spire', 'Mutalisk', 'Corruptor', 'LurkerDenMP', 'LurkerMP', 'Overseer', 'OverlordTransport', 'Ravager', 'Queen']},
    'Protoss': {'top': ['TemplarArchive', 'DarkShrine', 'FleetBeacon', 'HighTemplar', 'DarkTemplar', 'Archon', 'Carrier', 'Mothership', 'Tempest', 'RoboticsBay', 'Colossus', 'Disruptor'],
                'middle': ['TwilightCouncil', 'RoboticsFacility', 'Stargate', 'Immortal', 'Observer', 'Phoenix', 'VoidRay', 'Oracle', 'WarpPrism', 'Sentry', 'Adept', 'MothershipCore']},
}

def norm(e, neg=False):
    """requirement tree without comparison noise: {'unit': id} | {'upgrade': id} | {'and': [..]} | {'or': [..]}; negated parts are dropped"""
    if not e or neg: return None
    if 'unit' in e: return {'unit': e['unit']} if e['unit'] else None
    if 'upgrade' in e: return {'upgrade': e['upgrade']} if e['upgrade'] else None
    for k, kk in (('and', 'and'), ('or', 'or'), ('of', 'and')):
        if k in e:
            xs = [x for x in (norm(y) for y in e[k]) if x]
            if not xs: return None
            return xs[0] if len(xs) == 1 else {kk: xs}
    return None

# Expected standard multiplayer roster per version (names as listed on Liquipedia's 'Units (<version>)' pages; the pages could not be fetched from the
# box, so these lists were written from knowledge and are a regression guard for the scan, not a quotation). Helper entries the scan also lists
# (Larva, creep tumor, Nydus Worm, stasis trap, ...) are in HELPERS.
EXPECTED = {
    'Terran': dict(wol=['SCV', 'Marine', 'Marauder', 'Reaper', 'Ghost', 'Hellion', 'SiegeTank', 'Thor', 'Medivac', 'VikingFighter', 'Banshee', 'Raven', 'Battlecruiser'],
                   hots=['HellionTank', 'WidowMine'], lotv=['Cyclone', 'Liberator'], drop_lotv=[]),
    'Zerg': dict(wol=['Drone', 'Overlord', 'Overseer', 'Queen', 'Zergling', 'Baneling', 'Roach', 'Hydralisk', 'Mutalisk', 'Corruptor', 'BroodLord', 'Infestor', 'Ultralisk'],
                 hots=['SwarmHostMP', 'Viper'], lotv=['Ravager', 'LurkerMP', 'OverlordTransport'], drop_lotv=[]),
    'Protoss': dict(wol=['Probe', 'Zealot', 'Stalker', 'Sentry', 'HighTemplar', 'DarkTemplar', 'Archon', 'Immortal', 'Colossus', 'Observer', 'WarpPrism', 'Phoenix', 'VoidRay', 'Carrier', 'Mothership'],
                    hots=['Oracle', 'Tempest', 'MothershipCore'], lotv=['Adept', 'Disruptor'], drop_lotv=['MothershipCore']),
}
EXPECTED_BUILDINGS = {
    'Terran': dict(wol=['CommandCenter', 'OrbitalCommand', 'PlanetaryFortress', 'SupplyDepot', 'Refinery', 'Barracks', 'EngineeringBay', 'Bunker', 'MissileTurret', 'SensorTower', 'Factory', 'GhostAcademy', 'Armory', 'Starport', 'FusionCore'], hots=[], lotv=[]),
    'Zerg': dict(wol=['Hatchery', 'Lair', 'Hive', 'Extractor', 'SpawningPool', 'EvolutionChamber', 'RoachWarren', 'BanelingNest', 'SpineCrawler', 'SporeCrawler', 'HydraliskDen', 'InfestationPit', 'Spire', 'GreaterSpire', 'UltraliskCavern', 'NydusNetwork'], hots=[], lotv=['LurkerDenMP']),
    'Protoss': dict(wol=['Nexus', 'Pylon', 'Assimilator', 'Gateway', 'WarpGate', 'Forge', 'PhotonCannon', 'CyberneticsCore', 'TwilightCouncil', 'RoboticsFacility', 'RoboticsBay', 'Stargate', 'FleetBeacon', 'TemplarArchive', 'DarkShrine'], hots=[], lotv=['ShieldBattery']),
}
HELPERS = ['Larva', 'CreepTumorQueen', 'NydusCanal', 'NydusCanalAttacker', 'OracleStasisTrap']

def expected(race, version, table):
    v = ['wol', 'hots', 'lotv']; out = []
    for x in v[:v.index(version) + 1]: out += table[race].get(x, [])
    if version == 'lotv': out = [u for u in out if u not in table[race].get('drop_lotv', [])]
    return out

def strip_self(e, uid):
    """drop requirement leaves that name the produced unit itself (uniqueness rules such as 'only one Mothership', Eq count 0)"""
    if not e: return e
    if 'unit' in e: return None if e['unit'] == uid else e
    for k in ('and', 'or', 'of'):
        if k in e:
            xs = [x for x in (strip_self(y, uid) for y in e[k]) if x]
            return dict(e, **{k: xs}) if xs else None
    if 'not' in e: return e
    return e

def expr_text(e):
    if not e: return ''
    if 'unit' in e: return e['unit'] or '?'
    if 'upgrade' in e: return 'upgrade:' + (e['upgrade'] or '?')
    if 'and' in e:
        xs = [t for t in (expr_text(x) for x in e['and']) if t]
        return xs[0] if len(xs) == 1 else ('(' + ' & '.join(xs) + ')' if xs else '')
    if 'or' in e:
        xs = [t for t in (expr_text(x) for x in e['or']) if t]
        return xs[0] if len(xs) == 1 else ('(' + ' | '.join(xs) + ')' if xs else '')
    if 'not' in e: return '!' + expr_text(e['not'])
    if 'cmp' in e: return ''
    return ''

def curate(raw):
    out = {}
    for ver, d in raw.items():
        U = d['units']; reqs = d['requirements']; E = [e for e in d['edges'] if e['visible'] and e['kind'] in BUILD_KINDS and e['target'] in U]
        # Archon: High Templar / Dark Templar merge (CAbilMerge ArchonWarp)
        if 'ArchonWarp' in U.get('HighTemplar', {}).get('abilities', []) and 'Archon' in U:
            for p in ('HighTemplar', 'DarkTemplar'):
                E.append(dict(producer=p, ability='ArchonWarp', kind='Merge', target='Archon', requirement=None, time=12.0, index='Execute', visible=True, upgrade=None, state=None, face='AWrp'))
        res = {'layers': d['layers'], 'races': {}}
        for r, rn in RACES.items():
            seen = set(START[r]); q = list(START[r])
            while q:
                p = q.pop()
                for e in E:
                    t = e['target']
                    if e['producer'] == p and t not in seen and (U[t]['race'] in (r, None)) and not (t in EXCLUDE and ver in EXCLUDE[t][0]) and not t.startswith('Changeling'):
                        seen.add(t); q.append(t)
            def req_of(rid, me=None):
                e = strip_self(reqs.get(rid), me) if rid else None
                lf = leaves(e)
                return dict(id=rid, expr=expr_text(e) or ' & '.join(sorted(lf['units']) + ['upgrade:' + u for u in sorted(lf['upgrades'])]), tree=norm(e), units=sorted(lf['units']), upgrades=sorted(lf['upgrades'])) if rid else None
            ents = {}
            for uid in sorted(seen):
                i = U[uid]; struct = 'Structure' in i['attrs']
                form = uid not in NOT_FORM and uid.endswith(FORM_SUFFIX) and not struct or uid.endswith(('Uprooted', 'Lowered', 'Phasing', 'Overcharged', 'Cocoon', 'Egg'))
                kind = 'building' if struct and not form else ('form' if form else 'unit')
                if uid in ('Reactor', 'TechLab') or uid.endswith(('Reactor', 'TechLab')): kind = 'addon'
                if uid in ('CreepTumor', 'CreepTumorQueen', 'CreepTumorBurrowed'): kind = 'building'
                prod = []
                for e in E:
                    if e['target'] == uid and e['producer'] in seen:
                        how = {'Build': 'build', 'Train': 'train', 'Morph': 'morph', 'WarpTrain': 'warp', 'Merge': 'merge'}[e['kind']]
                        prod.append(dict(producer=e['producer'], ability=e['ability'], how=how, time=e['time'], requires=req_of(e['requirement'], uid)))
                seenp = set(); pr2 = []
                for x in prod:
                    if x['producer'] in seen and x['how'] == 'morph' and U[x['producer']] and ((x['producer'].endswith(FORM_SUFFIX) and x['producer'] not in NOT_FORM) or x['producer'] in ('SupplyDepotLowered',)) and kind != 'form': continue
                    k = (x['producer'], x['ability'], x['how'], (x['requires'] or {}).get('id'))
                    if k not in seenp: seenp.add(k); pr2.append(x)
                ents[uid] = dict(name=i['name'] or uid, kind=kind, supply=(-float(i['food']) if i['food'] and not struct else None) if i['food'] else None,
                                 cost={k.lower(): v for k, v in i['cost'].items()}, produced_by=pr2,
                                 tier='top' if uid in TIERS[rn]['top'] else ('middle' if uid in TIERS[rn]['middle'] else 'early'))
            # derived: morphs
            for uid, en in ents.items():
                en['morphs_to'] = sorted({x2 for x2, e2 in ents.items() for p in e2['produced_by'] if p['producer'] == uid and (p['how'] in ('morph', 'merge') or (p['how'] == 'train' and en['kind'] in ('unit', 'form') and uid != 'Larva'))})
            # research
            rs = {}
            for e in d['edges']:
                if e['visible'] and e['kind'] == 'Research' and e['upgrade'] and e['producer'] in seen and e['upgrade'] not in UPGRADE_EXCLUDE.get(ver, ()):
                    rs[e['upgrade']] = dict(name=d['upgrades'].get(e['upgrade'], {}).get('name') or e['face'] or e['upgrade'], researched_at=e['producer'],
                                            ability=e['ability'], time=e['time'], requires=req_of(e['requirement']), **({'note': RESEARCH_NOTES[(ver, e['upgrade'])]} if (ver, e['upgrade']) in RESEARCH_NOTES else {}))
            gated = []
            for g in d['gated']:
                us = [u for u in g['units'] if u in seen]
                if not us: continue
                e = reqs.get(g['requirement']); lf = leaves(e)
                if lf['upgrades'] or lf['units']:
                    gated.append(dict(ability=g['ability'], face=g['face'], units=us, requires=dict(id=g['requirement'], expr=expr_text(e) or ' & '.join(sorted(lf['units']) + ['upgrade:' + u for u in sorted(lf['upgrades'])]), tree=norm(e), units=sorted(lf['units']), upgrades=sorted(lf['upgrades']))))
            res['races'][rn] = dict(entries=ents, research=rs, gated_abilities=gated)
        out[ver] = res
    return out

def diff(cur):
    out = {}
    for a, b in (('wol', 'hots'), ('hots', 'lotv'), ('wol', 'lotv')):
        d = {}
        for rn in RACES.values():
            A = cur[a]['races'][rn]; B = cur[b]['races'][rn]
            ea, eb = A['entries'], B['entries']
            chg = []
            for k in sorted(set(ea) & set(eb)):
                pa = sorted((x['producer'], x['how'], (x['requires'] or {}).get('expr', '')) for x in ea[k]['produced_by'])
                pb = sorted((x['producer'], x['how'], (x['requires'] or {}).get('expr', '')) for x in eb[k]['produced_by'])
                if pa != pb: chg.append(dict(id=k, before=[list(x) for x in pa], after=[list(x) for x in pb]))
            d[rn] = dict(added=sorted(set(eb) - set(ea)), removed=sorted(set(ea) - set(eb)), research_added=sorted(set(B['research']) - set(A['research'])),
                         research_removed=sorted(set(A['research']) - set(B['research'])), requirement_changes=chg)
        out['%s_to_%s' % (a, b)] = d
    return out

if __name__ == '__main__':
    ref = sys.argv[1] if len(sys.argv) > 1 else '/workspace/starcraft2/ref'
    raw = scan(ref); cur = curate(raw)
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    doc = dict(
        note=('Standard SC2 multiplayer tech trees per version, derived by tools/scan_techtree.py from the local game data (ids, names, requirement links; '
              'nothing copied verbatim). wol = Core+Liberty+LibertyMulti, hots = + Swarm+SwarmMulti, lotv = + Void+VoidMulti+BalanceMulti (current multiplayer '
              'patch of the local data). Buttons hidden on the unit card are dropped. Values (cost, time) are the data of that stack, i.e. current-patch balance, '
              'not the historic patch numbers; availability, producers and requirement links are what the table is for.'),
        aliases=ALIASES, upgrade_exclusions={k: list(v) for k, v in UPGRADE_EXCLUDE.items()}, helpers=HELPERS, expected_units={r: {v: expected(r, v, EXPECTED) for v in ('wol', 'hots', 'lotv')} for r in RACES.values()}, expected_buildings={r: {v: expected(r, v, EXPECTED_BUILDINGS) for v in ('wol', 'hots', 'lotv')} for r in RACES.values()}, exclusions={k: dict(versions=list(v[0]), reason=v[1]) for k, v in EXCLUDE.items()},
        tiers=TIERS, versions=cur, differences=diff(cur), sources=[])
    json.dump(doc, open(os.path.join(root, 'data', 'techtrees.json'), 'w'), indent=1, sort_keys=False)
    for v, d in cur.items():
        for rn, r in d['races'].items():
            k = {}
            for e in r['entries'].values(): k[e['kind']] = k.get(e['kind'], 0) + 1
            print(v, rn, k, 'research', len(r['research']), 'gated', len(r['gated_abilities']))
