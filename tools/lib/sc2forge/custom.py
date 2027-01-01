"""Custom content: units, abilities, effects, behaviors, buttons and editor-composed models (GEN-CUSTOM-01).

Collects catalog entries and serialises them into Base.SC2Data/GameData/<Type>Data.xml, plus GameStrings and
GameHotkeys entries. Field names follow Blizzard GameData (SC2GameData, Liberty mod): CUnit AbilArray/CardLayouts,
CAbilEffectInstant Effect index="0" / Cost / CmdButtonArray, CEffectSet EffectArray, CEffectEnumArea AreaArray,
CEffectDamage Amount, CEffectModifyUnit ImpactUnit + VitalArray Change, CEffectApplyBehavior Behavior, CBehaviorBuff
Alignment/Duration/InfoIcon/Modification, CModel ScaleMin/ScaleMax, CActorModel parent ModelAddition with HostSiteOps and
UnitBirth/UnitDeath events, actor messages SetTintColor r,g,b and SetScale.
PROOF LEVEL: static only. Whether the SC2 Editor loads generator-written GameData, and whether actors parented on concrete
stock actors keep their look, is UNVERIFIED until the owner opens the map in the editor.
Every id the content links to is checked by check custom_content against the map's own data and the names-only stock list
data/sc2_catalog_refs.json."""
import json, os, re
from xml.sax.saxutils import quoteattr as qa

PREFIX = 'VSF_'
SITES = {'Origin': 'SOpAttachOrigin', 'Center': 'SOpAttachCenter', 'Overhead': 'SOpAttachOverhead', 'Head': 'SOpAttachHead',
         'Weapon': 'SOpAttachWeapon', 'HardPoint': 'SOpAttachHardPoint', 'OriginStationary': 'SOpAttachOriginStationary'}
FILES = {'CUnit': 'UnitData', 'CAbil': 'AbilData', 'CEffect': 'EffectData', 'CBehavior': 'BehaviorData', 'CButton': 'ButtonData',
         'CActor': 'ActorData', 'CModel': 'ModelData', 'CWeapon': 'WeaponData', 'CUpgrade': 'UpgradeData',
         'CValidator': 'ValidatorData', 'CRequirement': 'RequirementData', 'CRequirementNode': 'RequirementNodeData',
         'CFootprint': 'FootprintData', 'CSound': 'SoundData', 'CTexture': 'TextureData', 'CTurret': 'TurretData',
         'CMover': 'MoverData', 'CAccumulator': 'AccumulatorData', 'CTargetFind': 'TargetFindData', 'CItem': 'ItemData',
         'CLoot': 'LootData', 'CAlert': 'AlertData', 'CDecalPack': 'DecalPackData'}

def _family(cls):
    # requirement NODES (CRequirementOr, CRequirementCountUpgrade, ...) live in their own catalog (RequirementNodeData)
    # in Blizzard's data; only CRequirement itself is a RequirementData entry
    if cls.startswith('CRequirement'): return 'CRequirement' if cls == 'CRequirement' else 'CRequirementNode'
    return next((p for p in FILES if cls.startswith(p)), cls)
_REFS = None
def stock():
    global _REFS
    if _REFS is None: _REFS = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'sc2_catalog_refs.json')))
    return _REFS

_ARR = None
def abil_arrays():
    """Merged stock AbilArray link order per unit (names only; tools/scan_abil_arrays.py)."""
    global _ARR
    if _ARR is None: _ARR = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'abil_arrays.json')))['units']
    return _ARR

_ACT = None; _FACTS = None
def actor_events():
    """Stock CActorUnit own-unit event slots (data/unit_actor_events.json, tools/scan_unit_actors.py)."""
    global _ACT
    if _ACT is None: _ACT = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'unit_actor_events.json')))['actors']
    return _ACT
def unit_facts():
    """Stock CUnit facts (data/unit_facts.json): food, structure, worker, heroic, radii, footprint, attack/move/morph ids."""
    global _FACTS
    if _FACTS is None: _FACTS = json.load(open(os.path.join(os.path.dirname(__file__), 'data', 'unit_facts.json')))
    return _FACTS
def stock_actor_for(unit):
    """The stock CActorUnit whose unitName is <unit> (Blizzard names it like the unit)."""
    A = actor_events()
    if unit in A and A[unit]['unitName'] == unit: return unit
    return next((k for k, v in sorted(A.items()) if v['unitName'] == unit), None)
ROOT_SLOTS = 6     # On slots 0-5 (root template) are the only ones edited by index (see custom_unit)
SCALE_BAND = (0.85, 1.15)     # Blizzard campaign maps never scale placed combat units or buildings outside this band

def Attach(model, site='Overhead', scale=1.0, tint=None):
    """One stock model hosted on a custom unit (editor composition, no import). site: a key of SITES."""
    assert site in SITES, 'unknown attach site %s' % site
    return dict(model=model, site=site, scale=scale, tint=tint)

_CARDS = None
def stock_card_button_index(unit, abil):
    """Index of the button whose AbilCmd is <abil>,Execute on the merged final multiplayer command card (card 0) of a
    stock unit, or None. Later subgroup/multi-selection copies of other units' burrow buttons are ignored because only
    the unit's own ability id is matched, and the first (own) occurrence wins."""
    global _CARDS
    if _CARDS is None:
        import gzip
        path = os.path.join(os.path.dirname(__file__), '..', '..', 'checks', 'data', 'stock_command_cards.json.gz')
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            _CARDS = json.load(f)['stacks']['multiplayer']['units']
    cards = (_CARDS.get(unit) or {}).get('cards') or []
    for i, b in enumerate(cards[0] if cards else []):
        if b and b.get('AbilCmd') == abil + ',Execute':
            return i
    return None

def _num(v): return ('%.6f' % v).rstrip('0').rstrip('.') if isinstance(v, float) else str(v)

class Catalog:
    def __init__(self, prefix=PREFIX):
        self.prefix = prefix     # custom id prefix: VSF_ for maps, a mod's own prefix (e.g. XX_) for a ModProject
        self.overrides = []      # (class, stock id, reason, body lines, default flag): intended edits of stock entries (mods)
        self.entries = []        # (class, id, parent, body lines)
        self.strings = {}; self.hotkeys = {}; self.meta = []     # meta: dicts for the manifest (role, visual ...)
        self.models = {}         # composed/imported model id -> dict(base, scale, tint, attachments)
        self.assets = {}         # archive path -> bytes: imported model/texture/icon files shipped in the map
        self.stack = 'multiplayer'   # MapProject.stack() sets it: actor event slot numbers differ per dependency stack

    def _add(self, cls, eid, parent, body, attrs=None):
        """attrs: template token attributes of the element (e.g. CActorAction effectImpact/effectLaunch on GenericAttack)."""
        assert eid.startswith(self.prefix), 'custom ids start with %s (%s)' % (self.prefix, eid)
        assert not any(e[1] == eid and e[0][:5] == cls[:5] for e in self.entries), 'duplicate id %s' % eid
        self.entries.append((cls, eid, parent, body))
        if attrs: self.__dict__.setdefault('attrs', {})[(cls, eid)] = dict(attrs)

    # ---- models ----
    def composed_model(self, mid, base_model, scale=1.0, tint=None, attachments=(), reason=''):
        """CModel <mid> parented on a stock CModel with a uniform scale; tint and attachments are applied by the unit
        actor that uses it. Returns mid."""
        body = []
        if scale != 1.0:
            s = ','.join([_num(float(scale))] * 3); body += ['<ScaleMax value="%s"/>' % s, '<ScaleMin value="%s"/>' % s]
        self._add('CModel', mid, base_model, body)
        self.models[mid] = dict(base=base_model, scale=scale, tint=tint, attachments=list(attachments))
        self.meta.append(dict(kind='model', id=mid, base=base_model, scale=scale, tint=tint, attachments=[a['model'] for a in attachments], reason=reason))
        return mid

    def asset(self, path, data):
        """Ship an imported file (model, texture, icon) in the map archive at <path> (Assets\\...)."""
        path = path.replace('/', '\\')
        assert path.lower().startswith('assets\\'), 'imported assets live under Assets\\ (%s)' % path
        assert isinstance(data, (bytes, bytearray)) and data, 'asset %s needs non-empty bytes' % path
        self.assets[path] = bytes(data)
        return path

    def imported_model(self, mid, archive_path, data=None, scale=1.0, tint=None, reason=''):
        """CModel <mid> for an imported .m3 shipped in the map (data=bytes ships it; without data the
        caller ships it with asset()). Parent is the generic stock model template entry if present in
        data; the Model path points at the archive file. Check custom_content FAILs an imported model
        whose file is not shipped."""
        path = archive_path.replace('/', '\\')
        if data is not None: self.asset(path, data)
        body = ['<Model value=%s/>' % qa(path)]
        if scale != 1.0:
            sc = ','.join([_num(float(scale))] * 3); body += ['<ScaleMax value="%s"/>' % sc, '<ScaleMin value="%s"/>' % sc]
        self._add('CModel', mid, None, body)
        self.models[mid] = dict(base=None, scale=scale, tint=tint, attachments=[], imported=path)
        self.meta.append(dict(kind='model', id=mid, base=None, imported=path, scale=scale, tint=tint, attachments=[], reason=reason))
        return mid

    # ---- units ----
    def custom_unit(self, uid, parent, name, *, actor_parent=None, model=None, portrait=None, fields=None, abilities=(),
                    remove_abilities=(), buttons=(), remove_buttons=(), heroic=False, role='', showcase='', description=None,
                    keep_morphs=(), scale_reason='', scale_cue='', footprint=None, behaviors=(), remove_behaviors=(), burrow=None, stats='', power_reason='', actor_extra=(), weapons=None,
                    icon=None, wireframe=None, group_icon=None, wireframe_shield=(), buildable=None, cost=None, flags=None, build_tooltip=None):
        """CUnit <uid> parented on a stock unit plus a working CActorUnit (docs/knowledge/sc2-data-editor-units.md).

        Identity: Name, Description and the Leader/Hotkey/Select/Subgroup aliases and ReviveType are set to <uid>.
        A child of a CONCRETE stock entry inherits the template tokens (##id##, ##unitName##) already resolved to the
        parent, so without this the unit shows the parent's name (Venn appeared as "Queen").
        Actor: parented on the parent unit's stock actor (keeps portrait, wireframe, icons, sounds, death art), and every
        inherited own-unit event slot (UnitBirth/UnitRevive/UnitConstruction.<parent>...) is re-pointed to <uid> by index,
        as Blizzard does (voidmulti CarrierInterceptorDummy parent="Carrier": On index 0-5). Otherwise the actor is created
        for the stock unit's births and never for <uid> ("Unable to create unit actor. Creating fallback sphere unit.").
        Abilities: a second CAbilAttack/CAbilMove is refused; inherited stock morph abilities (e.g. BurrowQueenDown, which
        turns the unit into the stock QueenBurrowed) are removed unless listed in keep_morphs; no stock entry is written.
        Scale: a model scale outside 0.85-1.15 needs scale_reason and scale_cue (the visible in-game sign, e.g. the
        briefing line that names it) and scales Radius/SeparationRadius/InnerRadius/MinimapRadius; a scaled structure
        needs footprint= (a stock footprint id of the matching size). Check scale_justified, GEN-CUSTOM-04."""
        F = unit_facts(); pf = F['units'].get(parent) or {}
        removed = []
        abilities = list(abilities); buttons = list(buttons); extra_events = []; rebind = []
        if burrow:
            # Burrow like the stock unit (Hollin Reach v1: the stock morph was removed, so Venn could not burrow): own
            # morph abilities whose InfoArray points at the custom pair, and a burrowed form that shares this unit's
            # actor, as Blizzard's Queen actor serves QueenBurrowed (UnitBirth.QueenBurrowed and the MorphFrom/MorphTo
            # animation events, re-pointed here). The stock button faces BurrowDown/BurrowUp are reused.
            b = dict(dict(row=2, col=4), **burrow); form = b['form']
            down, up = uid + 'BurrowDown', uid + 'BurrowUp'
            self._add('CAbilMorph', down, b['down'], ['<InfoArray index="0" Unit="%s"/>' % form])
            self._add('CAbilMorph', up, b['up'], ['<InfoArray index="0" Unit="%s"/>' % uid])
            self.strings['Abil/Name/' + down] = 'Burrow'; self.strings['Abil/Name/' + up] = 'Unburrow'
            abilities.append(down)
            # the stock card already has a Burrow button bound to the removed stock morph: re-bind that slot by index
            # (a second button on the same row/column would stack two faces); detect the index on the merged card
            bdown = b.get('button_index'); bup = b.get('form_button_index')
            if bdown is None:
                # rebind the inherited stock Burrow button instead of stacking a second button on the same cell
                bdown = stock_card_button_index(parent, b['down'])
            assert bdown is not None, 'unit %s: no inherited %s button found on the merged card of %s' % (uid, b['down'], parent)
            rebind.append((bdown, down + ',Execute'))
            extra_events = ['<On Terms="UnitBirth.%s" Send="Create"/>' % form,
                            '<On Terms="UnitBirth.%s" Send="AnimBracketStart Burrow Burrow IGNORE Unburrow ClosingFull,OpeningPlayForever,Instant"/>' % form,
                            '<On Terms="AbilMorph.*.Cancel; MorphFrom %s; MorphTo %s" Send="AnimClear Burrow"/>' % (uid, form),
                            '<On Terms="AbilMorph.*.Finish; MorphTo %s; MorphFrom %s" Send="AnimBracketStop Burrow"/>' % (uid, form),
                            '<On Terms="AbilMorph.*.Finish; MorphTo %s; MorphFrom %s" Send="AnimClear Burrow"/>' % (uid, form)]
            if bup is None:
                # the burrowed form inherits the stock Unburrow button (bound to the removed stock up ability): rebind it
                bup = stock_card_button_index(b['stock_form'], b['up'])
            assert bup is not None, 'unit %s: no inherited %s button found on the merged card of %s' % (form, b['up'], b['stock_form'])
            fl = abil_arrays().get(b['stock_form']) or []
            assert b['up'] in fl, '%s is not on %s (%s)' % (b['up'], b['stock_form'], fl)
            fbody = ['<Name value="Unit/Name/%s"/>' % uid, '<Description value="Button/Tooltip/%s"/>' % uid]
            fbody += ['<%s value="%s"/>' % (k, uid) for k in ('LeaderAlias', 'HotkeyAlias', 'SelectAlias', 'SubgroupAlias', 'ReviveType')]
            if heroic: fbody.append('<Attributes index="Heroic" value="1"/>')
            fbody += ['<AbilArray index="%d" removed="1"/>' % fl.index(b['up']), '<AbilArray Link="%s"/>' % up,
                      '<CardLayouts index="0">', '    <LayoutButtons index="%d" AbilCmd="%s,Execute"/>' % (bup, up), '</CardLayouts>']
            self._add('CUnit', form, b['stock_form'], fbody)
            self.meta.append(dict(kind='unit', id=form, parent=b['stock_form'], morph_of=uid, role='burrowed form of %s (shares its actor)' % uid,
                                  removed_abilities=[[fl.index(b['up']), b['up']]], scale=1.0, behaviors=[], removed_behaviors=[]))
        lst = abil_arrays().get(parent) or []
        for a in remove_abilities:
            assert isinstance(a, str), 'remove_abilities takes ability ids, not indices (%r)' % (a,)
            assert lst and a in lst, 'ability %s is not in the merged AbilArray of %s (%s)' % (a, parent, lst)
            removed.append((lst.index(a), a))
        for a in pf.get('morph', []):          # stock morphs lead back to stock units
            if a not in keep_morphs and a in lst and all(a != r for _, r in removed): removed.append((lst.index(a), a))
        atk, mov = set(F['attack_abils']), set(F['move_abils'])
        left = [x for i, x in enumerate(lst) if x and i not in {k for k, _ in removed}] + list(abilities)
        assert sum(x in atk for x in left) <= 1, 'unit %s would have more than one CAbilAttack: %s' % (uid, [x for x in left if x in atk])
        assert sum(x in mov for x in left) <= 1, 'unit %s would have more than one CAbilMove: %s' % (uid, [x for x in left if x in mov])
        mdl = self.models.get(model) or {}; sc = float(mdl.get('scale', 1.0))
        scaled = not (SCALE_BAND[0] <= sc <= SCALE_BAND[1])
        if scaled:
            assert scale_reason and scale_cue, 'unit %s: model scale %.2f needs scale_reason and scale_cue (GEN-CUSTOM-04)' % (uid, sc)
            assert not pf.get('structure') or footprint, 'unit %s: a structure scaled %.2f needs footprint= of the matching size' % (uid, sc)
        f = dict(fields or {})
        if pf.get('structure'):
            # Drag selection prefers army units over buildings (stock Zealot SubgroupPriority 5
            # + ArmySelect, PhotonCannon/Gateway 2 without): a custom structure must stay below
            # units or box selection picks the building over the army inside it.
            f.setdefault('SubgroupPriority', 2)
            # Explicit ArmySelect=0 overrides an inherited ArmySelect=1 from a defence
            # parent (PhotonCannon): box selection keeps only ArmySelect units when any
            # are in the box, so an inherited flag makes the building drag-select with
            # the army and win the command card. Omitting the entry inherits it.
            flags = dict(flags or {}); flags['ArmySelect'] = 0
        if scaled:
            for k in ('radius', 'separationradius', 'innerradius', 'minimapradius'):
                if k in pf:
                    key = {'radius': 'Radius', 'separationradius': 'SeparationRadius', 'innerradius': 'InnerRadius', 'minimapradius': 'MinimapRadius'}[k]
                    f.setdefault(key, round(pf[k] * sc, 3))
        if footprint: f.setdefault('Footprint', footprint); f.setdefault('PlacementFootprint', footprint)
        body = ['<Name value="Unit/Name/%s"/>' % uid, '<Description value="Button/Tooltip/%s"/>' % uid]
        body += ['<%s value="%s"/>' % (k, uid) for k in ('LeaderAlias', 'HotkeyAlias', 'SelectAlias', 'SubgroupAlias', 'ReviveType')]
        body += ['<%s value=%s/>' % (k, qa(_num(v))) for k, v in f.items()]
        for res, amt in (cost or {}).items():
            body.append('<CostResource index=%s value=%s/>' % (qa(res), qa(_num(amt))))
        for fl, val in (flags or {}).items():
            body.append('<FlagArray index=%s value=%s/>' % (qa(fl), qa(_num(val))))
        if heroic: body.append('<Attributes index="Heroic" value="1"/>')
        body += ['<AbilArray index="%d" removed="1"/>' % i for i, _ in sorted(removed)]
        body += ['<AbilArray Link=%s/>' % qa(a) for a in abilities]
        # behaviors: remove_behaviors are stock BehaviorArray ids (e.g. SensorTowerRadar, whose range actor would draw the
        # stock 22-30 ring on the clone); the index comes from data/unit_facts.json 'behaviors' or must be index 0
        sb = pf.get('behaviors') or []
        for b in remove_behaviors:
            assert not sb or b in sb, 'behavior %s is not on %s (%s)' % (b, parent, sb)
            body.append('<BehaviorArray index="%d" removed="1"/>' % (sb.index(b) if sb else 0))
        body += ['<BehaviorArray Link=%s/>' % qa(b) for b in behaviors]
        if weapons is not None:
            # weapons=[] removes the inherited weapon (index 0); a list replaces
            # WeaponArray slots by index, so a custom ranged unit can carry its
            # own missile weapon instead of a hitscan stock weapon
            if not weapons:
                body.append('<WeaponArray index="0" removed="1"/>')
            for i, w in enumerate(weapons):
                # (weapon, turret) keeps a structure parent's turret explicit:
                # an immobile structure without its turret may never engage
                if isinstance(w, (tuple, list)):
                    body.append('<WeaponArray index="%d" Link=%s Turret=%s/>' % (i, qa(w[0]), qa(w[1])))
                else:
                    body.append('<WeaponArray index="%d" Link=%s/>' % (i, qa(w)))
        if buttons or remove_buttons or rebind:
            body.append('<CardLayouts index="0">')
            body += ['    <LayoutButtons index="%d" AbilCmd=%s/>' % (i, qa(c)) for i, c in rebind]
            body += ['    <LayoutButtons index="%d" removed="1"/>' % i for i in remove_buttons]
            body += ['    <LayoutButtons Face=%s Type="AbilCmd" AbilCmd=%s Row="%d" Column="%d"/>' % (qa(fc), qa(c), r, k) for fc, c, r, k in buttons]
            body.append('</CardLayouts>')
        self._add('CUnit', uid, parent, body)
        self.strings['Unit/Name/' + uid] = name
        self.strings['Button/Tooltip/' + uid] = description or role or name
        apar = actor_parent or stock_actor_for(parent)
        # Stock binding (liberty ActorData): UnitIcon is a plain value field, but Wireframe,
        # GroupIcon and WireframeShield are structs whose path sits in an <Image> child.
        # <Wireframe value="..."/> is silently ignored in game (no wireframe shown).
        asset_extra = []
        if icon:
            asset_extra.append('<UnitIcon value=%s/>' % qa(icon))
            # HeroIcon is inherited from the stock parent actor (e.g. EvolutionChamber) and
            # shows under the own wireframe in the selection panel if not overridden.
            asset_extra.append('<HeroIcon value=%s/>' % qa(icon))
        # Image arrays merge by index across inheritance: an unindexed <Image> APPENDS to the
        # stock parent actor's wireframe (two wireframes stacked in the selection panel), so
        # every image replaces its slot explicitly (index 0, shield states 0..2).
        if wireframe: asset_extra.append('<Wireframe><Image index="0" value=%s/></Wireframe>' % qa(wireframe))
        if group_icon or wireframe:
            asset_extra.append('<GroupIcon><Image index="0" value=%s/></GroupIcon>' % qa(group_icon or wireframe))
        if pf.get('structure') and model:
            # Placement/construction holograms: the stock actor fields are PlacementModel
            # and BuildModel (PhotonCannon actor: PhotonCannonPlacement/PhotonCannonBirth);
            # a PlacementActorModel element is not a unit-actor field and is silently
            # ignored, leaving the inherited stock hologram (flat disc / wrong building).
            asset_extra.append('<PlacementModel value=%s/>' % qa(model))
            asset_extra.append('<BuildModel value=%s/>' % qa(model))
        if wireframe_shield:
            asset_extra.append('<WireframeShield>' + ''.join('<Image index="%d" value=%s/>' % (i, qa(x)) for i, x in enumerate(wireframe_shield)) + '</WireframeShield>')
        for x in actor_extra:
            assert not re.search(r'<(Wireframe|GroupIcon|WireframeShield)\s+value=', x), \
                'unit %s: %s uses the ignored value form; Wireframe/GroupIcon are structs, pass wireframe=/group_icon= to custom_unit' % (uid, x)
        self._unit_actor(uid, parent, apar, model, portrait, extra_events, actor_extra=asset_extra + list(actor_extra))
        if buildable:
            # Buildable custom structure (MIS-CUSTOM-07): the builder's build ability gets an
            # InfoArray slot for this unit and the builder command card a button for it, as
            # stock ProtossBuild/Probe do (empty slot Build9, submenu card PBl1 index 1).
            # Without both, the structure exists in data but no worker can ever build it.
            b = dict(builder='Probe', build_ability='ProtossBuild', slot='Build9', time=45,
                     requirement=None, card_index=1, row=1, col=2, hotkey='R')
            b.update(buildable)
            assert icon, 'buildable unit %s needs icon= for its build button' % uid
            # Stock build-button tooltip form: short 'Warp in a <name>. <one role line>';
            # cost, requirement and build time are shown by the UI from unit/ability data,
            # never repeated as prose (a catalogue description here reads generic/wrong).
            self.custom_button(uid, icon, 'Warp In ' + name,
                               build_tooltip or ('Warp in a %s.' % name), b['hotkey'])
            req = ' Requirements=%s' % qa(b['requirement']) if b['requirement'] else ''
            self.override('CAbilBuild', b['build_ability'],
                          'custom buildable structure %s in the %s build menu' % (uid, b['builder']),
                          ['<InfoArray index=%s Unit=%s Time=%s>' % (qa(b['slot']), qa(uid), qa(_num(b['time']))),
                           '    <Button DefaultButtonFace=%s%s/>' % (qa(uid), req), '</InfoArray>'])
            self.override('CUnit', b['builder'],
                          'build button for custom structure %s on the %s command card' % (uid, b['builder']),
                          ['<CardLayouts index="%d">' % b['card_index'],
                           '    <LayoutButtons Face=%s Type="AbilCmd" AbilCmd=%s Row="%d" Column="%d"/>'
                           % (qa(uid), qa('%s,%s' % (b['build_ability'], b['slot'])), b['row'], b['col']),
                           '</CardLayouts>'])
            buildable = b
        self.meta.append(dict(kind='unit', id=uid, name=name, description=description or '', icon=icon, parent=parent, model=model, role=role, showcase=showcase, buildable=buildable,
                              removed_abilities=[[i, a] for i, a in sorted(removed)], scale=sc, scale_reason=scale_reason,
                              scale_cue=scale_cue, actor_parent=apar, behaviors=list(behaviors), removed_behaviors=list(remove_behaviors),
                              stats=stats, power_reason=power_reason))   # stats: MIS-CUSTOM-05; power_reason: MIS-CUSTOM-06
        return uid

    # ---- campaign heroes ----
    HERO_MIN = dict(life_factor=1.6, life_abs=250, armor=1, regen=0.5)    # MIS-HERO-10 (2026-12-09)

    def hero_unit(self, uid, name, *, look, race, life, life_regen, armor, energy, energy_start, energy_regen, speed,
                  creep_mult, sight, radius, weapons, kit, attributes=('Biological',), armor_name=None, model=None,
                  portrait=None, burrow=None, role='hero', showcase='', description=None, inner_radius=None,
                  cargo=2, speed_reason=''):
        """A campaign hero as Blizzard builds one (swarm campaign K5Kerrigan / KerriganGhostLab): a CUnit WITHOUT a parent,
        every field written, its own AbilArray (attack, stop, move + the kit) and its own CardLayout. Nothing is inherited,
        so no stock ability (Creep Tumor, Spawn Larva, stock morphs) and no stock card slot can leak in, and no index edit
        of a stock array is needed (Hollin Reach v2: Venn was a plain stock Queen with Creep Tumor, burrow on column 3).
        look: the stock unit whose actor (model, portrait, sounds, death) the hero wears.
        kit: [(ability, face, row, column)] - every position is checked against Blizzard's campaign heroes (card_positions).
        burrow: dict(form=<burrowed id>, down=<stock CAbilMorph parent>, up=<stock CAbilMorph parent>, look=<stock burrowed unit>)
        gives the hero its own burrow pair and a parentless burrowed form; buttons at the campaign position Row 2 Column 4."""
        F = unit_facts(); pf = F['units'].get(look) or {}
        ab = ['attack', 'stop', 'move'] + [k[0] for k in kit]
        card = [('Move', 'move,Move', 0, 0), ('Stop', 'stop,Stop', 0, 1), ('MoveHoldPosition', 'move,HoldPos', 0, 2),
                ('MovePatrol', 'move,Patrol', 0, 3), ('Attack', 'attack,Execute', 0, 4)]
        card += [(face, '%s,Execute' % a, r, col) for a, face, r, col in kit]
        def body_common(u, form=False):
            b = ['<Name value="Unit/Name/%s"/>' % uid, '<Description value="Button/Tooltip/%s"/>' % uid]
            b += ['<%s value="%s"/>' % (k, uid) for k in ('LeaderAlias', 'HotkeyAlias', 'SelectAlias', 'SubgroupAlias', 'ReviveType')]
            b += ['<Race value="%s"/>' % race, '<Mob value="Campaign"/>', '<DeathRevealRadius value="3"/>',
                  '<FlagArray index="UseLineOfSight" value="1"/>', '<FlagArray index="ArmySelect" value="1"/>',
                  '<FlagArray index="PreventDestroy" value="1"/>', '<PlaneArray index="Ground" value="1"/>']
            b += ['<Attributes index="%s" value="1"/>' % a for a in tuple(attributes) + ('Heroic',)]
            b += ['<LifeStart value="%s"/>' % _num(life), '<LifeMax value="%s"/>' % _num(life), '<LifeRegenRate value="%s"/>' % _num(life_regen),
                  '<LifeArmor value="%s"/>' % _num(armor), '<EnergyStart value="%s"/>' % _num(energy_start),
                  '<EnergyMax value="%s"/>' % _num(energy), '<EnergyRegenRate value="%s"/>' % _num(energy_regen),
                  '<AttackTargetPriority value="20"/>', '<Food value="0"/>', '<CostCategory value="Army"/>',
                  '<SubgroupPriority value="99"/>', '<RankDisplay value="Never"/>', '<KillDisplay value="Always"/>',
                  '<Radius value="%s"/>' % _num(radius), '<MinimapRadius value="%s"/>' % _num(radius),
                  '<InnerRadius value="%s"/>' % _num(inner_radius if inner_radius is not None else min(radius, 0.5)),
                  '<EditorCategories value="ObjectType:Hero,ObjectFamily:Campaign"/>']
            if armor_name: b.append('<LifeArmorName value="%s"/>' % armor_name)
            return b
        b = body_common(uid)
        b += ['<Speed value="%s"/>' % _num(speed), '<SpeedMultiplierCreep value="%s"/>' % _num(creep_mult),
              '<Acceleration value="1000"/>', '<LateralAcceleration value="46"/>', '<TurningRate value="999.8437"/>',
              '<StationaryTurningRate value="999.8437"/>', '<Sight value="%s"/>' % _num(sight),
              '<SeparationRadius value="%s"/>' % _num(radius), '<CargoSize value="%d"/>' % cargo,
              '<Collide index="Ground" value="1"/>', '<Collide index="ForceField" value="1"/>', '<Collide index="Small" value="1"/>',
              '<Collide index="Locust" value="1"/>', '<PushPriority value="11"/>']
        extra_events = []; hero_morphs = []
        if burrow:
            form = burrow['form']; down, up = uid + 'BurrowDown', uid + 'BurrowUp'
            self._add('CAbilMorph', down, burrow['down'], ['<InfoArray index="0" Unit="%s"/>' % form])
            self._add('CAbilMorph', up, burrow['up'], ['<InfoArray index="0" Unit="%s"/>' % uid])
            self.strings['Abil/Name/' + down] = 'Burrow'; self.strings['Abil/Name/' + up] = 'Unburrow'
            ab.append(down); card.append(('BurrowDown', down + ',Execute', 2, 4)); hero_morphs = [down]
            fb = body_common(form, True)
            fb += ['<Mover value="Burrowed"/>', '<Sight value="5"/>', '<SeparationRadius value="0"/>', '<Collide index="Burrow" value="1"/>',
                   '<FlagArray index="Cloaked" value="1"/>', '<FlagArray index="Buried" value="1"/>',
                   '<TurningRate value="719.4726"/>', '<StationaryTurningRate value="719.4726"/>',
                   '<AbilArray Link="stop"/>', '<AbilArray Link="%s"/>' % up, '<CardLayouts>',
                   '    <LayoutButtons Face="BurrowUp" Type="AbilCmd" AbilCmd="%s,Execute" Row="2" Column="4"/>' % up, '</CardLayouts>']
            self._add('CUnit', form, None, fb)
            self.meta.append(dict(kind='unit', id=form, parent=None, morph_of=uid, role='burrowed form of %s (shares its actor)' % uid,
                                  removed_abilities=[], scale=1.0, behaviors=[], removed_behaviors=[], hero=True))
            extra_events = ['<On Terms="UnitBirth.%s" Send="Create"/>' % form,
                            '<On Terms="UnitBirth.%s" Send="AnimBracketStart Burrow Burrow IGNORE Unburrow ClosingFull,OpeningPlayForever,Instant"/>' % form,
                            '<On Terms="AbilMorph.*.Cancel; MorphFrom %s; MorphTo %s" Send="AnimClear Burrow"/>' % (uid, form),
                            '<On Terms="AbilMorph.*.Finish; MorphTo %s; MorphFrom %s" Send="AnimBracketStop Burrow"/>' % (uid, form),
                            '<On Terms="AbilMorph.*.Finish; MorphTo %s; MorphFrom %s" Send="AnimClear Burrow"/>' % (uid, form)]
        b += ['<AbilArray Link=%s/>' % qa(a) for a in ab]
        b += ['<WeaponArray Link=%s/>' % qa(w) for w in weapons]
        b.append('<CardLayouts>')
        b += ['    <LayoutButtons Face=%s Type="AbilCmd" AbilCmd=%s Row="%d" Column="%d"/>' % (qa(f), qa(c), r, k) for f, c, r, k in card]
        b.append('</CardLayouts>')
        self._add('CUnit', uid, None, b)
        self.strings['Unit/Name/' + uid] = name
        self.strings['Button/Tooltip/' + uid] = description or role or name
        apar = stock_actor_for(look)
        self._unit_actor(uid, look, apar, model, portrait, extra_events)
        self.meta.append(dict(kind='unit', id=uid, parent=None, look=look, model=model, role=role, showcase=showcase, hero=True, morphs=hero_morphs,
                              kit=[list(k) for k in kit], life=life, armor=armor, speed=speed, speed_reason=speed_reason,
                              removed_abilities=[], scale=1.0, actor_parent=apar, behaviors=[], removed_behaviors=[]))
        return uid

    def _unit_actor(self, uid, parent, apar, model, portrait, extra_events, actor_extra=()):
        """Unit actor parented on the stock actor apar (see custom_unit); returns its attachments' ids."""
        mdl = self.models.get(model) or {}
        assert apar, 'no stock unit actor for %s' % parent
        ab = []
        ae = actor_events().get(apar) or {}
        slots = (ae.get('events') or {}).get(self.stack, ae.get('own_slots', {}))
        n_on = (ae.get('n_on') or {}).get(self.stack)
        pun = ae.get('unitName', parent)
        import re as _re
        full = (ae.get('full') or {}).get(self.stack, {})
        deep = []
        for k in sorted(slots, key=int):
            # Hollin Reach v2 (2026-12-09): index edits past the root slots gave "invalid Send field" / "event without a
            # triggering message" in game, because the live client's deep slot numbers differ from our local data. Only
            # the root slots 0-5 are edited by index, and always complete (Terms + Send + Target); every deeper own-unit
            # event is appended complete instead (never an index edit that relies on the parent's Send).
            t = _re.sub(r'(?<=[. ])%s(?=\.|;|$|\s)' % _re.escape(pun), uid, slots[k])
            assert t.strip(), 'empty Terms for slot %s of %s' % (k, apar)
            fe = full.get(k)
            assert fe and fe[0].strip(), 'no Send known for slot %s of %s: rescan with tools/scan_unit_actors.py' % (k, apar)
            send = fe[0]; tgt = fe[1] if len(fe) > 1 else ''
            ta = (' Target=%s' % qa(tgt)) if tgt else ''
            if model and send == 'Create %sBuild' % pun:
                # The stock construction actor (PhotonCannonBuild) is bound to the stock
                # unit: created for a custom clone it never receives its finish event and
                # its dark warp-in overlay stays on the built structure (built darker than
                # preplaced). The own BuildModel shows construction instead.
                continue
            if int(k) < ROOT_SLOTS: ab.append('<On index="%s" Terms=%s Send=%s%s/>' % (k, qa(t), qa(send), ta))
            else: deep.append('<On Terms=%s Send=%s%s/>' % (qa(t), qa(send), ta))
        ab += deep
        if model:
            # Built must look like preplaced: clear any construction tint/opacity at finish.
            ab.append('<On Terms="UnitConstruction.%s.Finish" Send="SetTintColor 255,255,255"/>' % uid)
            ab.append('<On Terms="UnitConstruction.%s.Finish" Send="SetOpacity 1.000000 0.000000"/>' % uid)
        ab += extra_events
        if model: ab.append('<Model value=%s/>' % qa(model))
        if portrait: ab.append('<PortraitModel value=%s/>' % qa(portrait))
        ab += list(actor_extra)
        ab.append('<HighlightTooltip value="Unit/Name/%s"/>' % uid)
        if mdl.get('tint'): ab.append('<On Terms="ActorCreation" Send="SetTintColor %d,%d,%d"/>' % tuple(mdl['tint']))
        atts = []
        for k, a in enumerate(mdl.get('attachments', [])):
            aid = '%s_Attach%d' % (uid, k); atts.append(aid)
            ab.append('<On Terms="ActorCreation" Send="Create %s"/>' % aid)
        self._add('CActorUnit', uid, apar, ab)
        for aid, a in zip(atts, mdl.get('attachments', [])):
            att = ['<Model value=%s/>' % qa(a['model']), '<HostSiteOps Ops="%s"/>' % SITES[a['site']], '<On Terms="ActorOrphan" Send="Destroy"/>']
            if a['scale'] != 1.0: att.append('<On Terms="ActorCreation" Send="SetScale %s"/>' % _num(float(a['scale'])))
            if a['tint']: att.append('<On Terms="ActorCreation" Send="SetTintColor %d,%d,%d"/>' % tuple(a['tint']))
            self._add('CActorModel', aid, 'ModelAddition', att)
        return atts

    # ---- abilities, effects, behaviors, buttons ----
    def custom_button(self, bid, icon, name, tooltip, hotkey):
        self._add('CButton', bid, None, ['<Icon value=%s/>' % qa(icon)])
        self.strings['Button/Name/' + bid] = name; self.strings['Button/Tooltip/' + bid] = tooltip
        self.hotkeys['Button/Hotkey/' + bid] = hotkey.upper()
        return bid

    def range_ring(self, bid, radius, name, tooltip, icon='Assets\\Textures\\btn-status-radar.dds', *, units=(), public=False, minimap=False):
        """A range ring on a structure: a hidden CBehaviorBuff (no radar, so it reveals nothing) and a
        CActorRange, Range = radius. units lists the structure unit types (CActorUnit ids) that carry it. By default
        the ring appears only while the owner selects one of those structures and disappears on deselection; it never
        appears on the minimap (GEN-RANGE-01). Use a separate placement-only indicator to show own and allied ranges
        while a building is being placed.
        public=True makes a persistent intentional alarm ring visible to every player in the game world, for example
        an enemy sensor in a stealth mission; document RANGE_INDICATOR_PUBLIC: <bid>_Ring :: <reason> in Design_Note.md.
        public=True, minimap=True additionally shows a public radar on the minimap; document
        RANGE_INDICATOR_STOCK: <bid>_Ring | SensorTowerRadar :: <reason>.
        Put bid in the unit's behaviors= and remove the stock SensorTowerRadar from a Sensor Tower clone. Returns bid;
        the actor is <bid>_Ring."""
        if not isinstance(public, bool) or not isinstance(minimap, bool):
            raise ValueError('public and minimap must be booleans')
        if minimap and not public:
            raise ValueError('a minimap range ring is only for a public radar; use public=True, minimap=True')
        if isinstance(units, str):
            units = (units,)
        units = tuple(units)
        if not public and not units:
            raise ValueError('range_ring needs units=(...) to show the ring only while those structures are selected')
        if any(not isinstance(u, str) or not re.fullmatch(r'[A-Za-z0-9_]+', u) for u in units):
            raise ValueError('units must contain unit actor ids')
        self._add('CBehaviorBuff', bid, None, ['<InfoIcon value=%s/>' % qa(icon), '<Alignment value="Positive"/>', '<InfoFlags index="Hidden" value="1"/>'])
        self.strings['Behavior/Name/' + bid] = name; self.strings['Behavior/Tooltip/' + bid] = tooltip
        body = ['<Range value="%s"/>' % _num(float(radius)), '<Icon value="Assets\\Textures\\RadarIcon1.dds"/>', '<IconArcLength value="1.5"/>',
                '<IconTint value="255,255,255,255"/>',
                '<RangeFlags index="Minimap" value="%d"/>' % int(minimap),
                '<Inherits index="Visibility" value="0"/>', '<FogVisibility value="Visible"/>']
        if public:
            body += ['<On Terms="Behavior.%s.On" Send="Create"/>' % bid, '<On Terms="Behavior.%s.Off" Send="Destroy"/>' % bid]
        else:
            for u in units:
                body += ['<On Terms="SelectionLocalUpdate.%s.Start" Send="Create"/>' % u,
                         '<On Terms="SelectionLocalUpdate.%s.Stop" Send="Destroy"/>' % u]
            body += ['<On Terms="Behavior.%s.Off" Send="Destroy"/>' % bid]
            body += ['<Filter index="%s" value="1"/>' % g for g in ('Ally', 'Neutral', 'Enemy')]
        self._add('CActorRange', bid + '_Ring', None, body)
        self.meta.append(dict(kind='range_ring', id=bid, radius=float(radius)))
        return bid

    def custom_target_ability(self, aid, name, tooltip, effect, *, icon, hotkey, range_, cursor_effect=None, energy=0, cooldown=0, novel=''):
        """CAbilEffectTarget (unit or point target, like Psionic Storm): Effect, Range, Arc, CursorEffect (an enum-area
        effect whose radius the targeting cursor shows), Cost; button with the same id. Script reactions use TriggerAddEventUnitAbility(..., AbilityCommand(aid, 0), stage) and
        EventUnitTargetPoint(); Prep/CastIntro/Finish times are written non-zero because a
        zero-duration stage chain applies its effect without reliably dispatching the
        ability-stage trigger events a script reaction (reveal/ping/counter) depends on.
        Arc=360 always: stock point abilities on casters that cannot turn to face the target
        (ScannerSweep/CalldownMULE/SupplyDrop/MassRecall on structures, Blink/Vortex/TimeWarp)
        carry Arc 360; PsiStorm/FungalGrowth/EMP omit it only because their mobile caster
        turns. Without Arc a structure caster (Turnable=0) can select practically no ground
        point manually, while a script order still casts - manual targeting must be diffed
        against the stock template, not only script-tested."""
        body = ['<Effect index="0" value=%s/>' % qa(effect), '<Range value="%s"/>' % _num(float(range_)),
                '<Arc value="360"/>', '<PrepTime value="0.2"/>', '<CastIntroTime value="0.2"/>',
                '<FinishTime value="0.2"/>']
        if cursor_effect: body.append('<CursorEffect value=%s/>' % qa(cursor_effect))
        cost = []
        if energy: cost.append('    <Vital index="Energy" value="%s"/>' % _num(energy))
        if cooldown: cost.append('    <Cooldown TimeUse="%s"/>' % _num(cooldown))
        if cost: body += ['<Cost>'] + cost + ['</Cost>']
        body.append('<CmdButtonArray index="Execute" DefaultButtonFace=%s/>' % qa(aid))
        self._add('CAbilEffectTarget', aid, None, body)
        self.strings['Abil/Name/' + aid] = name
        self.custom_button(aid, icon, name, tooltip, hotkey)
        self.meta.append(dict(kind='ability', id=aid, effect=effect, energy=energy, hotkey=hotkey.upper(), novel=novel, target='point', range=float(range_)))
        return aid

    def custom_ability(self, aid, name, tooltip, effect, *, icon, hotkey, energy=0, cooldown=0, life_cost=0, novel=''):
        """CAbilEffectInstant (no target) running one effect, with its button (same id)."""
        body = ['<Effect index="0" value=%s/>' % qa(effect)]
        cost = []
        if energy: cost.append('    <Vital index="Energy" value="%s"/>' % _num(energy))
        if life_cost: cost.append('    <Vital index="Life" value="%s"/>' % _num(life_cost))
        if cooldown: cost.append('    <Cooldown TimeUse="%s"/>' % _num(cooldown))
        if cost: body += ['<Cost>'] + cost + ['</Cost>']
        body.append('<CmdButtonArray index="Execute" DefaultButtonFace=%s/>' % qa(aid))
        self._add('CAbilEffectInstant', aid, None, body)
        self.strings['Abil/Name/' + aid] = name
        self.custom_button(aid, icon, name, tooltip, hotkey)
        self.meta.append(dict(kind='ability', id=aid, effect=effect, energy=energy, hotkey=hotkey.upper(), novel=novel))
        return aid

    def custom_effect(self, eid, kind, **kw):
        """kind: 'set' (effects=[...]), 'enum_area' (radius, effect, filters), 'damage' (amount, damage_kind='Spell'),
        'modify_unit' (life=+n/-n, impact='Target'|'Caster'), 'apply_behavior' (behavior)."""
        if kind == 'set': cls, body = 'CEffectSet', ['<EffectArray value=%s/>' % qa(e) for e in kw['effects']]
        elif kind == 'enum_area':
            cls = 'CEffectEnumArea'
            body = ['<LaunchLocation Value="TargetPoint"/>', '<ImpactLocation Value="TargetPoint"/>',
                    '<SearchFilters value=%s/>' % qa(kw['filters']), '<AreaArray Radius="%s" Effect=%s/>' % (_num(kw['radius']), qa(kw['effect']))]
        elif kind == 'damage': cls, body = 'CEffectDamage', ['<Amount value="%s"/>' % _num(kw['amount']), '<Kind value="%s"/>' % kw.get('damage_kind', 'Spell')]
        elif kind == 'modify_unit':
            cls = 'CEffectModifyUnit'
            body = ['<ImpactUnit Value="%s"/>' % kw.get('impact', 'Target'), '<VitalArray index="Life">', '    <Change value="%s"/>' % _num(kw['life']), '</VitalArray>']
        elif kind == 'apply_behavior': cls, body = 'CEffectApplyBehavior', ['<Behavior value=%s/>' % qa(kw['behavior'])]
        else: raise ValueError('unknown effect kind %s' % kind)
        self._add(cls, eid, None, body); return eid

    def custom_behavior(self, bid, name, tooltip, *, duration, icon, alignment='Negative', move_speed=None, attack_speed=None):
        """CBehaviorBuff. move_speed / attack_speed: Modification MoveSpeedMultiplier / AttackSpeedMultiplier (Blizzard
        BehaviorData attribute names; attack_speed below 1 attacks slower, Stimpack uses 1.5)."""
        body = ['<Alignment value="%s"/>' % alignment, '<InfoIcon value=%s/>' % qa(icon), '<Duration value="%s"/>' % _num(duration)]
        mod = ([' MoveSpeedMultiplier="%s"' % _num(move_speed)] if move_speed is not None else []) + \
              ([' AttackSpeedMultiplier="%s"' % _num(attack_speed)] if attack_speed is not None else [])
        if mod: body.append('<Modification%s/>' % ''.join(mod))
        self._add('CBehaviorBuff', bid, None, body)
        self.strings['Behavior/Name/' + bid] = name; self.strings['Behavior/Tooltip/' + bid] = tooltip
        return bid

    def power_source(self, bid, name, tooltip):
        """CBehaviorPowerSource cloned from the stock Pylon PowerSource behaviour:
        the structure generates a Protoss power field for nearby buildings and
        needs no Pylon itself (declared power exception, MIS-CUSTOM-06)."""
        self._add('CBehaviorPowerSource', bid, 'PowerSource', [])
        self.strings['Behavior/Name/' + bid] = name; self.strings['Behavior/Tooltip/' + bid] = tooltip
        self.meta.append(dict(kind='behavior', id=bid, name=name))
        return bid

    # ---- ranged weapons, projectiles and effect visuals ----
    def custom_missile_weapon(self, wid, parent_weapon, *, damage, ammo_unit, missile_model,
                              launch_effect_parent='ParticleDisruptors', launch_attach='Head',
                              launch_model=None, impact_model=None, launch_sound=None, impact_sound=None,
                              range_=None, period=None, target_filters=None):
        """A custom ranged weapon with a visible travelling projectile: damage
        effect, launch-missile effect, missile unit/model/actor and an attack
        action actor whose launch attach query names a point the custom model
        actually has. Returns wid; pass it as custom_unit(weapons=[wid])."""
        if target_filters:
            required = [x.strip() for x in target_filters.split(';', 1)[0].split(',')]
            assert not ('Ground' in required and 'Air' in required), (
                'weapon %s: TargetFilters %r requires Ground AND Air; required filters are AND, '
                'so it targets nothing - for both planes use '
                "'Visible;Missile,Stasis,Dead,Hidden,Invulnerable'" % (wid, target_filters))
        dmg = wid + 'Damage'; launch = wid + 'Launch'
        self._add('CEffectDamage', dmg, None, ['<Amount value=%s/>' % qa(_num(damage))])
        self._add('CEffectLaunchMissile', launch, launch_effect_parent,
                  ['<AmmoUnit value=%s/>' % qa(ammo_unit), '<ImpactEffect value=%s/>' % qa(dmg)])
        self._add('CUnit', ammo_unit, 'MISSILE', [])
        # The MISSILE template sets <Mover value="##id##"/>: the mover id must equal the
        # ammo unit id, as stock StalkerWeapon (unit) + StalkerWeapon (CMoverMissile
        # parent MissileDefault). Without this entry the game spams "attempting to
        # launch with an invalid mover" and the projectile never flies or damages.
        self._add('CMoverMissile', ammo_unit, 'MissileDefault', [])
        self._add('CModel', ammo_unit, missile_model, [])
        self._add('CActorMissile', wid + 'Missile', 'GenericAttackMissile',
                  ['<Model value=%s/>' % qa(ammo_unit)], attrs={'unitName': ammo_unit})
        body = ['<LaunchAttachQuery Methods=%s/>' % qa(launch_attach),
                '<Missile value=%s/>' % qa(wid + 'Missile')]
        if launch_model or launch_sound:
            body.append('<LaunchAssets%s%s/>' % (' Model=%s' % qa(launch_model) if launch_model else '',
                                                  ' Sound=%s' % qa(launch_sound) if launch_sound else ''))
        if impact_model or impact_sound:
            body.append('<ImpactMap index="None"%s%s/>' % (' Model=%s' % qa(impact_model) if impact_model else '',
                                                            ' Sound=%s' % qa(impact_sound) if impact_sound else ''))
        self._add('CActorAction', wid + 'Attack', 'GenericAttack', body,
                  attrs={'effectLaunch': launch, 'effectImpact': dmg})
        wbody = ['<Effect value=%s/>' % qa(launch), '<DisplayEffect value=%s/>' % qa(dmg)]
        if range_ is not None: wbody.append('<Range value=%s/>' % qa(_num(range_)))
        if period is not None: wbody.append('<Period value=%s/>' % qa(_num(period)))
        if target_filters: wbody.append('<TargetFilters value=%s/>' % qa(target_filters))
        self._add('CWeaponLegacy', wid, parent_weapon, wbody)
        self.meta.append(dict(kind='weapon', id=wid, parent=parent_weapon, damage=damage,
                              ammo_unit=ammo_unit, missile_model=missile_model))
        return wid

    def effect_fx(self, fid, effect, *, model=None, sound=None, behavior=None):
        """Visible/audible feedback for a custom effect or behavior: one-shot
        model+sound actors on Effect.<effect>.Start, continuous model on
        Behavior.<behavior>.On/Off. A custom ability without FX reads as a bug."""
        if model:
            if behavior:
                self._add('CActorModel', fid + 'Viz', 'ModelAnimationStyleContinuous',
                          ['<Model value=%s/>' % qa(model),
                           '<On Terms="Behavior.%s.On" Send="Create"/>' % behavior,
                           '<On Terms="Behavior.%s.Off" Send="Destroy"/>' % behavior])
            else:
                self._add('CActorModel', fid + 'Impact', 'ModelAnimationStyleOneShot',
                          ['<Model value=%s/>' % qa(model),
                           '<On Terms="Effect.%s.Start" Send="Create"/>' % effect])
        if sound:
            self._add('CActorSound', fid + 'Sound', 'SoundOneShot',
                      ['<Sound value=%s/>' % qa(sound),
                       '<On Terms="Effect.%s.Start" Send="Create"/>' % effect])
        return fid

    # ---- output ----
    def override(self, cls, stock_id, reason, body, default=False):
        """Intended edit of a STOCK entry (a mod changes stock rules, e.g. DroneHarvest amounts). Written as a sparse
        override with the stock id (Blizzard's layers do the same); every override carries a reason that the mod
        check prints, so an accidental stock-id collision is never silent (GEN-CUSTOM-01 id_collision)."""
        assert reason, 'override of %s %s needs a reason' % (cls, stock_id)
        self.overrides.append((cls, stock_id, reason, list(body), default))
        self.meta.append(dict(kind='override', cls=cls, id=stock_id, reason=reason))

    def files(self):
        out = {}
        # GEN-CUSTOM: never drop an entry silently; a class without a catalog file mapping is a build error
        lost = sorted({e[0] for e in self.entries if _family(e[0]) not in FILES} | {o[0] for o in self.overrides if _family(o[0]) not in FILES})
        if lost: raise ValueError('no catalog file mapping for %s; add it to sc2forge.custom.FILES' % ', '.join(lost))
        for prefix, fname in FILES.items():
            ents = [e for e in self.entries if _family(e[0]) == prefix]
            ovs0 = [o for o in self.overrides if _family(o[0]) == prefix]
            if not ents and not ovs0: continue
            # several overrides of one stock entry are merged into ONE element (two elements with the same id in one
            # catalog file would leave the result to the engine's load order); the reasons are joined
            ovs = []; at = {}
            for cls, sid, why, body, dflt in ovs0:
                k = (cls, sid)
                if k in at:
                    o = ovs[at[k]]; ovs[at[k]] = (cls, sid, o[2] + '; ' + why, o[3] + list(body), o[4] or dflt)
                else: at[k] = len(ovs); ovs.append((cls, sid, why, list(body), dflt))
            lines = ['<?xml version="1.0" encoding="utf-8"?>', '<Catalog>']
            for cls, sid, why, body, dflt in ovs:
                lines += ['    <!-- override: %s -->' % why.replace('--', '-'),
                          '    <%s%s id=%s>' % (cls, ' default="1"' if dflt else '', qa(sid))] + ['        ' + b for b in body] + ['    </%s>' % cls]
            for cls, eid, parent, body in ents:
                extra = ' unitName=%s' % qa(eid) if cls == 'CActorUnit' else ''
                extra += ''.join(' %s=%s' % (k, qa(v)) for k, v in sorted(getattr(self, 'attrs', {}).get((cls, eid), {}).items()))
                head = '    <%s id=%s%s%s' % (cls, qa(eid), ' parent=%s' % qa(parent) if parent else '', extra)
                lines += [head + ('/>' if not body else '>')] + (['        ' + b for b in body] + ['    </%s>' % cls] if body else [])
            lines.append('</Catalog>')
            out['Base.SC2Data\\GameData\\%s.xml' % fname] = ('\n'.join(lines) + '\n').encode('utf-8')
        return out
