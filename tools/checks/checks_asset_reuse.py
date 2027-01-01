"""Fresh-or-justified asset reuse, Protoss shield-attach and target-attach-volume checks (MIS-SD-05, MIS-CUSTOM-07/08/09).

New loading art and new custom models are the default for every mission. Reuse is
allowed when it fits the story, but only as a declared decision: an identical or
near-identical loading image, or a custom model sharing a file hash, imported path
or composed base with a distinct object in this or the previous mission, FAILs
unless the brief declares the reuse with a story-fit justification. Similarity
beyond those measurable signals (composition, colours, silhouette) is judged in
the brief provenance lines and the self-review. A shielded custom Protoss unit or
structure with an imported .m3 model must carry a shield attachment point
(Ref_Shield on a Vol_Shield bone with an ATVL attachment volume, the stock
dynamic shield attach) in that model, else the shield effect has nowhere to
attach; a point name alone does not count. Every custom imported model also
needs target attach volumes (TAV) on its Ref_Center/Ref_Target bones, else
stock attack impact monitors spam 'could not find target attach volume (TAV)
on attach id [Ref_Center]' in game. Static only; in-game appearance still
needs a game test."""
import hashlib, io, json, os, re, struct
import xml.etree.ElementTree as ET
from checks import check, P, F, ROOT

# Stock Protoss units/structures carry shields; a custom clone inherits them
# unless its own data sets ShieldsMax to 0.
PROTOSS_PARENTS = {
    'Probe', 'Zealot', 'Stalker', 'Sentry', 'Adept', 'HighTemplar', 'DarkTemplar',
    'Immortal', 'Colossus', 'Disruptor', 'Archon', 'Observer', 'WarpPrism',
    'Phoenix', 'VoidRay', 'Oracle', 'Carrier', 'Tempest', 'Mothership',
    'MothershipCore', 'Interceptor', 'Nexus', 'Pylon', 'Assimilator', 'Gateway',
    'WarpGate', 'CyberneticsCore', 'Forge', 'PhotonCannon', 'ShieldBattery',
    'Stargate', 'RoboticsFacility', 'RoboticsBay', 'TwilightCouncil',
    'TemplarArchive', 'DarkShrine', 'FleetBeacon', 'KhaydarinMonolith',
}
def _m3_shield_volume(data):
    """(ok, reason): parse an MD34 .m3 structurally for the stock dynamic
    shield attach - a Ref_Shield attachment point (ATT_) on a Vol_Shield bone
    (BONE) carrying a positive-size attachment volume (ATVL). A point name
    alone (Ref_Shield or a literal e_attachShield string) is NOT enough: in
    game CActorShield still reports no dynamic shield attach, because stock
    Protoss models (Immortal/Pylon/Gateway) carry the ATVL sphere on
    Vol_Shield. String search must never pass this."""
    try:
        if len(data) < 12 or data[:4] != b'43DM':
            return False, 'not an MD34 .m3 model'
        off, count = struct.unpack_from('<II', data, 4)
        if off + 16 * count > len(data):
            return False, 'truncated .m3 index'
        idx = []
        for i in range(count):
            tag, o, n, v = struct.unpack_from('<4sIII', data, off + 16 * i)
            idx.append((tag[::-1], o, n, v))
        def entries(tag, sizes):
            out = []
            for t, o, n, v in idx:
                if t != tag or not n:
                    continue
                if v not in sizes:
                    raise ValueError('unsupported %s version %d' % (tag.decode(), v))
                size = sizes[v]
                if o + size * n > len(data):
                    raise ValueError('truncated %s section' % tag.decode())
                out += [data[o + j * size:o + (j + 1) * size] for j in range(n)]
            return out
        def chars(ref):
            n, i = struct.unpack_from('<II', ref, 0)
            if not n or i >= len(idx):
                return ''
            o = idx[i][1]
            return data[o:o + n].split(b'\x00')[0].decode('utf-8', 'replace')
        bones = [chars(b[4:16]) for b in entries(b'BONE', {1: 160})]
        shield_bones = set()
        for a in entries(b'ATT_', {1: 20}):
            if chars(a[4:16]).lower() == 'ref_shield':
                bone = struct.unpack_from('<I', a, 16)[0]
                if bone < len(bones) and bones[bone].lower() == 'vol_shield':
                    shield_bones.add(bone)
        if not shield_bones:
            return False, 'no Ref_Shield attachment point on a Vol_Shield bone'
        for vol in entries(b'ATVL', {0: 116}):
            bone0, bone1, shape, bone2 = struct.unpack_from('<IIII', vol, 0)
            size0, size1, size2 = struct.unpack_from('<fff', vol, 104)
            if bone0 in shield_bones and bone1 == bone0 and bone2 == bone0 and size0 > 0:
                return True, 'Ref_Shield@Vol_Shield with ATVL shape %d size %.2f' % (shape, size0)
        return False, 'Ref_Shield@Vol_Shield carries no attachment volume (ATVL); a point name alone is not a dynamic shield attach'
    except Exception as e:
        return False, 'cannot parse .m3 shield attach: %s' % e
def _m3_attach_points(data):
    """(points, error): parse MD34 BONE/ATT_/ATVL structurally.
    points maps lower-case attachment point name -> (bone name, max ATVL
    size0 on that bone or 0). String presence never counts."""
    try:
        if len(data) < 12 or data[:4] != b'43DM':
            return None, 'not an MD34 .m3 model'
        off, count = struct.unpack_from('<II', data, 4)
        if off + 16 * count > len(data):
            return None, 'truncated .m3 index'
        idx = []
        for i in range(count):
            tag, o, n, v = struct.unpack_from('<4sIII', data, off + 16 * i)
            idx.append((tag[::-1], o, n, v))
        def entries(tag, sizes):
            out = []
            for t, o, n, v in idx:
                if t != tag or not n:
                    continue
                if v not in sizes:
                    raise ValueError('unsupported %s version %d' % (tag.decode(), v))
                size = sizes[v]
                if o + size * n > len(data):
                    raise ValueError('truncated %s section' % tag.decode())
                out += [data[o + j * size:o + (j + 1) * size] for j in range(n)]
            return out
        def chars(ref):
            n, i = struct.unpack_from('<II', ref, 0)
            if not n or i >= len(idx):
                return ''
            o = idx[i][1]
            return data[o:o + n].split(b'\x00')[0].decode('utf-8', 'replace')
        bones = [chars(b[4:16]) for b in entries(b'BONE', {1: 160})]
        vol_size = {}
        for vol in entries(b'ATVL', {0: 116}):
            bone0 = struct.unpack_from('<I', vol, 0)[0]
            size0 = struct.unpack_from('<f', vol, 104)[0]
            vol_size[bone0] = max(vol_size.get(bone0, 0.0), size0)
        points = {}
        for a in entries(b'ATT_', {1: 20}):
            bone = struct.unpack_from('<I', a, 16)[0]
            points[chars(a[4:16]).lower()] = (
                bones[bone] if bone < len(bones) else str(bone), vol_size.get(bone, 0.0))
        return points, None
    except Exception as e:
        return None, 'cannot parse .m3 attachment points: %s' % e


JUST_MIN = 40


def _norm(p):
    return (p or '').replace('\\', '/').strip().lower()


def _brief_lines(text, key):
    return [m.group(1).strip() for m in re.finditer(r'^%s:\s*(.*)$' % key, text or '', re.M)]


def _brief_text(c):
    try:
        return c.text('Design_Brief.md') or ''
    except Exception:
        return ''


def _justified(lines, *needles):
    """A reuse declaration naming every needle with a story-fit reason of JUST_MIN+ chars."""
    for line in lines:
        low = line.lower()
        if all(n.lower() in low for n in needles):
            reason = line.split('::')[-1].strip()
            if len(reason) >= JUST_MIN or len(line) >= JUST_MIN + sum(len(n) for n in needles):
                return line
    return None


def _resolve(c, path):
    if not path:
        return None
    for cand in (path, os.path.join(ROOT, path), os.path.join(getattr(c, 'dir', ''), path)):
        if cand and os.path.exists(cand):
            return cand
    return None


def _previous(c, brief_text):
    """(previous brief text, previous map files or None) from the declared previous chapter."""
    brief = c.brief() or {}
    prev_brief_text, prev_files = '', None
    pb = brief.get('PREVIOUS_MISSION_BRIEF', '')
    if pb and not pb.lower().startswith('none'):
        pp = _resolve(c, pb)
        if pp and os.path.isfile(pp):
            prev_brief_text = open(pp, encoding='utf-8', errors='replace').read()
    pm = brief.get('PREVIOUS_MISSION_MAP', '')
    mp = _resolve(c, pm) if pm else None
    if mp is None and pb and not pb.lower().startswith('none'):
        pp = _resolve(c, pb)
        if pp:
            folder = os.path.dirname(pp)
            maps = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                    if f.lower().endswith('.sc2map')
                    and not re.search(r'testrun|unittest|test_run|unit_test', f, re.I)]
            if len(maps) == 1:
                mp = maps[0]
    if mp and os.path.exists(mp):
        try:
            from sc2forge import reader
            prev_files = reader.read_map(mp).files
        except Exception:
            prev_files = None
    return prev_brief_text, prev_files


def _manifest_of(files):
    if not files:
        return {}
    for name, data in files.items():
        if _norm(name).endswith('manifest.json'):
            try:
                return json.loads(data)
            except Exception:
                return {}
    return {}


def _loading_bytes(files, manifest):
    if not files:
        return None
    meta = manifest.get('loading_screen') or {}
    path = _norm(meta.get('path'))
    by_norm = {_norm(k): v for k, v in files.items()}
    if path in by_norm:
        return by_norm[path]
    for k, v in by_norm.items():
        if k.startswith('assets/textures/') and k.endswith('.dds') and 'loading' in k:
            return v
    return None


def _near_identical(a, b):
    """Re-encoded/copied loading art: decoded mean difference near zero."""
    if not a or not b:
        return False
    if hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest():
        return True
    try:
        from PIL import Image
        import numpy as np
        imgs = []
        for data in (a, b):
            with Image.open(io.BytesIO(data)) as im:
                imgs.append(np.asarray(im.convert('RGB').resize((64, 36)), dtype=np.float32))
        return float(np.abs(imgs[0] - imgs[1]).mean()) < 2.0
    except Exception:
        return False


@check('loading_art_freshness', ['MIS-SD-05'], 'static', scope='delivery', kinds=('mission',))
def loading_art_freshness(c):
    """Prefer newly generated loading art per mission; reuse only with a declared story fit."""
    text = _brief_text(c)
    brief = c.brief() or {}
    art = brief.get('LOADING_ART', '')
    if not art:
        return [F('brief lacks LOADING_ART: declare new generated art for this mission, or a reuse with '
                  'LOADING_ART_REUSE story-fit justification (MIS-SD-05)')]
    reuse_lines = _brief_lines(text, 'LOADING_ART_REUSE')
    justified = _justified(reuse_lines) or (
        art if re.search(r'story-fit\s*:', art, re.I) and len(art.split(':', 1)[-1]) >= JUST_MIN else None)
    declared_reuse = bool(reuse_lines) or bool(re.search(
        r'\b(reused|reuse of|same (image|art|loading) as)\b', art, re.I))
    prev_brief, prev_files = _previous(c, text)
    prev_manifest = _manifest_of(prev_files)
    cur = _loading_bytes(c.files, c.manifest if isinstance(c.manifest, dict) else {})
    prev = _loading_bytes(prev_files, prev_manifest)
    cur_sha = hashlib.sha256(cur).hexdigest() if cur else (c.manifest.get('loading_screen') or {}).get('sha256')
    prev_sha = hashlib.sha256(prev).hexdigest() if prev else (prev_manifest.get('loading_screen') or {}).get('sha256')
    m = re.search(r'(?:LOADING_ART_SHA256|sha256)\s*[:=]\s*([0-9a-f]{64})', prev_brief, re.I)
    if m and not prev_sha:
        prev_sha = m.group(1).lower()
    measured_reuse = bool(cur_sha and prev_sha and cur_sha == prev_sha) or _near_identical(cur, prev)
    out = []
    if measured_reuse and not justified:
        out.append(F('loading image is identical/near-identical to the previous mission image (hash/pixels match): '
                     'generate new chapter art for this mission (preferred), or declare LOADING_ART_REUSE: '
                     '<previous mission> :: <story-fit justification, %d+ characters> if the same image truly '
                     'fits this chapter (MIS-SD-05)' % JUST_MIN))
    elif declared_reuse and not justified:
        out.append(F('brief declares reused loading art without a story-fit justification: add '
                     'LOADING_ART_REUSE: <previous mission> :: <why the same image fits this chapter, '
                     '%d+ characters>, or generate new art (preferred) (MIS-SD-05)' % JUST_MIN))
    if not declared_reuse and not measured_reuse:
        low = art.lower()
        first = brief.get('PREVIOUS_MISSION_BRIEF', '').lower().startswith('none') or \
            brief.get('PREVIOUS_MAPS', '').lower().startswith('none')
        if not re.search(r'\bnew\b', low):
            out.append(F('LOADING_ART does not declare the art new for this mission: write '
                         '"LOADING_ART: new generated art for this mission :: <subject> :: composition/colors '
                         'distinct from the previous chapter: <how>", or declare a justified reuse (MIS-SD-05)'))
        elif not first and not (('distinct' in low or 'different' in low)
                                and re.search(r'composition|colou?rs?|palette', low)):
            out.append(F('LOADING_ART declares new art but no distinct composition/colors vs the previous '
                         'chapter: state how composition and palette differ, judged by eye in the '
                         'self-review (MIS-SD-05)'))
    if out:
        return out
    if justified and (measured_reuse or declared_reuse):
        return [P('loading art reused with declared story fit: %s' % str(justified)[:100])]
    note = 'hash differs from previous mission' if (cur_sha and prev_sha) else \
        'no previous image measurable; provenance declared in brief'
    return [P('loading art declared new for this mission with distinct composition/colors (%s)' % note)]


def _custom_units(manifest):
    models = {d['id']: d for d in (manifest or {}).get('custom', []) if d.get('kind') == 'model'}
    units = []
    for d in (manifest or {}).get('custom', []):
        if d.get('kind') != 'unit' or d.get('morph_of') or not d.get('model'):
            continue
        if d.get('parent') == 'MISSILE':
            continue
        md = models.get(d['model']) or {}
        units.append(dict(id=d['id'], parent=d.get('parent'), model=d['model'],
                          base=md.get('base'), imported=md.get('imported')))
    return units


def _model_hash(files, unit):
    if not files or not unit.get('imported'):
        return None
    by_norm = {_norm(k): v for k, v in files.items()}
    data = by_norm.get(_norm(unit['imported']))
    return hashlib.sha256(data).hexdigest() if data else None


def _same_model(a, b, files_a, files_b):
    """Measurable model sameness: file hash, imported path, or composed base."""
    ha, hb = _model_hash(files_a, a), _model_hash(files_b, b)
    if ha and hb and ha == hb:
        return 'identical model file hash'
    if a.get('imported') and b.get('imported') and \
            _norm(a['imported']).rsplit('/', 1)[-1] == _norm(b['imported']).rsplit('/', 1)[-1]:
        return 'same imported model file %s' % a['imported']
    if a.get('base') and b.get('base') and a['base'] == b['base']:
        return 'same composed model base %s' % a['base']
    return None


@check('model_reuse', ['MIS-CUSTOM-07'], 'static', scope='delivery', kinds=('mission',))
def model_reuse(c):
    """Prefer a new model per custom object; reuse only with declared provenance + story fit."""
    units = _custom_units(c.manifest if isinstance(c.manifest, dict) else {})
    if not units:
        return [P('no custom units with models; model provenance not applicable')]
    text = _brief_text(c)
    prov = {}
    for line in _brief_lines(text, 'MODEL_PROVENANCE'):
        parts = [p.strip() for p in line.split('::')]
        if len(parts) >= 2:
            prov[parts[0]] = parts
    reuse_lines = _brief_lines(text, 'MODEL_REUSE')
    _, prev_files = _previous(c, text)
    prev_units = _custom_units(_manifest_of(prev_files))
    out = []
    for u in units:
        parts = prov.get(u['id'])
        if not parts or len(parts) < 4 or parts[1].lower() not in ('new', 'reused') \
                or len(parts[3]) < 30:
            out.append(F('custom unit %s has no MODEL_PROVENANCE declaration: add "MODEL_PROVENANCE: %s :: '
                         'new|reused :: <source/base/file> :: <similarity judgement vs the previous mission '
                         'and sibling custom objects, 30+ characters>" (new model preferred; reuse needs a '
                         'story fit) (MIS-CUSTOM-07)' % (u['id'], u['id'])))
            continue
        declared_reused = parts[1].lower() == 'reused'
        justified = _justified(reuse_lines, u['id']) or (
            '::'.join(parts) if re.search(r'story-fit\s*:', '::'.join(parts), re.I)
            and len('::'.join(parts).split('story-fit:', 1)[-1]) >= JUST_MIN else None)
        if declared_reused and not justified:
            out.append(F('custom unit %s declares a reused model without a story-fit justification: add '
                         '"MODEL_REUSE: %s :: <reused from> :: <why the same look fits this object/chapter, '
                         '%d+ characters>" or build a new model (preferred) (MIS-CUSTOM-07)'
                         % (u['id'], u['id'], JUST_MIN)))
        # Measurable reuse: distinct sibling in this mission, or any custom object
        # of the previous mission (same returning entity included).
        hits = []
        for other in units[:units.index(u)]:  # first user is the original; later ones reuse its look
                why = _same_model(u, other, c.files, c.files)
                if why:
                    hits.append('%s (%s, this mission)' % (other['id'], why))
        for other in prev_units:
            why = _same_model(u, other, c.files, prev_files)
            if why:
                hits.append('%s (%s, previous mission)' % (other['id'], why))
        if hits and not justified:
            out.append(F('custom unit %s reuses a model look without a declared story fit: shares %s; build a '
                         'new model (preferred) or declare MODEL_PROVENANCE reused plus "MODEL_REUSE: %s :: '
                         '<reused from> :: <story-fit justification, %d+ characters>" - tint/scale alone does '
                         'not make the same look a distinct object (MIS-CUSTOM-07)'
                         % (u['id'], '; '.join(hits[:3]), u['id'], JUST_MIN)))
        elif hits and not declared_reused:
            out.append(F('custom unit %s provenance says "new" but its model measurably matches %s: mark it '
                         'reused in MODEL_PROVENANCE with the story fit, or build a genuinely new model '
                         '(MIS-CUSTOM-07)' % (u['id'], '; '.join(hits[:3]))))
    return out or [P('%d custom model(s) with declared provenance; no undeclared model reuse '
                     '(similarity beyond hash/base/path judged in brief/self-review)' % len(units))]


def _catalog(files):
    units, actors, models = {}, {}, {}
    for name, data in (files or {}).items():
        low = _norm(name)
        if 'gamedata/' not in low or not low.endswith('.xml'):
            continue
        try:
            root = ET.fromstring(data)
        except Exception:
            continue
        for el in root:
            if not el.get('id'):
                continue
            if el.tag == 'CUnit':
                units[el.get('id')] = el
            elif el.tag == 'CActorUnit':
                actors[el.get('unitName') or el.get('id')] = el
            elif el.tag == 'CModel':
                models[el.get('id')] = el
    return units, actors, models


def shield_findings(files, manifest=None):
    """Shielded custom Protoss units/structures on imported .m3 models need a shield attach point."""
    manifest = manifest or _manifest_of(files)
    cat_units, actors, cat_models = _catalog(files)
    by_norm = {_norm(k): (k, v) for k, v in (files or {}).items()}
    entries = []
    seen = set()
    for u in _custom_units(manifest):
        entries.append(u); seen.add(u['id'])
    # Catalog-only custom units (no manifest): actor model -> CModel path/parent.
    for uid, actor in actors.items():
        if uid in seen or uid not in cat_units:
            continue
        mel = actor.find('Model')
        mid = mel.get('value') if mel is not None else None
        cm = cat_models.get(mid) if mid else None
        if cm is None:
            continue
        path_el = cm.find('Model')
        entries.append(dict(id=uid, parent=cat_units[uid].get('parent'), model=mid,
                            base=cm.get('parent'),
                            imported=path_el.get('value') if path_el is not None else None))
    out, checked = [], 0
    for u in entries:
        if not u.get('imported') or not _norm(u['imported']).endswith('.m3'):
            continue  # composed stock base keeps the stock attachment points
        el = cat_units.get(u['id'])
        shields = None
        if el is not None:
            sm = el.find('ShieldsMax')
            if sm is not None:
                try:
                    shields = float(sm.get('value'))
                except (TypeError, ValueError):
                    shields = None
            race = el.find('Race')
            race = race.get('value') if race is not None else None
        else:
            race = None
        protoss = u.get('parent') in PROTOSS_PARENTS or (race or '').lower() in ('prot', 'protoss')
        if not protoss or shields == 0:
            continue
        if shields is None and u.get('parent') not in PROTOSS_PARENTS:
            continue  # Protoss-looking but no measurable shield pool
        checked += 1
        hit = by_norm.get(_norm(u['imported']))
        if hit is None:
            out.append(F('shielded custom Protoss %s: imported model %s is not in the archive, so its '
                         'dynamic shield attach cannot be verified (MIS-CUSTOM-08)' % (u['id'], u['imported'])))
        else:
            ok, reason = _m3_shield_volume(hit[1] if isinstance(hit[1], bytes) else hit[1].encode('utf-8', 'replace'))
            if not ok:
                out.append(F('shielded custom Protoss %s: imported model %s has no dynamic shield attach '
                             '(%s); stock Protoss models carry Ref_Shield on a Vol_Shield bone with a '
                             'spherical attachment volume (ATVL) - add that volume to the .m3, a '
                             'Ref_Shield/e_attachShield point name alone still raises CActorShield '
                             '"Could not find e_attachShield or a dynamic shield attach" in game '
                             '(MIS-CUSTOM-08)' % (u['id'], hit[0], reason)))
    if out:
        return out
    return [P('%d shielded custom Protoss imported model(s) carry Ref_Shield@Vol_Shield with an attachment volume (dynamic shield attach)'
              % checked)] if checked else [P('no shielded custom Protoss imported models to check')]


@check('protoss_shield_attach', ['MIS-CUSTOM-08'], 'static', kinds=('mission', 'ladder', 'mod'))
def protoss_shield_attach(c):
    return shield_findings(c.files, c.manifest if isinstance(c.manifest, dict) else {})


def tav_findings(files, manifest=None):
    """Every custom unit/structure on an imported .m3 model (any race) needs
    the stock attachment points Ref_Origin/Ref_Center/Ref_Overhead/Ref_Target
    and positive-size target attach volumes (ATVL) on the Ref_Center and
    Ref_Target bones. Stock models carry Ref_Target on Vol_Target bones with
    spherical ATVL volumes; a model whose only volume is the shield volume
    spams CActorAction 'could not find target attach volume (TAV) on attach
    id [Ref_Center]' from every stock attack actor in game."""
    manifest = manifest or _manifest_of(files)
    cat_units, actors, cat_models = _catalog(files)
    by_norm = {_norm(k): (k, v) for k, v in (files or {}).items()}
    entries, seen = [], set()
    for u in _custom_units(manifest):
        entries.append(u); seen.add(u['id'])
    for uid, actor in actors.items():
        if uid in seen or uid not in cat_units:
            continue
        mel = actor.find('Model')
        mid = mel.get('value') if mel is not None else None
        cm = cat_models.get(mid) if mid else None
        if cm is None:
            continue
        path_el = cm.find('Model')
        entries.append(dict(id=uid, parent=cat_units[uid].get('parent'), model=mid,
                            base=cm.get('parent'),
                            imported=path_el.get('value') if path_el is not None else None))
    out, checked, seen_models = [], 0, set()
    for u in entries:
        if not u.get('imported') or not _norm(u['imported']).endswith('.m3'):
            continue  # composed stock base keeps the stock points/volumes
        if _norm(u['imported']) in seen_models:
            continue
        seen_models.add(_norm(u['imported']))
        checked += 1
        hit = by_norm.get(_norm(u['imported']))
        if hit is None:
            out.append(F('custom %s: imported model %s is not in the archive, so its '
                         'target attach volumes cannot be verified (MIS-CUSTOM-09)'
                         % (u['id'], u['imported'])))
            continue
        points, err = _m3_attach_points(
            hit[1] if isinstance(hit[1], bytes) else hit[1].encode('utf-8', 'replace'))
        if err:
            out.append(F('custom %s: imported model %s has no readable attachment '
                         'points/volumes (%s); add Ref_Origin/Ref_Center/Ref_Overhead/'
                         'Ref_Target points with ATVL volumes on the Ref_Center and '
                         'Ref_Target bones (MIS-CUSTOM-09)' % (u['id'], hit[0], err)))
            continue
        for point in ('ref_origin', 'ref_center', 'ref_overhead', 'ref_target'):
            if point not in points:
                out.append(F('custom %s: imported model %s lacks the %s attachment point; '
                             'stock models carry Ref_Origin/Ref_Center/Ref_Overhead/'
                             'Ref_Target (MIS-CUSTOM-09)'
                             % (u['id'], hit[0], 'Ref_' + point[4:].capitalize())))
        for point in ('ref_center', 'ref_target'):
            if point in points and points[point][1] <= 0:
                out.append(F('custom %s: imported model %s has %s on bone %s without a '
                             'target attach volume (ATVL); stock attack impact monitors '
                             'spam "could not find target attach volume (TAV) on attach id '
                             '[Ref_Center]" in game - add a positive-size spherical ATVL '
                             'volume on that bone (stock Vol_Target pattern), a point name '
                             'or a shield volume alone is not enough (MIS-CUSTOM-09)'
                             % (u['id'], hit[0], 'Ref_' + point[4:].capitalize(), points[point][0])))
    if out:
        return out
    return [P('%d custom imported model(s) carry Ref_Origin/Ref_Center/Ref_Overhead/'
              'Ref_Target with target attach volumes (ATVL) on Ref_Center and Ref_Target'
              % checked)] if checked else [P('no custom imported models to check for target attach volumes')]


@check('custom_model_tav', ['MIS-CUSTOM-09'], 'static', kinds=('mission', 'ladder', 'mod'))
def custom_model_tav(c):
    return tav_findings(c.files, c.manifest if isinstance(c.manifest, dict) else {})


def fx_unique_findings(xml):
    """Distinct custom abilities/weapons must not share the identical impact
    FX model: two point abilities with the same lightning-storm impact read
    as the same effect in game. Compares every custom effect-FX actor
    (CActorModel *Impact/*Viz on Effect.*.Start / Behavior.*.On) and every
    custom weapon ImpactMap model; a model reused by two different custom
    effect/weapon ids FAILs."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml)
    except Exception:
        root = None
    if root is None:
        return [F('custom FX uniqueness cannot be verified: no parseable ActorData '
                  'in the archive (MIS-CUSTOM-10)')]
    seen = {}
    for el in root.iter():
        aid = el.get('id') or ''
        if el.tag == 'CActorModel' and aid:
            model = None; terms = ''
            for ch in el:
                if ch.tag == 'Model':
                    model = ch.get('value')
                if ch.tag == 'On':
                    terms += ch.get('Terms') or ''
            if model and ('Effect.' in terms or 'Behavior.' in terms):
                seen.setdefault(model, set()).add(aid)
        if el.tag == 'CActorAction' and aid:
            for ch in el:
                if ch.tag == 'ImpactMap' and ch.get('Model'):
                    seen.setdefault(ch.get('Model'), set()).add(aid)
    out = []
    for model, ids in sorted(seen.items()):
        # Only custom (VSF_) actors count; stock reuse is stock design.
        custom = sorted(i for i in ids if i.startswith('VSF_'))
        if len(custom) > 1:
            out.append(F('custom abilities/weapons %s share the identical impact FX '
                         'model %r: distinct abilities need distinct visual effects, '
                         'not the same lightning storm twice (MIS-CUSTOM-10)'
                         % (', '.join(custom), model)))
    if out:
        return out
    return [P('every custom ability/weapon impact FX model is distinct (%d checked)'
              % sum(1 for ids in seen.values() if any(i.startswith('VSF_') for i in ids)))]

@check('custom_fx_unique', ['MIS-CUSTOM-10'], 'static', kinds=('mission', 'ladder', 'mod'))
def custom_fx_unique(c):
    data = next((v for k, v in c.files.items() if k.replace('\\', '/').lower().endswith('gamedata/actordata.xml')), b'')
    return fx_unique_findings(data.decode('utf-8', 'replace') if isinstance(data, bytes) else data)
