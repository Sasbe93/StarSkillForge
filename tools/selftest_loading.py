"""Loading screen mutation tests and build-helper tests (GEN-LOADING-01)."""
import hashlib, io, json, os, shutil, struct, sys, tempfile, types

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

    def artwork(override='absent', tamper=False):
        def fn():
            change_image()
            ip = os.path.join(c, *L.ARCHIVE_PATH.split('\\'))
            with open(ip, 'rb') as f: data = f.read()
            mp = os.path.join(c, 'StarSkillForge', 'manifest.json')
            with open(mp, encoding='utf-8') as f: d = json.load(f)
            rec = dict(path=L.ARCHIVE_PATH, source='custom', size=[512, 256], sha256=hashlib.sha256(data).hexdigest())
            if override != 'absent': rec['override'] = override
            d['loading_screen'] = rec
            with open(mp, 'w', encoding='utf-8') as f: json.dump(d, f)
            if tamper:
                im = Image.new('RGB', (512, 256), (80, 200, 20))
                ImageDraw.Draw(im).rectangle((0, 0, 255, 255), fill=(20, 20, 200))
                with open(ip, 'wb') as f: f.write(L.encode_dds(im))
        return fn

    out['ladder loading screen artwork has no override'] = ('loading_screen', artwork())
    out['ladder loading screen override has no reason'] = ('loading_screen', artwork({'source': 'custom', 'reason': ' '}))
    out['ladder loading screen override has an invalid source'] = ('loading_screen', artwork({'source': 'other', 'reason': 'Mod artwork.'}))
    out['ladder loading screen override source differs'] = ('loading_screen', artwork({'source': 'composed', 'reason': 'Mod artwork.'}))
    out['ladder loading screen override image was changed'] = (
        'loading_screen', artwork({'source': 'custom', 'reason': 'Mod artwork.'}, tamper=True))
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

        try:
            mk = next(d + 'manifest.json' for d in reader.FORGE_DIRS if d + 'manifest.json' in ladder)

            def edit_manifest(files, fn):
                out = dict(files)
                meta = json.loads(out[mk]); fn(meta)
                out[mk] = json.dumps(meta).encode()
                return out

            reason = 'This melee map is part of a mod and uses the mod artwork.'
            for name, base in (('ladder', ladder), ('mission', mission)):
                for source in ('composed', 'custom'):
                    f = dict(base)
                    L.apply(f, image=custom if source == 'custom' else None, size=(512, 256),
                            override=dict(source=source, reason=reason))
                    rec = json.loads(f[mk])['loading_screen']
                    good, res = passed(f)
                    ok(good and rec.get('source') == source and rec.get('override') == dict(source=source, reason=reason)
                       and json.loads(f[mk]).get('kind') == json.loads(base[mk]).get('kind'),
                       '%s map accepts an explicit %s loading-screen override %s' % (name, source, res))
                    blank = dict(f)
                    blank[L.ARCHIVE_PATH] = L.encode_dds(Image.new('RGB', (512, 256), (10, 10, 10)))
                    bh = hashlib.sha256(blank[L.ARCHIVE_PATH]).hexdigest()
                    blank = edit_manifest(blank, lambda m: m['loading_screen'].update(sha256=bh))
                    ok(not passed(blank)[0], '%s %s override does not allow a blank loading image' % (name, source))
                    if name == 'ladder':
                        none = edit_manifest(f, lambda m: m['loading_screen'].pop('override'))
                        ok(not passed(none)[0], 'ladder %s loading image without an override fails' % source)
                        for bad in (None, True, {}, {'source': source}, {'source': source, 'reason': ''},
                                    {'source': source, 'reason': 3}, {'source': 'minimap', 'reason': reason},
                                    {'source': ['custom'], 'reason': reason}):
                            changed = edit_manifest(f, lambda m, bad=bad: m['loading_screen'].update(override=bad))
                            try:
                                res = result(changed)
                                failed = any(st == 'FAIL' for st, _ in res)
                            except Exception as e:
                                failed = False; print('  crash: %r' % e)
                            ok(failed, 'ladder loading screen fails on invalid override %r' % (bad,))
                        L.apply(f, size=(512, 256))
                        rec = json.loads(f[mk])['loading_screen']
                        good, res = passed(f)
                        ok(good and rec['source'] == 'minimap' and 'override' not in rec,
                           'reapplying without an override restores the ladder minimap %s' % res)
            good, res = passed(ladder)
            ok(good and json.loads(ladder[mk])['loading_screen']['source'] == 'minimap',
               'default ladder loading screen shows its own minimap without an override %s' % res)
            for name, (chk, _) in ladder_mutations(lcomp).items():
                if 'override' not in name: continue
                d = os.path.join(tmp, 'ladder_override_mutation')
                shutil.rmtree(d, ignore_errors=True); shutil.copytree(lcomp, d)
                ladder_mutations(d)[name][1]()
                try:
                    res = K.REGISTRY[chk]['fn'](K.Ctx(d))
                    failed = any(st == 'FAIL' for st, _ in res)
                except Exception as e:
                    failed = False; print('  crash: %r' % e)
                ok(failed, 'ladder loading screen reports a failure without crashing on "%s"' % name)
        except Exception as e:
            ok(False, 'loading screen override checks: %r' % e)

        try:
            from sc2forge import mpq
            with open(os.path.join(ROOT, 'docs', 'api.md'), encoding='utf-8') as f:
                doc = f.read()
            fence = chr(96) * 3
            snippets = [b.split(fence, 1)[0] for b in doc.split(fence + 'python\n')[1:]
                        if "from sc2forge import loading_screen, mpq, reader" in b.split(fence, 1)[0]]
            assert len(snippets) == 1, 'expected one existing-archive example in docs/api.md'
            storm = reader._stormlib()
            writers = [False] + ([True] if storm is not None else [])
            for n, use_storm in enumerate(writers):
                adir = os.path.join(tmp, 'archive_%d' % n)
                source = os.path.join(adir, 'output', 'MyMap', 'MyMap.SC2Map')
                target = os.path.join(adir, 'output', 'MyMap', 'MyMap_WithLoadingScreen.SC2Map')
                os.makedirs(os.path.dirname(source))
                initial = {k: v for k, v in mission.items() if k not in L.ARCHIVE_METADATA}
                mpq.write(source, initial, prefer_stormlib=use_storm)
                with open(source, 'rb') as f: before = f.read()
                orig_read, orig_write = reader.read_map, mpq.write

                def read_with_metadata(path):
                    m = orig_read(path)
                    if storm is not None and use_storm:
                        m = reader.Map(reader._read_storm(storm, os.fspath(path)), m.path)
                    else:
                        m.files.setdefault('(listfile)', ('\r\n'.join(sorted(m.files)) + '\r\n').encode())
                        m.files.setdefault('(attributes)', b'stale attributes')
                    return m

                observed = read_with_metadata(source).files
                has_metadata = all(k in observed for k in L.ARCHIVE_METADATA)
                direct = dict(observed)
                L.apply(direct, size=(512, 256))
                ok(has_metadata and not any(k in direct for k in L.ARCHIVE_METADATA),
                   'loading screen helper removes stale MPQ bookkeeping files (StormLib=%s)' % use_storm)

                old_cwd = os.getcwd()

                def write_selected(path, files, prefer_stormlib=True):
                    return orig_write(path, files, prefer_stormlib=use_storm)

                reader.read_map = read_with_metadata
                mpq.write = write_selected
                try:
                    os.chdir(adir)
                    exec(compile(snippets[0], 'docs/api.md', 'exec'), {'__name__': '__main__'})
                    with open(target, 'rb') as f: first_output = f.read()
                    refused = False
                    try:
                        exec(compile(snippets[0], 'docs/api.md', 'exec'), {'__name__': '__main__'})
                    except FileExistsError:
                        refused = True
                    same = snippets[0].replace('output/MyMap/MyMap_WithLoadingScreen.SC2Map', 'output/MyMap/MyMap.SC2Map')
                    refused_same = False
                    try:
                        exec(compile(same, 'docs/api.md', 'exec'), {'__name__': '__main__'})
                    except FileExistsError:
                        refused_same = True
                finally:
                    os.chdir(old_cwd)
                    reader.read_map, mpq.write = orig_read, orig_write

                with open(source, 'rb') as f: after = f.read()
                with open(target, 'rb') as f: target_after = f.read()
                written = reader._read_storm(storm, target) if use_storm else reader.read_map(target).files
                listing = set(written.get('(listfile)', b'').decode().splitlines())
                good, res = passed(reader.read_map(target).files)
                unchanged = all(written.get(k) == v for k, v in initial.items()
                                if k not in (L.ARCHIVE_PATH, 'MapInfo', L.STRINGS_PATH)
                                and not k.endswith('manifest.json'))
                ok(before == after and refused and refused_same and first_output == target_after,
                   'documented loading-screen example writes a new archive and never overwrites an existing one (StormLib=%s)' % use_storm)
                bookkeeping = ((use_storm and '(attributes)' in written and '(listfile)' in written
                                and written['(attributes)'] != observed.get('(attributes)'))
                               or (not use_storm and '(attributes)' not in written))
                listed = all(k in listing for k in written if k not in L.ARCHIVE_METADATA) if (use_storm or listing) else True
                ok(good and unchanged and L.ARCHIVE_PATH in written and bookkeeping and listed,
                   'documented loading-screen example regenerates archive bookkeeping and keeps other files (StormLib=%s) %s' % (use_storm, res))
        except Exception as e:
            ok(False, 'loading screen for an existing archive: %r' % e)

        def rejected(label, fn):
            try: fn()
            except (ValueError, FileNotFoundError): ok(True, label); return
            ok(False, label)

        rejected('loading screen helper refuses unrelated artwork on a ladder map', lambda: L.apply(dict(ladder), image=custom, kind='ladder'))
        rejected('loading screen helper refuses an override without a reason',
                 lambda: L.apply(dict(ladder), image=custom, override={'source': 'custom', 'reason': ''}))
        rejected('loading screen helper refuses a custom override without an image',
                 lambda: L.apply(dict(ladder), override={'source': 'custom', 'reason': 'Mod artwork.'}))
        rejected('loading screen helper refuses a composed override with an image',
                 lambda: L.apply(dict(ladder), image=custom, override={'source': 'composed', 'reason': 'Mod artwork.'}))
        rejected('loading screen helper refuses an override that cannot be recorded',
                 lambda: L.apply({k: v for k, v in ladder.items() if k not in [d + 'manifest.json' for d in reader.FORGE_DIRS]},
                                 image=custom, override={'source': 'custom', 'reason': 'Mod artwork.'}))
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
