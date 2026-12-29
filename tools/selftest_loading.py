"""Loading screen mutation tests and build-helper tests (GEN-LOADING-01)."""
import io, json, os, shutil, struct, sys, tempfile, types

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for _p in ('tools', os.path.join('tools', 'checks'), os.path.join('tools', 'lib')):
    if os.path.join(ROOT, _p) not in sys.path: sys.path.insert(0, os.path.join(ROOT, _p))


def mutations(c, sub=None, rewrite=None):
    from sc2forge import mapinfo, loading_screen as L

    def path(name): return os.path.join(c, *name.split('\\'))

    def read(name):
        with open(path(name), 'rb') as f: return f.read()

    def write(name, data):
        with open(path(name), 'wb') as f: f.write(data)

    def info(**kw):
        mi = mapinfo.parse(read('MapInfo')); mi.update(kw); write('MapInfo', mapinfo.write(mi))

    def image():
        return mapinfo.parse(read('MapInfo'))['loading_image']

    def edit_image(fn):
        name = image(); d = bytearray(read(name)); write(name, bytes(fn(d)))

    def set_bytes(offset, value):
        def fn(d):
            d[offset:offset + len(value)] = value
            return d
        edit_image(fn)

    def encoded(color=None, size=(512, 256)):
        from PIL import Image, ImageDraw
        im = Image.new('RGB', size, color or (20, 30, 40))
        if color is None:
            ImageDraw.Draw(im).rectangle((0, 0, size[0] // 2, size[1]), fill=(220, 60, 40))
        return L.encode_dds(im)

    def strings(**changes):
        d = path(L.STRINGS_PATH)
        with open(d, encoding='utf-8') as f: lines = f.read().splitlines()
        keys = {'LoadingScreen/' + k: v for k, v in changes.items()}
        lines = [ln for ln in lines if ln.split('=', 1)[0] not in keys]
        lines += ['%s=%s' % (k, v) for k, v in keys.items() if v is not None]
        with open(d, 'w', encoding='utf-8') as f: f.write('\n'.join(lines) + '\n')

    def duplicate():
        with open(path(L.STRINGS_PATH), 'a', encoding='utf-8') as f: f.write('LoadingScreen/Title=Second title\n')

    return {
        'loading screen uses the default melee screen': ('loading_screen', lambda: info(loading_type=0)),
        'loading screen has no image path': ('loading_screen', lambda: info(loading_image='')),
        'loading screen image missing from archive': ('loading_screen', lambda: os.remove(path(image()))),
        'loading screen DDS header truncated': ('loading_screen', lambda: edit_image(lambda d: d[:40])),
        'loading screen image has wrong magic': ('loading_screen', lambda: set_bytes(0, b'PNG ')),
        'loading screen DDS header size invalid': ('loading_screen', lambda: set_bytes(4, struct.pack('<I', 0))),
        'loading screen image narrower than 512 px': ('loading_screen', lambda: write(image(), encoded(size=(256, 256)))),
        'loading screen image lower than 256 px': ('loading_screen', lambda: write(image(), encoded(size=(512, 128)))),
        'loading screen image is not DXT1': ('loading_screen', lambda: set_bytes(84, b'DXT5')),
        'loading screen DDS pixel data truncated': ('loading_screen', lambda: edit_image(lambda d: d[:-64])),
        'loading screen image is blank': ('loading_screen', lambda: write(image(), encoded(color=(0, 0, 0)))),
        'loading screen image is stretched': ('loading_screen', lambda: info(loading_scale=2)),
        'loading screen image path leaves the archive layout': ('loading_screen', lambda: info(loading_image=r'Assets\Textures\..\loading.dds')),
        'loading screen has no title': ('loading_screen', lambda: strings(Title=None)),
        'loading screen has no tip': ('loading_screen', lambda: strings(Tip=None)),
        'loading screen title is too long': ('loading_screen', lambda: strings(Title='A very long loading screen title ' * 3)),
        'loading screen tip is too long': ('loading_screen', lambda: strings(Tip='Gather resources and expand. ' * 12)),
        'loading screen body has too many lines': ('loading_screen', lambda: strings(TextBody='<n/>'.join(['Line'] * 6))),
        'loading screen text is duplicated': ('loading_screen', duplicate),
        'loading screen text area is empty': ('loading_screen', lambda: info(loading_text=[-1, 0, 0, 0, 600])),
    }


def ladder_mutations(c):
    from sc2forge import mapinfo, loading_screen as L
    from PIL import Image, ImageDraw

    def change_image():
        p = os.path.join(c, *L.ARCHIVE_PATH.split('\\'))
        im = Image.new('RGB', (512, 256), (10, 20, 80))
        ImageDraw.Draw(im).rectangle((0, 0, 255, 255), fill=(240, 220, 30))
        with open(p, 'wb') as f: f.write(L.encode_dds(im))

    def change_unrecorded():
        change_image()
        p = os.path.join(c, 'StarSkillForge', 'manifest.json')
        with open(p, encoding='utf-8') as f: d = json.load(f)
        d.pop('loading_screen', None)
        with open(p, 'w', encoding='utf-8') as f: json.dump(d, f)

    def change_terrain():
        # Move the playable area shown on the minimap: the embedded image is then stale.
        p = os.path.join(c, 'MapInfo')
        with open(p, 'rb') as f: mi = mapinfo.parse(f.read())
        L0, B, R, T = mi['playable']
        mi['playable'] = [L0, B, L0 + (R - L0) // 2, T]
        with open(p, 'wb') as f: f.write(mapinfo.write(mi))
        mp = os.path.join(c, 'StarSkillForge', 'manifest.json')
        with open(mp, encoding='utf-8') as f: d = json.load(f)
        d.pop('loading_screen', None)
        with open(mp, 'w', encoding='utf-8') as f: json.dump(d, f)

    base = mutations(c)
    out = {name: base[name] for name in ('loading screen uses the default melee screen', 'loading screen image missing from archive')}
    out['ladder loading screen shows another image'] = ('loading_screen', change_image)
    out['unrecorded ladder loading screen shows another image'] = ('loading_screen', change_unrecorded)
    out['ladder loading screen is stale after map change'] = ('loading_screen', change_terrain)
    return out


def run_tests(ok, comp, lcomp):
    import checks as K
    import run_all
    from PIL import Image, ImageDraw
    from sc2forge import reader, mapinfo, loading_screen as L

    def ctx(files):
        files = dict(files); m = reader.Map(files)
        mf = reader.forge_file(files, 'manifest.json')
        meta = json.loads(mf) if mf else {}
        return types.SimpleNamespace(files=files, map=m, mi=m.mapinfo(), manifest=meta, kind=meta.get('kind', 'mission'))

    def result(files):
        return K.REGISTRY['loading_screen']['fn'](ctx(files))

    def passed(files):
        res = result(files)
        return all(s == 'PASS' for s, _ in res), res

    mission = reader.read_map(comp).files
    ladder = reader.read_map(lcomp).files
    tmp = tempfile.mkdtemp(prefix='ssf_loading_')
    try:
        custom = os.path.join(tmp, 'custom.png')
        im = Image.new('RGB', (800, 600), (30, 60, 120))
        ImageDraw.Draw(im).ellipse((200, 100, 600, 500), fill=(230, 180, 60))
        im.save(custom)

        for name, files, kind in (('mission', mission, 'mission'), ('ladder', ladder, 'ladder')):
            mi = mapinfo.parse(files['MapInfo'])
            data = files.get(mi['loading_image'], b'')
            with Image.open(io.BytesIO(data)) as decoded:
                size = decoded.size
            ok(mi['loading_type'] == 1 and mi['loading_scale'] == 1 and size == (1920, 1080) and data[84:88] == b'DXT1',
               '%s build embeds a 1920x1080 DXT1 loading screen with keep-aspect scaling' % name)

        files = dict(mission)
        try:
            out = L.apply(files, image=custom, kind='campaign', title='Northern Crossing', tip='Hold the bridge.',
                          body='The convoy waits on the far bank.\nGather your forces first.', restart_tip='Use the western ramp.')
            gs = L._parse_strings(files[L.STRINGS_PATH])
            good, res = passed(files)
            ok(good and out in files and gs.get('LoadingScreen/Title') == 'Northern Crossing'
               and gs.get('LoadingScreen/Tip') == 'Hold the bridge.'
               and '<n/>' in gs.get('LoadingScreen/TextBody', '')
               and gs.get('LoadingScreen/TipRestart') == 'Use the western ramp.'
               and gs.get('DocInfo/Name') == L._parse_strings(mission[L.STRINGS_PATH]).get('DocInfo/Name'),
               'custom loading image and all loading texts are written; other strings are preserved %s' % res)
            L.apply(files, image=custom, title='Northern Crossing', fit='cover', size=(1024, 512))
            good, res = passed(files)
            ok(good and struct.unpack_from('<2I', files[L.ARCHIVE_PATH], 12) == (512, 1024),
               'reapplying the loading screen replaces its own image at a power-of-two size %s' % res)
        except Exception as e:
            ok(False, 'custom loading screen helper works: %r' % e)

        for size in ((512, 256), (1024, 1024)):
            try:
                f = dict(ladder); L.apply(f, kind='ladder', size=size)
                good, res = passed(f)
                ok(good, 'ladder loading screen passes at %dx%d %s' % (size + (res,)))
            except Exception as e:
                ok(False, 'ladder loading screen at %dx%d: %r' % (size + (e,)))

        def rejected(label, fn):
            try: fn()
            except (ValueError, FileNotFoundError): ok(True, label); return
            ok(False, label)

        rejected('loading screen helper refuses unrelated artwork on a ladder map', lambda: L.apply(dict(ladder), image=custom, kind='ladder'))
        rejected('loading screen helper refuses overlong text', lambda: L.apply(dict(mission), title='Long title ' * 10))
        rejected('loading screen helper refuses a missing custom image', lambda: L.apply(dict(mission), image=os.path.join(tmp, 'missing.png')))
        rejected('loading screen helper refuses an undersized custom image', lambda: L.apply(dict(mission), image=Image.new('RGB', (256, 256))))

        # Every mutation must be a reported failure of the check, not a crash treated as a failure.
        for name, (chk, _) in mutations(comp).items():
            d = os.path.join(tmp, 'mutation')
            shutil.rmtree(d, ignore_errors=True); shutil.copytree(comp, d)
            mutations(d)[name][1]()
            try:
                res = K.REGISTRY[chk]['fn'](K.Ctx(d))
                failed = any(s == 'FAIL' for s, _ in res)
            except Exception as e:
                failed = False; print('  crash: %r' % e)
            ok(failed, 'loading screen reports a failure without crashing on "%s"' % name)

        d = os.path.join(tmp, 'gate')
        shutil.copytree(comp, d)
        mutations(d)['loading screen uses the default melee screen'][1]()
        rows = run_all.run(d, ('map',))
        ok(any(r['check'] == 'loading_screen' and r['status'] == 'FAIL' for r in rows),
           'run_all blocks a map without a custom loading screen')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
