"""Preserve approved visuals between versions, clean up morph actors and keep merged model skeletons.

  python3 tools/checks/checks_visual_preservation.py version PREVIOUS NEW [--decided decided.json] [--report report.md]
  python3 tools/checks/checks_visual_preservation.py morph MAP_OR_MOD
  python3 tools/checks/checks_visual_preservation.py merged MERGED.m3 SOURCE.m3 [SOURCE.m3 ...]

PREVIOUS and NEW are an unpacked map/mod folder, an .SC2Map/.SC2Mod archive, or a delivery .zip containing one map.
decided.json is a list of {"match": "<regular expression over the printed difference key>", "decision": "<user decision>"}.
Every difference prints a key: "<Catalog>/<type>/<id>/<field>", "asset/<path>" or "script/<path>".

A map or mod can embed reference statistics for merged models in StarSkillForge/merged_models.json:
  [{"merged": "Assets\\Units\\Merged.m3", "source": {"bones": ["Root", ...], "tracks": {"Stand": 20}, "sequences": ["Stand"]}}]
Source statistics are printed by adding --print-source to the merged command. Static only; not proof of in-game behaviour.
"""
import argparse, collections, contextlib, hashlib, io, json, os, re, struct, sys, tempfile, zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'lib'))

MIN_RETAINED = 0.8


def norm(n):
    return n.replace('\\', '/')


def load(path):
    from sc2forge import reader
    if os.path.isdir(path):
        files = reader.read_folder(path)
    elif path.lower().endswith('.zip'):
        with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
            names = [n for n in z.namelist() if n.lower().endswith(('.sc2map', '.sc2mod'))]
            folders = [n for n in z.namelist() if re.search(r'\.sc2(map|mod)/', n, re.I)]
            if len(names) == 1:
                p = os.path.join(td, os.path.basename(names[0]))
                with open(p, 'wb') as f:
                    f.write(z.read(names[0]))
                files = reader.read_archive(p)
            elif not names and folders:
                prefixes = {re.split(r'(\.sc2(?:map|mod)/)', n, flags=re.I)[0] + re.search(r'\.sc2(?:map|mod)/', n, re.I).group(0)
                            for n in folders}
                if len(prefixes) != 1:
                    raise ValueError('delivery zip contains several maps')
                pre = prefixes.pop()
                files = {n[len(pre):]: z.read(n) for n in folders if not n.endswith('/')}
            else:
                raise ValueError('delivery zip must contain exactly one map')
    else:
        files = reader.read_archive(path)
    return {norm(k): (v if isinstance(v, bytes) else str(v).encode()) for k, v in files.items()}


def catalog(files, prefix=None):
    out = collections.defaultdict(list)
    for n in sorted(files):
        n2 = norm(n)
        if not n2.lower().endswith('.xml') or '/gamedata/' not in '/' + n2.lower():
            continue
        try:
            root = ET.fromstring(files[n])
        except ET.ParseError as e:
            raise ValueError('malformed catalog %s: %s' % (n2, e))
        cat = os.path.splitext(os.path.basename(n2))[0]
        for e in root:
            if e.get('id') and (prefix is None or e.tag.startswith(prefix)):
                out[(cat, e.tag, e.get('id'))].append(e)
    return out


def canonical(e):
    attrs = ''.join(' %s=%s' % (k, e.attrib[k]) for k in sorted(e.attrib))
    text = (e.text or '').strip()
    kids = [canonical(c) for c in e]
    return '<%s%s>%s%s</%s>' % (e.tag, attrs, text, ''.join(kids), e.tag) if (text or kids) else '<%s%s/>' % (e.tag, attrs)


def snapshot(files):
    """Field-level content. Every catalog, including units, actors, models, buttons, weapons, abilities,
    behaviours, upgrades and sounds, is kept, as are embedded assets and Galaxy scripts."""
    out = {}
    for (cat, tag, i), entries in catalog(files).items():
        base = '%s/%s/%s' % (cat, tag, i)
        groups = collections.defaultdict(list)
        for e in entries:
            attrs = {k: v for k, v in e.attrib.items() if k != 'id'}
            if attrs:
                groups['@attributes'].append(json.dumps(attrs, sort_keys=True))
            for c in e:
                field = c.tag
                if tag.startswith('CActor') and c.tag == 'On':
                    terms = c.get('Terms', '')
                    send = c.get('Send', '')
                    if re.search(r'Morph', terms, re.I):
                        field = 'On[morph]'
                    elif re.search(r'SetOpacity|SetVisibility', send, re.I):
                        field = 'On[opacity]'
                    else:
                        field = 'On[events]'
                groups[field].append(canonical(c))
        for field, vals in groups.items():
            out[base + '/' + field] = vals
    for n, v in files.items():
        n = norm(n)
        if n.lower().startswith('assets/'):
            out['asset/' + n] = ['%d bytes md5 %s' % (len(v), hashlib.md5(v).hexdigest())]
        elif n.lower().endswith('.galaxy'):
            out['script/' + n] = [hashlib.md5(v).hexdigest()]
        elif n.lower().endswith('/gamestrings.txt'):
            for line in v.decode('utf-8-sig', 'replace').splitlines():
                if '=' in line:
                    k, val = line.split('=', 1)
                    if re.match(r'(Unit|Button|Abil|Behavior|Effect|Upgrade|Weapon)', k):
                        out['string/' + n + '/' + k] = [val]
    return out


def validate_decisions(decided):
    if not isinstance(decided, list):
        raise ValueError('decided changes must be a JSON list')
    for d in decided:
        if not isinstance(d, dict) or not isinstance(d.get('match'), str) or not d['match'].strip() \
                or not isinstance(d.get('decision'), str) or not d['decision'].strip():
            raise ValueError('every decided change needs a non-empty match and decision: %r' % (d,))
        re.compile(d['match'])
    return decided


def compare_versions(previous, new, decided=()):
    decided = validate_decisions(list(decided))
    a, b = snapshot(previous), snapshot(new)
    rows = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) == b.get(k):
            continue
        kind = 'ADDED' if k not in a else 'REMOVED' if k not in b else 'CHANGED'
        hit = next((d for d in decided if re.search(d['match'], k)), None)
        old, newv = a.get(k, []), b.get(k, [])
        detail = ' | '.join(['-' + x for x in old if x not in newv] + ['+' + x for x in newv if x not in old])
        if not detail:
            detail = 'order or repetition changed'
        rows.append(dict(status='DECIDED' if hit else 'FAIL', key=k, change=kind,
                         decision=hit['decision'] if hit else '', detail=detail))
    return rows


def write_report(path, rows):
    fails = sum(r['status'] == 'FAIL' for r in rows)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# Version regression check\n\nStatic comparison only; not proof of in-game behaviour.\n\n')
        f.write('Differences: %d, decided: %d, FAIL (unlisted): %d\n\n' % (len(rows), len(rows) - fails, fails))
        f.write('| Status | Key | Change | Decision | Detail |\n|---|---|---|---|---|\n')
        for r in rows:
            f.write('| ' + ' | '.join(str(r[k]).replace('|', '/').replace('\n', ' ')
                                      for k in ('status', 'key', 'change', 'decision', 'detail')) + ' |\n')


def parse_terms(t):
    parts = [p.strip() for p in (t or '').split(';') if p.strip()]
    event = parts[0] if parts else ''
    cond = {}
    other = []
    for p in parts[1:]:
        bits = p.split(None, 1)
        if bits[0] in ('MorphFrom', 'MorphTo') and len(bits) == 2:
            cond[bits[0]] = bits[1]
        else:
            other.append(p)
    return event, cond, other


def morph_event(t):
    event, cond, other = parse_terms(t)
    m = re.match(r'AbilMorph\.(.+)\.(Start|Finish|Cancel)$', event)
    if not m:
        return None
    return m.group(1), m.group(2), cond, other


def compatible(a, b):
    return a == b or '*' in (a, b)


def fade_value(send):
    m = re.match(r'SetOpacity\s+(-?[0-9]*\.?[0-9]+)', send or '')
    if m:
        return float(m.group(1))
    if re.match(r'SetVisibility\s+(Hide|Hidden|0)\b', send or '', re.I):
        return 0.0
    if re.match(r'SetVisibility\s+(Show|Visible|1)\b', send or '', re.I):
        return 1.0
    return None


def morph_cleanup(files):
    """Actors faded when a morph starts must be destroyed or restored when it finishes and be restored on cancel.
    Their attached parts and cocoons need explicit cleanup on finish; destroying a separate target actor does not
    restore the replacement target."""
    actors = collections.defaultdict(lambda: {'tag': '', 'attrs': {}, 'children': []})
    try:
        cats = catalog(files, 'CActor')
    except ValueError as e:
        return [('FAIL', str(e))]
    for (cat, tag, i), es in sorted(cats.items(), key=lambda x: x[0][2]):
        a = actors[i]
        a['tag'] = tag
        for e in es:
            a['attrs'].update(e.attrib)
            a['children'].extend(list(e))

    def events(i):
        chain, seen = [], set()
        x = i
        while x in actors and x not in seen:
            seen.add(x)
            chain.append(x)
            x = actors[x]['attrs'].get('parent')
        out = []
        for x in reversed(chain):
            unit = actors[i]['attrs'].get('unitName') or i
            for c in actors[x]['children']:
                if c.tag == 'On' and c.get('removed') != '1':
                    terms = c.get('Terms', '').replace('##unitName##', unit)
                    out.append(dict(owner=i, terms=terms, send=c.get('Send', '').replace('##unitName##', unit),
                                    target=c.get('Target', '')))
        return out

    all_events = {i: events(i) for i in actors}
    out = []

    def subject(ev):
        t = ev['target'].strip()
        if t in ('', '_Unit', '::Main'):
            return ev['owner'] if t != '::Main' or actors[ev['owner']]['tag'] == 'CActorUnit' else t
        if t.startswith('::') or t.startswith('#'):
            return t
        return t

    for aid in sorted(actors):
        evs = all_events[aid]
        starts = []
        for ev in evs:
            m = morph_event(ev['terms'])
            v = fade_value(ev['send'])
            if m and m[1] == 'Start' and v is not None and v < 1.0:
                starts.append((m, subject(ev)))
        for m, victim in starts:
            abil, _, cond, _ = m
            src = cond.get('MorphFrom') or actors[aid]['attrs'].get('unitName') or aid

            def applies(ev, phase):
                q = morph_event(ev['terms'])
                if not q or q[1] != phase or q[3]:
                    return False
                if not compatible(q[0], abil):
                    return False
                if 'MorphFrom' in q[2] and not compatible(q[2]['MorphFrom'], src):
                    return False
                if 'MorphTo' in cond and 'MorphTo' in q[2] and not compatible(cond['MorphTo'], q[2]['MorphTo']):
                    return False
                return True

            every = [e for es in all_events.values() for e in es]
            for phase in ('Finish', 'Cancel'):
                actions = [e for e in every if applies(e, phase) and subject(e) == victim]
                restored = [e for e in actions if (fade_value(e['send']) is not None and fade_value(e['send']) >= 1.0)
                            or e['send'].split(' ')[0] in ('Destroy', 'DestroyImmediate')]
                if not restored:
                    out.append(('FAIL', '%s is faded on morph start but is neither destroyed nor restored on morph %s (%s)'
                                % (victim, phase.lower(), 'from ' + src)))
                    continue
                # The same actor may cover a later form; restoring or destroying it removes the fade itself.
                if phase == 'Finish':
                    destroyed = any(e['send'].split(' ')[0] in ('Destroy', 'DestroyImmediate') for e in restored)
                    targets = set()
                    # Use the morph abilities to find the actual target units of this source.
                    possible = set()
                    unit_abilities = set()
                    for (cat, tag, i), entries in catalog(files, 'CUnit').items():
                        if i == src:
                            for el in entries:
                                for c in el.findall('AbilArray'):
                                    if c.get('Link') and c.get('removed') != '1':
                                        unit_abilities.add(c.get('Link'))
                    for (cat, tag, i), entries in catalog(files, 'CAbilMorph').items():
                        if i not in unit_abilities or not compatible(abil, i):
                            continue
                        for el in entries:
                            for info in el.findall('InfoArray'):
                                if info.get('Unit'):
                                    possible.add(info.get('Unit'))
                    for other, es in all_events.items():
                        if actors[other]['tag'] != 'CActorUnit' or other == victim:
                            continue
                        ou = actors[other]['attrs'].get('unitName') or other
                        for e in es:
                            if e['send'] != 'Create':
                                continue
                            q = morph_event(e['terms'])
                            if not q or q[1] != 'Finish':
                                continue
                            if not compatible(q[0], abil):
                                continue
                            if 'MorphFrom' in q[2]:
                                if not compatible(q[2]['MorphFrom'], src):
                                    continue
                            elif ou not in possible:
                                continue
                            if 'MorphTo' in cond and 'MorphTo' in q[2] and not compatible(cond['MorphTo'], q[2]['MorphTo']):
                                continue
                            targets.add(other)
                    if destroyed and targets:
                        attached = set()
                        for e in evs:
                            c = re.match(r'Create\s+(\S+)', e['send'])
                            if c and c.group(1) in actors:
                                attached.add(c.group(1))
                        # Behaviour-driven attachments hosted on the shared selectable can survive a morph too.
                        unit = actors[aid]['attrs'].get('unitName') or aid
                        abil_behaviors = set()
                        for (cat, tag, i), es in catalog(files, 'CUnit').items():
                            if i == unit:
                                for el in es:
                                    for c in el:
                                        if c.tag == 'BehaviorArray':
                                                abil_behaviors.add(c.get('Link'))
                            beh = {}
                        effects = {}
                        for (cat, tag, i), entries in catalog(files, 'CBehavior').items():
                            beh[i] = entries
                        for (cat, tag, i), entries in catalog(files, 'CEffect').items():
                            effects[i] = entries
                        reach = set(abil_behaviors)
                        todo = list(reach)
                        while todo:
                            x = todo.pop()
                            for el in beh.get(x, []) + effects.get(x, []):
                                for c in el.iter():
                                    for val in c.attrib.values():
                                        if (val in beh or val in effects) and val not in reach:
                                            reach.add(val)
                                            todo.append(val)
                        related = {x for x in reach if x in beh}
                        for other, es in all_events.items():
                            for e in es:
                                c = re.match(r'Create\s+(\S+)', e['send'])
                                bm = re.match(r'Behavior\.(.+)\.(On|Change|Initial|Added)', e['terms'])
                                if c and bm and bm.group(1) in related and c.group(1) in actors:
                                    hosts = [h.get('Subject') for h in actors[c.group(1)]['children'] if h.tag == 'Host']
                                    if '_Selectable' in hosts or actors[c.group(1)]['attrs'].get('parent') == 'ModelAddition':
                                        attached.add(c.group(1))
                        for t in sorted(targets):
                            tu = actors[t]['attrs'].get('unitName') or t

                            def target_applies(ev):
                                if not applies(ev, 'Finish'):
                                    return False
                                q = morph_event(ev['terms'])
                                return 'MorphTo' not in q[2] or compatible(q[2]['MorphTo'], tu)

                            target_events = [e for e in every if target_applies(e)]
                            own_restore = [e for e in target_events if subject(e) == t and
                                           fade_value(e['send']) is not None and fade_value(e['send']) >= 1.0]
                            if not own_restore:
                                out.append(('WARN', '%s replaces the faded actor %s but does not explicitly set opacity 1 on morph finish'
                                            % (t, victim)))
                            for part in sorted(attached):
                                own = all_events.get(part, [])
                                cleared = any(e['target'] == part and e['send'].split(' ')[0] in ('Destroy', 'DestroyImmediate')
                                              for e in target_events)
                                cleared = cleared or any(target_applies(e) and subject(e) == part and
                                                         e['send'].split(' ')[0] in ('Destroy', 'DestroyImmediate') for e in own)
                                if not cleared:
                                    out.append(('FAIL', '%s: attached actor %s of the faded actor %s is not explicitly destroyed on morph finish; '
                                                'do not rely only on ActorOrphan' % (t, part, victim)))
    # stable de-duplication
    seen, unique = set(), []
    for r in out:
        if r not in seen:
            seen.add(r); unique.append(r)
    return unique


def m3_info(data):
    """Read bone names, sequences and animation track counts from an MD34 model without Blender."""
    if len(data) < 12 or data[:4] != b'43DM':
        raise ValueError('not an MD34 .m3 model')
    off, count = struct.unpack_from('<II', data, 4)
    if off + 16 * count > len(data):
        raise ValueError('truncated .m3 index')
    idx = []
    for i in range(count):
        tag, o, n, v = struct.unpack_from('<4sIII', data, off + 16 * i)
        idx.append((tag[::-1], o, n, v))

    def entries(i, size=None):
        if i >= len(idx):
            raise ValueError('invalid .m3 section reference')
        tag, o, n, v = idx[i]
        if not n:
            return []
        if size is None:
            raise ValueError('missing structure size')
        if o + size * n > len(data):
            raise ValueError('truncated .m3 section')
        return [data[o + j * size:o + (j + 1) * size] for j in range(n)]

    def chars(ref):
        n, i = struct.unpack_from('<II', ref, 0)
        if not n:
            return ''
        if i >= len(idx):
            raise ValueError('invalid .m3 string')
        o = idx[i][1]
        return data[o:o + n].split(b'\x00')[0].decode('utf-8', 'replace')

    def sections(tag, versions):
        res = []
        for i, (t, o, n, v) in enumerate(idx):
            if t == tag:
                if v not in versions:
                    raise ValueError('unsupported .m3 %s version %d' % (tag.decode(), v))
                res.extend(entries(i, versions[v]))
        return res

    bones = [chars(b[4:16]) for b in sections(b'BONE', {1: 160})]
    sequences = [chars(s[8:20]) for s in sections(b'SEQS', {1: 96, 2: 92})]
    stc = []
    for s in sections(b'STC_', {4: 204}):
        n, i = struct.unpack_from('<II', s, 20)
        ids = []
        if n:
            if i >= len(idx):
                raise ValueError('invalid .m3 animation reference')
            o = idx[i][1]
            if o + 4 * n > len(data):
                raise ValueError('truncated .m3 animation')
            ids = [x for x in struct.unpack_from('<%dI' % n, data, o) if x != 0x65bd3215]
        stc.append((chars(s[:12]), len(ids)))
    tracks = collections.Counter()
    groups = sections(b'STG_', {0: 24})
    for g in groups:
        name = chars(g[:12])
        n, i = struct.unpack_from('<II', g, 12)
        if n:
            if i >= len(idx):
                raise ValueError('invalid .m3 sequence group')
            o = idx[i][1]
            for j in struct.unpack_from('<%dI' % n, data, o) if o + 4 * n <= len(data) else ():
                if j < len(stc):
                    tracks[name] += stc[j][1]
    return dict(bones=bones, sequences=sequences, tracks=dict(tracks))


def merged_check(merged, source, label='source'):
    out = []
    sb, mb = list(source['bones']), list(merged['bones'])
    if sb and len(mb) < MIN_RETAINED * len(sb):
        out.append(('FAIL', 'merged model has %d bones, %s has %d' % (len(mb), label, len(sb))))
    retained = len(set(sb) & set(mb))
    if sb and retained < MIN_RETAINED * len(set(sb)):
        out.append(('FAIL', 'merged model keeps only %d of %d bone names from %s' % (retained, len(set(sb)), label)))
    seq_m = {s.lower() for s in merged['sequences']}
    missing = [s for s in source['sequences'] if s.lower() not in seq_m]
    if missing:
        out.append(('FAIL', 'merged model is missing sequences from %s: %s' % (label, ', '.join(missing))))
    st, mt = sum(source['tracks'].values()), sum(merged['tracks'].values())
    if st and mt < MIN_RETAINED * st:
        out.append(('FAIL', 'merged model has %d animation tracks, %s has %d' % (mt, label, st)))
    mtracks = {k.lower(): v for k, v in merged['tracks'].items()}
    for seq, n in sorted(source['tracks'].items()):
        if seq.lower() in seq_m and n and mtracks.get(seq.lower(), 0) < MIN_RETAINED * n:
            out.append(('FAIL', 'merged model sequence %s has %d animation tracks, %s has %d'
                        % (seq, mtracks.get(seq.lower(), 0), label, n)))
    return out


def embedded_merged(files):
    fs = {norm(k).lower(): v for k, v in files.items()}
    raw = fs.get('starskillforge/merged_models.json')
    if raw is None:
        return []
    try:
        items = json.loads(raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw)
        out = []
        for it in items:
            path = norm(it['merged'])
            data = fs.get(path.lower())
            if data is None:
                out.append(('FAIL', 'merged model %s is not embedded' % path))
                continue
            source = it['source']
            if isinstance(source, str):
                sd = fs.get(norm(source).lower())
                if sd is None:
                    out.append(('FAIL', 'source model %s is not embedded; store its statistics instead' % source))
                    continue
                source = m3_info(sd)
            for st, msg in merged_check(m3_info(data), source, 'recorded source'):
                out.append((st, path + ': ' + msg))
        return out
    except (ValueError, KeyError, TypeError, struct.error) as e:
        return [('FAIL', 'merged model check: %s' % e)]


def register():
    from checks import check

    @check('morph_actor_cleanup', ['GEN-MORPH-04'], 'static', kinds=('mission', 'ladder', 'mod'))
    def morph_actor_cleanup(c):
        """Actors faded at morph start are destroyed or restored on morph finish and restored on cancel."""
        try:
            rows = morph_cleanup(c.files)
        except ValueError as e:
            rows = [('FAIL', str(e))]
        return rows or [('PASS', 'no unresolved fade on morph start found')]

    @check('merged_model_skeleton', ['GEN-MODEL-MERGE-01'], 'static', kinds=('mission', 'ladder', 'mod'))
    def merged_model_skeleton(c):
        """Recorded merged models keep the skeleton and animations of their source models."""
        return embedded_merged(c.files) or [('PASS', 'no reduction found in recorded merged models')]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    v = sub.add_parser('version'); v.add_argument('previous'); v.add_argument('new')
    v.add_argument('--decided'); v.add_argument('--report')
    m = sub.add_parser('morph'); m.add_argument('path')
    g = sub.add_parser('merged'); g.add_argument('merged'); g.add_argument('sources', nargs='*')
    g.add_argument('--print-source', action='store_true', help='print statistics of the first model as JSON')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'version':
            decided = []
            if a.decided:
                with open(a.decided, encoding='utf-8') as f:
                    decided = json.load(f)
            rows = compare_versions(load(a.previous), load(a.new), decided)
            for r in rows:
                print('%s %s %s' % (r['status'], r['change'], r['key']))
            if a.report:
                write_report(a.report, rows)
            fails = sum(r['status'] == 'FAIL' for r in rows)
            print('differences %d, FAIL %d' % (len(rows), fails))
            return 1 if fails else 0
        if a.cmd == 'morph':
            rows = morph_cleanup(load(a.path))
        else:
            with open(a.merged, 'rb') as f:
                merged = m3_info(f.read())
            if a.print_source:
                print(json.dumps(merged, indent=1)); return 0
            if not a.sources:
                ap.error('merged needs at least one source model')
            rows = []
            for p in a.sources:
                with open(p, 'rb') as f:
                    rows.extend(merged_check(merged, m3_info(f.read()), os.path.basename(p)))
        for st, msg in rows:
            print(st, msg)
        if not rows:
            print('PASS')
        return 1 if any(st == 'FAIL' for st, _ in rows) else 0
    except (OSError, ValueError, re.error, struct.error, zipfile.BadZipFile) as e:
        print('FAIL', e)
        return 1


if __name__ == '__main__':
    sys.exit(main())
