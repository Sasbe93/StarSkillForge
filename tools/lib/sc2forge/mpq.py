"""MPQ writer. Prefers StormLib (MPQ format 3 with 208-byte header, (listfile) and (attributes), the container Blizzard
maps use). Falls back to a pure-Python MPQ format 0 writer (the game loads it; the editor accepting it is unverified)."""
import struct, zlib, io, os, ctypes, tempfile

def _find_stormlib():
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.environ.get('VSF_STORMLIB'), os.path.join(here, '..', '..', '..', 'external', 'stormlib', 'libstorm.so'),
              '/home/box/wc3tools/StormLib/build_zig/libstorm.so.9.40'):
        if p and os.path.exists(p): return p
    return None

def write(path, files, prefer_stormlib=True):
    """files: {archive name (backslashes): bytes}. Returns the container kind written."""
    lib = _find_stormlib() if prefer_stormlib else None
    if lib:
        _write_stormlib(lib, path, files); return 'mpq-format3-stormlib'
    _write_py(path, files); return 'mpq-format0-python'

def _write_stormlib(lib, path, files):
    L = ctypes.CDLL(lib)
    L.SFileCreateArchive.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    L.SFileAddFileEx.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    L.SFileCloseArchive.argtypes = [ctypes.c_void_p]
    for f in (L.SFileCreateArchive, L.SFileAddFileEx, L.SFileCloseArchive): f.restype = ctypes.c_bool
    if os.path.exists(path): os.remove(path)
    h = ctypes.c_void_p()
    # MPQ_CREATE_LISTFILE | MPQ_CREATE_ATTRIBUTES | MPQ_CREATE_ARCHIVE_V4 (header format_version 3)
    if not L.SFileCreateArchive(path.encode(), 0x00100000 | 0x00200000 | 0x03000000, max(64, len(files) * 2), ctypes.byref(h)):
        raise IOError('StormLib could not create ' + path)
    with tempfile.TemporaryDirectory() as td:
        for n, b in files.items():
            t = os.path.join(td, 'f'); open(t, 'wb').write(b)
            if not L.SFileAddFileEx(h, t.encode(), n.encode(), 0x200 | 0x80000000, 0x02, 0xFFFFFFFF):
                raise IOError('StormLib could not add ' + n)
    if not L.SFileCloseArchive(h): raise IOError('StormLib could not finalize ' + path)

def _crypt_table():
    t = [0] * 0x500; seed = 0x00100001
    for i in range(0x100):
        idx = i
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB; a = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB; b = seed & 0xFFFF
            t[idx] = a | b; idx += 0x100
    return t
_CT = _crypt_table()

def _hash(s, typ):
    s1, s2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in s.upper().replace('/', '\\'):
        c = ord(ch); s1 = (_CT[(typ << 8) + c] ^ (s1 + s2)) & 0xFFFFFFFF
        s2 = (c + s1 + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return s1

def _encrypt(data, key):
    out = bytearray(); s2 = 0xEEEEEEEE
    for i in range(0, len(data), 4):
        v = struct.unpack_from('<I', data, i)[0]
        s2 = (s2 + _CT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        out += struct.pack('<I', (v ^ (key + s2)) & 0xFFFFFFFF)
        key = (((~key << 0x15) + 0x11111111) | (key >> 0x0B)) & 0xFFFFFFFF
        s2 = (v + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return bytes(out)

def _write_py(path, files):
    files = dict(files)
    files['(listfile)'] = ('\r\n'.join(sorted(n for n in files if n != '(listfile)')) + '\r\n').encode()
    SECT = 4096; body = io.BytesIO(); blocks = []
    for name, data in files.items():
        off = 32 + body.tell(); n = (len(data) + SECT - 1) // SECT; secs = []
        for i in range(n):
            raw = data[i * SECT:(i + 1) * SECT]; c = b'\x02' + zlib.compress(raw, 9)
            secs.append(c if len(c) < len(raw) else raw)
        table = []; pos = 4 * (len(secs) + 1)
        for s in secs: table.append(pos); pos += len(s)
        table.append(pos)
        blob = struct.pack('<%dI' % len(table), *table) + b''.join(secs)
        body.write(blob); blocks.append((name, off, len(blob), len(data), 0x80000200))
    hs = 16
    while hs < len(blocks) * 2: hs *= 2
    ht = [(0xFFFFFFFF, 0xFFFFFFFF, 0xFFFF, 0, 0xFFFFFFFF)] * hs
    for bi, (name, *_r) in enumerate(blocks):
        i = _hash(name, 0) % hs
        while ht[i][4] != 0xFFFFFFFF: i = (i + 1) % hs
        ht[i] = (_hash(name, 1), _hash(name, 2), 0, 0, bi)
    htb = _encrypt(b''.join(struct.pack('<IIHHI', *e) for e in ht), _hash('(hash table)', 3))
    btb = _encrypt(b''.join(struct.pack('<IIII', o, c, f, fl) for (_n, o, c, f, fl) in blocks), _hash('(block table)', 3))
    htpos = 32 + body.tell(); btpos = htpos + len(htb)
    hdr = struct.pack('<4sIIHHIIII', b'MPQ\x1a', 32, btpos + len(btb), 0, 3, htpos, btpos, hs, len(blocks))
    with open(path, 'wb') as f: f.write(hdr + body.getvalue() + htb + btb)
