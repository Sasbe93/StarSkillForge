#!/usr/bin/env python3
"""Reject near-black or empty model preview renders, frame sequences and videos (GEN-RENDER-01)."""
import argparse, json, os, shutil, subprocess, sys

IMAGES = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tga', '.dds', '.gif'}
VIDEOS = {'.mp4', '.mov', '.webm', '.mkv', '.avi'}
FIX = 'Render again with Workbench studio lighting and the model\'s own diffuse texture, or with EEVEE and lights; check every frame before delivery.'


def analyse(image, mask=None):
    import numpy as np
    a = np.asarray(image.convert('RGBA'), dtype=np.uint8)
    rgb = a[..., :3]
    visible = a[..., 3] > 16
    if mask is not None:
        m = np.asarray(mask.convert('L')) > 127
        if m.shape != visible.shape:
            raise ValueError('mask size differs from the image')
        visible &= m
    total = int(visible.sum())
    if total == 0:
        return 'empty image: no visible pixels'
    # The maximum channel keeps saturated blue and other saturated colours visible.
    bright = rgb.max(axis=2) > 24
    readable = int((bright & visible).sum())
    share = readable / total
    if share < 0.02:
        return 'near-black frame: only %.2f%% of visible pixels are brighter than 24/255' % (100 * share)
    if mask is not None:
        return None
    # A black model can also sit on a bright, uniform background.
    if bool(visible.all()):
        border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1])).astype(np.int16)
        bg = np.median(border, axis=0)
        uniform = (np.abs(border - bg).max(axis=1) <= 6).mean()
        if uniform >= 0.95 and bg.max() > 24:
            diff = np.abs(rgb.astype(np.int16) - bg).max(axis=2)
            fg = (diff > 12) & visible
            n = int(fg.sum())
            if n >= 0.01 * total:
                fshare = int((bright & fg).sum()) / n
                if fshare < 0.02:
                    return 'near-black subject: only %.2f%% of the subject pixels are brighter than 24/255' % (100 * fshare)
    return None


def video_frames(path):
    from PIL import Image
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise RuntimeError('ffmpeg and ffprobe are required to check videos')
    p = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'json', path], capture_output=True, text=True)
    if p.returncode:
        raise ValueError('cannot read video: ' + p.stderr.strip()[-300:])
    streams = json.loads(p.stdout or '{}').get('streams') or []
    if not streams:
        raise ValueError('file contains no video stream')
    w, h = int(streams[0]['width']), int(streams[0]['height'])
    # Keep the complete frame but reduce large videos for speed.
    if max(w, h) > 512:
        scale = 512.0 / max(w, h)
        w, h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    size = w * h * 3
    import tempfile
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-map', '0:v:0', '-vf', 'scale=%d:%d' % (w, h),
                                 '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, stderr=err)
        try:
            i = 0
            while True:
                data = proc.stdout.read(size)
                if not data:
                    break
                if len(data) != size:
                    raise ValueError('incomplete decoded video frame %d' % i)
                yield i, Image.frombytes('RGB', (w, h), data)
                i += 1
            rc = proc.wait()
            err.seek(0)
            message = err.read().decode('utf-8', 'replace').strip()
            if rc or message:
                raise ValueError('video decoding failed: ' + (message[-300:] or str(rc)))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.stdout.close()
            proc.wait()


def check_file(path, mask_path=None):
    """Return (failures, number of frames)."""
    failures = []
    count = 0
    try:
        from PIL import Image, ImageSequence
        ext = os.path.splitext(path)[1].lower()
        mask = None
        if mask_path:
            with Image.open(mask_path) as m:
                mask = m.convert('L')
        if ext in VIDEOS:
            if mask is not None:
                raise ValueError('--mask is supported only for a single still image')
            for i, im in video_frames(path):
                count += 1
                problem = analyse(im)
                if problem:
                    failures.append('%s frame %d: %s. %s' % (path, i, problem, FIX))
        elif ext in IMAGES:
            with Image.open(path) as im:
                if mask is not None and getattr(im, 'n_frames', 1) > 1:
                    raise ValueError('--mask is supported only for a single still image')
                for i, frame in enumerate(ImageSequence.Iterator(im)):
                    count += 1
                    problem = analyse(frame, mask)
                    if problem:
                        failures.append('%s frame %d: %s. %s' % (path, i, problem, FIX))
        else:
            raise ValueError('unsupported preview file type %s' % (ext or '(none)'))
        if count == 0:
            failures.append('%s: no frames could be read. %s' % (path, FIX))
    except Exception as e:
        failures.append('%s: cannot check preview: %s. %s' % (path, e, FIX))
    return failures, count


def check_paths(paths, mask=None):
    files, failures = [], []
    for p in paths:
        if os.path.isdir(p):
            found = []
            for root, ds, fs in os.walk(p):
                ds.sort()
                for f in sorted(fs):
                    if os.path.splitext(f)[1].lower() in IMAGES | VIDEOS:
                        found.append(os.path.join(root, f))
            if not found:
                failures.append('%s: directory contains no preview images or videos. %s' % (p, FIX))
            files.extend(found)
        else:
            files.append(p)
    if mask and (len(files) != 1 or any(os.path.isdir(p) for p in paths)):
        return ['--mask requires exactly one still image. ' + FIX], 0
    if not paths:
        return ['no preview was given. ' + FIX], 0
    frames = 0
    for f in files:
        bad, n = check_file(f, mask)
        failures.extend(x for x in bad)
        frames += n
    return failures, frames


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('paths', nargs='+', help='preview images, videos or directories')
    ap.add_argument('--mask', help='black and white mask of the model in a single still image (white = model)')
    a = ap.parse_args(argv)
    failures, frames = check_paths(a.paths, a.mask)
    for f in failures:
        print('FAIL GEN-RENDER-01 ' + f)
    if not failures:
        print('PASS GEN-RENDER-01 %d frame(s) are readable (static only; inspect the images yourself)' % frames)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
