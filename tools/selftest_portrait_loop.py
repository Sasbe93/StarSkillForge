#!/usr/bin/env python3
"""Selftests for portrait idle loop checks (GEN-PORTRAIT-36..39), using synthetic videos."""
import contextlib, hashlib, io, json, os, shutil, subprocess, sys, tempfile

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, os.path.join(TOOLS, 'sc2model'))
import portrait_loop_check as P


def frame(x=12, width=48, shift=0):
    im = Image.new('RGB', (160, 240), (70, 70, 70))
    ImageDraw.Draw(im).rectangle((x, 80, x + width - 1, 159), fill=(210, 160, 120))
    a = np.asarray(im).astype(np.int16)
    return np.clip(a + shift, 0, 255).astype(np.uint8)


def loop(width=48):
    xs = [12, 20, 28, 36, 44, 52, 60, 52, 44, 36, 28, 20, 12]
    return [frame(x, width) for x in xs]


def write_video(path, frames, audio=0, cover=None):
    h, w = frames[0].shape[:2]
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (w, h),
           '-r', '12', '-i', 'pipe:0']
    for n in range(audio):
        cmd += ['-f', 'lavfi', '-i', 'sine=frequency=%d:duration=%f' % (440 + 110 * n, len(frames) / 12.0)]
    if cover:
        cmd += ['-i', cover]
    cmd += ['-map', '0:v:0']
    for n in range(audio):
        cmd += ['-map', '%d:a:0' % (n + 1)]
    cmd += ['-c:v', 'libx264rgb', '-crf', '0', '-preset', 'ultrafast']
    if audio:
        cmd += ['-c:a', 'aac']
    if cover:
        cmd += ['-map', '%d:v:0' % (audio + 1), '-c:%d' % (audio + 1), 'copy',
                '-disposition:%d' % (audio + 1), 'attached_pic']
    cmd += [path]
    p = subprocess.run(cmd, input=b''.join(f.tobytes() for f in frames), capture_output=True)
    if p.returncode:
        raise RuntimeError('could not create test video: ' + p.stderr.decode('utf-8', 'replace'))
    return path


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = P.main(list(args))
    return rc, out.getvalue()


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def run_tests(ok):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        ok(False, 'GEN-PORTRAIT-36 ffmpeg and ffprobe are required for portrait loop selftests')
        return

    def expect(name, fn, expected):
        try:
            report = fn()
            actual = [f['status'] + ' ' + f['rule'] + ' ' + f['message'] for f in report['findings']]
            passed = len(actual) == len(expected) and all(a.startswith(e.split('|')[0]) and e.split('|')[1] in a
                                                          for a, e in zip(actual, expected))
            ok(passed, name + ('' if passed else ': ' + repr(actual)))
            return report
        except Exception as e:
            ok(False, name + ': unexpected error ' + repr(e))
            return None

    try:
        with tempfile.TemporaryDirectory(prefix='portrait_loop_') as tmp:
            p = lambda name: os.path.join(tmp, name)
            frames = loop()
            good = write_video(p('good.mp4'), frames)
            still = p('still.png')
            Image.fromarray(frames[0]).save(still)
            report_dir = p('report')
            r = expect('GEN-PORTRAIT-36 silent seamless moving loop passes', lambda: P.analyse(good, still, report_dir), [])
            if r:
                ok(r['frames'] == 13 and abs(r['fps'] - 12) < 0.001 and r['loop_seam']['mean_abs'] == 0,
                   'GEN-PORTRAIT-36 exact frame count, frame rate and matching endpoints')
                ok([s['frame'] for s in r['samples']] == [0, 6, 12],
                   'GEN-PORTRAIT-37 samples include the start, middle and actual last frame')
                # 48 of 160 columns move completely to a non-overlapping position: old and new area both change.
                expected_changed = 100.0 * (96 * 80) / (160 * 240)
                ok(r['peak_motion']['frame'] == 6 and abs(r['peak_motion']['changed_percent'] - expected_changed) < 0.001,
                   'GEN-PORTRAIT-37 peak motion measures the changed pixel share')
                files = sorted(os.listdir(report_dir)) if os.path.isdir(report_dir) else []
                ok(files == ['contact_sheet.png', 'diff_loop.png', 'diff_max.png', 'report.json'],
                   'GEN-PORTRAIT-37 report writes measurements, difference images and contact sheet')
                if 'report.json' in files:
                    with open(os.path.join(report_dir, 'report.json'), encoding='utf-8') as f:
                        saved = json.load(f)
                    mx = np.asarray(Image.open(os.path.join(report_dir, 'diff_max.png')))
                    seam = np.asarray(Image.open(os.path.join(report_dir, 'diff_loop.png')))
                    ok(saved['frames'] == 13 and int(mx.max()) == 255 and int(seam.max()) == 0,
                       'GEN-PORTRAIT-37 saved difference images show motion and a closed loop')
                else:
                    ok(False, 'GEN-PORTRAIT-37 saved report is missing')

            resized = p('resized.png')
            Image.fromarray(frames[0]).resize((320, 480), Image.Resampling.NEAREST).save(resized)
            expect('GEN-PORTRAIT-36 higher-resolution approved still of the same aspect ratio passes', lambda: P.analyse(good, resized), [])

            # Boundary values are expressed against literal numbers so changing a limit breaks this test.
            base = np.full((20, 20, 3), 100, dtype=np.uint8)
            d = P.difference(base, base + 8)
            ok(d == {'mean_abs': 8.0, 'changed_percent': 0.0, 'max_abs': 8}, 'GEN-PORTRAIT-36 mean absolute difference uses 8-bit RGB')
            ok(P.difference(base, base + 30)['changed_percent'] == 0.0 and P.difference(base, base + 31)['changed_percent'] == 100.0,
               'GEN-PORTRAIT-37 only channel changes greater than 30 count as changed pixels')

            seam8 = list(frames)
            seam8[-1] = frame(shift=8)
            # The whole frame changes by 8, below the per-pixel motion threshold.
            expect('GEN-PORTRAIT-36 loop seam of exactly 8 passes', lambda: P.analyse(write_video(p('seam8.mp4'), seam8)), [])
            seam9 = list(frames)
            seam9[-1] = frame(shift=9)
            expect('GEN-PORTRAIT-36 loop seam above 8 fails', lambda: P.analyse(write_video(p('seam9.mp4'), seam9)),
                   ['FAIL GEN-PORTRAIT-36|loop seam', 'WARN GEN-PORTRAIT-38|colour drift', 'WARN GEN-PORTRAIT-38|possible flicker'])

            open_loop = write_video(p('open.mp4'), frames[:7])
            expect('GEN-PORTRAIT-36 clip ending away from its start fails', lambda: P.analyse(open_loop),
                   ['FAIL GEN-PORTRAIT-36|loop seam'])

            other = p('other.png')
            Image.fromarray(frame(60)).save(other)
            expect('GEN-PORTRAIT-36 matching endpoints that differ from the approved still fail', lambda: P.analyse(good, other),
                   ['FAIL GEN-PORTRAIT-36|first frame differs', 'FAIL GEN-PORTRAIT-36|last frame differs'])
            wide = p('wide.png')
            Image.new('RGB', (240, 160), (70, 70, 70)).save(wide)
            expect('GEN-PORTRAIT-36 approved still with another aspect ratio fails', lambda: P.analyse(good, wide),
                   ['FAIL GEN-PORTRAIT-36|different aspect ratio'])

            static = write_video(p('static.mp4'), [frame()] * 13)
            expect('GEN-PORTRAIT-37 static clip fails although its endpoints match', lambda: P.analyse(static),
                   ['FAIL GEN-PORTRAIT-37|no measurable motion'])

            noisy = [frame()] * 13
            noisy[1] = frame(shift=3)
            expect('GEN-PORTRAIT-37 small compression-like noise is not motion', lambda: P.analyse(write_video(p('noise.mp4'), noisy)),
                   ['FAIL GEN-PORTRAIT-37|no measurable motion'])

            low = write_video(p('low.mp4'), loop(width=8))
            expect('GEN-PORTRAIT-39 low-motion loop warns', lambda: P.analyse(low),
                   ['WARN GEN-PORTRAIT-39|offer a stronger-motion variant'])

            brief = [frame() for _ in range(13)]
            brief[3] = frame(60)
            rb = expect('GEN-PORTRAIT-37 motion between sampled timestamps is detected', lambda: P.analyse(write_video(p('brief.mp4'), brief)), [])
            ok(bool(rb) and rb['peak_motion']['frame'] == 3, 'GEN-PORTRAIT-37 peak identifies the unsampled moving frame')

            drift_frames = []
            for i, f in enumerate(frames):
                level = [0, 2, 4, 6, 8, 10, 12, 10, 8, 6, 4, 2, 0][i]
                drift_frames.append(np.clip(f.astype(np.int16) + level, 0, 255).astype(np.uint8))
            expect('GEN-PORTRAIT-38 gradual colour drift warns', lambda: P.analyse(write_video(p('drift.mp4'), drift_frames)),
                   ['WARN GEN-PORTRAIT-38|colour drift'])

            flash = list(frames)
            flash[3] = np.clip(frames[3].astype(np.int16) + 20, 0, 255).astype(np.uint8)
            expect('GEN-PORTRAIT-38 single-frame colour flash warns about drift and flicker', lambda: P.analyse(write_video(p('flash.mp4'), flash)),
                   ['WARN GEN-PORTRAIT-38|colour drift', 'WARN GEN-PORTRAIT-38|possible flicker'])

            audio = write_video(p('audio.mp4'), frames, audio=2, cover=still)
            rc, text = cli(audio, '--still', still)
            ok(rc == 1 and '2 audio stream(s)' in text and 'PORTRAIT LOOP FAIL' in text,
               'GEN-PORTRAIT-38 command fails for a clip with audio' + ('' if rc == 1 else ': ' + text))
            ra = expect('GEN-PORTRAIT-38 every audio stream is detected', lambda: P.analyse(audio),
                        ['FAIL GEN-PORTRAIT-38|2 audio stream(s)'])
            ok(bool(ra) and ra['frames'] == 13 and any(s['type'] == 'video' for s in ra['other_streams']),
               'GEN-PORTRAIT-38 attached cover image is not counted as an animation frame')

            before = digest(audio)
            silent = p('silent.mp4')
            rc, text = cli(audio, '--still', still, '--strip-audio', silent, '--json')
            stripped = json.loads(text) if rc == 0 else {}
            ok(rc == 0 and stripped.get('audio_streams') == 0 and stripped.get('findings') == [] and stripped.get('other_streams') == [],
               'GEN-PORTRAIT-38 stripping writes and checks a silent copy' + ('' if rc == 0 else ': ' + text))
            ok(digest(audio) == before, 'GEN-PORTRAIT-38 stripping leaves the original clip unchanged')
            if os.path.exists(silent):
                info = P.probe(silent)
                decoded = [f for _, f in P.decode(silent, info)]
                ok(len(decoded) == len(frames) and all(np.array_equal(a, b) for a, b in zip(decoded, frames)),
                   'GEN-PORTRAIT-38 stripping preserves every video frame')
                silent_before = digest(silent)
                rc, text = cli(audio, '--strip-audio', silent)
                ok(rc == 1 and 'output already exists' in text and digest(silent) == silent_before,
                   'GEN-PORTRAIT-38 stripping refuses to overwrite an existing file')
            else:
                ok(False, 'GEN-PORTRAIT-38 silent copy was not created')
            rc, text = cli(audio, '--strip-audio', audio)
            ok(rc == 1 and 'output already exists' in text and digest(audio) == before,
               'GEN-PORTRAIT-38 stripping refuses to overwrite the source')

            corrupt = p('corrupt.mp4')
            with open(corrupt, 'wb') as f:
                f.write(b'not a video')
            audio_only = p('audio_only.m4a')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=0.2',
                            '-c:a', 'aac', audio_only], check=True, capture_output=True)
            single = write_video(p('single.mp4'), [frame()])
            cases = [
                ('missing file', [p('missing.mp4')], 'file does not exist'),
                ('corrupt file', [corrupt], 'ffprobe failed'),
                ('audio-only file', [audio_only], 'no video stream'),
                ('single-frame video', [single], 'at least two decoded frames'),
                ('missing approved still', [good, '--still', p('missing.png')], 'cannot check portrait loop'),
                ('reused report directory', [good, '--report-dir', report_dir], 'report directory must be new or empty'),
            ]
            for name, args, needle in cases:
                rc, text = cli(*args)
                ok(rc == 1 and text.count('FAIL ') >= 1 and 'cannot check portrait loop' in text and needle in text,
                   'GEN-PORTRAIT-37 %s fails the check' % name + ('' if rc == 1 and needle in text else ': ' + text))

            original_which = P.shutil.which
            try:
                P.shutil.which = lambda *args, **kwargs: None
                rc, text = cli(good)
            finally:
                P.shutil.which = original_which
            ok(rc == 1 and 'ffmpeg and ffprobe are required' in text, 'GEN-PORTRAIT-37 missing video tools fail the check')

            proc = subprocess.run([sys.executable, os.path.join(TOOLS, 'sc2model', 'portrait_loop_check.py'),
                                   good, '--still', still], capture_output=True, text=True)
            ok(proc.returncode == 0 and 'PORTRAIT LOOP PASS (static only)' in proc.stdout and 'MANUAL' in proc.stdout,
               'GEN-PORTRAIT-36 command-line entry passes a valid loop and retains manual review' + ('' if proc.returncode == 0 else ': ' + proc.stdout + proc.stderr))
            proc = subprocess.run([sys.executable, os.path.join(TOOLS, 'sc2model', 'portrait_loop_check.py'), open_loop],
                                  capture_output=True, text=True)
            ok(proc.returncode == 1 and 'loop seam' in proc.stdout, 'GEN-PORTRAIT-36 command-line entry rejects an open loop')
    except Exception as e:
        ok(False, 'GEN-PORTRAIT-36..39 portrait loop selftest crashed: ' + repr(e))


if __name__ == '__main__':
    results = []

    def show(c, m):
        results.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + m, flush=True)

    run_tests(show)
    print('%d/%d passed' % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
