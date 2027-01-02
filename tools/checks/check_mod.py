#!/usr/bin/env python3
"""Static checks for a StarSkillForge mod (.SC2Mod archive or its _components folder). Exit 1 on any FAIL.

  python3 tools/checks/check_mod.py output/<mod>/<Mod>.SC2Mod

Checks (rule GEN-MOD-01..11, 13..17): data XML well-formed; custom ids carry the mod prefix and every stock override is an
existing stock id with a stated reason; every custom unit has its own unit actor whose model resolves (mod CModel with an
asset inside the mod, or a stock model); every referenced button face, icon, weapon, behaviour, effect, validator and
ability resolves; names/tooltips/hotkeys exist and every <d ref> in a tooltip points at an existing entry; new LarvaTrain
slots do not collide with stock slots; the Galaxy library type-checks (plaxtony) and is generic (no map-specific ids:
no gv_/gt_/vsf_ symbols, no literal points or region ids); the mod sits on the multiplayer stack only; every actor a
mod actor creates and every model an attachment uses resolves (GEN-MOD-09); every behaviour-driven look change has a
designed onset, steady state and removal: an On event with a blended change and an Off event that reverts it with a
0.5-1 s blend (GEN-MOD-10); no stock harvest ability is overridden for everybody (team rules are per-player upgrades,
GEN-MOD-11).

  python3 tools/checks/check_mod.py <mod> --unittest <UnitTest.SC2Map> [--unittest-allowlist <allowlist.json>]
Checks that the unit test covers every mod-added id (GEN-TEST-03).

  python3 tools/checks/check_mod.py <mod> --map <test.SC2Map>   also checks the test map (GEN-MOD-12): it either EMBEDS the
mod (depends on the multiplayer stack only and carries every mod GameData entry, asset, string and library function,
so it opens with nothing else installed) or depends on the stack plus exactly this local mod, which must then be
delivered next to it (Mods/<mod> beside the map's folder or one up, README.md naming it); it starts the menu, and every 'Naval Reserve'
region lies mostly (>= 50 %) on liquid, the regions cover >= 75 % of all liquid, and each carries the right tag: 'Deep' when at least half of its liquid is over
unwalkable ground (naval only), 'Shallow' when most of it is over walkable ground (ground AND naval units; shallow
walkable water is valid liquid, Sasbe 2026-12-15).
Static passes do not prove that the mod works in the editor or in game."""
import os, re, sys, json, subprocess, tempfile, xml.etree.ElementTree as ET
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))
from sc2forge import reader, components
REFS = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_catalog_refs.json')))
IDS = json.load(open(os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'sc2_ids.json')))
STOCK = {'CUnit': set(IDS['units']), 'CAbil': set(IDS['abilities']) | set(REFS['abilities']), 'CUpgrade': set(IDS['upgrades']),
         'CButton': set(REFS['buttons']), 'CModel': set(REFS['models']), 'CActor': set(REFS['actors']), 'CEffect': set(REFS['effects']),
         'CBehavior': set(REFS['behaviors']), 'CWeapon': set(REFS['weapons'])}
ICONS = set(REFS['icons'])
STOCK_LARVA_SLOTS = {1, 2, 3, 4, 5, 7, 8, 10, 11, 12, 13, 15}     # merged LotV LarvaTrain InfoArray (Train8 = removed Baneling)
# stock default="1" templates (not in the id lists, which hold concrete entries); verified in Liberty UpgradeData
STOCK_DEFAULTS = {'CUpgrade': {'ZergGroundArmors', 'ZergFlyerArmors', 'ZergFlyerWeapons', 'ZergMeleeWeapons', 'ZergMissileWeapons'}}

def fam(cls):
    for k in ('CUnit', 'CAbil', 'CUpgrade', 'CButton', 'CModel', 'CActor', 'CEffect', 'CBehavior', 'CWeapon', 'CValidator', 'CRequirement', 'CFootprint'):
        if cls.startswith(k): return k
    return cls

def load(path):
    files = reader.read_folder(path) if os.path.isdir(path) else reader.read_archive(path)
    return {k.replace('/', '\\'): v for k, v in files.items()}

# merged LotV LarvaTrain: 0-based command index -> unit (Liberty/Swarm/Void/VoidMulti AbilData InfoArray Train<n+1>; Train8
# Baneling and Train14 are unused in multiplayer)
STOCK_LARVA_TRAIN = {0: 'Drone', 1: 'Zergling', 2: 'Overlord', 3: 'Hydralisk', 4: 'Mutalisk', 6: 'Ultralisk', 9: 'Roach', 10: 'Infestor',
                     11: 'Corruptor', 12: 'Viper', 14: 'SwarmHostMP'}
HARVEST = {'DroneHarvest', 'SCVHarvest', 'ProbeHarvest'}

def _gfun(src, name):
    m = re.search(r'\n\w+ %s \([^)]*\) \{\n(.*?)\n\}\n' % re.escape(name), src, re.S)
    return m.group(1) if m else None

def default_prefix(files):
    """custom id prefix of a mod without a manifest prefix: the prefix its own plugin claims, else the forge default"""
    for pl in mod_plugins():
        if hasattr(pl, 'owns') and pl.owns(files): return pl.PREFIX
    return 'VSF_'

def mod_plugins():
    """mod-specific static checks live beside each mod (mods/<mod>/mod_checks.py, local mods are not part of the
    public repository); every plugin whose applies(prefix, library) is true adds its rules."""
    import glob, importlib.util
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, 'mods', '*', 'mod_checks.py'))):
        sys.path.insert(0, os.path.dirname(f))
        spec = importlib.util.spec_from_file_location('mod_checks_' + os.path.basename(os.path.dirname(f)).replace('-', '_'), f)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); out.append(mod)
    return out

# ---- GEN-MOD-18 sounds and unit voice lines
# Small hand-written list of common stock base/parent CSound ids (generic ids only, no game data dump). Any other stock
# CSound id is only known when the user passes --stock-data <local SoundData.xml or extracted game data dir>.
STOCK_SOUND_PARENTS = frozenset({
    'Voice', 'Ready', 'Pissed', 'Death', 'ZergAck', 'TerranAck', 'ProtossAck',
    'ZergReady', 'TerranReady', 'ProtossReady', 'ZergPissed', 'TerranPissed', 'ProtossPissed',
    'ZergDeath', 'TerranDeath', 'ProtossDeath', 'DeathVoice', 'VoiceDeathAlways',
    'ZergHelp', 'TerranHelp', 'ProtossHelp',
    'Spell', 'Combat', 'UI', 'Movement', 'Alert', 'Foley', 'Interactive', 'Other',
    'Ambience_Object', 'Ambience_Map', 'MUSIC', 'VO', 'Campaign', 'CutScene', 'Briefings', 'SetPiece',
    'Announcer', 'Ping', 'Burrow',
})
# unit response slot names that are not CSound ids; using one as a parent never resolves
SLOT_NAME_PARENTS = {'What', 'Yes', 'Attack'}
SLOT_PARENT_HINT = {'What': 'Voice', 'Yes': 'Voice', 'Attack': 'Voice', 'Ready': 'Ready', 'Pissed': 'Pissed', 'Death': 'Death'}
STOCK_DATA_HINT = ('verify it in your local game data: rerun with --stock-data <local SoundData.xml or extracted game data '
                   'folder>, or look the id up in the SoundData.xml of the stock mods')
_STOCK_DATA = {'path': None, 'ids': None}

class StockDataError(Exception):
    pass

def load_stock_sound_ids(path):
    """CSound ids from the user's own local game data: one SoundData.xml, or every *SoundData.xml below an extracted folder."""
    if not os.path.exists(path): raise StockDataError('--stock-data path does not exist: %s' % path)
    if os.path.isfile(path): xmls = [path]
    else:
        xmls = []
        for dp, _, fns in os.walk(path):
            xmls += [os.path.join(dp, fn) for fn in fns if fn.lower().endswith('sounddata.xml')]
    ids = set(); bad = []
    for x in sorted(xmls):
        try: root = ET.parse(x).getroot()
        except (ET.ParseError, OSError) as e: bad.append('%s (%s)' % (x, e)); continue
        ids |= {el.get('id') for el in root.iter('CSound') if el.get('id')}
    if not ids:
        raise StockDataError('--stock-data %s: no CSound ids found%s' % (path, ' (' + '; '.join(bad[:3]) + ')' if bad else ''))
    return ids

def set_stock_data(path):
    _STOCK_DATA['path'] = path; _STOCK_DATA['ids'] = None

def stock_sounds():
    """(known stock CSound ids, full) where full is True when --stock-data supplied the complete local stock id set."""
    if _STOCK_DATA['path'] is None: return set(STOCK_SOUND_PARENTS), False
    if _STOCK_DATA['ids'] is None: _STOCK_DATA['ids'] = load_stock_sound_ids(_STOCK_DATA['path'])
    return set(STOCK_SOUND_PARENTS) | _STOCK_DATA['ids'], True

def sound_checks(files, prefix, label='', stock_data=None):
    """GEN-MOD-18: every CSound parent resolves (defined in the mod/map or a stock CSound id); the slot names What, Yes and
    Attack as parents always FAIL; any other parent that is neither defined here nor a known stock id FAILs when the full
    stock id set is loaded (--stock-data) and WARNs otherwise; every SoundArray value and DeathArray SoundLink of a custom
    unit actor points at an existing CSound; every sound file a CSound names exists in the archive/folder with the exact
    path case. Returns rows [(status, message)]."""
    out = []; tag = ('GEN-MOD-18 %s' % label).strip()
    ents = []
    for n, b in files.items():
        if not (n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml')): continue
        try: root = ET.fromstring(b)
        except ET.ParseError: continue
        ents += [el for el in root.iter() if isinstance(el.tag, str)]
    sounds = {el.get('id'): el for el in ents if el.tag == 'CSound' and el.get('id')}
    actors = [el for el in ents if el.tag.startswith('CActorUnit') and el.get('id')]
    if not sounds and not any(a.findall('SoundArray') or a.findall('DeathArray') for a in actors): return out
    if stock_data is not None: stock, full = set(STOCK_SOUND_PARENTS) | set(stock_data), True
    else: stock, full = stock_sounds()
    known = lambda i: i in sounds or i in stock
    actor_sounds = {el.get('id') for el in ents if el.tag == 'CActorSound' and el.get('id')}
    bad = []; warn = []
    # parents
    for sid, el in sorted(sounds.items()):
        p = el.get('parent')
        if not p: continue
        if p in SLOT_NAME_PARENTS and p not in sounds:
            bad.append('CSound %s has parent "%s" ("%s" is a unit response slot name, not a CSound id; stock unit %s sounds use parent="%s")' % (sid, p, p, p, SLOT_PARENT_HINT[p]))
        elif not known(p):
            if full: bad.append('CSound %s has parent "%s" which is neither defined here nor a stock CSound' % (sid, p))
            else: warn.append('CSound %s has parent "%s" which is not defined here and not in the short list of common stock parents; %s' % (sid, p, STOCK_DATA_HINT))
    # actor links (custom unit actors: prefixed ids, or actors of prefixed units)
    def link(aid, where, v):
        if known(v) or v in actor_sounds: return
        if full or (prefix and v.startswith(prefix)):
            bad.append('actor %s %s missing CSound %s' % (aid, where, v))
        else:
            warn.append('actor %s %s links CSound %s which is not defined here and not in the short list of common stock sounds; %s' % (aid, where, v, STOCK_DATA_HINT))
    for a in actors:
        aid = a.get('id'); un = a.get('unitName') or ''
        if not (aid.startswith(prefix) or un.startswith(prefix)): continue
        for s in a.findall('SoundArray'):
            v = s.get('value')
            if not v: continue
            link(aid, 'SoundArray %s links' % s.get('index'), v)
        for s in a.findall('DeathArray'):
            v = s.get('SoundLink')
            if not v: continue
            link(aid, 'DeathArray %s SoundLink' % s.get('index'), v)
    # files, exact path case
    names = set(files)
    lower = {}
    for n in names: lower.setdefault(n.lower(), n)
    nfiles = 0
    for sid, el in sorted(sounds.items()):
        custom = sid.startswith(prefix)
        for aa in el.iter():
            f = aa.get('File') if isinstance(aa.tag, str) else None
            if not f or '^' in f: continue
            nfiles += 1
            k = f.replace('/', '\\')
            if k in names: continue
            if k.lower() in lower:
                msg = 'CSound %s file %s differs in case from the shipped file %s' % (sid, f, lower[k.lower()])
            else:
                msg = 'CSound %s file %s is not in the archive/folder' % (sid, f)
            if custom or sid in stock:
                # custom sound, or a stock override that ships its own files: a known stock override refers to stock files
                if sid not in stock or custom: bad.append(msg)
            elif full:
                bad.append(msg)          # not prefixed and not a stock id: a custom sound without the prefix
            else:
                warn.append(msg + ' (not prefixed; a stock override or a custom sound? %s)' % STOCK_DATA_HINT)
    more = lambda xs: '; '.join(xs[:8]) + (' (+%d more)' % (len(xs) - 8) if len(xs) > 8 else '')
    if bad: out.append(('FAIL', '%s sounds/voice: ' % tag + more(bad)))
    if warn: out.append(('WARN', '%s sounds/voice unverified: ' % tag + more(warn)))
    if not bad and not warn:
        out.append(('PASS', '%s %d CSound entries: every parent resolves%s, every custom unit actor sound link resolves, %d sound files present with exact case' % (tag, len(sounds), ' (stock ids from --stock-data)' if full else ' against the mod and the common stock parents', nfiles)))
    elif not bad:
        out.append(('PASS', '%s %d CSound entries: no broken sound parent, link or file found; unverified items are listed as WARN' % (tag, len(sounds))))
    return out

def run(path):
    files = load(path); out = []
    F = lambda m: out.append(('FAIL', m)); P = lambda m: out.append(('PASS', m)); W = lambda m: out.append(('WARN', m))
    man = json.loads(reader.forge_file(files, 'manifest.json') or b'{}'); prefix = man.get('prefix') or default_prefix(files)
    # ---- XML
    ents = {}; overrides = []; bad = []
    for n, b in files.items():
        if not (n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml')): continue
        txt = b.decode('utf-8', 'replace')
        try: root = ET.fromstring(b)
        except ET.ParseError as e: bad.append('%s: %s' % (n, e)); continue
        reasons = re.findall(r'<!-- override: ([^>]*?) -->\s*<(\w+) (?:default="1" )?id="([^"]+)"', txt)
        rs = {(c, i): r for r, c, i in reasons}
        for el in root:
            if not isinstance(el.tag, str): continue
            i = el.get('id'); ents[(fam(el.tag), i)] = el
            if not i.startswith(prefix): overrides.append((el.tag, i, rs.get((el.tag, i))))
    if bad: F('GameData XML not well-formed: ' + '; '.join(bad[:4]))
    else: P('%d data entries in well-formed XML' % len(ents))
    # ---- overrides
    ob = []
    for cls, i, r in overrides:
        f = fam(cls)
        if not r: ob.append('%s %s has no stated override reason' % (cls, i))
        if f in STOCK and i not in STOCK[f] and i not in STOCK_DEFAULTS.get(f, ()): ob.append('%s %s is not a stock id (a typo would create a new entry)' % (cls, i))
    if ob: F('stock overrides: ' + '; '.join(ob[:6]))
    else: P('%d stock overrides, all existing stock ids with a reason' % len(overrides))
    has = lambda f, i: (f, i) in ents or i in STOCK.get(f, set())
    # ---- units, actors, models
    ub = []; units = [i for (f, i) in ents if f == 'CUnit' and i.startswith(prefix)]
    for u in units:
        a = ents.get(('CActor', u))
        if a is None:
            # a morph form may share its base unit's actor, as stock QueenBurrowed uses the Queen actor; the shared actor
            # must create it (UnitBirth.<form>) and the form must name an existing string
            sh = [x for (f, i), x in ents.items() if f == 'CActor' and i.startswith(prefix) and re.search(r'Terms="UnitBirth\.%s"' % re.escape(u), ET.tostring(x).decode())]
            nm = ents[('CUnit', u)].find('Name')
            if not sh: ub.append('%s has no unit actor (own or shared with UnitBirth.%s)' % (u, u))
            elif nm is None: ub.append('%s shares an actor but has no Name field' % u)
            continue
        m = a.find('Model'); mid = m.get('value') if m is not None else None
        if mid and not has('CModel', mid): ub.append('%s actor model %s unresolved' % (u, mid))
        if mid and ('CModel', mid) in ents:
            p = ents[('CModel', mid)].find('Model')
            if p is not None and p.get('value').replace('/', '\\') not in files and p.get('value').replace('/', '\\').lower() not in stock_models():
                ub.append('%s model file %s neither inside the mod nor a multiplayer-stack asset (data/stock_mp_models.txt)' % (mid, p.get('value')))
        if not any(re.search(r'Terms="UnitBirth\.%s' % re.escape(u), ET.tostring(x).decode()) for x in a.findall('On')): ub.append('%s actor has no UnitBirth.%s event' % (u, u))
        el = ents[('CUnit', u)]
        for w in el.findall('WeaponArray'):
            if w.get('Link') and not has('CWeapon', w.get('Link')): ub.append('%s weapon %s unresolved' % (u, w.get('Link')))
        for b in el.findall('BehaviorArray'):
            if b.get('Link') and not has('CBehavior', b.get('Link')): ub.append('%s behaviour %s unresolved' % (u, b.get('Link')))
        for b in el.findall('AbilArray'):
            if b.get('Link') and not has('CAbil', b.get('Link')): ub.append('%s ability %s unresolved' % (u, b.get('Link')))
    if ub: F('units: ' + '; '.join(ub[:6]))
    else: P('%d custom units: own actor with UnitBirth event, model, weapons, behaviours and abilities resolve' % len(units))
    # ---- buttons, icons, strings, hotkeys
    gs = files.get('enUS.SC2Data\\LocalizedData\\GameStrings.txt', b'').decode('utf-8', 'replace')
    hk = files.get('enUS.SC2Data\\LocalizedData\\GameHotkeys.txt', b'').decode('utf-8', 'replace')
    S = dict(l.split('=', 1) for l in gs.splitlines() if '=' in l); HK = dict(l.split('=', 1) for l in hk.splitlines() if '=' in l)
    bb = []
    faces = set()
    for (f, i), el in ents.items():
        for x in el.iter():
            for k in ('DefaultButtonFace', 'Face'):
                if x.get(k): faces.add(x.get(k))
    for fc in sorted(faces):
        if not has('CButton', fc): bb.append('button face %s unresolved' % fc)
    for (f, i), el in ents.items():
        if f != 'CButton' or not i.startswith(prefix): continue
        ic = el.find('Icon')
        icv = (ic.get('value') or '').replace('/', '\\').lower() if ic is not None else ''
        imported_tex = {k.replace('/', '\\').lower() for k in files}
        if not icv or (icv not in ICONS and icv not in imported_tex): bb.append('%s icon %s is neither a stock icon nor imported' % (i, ic.get('value') if ic is not None else None))
        if 'Button/Name/' + i not in S or 'Button/Tooltip/' + i not in S: bb.append('%s lacks name or tooltip' % i)
        if 'Button/Hotkey/' + i not in HK: bb.append('%s lacks a hotkey' % i)
    for u in units:
        nm = ents[('CUnit', u)].find('Name'); key = nm.get('value') if nm is not None and nm.get('value') else 'Unit/Name/' + u
        if key not in S: bb.append('%s has no name string %s' % (u, key))
    if bb: F('buttons/strings: ' + '; '.join(bb[:6]))
    else: P('%d button faces resolve; custom buttons have stock icons, names, tooltips, hotkeys; units have names' % len(faces))
    # ---- tooltip references
    rb = []
    for k, v in S.items():
        for cls, i, fld in re.findall(r'<d ref="(\w+),(\w+),([^"]+)"', v):
            f = {'Unit': 'CUnit', 'Behavior': 'CBehavior', 'Weapon': 'CWeapon', 'Abil': 'CAbil', 'Effect': 'CEffect'}.get(cls)
            if not f or not has(f, i): rb.append('%s: %s,%s unresolved' % (k, cls, i)); continue
            root = fld.split('.')[0].split('[')[0]
            if (f, i) in ents and not ents[(f, i)].iter(root) and i.startswith(prefix): rb.append('%s: %s,%s has no field %s' % (k, cls, i, root))
    if rb: F('tooltip references: ' + '; '.join(rb[:6]))
    else: P('every <d ref> in the strings points at an existing entry')
    # ---- GEN-MOD-09 actor creation and attachment models
    STOCK_ACT = STOCK['CActor']; cb = []; nact = 0
    for (f, i), el in ents.items():
        if f != 'CActor' or not i.startswith(prefix): continue
        nact += 1
        m = el.find('Model')
        if m is not None and m.get('value') and not has('CModel', m.get('value')): cb.append('%s model %s unresolved' % (i, m.get('value')))
        for on in el.findall('On'):
            mm = re.match(r'Create (\w+)', on.get('Send') or '')
            if mm and mm.group(1) not in STOCK_ACT and ('CActor', mm.group(1)) not in ents: cb.append('%s creates unknown actor %s' % (i, mm.group(1)))
    if cb: F('actor references: ' + '; '.join(cb[:6]))
    else: P('%d mod actors: every model and every created actor resolves' % nact)
    # ---- GEN-MOD-10 state-change effects: onset, steady state, removal
    tb = []; nt = 0
    for (f, i), el in ents.items():
        if f != 'CActor' or not i.startswith(prefix): continue
        ev = [(on.get('Terms') or '', on.get('Send') or '') for on in el.findall('On')]
        for b in sorted({mm.group(1) for t, _ in ev for mm in [re.match(r'Behavior\.(\w+)\.On', t)] if mm}):
            ons = [x for t, x in ev if t.startswith('Behavior.%s.On' % b)]; offs = [x for t, x in ev if t.startswith('Behavior.%s.Off' % b)]
            looks = [x for x in ons if re.match(r'(SetTintColor|SetOpacity|SetScale|Create) ', x)]
            if not looks: continue
            nt += 1
            if not offs: tb.append('%s: Behavior.%s.On changes the look but no Off event removes it' % (i, b)); continue
            blend = lambda xs: [float(mm.group(1)) for x in xs for mm in [re.match(r'Set(?:TintColor|Opacity|Scale) (?:\{[^}]*\}|\S+) ([0-9.]+)$', x)] if mm]
            if not any(0.5 <= v <= 1.0 for v in blend(ons)) and not any(x.startswith('Create ') for x in ons):
                tb.append('%s: Behavior.%s onset has no 0.5-1 s blend or one-shot onset effect' % (i, b))
            if not any(0.5 <= v <= 1.0 for v in blend(offs)): tb.append('%s: Behavior.%s removal has no 0.5-1 s blend back' % (i, b))
            # playtest feedback: a steady tint must be visibly different from the colour it returns to (>= 30 % in one channel or an
            # HDR intensity >= 1.5), and a behaviour switched by validators must also show its steady look on a unit that
            # is created while the validator already passes (the On event can come before the actor exists)
            def tint(x):
                mm = re.match(r'SetTintColor (?:\{(\d+),(\d+),(\d+) ([0-9.]+)\}|(\d+),(\d+),(\d+))', x)
                if not mm: return None
                g = mm.groups()
                return ((int(g[0]), int(g[1]), int(g[2])), float(g[3])) if g[0] else ((int(g[4]), int(g[5]), int(g[6])), 1.0)
            on_t = [tint(x) for x in ons if tint(x)]; off_t = [tint(x) for x in offs if tint(x)]
            if on_t and off_t:
                (c1, k1), (c0, k0) = on_t[0], off_t[0]
                if k1 < 1.5 and max(abs(p - q) for p, q in zip(c1, c0)) < 0.3 * 255:
                    tb.append('%s: Behavior.%s steady tint %s is too close to %s to be seen (need 30 %% in one channel or HDR >= 1.5)' % (i, b, c1, c0))
            bel = ents.get(('CBehavior', b))
            vals = [v.get('value') for v in bel.findall('DisableValidatorArray')] if bel is not None else []
            if on_t and vals and not any(re.match(r'ActorCreation; ValidateUnit (%s)$' % '|'.join(map(re.escape, vals)), t) and tint(x) for t, x in ev):
                tb.append('%s: Behavior.%s is switched by %s but no ActorCreation; ValidateUnit event sets its steady look for units created in that state' % (i, b, '/'.join(vals)))
            for x in ons:
                mm = re.match(r'Create (\w+)', x)
                if mm and ('CActor', mm.group(1)) in ents:
                    body = ET.tostring(ents[('CActor', mm.group(1))]).decode()
                    if 'Destroy' not in body: tb.append('%s: onset attachment %s is never destroyed' % (i, mm.group(1)))
    if tb: F('state-change effects: ' + '; '.join(tb[:6]))
    else: P('%d behaviour-driven look changes, each with blended onset, steady state and 0.5-1 s removal' % nt)
    # ---- GEN-MOD-11 per-player team rules
    gb = [i for (c, i, _) in overrides if fam(c) == 'CAbil' and i in ('DroneHarvest', 'SCVHarvest', 'ProbeHarvest', 'MULEGather')]
    if gb: F('stock harvest abilities overridden for every player (%s): use a per-player upgrade' % ', '.join(gb))
    else: P('no global harvest override (team harvest rules are per-player)')
    # ---- larva slots
    lt = ents.get(('CAbil', 'LarvaTrain'))
    if lt is not None:
        idx = [int(x.get('index')[5:]) for x in lt.findall('InfoArray') if (x.get('index') or '').startswith('Train')]
        clash = sorted(set(idx) & STOCK_LARVA_SLOTS)
        if clash: F('LarvaTrain slots %s overwrite stock larva units' % clash)
        else: P('LarvaTrain adds slots %s, none used by stock' % sorted(idx))
    # ---- GEN-MOD-13..24: mod-specific static rules from the mod's own plugin (mods/<mod>/mod_checks.py)
    lib = next((b.decode('utf-8', 'replace') for n, b in files.items() if n.startswith('Base.SC2Data\\TriggerLibs\\') and n.endswith('.galaxy')), '')
    for pl in mod_plugins():
        if pl.applies(prefix, lib): out += pl.mod_rules(ents, lib, prefix, has, files)
    # ---- Galaxy library (GEN-MOD-26: full Blizzard TriggerLibs stack + strict SC2 compiler checks)
    libs = {n: b.decode('utf-8', 'replace') for n, b in files.items() if n.startswith('Base.SC2Data\\TriggerLibs\\') and n.endswith('.galaxy')}
    plax = os.environ.get('VSF_PLAXTONY') or os.path.join(ROOT, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    tl, tl_cleanup = _merged_triggerlibs()
    try:
        for n, src in libs.items():
            spec = [s for s in ('gv_', 'gt_', 'vsf_') if re.search(r'\b%s\w+' % s, src)] + (['literal Point('] if re.search(r'\bPoint\s*\(\s*[-0-9.]', src) else []) \
                 + (['RegionFromId'] if 'RegionFromId' in src else [])
            if spec: F('%s is not generic: uses %s' % (n, ', '.join(spec)))
            else: P('%s is generic (no map globals, literal points or region ids)' % n)
            gerrs = _strict_galaxy_check(n, src, plax, tl)
            if gerrs: F('GEN-MOD-26 %s Galaxy errors: %s' % (n, '; '.join(gerrs[:5])))
            else: P('GEN-MOD-26 %s has 0 errors against full Blizzard TriggerLibs stack (plaxtony + strict redeclaration/symbol checks)' % n)
    finally:
        tl_cleanup()
    # ---- stack
    di = files.get('DocumentInfo', b'').decode('utf-8', 'replace'); deps = re.findall(r'<Value>([^<]+)</Value>', di)
    deps = [d for d in deps if d.startswith('bnet:') or d.startswith('file:')]
    if sorted(deps) != sorted(components.DEPENDENCIES): F('mod dependencies are not exactly the multiplayer stack: %s' % deps)
    else: P('mod depends on the multiplayer stack only (Liberty, Swarm, Void, Void Multi)')
    out += sound_checks(files, prefix)
    # ---- GEN-SOUND-01 custom weapon attack sounds (launch/swing plus impact)
    sys.path.insert(0, HERE); import checks_attack_sound as CAS
    out += CAS.check_files(files, CAS.notes_near(path, files))
    import checks_unit_content as CUC
    out += CUC.mod_findings(files, path)
    import checks_display_morph as CDM
    out += CDM.mod_findings(files, path)
    import checks_morph_unlocks as CMU
    out += CMU.mod_findings(files, path)
    import checks_upgrade_icons as CUI
    out += CUI.check_files(files, CUI.notes_near(path, files))
    import checks_missiles as CMS
    out += CMS.check_files(files)
    import checks_ability_requirements as CAR
    out += CAR.mod_findings(files, path)
    import checks_ability_commands as CAC
    out += CAC.check_files(files)
    import checks_unit_models as CUM
    out += CUM.check_files(files, CUM.notes_for(path, files))
    import checks_range_indicators as CRI
    out += CRI.check_files(files, CRI.notes_for(path, files))
    import checks_custom_assets as CCA
    out += CCA.check_files(files, CCA.notes_near(path, files))
    import checks_attachment_return as CATR
    out += CATR.mod_findings(files, path)
    import checks_command_cards as CCC
    out += CCC.check_files(files, CCC.notes_for(path, files))
    import checks_ai_liveness as CAL
    out += CAL.mod_findings(files, path)
    import checks_ai_timed_life as CTL
    out += CTL.mod_findings(files, path)
    import checks_ai_research as CARZ
    out += CARZ.mod_findings(files, path)
    import checks_producible as CPROD
    out += CPROD.check_files(CPROD.with_notes(path, files))
    import checks_asset_reuse as CARU
    out += CARU.shield_findings(files)
    out += CARU.tav_findings(files)
    import checks_visual_gates as CVG
    out += CVG.mod_creep_findings(files)
    return out


def _merged_triggerlibs():
    """Return (dir_path, cleanup_fn) with the full SC2 multiplayer TriggerLibs stack (core+liberty+swarm+void+voidmulti)
    when the extracted reference mods are available, else VSF_TRIGGERLIBS / external/TriggerLibs."""
    import shutil
    ref_root = '/workspace/starcraft2/ref/sdt/mods'
    mods = ['core.sc2mod', 'liberty.sc2mod', 'swarm.sc2mod', 'void.sc2mod', 'voidmulti.sc2mod']
    srcs = [os.path.join(ref_root, m, 'base.sc2data', 'TriggerLibs') for m in mods]
    srcs = [s for s in srcs if os.path.isdir(s)]
    if srcs and 'VSF_TRIGGERLIBS' not in os.environ:
        td = tempfile.mkdtemp(prefix='vsf_tl_')
        for s in srcs:
            shutil.copytree(s, td, dirs_exist_ok=True)
        return td, lambda: shutil.rmtree(td, ignore_errors=True)
    tl = os.environ.get('VSF_TRIGGERLIBS') or os.path.join(ROOT, 'external', 'TriggerLibs')
    return tl, (lambda: None)

def _strict_galaxy_check(label, src, plax, tl):
    """GEN-MOD-26: plaxtony check + strict SC2 Galaxy compiler checks (no redeclaration of included Blizzard functions,
    no duplicate definitions / proto-after-def, no missing TriggerCreate targets, no late local declarations)."""
    errs = []
    if not os.path.isdir(plax):
        return ['Galaxy checker not installed']
    with tempfile.NamedTemporaryFile('w', suffix='.galaxy', delete=False, encoding='utf-8') as t:
        t.write(src); tname = t.name
    try:
        r = subprocess.run(['node', os.path.join(HERE, 'galaxy', 'gcheck.js'), plax, tl, tname], capture_output=True, text=True, timeout=300)
    finally:
        if os.path.exists(tname): os.unlink(tname)
    perrs = [l for l in r.stdout.splitlines() if ' ERROR ' in l]
    if r.returncode or perrs:
        errs.append('plaxtony: ' + ('; '.join(perrs[:5]) or r.stderr[-300:]))
    def collect_inc(text, seen=None):
        if seen is None: seen = set()
        out = []
        for m in re.finditer(r'^\s*include\s+"TriggerLibs/([^"]+)"', text, re.M):
            rel = m.group(1).replace('.galaxy', '') + '.galaxy'
            p = os.path.join(tl, rel)
            if p in seen or not os.path.isfile(p): continue
            seen.add(p)
            txt = open(p, encoding='utf-8', errors='replace').read()
            out.extend(collect_inc(txt, seen))
            out.append((rel, txt))
        return out
    fn_re = re.compile(r'^\s*(?:static\s+)?(?:native\s+)?([a-zA-Z_]\w*)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*(\{|;)', re.M)
    kw = {'if', 'while', 'for', 'return', 'else'}
    lib_defs = {}
    nat_p = os.path.join(tl, 'natives.galaxy')
    inc_files = ([('natives.galaxy', open(nat_p, encoding='utf-8', errors='replace').read())] if os.path.isfile(nat_p) else []) + collect_inc(src)
    for fname, txt in inc_files:
        for m in fn_re.finditer(txt):
            ret, name, _, kind = m.groups()
            if ret in kw: continue
            if kind == '{' or 'native ' in m.group(0):
                lib_defs[name] = fname
    ms_defs = {}
    for lineno, line in enumerate(src.splitlines(), 1):
        m = fn_re.match(line)
        if not m: continue
        ret, name, _, kind = m.groups()
        if ret in kw: continue
        if name in lib_defs:
            errs.append('line %d redeclares Blizzard function %s (already defined in %s)' % (lineno, name, lib_defs[name]))
        if kind == ';':
            if name in ms_defs:
                errs.append('line %d prototype after definition for %s (defined line %d)' % (lineno, name, ms_defs[name]))
        elif kind == '{':
            if name in ms_defs:
                errs.append('line %d duplicate definition of %s (first line %d)' % (lineno, name, ms_defs[name]))
            ms_defs[name] = lineno
    for m in re.finditer(r'TriggerCreate\s*\(\s*"([^"]+)"\s*\)', src):
        fn = m.group(1)
        if fn not in ms_defs and fn not in lib_defs:
            errs.append('TriggerCreate("%s") references undefined function' % fn)
    types = r'(?:int|fixed|bool|string|text|unit|unitgroup|point|region|player|playergroup|trigger|timer|revealer|bank|order|abilcmd|actor|actorscope|wave|sound|soundlink|unitfilter|unitref|doodad|camerainfo|color|marker|preset|structref|arrayref|funcref)'
    decl_re = re.compile(r'^\s*(?:const\s+)?' + types + r'(?:\s*\[[^\]]*\])*\s+[a-zA-Z_]\w*')
    in_fn = False; brace = 0; seen_stmt = False
    for lineno, line in enumerate(src.splitlines(), 1):
        s = re.sub(r'//.*', '', line).strip()
        if not s: continue
        if not in_fn:
            if '{' in s and not s.endswith(';'):
                in_fn = True; brace = s.count('{') - s.count('}'); seen_stmt = False
                if brace == 0: in_fn = False
            continue
        if brace == 1 and not s.startswith('}'):
            if decl_re.match(s):
                if seen_stmt: errs.append('line %d local var declared after statement: %s' % (lineno, s[:60]))
            else: seen_stmt = True
        brace += s.count('{') - s.count('}')
        if brace <= 0: in_fn = False
    return errs

def run_map(mod_path, map_path):
    """GEN-MOD-12: the test map loads this local mod on the multiplayer stack and keeps its tagged naval regions on liquid."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import measure_liquid as ML
    out = []; F = lambda m: out.append(('FAIL', m)); P = lambda m: out.append(('PASS', m))
    m = reader.read_map(map_path); mod = os.path.basename(mod_path); mf = load(mod_path)
    deps = [d for d in re.findall(r'<Value>([^<]+)</Value>', m.text('DocumentInfo') or '') if d.startswith('bnet:') or d.startswith('file:')]
    stack = sorted(components.DEPENDENCIES); TL = 'Base.SC2Data\\TriggerLibs\\'
    libs = {n[len(TL):-len('.galaxy')]: b.decode('utf-8', 'replace') for n, b in mf.items() if n.startswith(TL) and n.endswith('.galaxy')}
    sc = m.text('MapScript.galaxy') or ''; mfiles = {k.replace('/', '\\'): v for k, v in m.files.items()}
    # GEN-MOD-23 (v3, playtest feedback: the v2 map with a file:Mods dependency did not start for Sasbe): a delivered test map depends on
    # the stock multiplayer stack ONLY; DocumentHeader and DocumentInfo must agree
    hdeps = re.findall(rb'(bnet:[^\x00]+?|file:[^\x00]+?)\x00', m.files.get('DocumentHeader') or b'')
    hdeps = [d.decode('utf-8', 'replace') for d in hdeps]
    extra = sorted(set(d for d in deps + hdeps if d not in stack))
    if extra or not deps: F('GEN-MOD-23 test map dependencies outside the stock multiplayer stack: %s' % (extra or 'none listed in DocumentInfo'))
    else: P('GEN-MOD-23 test map depends on the stock multiplayer stack only (Liberty, Swarm, Void, Void Multi), DocumentInfo and DocumentHeader')
    if sorted(deps) == stack:
        # embedded: every mod entry, asset, string and library function must be in the map itself
        miss = []
        ents = lambda files: {(el.tag, el.get('id')) for n, b in files.items() if n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml')
                              for el in ET.fromstring(b) if isinstance(el.tag, str)}
        me = ents(mf); have = ents(mfiles)
        miss += ['%s %s' % e for e in sorted(me - have)][:4]
        miss += [n for n, b in mf.items() if n.startswith('Assets\\') and mfiles.get(n) != b][:4]
        S = lambda b: {l.split('=', 1)[0] for l in b.decode('utf-8', 'replace').lstrip('\ufeff').splitlines() if '=' in l}
        for f in ('GameStrings.txt', 'GameHotkeys.txt'):
            k = 'enUS.SC2Data\\LocalizedData\\' + f
            if k in mf: miss += ['%s %s' % (f, x) for x in sorted(S(mf[k]) - S(mfiles.get(k, b'')))][:4]
        for name, src in libs.items():
            if 'include "TriggerLibs/%s"' % name in sc: miss.append('MapScript still includes TriggerLibs/%s (not in the stack)' % name)
            fn = set(re.findall(r'^\w[\w<>, ]*\s+(\w+)\s*\([^;{]*\)\s*\{', src, re.M)); got = set(re.findall(r'^\w[\w<>, ]*\s+(\w+)\s*\([^;{]*\)\s*\{', sc, re.M))
            miss += ['library function %s' % x for x in sorted(fn - got)][:4]
        if miss: F('test map has no mod dependency but does not embed all of %s: %s' % (mod, '; '.join(miss[:8])))
        else: P('test map is self-contained: multiplayer stack only, embeds all %d GameData entries, assets, strings and the %s library of %s' % (len(me), '/'.join(libs), mod))
    elif sorted(deps) == sorted(stack + ['file:Mods/%s' % mod]):
        sys.path.insert(0, HERE); import checks_units as CUN
        hit, how = CUN.local_mod_delivery(map_path, mod)
        if not hit: F('test map depends on file:Mods/%s, which a player does not have: %s' % (mod, how))
        else: P('test map depends on the stack plus file:Mods/%s, delivered beside it (%s) with install steps' % (mod, how))
        miss = [l for l in libs if 'include "TriggerLibs/%s"' % l not in sc]
        if not libs or miss: F('test map MapScript does not include the mod library %s' % (miss or 'none in the mod'))
    else: F('test map dependencies %s are neither the multiplayer stack (embedded mod) nor the stack plus file:Mods/%s' % (deps, mod))
    sys.path.insert(0, HERE); import checks_selfcontained as CSP
    out.extend(CSP.check_files(mfiles, os.path.basename(map_path)))
    # GEN-MOD-12b (playtest feedback, delivered mode playtest feedback): every imported model of the mod is shipped where the map reads it and is
    # used. Embedded mode (stack-only map): the model is IN THE MAP, a map CModel names it, a map actor uses that CModel
    # and every custom texture it names is in the map. Delivered mode (map depends on file:Mods/<mod>, mod shipped beside
    # it): the same three rules are checked inside the MOD (the engine loads the mod's assets and data); the model must
    # then NOT be duplicated into the map (two copies of one asset path would leave the result to load order).
    delivered = 'file:Mods/%s' % mod in deps
    src = mf if delivered else mfiles; where = 'mod' if delivered else 'map'
    ib = []; nm = 0
    prefix = json.loads(reader.forge_file(mf, 'manifest.json') or b'{}').get('prefix') or default_prefix(mf)
    mels = [el for n, b in src.items() if n.startswith('Base.SC2Data\\GameData\\') and n.endswith('.xml') for el in ET.fromstring(b) if isinstance(el.tag, str)]
    mdata = '\n'.join(ET.tostring(el).decode() for el in mels if el.tag.startswith('CActor'))
    norm = lambda v: (v or '').replace('/', '\\').lower()
    for n, b in sorted(mf.items()):
        if not (n.startswith('Assets\\') and n.lower().endswith('.m3')): continue
        nm += 1
        if delivered and n in mfiles: ib.append('%s is duplicated into the map although the map loads the mod' % n); continue
        if not delivered and mfiles.get(n) != b: ib.append('%s is not embedded (or differs) in the map' % n); continue
        mids = [el.get('id') for el in mels if el.tag == 'CModel' and any(norm(x.get('value')) == norm(n) for x in el.findall('Model'))]
        if not mids: ib.append('no %s CModel uses %s' % (where, n)); continue
        used = {x.get('value') for el in mels if el.tag.startswith('CActor') for x in el.iter()
                if x.tag in ('Model', 'PortraitModel', 'PlacementModel', 'PlaceholderModel')}
        if not any(mid in used for mid in mids): ib.append('no %s actor uses the model %s (%s)' % (where, mids[0], n))
        for tex in set(re.findall(rb'Assets[\\/]Textures[\\/][\w\-.]+?\.dds', b)):
            t = tex.decode().replace('/', '\\')
            if t not in src and ('Custom' in t or prefix.rstrip('_') in t): ib.append('%s names texture %s, which is not in the %s' % (n, t, where))
    if ib: F('GEN-MOD-12b imported models: ' + '; '.join(ib[:4]))
    elif nm: P('GEN-MOD-12b %d imported models are %s, used by a CModel an actor shows, with their custom textures' % (nm, 'shipped in the delivered mod (not duplicated into the map)' if delivered else 'embedded in the map'))
    if sorted(deps) == stack:
        mlib = next((b.decode('utf-8', 'replace') for n, b in mf.items() if n.startswith('Base.SC2Data\\TriggerLibs\\') and n.endswith('.galaxy')), '')
        for pl in mod_plugins():
            if pl.applies(prefix, mlib) and hasattr(pl, 'map_rules'): out += pl.map_rules(mfiles, mf)
    if 'vsf_MissionInit()' not in sc: F('test map never calls vsf_MissionInit (no start menu)')
    else: P('test map starts the test menu (vsf_MissionInit)')
    plax = os.environ.get('VSF_PLAXTONY') or os.path.join(ROOT, 'external', 'plaxtony', 'node_modules', 'plaxtony')
    tl, tl_cleanup = _merged_triggerlibs()
    try:
        mgerrs = _strict_galaxy_check('MapScript.galaxy', sc, plax, tl)
        if mgerrs: F('GEN-MOD-26 MapScript.galaxy errors: %s' % '; '.join(mgerrs[:5]))
        else: P('GEN-MOD-26 MapScript.galaxy has 0 errors against full Blizzard TriggerLibs stack (plaxtony + strict redeclaration/symbol checks)')
    finally:
        tl_cleanup()
    # GEN-MOD-25 (v5, playtest feedback): mod test maps give full vision from start without cheats, have NO -spoiler command
    # (that belongs only to mission test maps), and write a Bank log with the path displayed on screen; normal maps keep normal fog and no test aids.
    mman = json.loads((reader.forge_file(m.files, 'manifest.json') or b'{}').decode('utf-8', 'replace'))
    is_normal = (mman.get('map_mode') == 'normal')
    vb = []
    if is_normal:
        if 'tm_testMode = false;' not in sc: vb.append('normal map does not disable test mode (tm_testMode = false missing)')
        if vb: F('GEN-MOD-25 normal map mode: ' + '; '.join(vb))
        else: P('GEN-MOD-25 normal map: normal fog of war, no test aids (tm_testMode = false)')
    else:
        if 'VisRevealerCreate(' not in sc or 'VisEnable(c_visTypeFog, false)' not in sc: vb.append('test map lacks full-map vision reveal from start (VisRevealerCreate + VisEnable fog off)')
        if '-spoiler' in sc: vb.append('mod test map contains a -spoiler chat command (only mission test maps may have one)')
        if 'BankLoad(' not in sc or 'BankSave(' not in sc or '.SC2Bank' not in sc: vb.append('test map lacks Bank file logging or on-screen Bank path')
        if vb: F('GEN-MOD-25 test map vision/bank: ' + '; '.join(vb))
        else: P('GEN-MOD-25 test map: full vision from start without cheats, no -spoiler command, Bank file logging with path on screen')
    man0 = json.loads(reader.forge_file(mf, 'manifest.json') or b'{}')
    out += sound_checks(mfiles, man0.get('prefix') or default_prefix(mf), 'test map')
    r = ML.measure(map_path); lm, om = r['liquid_mask'], r['open_mask']
    regs = re.findall(r'<name value="(Naval Reserve[^"]*)"/>\s*<shape type="rect">\s*<quad value="([-0-9.,]+)"', m.text('Regions') or '')
    if r['liquid_share'] <= 0: F('test map has no liquid (t3Water)')
    elif not regs: F('test map has liquid (%.1f %%) but no Naval Reserve region' % (100 * r['liquid_share']))
    else:
        bad = []; nt = {'Deep': 0, 'Shallow': 0}
        for n, q in regs:
            x0, y0, x1, y1 = [int(round(float(v))) for v in q.split(',')]
            a = lm[y0:y1, x0:x1]; sh = a.mean() if a.size else 0
            if sh < 0.5: bad.append('%s only %.0f %% liquid' % (n, 100 * sh)); continue
            want = 'Deep' if om[y0:y1, x0:x1].sum() * 2 >= a.sum() else 'Shallow'
            tag = n.split()[-1]
            if tag not in nt: bad.append('%s has no Deep/Shallow tag (it is %s)' % (n, want))
            elif tag != want: bad.append('%s is tagged %s but is %s' % (n, tag, want))
            else: nt[tag] += 1
        cov = np.zeros_like(lm)
        for n, q in regs:
            x0, y0, x1, y1 = [int(round(float(v))) for v in q.split(',')]; cov[y0:y1, x0:x1] = True
        share = float((cov & lm).sum()) / max(int(lm.sum()), 1)
        if share < 0.75: bad.append('the regions cover only %.0f %% of the liquid (need >= 75 %%: mark deep AND shallow water)' % (100 * share))
        if bad: F('Naval Reserve regions: ' + '; '.join(bad[:5]))
        else: P('%d Naval Reserve regions (%d Deep, %d Shallow), each >= 50 %% liquid and tagged right, covering %.0f %% of the liquid (map liquid %.1f %%: deep %.1f %%, shallow %.1f %%; largest body %d cells)'
                % (len(regs), nt['Deep'], nt['Shallow'], 100 * share, 100 * r['liquid_share'], 100 * r['open_liquid_share'], 100 * r['shallow_liquid_share'], r['largest_liquid_body']))
    return out

_STOCK_MODELS = None
def stock_models():
    """lowercase .m3 paths under Assets\\Units|Buildings|Portraits that ship in the multiplayer stack (names from the game's
    CASC listing, tools/lib/sc2forge/data/stock_mp_models.txt): a CModel may reference them without importing the file."""
    global _STOCK_MODELS
    if _STOCK_MODELS is None:
        p = os.path.join(ROOT, 'tools', 'lib', 'sc2forge', 'data', 'stock_mp_models.txt')
        _STOCK_MODELS = {l.strip() for l in open(p) if l.strip() and not l.startswith('#')}
    return _STOCK_MODELS

def main():
    args = sys.argv[1:]
    if '--stock-data' in args:
        i = args.index('--stock-data')
        if i + 1 >= len(args): print('FAIL --stock-data needs a path to a local SoundData.xml or extracted game data folder'); sys.exit(2)
        set_stock_data(args[i + 1]); del args[i:i + 2]
        try: stock_sounds()
        except StockDataError as e: print('FAIL %s' % e); sys.exit(2)
    path = args[0]; rows = run(path)
    if '--map' in args: rows += run_map(path, args[args.index('--map') + 1])
    if '--unittest' in args:
        i = args.index('--unittest')
        if i + 1 >= len(args): print('FAIL --unittest needs a unit test map or test script'); sys.exit(2)
        allow = None
        if '--unittest-allowlist' in args:
            j = args.index('--unittest-allowlist')
            if j + 1 >= len(args): print('FAIL --unittest-allowlist needs a JSON file'); sys.exit(2)
            allow = args[j + 1]
        sys.path.insert(0, HERE); import check_unittest_coverage as UTC
        rows += UTC.rows_for(path, args[i + 1], allowlist=allow)
        import checks_unittest_display as UTD
        rows += UTD.rows_for(args[i + 1], mod=path)
        import checks_producible as CPROD
        rows += CPROD.unittest_rows_for(args[i + 1], mod=path)
        import checks_unittest_parallel as UTP
        rows += UTP.rows_for(args[i + 1], mod=path)
    elif '--unittest-allowlist' in args:
        print('FAIL --unittest-allowlist requires --unittest'); sys.exit(2)
    for st, m in rows: print('%-4s %s' % (st, m))
    nf = sum(s == 'FAIL' for s, _ in rows); nw = sum(s == 'WARN' for s, _ in rows)
    print('\n%d FAIL, %d WARN, %d PASS. Static passes do not prove the mod works in the editor or in game.' % (nf, nw, len(rows) - nf - nw))
    sys.exit(1 if nf else 0)

if __name__ == '__main__': main()
