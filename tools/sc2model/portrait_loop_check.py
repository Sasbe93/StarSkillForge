#!/usr/bin/env python3
"""Measure portrait idle loops in any MP4: loop seam, motion, colour drift and audio streams (GEN-PORTRAIT-36..39)."""
import argparse, json, math, os, shutil, subprocess, sys, tempfile
from fractions import Fraction

import numpy as np
from PIL import Image, ImageDraw

# Screening thresholds for 8-bit RGB; not engine limits and not a guarantee for any source.
SEAM_MAX = 8.0
STILL_MAX = 8.0
PIXEL_CHANGE = 30
NO_MOTION_SHARE = 0.5
LOW_MOTION_SHARE = 10.0
COLOUR_DRIFT_WARN = 8.0
DIFF_GAIN = 4
IDS = 'GEN-PORTRAIT-36..39'


def need_tools():
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise RuntimeError('ffmpeg and ffprobe are required to check portrait videos')


def run(cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise ValueError('%s failed: %s' % (cmd[0], p.stderr.decode('utf-8', 'replace').strip()[-400:] or p.returncode))
    return p.stdout


def probe(path):
    need_tools()
    if not os.path.isfile(path):
        raise ValueError('file does not exist')
    data = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', os.path.abspath(path)]) or b'{}')
    streams = data.get('streams') or []
    video = [s for s in streams if s.get('codec_type') == 'video' and not (s.get('disposition') or {}).get('attached_pic')]
    if not video:
        raise ValueError('file contains no video stream')
    s = video[0]
    fps = Fraction(0)
    for key in ('avg_frame_rate', 'r_frame_rate'):
        try:
            fps = Fraction(s.get(key) or '0/1')
        except (ValueError, ZeroDivisionError):
            fps = Fraction(0)
        if fps > 0:
            break
    w, h = int(s.get('width') or 0), int(s.get('height') or 0)
    if w <= 0 or h <= 0 or fps <= 0:
        raise ValueError('video has no valid size or frame rate')
    return {
        'index': int(s['index']), 'width': w, 'height': h, 'fps': fps,
        'expected_frames': int(s['nb_frames']) if str(s.get('nb_frames', '')).isdigit() and int(s['nb_frames']) > 0 else None,
        'audio_streams': sum(1 for x in streams if x.get('codec_type') == 'audio'),
        'other_streams': [{'index': x.get('index'), 'type': x.get('codec_type')} for x in streams
                          if x.get('index') != s['index'] and x.get('codec_type') != 'audio'],
    }


def difference(a, b):
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return {
        'mean_abs': float(d.mean()),
        'changed_percent': float(100.0 * (d.max(axis=2) > PIXEL_CHANGE).mean()),
        'max_abs': int(d.max()),
    }


def decode(path, info):
    w, h = info['width'], info['height']
    size = w * h * 3
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-noautorotate', '-i', os.path.abspath(path),
                                 '-map', '0:%d' % info['index'], '-fps_mode', 'passthrough',
                                 '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                                stdout=subprocess.PIPE, stderr=err)
        try:
            i = 0
            while True:
                data = proc.stdout.read(size)
                if not data:
                    break
                if len(data) != size:
                    raise ValueError('incomplete decoded video frame %d' % i)
                yield i, np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
                i += 1
            rc = proc.wait()
            err.seek(0)
            message = err.read().decode('utf-8', 'replace').strip()
            if rc or message:
                raise ValueError('video decoding failed: ' + (message[-400:] or str(rc)))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.stdout.close()
            proc.wait()


def regions(a, b):
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean(axis=2)
    rows = []
    for part in np.array_split(d, min(3, d.shape[0]), axis=0):
        rows.append([round(float(cell.mean()), 3) for cell in np.array_split(part, min(3, d.shape[1]), axis=1)])
    return rows


def analyse(path, still=None, report_dir=None):
    info = probe(path)
    fps = float(info['fps'])
    if report_dir and os.path.exists(report_dir):
        if not os.path.isdir(report_dir) or os.listdir(report_dir):
            raise ValueError('report directory must be new or empty: ' + report_dir)
    step = max(1, int(round(fps / 2.0)))
    first = previous = last = peak_frame = None
    count = 0
    samples = {}
    peak = None
    peak_index = 0
    peak_changed = 0.0
    adjacent = []
    first_colour = None
    previous_colour = None
    drift = {'frame': 0, 'max_abs': 0.0, 'rgb': [0.0, 0.0, 0.0]}
    colour_jump = {'frame': 0, 'max_abs': 0.0}
    for i, frame in decode(path, info):
        count += 1
        colour = frame.mean(axis=(0, 1))
        if first is None:
            first = frame.copy()
            first_colour = colour
        d = difference(first, frame)
        sample = dict(d, frame=i, time=round(i / fps, 3))
        if i % step == 0:
            samples[i] = (sample, frame.copy() if report_dir else None)
        if i > 0:
            # Keep the whole-clip maximum, including frames between the reported timestamps.
            if d['changed_percent'] > peak_changed or peak is None:
                peak_index, peak_frame, peak = i, frame.copy(), sample
                peak_changed = d['changed_percent']
            adjacent.append(difference(previous, frame)['mean_abs'])
            delta = colour - first_colour
            if float(np.abs(delta).max()) > drift['max_abs']:
                drift = {'frame': i, 'max_abs': float(np.abs(delta).max()), 'rgb': [float(v) for v in delta]}
            jump = float(np.abs(colour - previous_colour).max())
            if jump > colour_jump['max_abs']:
                colour_jump = {'frame': i, 'max_abs': jump}
        previous = frame
        previous_colour = colour
    if count < 2:
        raise ValueError('video needs at least two decoded frames, found %d' % count)
    last = previous
    if info['expected_frames'] is not None and count != info['expected_frames']:
        raise ValueError('decoded %d frames but the video stream lists %d' % (count, info['expected_frames']))
    seam = difference(first, last)
    last_index = count - 1
    samples[last_index] = (dict(seam, frame=last_index, time=round(last_index / fps, 3)), last if report_dir else None)

    findings = []

    def add(status, rule, message):
        findings.append({'status': status, 'rule': rule, 'message': message})

    if seam['mean_abs'] > SEAM_MAX:
        add('FAIL', 'GEN-PORTRAIT-36', 'loop seam differs by %.3f/255 (limit %.1f); recreate or post-process the clip so both ends match the approved still' % (seam['mean_abs'], SEAM_MAX))

    still_result = None
    if still:
        with Image.open(still) as im:
            ref_image = im.convert('RGB')
        w, h = info['width'], info['height']
        if abs((ref_image.width / float(ref_image.height)) / (w / float(h)) - 1.0) > 0.02:
            add('FAIL', 'GEN-PORTRAIT-36', 'approved still has a different aspect ratio (%dx%d vs video %dx%d); recreate the loop or correct the framing so it matches the approved still' % (ref_image.width, ref_image.height, w, h))
        else:
            if ref_image.size != (w, h):
                ref_image = ref_image.resize((w, h), Image.Resampling.LANCZOS)
            ref = np.asarray(ref_image, dtype=np.uint8)
            # Rescaling and video compression change fine texture. Compare the overall image at a reduced
            # size as well, and keep the full-size measurement in the report.
            with Image.open(still) as im:
                original = im.convert('RGB')
            sw = min(48, w)
            sh = max(1, int(round(h * sw / float(w))))
            small_ref = np.asarray(original.resize((sw, sh), Image.Resampling.LANCZOS), dtype=np.uint8)
            still_result = {}
            for name, frame in (('first', first), ('last', last)):
                result = difference(ref, frame)
                small = np.asarray(Image.fromarray(frame).resize((sw, sh), Image.Resampling.LANCZOS), dtype=np.uint8)
                result['reduced_mean_abs'] = difference(small_ref, small)['mean_abs']
                still_result[name] = result
                value = result['reduced_mean_abs']
                if value > STILL_MAX:
                    add('FAIL', 'GEN-PORTRAIT-36', '%s frame differs from the approved still by %.3f/255 at reduced size (limit %.1f); recreate or post-process the clip so both ends match the approved still' % (name, value, STILL_MAX))

    if peak_changed < NO_MOTION_SHARE:
        add('FAIL', 'GEN-PORTRAIT-37', 'no measurable motion: at most %.2f%% of pixels change by more than %d/255; recreate the idle with visible motion' % (peak_changed, PIXEL_CHANGE))
    elif peak_changed < LOW_MOTION_SHARE:
        add('WARN', 'GEN-PORTRAIT-39', 'low motion: at most %.2f%% of pixels change by more than %d/255; the idle may be too static; offer a stronger-motion variant' % (peak_changed, PIXEL_CHANGE))

    if info['audio_streams']:
        add('FAIL', 'GEN-PORTRAIT-38', '%d audio stream(s) present; strip them into a separate portrait copy with --strip-audio' % info['audio_streams'])
    if drift['max_abs'] > COLOUR_DRIFT_WARN:
        add('WARN', 'GEN-PORTRAIT-38', 'colour drift: mean channel colour differs by up to %.2f/255 at frame %d; inspect the clip for colour changes' % (drift['max_abs'], drift['frame']))
    if colour_jump['max_abs'] > COLOUR_DRIFT_WARN:
        add('WARN', 'GEN-PORTRAIT-38', 'possible flicker: mean channel colour changes by %.2f/255 between frame %d and the previous frame; inspect consecutive frames' % (colour_jump['max_abs'], colour_jump['frame']))

    report = {
        'file': path,
        'width': info['width'], 'height': info['height'], 'fps': fps, 'frames': count,
        'audio_streams': info['audio_streams'], 'other_streams': info['other_streams'],
        'loop_seam': seam, 'approved_still': still_result,
        'samples': [samples[i][0] for i in sorted(samples)],
        'peak_motion': peak, 'peak_motion_regions': regions(first, peak_frame),
        'adjacent_mean_abs': {'median': float(np.median(adjacent)), 'max': float(max(adjacent)), 'max_frame': int(np.argmax(adjacent)) + 1},
        'colour_drift': drift, 'colour_jump': colour_jump,
        'limits': {'seam_max': SEAM_MAX, 'still_max': STILL_MAX, 'pixel_change': PIXEL_CHANGE,
                   'no_motion_share': NO_MOTION_SHARE, 'low_motion_share': LOW_MOTION_SHARE,
                   'colour_drift_warn': COLOUR_DRIFT_WARN},
        'findings': findings,
    }
    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        for name, frame in (('diff_max.png', peak_frame), ('diff_loop.png', last)):
            diff = np.abs(frame.astype(np.int16) - first.astype(np.int16)) * DIFF_GAIN
            Image.fromarray(np.clip(diff, 0, 255).astype(np.uint8)).save(os.path.join(report_dir, name))
        shown = {i: samples[i] for i in samples}
        if peak_index not in shown:
            shown[peak_index] = (peak, peak_frame)
        keys = sorted(shown)
        # Keep the contact sheet readable on long clips; numerical samples remain complete in report.json.
        if len(keys) > 20:
            chosen = {keys[int(round(j * (len(keys) - 1) / 18.0))] for j in range(19)}
            chosen.add(peak_index)
            keys = sorted(chosen)
        tw = min(240, info['width'])
        th = max(1, int(round(info['height'] * tw / float(info['width']))))
        cols = min(5, len(keys))
        rows = int(math.ceil(len(keys) / float(cols)))
        label_h = 28
        sheet = Image.new('RGB', (cols * tw, rows * (th + label_h)), (25, 25, 25))
        draw = ImageDraw.Draw(sheet)
        for n, i in enumerate(keys):
            sample, frame = shown[i]
            x, y = (n % cols) * tw, (n // cols) * (th + label_h)
            sheet.paste(Image.fromarray(frame).resize((tw, th), Image.Resampling.LANCZOS), (x, y))
            draw.text((x + 3, y + th + 2), '%.2fs  mean %.2f' % (sample['time'], sample['mean_abs']), fill=(255, 255, 255))
            draw.text((x + 3, y + th + 14), 'changed %.2f%%' % sample['changed_percent'], fill=(255, 255, 255))
        sheet.save(os.path.join(report_dir, 'contact_sheet.png'))
        with open(os.path.join(report_dir, 'report.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
            f.write('\n')
    return report


def strip_audio(src, dst):
    info = probe(src)
    if os.path.exists(dst) or os.path.realpath(src) == os.path.realpath(dst):
        raise ValueError('output already exists; choose a new file for the silent copy: ' + dst)
    run(['ffmpeg', '-v', 'error', '-n', '-i', os.path.abspath(src), '-map', '0:%d' % info['index'],
         '-c:v', 'copy', '-an', '-sn', '-dn', '-movflags', '+faststart', os.path.abspath(dst)])
    after = probe(dst)
    if after['audio_streams']:
        raise ValueError('audio remains in the stripped copy: ' + dst)
    return dst


def rounded(d):
    if isinstance(d, float):
        return round(d, 3)
    if isinstance(d, dict):
        return {k: rounded(v) for k, v in d.items()}
    if isinstance(d, list):
        return [rounded(v) for v in d]
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('video', help='portrait idle video (any MP4, regardless of origin)')
    ap.add_argument('--still', help='approved still that both ends of the loop must match')
    ap.add_argument('--report-dir', help='new or empty directory for report.json, difference images (4x) and contact_sheet.png')
    ap.add_argument('--strip-audio', metavar='OUTPUT', help='write a new copy without audio, copying the video stream; then check that copy')
    ap.add_argument('--json', action='store_true', help='print the full report as JSON')
    a = ap.parse_args(argv)
    target = a.video
    try:
        if a.strip_audio:
            # Refuse a reused report directory before creating another output file.
            if a.report_dir and os.path.exists(a.report_dir) and (not os.path.isdir(a.report_dir) or os.listdir(a.report_dir)):
                raise ValueError('report directory must be new or empty: ' + a.report_dir)
            if a.still and not os.path.isfile(a.still):
                raise ValueError('approved still does not exist: ' + a.still)
            target = strip_audio(a.video, a.strip_audio)
        report = analyse(target, a.still, a.report_dir)
    except Exception as e:
        print('FAIL %s: %s: cannot check portrait loop: %s. Fix the input or the required tools and run the check again.' % (IDS, target, e))
        return 1
    report = rounded(report)
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        print('%s: %dx%d, %.3f fps, %d frames, %d audio stream(s)' % (target, report['width'], report['height'], report['fps'], report['frames'], report['audio_streams']))
        print('Loop seam (first to last): mean %.3f/255, changed %.2f%%' % (report['loop_seam']['mean_abs'], report['loop_seam']['changed_percent']))
        for s in report['samples']:
            print('  %.2fs frame %d: mean %.3f/255, changed %.2f%%' % (s['time'], s['frame'], s['mean_abs'], s['changed_percent']))
        p = report['peak_motion']
        print('Peak motion: %.2fs frame %d, mean %.3f/255, changed %.2f%%' % (p['time'], p['frame'], p['mean_abs'], p['changed_percent']))
        if a.still is None:
            print('INFO approved still not compared; rerun with --still before converting the clip into a portrait')
        if a.report_dir:
            print('Report images: %s (difference images amplified %dx)' % (a.report_dir, DIFF_GAIN))
        for f in report['findings']:
            print('%s %s: %s: %s' % (f['status'], f['rule'], target, f['message']))
        print('MANUAL compare the contact sheet and frames with the approved still: anatomy, locked camera, flicker, colour and which body parts move.')
    failed = any(f['status'] == 'FAIL' for f in report['findings'])
    if not a.json:
        print('PORTRAIT LOOP %s' % ('FAIL' if failed else 'PASS (static only)'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
