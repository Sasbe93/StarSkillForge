"""High-level map builder. One object describes a whole map; build() writes an editor-format .SC2Map.

    from sc2forge.mission import MapProject
    m = MapProject('Ridge Signal', 128, 128, tileset='VolcanoIsle', kind='mission')
    m.terrain.level(m.terrain.blob(30, 30, 18), 2); m.terrain.ramp(44, 44, 4)
    m.player(1, 'Terr', 'Ridge Militia', start=(30.5, 30.5)); m.computer(2, 'Zerg', 'Ash Brood', start=(98.5, 98.5))
    m.base((30.5, 30.5), 'SW', owner=1, hall='CommandCenter', workers=12)
    m.say('L01', 'Marine', 'Sergeant Hale', 'The relay is up. Hold the ridge.')
    m.mission_code('void vsf_MissionStart () { vsf_Say("VSF_L01", "Marine", ...); }')
    m.build('output/RidgeSignal/RidgeSignal.SC2Map')
"""
import json, math, os, random, hashlib, re
import numpy as np
from . import mpq, components, terrain as T, triggers, mapinfo, voice, custom as CU

RACE = {'Terr': ('CommandCenter', 'SCV', 'SupplyDepot'), 'Zerg': ('Hatchery', 'Drone', 'Overlord'), 'Prot': ('Nexus', 'Probe', 'Pylon')}
# Measured standard main-base arc (docs/terrain/base-layout.md): offsets from the hall centre, minerals facing 'NW'.
MINERAL_ARC = [(-7.5, 1.0), (-6.5, 0.0), (-6.5, 2.0), (-6.5, 4.0), (-5.5, 5.0), (-4.5, 6.0), (-1.5, 6.0), (-0.5, 7.0)]
GEYSER_ARC = [(-7.0, -3.0), (3.0, 7.0)]
# Structure footprints in cells (side length); decorate keeps doodads off them, check building_placement uses them.
BUILD_FOOT = {'CommandCenter': 5, 'OrbitalCommand': 5, 'PlanetaryFortress': 5, 'Hatchery': 5, 'Lair': 5, 'Hive': 5, 'Nexus': 5,
              'Barracks': 3, 'Factory': 3, 'Starport': 3, 'EngineeringBay': 3, 'Armory': 3, 'Bunker': 3, 'GhostAcademy': 3, 'FusionCore': 3,
              'SpawningPool': 3, 'EvolutionChamber': 3, 'RoachWarren': 3, 'Gateway': 3, 'Forge': 3, 'CyberneticsCore': 3,
              'SupplyDepot': 2, 'SupplyDepotLowered': 2, 'MissileTurret': 2, 'SpineCrawler': 2, 'SporeCrawler': 2, 'Pylon': 2, 'PhotonCannon': 2,
              'BarracksReactor': 2, 'BarracksTechLab': 2, 'FactoryReactor': 2, 'FactoryTechLab': 2, 'StarportReactor': 2, 'StarportTechLab': 2,
              'SensorTower': 1, 'BanelingNest': 3, 'HydraliskDen': 3, 'InfestationPit': 3, 'UltraliskCavern': 3, 'LurkerDenMP': 3,
              'Spire': 2, 'GreaterSpire': 2, 'NydusNetwork': 3, 'Starport': 3, 'Refinery': 3, 'Extractor': 3, 'Assimilator': 3}
FACING = {'NW': (1, 1), 'NE': (-1, 1), 'SW': (1, -1), 'SE': (-1, -1)}
RUNTIME = open(os.path.join(os.path.dirname(__file__), 'galaxy_runtime.galaxy')).read()
DEFAULT_DIFFICULTY = {'ai': {'easy': 3, 'normal': 5, 'hard': 6, 'brutal': 7}, 'scale': {'easy': 70, 'normal': 100, 'hard': 130, 'brutal': 160}}

# Doodad size classes (docs/doodads.md). Blizzard's Mar Sara campaign map (measured, numbers only): about 6 % large
# rocks, a third small rocks/props, scales mostly 0.8-1.2. Unknown names are classified by their wording.
SIZE_WORDS = {'large': ('Large', 'Giant', 'Huge', 'Formation', 'CliffDoodad', 'CliffStructure', 'Curtain', 'HexColumns', 'Spires',
                        'Temple', 'Building', 'Archway', 'Statue'),
              'small': ('Small', 'Props', 'Foliage', 'Bones', 'Brush', 'Weed', 'Flower', 'Debris', 'Underbrush', 'Crops',
                        'Banner', 'Crack', 'Plant', 'Shrub')}
SCALE = {'small': (0.7, 1.2), 'medium': (0.8, 1.15), 'large': (0.75, 1.1)}
FOOTPRINT = {'small': 0.6, 'medium': 1.2, 'large': 2.5}

# Doodad types the engine reports errors for (verified in the user's game), with the reason. A forge map must not
# place them (GEN-DOOD-01, check doodad_types). Blizzard's own maps use SmokePillarsTall, SmokeEruption, SmokeEmbersMedium
# and SmokeMedium for smoke; no Blizzard ladder or campaign map places a SmokeStack_* actor.
BLOCKED_DOODADS = {'SmokeStack_': 'model has zero bounds ("Model produces empty (zero) bounds", red error at mission start '
                                  'in Kessel\'s Rest); use SmokePillarsTall, SmokeEruption, SmokeEmbersMedium or SmokeMedium'}
_BLIZ_DOODADS = None
def blizzard_doodads():
    """{type: {'count', 'maps'}} of doodad types placed on Blizzard ladder and campaign maps (names and counts only)."""
    global _BLIZ_DOODADS
    if _BLIZ_DOODADS is None:
        d = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'blizzard_doodads.json')))
        _BLIZ_DOODADS = {}
        for part in ('ladder', 'campaign'):
            for k, v in d[part].items():
                e = _BLIZ_DOODADS.setdefault(k, {'count': 0, 'maps': 0}); e['count'] += v['count']; e['maps'] += v['maps']
    return _BLIZ_DOODADS
def blocked_doodad(t):
    for k, why in BLOCKED_DOODADS.items():
        if t.startswith(k): return why
    return None

# Solid-looking doodads (rocks, cliff pieces, formations, spires). Without an actor footprint units walk through them
# (Kessel's Rest: Rock_Cliff_Chunks and MarSaraCliffDoodadLarge on walkable ground looked impassable but were not).
# Blizzard paints no-pathing (CellAttribute_Pnp) under such doodads; the forge does not paint pathing, so it keeps
# footprint-less solid doodads off walkable ground (GEN-DOOD-03, check walkthrough_rocks).
SOLID_WORDS = ('Rock', 'Cliff', 'Formation', 'Boulder', 'Chunks', 'Stalagmite', 'Spire', 'Pillar', 'Column',
               # Hollin Reach v1: a giant ice formation and crystal clusters were walk-through (no ice words here)
               'Crystal', 'Spike', 'Glacier', 'Shard', 'Mountain', 'Icicle', 'Stalactite', 'Mesa', 'Sheared', 'Tower')
# Visual radius (cells, at scale 1) of a solid doodad by size class; giants named Tall/Tower/Mountain/Upright/Glacier
# count as large. v1 tested only 1 cell around the centre, so a 3-5 cell formation stood mostly on open floor.
SOLID_R = {'small': 0.8, 'medium': 1.5, 'large': 3.0}
BIG_WORDS = ('Tall', 'Tower', 'Mountain', 'Upright', 'Glacier', 'Large', 'Giant', 'Huge')
def solid_radius(t, sc=1.0):
    c = 'large' if any(w in t for w in BIG_WORDS) else doodad_size(t)
    return SOLID_R[c] * float(sc)
def solid_disc(t, x, y, sc, shape):
    """Cells [(i, j)] under the visual disc of a solid doodad."""
    Hc, Wc = shape; r = solid_radius(t, sc); out = []
    for j in range(int(y - r) - 1, int(y + r) + 2):
        for i in range(int(x - r) - 1, int(x + r) + 2):
            if 0 <= i < Wc and 0 <= j < Hc and math.hypot(i + 0.5 - x, j + 0.5 - y) <= r: out.append((i, j))
    return out
FLAT_WORDS = ('Small', 'Debris', 'Pebble', 'Crack', 'Dirt', 'Decal', 'Rubble', 'Gravel', 'Sand', 'Puddle', 'Ground', 'Floor', 'Light')
_FOOT = None
SOLID_WALK_SHARE = 0.34
def doodad_footprint(t):
    global _FOOT
    if _FOOT is None: _FOOT = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'doodad_footprints.json')))['types']
    return (_FOOT.get(t) or {}).get('footprint')
def walkthrough_solid(t):
    """True for a solid-looking doodad type without a footprint (units would walk through it)."""
    return any(w in t for w in SOLID_WORDS) and not any(w in t for w in FLAT_WORDS) and not doodad_footprint(t)

def doodad_size(t):
    for c in ('large', 'small'):
        if any(w in t for w in SIZE_WORDS[c]): return c
    return 'medium'

def base_reserved_mask(W, H, bases, starts=(), ramps=(), core=False):
    """Bool [y, x] cell mask of the areas that must stay free of doodads (see MapProject.reserved_mask).
    core=True: only the hall square + margin, the area between hall and resource centres and the geyser
    footprints (what the check enforces; Blizzard ladder maps do place doodads behind the mineral line)."""
    from scipy.spatial import Delaunay
    yy, xx = np.mgrid[0:H, 0:W]; cx, cy = xx + 0.5, yy + 0.5
    m = np.zeros((H, W), bool)
    for b in bases:
        hx, hy = b['hall']
        m |= (np.abs(cx - hx) <= 4.5) & (np.abs(cy - hy) <= 4.5)            # 5x5 hall + 2-cell margin
        pts = [(hx + dx, hy + dy) for dx in (-2.5, 2.5) for dy in (-2.5, 2.5)]
        for (x, y) in list(b['minerals']) + list(b['geysers']):
            if core:
                if (x, y) in b['geysers']: m |= (np.abs(cx - x) <= 1.5) & (np.abs(cy - y) <= 1.5)
                pts.append((x, y)); continue
            r = 1.5 if (x, y) in b['minerals'] else 3.0
            m |= (np.abs(cx - x) <= r + 1.0) & (np.abs(cy - y) <= r)
            pts += [(x + dx, y + dy) for dx in (-1, 1) for dy in (-1, 1)]
        tri = Delaunay(np.array(pts))                                         # hall-to-resources area = worker paths
        m |= (tri.find_simplex(np.stack([cx.ravel(), cy.ravel()], 1)) >= 0).reshape(H, W)
    for (x, y) in starts: m |= (np.abs(cx - x) <= 4.5) & (np.abs(cy - y) <= 4.5)
    for (x, y) in ramps: m |= np.hypot(cx - x, cy - y) <= 6.0
    return m

def stray_cuts(shot_list, near=6.0, min_away=2.5):
    """Camera jumps that read as a glitch (Hollin Reach v1 intro: Tracer 0.8 s, back to the worm 0.8 s, right before
    the worm died): a shot that leaves a place and comes back to it while the shot in between is shorter than
    min_away seconds (blend + hold) and carries no line. shot_list rows: [x, y, blend, hold, lines spoken before]."""
    out = []
    for i in range(1, len(shot_list) - 1):
        a, b, n = shot_list[i - 1], shot_list[i], shot_list[i + 1]
        back = ((a[0] - n[0]) ** 2 + (a[1] - n[1]) ** 2) ** 0.5 <= near
        away = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 > near
        if back and away and b[2] + b[3] < min_away and n[4] == b[4]:
            out.append('stray camera cut to (%.0f, %.0f) for %.1f s and back (a jump, not a shot; hold a shot at least %.1f s or speak a line in it)' % (b[0], b[1], b[2] + b[3], min_away))
    return out

class MapProject:
    def __init__(self, title, width, height, tileset='MarSaraEx2', kind='mission', seed=None, playable_margin=8):
        self.title, self.kind = title, kind
        self.seed = seed if seed is not None else int(hashlib.md5(title.encode()).hexdigest()[:8], 16)
        self.rng = random.Random(self.seed)
        self.terrain = T.Terrain(width, height, tileset, base_level=1, seed=self.seed)
        m = playable_margin; self.playable = (m, m, width - m, height - m)
        self.players = {}; self.units = []; self.doodads = []; self.points = []; self.regions = []; self.deps = list(components.DEPENDENCIES)
        self.lines = []; self.code = ''; self.difficulty = json.loads(json.dumps(DEFAULT_DIFFICULTY))
        self.description = ''; self.used_ids = set(); self.pick_timeout = 20
        self.bases = []                      # every hall spot with its resources (kept free of doodads, checked)
        self.start_resources = {'minerals': 50, 'gas': 0}   # per player at mission start (melee default 50/0)
        self.time_of_day = '12:00:00'        # fixed daylight for the tileset lighting (None = engine default)
        self.tech_rules = {}                 # player -> deny_units / deny_upgrades / add_levels (MapProject.tech)
        self.unit_setup = []                 # (unit id, life, invulnerable) applied by vsf_UnitSetup at map init
        self.routes = []                     # (name, from xy, to xy): main attack routes measured by check mission_routes
        self.chokes = []                     # (name, x, y, r): deliberate narrow spots excluded from the route width
        self.quests = []                     # side quests (MIS-SIDE-01), see side_quest()
        self.speakers = {}                   # name -> dict(name, unit, voice, gender) (MIS-VOICE-04, safety.py)
        self.safety = []                     # rescues and repair sites (MIS-RESCUE-01/02, safety.py)
        self.wave_paths = []                 # scripted attack paths (wave_path)
        self.wave_budget = None              # wave timelines, phases and surges per difficulty (wave_timeline, MIS-DIFF-05)
        self.remake = []                     # source areas of a remake (GEN-REMAKE-01)
        self.counters = []                   # live on-screen counters (MapProject.counter, check live_counters)
        self.countdowns = []                 # visible countdowns with an expiry handler (MapProject.countdown, check timer_expiry)
        self.area_buffs = []                 # area buff loops (MapProject.area_buff, check area_buffs)
        self.revives = []                    # revive timers (MapProject.revive, check revive_timers)
        self.tints = []                      # tint calls (MapProject.tint, check actor_messages)
        self.cinematics = []                 # in-mission cinematics (MapProject.cinematic, check story_delivery)
        self.cine_code = ''
        self.edge_dressing = None            # MapProject.dress_edges() summary (checks oob_terrain, edge_doodads)
        self.tier = {'normal': [], 'hard': [], 'brutal': []}   # level -> pre-placed unit ids present only from that level up
        self.tech_info = {}                  # player -> dict(level, version, source) from tech_level / tech_chapter
        self.morphs_allowed = {}             # player -> morph ability ids the mission allows (allow_morphs, MIS-TECH-02)
        self.custom = CU.Catalog()           # custom units/abilities/effects/behaviors/buttons/composed models (custom.py, check custom_content)

    def _id(self):
        while True:
            i = self.rng.getrandbits(31)   # start-location ids are signed 32-bit in MapInfo
            if i > 1000 and i not in self.used_ids: self.used_ids.add(i); return i

    # ---------- players ----------
    def player(self, pid, race, name, start, team=1, color=1):
        self.players[pid] = dict(id=pid, control='user', team=team, race=race, color=color, name=name, start=start)
    def computer(self, pid, race, name, start, team=2, color=2, ai='melee'):
        """Computer player. ai='melee': the melee AI (MeleeInitAI), which also builds an army and attacks on its own - pressure
        on top of any scripted waves. ai='campaign': Blizzard's campaign AI (CampaignInitAI, as in the Wings of Liberty
        missions): it defends, gathers and rebuilds its pre-placed town but sends no attack of its own, so the scripted
        waves are the whole pressure (MIS-DIFF-05, check wave_budget). All computer players share one mode."""
        assert ai in ('melee', 'campaign'), ai
        self.players[pid] = dict(id=pid, control='computer', team=team, race=race, color=color, name=name, start=start, ai=ai)
    def scripted(self, pid, race, name, team=2, color=2):
        """Enemy player WITHOUT any AI (relay owners, static guards, scripted drops). Its MapInfo control is 'neutral', so
        MeleeInitAI and the difficulty loop never touch it and it cannot disturb the melee AI of the computer players;
        alliances (hostile to other teams, allied with its own team) are set by vsf_SetupTeams at map init (MIS-TEAM-01).
        It has no start location."""
        self.players[pid] = dict(id=pid, control='neutral', team=team, race=race, color=color, name=name, start=None, scripted=True)
    def tech(self, player, deny_units=(), deny_upgrades=(), add_levels=None):
        """Tech restrictions for one player: unit/structure ids that may not be built, upgrade ids that may not be
        researched, and upgrade levels granted at start ({upgrade id: levels}). Ids are checked against the dependency
        catalogs (data/sc2_ids.json, check tech_ids, MIS-TECH-01); the code runs in vsf_TechInit at map init."""
        t = self.tech_rules.setdefault(player, dict(deny_units=[], deny_upgrades=[], add_levels={}))
        t['deny_units'] += list(deny_units); t['deny_upgrades'] += list(deny_upgrades); t['add_levels'].update(add_levels or {})

    def _tech_race(self, player):
        from . import techtree as TT
        return TT.RACE_CODE[self.players[player]['race']]

    def _tech_ids(self, ids, kind):
        cat = __import__('json').load(open(os.path.join(os.path.dirname(__file__), 'data', 'sc2_ids.json')))
        return [i for i in ids if i in set(cat[kind])]

    def tech_level(self, player, level, drop=(), add=(), version=None):
        """Chapter tech by level (early|mid|late|full) from the standard tech tree (techtree.tech_level; BW/WC3 TECH_LEVEL mechanism).
        Declare the same level in the brief: TECH_LEVEL: <level> :: <chapter> :: <what and why> (check tech_level, MIS-TECH-03)."""
        from . import techtree as TT
        v = version or TT.version_for_stack(getattr(self, 'stack_name', 'multiplayer')); r = self._tech_race(player)
        d = TT.tech_level(v, r, level, drop, add)
        self.tech(player, deny_units=self._tech_ids(d['deny_units'], 'units'), deny_upgrades=self._tech_ids(d['deny_upgrades'], 'upgrades'))
        self.tech_info[player] = dict(level=level, version=v, source='level')

    def tech_chapter(self, player, outline_path, n, drop_upgrades=(), version=None):
        """The player's tech is exactly the campaign outline's cumulative list for chapter n (TECH_CHAPTER lines; check tech_chapter_fit)."""
        from . import techtree as TT
        o = TT.parse_outline(open(outline_path, encoding='utf-8').read()); v = version or o['version']; r = self._tech_race(player)
        d = TT.tech_chapter(v, r, o, n, drop_upgrades)
        self.tech(player, deny_units=self._tech_ids(d['deny_units'], 'units'), deny_upgrades=self._tech_ids(d['deny_upgrades'], 'upgrades'))
        self.tech_info[player] = dict(level=o['chapters'][n]['level'], version=v, source='outline', chapter=n)

    def allow_morphs(self, player, abilities, reason=''):
        """MIS-TECH-02: the morph abilities (Burrow, Baneling, Lurker, Ravager ...) the player's units may use in this
        mission. Every other morph a player unit has is switched off with TechTreeAbilityAllow at map init, so no button
        the player cannot use is shown (Hollin Reach v2: Zergling->Baneling and Hydralisk->Lurker without a nest)."""
        self.morphs_allowed.setdefault(player, set()).update(abilities)

    def player_morphs(self, player):
        """Morph abilities of the units placed for `player` (stock facts; custom clones inherit their parent's minus
        removed abilities; custom units add their own morph abilities)."""
        F = CU.unit_facts()['units']; meta = {m['id']: m for m in self.custom.meta if m.get('kind') == 'unit'}
        out = set()
        for t in {u['type'] for u in self.units if u['player'] == player}:
            seen = 0; cur = t; removed = set()
            while cur in meta and seen < 6:
                removed |= {r[1] if isinstance(r, (list, tuple)) else r for r in meta[cur].get('removed_abilities') or []}; out |= set(meta[cur].get('morphs') or [])
                cur = meta[cur].get('parent'); seen += 1
            if cur: out |= {a for a in (F.get(cur) or {}).get('morph', []) if a not in removed}
        return out

    # ---------- objects ----------
    def unit(self, utype, x, y, player=None, facing=270.0, force=False, resources=None, life=None, invulnerable=False):
        """resources: amount for resource units (e.g. 10 for a MineralField450 wall field, as on World of Sleepers).
        life: maximum and current life set at map init (UnitFromId + UnitSetPropertyFixed); invulnerable: set at map init.
        Returns the object id; mission code reaches the placed unit with UnitFromId(id)."""
        self.units.append(dict(type=utype, x=float(x), y=float(y), player=player, facing=facing, force=force, id=self._id(), resources=resources))
        if life or invulnerable: self.unit_setup.append((self.units[-1]['id'], life, invulnerable))
        return self.units[-1]['id']
    def side_quest(self, name, x, y, hold_radius=0.0, guards=(), entries=()):
        """Declare a side quest target for check side_quests (MIS-SIDE-01): a ground path must lead from the player
        start and from every entry point (e.g. where a drop lands) to the target; when the quest needs the area free of
        enemies within hold_radius, no structure of a non-guard enemy player may stand there (an enemy main next to the
        target makes the quest a base assault). In the script: announce with vsf_Say, then vsf_QuestMark on the target
        unit, then the countdown; reward with vsf_RewardUnits/vsf_RewardResources (vsf_RewardUpgrade only if visible)."""
        self.quests.append(dict(name=name, target=[x, y], hold_radius=hold_radius, guards=list(guards), entries=[list(e) for e in entries]))

    # ---------- custom content (sc2forge.custom; check custom_content, GEN-CUSTOM-01; editor loading unverified) ----------
    def composed_model(self, *a, **k): return self.custom.composed_model(*a, **k)
    def imported_model(self, *a, **k): return self.custom.imported_model(*a, **k)
    def asset(self, *a, **k): return self.custom.asset(*a, **k)
    def custom_target_ability(self, *a, **k): return self.custom.custom_target_ability(*a, **k)
    def range_ring(self, *a, **k): return self.custom.range_ring(*a, **k)
    def custom_unit(self, *a, **k): return self.custom.custom_unit(*a, **k)
    def hero_unit(self, *a, **k): return self.custom.hero_unit(*a, **k)
    def custom_ability(self, *a, **k): return self.custom.custom_ability(*a, **k)
    def custom_effect(self, *a, **k): return self.custom.custom_effect(*a, **k)
    def custom_behavior(self, *a, **k): return self.custom.custom_behavior(*a, **k)
    def power_source(self, *a, **k): return self.custom.power_source(*a, **k)
    def custom_button(self, *a, **k): return self.custom.custom_button(*a, **k)
    def custom_missile_weapon(self, *a, **k): return self.custom.custom_missile_weapon(*a, **k)
    def effect_fx(self, *a, **k): return self.custom.effect_fx(*a, **k)

    # ---------- dependency stack (exactly one per map; check dependency_stack, GEN-DEPS-02) ----------
    STACKS = {'multiplayer': list(components.DEPENDENCIES),
              'liberty_campaign': ['bnet:Liberty (Mod)/0.0/999,file:Mods/Liberty.SC2Mod', components.LIBERTY_CAMPAIGN,
                                   'bnet:Liberty Story (Campaign)/0.0/999,file:Campaigns/LibertyStory.SC2Campaign']}   # as Blizzard's traynor01
    def stack(self, name):
        """Declare the map's ONE dependency stack: 'multiplayer' (default: Liberty, Swarm, Void, Void Multi) or
        'liberty_campaign' (Blizzard's WoL campaign stack). Never add a second stack for one missing unit: mixing the
        Liberty campaign with Void Multi gave The Molt 'Too many CAbilAttack abilities for BattlecruiserHeliosMorph'.
        A unit missing from the stack is cloned into the map's own data (custom_unit on a unit of this stack)."""
        if name not in self.STACKS: raise ValueError('unknown stack %s (supported: %s; a StarSkillForge mod is not built yet)' % (name, sorted(self.STACKS)))
        self.deps = list(self.STACKS[name]); self.stack_name = name; self.custom.stack = name

    def hercules(self):
        """Hercules drops (30 cargo slots) need the Hercules unit, which only the Liberty campaign defines. Allowed only
        on the 'liberty_campaign' stack (m.stack('liberty_campaign') first); on the multiplayer stack it refuses:
        use Medivacs (8 slots, several ships) or clone a transport from a unit of the declared stack (MIS-DROP-01)."""
        if getattr(self, 'stack_name', 'multiplayer') != 'liberty_campaign':
            raise ValueError('hercules(): the Hercules is not in the %s stack; do not add a second stack (GEN-DEPS-02). '
                             'Use Medivacs or clone a transport into the map data' % getattr(self, 'stack_name', 'multiplayer'))

    def doodad(self, dtype, x, y, scale=1.0, rotation=None, variation=None):
        why = blocked_doodad(dtype)
        if why: raise ValueError('doodad %s is blocked (GEN-DOOD-01): %s' % (dtype, why))
        self.doodads.append(dict(type=dtype, x=float(x), y=float(y), scale=scale,
                                 rot=self.rng.uniform(0, 360) if rotation is None else rotation, var=variation))
    def region(self, name, x0, y0, x1, y1):
        self.regions.append(dict(name=name, rect=(x0, y0, x1, y1), id=len(self.regions) + 1)); return len(self.regions)

    def base(self, hall_xy, facing='NW', owner=None, hall=None, workers=0, rich=False, minerals=8, extra_units=(), geysers=2, rich_gas=0, backing=None):
        """Standard resource arc around a hall spot. hall_xy must be on .5 coordinates. With owner set, the town hall
        and its workers are pre-placed (workers between hall and minerals). geysers: 1 or 2 (a single geyser keeps the
        first arc position); rich_gas: how many of them are RichVespeneGeyser (Blizzard id, e.g. Thunderbird LE).
        backing: put the mineral line's back against a cliff or chasm (edges.back_mineral_line, GEN-BASE-03, check
        mineral_backing); default on for missions (Blizzard campaign: median 100 % of the fields backed), off for
        ladder maps (pool median 50 %; shape the terrain by hand there). Call it after the plateau is shaped; ramps
        placed before are protected."""
        hx, hy = hall_xy; assert hx % 1 == 0.5 and hy % 1 == 0.5, 'hall centre must be on x.5/y.5'
        sx, sy = FACING[facing]; mtype = 'RichMineralField' if rich else 'MineralField'
        L, B, R, T = self.playable
        assert L + 9 <= hx <= R - 9 and B + 9 <= hy <= T - 9, 'base at %.1f,%.1f is too close to the playable bounds %s' % (hx, hy, self.playable)
        base = dict(hall=(hx, hy), facing=facing, minerals=[], geysers=[], owner=owner)
        for i, (ox, oy) in enumerate(MINERAL_ARC[:minerals]):
            self.unit(mtype + ('750' if i % 2 else ''), hx + sx * ox, hy + sy * oy, None, 0, force=True)
            base['minerals'].append((hx + sx * ox, hy + sy * oy))
        assert geysers in (1, 2) and 0 <= rich_gas <= geysers, 'geysers must be 1 or 2, rich_gas at most geysers'
        for gi, (ox, oy) in enumerate(GEYSER_ARC[:geysers]):
            self.unit('RichVespeneGeyser' if gi < rich_gas else 'VespeneGeyser', hx + sx * ox, hy + sy * oy, None, 0, force=True)
            base['geysers'].append((hx + sx * ox, hy + sy * oy))
        from sc2forge.analysis import cell_levels
        cl = cell_levels(self.terrain.vertex_levels()); at = lambda x, y: int(cl[min(cl.shape[0] - 1, int(y)), min(cl.shape[1] - 1, int(x))])
        lvl = at(hx, hy); off = [p for p in base['minerals'] + base['geysers'] if at(*p) != lvl]   # same test as check base_spots_clear
        assert not off, 'base at %.1f,%.1f: resources %s are not on the hall level %d (shape the plateau first)' % (hx, hy, off, lvl)
        if backing if backing is not None else self.kind == 'mission':
            from . import edges
            prot = [(r[0], r[1], 8.0) for r in self.terrain.ramps] + [(b['hall'][0], b['hall'][1], 9.0) for b in self.bases]
            edges.back_mineral_line(self.terrain, (hx, hy), base['minerals'] + base['geysers'], protect=prot)
            base['backing'] = True
        from . import edges as _E
        lvg = self.terrain.grids()[0]
        red = [('geyser', gx, gy) for gx, gy in base['geysers'] if not _E.footprint_buildable(lvg, gx, gy, 3, lvl)]
        if not _E.footprint_buildable(lvg, hx, hy, 5, lvl): red.append(('town hall', hx, hy))
        assert not red, 'base at %.1f,%.1f: footprints partly unbuildable (cliff edge within 2 cells, GEN-RES-06): %s; move the cliffs/ramps away from the resources or the hall' % (hx, hy, red)
        self.bases.append(base)
        if owner is not None:
            race = self.players[owner]['race']; th, wk, _ = RACE[race]
            self.unit(hall or th, hx, hy, owner, 270.0)
            for k in range(workers):
                a = math.radians(105 + (k % 6) * 12 if (sx, sy) == (1, 1) else 0)
                ang = math.atan2(sy, -sx) if False else math.atan2(sy * 1.0, -sx * 1.0)
                r = 3.6 + (k // 6) * 0.9; t = ang + math.radians((k % 6 - 2.5) * 14)
                self.unit(wk, hx + r * math.cos(t), hy + r * math.sin(t), owner, math.degrees(t))
        return (hx, hy)

    def reserved_mask(self):
        """Cells that must stay free of doodads: every hall footprint (5x5) with a 2-cell margin, the area between the
        hall and its minerals and geysers (worker paths), every resource footprint with a 1.5-cell margin, start
        locations and ramps. Returns a bool array [y, x] over cells."""
        W, H = self.terrain.W, self.terrain.H
        return base_reserved_mask(W, H, self.bases, [p['start'] for p in self.players.values() if p.get('start')],
                                  [(r[0], r[1]) for r in self.terrain.ramps])

    def decorate(self, types, count, where='edges', min_dist=3.0, keep_clear=13.0, groups=None, max_type_share=None, area=None, exclude=()):
        """Scatter doodads of varied types, sizes and rotations. where: 'edges' (along cliff rims), 'low' (level 0
        ground), 'open' (walkable ground). Size classes (small/medium/large, docs/doodads.md) set the share
        (large at most about 10 %, as on Blizzard maps), the scale range and the footprint that must stay off every
        hall spot, mineral line, geyser and ramp. On ladder maps nothing but flat doodads (lanes.FLAT_KEYS) goes deeper than
        3 cells inside a main (LAD-MAIN-01).
        groups=(lo, hi): place clustered compositions as on Blizzard campaign maps (GEN-DOOD-02): every accepted seed gets
        lo..hi satellites within 2.5 cells (mostly the seed type, some small partners), instead of a uniform scatter. max_type_share caps any one type.
        Solid-looking doodads without a footprint (walkthrough_solid) never stand on walkable ground (GEN-DOOD-03).
        area: optional polygon [(x, y), ...] (cells) that limits the placement to one visual zone (zone palettes, GEN-DOOD-02);
        exclude: circles [(x, y, r), ...] kept free (objective sites, arenas)."""
        lv, f1, rampm, h = self.terrain.grids()
        from . import analysis as A
        from scipy.ndimage import distance_transform_edt
        cl = A.cell_levels(lv); Hc, Wc = cl.shape
        L, B, R, Tt = self.playable
        mixed = np.zeros_like(cl, bool)
        mixed[1:-1, 1:-1] = (cl[1:-1, 1:-1] != cl[:-2, 1:-1]) | (cl[1:-1, 1:-1] != cl[2:, 1:-1]) | (cl[1:-1, 1:-1] != cl[1:-1, :-2]) | (cl[1:-1, 1:-1] != cl[1:-1, 2:])
        if where == 'edges': cand = mixed
        elif where == 'low': cand = cl == 0
        else: cand = (cl >= 1) & ~mixed
        if area is not None:
            from matplotlib.path import Path
            yy, xx = np.mgrid[0:Hc, 0:Wc]
            cand &= Path(area).contains_points(np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], 1)).reshape(Hc, Wc)
        if exclude:
            yy, xx = np.mgrid[0:Hc, 0:Wc]
            for ex, ey, er in exclude: cand &= np.hypot(xx + 0.5 - ex, yy + 0.5 - ey) > er
        free_dist = distance_transform_edt(~self.reserved_mask())      # distance (cells) to the nearest reserved cell
        from scipy.ndimage import label as _label
        _lab, _ = _label(cl == 0); _bd = set(np.unique(np.concatenate([_lab[0], _lab[-1], _lab[:, 0], _lab[:, -1]]))) - {0}
        wall_d = distance_transform_edt(~np.isin(_lab, list(_bd)))     # distance to the unpathable region at the map border (the playable wall)
        ys, xs = np.nonzero(cand)
        clear = [(u['x'], u['y'], keep_clear if u['player'] is not None and u['type'] in ('CommandCenter', 'Hatchery', 'Nexus')
                  else BUILD_FOOT[u['type']] * 0.71 + 1.6 if u['type'] in BUILD_FOOT else 2.0)
                 for u in self.units] + [(x, y, 2.0) for x, y in getattr(self, 'reserved', [])]
        by_class = {}
        for t in types: by_class.setdefault(doodad_size(t), []).append(t)
        weights = {'small': 0.5, 'medium': 0.4, 'large': 0.1}
        classes = [c for c in ('small', 'medium', 'large') if c in by_class]
        cw = [weights[c] for c in classes]
        deep = np.zeros_like(cl, bool)        # mains: build space keeps only flat doodads (LAD-MAIN-01, MIS-MAIN-01)
        from . import lanes
        for p in self.players.values():
            if p.get('start'):                 # every main with a start: ladder (LAD-MAIN-01) and mission mains (MIS-MAIN-01)
                deep |= distance_transform_edt(lanes.main_mask(lv, h, p['start'])) > lanes.MAIN_DEPTH
        placed = [(d['x'], d['y']) for d in self.doodads]; order = list(range(len(xs))); self.rng.shuffle(order); n = 0; used = {}
        for i in order:
            if n >= count: break
            x, y = xs[i] + self.rng.uniform(0.2, 0.8), ys[i] + self.rng.uniform(0.2, 0.8)
            if not (L + 1 <= x <= R - 1 and B + 1 <= y <= Tt - 1): continue
            c = self.rng.choices(classes, cw)[0]
            if c == 'large' and where == 'open': c = 'medium' if 'medium' in by_class else 'small' if 'small' in by_class else c
            lo, hi = SCALE[c]; sc = round(self.rng.uniform(lo, hi), 2); rad = FOOTPRINT[c] * sc
            if c == 'large' and wall_d[min(int(y), Hc - 1), min(int(x), Wc - 1)] <= 3.5: continue      # no big set pieces glued to the playable wall (GEN-EDGE-03)
            if free_dist[min(int(y), Hc - 1), min(int(x), Wc - 1)] <= rad + 1.3: continue
            if any(math.hypot(x - cx, y - cy) < r + rad * 0.5 for cx, cy, r in clear): continue
            if any(math.hypot(x - px, y - py) < min_dist for px, py in placed): continue
            t = self.rng.choice(by_class[c])
            if deep[min(int(y), Hc - 1), min(int(x), Wc - 1)]:
                from .lanes import is_flat_doodad
                if not is_flat_doodad(t): continue
            if not self._doodad_ok(t, x, y, sc, cl, used, n, max_type_share): continue
            self.doodad(t, x, y, scale=sc); placed.append((x, y)); n += 1; used[t] = used.get(t, 0) + 1
            if groups:
                for _ in range(self.rng.randint(*groups)):
                    if n >= count: break
                    a = self.rng.uniform(0, 6.283); r = self.rng.uniform(0.9, 2.5); gx, gy = x + r * math.cos(a), y + r * math.sin(a)
                    # Blizzard patches repeat the seed type close together (same-type grouping) with a few small partners
                    if self.rng.random() < 0.65: gc, tt = c, t
                    else: gc = 'small' if 'small' in by_class else c; tt = self.rng.choice(by_class[gc])
                    gsc = round(self.rng.uniform(*SCALE[gc]) * (0.8 if tt == t else 1.0), 2)
                    if not (L + 1 <= gx <= R - 1 and B + 1 <= gy <= Tt - 1): continue
                    if gc == 'large' and wall_d[min(int(gy), Hc - 1), min(int(gx), Wc - 1)] <= 3.5: continue
                    if free_dist[min(int(gy), Hc - 1), min(int(gx), Wc - 1)] <= FOOTPRINT[gc] * gsc + 1.3: continue
                    if any(math.hypot(gx - cx, gy - cy) < rr + 0.5 for cx, cy, rr in clear): continue
                    if any(math.hypot(gx - px, gy - py) < 0.8 for px, py in placed): continue
                    if deep[min(int(gy), Hc - 1), min(int(gx), Wc - 1)]:
                        from .lanes import is_flat_doodad
                        if not is_flat_doodad(tt): continue
                    if not self._doodad_ok(tt, gx, gy, gsc, cl, used, n, max_type_share): continue
                    self.doodad(tt, gx, gy, scale=gsc); placed.append((gx, gy)); n += 1; used[tt] = used.get(tt, 0) + 1
        return n

    def _doodad_ok(self, t, x, y, sc, cl, used, n, max_type_share):
        """Type cap and the no-walk-through rule for one decorate placement."""
        if max_type_share and n >= 20 and used.get(t, 0) + 1 > max_type_share * (n + 1): return False
        if walkthrough_solid(t):
            # a solid doodad leans on a wall: at most a third of its visual disc may be walkable floor, and that floor is
            # painted no-pathing at build (paint_solid_doodads), as Blizzard paints under its rocks (GEN-DOOD-03)
            disc = solid_disc(t, x, y, sc, cl.shape)
            if not disc: return False
            walk = [(i, j) for i, j in disc if cl[j, i] >= 1 and not self.terrain.no_pathing[j, i]]
            if len(walk) > SOLID_WALK_SHARE * len(disc): return False
            for u in self.units:
                if any(math.hypot(i + 0.5 - u['x'], j + 0.5 - u['y']) < 1.5 for i, j in walk): return False
        return True

    # ---------- voice and logic ----------
    def speaker(self, name, unit, voice, gender, race=None, faction='-', importance=None, intro=None,
                portrait_exception=None, age=None, role=None, fx=None):
        """Declare a speaker (MIS-VOICE-04/06): the portrait unit and the voice must match the character's
        gender (data/portrait_gender.json, Kokoro voice id), and the portrait unit's race/faction
        (data/portrait_race.json) must match the character - a Zerg broodmother never speaks through a Terran
        pilot portrait. race: terran|protoss|zerg|hybrid|xel'naga|neutral; faction: e.g. nerazim, khalai,
        purifier, taldarim, primal, swarm, or '-' when the portrait carries no faction look; importance:
        major|recurring|minor (minor extras speak 1-2 lines); intro: the introduction beat,
        'dialogue:<line id>' (a line at or before their first line that names them), 'visual:<beat>',
        'objective:<beat>', 'briefing:<beat>', 'previous:<where an earlier chapter introduced them>', or
        'none' for a minor extra. The same fields go into the brief SPEAKERS registry line; check
        speaker_registry compares both and every say() line. A deliberate portrait/race mismatch (disguise,
        possession, stolen voice) needs portrait_exception='<story reason>' here and a matching
        SPEAKER_PORTRAIT_OK line in the brief. Refused at build time on a gender or race mismatch.
        Returns (unit, name, voice)."""
        from . import safety
        bad = safety.speaker_problems(unit, voice, gender)
        bad += safety.voice_fit_problems(race, age, role, fx) if (age or role or fx) else []
        if race and not portrait_exception: bad += safety.speaker_race_problems(unit, race, faction)
        assert not bad, 'speaker %s: %s' % (name, '; '.join(bad))
        self.speakers[name] = dict(name=name, unit=unit, voice=voice, gender=gender, race=race,
                                   faction=faction or '-', importance=importance, intro=intro, age=age, role=role, fx=fx,
                                   portrait_exception=portrait_exception)
        return (unit, name, voice)

    def rescuable(self, name, player, x, y, siege=(), trigger_player=1, trigger_r=16.0):
        """Units of a player the user must reach and free (MIS-RESCUE-01). Every player on another team holds fire on
        them (passive alliance, both ways) until a unit of trigger_player comes within trigger_r of (x, y); then only
        the siege players turn hostile. Returns the init call for vsf_MissionStart."""
        from . import safety
        team = self.players[player]['team']; hostile = sorted(p for p, d in self.players.items() if d['team'] != team)
        code, call = safety.rescue_code(name, player, x, y, trigger_r, hostile, list(siege), trigger_player)
        self.mission_prelude(code)
        self.safety.append(dict(kind='rescue', name=name, player=player, center=[x, y], passive=hostile, siege=list(siege),
                                trigger_player=trigger_player, trigger_r=trigger_r, init=call))
        return call

    def repair_site(self, name, x, y, guards=(), wreck_model=None):
        """A wreck the player repairs (MIS-RESCUE-02): a model until repaired (never a unit enemies can kill); only the
        declared guard players may stand within reach; no wave path may pass it."""
        self.safety.append(dict(kind='repair', name=name, center=[x, y], guards=list(guards), wreck_model=wreck_model))

    def wave_path(self, name, player, a, b, air=False):
        """A scripted attack path (source -> target) for check rescue_safety."""
        self.wave_paths.append(dict(name=name, player=player, a=list(a), b=list(b), air=air))

    def remake_area(self, name, kind, level, src_cells, src_walk, center=None, r=None):
        """Source area of a remake (GEN-REMAKE-01): kind 'plateau' (src_cells = row runs of the source's walkable top,
        level = its SC2 cliff level) or 'disc' (walkable ground within r of center). SC2 walkable area: 95-115 %."""
        self.remake.append(dict(name=name, kind=kind, level=level, cells=src_cells, src_walk=int(src_walk),
                                center=list(center) if center else None, r=r))

    def say(self, line_id, speaker_unit, speaker_name, text, voice_name='am_michael', delivery=None):
        """Voiced transmission. speaker_unit is the portrait unit type (type based, so no speaker can die first).
        text may carry delivery markup: *word* (stress) and (0.3) (pause in seconds); the subtitle and the TTS get the
        clean words (pauses become commas for the TTS). delivery: the direction note, e.g. 'emotion: grave, pace: slow'.
        Both are kept in the manifest and in the dialogue script (MIS-VOICE-03, check voice_delivery)."""
        sid = 'VSF_' + line_id; marked = text
        text = re.sub(r'\s*\(\d+(\.\d+)?\)\s*', ' ', re.sub(r'\*([^*]+)\*', r'\1', text)).strip()
        tts = re.sub(r'\s*\(\d+(\.\d+)?\)\s*', ', ', re.sub(r'\*([^*]+)\*', r'\1', marked)).strip()
        spk = self.speakers.get(speaker_name) or {}
        self.lines.append(dict(id=sid, unit=speaker_unit, speaker=speaker_name, text=text, voice=voice_name, marked=marked, tts=tts, delivery=delivery or '', gender=spk.get('gender'), fx=spk.get('fx')))
        # duration is filled in at build time from the synthesized audio (@DUR_<id>@)
        return 'vsf_Say("%s", "%s", StringToText("%s"), StringToText("%s"), @DUR_%s@);' % (sid, speaker_unit, speaker_name.replace('"', ''), text.replace('"', "'"), sid)
    def mission_code(self, code): self.code += code + '\n'

    # ---- wave budget (MIS-DIFF-05, playtest feedback: Easy sent far too much) ----
    def _wb(self):
        if self.wave_budget is None: self.wave_budget = dict(timelines=[], phases={}, surges=[])
        return self.wave_budget
    def wave_phases(self, phases):
        """{difficulty 1-4: [(name, t0, t1), ...]} in seconds after mission start: the windows wave_budget measures."""
        self._wb()['phases'] = {str(d): [list(p) for p in v] for d, v in phases.items()}
    def wave_timeline(self, name, fn, events, stop='false'):
        """Every timed enemy wave of one source as data, per difficulty: events = {d: [(t, player, [(unit, n), ...],
        label[, {'fn': other spawn function, 'pre': galaxy before the spawn}])]}. Writes trigger vsf_WT_<name> (start it
        with the returned 'start' code): it waits to each t after its start and calls fn(player, "Unit", n) - exact
        counts, no further scaling. stop: a Galaxy condition that ends it. The same data goes into the manifest, so
        check wave_budget sums exactly what the script sends. Returns dict(code, start)."""
        ev = {str(d): [[float(e[0]), int(e[1]), [[u, int(n)] for u, n in e[2] if n > 0], e[3]] for e in v] for d, v in events.items()}
        L = ['bool vsf_WT_%s (bool testConds, bool runActions) {' % name, '    fixed t0 = GameGetMissionTime();']
        for d in sorted(events):
            L.append('    if (vsf_difficulty == %d) {' % d)
            for e in sorted(events[d], key=lambda e: e[0]):
                o = e[4] if len(e) > 4 else {}
                L.append('        while (GameGetMissionTime() - t0 < %.1f) { Wait(1.0, c_timeGame); }' % e[0])
                L.append('        if (%s) { return true; }' % stop)
                if o.get('pre'): L.append('        ' + o['pre'])
                for u, n in e[2]:
                    if n > 0: L.append('        %s(%d, "%s", %d); // WT %s' % (o.get('fn', fn), e[1], u, n, name))
            L.append('    }')
        L += ['    return true;', '}']
        self._wb()['timelines'].append(dict(name=name, events=ev))
        return dict(code='\n'.join(L) + '\n', start='TriggerExecute(TriggerCreate("vsf_WT_%s"), false, false);' % name)
    def wave_surge(self, name, units, count, phase, call):
        """An event-driven wave (e.g. a rift collapse) that can fire at most count times, counted in phase:
        units = {d: [(unit, n)]}; call = a format string with %(u)s and %(n)d, e.g. 'vsf_Spawn(4, p, "%(u)s", %(n)d);'
        (exact counts: the spawn function must not scale again). Returns the Galaxy if-chain per difficulty."""
        self._wb()['surges'].append(dict(name=name, count=count, phase=phase, units={str(d): [[u, int(n)] for u, n in v] for d, v in units.items()}))
        out = []
        for i, d in enumerate(sorted(units)):
            body = ''.join('        ' + (call % dict(u=u, n=n)) + ' // WS %s\n' % name for u, n in units[d] if n > 0)
            out.append('%sif (vsf_difficulty == %d) {\n%s    }' % ('' if i == 0 else ' else ', d, body))
        return ''.join(out)
    def mission_prelude(self, code):
        """Globals and helpers that cinematics reference (unit variables, small functions): emitted before the
        stealth runtime and the cinematic code, which come before mission_code (Galaxy needs a declaration before its
        first use; forward-declare handlers such as lure callbacks here: `void vsf_EchoLine ();`)."""
        self.pre_code = getattr(self, 'pre_code', '') + code + '\n'

    # ---------- story delivery: in-mission cinematics (MIS-STORY-01..04, docs/knowledge/sc2-story-delivery.md) ----------
    def cinematic(self, key, steps, home, role='intro', pause_world=True):
        """In-engine cinematic in Blizzard's campaign frame (letterbox, input off, AI and timers paused, skippable,
        cleaned up on skip). Returns the call to put where it plays: 'vsf_PlayCinematic_<key>();' (the intro in
        vsf_MissionStart after creating and arming the objectives, the outro right before GameOver victory, mid cinematics anywhere).
        home: (x, y) where the camera returns afterwards (the player's base or the next goal).
        role: 'intro', 'mid' or 'outro' (recorded in the manifest; story_delivery checks the intro and the outro).
        steps (played in order):
          ('shot', x, y, distance, pitch, yaw, blend[, hold])  camera shot; distance about 18-40, pitch 20-60, yaw 90 = north up
          ('say', snippet)                                     a line from MapProject.say() (spoken as a cinematic line)
          ('move', unit_expr, x, y)                            scripted move; on skip the unit is set to (x, y)
          ('attack', unit_expr, x, y)                          scripted attack-move (no end state)
          ('anim', unit_expr, anim)                            actor animation, e.g. 'Stand Work', 'Spell', 'Attack'
          ('temp', var, unit_type, player, x, y, facing[, tx, ty])  temporary scene unit (removed afterwards); var names a
                                                               local unit variable usable as unit_expr in later steps
          ('kill', unit_expr)                                  scene death on screen (also applied after a skip)
          ('remove', unit_expr)                                remove a scene unit early (temps are removed at the end anyway)
          ('wait', seconds)
          ('fade', 'out'|'in', seconds)
          ('code', galaxy[, final_galaxy])                     raw statements; final_galaxy runs after a skip as well
        unit_expr: a Galaxy expression of type unit, e.g. 'UnitFromId(12)'."""
        assert re.match(r'^[A-Za-z]\w*$', key) and key not in [c['key'] for c in self.cinematics], 'bad or duplicate cinematic key %s' % key
        assert role in ('intro', 'mid', 'outro')
        body, final, temps = [], [], []
        shots = lines = acts = 0; shot_list = []
        for st in steps:
            k = st[0]
            if k == 'shot':
                x, y, dist, pitch, yaw, blend = st[1:7]; hold = st[7] if len(st) > 7 else blend
                body.append('    vsf_Shot(Point(%.2f, %.2f), %.1f, %.1f, %.1f, %.2f);' % (x, y, dist, pitch, yaw, blend))
                if hold: body.append('    Wait(%.2f, c_timeReal);' % hold)
                shots += 1; shot_list.append([round(x, 1), round(y, 1), round(blend, 2), round(hold or 0, 2), lines])
            elif k == 'say':
                body.append('    ' + st[1].replace('vsf_Say(', 'vsf_SayCine(', 1)); lines += 1
            elif k == 'move':
                _, u, x, y = st
                body.append('    UnitIssueOrder(vsf_CineActor(%s), OrderTargetingPoint(AbilityCommand("move", 0), Point(%.2f, %.2f)), c_orderQueueReplace);' % (u, x, y))
                if u not in temps: final.append('    if (UnitIsAlive(%s)) { UnitSetPosition(%s, Point(%.2f, %.2f), false); }' % (u, u, x, y))
                acts += 1
            elif k == 'attack':
                _, u, x, y = st
                body.append('    UnitIssueOrder(vsf_CineActor(%s), OrderTargetingPoint(AbilityCommand("attack", 0), Point(%.2f, %.2f)), c_orderQueueReplace);' % (u, x, y)); acts += 1
            elif k == 'anim':
                _, u, anim = st
                body.append('    vsf_CineAnim(vsf_CineActor(%s), "%s");' % (u, anim)); acts += 1
            elif k == 'temp':
                var, ut, pl, x, y, fc = st[1:7]; temps.append(var)
                body.append('    %s = vsf_CineTempUnit("%s", %d, Point(%.2f, %.2f), %.1f);' % (var, ut, pl, x, y, fc))
                if len(st) > 7:
                    body.append('    UnitIssueOrder(%s, OrderTargetingPoint(AbilityCommand("move", 0), Point(%.2f, %.2f)), c_orderQueueReplace);' % (var, st[7], st[8]))
                acts += 1
            elif k == 'kill':                      # scene death (e.g. a Nydus worm collapses): the unit dies on screen; after a skip too
                _, u = st
                body.append('    if (UnitIsAlive(%s)) { UnitKill(%s); }' % (u, u)); acts += 1
                if u not in temps: final.append('    if (UnitIsAlive(%s)) { UnitKill(%s); }' % (u, u))   # temps are removed anyway (and are locals)
            elif k == 'remove':                    # take a scene unit off the stage before the cinematic ends
                _, u = st
                body.append('    if (%s != null) { UnitRemove(%s); }' % (u, u)); acts += 1
            elif k == 'wait':
                body.append('    Wait(%.2f, c_timeReal);' % st[1])
            elif k == 'fade':
                body.append('    if (!vsf_spoilerSuppress || "%s" == "false") { CinematicFade(%s, %.2f, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, true); }' % ('true' if st[1] == 'in' else 'false', 'true' if st[1] == 'in' else 'false', st[2]))
            elif k == 'code':
                body.append('    ' + st[1])
                if len(st) > 2: final.append('    ' + st[2])
            else: raise ValueError('unknown cinematic step %r' % (k,))
        hx, hy = home; pw = 'true' if pause_world else 'false'
        decl = ''.join('    unit %s;\n' % v for v in temps)
        self.cine_code += ('// Cinematic "%s" (%s): Begin -> skippable body -> End/cleanup (runs after a skip too) -> final state -> restore\n' % (key, role) +
            'trigger vsf_trigCine_%s;\n' % key +
            'bool vsf_Cine_%s (bool testConds, bool runActions) {\n%s' % (key, decl) +
            '    TriggerSkippableBegin(PlayerGroupAll(), 0, null, true, false);\n'
            '    if (!vsf_spoilerSuppress) { CinematicFade(true, 1.0, c_fadeStyleNormal, ColorWithAlpha(0.0, 0.0, 0.0, 0.0), 0.0, false); }\n' +
            '\n'.join(body) + '\n    vsf_cineCompleted = true;\n    TriggerSkippableEnd();\n    return true;\n}\n' +
            'void vsf_CineFinal_%s () {\n%s\n}\n' % (key, '\n'.join(final) or '    // no end state to restore') +
            'void vsf_PlayCinematic_%s () {\n' % key +
            '    vsf_CineBegin(%s);\n' % pw +
            '    vsf_trigCine_%s = TriggerCreate("vsf_Cine_%s");\n' % (key, key) +
            '    TriggerExecute(vsf_trigCine_%s, true, true);\n' % key +
            '    vsf_CineEnd(Point(%.2f, %.2f), %s);\n' % (hx, hy, pw) +
            '    vsf_CineFinal_%s();\n' % key +
            '    vsf_CineRestore(Point(%.2f, %.2f));\n}\n' % (hx, hy))
        bad = stray_cuts(shot_list)
        if bad: raise ValueError('cinematic %s: %s' % (key, bad[0]))
        self.cinematics.append(dict(key=key, role=role, shots=shots, lines=lines, actions=acts, pause_world=pause_world, shot_list=shot_list))
        return 'vsf_PlayCinematic_%s();' % key

    # ---------- stealth: alarm sight loop, lure, patrols (sc2forge.stealth, MIS-ALARM-01..03, check stealth_rules) ----------
    def alarm_net(self, target_player, on_alarm, on_call='', sensors=(), watchers=(), detectors=(), cap=None, consequence=''):
        """Declare the alarm network (one per map). sensors: [(unit id, radius, delay galaxy expr)], watchers:
        [(unit id, sight, call-time expr)], detectors: [(unit id, radius)]. on_alarm / on_call: names of trigger functions
        (bool f(bool, bool)) the mission defines; on_alarm reads vsf_alPoint / vsf_alSource. cap: galaxy expr of the alarm
        count that triggers the announced consequence; consequence: what happens, in words (shown in the manifest and
        checked by stealth_rules: the player must be told). Returns snippets: start (call after the intro), stop."""
        assert not getattr(self, 'alarm', None), 'one alarm_net per map'
        assert consequence and len(consequence.split()) >= 6, 'alarm_net needs the announced consequence in words (MIS-ALARM-02)'
        from . import stealth
        self.stealth_code = stealth.GALAXY
        # a sensor row may add (cone half-angle, sweep arc) in degrees: a searchlight sees only inside its turning cone
        reg = []
        for row in sensors:
            u, r, d = row[:3]
            if len(row) > 3: reg.append('    vsf_AlarmSetCone(vsf_AlarmAddSensor(UnitFromId(%d), %.2f, %s), %.1f, %.1f);' % (u, r, d, row[3], row[4] if len(row) > 4 else 0.0))
            else: reg.append('    vsf_AlarmAddSensor(UnitFromId(%d), %.2f, %s);' % (u, r, d))
        reg += ['    vsf_AlarmAddWatcher(UnitFromId(%d), %.2f, %s);' % (u, r, d) for u, r, d in watchers]
        reg += ['    vsf_AlarmAddDetector(UnitFromId(%d), %.2f);' % (u, r) for u, r in detectors]
        self.alarm = dict(target=target_player, sensors=len(sensors), watchers=len(watchers), detectors=len(detectors),
                          on_alarm=on_alarm, on_call=on_call, cap=cap, consequence=consequence,
                          radii=sorted({float(row[1]) for row in sensors}), cones=sum(1 for row in sensors if len(row) > 3),
                          sight='line of sight over terrain and pathing, Changelings in disguise ignored')
        self.mission_code('void vsf_AlarmRegister () {\n%s\n}' % '\n'.join(reg))
        return dict(start='vsf_AlarmRegister(); vsf_AlarmStart(%d, "%s", "%s");' % (target_player, on_alarm, on_call), stop='vsf_AlarmStop();')
    def patrol(self, unit_id, waypoints):
        """A patrol loop of 2-4 waypoints for a placed unit (re-issued after lures and fights; vsf_PatrolStart once)."""
        w = list(waypoints); assert 2 <= len(w) <= 4; w += [w[-1]] * (4 - len(w))
        self.patrols = getattr(self, 'patrols', []) + [dict(unit=unit_id, way=w)]
        return 'vsf_PatrolAdd(UnitFromId(%d), %s);' % (unit_id, ', '.join('Point(%.2f, %.2f)' % p for p in w))
    def lure(self, key, ability, lure_player, pull_radius, lure_seconds, blind_radius, blind_seconds, on_lure=None):
        """Lure trigger for a point-target ability (stealth.lure_code). Returns the init call for vsf_MissionStart."""
        from . import stealth
        assert getattr(self, 'alarm', None), 'declare alarm_net first'
        self.lures = getattr(self, 'lures', []) + [dict(key=key, ability=ability, pull=pull_radius, blind=blind_radius)]
        self.mission_code(stealth.lure_code(key, ability, lure_player, pull_radius, lure_seconds, blind_radius, blind_seconds, on_lure))
        return 'vsf_LureInit_%s();' % key

    # ---------- unpathable walls (CellAttribute_Pnp; walkthrough_rocks, unreachable_ground) ----------
    def paint_solid_doodads(self):
        """Paint no-pathing (CellAttribute_Pnp) under the visual disc of every solid-looking doodad without a footprint
        (rocks, cliff pieces, ice formations, crystal clusters), so nothing walks into a rock that looks solid (Hollin
        Reach v1: a giant ice formation you could walk into). Runs at build. A disc that would cover a unit is an error."""
        from . import analysis as A
        lv, f1, rampm, h = self.terrain.grids(); cl = A.cell_levels(lv)
        mask = np.zeros(cl.shape, bool)
        for d in self.doodads:
            if not walkthrough_solid(d['type']): continue
            for i, j in solid_disc(d['type'], d['x'], d['y'], d['scale'], cl.shape):
                if cl[j, i] >= 1: mask[j, i] = True
        for u in self.units:
            ux, uy = int(u['x']), int(u['y'])
            if 0 <= uy < mask.shape[0] and 0 <= ux < mask.shape[1] and mask[uy, ux] and u['player'] is not None:
                raise ValueError('solid doodad paint covers %s at %.1f,%.1f: move the doodad (GEN-DOOD-03)' % (u['type'], u['x'], u['y']))
        return self.terrain.paint_no_pathing(mask & ~self.terrain.no_pathing)

    def wall_off_unreachable(self, seeds=(), min_cells=1):
        """Paint every walkable cell that ground units cannot reach from the seeds (default: all start locations and
        every pre-placed unit) unpathable (Terrain.paint_no_pathing). For walkable-level masses that only form walls
        (Hollin Reach's ice shelf above the caverns, plateau mesas): nothing can stand there, a misplaced unit or doodad
        cannot use it, and solid doodads placed on it are no longer walk-through (GEN-DOOD-03). Call it after the
        terrain is final (plateaus, ramps, outline, mineral backing). Returns the painted cell count."""
        from scipy import ndimage as ndi
        from . import analysis as A
        lv, f1, rampm, h = self.terrain.grids()
        walk = A.walkable(lv, h); L, B, R, T = self.playable
        play = np.zeros_like(walk); play[B:T, L:R] = True; walk &= play
        lab, _ = ndi.label(walk, structure=np.ones((3, 3)))
        pts = list(seeds) or ([p['start'] for p in self.players.values() if p.get('start')] + [(u['x'], u['y']) for u in self.units if u['player'] is not None])
        keep = {int(lab[int(y), int(x)]) for x, y in pts if 0 <= int(y) < lab.shape[0] and 0 <= int(x) < lab.shape[1]} - {0}
        assert keep, 'wall_off_unreachable: no seed stands on walkable ground'
        mask = (lab > 0) & ~np.isin(lab, list(keep))
        sz = np.bincount(lab[mask].ravel(), minlength=lab.max() + 1)
        mask &= sz[lab] >= min_cells
        # never paint under resources or units (they stand on reachable ground by GEN-TER-12 anyway)
        for u in self.units:
            if 0 <= int(u['y']) < mask.shape[0] and 0 <= int(u['x']) < mask.shape[1] and mask[int(u['y']), int(u['x'])]:
                raise ValueError('wall_off_unreachable: %s at %.1f,%.1f stands on unreachable ground (GEN-TER-12)' % (u['type'], u['x'], u['y']))
        self.walled_cells = self.terrain.paint_no_pathing(mask)
        return self.walled_cells

    def clear_occluders(self, extra_targets=(), protect_types=()):
        """MIS-VIEW-01: remove every tall doodad that stands south of (in front of) a placed unit of a player or of a
        cinematic camera target, so nothing is hidden from the usual camera. Run before the objects are written (build does).
        Returns the removed doodads."""
        from .occlusion import hidden_by
        pts = [(u['x'], u['y']) for u in self.units if u['player'] is not None and 'Mineral' not in u['type'] and 'Geyser' not in u['type']]
        pts += [(s_[0], s_[1]) for cin in self.cinematics for s_ in cin.get('shot_list', [])] + list(extra_targets)
        gone = []
        for d in list(self.doodads):
            if d['type'] in protect_types: continue
            if any(hidden_by([d], x, y) for x, y in pts): self.doodads.remove(d); gone.append(d)
        return gone

    def snap_units_walkable(self, max_move=3.0, skip=()):
        """MIS-PLACE-03: move every placed ground unit (not structure, resource, air) whose footprint disc is not fully
        walkable, or spans two cliff levels, to the nearest open cell (at most `max_move` cells; ValueError otherwise).
        Call after the terrain is final (outline, wall_off_unreachable). Returns [(type, from, to)]."""
        from . import analysis as A
        from .terrain import Terrain  # noqa: F401
        lv, f1, rampm, h = self.terrain.grids()
        walk = A.walkable(lv, h); cl = A.cell_levels(lv); L, B, R, T = self.playable
        play = np.zeros_like(walk); play[B:T, L:R] = True; walk &= play
        pn = getattr(self.terrain, 'pnp_mask', None)
        F = CU.unit_facts()['units']; AIRT = {'Mutalisk', 'Overseer', 'Overlord', 'Corruptor', 'BroodLord', 'Viper', 'Medivac', 'Banshee', 'Raven', 'Liberator', 'Phoenix', 'Observer', 'SpecialOpsDropship'}
        def ok(x, y, r):
            cells = [(j, i) for j in range(int(y - r) - 1, int(y + r) + 2) for i in range(int(x - r) - 1, int(x + r) + 2)
                     if 0 <= j < walk.shape[0] and 0 <= i < walk.shape[1] and (math.hypot(i + .5 - x, j + .5 - y) <= r or (i == int(x) and j == int(y)))]
            return cells and all(walk[p] for p in cells) and len({int(cl[p]) for p in cells}) == 1
        moved = []
        for u in self.units:
            t = u['type']; f = F.get(t) or {}
            if u['player'] is None or f.get('structure') or t in AIRT or 'Mineral' in t or 'Geyser' in t or u['id'] in skip: continue
            r = min(float(f.get('radius') or 0.5), 0.75)
            if ok(u['x'], u['y'], r): continue
            best = None
            for dj in np.arange(-max_move, max_move + 0.01, 0.5):
                for di in np.arange(-max_move, max_move + 0.01, 0.5):
                    d = math.hypot(di, dj)
                    if d <= max_move and (best is None or d < best[0]) and ok(u['x'] + di, u['y'] + dj, r): best = (d, u['x'] + di, u['y'] + dj)
            if not best: raise ValueError('snap_units_walkable: %s at %.1f,%.1f has no open ground within %g cells' % (t, u['x'], u['y'], max_move))
            moved.append((t, (round(u['x'], 1), round(u['y'], 1)), (round(best[1], 1), round(best[2], 1)))); u['x'], u['y'] = best[1], best[2]
        return moved

    # ---------- outline and edges (GEN-EDGE-01..03, docs/knowledge/sc2-map-edges.md) ----------
    def shape_outline(self, inset=(3, 14), lobes=3, protect=(), level=0, apply=True):
        """Organic playable outline (edges.organic_outline): a noisy unpathable band along every side, rounded corners
        and a few bites, as on Blizzard campaign maps. Bases (16), starts (12), ramps (8) and units (4) are protected
        automatically; add objective sites or paths in protect [(x, y, r)]. Call after the plateaus, bases and ramps."""
        from . import edges
        prot = list(protect) + [(r[0], r[1], 8.0) for r in self.terrain.ramps] + [(b['hall'][0], b['hall'][1], 16.0) for b in self.bases]
        prot += [(p['start'][0], p['start'][1], 12.0) for p in self.players.values() if p.get('start')]
        prot += [(u['x'], u['y'], 4.0) for u in self.units if u['player'] is not None]
        return edges.organic_outline(self.terrain, self.playable, prot, inset=inset, lobes=lobes, seed=self.rng.random(), level=level, apply=apply)

    def dress_edges(self, types, count=None, layers=(1, 2), amp=1.6):
        """Dress everything outside the walkable outline like Blizzard maps (edges.dress_outside): height variation and
        noise-painted textures on the unpathable low ground, and varied doodads there (types: tileset-fitting edge
        types, e.g. edges.edge_types_for(tileset) plus your own; at most 35 % of one type; large ones keep 3 cells off
        the wall so no clump hugs the playable edge). count default: 2.6 per 100 outside cells (GEN-EDGE-02 needs
        at least 1.8; the default dresses richer than the minimum so placement losses still clear it)."""
        from . import edges
        from scipy import ndimage as ndi
        edges.dress_outside(self.terrain, self.playable, layers=layers, amp=amp)
        from . import analysis as A
        cl = A.cell_levels(self.terrain.vertex_levels()); Hc, Wc = cl.shape
        lab, _ = ndi.label(cl == 0); border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
        outer = np.isin(lab, list(border)); wall = ndi.distance_transform_edt(outer)
        if count is None: count = int(outer.sum() * 0.026)
        ys, xs = np.nonzero(outer & (wall >= 1.5)); order = list(range(len(xs))); self.rng.shuffle(order)
        placed = []; used = {}; n = 0
        for i in order:
            if n >= count: break
            x, y = xs[i] + self.rng.uniform(0.2, 0.8), ys[i] + self.rng.uniform(0.2, 0.8)
            if not (1 <= x <= Wc - 1 and 1 <= y <= Hc - 1): continue
            if any(math.hypot(x - px, y - py) < 3.0 for px, py in placed): continue
            t = self.rng.choice(types)
            if n >= 6 and used.get(t, 0) + 1 > 0.35 * (n + 1): continue
            c = doodad_size(t)
            if c == 'large' and wall[ys[i], xs[i]] < 3.0: continue
            if blocked_doodad(t): continue
            lo, hi = SCALE[c]; self.doodad(t, x, y, scale=round(self.rng.uniform(lo, hi), 2)); placed.append((x, y)); used[t] = used.get(t, 0) + 1; n += 1
            for _ in range(self.rng.randint(1, 4) if c != 'large' else 0):      # grouped compositions as on Blizzard maps (doodad_variety)
                a = self.rng.uniform(0, 6.283); r = self.rng.uniform(1.0, 2.5); gx, gy = x + r * math.cos(a), y + r * math.sin(a)
                if not (1 <= gx <= Wc - 1 and 1 <= gy <= Hc - 1) or not outer[int(gy), int(gx)] or wall[int(gy), int(gx)] < 1.5: continue
                if any(math.hypot(gx - px, gy - py) < 1.0 for px, py in placed): continue
                self.doodad(t, gx, gy, scale=round(self.rng.uniform(lo, hi) * 0.85, 2)); placed.append((gx, gy)); used[t] += 1; n += 1
        self.edge_dressing = dict(outside_cells=int(outer.sum()), doodads=n, types=len(used))
        return n
    def counter(self, key, title, total, total_expr=None):
        """Live progress counter (MIS-COUNTER-01). Returns galaxy snippets: show (call once, e.g. with the objective) and
        set(value_expr). The panel reads '<title>: n/total'; objectives are never renamed to show progress."""
        i = len(self.counters); assert i < 4, 'at most 4 counters'
        self.counters.append(dict(key=key, title=title, total=int(total), index=i))
        # total_expr: a galaxy int expression when the total depends on the difficulty (e.g. an alert cap 4/3/3/2);
        # total stays the Normal value for the manifest. Counters stack at the top centre (index 0 on top, 60 px apart).
        tot = total_expr if total_expr else '%d' % int(total)
        return dict(index=i, show='vsf_CounterShow(%d, StringToText("%s"), %s);' % (i, title.replace('"', "'"), tot),
                    set=lambda v, i=i: 'vsf_CounterSet(%d, %s);' % (i, v), hide='vsf_CounterHide(%d);' % i)
    def countdown(self, key, title):
        """Visible countdown (MIS-TIMER-01). The mission code must define the trigger function
        `bool vsf_Expire_<key> (bool testConds, bool runActions)` that does what the countdown announced; it runs when the
        timer reaches 0:00. Returns galaxy snippets: start(seconds_expr) and stop (cancel on success)."""
        i = len(self.countdowns); assert i < 4, 'at most 4 countdowns'
        self.countdowns.append(dict(key=key, title=title, index=i, handler='vsf_Expire_' + key))
        return dict(index=i, handler='vsf_Expire_' + key,
                    start=lambda secs, i=i: 'vsf_CountdownStart(%d, StringToText("%s"), %s, "vsf_Expire_%s");' % (i, title.replace('"', "'"), secs, key),
                    stop='vsf_CountdownStop(%d);' % i)

    def area_buff(self, key, source, radius, behavior, target_player, interval=1.0):
        """Area buff loop (MIS-AREA-BUFF-01, check area_buffs): while the source unit lives, every `interval` seconds the
        buff `behavior` is put on target_player's non-structure units within `radius` of the source (e.g. a ward's slowing
        field). The buff needs its own duration longer than the interval (so it fades soon after a unit leaves) and a
        name and tooltip (the player sees it). source: an object id from unit() or a galaxy unit expression.
        Returns galaxy snippets start (call once, e.g. in vsf_MissionStart) and stop."""
        i = len(self.area_buffs); assert i < 9, 'at most 9 area buffs'
        assert 0 < radius <= 30, 'area buff radius %s outside 0-30' % radius
        assert interval >= 0.25 and abs(interval * 4 - round(interval * 4)) < 1e-6, 'area buff interval must be a multiple of 0.25 s'
        src = 'UnitFromId(%d)' % source if isinstance(source, int) else source
        self.area_buffs.append(dict(key=key, index=i, radius=float(radius), behavior=behavior, player=int(target_player), interval=float(interval)))
        return dict(index=i, start='vsf_AreaBuffStart(%d, %s, %.2f, "%s", %d, %.2f);' % (i, src, radius, behavior, int(target_player), interval),
                    stop='vsf_AreaBuffStop(%d);' % i)

    def revive(self, key, unit_id, seconds, x, y, title, line, energy=None):
        """Revive timer (MIS-REVIVE-01, check revive_timers) for a hero-like unit placed with unit(): when it dies, the
        announcing line plays (line: a say() snippet, e.g. "Venn is down. The brood will bring her back."), then a visible
        countdown `title` runs for `seconds` (a galaxy fixed expression, e.g. a difficulty value), and at 0:00 the unit is
        created again at (x, y) with `energy` (None = the unit type's default). Uses one countdown slot.
        Returns galaxy snippets watch (call once at mission start) and unit (the current unit, after any revive)."""
        i = len(self.revives); assert i < 5, 'at most 5 revive timers'
        assert line and 'vsf_Say(' in line, 'a revive needs an announcing line (a say() snippet)'
        cd = self.countdown('revive_' + key, title)
        died = 'vsf_Died_' + key
        self.mission_code('bool %s (bool testConds, bool runActions) {\n    %s\n    %s\n    return true;\n}\n'
                          'bool %s (bool testConds, bool runActions) {\n    vsf_ReviveNow(%d);\n    return true;\n}'
                          % (died, line, cd['start'](seconds), cd['handler'], i))
        self.revives.append(dict(key=key, index=i, unit=unit_id, seconds=str(seconds), point=[float(x), float(y)], countdown=cd['index'],
                                 handler=cd['handler'], died=died, energy=energy))
        return dict(index=i, watch='vsf_ReviveWatch(%d, UnitFromId(%d), Point(%.1f, %.1f), %.1f, %d, "%s");'
                    % (i, unit_id, x, y, -1.0 if energy is None else float(energy), cd['index'], died),
                    unit='vsf_ReviveUnit(%d)' % i)

    def tint(self, unit, rgb):
        """Recolour every actor of a unit (check actor_messages), e.g. one stage of a structure's shell.
        unit: an object id or a galaxy unit expression; rgb: three integers 0-255. Returns the galaxy call."""
        r, g, b = [int(v) for v in rgb]
        assert all(0 <= v <= 255 for v in (r, g, b)), 'tint %s outside 0-255' % (rgb,)
        u = 'UnitFromId(%d)' % unit if isinstance(unit, int) else unit
        self.tints.append([r, g, b])
        return 'vsf_Tint(%s, %d, %d, %d);' % (u, r, g, b)

    # ---------- build ----------
    def _objects_xml(self):
        out = ['<?xml version="1.0" encoding="utf-8"?>', '<PlacedObjects Version="27">']
        for p in sorted(self.players.values(), key=lambda p: p['id']):
            if p.get('start') is None: p['start_id'] = 0; continue
            p['start_id'] = self._id()
            out.append('    <ObjectPoint Id="%d" Position="%.4g,%.4g,0" Scale="1,1,1" Type="StartLoc" Name="Start Location %03d" Color="0,0,0,0"/>'
                       % (p['start_id'], p['start'][0], p['start'][1], p['id']))
        for u in self.units:
            attrs = 'Id="%d" Position="%.4g,%.4g,0" Rotation="%.4f" Scale="1,1,1" UnitType="%s"' % (u['id'], u['x'], u['y'], math.radians(u['facing']), u['type'])
            if u['player'] is not None: attrs += ' Player="%d"' % u['player']
            if u.get('resources') is not None: attrs += ' Resources="%d"' % u['resources']
            flag = '\n        <Flag Index="ForcePlacement" Value="1"/>\n    </ObjectUnit>' if u['force'] else ''
            out.append('    <ObjectUnit %s%s' % (attrs, '>' + flag if flag else '/>'))
        for d in self.doodads:
            z = self.terrain.height_at(d['x'], d['y'])
            var = ' Variation="%d"' % d['var'] if d['var'] is not None else ''
            out.append('    <ObjectDoodad Id="%d" Position="%.4g,%.4g,%.4g" Rotation="%.4f" Scale="%.3g,%.3g,%.3g" Type="%s"%s/>'
                       % (self._id(), d['x'], d['y'], z, math.radians(d['rot']), d['scale'], d['scale'], d['scale'], d['type'], var))
        out.append('</PlacedObjects>'); return '\n'.join(out) + '\n'

    def _regions_xml(self):
        out = ['<?xml version="1.0" encoding="utf-8"?>', '<Regions>']
        for r in self.regions:
            out.append('    <region id="%d">\n        <name value="%s"/>\n        <shape type="rect">\n            <quad value="%g,%g,%g,%g"/>\n        </shape>\n    </region>'
                       % (r['id'], r['name'], *r['rect']))
        out.append('</Regions>'); return '\n'.join(out) + '\n'

    def _teams_code(self):
        ps = sorted(self.players.values(), key=lambda p: p['id']); out = []
        for a in ps:
            for b in ps:
                if a['id'] != b['id']: out.append('    vsf_Team(%d, %d, %s);' % (a['id'], b['id'], 'true' if a['team'] == b['team'] else 'false'))
        return '\n'.join(out)
    def _tech_code(self):
        out = []
        for p, t in sorted(self.tech_rules.items()):
            out += ['    TechTreeUnitAllow(%d, "%s", false);' % (p, u) for u in t['deny_units']]
            out += ['    TechTreeUpgradeAllow(%d, "%s", false);' % (p, u) for u in t['deny_upgrades']]
            out += ['    TechTreeUpgradeAddLevel(%d, "%s", %d);' % (p, u, n) for u, n in sorted(t['add_levels'].items())]
        for p in sorted(q['id'] for q in self.players.values() if q['control'] == 'user' and q['id'] in self.morphs_allowed):
            ok = self.morphs_allowed[p]      # opt-in: once allow_morphs is called, every other morph is switched off
            out += ['    TechTreeAbilityAllow(%d, AbilityCommand("%s", 0), false);' % (p, a) for a in sorted(self.player_morphs(p) - ok)]
        return '\n'.join(out)
    def easy_tier(self, players, share=0.3, protect=()):
        """MIS-DIFF-03: remove about `share` of every pre-placed enemy encounter on Easy (largest units first, never the
        protected ids such as objectives, alarms or bosses). Adds the ids to tier 'normal' (present from Normal up)."""
        from . import encounters as EN
        F = CU.unit_facts()['units']; meta = {m['id']: m for m in self.custom.meta if m.get('kind') == 'unit'}
        def sup(t, d=0):
            if t in meta and meta[t].get('parent') and d < 4: return sup(meta[t]['parent'], d + 1)
            f = F.get(t) or {}
            return 0.0 if t in meta or f.get('worker') else float(f.get('food', 0) or 0)
        taken = {i for v in self.tier.values() for i in v}
        us = [u for u in self.units if u['player'] in players and u['id'] not in taken]
        ids = EN.easy_tier(us, lambda t: abs(sup(t)), share, set(protect)); self.tier['normal'] += ids; return ids

    def _tiers_code(self):
        out = []
        for k, lv in (('normal', 2), ('hard', 3), ('brutal', 4)):
            ids = self.tier.get(k) or []
            if ids: out += ['    if (vsf_difficulty < %d) {' % lv] + ['        UnitRemove(UnitFromId(%d));' % i for i in ids] + ['    }']
        return '\n'.join(out)

    def _unit_setup_code(self):
        out = []
        for uid, life, inv in self.unit_setup:
            if life: out += ['    UnitSetPropertyFixed(UnitFromId(%d), c_unitPropLifeMax, %.1f);' % (uid, life), '    UnitSetPropertyFixed(UnitFromId(%d), c_unitPropLife, %.1f);' % (uid, life)]
            if inv: out.append('    UnitSetState(UnitFromId(%d), c_unitStateInvulnerable, true);' % uid)
        return '\n'.join(out)

    def dialogue_script(self):
        """Markdown dialogue script with speaker, portrait, delivery note and the marked-up line (for voice actors)."""
        rows = ['| Id | Speaker | Portrait | Delivery | Line (markup: *stress*, (s) pause) |', '|---|---|---|---|---|']
        rows += ['| %s | %s | %s | %s | %s |' % (l['id'], l['speaker'], l['unit'], l.get('delivery', ''), l.get('marked', l['text'])) for l in self.lines]
        return '# Dialogue script - %s\n\n' % self.title + '\n'.join(rows) + '\n'

    def runtime_code(self):
        d = self.difficulty
        code = RUNTIME
        for k, v in (('AI_EASY', d['ai']['easy']), ('AI_NORMAL', d['ai']['normal']), ('AI_HARD', d['ai']['hard']), ('AI_BRUTAL', d['ai']['brutal']),
                     ('SCALE_EASY', d['scale']['easy']), ('SCALE_NORMAL', d['scale']['normal']), ('SCALE_HARD', d['scale']['hard']),
                     ('SCALE_BRUTAL', d['scale']['brutal']), ('PICK_TIMEOUT', self.pick_timeout), ('EARLY_INIT', getattr(self, 'early_init', '')), ('MISSION_CODE', (getattr(self, 'pre_code', '') + getattr(self, 'stealth_code', '') + self.cine_code + self.code).strip()),
                     ('START_MINERALS', int(self.start_resources['minerals'])), ('START_GAS', int(self.start_resources['gas'])),
                     ('LIGHTING', self.terrain.lighting), ('TIME_OF_DAY', self.time_of_day or ''),
                     ('TEAMS', self._teams_code()), ('TECH', self._tech_code()), ('UNIT_SETUP', self._unit_setup_code()), ('TIERS', self._tiers_code())):
            code = code.replace('@%s@' % k, str(v))
        modes = {p.get('ai', 'melee') for p in self.players.values() if p['control'] == 'computer'}
        assert len(modes) <= 1, 'computer players mix melee and campaign AI: %s' % modes
        code = code.replace('@AI_INIT@', 'CampaignInitAI();' if modes == {'campaign'} else 'MeleeInitAI();')
        # PlayerSetDifficulty renames a computer slot to the melee lobby name "A.I. 1 (Easy)",
        # hiding the MapInfo player name; campaign AI keeps the fitting faction/story name.
        code = code.replace('@AI_DIFFICULTY@', '' if modes == {'campaign'} else 'PlayerSetDifficulty(p, vsf_AILevel(vsf_difficulty));')
        for ln in self.lines:
            code = code.replace('@DUR_%s@' % ln['id'], '%.2f' % max(1.0, ln.get('duration') or len(ln['text']) / 14.0))
        return code

    def set_loading_screen(self, image=None, title=None, tip=None, body=None, restart_tip=None,
                           size=(1920, 1080), fit='contain', override=None):
        """Configure the loading screen written by build() (GEN-LOADING-01). image: PNG/JPEG/TGA/DDS path or PIL Image
        for a mod or campaign map. Ladder maps use their own top-down map unless an explicit override
        dict(source='composed' or 'custom', reason='...') is declared. Text is English."""
        self.loading_screen_options = dict(image=image, title=title, tip=tip, body=body, restart_tip=restart_tip,
                                           size=size, fit=fit)
        if override is not None:
            from . import loading_screen
            problems = loading_screen.override_problems(override)
            if problems: raise ValueError('loading screen: ' + '; '.join(problems))
            self.loading_screen_options['override'] = dict(override)
        return self

    def build(self, out_path, write_components=True, tts=True):
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        W, H = self.terrain.W, self.terrain.H
        self.occluders_removed = len(self.clear_occluders()) if self.kind == 'mission' else 0   # MIS-VIEW-01
        self.solid_painted = self.paint_solid_doodads()
        files = dict(self.terrain.files())
        objects = self._objects_xml()
        plist = [dict(id=p['id'], control=p['control'], team=p['team'], race=p['race'], color=p['color'], start_loc=p['start_id'])
                 for p in sorted(self.players.values(), key=lambda p: p['id'])]
        files['MapInfo'] = mapinfo.write(mapinfo.new(W, H, self.playable, self.terrain.lighting, plist, fog='Dark' if getattr(self, '_melee', False) else 'Black'))  # MIS-FOG-01: campaign black mask, melee grey mask
        audio = {}
        if self.lines and tts:
            for ln in self.lines:
                ogg, dur = voice.synthesize(ln.get('tts') or ln['text'], ln['voice'], fx=ln.get('fx') or 'none'); ln['duration'] = round(dur, 2); audio[ln['id']] = ogg
        if getattr(self, '_melee', False): trig_xml, script, tstrings = triggers.build_melee(self.title, seed=self.seed)
        else: trig_xml, script, tstrings = triggers.build(self.runtime_code(), self.title, seed=self.seed)
        files['Triggers'] = trig_xml; files['MapScript.galaxy'] = script
        wd = self.terrain.water_data_xml()
        if wd: files['Base.SC2Data\\GameData\\WaterData.xml'] = wd.encode()
        files['Objects'] = objects.encode(); files['Regions'] = self._regions_xml().encode()
        gs = {'DocInfo/Name': self.title, 'DocInfo/DescShort': self.title, 'DocInfo/DescLong': self.description or self.title,
              'MapInfo/Player00/Name': 'Neutral'}
        for p in self.players.values(): gs['MapInfo/Player%02d/Name' % p['id']] = p['name']
        gs['MapInfo/Player15/Name'] = 'Hostile'
        files['DocumentHeader'] = components.document_header(gs, self.deps)
        files['DocumentInfo'] = components.document_info(self.deps)
        files['ComponentList.SC2Components'] = components.component_list()
        files.update(components.version_files())
        files['Preload.xml'] = components.preload(self.terrain.tileset, [u['type'] for u in self.units if u['player'] is not None])
        gs.update(self.custom.strings)
        files['enUS.SC2Data\\LocalizedData\\GameStrings.txt'] = components.strings_txt(gs)
        if self.custom.entries:
            files.update(self.custom.files())
        # Write an explicit empty catalog for stock-only maps so the saved map proves which actors it defines (MIS-CUSTOM-10).
        files.setdefault('Base.SC2Data\\GameData\\ActorData.xml', b'<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n</Catalog>\n')
        files.update(self.custom.assets)   # imported models/textures/icons shipped in the archive
        if self.custom.hotkeys: files['enUS.SC2Data\\LocalizedData\\GameHotkeys.txt'] = components.strings_txt(self.custom.hotkeys)
        files['enUS.SC2Data\\LocalizedData\\TriggerStrings.txt'] = components.strings_txt(tstrings)
        if self.lines:
            snd = []
            for ln in self.lines:
                path = 'Assets\\Sounds\\VSF\\%s.ogg' % ln['id']
                if ln['id'] in audio: files[path] = audio[ln['id']]
                snd.append((ln['id'], path))
            files['Base.SC2Data\\GameData\\SoundData.xml'] = voice.sound_data_xml(snd)
        from . import render
        files['Minimap.tga'] = components.tga(render.minimap_array(self.terrain, self.units, 256, self.playable))
        manifest = dict(tool='StarSkillForge', kind=self.kind, title=self.title, size=[W, H], playable=list(self.playable),
                        tileset=self.terrain.tileset, players=list(self.players.values()), lines=self.lines,
                        difficulty=self.difficulty, tiers={k: list(v) for k, v in (getattr(self, 'tier', None) or {}).items()}, ramps=len(self.terrain.ramps), cliff_cells=self.terrain.cliff_cell_count,
                        bases=self.bases, start_resources=self.start_resources, time_of_day=self.time_of_day,
                        symmetry=getattr(self, 'symmetry', None), tech={str(k): v for k, v in self.tech_rules.items()},
                        stack=getattr(self, 'stack_name', 'multiplayer'), tech_info={str(k): v for k, v in self.tech_info.items()},
                        routes=self.routes, chokes=self.chokes, quests=self.quests, unit_setup=self.unit_setup,
                        counters=self.counters, countdowns=self.countdowns, custom=self.custom.meta, assets=sorted(self.custom.assets),
                        area_buffs=self.area_buffs, revives=self.revives, cinematics=self.cinematics,
                        edge_dressing=self.edge_dressing, alarm=getattr(self, 'alarm', None), patrols=getattr(self, 'patrols', []),
                        lures=getattr(self, 'lures', []), walled_cells=getattr(self, 'walled_cells', 0),
                        water=(dict(type=self.terrain.water['type'], height=self.terrain.water['height'], rects=self.terrain.water_rects()) if self.terrain.water else None),
                        naval=getattr(self, 'naval', None), mod=getattr(self, 'mod_info', None),
                        speakers=list(self.speakers.values()), safety=self.safety, wave_paths=self.wave_paths, remake=self.remake, wave_budget=self.wave_budget)
        if self.lines: files['StarSkillForge\\Dialogue_Script.md'] = self.dialogue_script().encode()
        files['StarSkillForge\\manifest.json'] = json.dumps(manifest, indent=1).encode()
        from . import loading_screen
        loading_kind = 'ladder' if getattr(self, '_melee', False) else self.kind
        loading_screen.apply(files, kind=loading_kind, **getattr(self, 'loading_screen_options', {}))
        kind = mpq.write(out_path, files)
        if write_components:
            cdir = out_path[:-len('.SC2Map')] + '_components'
            for n, b in files.items():
                p = os.path.join(cdir, n.replace('\\', '/')); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(b)
        return dict(path=out_path, container=kind, files=len(files))
