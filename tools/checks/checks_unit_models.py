"""Main map and mod check that runs the unit-model animation checks on imported unit and building models."""
import json, math, os, re, struct, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [p for p in (HERE, TOOLS, os.path.join(TOOLS, 'lib'), os.path.join(TOOLS, 'sc2model')) if p not in sys.path]
import m3common as C

RULE = 'GEN-PORTRAIT-01'
CHECKER = os.path.join(TOOLS, 'sc2model', 'portrait_check.py')


def norm(value):
    return (value or '').strip().replace(chr(92), '/').lower()


def unit_models(files):
    """Imported .m3 files used as unit or building models. Portrait-only models use the portrait check."""
    content = {norm(n): (n, b) for n, b in files.items() if norm(n).endswith('.m3')}
    models, elements = {}, []
    for n, b in files.items():
        low = norm(n)
        if low.startswith('base.sc2data/gamedata/') and low.endswith('.xml'):
            try:
                elements.extend(ET.fromstring(b))
            except ET.ParseError:
                continue  # other checks report malformed GameData
    for el in elements:
        if el.tag == 'CModel' and el.get('id'):
            for m in el.findall('Model'):
                if m.get('value'):
                    models.setdefault(el.get('id'), set()).add(norm(m.get('value')))
    units, portraits = set(), set()
    for el in elements:
        if not isinstance(el.tag, str) or not el.tag.startswith('CActor'):
            continue
        for child in el:
            value = child.get('value')
            if not value:
                continue
            assets = models.get(value, set())
            if child.tag == 'PortraitModel' or (child.tag == 'Model' and el.tag == 'CActorPortrait'):
                portraits.update(assets)
            elif el.tag == 'CActorUnit' and child.tag in ('Model', 'PlacementModel'):
                units.update(assets)
    selected = []
    for key in sorted(content):
        name = key.rsplit('/', 1)[-1]
        named_portrait = 'portraits' in key.split('/')[:-1] or 'portrait' in name
        fallback = key.startswith(('assets/units/', 'assets/buildings/'))
        if key in units or (fallback and key not in portraits and not named_portrait):
            selected.append(content[key])
    return selected


def exceptions_for(name, notes):
    """MODE_ASYMMETRY: <asset path> | <left bone>/<right bone> :: <specific reason>"""
    out = []
    for line in (notes or '').splitlines():
        line = line.strip()
        if line.startswith('- '):
            line = line[2:].strip()
        if not line.startswith('MODE_ASYMMETRY:'):
            continue
        value = line.split(':', 1)[1].strip()
        if '|' not in value:
            continue
        model, exception = value.split('|', 1)
        if norm(model) == norm(name):
            exception = exception.strip()
            if exception.endswith('(GEN-MODEL-SYMMETRY-01)'):
                exception = exception[:-len('(GEN-MODEL-SYMMETRY-01)')].strip()
            out.append(exception)
    return tuple(out)


def texture_refs(data):
    """Texture paths referenced inside an .m3 (material layers), as written."""
    raw = data if isinstance(data, bytes) else data.encode('utf-8')
    return sorted({m.decode('ascii', 'replace') for m in
                   re.findall(rb'[A-Za-z0-9_./\\-]+\.(?:dds|tga)', raw, re.I)})

def texture_findings(files, selected, notes=''):
    """Imported-model texture references must resolve in the map archive.

    Stock models reference textures with forward slashes
    (Assets/Textures/<name>.dds); a backslash reference or a texture that is
    not shipped in the archive renders untextured/team-colour in game.
    A genuinely stock texture may be declared in the brief/notes as
    STOCK_TEXTURE: <path> instead of shipping it.
    """
    shipped = {norm(n): b for n, b in files.items()}
    declared = {norm(m.group(1)) for m in re.finditer(r'STOCK_TEXTURE:\s*(\S+)', notes or '')}
    out = []
    for name, data in selected:
        for ref in texture_refs(data):
            if '\\' in ref:
                out.append(('FAIL', '%s %s: texture reference %r uses backslashes; stock models use forward-slash '
                            'asset paths (Assets/Textures/<name>.dds) and a backslash reference renders untextured '
                            'in game - fix the material layer path in the model' % (RULE, name, ref)))
            elif norm(ref) in shipped:
                out.extend(dds_findings(name, ref, shipped[norm(ref)]))
            elif norm(ref) not in declared:
                out.append(('FAIL', '%s %s: referenced texture %r is not shipped in the map archive; ship it at '
                            'exactly that path or declare a stock texture as STOCK_TEXTURE: %s in the brief'
                            % (RULE, name, ref, ref)))
    return out


def dds_findings(name, ref, data):
    """Shipped model textures must be editor-loadable DDS: stock textures carry
    a full mipmap chain; a header-only/no-mip or truncated DDS renders as the
    solid blue missing-texture placeholder (white emissive) in the editor even
    though the path resolves. Diffuse alpha is the team-colour mask (0 = full
    team colour), so a mostly-transparent diffuse floods the mesh in team
    colour."""
    raw = data if isinstance(data, bytes) else data.encode('utf-8')
    if len(raw) < 128 or raw[:4] != b'DDS ':
        return [('FAIL', '%s %s: shipped texture %r is not a DDS file; the editor renders it as the '
                         'solid blue missing-texture placeholder - ship a real DXT DDS' % (RULE, name, ref))]
    h, w = struct.unpack_from('<2I', raw, 12)
    mips = struct.unpack_from('<I', raw, 28)[0]
    fourcc = raw[84:88]
    block = 16 if fourcc in (b'DXT3', b'DXT5') else 8 if fourcc == b'DXT1' else 0
    out = []
    if block and max(w, h) >= 64:
        expected_mips = int(math.floor(math.log2(max(w, h)))) + 1
        if mips < expected_mips:
            out.append(('FAIL', '%s %s: shipped texture %r has %d mipmap level(s), stock textures carry the '
                                'full chain (%d for %dx%d); a no-mip DDS renders solid blue/white in the '
                                'editor - re-encode with mipmaps' % (RULE, name, ref, mips, expected_mips, w, h)))
        payload = 0; cw, ch = w, h
        for _ in range(max(1, mips)):
            payload += max(1, (cw + 3) // 4) * max(1, (ch + 3) // 4) * block
            cw, ch = max(1, cw // 2), max(1, ch // 2)
        if len(raw) < 128 + payload:
            out.append(('FAIL', '%s %s: shipped texture %r is truncated (%d bytes, %d expected for its '
                                'mipmap chain); re-encode the DDS' % (RULE, name, ref, len(raw), 128 + payload)))
    return out


def material_findings(files, selected, notes=''):
    """Material/layer audit vs stock body materials: an emissive layer with
    ARGB channels + ADD blend floods the whole mesh in emissive/team colour
    when its alpha is opaque (stock uses RGB+ADD with alpha ~0, or A-only
    mask + TEAMEMIS); a diffuse layer must use uv_source_related -1 like
    every sampled stock diffuse. Measured same-race quality audit: every
    stock body material sampled (GreaterSpire, Hatchery, SporeCrawler,
    Gateway) carries diffuse + normal + specular layers (1024 diffuse/normal
    DXT5, specular DXT1, full mips), so an opaque custom body material with
    diffuse only renders flat beside its race and FAILs without both layers;
    a deliberate exception is declared per model as
    MATERIAL_QUALITY_OK: <asset path> :: <specific reason> in the brief.
    Path strings alone do not prove texture."""
    studio = C.find_m3studio()
    if not studio:
        return []
    io = C.load_io_m3(studio)
    out = []
    with tempfile.TemporaryDirectory(prefix='mat_audit_') as tmp:
        for i, (name, data) in enumerate(selected):
            path = os.path.join(tmp, 'm%d.m3' % i)
            with open(path, 'wb') as f:
                f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
            try:
                sl = io.M3SectionList.load(path)
                m = sl[sl[0][0].model][0]
            except Exception:
                continue
            exempt = any(norm(mo.group(1)) == norm(name) and len(mo.group(2).strip()) >= 12
                         for mo in re.finditer(r'MATERIAL_QUALITY_OK:\s*(\S+)\s*::\s*(.+)', notes or ''))
            for mm in sl[m.materials_standard]:
                if mm.layer_diff.entries:
                    lay = sl[mm.layer_diff][0]
                    if getattr(lay, 'uv_source_related', -1) != -1:
                        out.append(('FAIL', '%s %s: diffuse layer uv_source_related=%s, stock diffuse layers use -1; '
                                    'fix the material layer in the model export' % (RULE, name, lay.uv_source_related)))
                    diffuse = C.text(lay.color_bitmap, sl) if hasattr(lay, 'color_bitmap') else ''
                    if diffuse and getattr(mm, 'blend_mode', 0) == 0 and not exempt:
                        missing = [label for label, attr in (('normal', 'layer_norm'), ('specular', 'layer_spec'))
                                   if not (getattr(mm, attr).entries
                                           and C.text(sl[getattr(mm, attr)][0].color_bitmap, sl))]
                        if missing:
                            out.append(('FAIL', '%s %s: opaque body material %r has diffuse but no %s layer; every '
                                        'sampled stock body material of its race carries diffuse + normal + '
                                        'specular, so diffuse-only renders flat beside stock - add normal/specular '
                                        'layers at stock size/format or declare MATERIAL_QUALITY_OK: %s :: <reason>'
                                        % (RULE, name, C.text(mm.name, sl), ' and '.join(missing), name)))
                if mm.layer_emis1.entries:
                    lay = sl[mm.layer_emis1][0]
                    if getattr(lay, 'color_channels', 0) == 1 and getattr(mm, 'blend_mode_emis1', 0) == 2:
                        out.append(('FAIL', '%s %s: emissive layer ARGB channels with ADD blend floods the mesh in '
                                    'emissive/team colour (solid-colour model in game); use RGB channels with ADD '
                                    'and alpha ~0, or an A-only mask with TEAMEMIS, as stock body materials do'
                                    % (RULE, name)))
    return out

def check_files(files, notes=''):
    selected = unit_models(files)
    if not selected:
        return [('PASS', RULE + ' no imported unit or building models to check')]
    tex = texture_findings(files, selected, notes) + material_findings(files, selected, notes)
    # The M3 file signature can be checked even when m3studio is not installed.
    invalid, readable = [], []
    for name, data in selected:
        raw = data if isinstance(data, bytes) else data.encode('utf-8')
        if raw[:4] in (b'43DM', b'33DM'):
            readable.append((name, data))
        else:
            invalid.append(('FAIL', '%s %s: cannot read model: missing M3 file signature; export the model again' % (RULE, name)))
    if invalid:
        if not readable:
            return tex + invalid
        selected = readable
    studio = C.find_m3studio()
    if not studio:
        return tex + invalid + [('WARN', '%s %s: not checked because m3studio io_m3.py was not found; set M3STUDIO_DIR and rerun, '
                 'or run python3 tools/sc2model/portrait_check.py --unit on this file before delivery' % (RULE, n))
                for n, _ in selected]
    out = tex + list(invalid)
    with tempfile.TemporaryDirectory(prefix='unit_models_') as tmp:
        groups = {}
        names = {}
        for i, (name, data) in enumerate(selected):
            path = os.path.join(tmp, 'model_%d.m3' % i)
            with open(path, 'wb') as f:
                f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
            names[path] = name
            groups.setdefault(exceptions_for(name, notes), []).append(path)
        for exceptions, paths in groups.items():
            cmd = [sys.executable, CHECKER, '--unit', '--json', '--m3studio', studio]
            for e in exceptions:
                cmd.append('--allow-asymmetry=' + e)
            cmd += paths
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                data = json.loads(r.stdout)
                if not isinstance(data, list) or [d.get('file') for d in data] != paths:
                    raise ValueError('unexpected checker output')
            except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError) as ex:
                for p in paths:
                    out.append(('FAIL', '%s %s: unit-model check could not run: %s' % (RULE, names[p], ex)))
                continue
            failed = False
            for p, d in zip(paths, data):
                name = names[p]
                if 'error' in d:
                    failed = True
                    out.append(('FAIL', '%s %s: cannot read model: %s' % (RULE, name, d['error'])))
                    continue
                findings = [c for c in d.get('checks', []) if c.get('status') != 'PASS']
                for c in findings:
                    status = c.get('status')
                    msg = '%s %s: %s' % (c.get('rule'), name, c.get('message'))
                    if status == 'INFO':
                        out.append(('PASS', msg))
                    elif status in ('FAIL', 'WARN'):
                        failed = failed or status == 'FAIL'
                        out.append((status, msg))
                    else:
                        failed = True
                        out.append(('FAIL', 'unknown unit-model check status: ' + msg))
                if not any(c.get('status') in ('FAIL', 'WARN') for c in findings):
                    out.append(('PASS', '%s %s: unit-model checks passed (portrait_check.py --unit)' % (RULE, name)))
            if r.returncode and not failed:
                out.append(('FAIL', '%s unit-model check exited with %d: %s' % (RULE, r.returncode, r.stderr[-300:].strip())))
    return out


def notes_for(path, files):
    import checks_command_cards as CCC
    return CCC.notes_for(path, files)


def check_map(c):
    return check_files(c.files, notes_for(c.path, c.files))
