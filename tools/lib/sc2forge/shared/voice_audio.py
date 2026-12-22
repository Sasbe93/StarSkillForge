"""Voice audio check (check_voice_audio): voiced lines carry real speech, not silence, a tone or one file reused.

Dummy audio passes a 'has a sound' check but the player hears nothing useful. FAIL per voice file when
  - a WAV is shorter than 0.4 s, or its RMS level is below -50 dBFS (silence), or it is a constant tone
    (almost no variation of the short-time energy, as speech always has),
  - an MP3/OGG voice file is smaller than 2 KB (no real line fits in that),
  - two or more different dialogue lines use byte-identical audio (one file copied for every line).
Works on a folder of voice files or on a map archive (names containing 'voice', 'vo_', 'dialog' or 'speech', or under
a Sound/Voice path).
  python3 tools/lib/voice_audio.py FOLDER|MAP        (exit 1 on FAIL)
"""
import os, re, sys, io, wave, struct, math, hashlib, glob

AUDIO = re.compile(r'\.(wav|mp3|ogg|flac)$', re.I)
VOICE = re.compile(r'voice|(^|[\\/_])vo[_\\/]|dialog|speech|transmission', re.I)


def wav_stats(data):
    """(duration_s, rms_dbfs, energy_variation) of a PCM WAV, or None when it cannot be parsed"""
    try:
        w = wave.open(io.BytesIO(data))
        n, ch, sw, fr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    except Exception:
        return None
    if sw == 2: s = struct.unpack('<%dh' % (len(raw) // 2), raw[:len(raw) // 2 * 2]); full = 32768.0
    elif sw == 1: s = [b - 128 for b in raw]; full = 128.0
    else: return (n / float(fr or 1), 0.0, 1.0)
    s = s[::ch] if ch > 1 else s
    if not s: return (0.0, -120.0, 0.0)
    rms = math.sqrt(sum(x * x for x in s) / len(s)) / full
    db = 20 * math.log10(rms) if rms > 0 else -120.0
    win = max(1, fr // 50)          # 20 ms windows
    en = [math.sqrt(sum(x * x for x in s[i:i + win]) / win) for i in range(0, len(s) - win + 1, win)]
    if len(en) < 3: return (n / float(fr or 1), db, 1.0)
    mean = sum(en) / len(en)
    var = (math.sqrt(sum((e - mean) ** 2 for e in en) / len(en)) / mean) if mean > 0 else 0.0
    return (n / float(fr or 1), db, var)


def problems(files):
    """files: {name: bytes} of voice audio"""
    P, by_hash = [], {}
    for name, data in sorted(files.items()):
        by_hash.setdefault(hashlib.sha1(data).hexdigest(), []).append(name)
        if name.lower().endswith('.wav'):
            st = wav_stats(data)
            if st is None: P.append(f'{name}: not a readable PCM WAV'); continue
            dur, db, var = st
            if dur < 0.4: P.append(f'{name}: {dur:.2f} s is too short for a spoken line')
            elif db < -50: P.append(f'{name}: silent ({db:.0f} dBFS)')
            elif var < 0.08: P.append(f'{name}: constant tone or noise, not speech (energy variation {var:.3f})')
        elif len(data) < 2048:
            P.append(f'{name}: {len(data)} bytes is too small for a spoken line')
    for h, names in by_hash.items():
        if len(names) >= 2:
            P.append(f'{len(names)} voice files are byte-identical: {", ".join(names[:4])} (one recording reused for different lines)')
    return P


def from_folder(d):
    out = {}
    for f in glob.glob(os.path.join(d, '**', '*'), recursive=True):
        if os.path.isfile(f) and AUDIO.search(f): out[os.path.relpath(f, d)] = open(f, 'rb').read()
    return out


def from_archive(path):
    """voice files from a map archive, read with the repository's MPQ reader: StarCraft (.scx/.scm, every WAV is a
    map sound) or Warcraft III (.w3x/.w3m, files whose name marks them as voice)"""
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
    if path.lower().endswith(('.scx', '.scm')):
        import forge_provenance as FP
        _chk, other = FP.read_bw(path)
        return {n: d for n, d in other.items() if n.lower().endswith('.wav') and d}
    sys.path.insert(0, os.path.join(here, 'wc3'))
    import mpqread
    m = mpqread.MPQ(open(path, 'rb').read())
    lst = (m.read('(listfile)') or b'').decode('latin1').splitlines()
    out = {}
    for n in lst:
        if AUDIO.search(n) and VOICE.search(n):
            d = m.read(n)
            if d: out[n] = d
    return out


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not a: print(__doc__); sys.exit(2)
    files = from_folder(a[0]) if os.path.isdir(a[0]) else from_archive(a[0])
    pr = problems(files)
    for p in pr: print('FAIL', p)
    print(f'RESULT voice_audio: {len(files)} voice file(s),', 'OK' if not pr else f'{len(pr)} problem(s)')
    sys.exit(1 if pr else 0)
