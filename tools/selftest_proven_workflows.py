#!/usr/bin/env python3
"""Selftests for readable previews, AI timeline simulation, combined Galaxy patches."""
import contextlib, copy, difflib, io, json, os, runpy, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOLS = os.path.join(ROOT, 'tools')
sys.path[:0] = [TOOLS, os.path.join(TOOLS, 'checks'), os.path.join(TOOLS, 'lib'), os.path.join(TOOLS, 'sc2model')]

from PIL import Image, ImageDraw
import render_sanity as R
import ai_attack_timeline as AI
import check_combined_galaxy as G


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode, **({} if isinstance(data, bytes) else {'encoding': 'utf-8', 'newline': ''})) as f:
        f.write(data)


def quiet(fn, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = fn(*args, **kwargs)
    return rc, out.getvalue()


def make_patch(rel, before, after):
    return ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                        fromfile='a/' + rel, tofile='b/' + rel, n=2))


BASE = ('void VSF_First () {\n'
        '    int a = 1;\n'
        '}\n\n'
        '// one\n// two\n// three\n// four\n// five\n// six\n\n'
        'void VSF_Second () {\n'
        '    int b = 2;\n'
        '}\n')


def run_tests(ok):
    def expect(name, failures, count=0, needle=''):
        passed = len(failures) == count and (count == 0 or any(needle in str(f) for f in failures))
        ok(passed, name + ('' if passed else ': ' + repr(failures)))

    with tempfile.TemporaryDirectory(prefix='proven_workflows_') as tmp:
        render_tests(tmp, ok, expect)
        ai_tests(tmp, ok, expect)
        galaxy_tests(tmp, ok, expect)


def render_tests(tmp, ok, expect):
    d = os.path.join(tmp, 'renders')
    os.makedirs(d)

    def save(name, im):
        p = os.path.join(d, name)
        im.save(p)
        return p

    def picture(bg, color):
        im = Image.new('RGBA', (160, 120), bg)
        ImageDraw.Draw(im).rectangle((40, 30, 120, 100), fill=color)
        return im

    good = save('good.png', picture((110, 110, 110, 255), (90, 40, 35, 255)))
    expect('GEN-RENDER-01 readable textured-looking model passes', R.check_file(good)[0])
    expect('GEN-RENDER-01 fully black frame fails', R.check_file(save('black.png', picture((0, 0, 0, 255), (1, 1, 1, 255))))[0], 1, 'near-black frame')
    expect('GEN-RENDER-01 near-black frame fails', R.check_file(save('near.png', picture((20, 20, 20, 255), (24, 24, 24, 255))))[0], 1, 'near-black frame')
    boundary = Image.new('RGB', (100, 100), (25, 0, 0))
    expect('GEN-RENDER-01 pixels just above the darkness threshold pass', R.check_file(save('boundary.png', boundary))[0])
    expect('GEN-RENDER-01 saturated blue model is not treated as black', R.check_file(save('blue.png', picture((0, 0, 0, 0), (0, 0, 255, 255))))[0])
    expect('GEN-RENDER-01 transparent background with readable model passes', R.check_file(save('trans.png', picture((0, 0, 0, 0), (120, 90, 70, 255))))[0])
    expect('GEN-RENDER-01 transparent background with black model fails', R.check_file(save('transblack.png', picture((200, 200, 200, 0), (0, 0, 0, 255))))[0], 1, 'near-black frame')
    expect('GEN-RENDER-01 completely transparent image fails', R.check_file(save('empty.png', Image.new('RGBA', (20, 20), (0, 0, 0, 0))))[0], 1, 'empty image')
    silhouette = save('silhouette.png', picture((120, 120, 120, 255), (0, 0, 0, 255)))
    expect('GEN-RENDER-01 black model on a bright uniform background fails', R.check_file(silhouette)[0], 1, 'near-black subject')

    mask = Image.new('L', (160, 120), 0)
    ImageDraw.Draw(mask).rectangle((40, 30, 120, 100), fill=255)
    mp = save('mask-model.png', mask)
    expect('GEN-RENDER-01 model mask passes for a readable model', R.check_paths([good], mp)[0])
    mixed = picture((120, 120, 120, 255), (0, 0, 0, 255))
    mixed.putpixel((0, 0), (0, 0, 0, 255))
    ImageDraw.Draw(mixed).line((0, 0, 159, 0), fill=(200, 20, 20, 255))
    mixedp = save('mixed.png', mixed)
    expect('GEN-RENDER-01 model mask detects a black model', R.check_paths([mixedp], mp)[0], 1, 'near-black frame')
    small = save('smallmask.png', Image.new('L', (10, 10), 255))
    expect('GEN-RENDER-01 mismatched mask fails', R.check_paths([good], small)[0], 1, 'mask size differs')

    seq = os.path.join(tmp, 'sequence')
    os.makedirs(seq)
    shutil.copy(good, os.path.join(seq, 'f_00000.png'))
    shutil.copy(os.path.join(d, 'black.png'), os.path.join(seq, 'f_00001.png'))
    expect('GEN-RENDER-01 one black frame fails the whole sequence', R.check_paths([seq])[0], 1, 'f_00001.png')
    empty = os.path.join(tmp, 'empty-dir')
    os.makedirs(empty)
    expect('GEN-RENDER-01 empty directory fails', R.check_paths([empty])[0], 1, 'contains no preview')
    corrupt = os.path.join(tmp, 'corrupt.png')
    write(corrupt, b'not an image')
    expect('GEN-RENDER-01 unreadable image fails', R.check_file(corrupt)[0], 1, 'cannot check preview')
    expect('GEN-RENDER-01 missing file fails', R.check_file(os.path.join(tmp, 'missing.png'))[0], 1, 'cannot check preview')

    gif = os.path.join(tmp, 'anim.gif')
    first = picture((110, 110, 110, 255), (90, 40, 35, 255))
    black = Image.new('RGBA', (160, 120), (0, 0, 0, 255))
    first.save(gif, save_all=True, append_images=[black], duration=100, loop=0)
    expect('GEN-RENDER-01 black frame in an animated image fails', R.check_file(gif)[0], 1, 'frame 1')

    if not shutil.which('ffmpeg'):
        ok(False, 'GEN-RENDER-01 ffmpeg is required for video selftests')
        return
    for label, folder, count in (('bad', seq, 1),):
        video = os.path.join(tmp, label + '.mp4')
        p = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-framerate', '5', '-i', os.path.join(folder, 'f_%05d.png'),
                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', video], capture_output=True, text=True)
        if p.returncode:
            ok(False, 'GEN-RENDER-01 could not create test video: ' + p.stderr)
        else:
            expect('GEN-RENDER-01 video with a black frame fails', R.check_file(video)[0], count, 'frame 1: near-black')
    video = os.path.join(tmp, 'good.mp4')
    p = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', good, '-frames:v', '3',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', video], capture_output=True, text=True)
    if p.returncode:
        ok(False, 'GEN-RENDER-01 could not create good test video: ' + p.stderr)
    else:
        bad, n = R.check_file(video)
        ok(not bad and n == 3, 'GEN-RENDER-01 readable video passes with all three frames' + ('' if not bad else ': ' + repr(bad)))
    rc, _ = quiet(R.main, [good])
    ok(rc == 0, 'GEN-RENDER-01 command exits 0 for a readable preview')
    rc, _ = quiet(R.main, [seq])
    ok(rc == 1, 'GEN-RENDER-01 command exits 1 for a black preview')
    with open(os.path.join(TOOLS, 'sc2model', 'preview_video.py'), encoding='utf-8') as f:
        src = f.read()
    ok('render_sanity.py' in src and src.index('render_sanity.py') < src.index('    vf = []'),
       'GEN-RENDER-01 preview video checks raw frames before adding captions')


ADAPTER = """
SCENARIOS = [{"name": "superior", "kind": "superior"}, {"name": "inferior", "kind": "inferior"}]
ANCHORS = ["int VSF_RetreatRatio = 13;"]

def create(scenario, source):
    return {"kind": scenario["kind"], "state": "gather"}

def step(state, t, dt):
    if t < 30:
        s = "gather"
    elif state["kind"] == "inferior" and t < 90:
        s = "retreat"
    else:
        s = "attack"
    return {"state": s, "targets_destroyed": 1 if state["kind"] == "superior" and t >= 300 else 0}
"""


def ai_tests(tmp, ok, expect):
    d = os.path.join(tmp, 'ai')
    script = os.path.join(d, 'AI.galaxy')
    adapter = os.path.join(d, 'adapter.py')
    write(script, 'int VSF_RetreatRatio = 13;\n')
    write(adapter, ADAPTER)
    trace = AI.simulate(adapter, [script])
    expect('GEN-AI-SIM-01 superior attack and justified inferior retreat pass', AI.evaluate(trace, [script]))

    def changed(fn):
        t = copy.deepcopy(trace)
        fn(t)
        return AI.evaluate(t, [script])

    def set_states(t, idx, lo, hi, state):
        for s in t['scenarios'][idx]['samples']:
            if lo <= s['t'] < hi:
                s['state'] = state

    expect('GEN-AI-SIM-01 superior army retreat fails', changed(lambda t: set_states(t, 0, 120, 150, 'retreat')), 1, 'superior army retreated 1')
    expect('GEN-AI-SIM-01 inferior army without retreat fails', changed(lambda t: set_states(t, 1, 30, 90, 'attack')), 1, 'never retreated')
    def no_target(t):
        for s in t['scenarios'][0]['samples']:
            s['targets_destroyed'] = 0
    expect('GEN-AI-SIM-01 superior army destroying nothing fails', changed(no_target), 1, 'destroyed no target')

    def stall(t):
        set_states(t, 0, 300, 606, 'gather')
    expect('GEN-AI-SIM-01 long gathering stall fails', changed(stall), 1, 'without attacking')

    def boundary(t):
        # Samples are 6 seconds apart: 120 seconds is the allowed boundary.
        set_states(t, 0, 300, 426, 'gather')
    expect('GEN-AI-SIM-01 non-attacking period of exactly 120 seconds passes', changed(boundary))
    expect('GEN-AI-SIM-01 missing inferior scenario fails', changed(lambda t: t['scenarios'].pop()), 1, 'missing inferior')
    expect('GEN-AI-SIM-01 missing superior scenario fails', changed(lambda t: t['scenarios'].pop(0)), 1, 'missing superior')

    def short(t):
        t['scenarios'][0]['duration'] = 300
        t['scenarios'][0]['samples'] = [s for s in t['scenarios'][0]['samples'] if s['t'] <= 300]
    expect('GEN-AI-SIM-01 timeline shorter than ten minutes fails', changed(short), 1, 'at least 600')
    expect('GEN-AI-SIM-01 truncated timeline fails', changed(lambda t: t['scenarios'][0]['samples'].pop()), 1, 'timeline ends')
    expect('GEN-AI-SIM-01 gap in timeline fails', changed(lambda t: t['scenarios'][0]['samples'].__delitem__(slice(10, 20))), 1, 'invalid time gap')
    expect('GEN-AI-SIM-01 unknown state fails', changed(lambda t: t['scenarios'][0]['samples'][5].update(state='unknown')), 1, 'invalid sample')
    expect('GEN-AI-SIM-01 malformed trace fails', AI.evaluate([]), 1, 'scenarios list')

    out = os.path.join(d, 'trace.json')
    rc, text = quiet(AI.main, ['--simulate', adapter, '--script', script, '--write-trace', out])
    ok(rc == 0 and os.path.isfile(out), 'GEN-AI-SIM-01 simulation command passes and writes a trace' + ('' if rc == 0 else ': ' + text))
    rc, text = quiet(AI.main, ['--trace', out, '--script', d]) if os.path.isfile(out) else (1, 'no trace')
    ok(rc == 0, 'GEN-AI-SIM-01 saved trace passes for unchanged scripts' + ('' if rc == 0 else ': ' + text))
    write(script, 'int VSF_RetreatRatio = 14;\n')
    rc, text = quiet(AI.main, ['--trace', out, '--script', script])
    ok(rc == 1 and 'does not match the current Galaxy scripts' in text, 'GEN-AI-SIM-01 stale trace fails')
    rc, text = quiet(AI.main, ['--simulate', adapter, '--script', script])
    ok(rc == 1 and 'out of date' in text, 'GEN-AI-SIM-01 adapter with outdated anchors fails')
    write(adapter, ADAPTER.replace('return {"state": s, "targets_destroyed": 1', 'return undefined and {"state": s, "targets_destroyed": 1'))
    write(script, 'int VSF_RetreatRatio = 13;\n')
    rc, text = quiet(AI.main, ['--simulate', adapter, '--script', script])
    ok(rc == 1 and 'cannot evaluate AI timeline' in text, 'GEN-AI-SIM-01 crashing simulation fails')


def galaxy_tests(tmp, ok, expect):
    d = os.path.join(tmp, 'galaxy')
    base = os.path.join(d, 'base')
    rel = 'Base.SC2Data/TriggerLibs/VSF_AI.galaxy'
    write(os.path.join(base, *rel.split('/')), BASE)
    write(os.path.join(base, 'MapScript.galaxy'), 'void VSF_MapInit () {\n}\n')

    def patch(name, after, path=rel, before=BASE):
        p = os.path.join(d, name + '.patch')
        write(p, make_patch(path, before, after))
        return p

    one = BASE.replace('int a = 1;', 'int a = 3;')
    two = BASE.replace('int b = 2;', 'int b = 4;')
    p1 = patch('one', one)
    p2 = patch('two', two)
    combined = os.path.join(d, 'combined')
    rc, text = quiet(G.main, [base, p1, p2, '--output', combined])
    good = False
    if rc == 0 and os.path.isdir(combined):
        with open(os.path.join(combined, *rel.split('/')), encoding='utf-8') as f:
            result = f.read()
        good = 'int a = 3;' in result and 'int b = 4;' in result
    ok(good and '2 Galaxy script(s)' in text, 'GEN-GALAXY-03 independent compatible patches compile together' + ('' if good else ': ' + text))
    with open(os.path.join(base, *rel.split('/')), encoding='utf-8') as f:
        ok(f.read() == BASE, 'GEN-GALAXY-03 base source remains unchanged')

    # Each patch is valid alone, but together they define the same function twice.
    a = patch('add_a', BASE.replace('void VSF_First () {', 'void VSF_Duplicate () {\n}\n\nvoid VSF_First () {'))
    b = patch('add_b', BASE + '\nvoid VSF_Duplicate () {\n}\n')
    expect('GEN-GALAXY-03 first duplicate-producing patch compiles alone', G.run(base, [a])[0])
    expect('GEN-GALAXY-03 second duplicate-producing patch compiles alone', G.run(base, [b])[0])
    failed_out = os.path.join(d, 'failed-output')
    rc, text = quiet(G.main, [base, a, b, '--output', failed_out])
    ok(rc == 1 and 'VSF_Duplicate' in text and not os.path.exists(failed_out),
       'GEN-GALAXY-03 combination of individually valid patches fails and writes no output' + ('' if rc == 1 else ': ' + text))

    conflict = patch('conflict', BASE.replace('int a = 1;', 'int a = 9;'))
    expect('GEN-GALAXY-03 conflicting patches fail', G.run(base, [p1, conflict])[0], 1, 'does not apply')
    syntax = patch('syntax', BASE.replace('int b = 2;', 'int b = ;'))
    expect('GEN-GALAXY-03 Galaxy syntax error fails', G.run(base, [p1, syntax])[0], 1, 'VSF_AI.galaxy')
    second = 'void VSF_MapInit () {\n}\n'
    m1 = patch('map', 'void VSF_MapInit () {\n    TriggerCreate("VSF_Missing");\n}\n', path='MapScript.galaxy', before=second)
    expect('GEN-GALAXY-03 error in another script fails', G.run(base, [p1, m1])[0], 1, 'MapScript.galaxy')
    expect('GEN-GALAXY-03 repeated patch fails', G.run(base, [p1, p1])[0], 1, 'more than once')
    expect('GEN-GALAXY-03 existing output is not overwritten', G.run(base, [p1], output=combined)[0], 1, 'output already exists')
    empty = os.path.join(d, 'empty.patch')
    write(empty, '')
    expect('GEN-GALAXY-03 empty patch fails', G.run(base, [empty])[0], 1, 'empty patch')
    unsafe = os.path.join(d, 'unsafe.patch')
    write(unsafe, make_patch('../outside.galaxy', 'a\n', 'b\n'))
    expect('GEN-GALAXY-03 patch leaving the source tree fails', G.run(base, [unsafe])[0], 1, 'leaves the source tree')
    nogalaxy = os.path.join(d, 'nogalaxy')
    write(os.path.join(nogalaxy, 'readme.txt'), 'old\n')
    textpatch = patch('text', 'new\n', path='readme.txt', before='old\n')
    expect('GEN-GALAXY-03 source without Galaxy scripts fails', G.run(nogalaxy, [textpatch])[0], 1, 'no Galaxy scripts')

    old = os.environ.get('VSF_PLAXTONY')
    try:
        os.environ['VSF_PLAXTONY'] = os.path.join(d, 'no-compiler')
        expect('GEN-GALAXY-03 missing compiler fails', G.run(base, [p1])[0], 1, 'Galaxy checker not installed')
    finally:
        if old is None:
            os.environ.pop('VSF_PLAXTONY', None)
        else:
            os.environ['VSF_PLAXTONY'] = old


if __name__ == '__main__':
    results = []

    def show(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m, flush=True)

    run_tests(show)
    print('%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
