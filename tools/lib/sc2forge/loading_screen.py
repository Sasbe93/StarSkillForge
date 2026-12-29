"""Loading screens for every SC2 map (GEN-LOADING-01): image composition, DDS DXT1 encoding and MapInfo/GameStrings wiring.

    m.set_loading_screen('output/MyMap/loading.png', title='My Map', tip='Build an expansion early.')

By default the image is rendered from the final archive content, so it includes every terrain edit. For an existing archive file dictionary use loading_screen.apply(files, image=..., kind='mission').
"""
import hashlib, io, json, os, re, struct
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from . import mapinfo, reader, analysis as A

DEFAULT_SIZE = (1920, 1080)
ARCHIVE_PATH = r'Assets\Textures\StarSkillForge\loading_screen.dds'
STRINGS_PATH = r'enUS.SC2Data\LocalizedData\GameStrings.txt'
BACKGROUND = (18, 21, 27)
FIELDS = {'title': 'LoadingScreen/Title', 'body': 'LoadingScreen/TextBody', 'tip': 'LoadingScreen/Tip',
          'restart_tip': 'LoadingScreen/TipRestart'}
MELEE_KINDS = ('ladder', 'melee', 'ranked')
# MPQ bookkeeping files: the archive writer generates them again.
ARCHIVE_METADATA = ('(listfile)', '(attributes)')
DEFAULT_TIPS = {
    'ladder': 'Scout early and keep every worker gathering while you expand.',
    'mission': 'Read your objectives on the left and defend your starting base while you gather resources.',
}


def _font(size, bold=False):
    names = ['DejaVuSans-Bold.ttf', 'DejaVuSans.ttf'] if bold else ['DejaVuSans.ttf']
    candidates = [os.path.join('/usr/share/fonts/truetype/dejavu', n) for n in names] + list(names)
    for p in candidates:
        try: return ImageFont.truetype(p, size)
        except OSError: pass
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()


def encode_dds(im):
    """Encode an RGB image as a single-level legacy DDS DXT1 (the header layout of stock loading images)."""
    a = np.asarray(im.convert('RGB'), dtype=np.uint8)
    h, w = a.shape[:2]
    ph, pw = (h + 3) // 4 * 4, (w + 3) // 4 * 4
    if (ph, pw) != (h, w):
        a = np.pad(a, ((0, ph - h), (0, pw - w), (0, 0)), mode='edge')
    blocks = a.reshape(ph // 4, 4, pw // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    out = np.empty((len(blocks), 8), dtype=np.uint8)

    def pack(c):
        c = np.clip(np.rint(c), 0, 255).astype(np.uint16)
        return ((c[..., 0] * 31 + 127) // 255 << 11) | ((c[..., 1] * 63 + 127) // 255 << 5) | ((c[..., 2] * 31 + 127) // 255)

    def unpack(c):
        r = ((c >> 11) & 31).astype(np.float32); g = ((c >> 5) & 63).astype(np.float32); b = (c & 31).astype(np.float32)
        return np.stack((r * 255 / 31, g * 255 / 63, b * 255 / 31), axis=-1)

    for start in range(0, len(blocks), 16384):
        px = blocks[start:start + 16384].astype(np.float32)
        mean = px.mean(axis=1, keepdims=True)
        d = px - mean
        # Direction of the channel with the widest spread; correlated colour channels follow it.
        spread = px.max(axis=1) - px.min(axis=1)
        major = spread.argmax(axis=1)
        v = np.take_along_axis(d, major[:, None, None], axis=2)
        axis = (d * v).sum(axis=1)
        proj = (d * axis[:, None, :]).sum(axis=2)
        rows = np.arange(len(px))
        c0 = pack(px[rows, proj.argmax(axis=1)]); c1 = pack(px[rows, proj.argmin(axis=1)])
        hi = np.maximum(c0, c1); lo = np.minimum(c0, c1)
        p0, p1 = unpack(hi), unpack(lo)
        pal = np.stack((p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3), axis=1)
        dist = ((px[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(axis=3)
        idx = dist.argmin(axis=2).astype(np.uint32)
        idx[hi == lo] = 0                       # equal endpoints: opaque first colour
        bits = np.zeros(len(px), dtype=np.uint32)
        for i in range(16): bits |= idx[:, i] << np.uint32(2 * i)
        rec = np.empty(len(px), dtype=[('c0', '<u2'), ('c1', '<u2'), ('bits', '<u4')])
        rec['c0'] = hi; rec['c1'] = lo; rec['bits'] = bits
        out[start:start + len(px)] = rec.view(np.uint8).reshape(-1, 8)
    payload = out.tobytes()
    hdr = bytearray(128)
    struct.pack_into('<4s7I', hdr, 0, b'DDS ', 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, h, w, len(payload), 0, 0)
    struct.pack_into('<2I4s5I', hdr, 76, 32, 0x4, b'DXT1', 0, 0, 0, 0, 0)
    struct.pack_into('<I', hdr, 108, 0x1000)
    return bytes(hdr) + payload


def map_image(files):
    """Top-down image of the playable area of an archive file dictionary, north up, with resources and starts."""
    from .render import LEVEL_COL
    m = reader.Map(files)
    mi = m.mapinfo(); W, H = mi['width'], mi['height']
    lv, hg = m.heightmap(); cl = A.cell_levels(lv)[:H, :W]
    L, B, R, T = mi['playable']
    if not (0 <= L < R <= W and 0 <= B < T <= H): raise ValueError('loading screen: invalid playable bounds %r' % (mi['playable'],))
    img = np.zeros((H, W, 3), float)
    for k, c in LEVEL_COL.items(): img[cl == k] = c
    img[cl > 4] = LEVEL_COL[4]
    gy, gx = np.gradient(hg[:H + 1, :W + 1])
    img *= np.clip(1.0 + (gx[:H, :W] - gy[:H, :W]) * 0.35, 0.55, 1.35)[:, :, None]
    mf = reader.forge_file(files, 'manifest.json')
    meta = json.loads(mf) if mf else {}
    water = meta.get('water')
    if water:
        for x0, y0, x1, y1 in water.get('rects', []):
            x0, y0, x1, y1 = [int(round(v)) for v in (x0, y0, x1, y1)]
            x0, x1 = max(0, x0), min(W, x1); y0, y1 = max(0, y0), min(H, y1)
            if x1 > x0 and y1 > y0:
                mask = cl[y0:y1, x0:x1] == 0
                img[y0:y1, x0:x1][mask] = (35, 78, 105)
    crop = np.clip(img[B:T, L:R], 0, 255).astype(np.uint8)[::-1]
    return Image.fromarray(np.ascontiguousarray(crop)), m, (L, B, R, T), (W, H)


def render_map_overview(files, box):
    """Render this map into a box (width, height), preserving the map's aspect ratio."""
    base, m, (L, B, R, T), _ = map_image(files)
    pw, ph = R - L, T - B
    k = min(box[0] / pw, box[1] / ph)
    size = (max(1, int(round(pw * k))), max(1, int(round(ph * k))))
    im = base.resize(size, Image.BICUBIC)
    d = ImageDraw.Draw(im)
    sx, sy = size[0] / pw, size[1] / ph
    starts = []
    for o in m.objects():
        pos = o.get('Position')
        if not pos: continue
        x, y = [float(v) for v in pos.split(',')[:2]]
        if not (L <= x <= R and B <= y <= T): continue
        t = o.get('UnitType') or o.get('Type') or ''
        px, py = (x - L) * sx, (T - y) * sy
        if o.tag == 'ObjectPoint' and t == 'StartLoc':
            starts.append((px, py)); continue
        if o.tag != 'ObjectUnit': continue
        if A.is_mineral(t): c, r = (90, 170, 255), 0.65
        elif A.is_geyser(t): c, r = (60, 220, 90), 1.1
        else: continue
        rr = max(2.0, r * min(sx, sy))
        d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=c, outline=(25, 25, 28))
    for px, py in starts:
        rr = max(5.0, 2.2 * min(sx, sy))
        d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(235, 65, 55), outline=(255, 245, 230), width=max(1, int(rr / 4)))
    return im


def _valid_size(size):
    w, h = int(size[0]), int(size[1])
    if w < 512 or h < 256 or w > 4096 or h > 4096 or w % 4 or h % 4:
        raise ValueError('loading screen size %dx%d: use 512..4096 by 256..4096, multiples of 4 (recommended 1920x1080)' % (w, h))
    return w, h


def _open_image(image):
    if isinstance(image, Image.Image): im = image.copy()
    elif isinstance(image, (bytes, bytearray)):
        with Image.open(io.BytesIO(image)) as src:
            src.load(); im = src.copy()
    else:
        with Image.open(os.fspath(image)) as src:
            src.load(); im = src.copy()
    rgba = im.convert('RGBA')
    flat = Image.new('RGBA', rgba.size, BACKGROUND + (255,))
    flat.alpha_composite(rgba)
    return flat.convert('RGB')


def fit_image(image, size=DEFAULT_SIZE, mode='contain'):
    """Fit a custom image onto the loading canvas without stretching it."""
    size = _valid_size(size); im = _open_image(image)
    if im.width < 512 or im.height < 256:
        raise ValueError('loading screen source image is %dx%d; use at least 512x256 (recommended 1920x1080)' % im.size)
    if mode == 'cover': return ImageOps.fit(im, size, Image.LANCZOS)
    if mode != 'contain': raise ValueError("loading screen fit must be 'contain' or 'cover'")
    k = min(size[0] / im.width, size[1] / im.height)
    new = (min(size[0], max(1, int(round(im.width * k)))), min(size[1], max(1, int(round(im.height * k)))))
    im = im.resize(new, Image.LANCZOS)
    out = Image.new('RGB', size, BACKGROUND)
    out.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    return out


def _draw_wrapped(d, text, xy, width, height, max_size, fill, bold=False, max_lines=3):
    """Draw text wrapped inside a rectangle, shrinking the font; raise instead of clipping silently."""
    x, y = xy
    for fs in range(max_size, 9, -1):
        f = _font(fs, bold)
        words = text.split(); lines = []; cur = ''
        for word in words:
            trial = (cur + ' ' + word).strip()
            if d.textlength(trial, font=f) <= width: cur = trial
            else:
                if cur: lines.append(cur)
                cur = word
        if cur: lines.append(cur)
        step = int(fs * 1.3)
        if len(lines) <= max_lines and len(lines) * step <= height and all(d.textlength(ln, font=f) <= width for ln in lines):
            for i, ln in enumerate(lines): d.text((x, y + i * step), ln, font=f, fill=fill)
            return y + len(lines) * step
    raise ValueError('loading screen: image text does not fit: %r' % text)


def compose_map(files, kind='ladder', title='', size=DEFAULT_SIZE):
    """Ladder: the map itself, centred. Mission/mod: a composition from this map's colours and a framed overview."""
    size = _valid_size(size); W, H = size
    margin = max(8, int(round(min(W, H) * 0.045)))
    border = max(1, int(round(min(W, H) / 360)))
    if kind in MELEE_KINDS:
        out = Image.new('RGB', size, BACKGROUND)
        view = render_map_overview(files, (W - 2 * margin, H - 2 * margin))
        x, y = (W - view.width) // 2, (H - view.height) // 2
        out.paste(view, (x, y))
        ImageDraw.Draw(out).rectangle((x - border, y - border, x + view.width + border - 1, y + view.height + border - 1),
                                      outline=(170, 153, 120), width=border)
        return out

    overview = render_map_overview(files, (int(W * 0.5), H - 2 * margin))
    bg = ImageOps.fit(overview, (max(16, W // 8), max(16, H // 8)), Image.BICUBIC).filter(ImageFilter.GaussianBlur(5))
    bg = bg.resize(size, Image.BICUBIC)
    out = Image.blend(bg, Image.new('RGB', size, BACKGROUND), 0.68)
    d = ImageDraw.Draw(out)
    mx, my = margin, (H - overview.height) // 2
    right_start = mx + overview.width + int(W * 0.04)
    out.paste(overview, (mx, my))
    d.rectangle((mx - border, my - border, mx + overview.width + border - 1, my + overview.height + border - 1),
                outline=(190, 166, 124), width=border)
    tw = W - right_start - margin
    if tw < W * 0.28:
        # A very wide map leaves little room beside it: use a full-width composition with text below.
        overview = render_map_overview(files, (W - 2 * margin, int(H * 0.66)))
        out = Image.blend(bg, Image.new('RGB', size, BACKGROUND), 0.68)
        d = ImageDraw.Draw(out)
        mx = (W - overview.width) // 2
        out.paste(overview, (mx, margin))
        d.rectangle((mx - border, margin - border, mx + overview.width + border - 1, margin + overview.height + border - 1),
                    outline=(190, 166, 124), width=border)
        right_start = margin; tw = W - 2 * margin
        top = margin + overview.height + int(H * 0.03)
    else:
        top = int(H * 0.16)
    small = max(10, int(H * 0.030))
    end = _draw_wrapped(d, title, (right_start, top), tw, H - top - margin, max(14, int(H * 0.065)),
                        (240, 226, 194), bold=True, max_lines=3)
    if top == int(H * 0.16):
        mi = reader.Map(files).mapinfo()
        count = sum(1 for p in mi['players'] if p['control'] in (1, 2) and p['id'] not in (0, 15))
        L, B, R, T = mi['playable']
        d.line((right_start, end + int(H * .025), right_start + int(tw * .75), end + int(H * .025)), fill=(150, 128, 94), width=border)
        y = end + int(H * .06)
        y = _draw_wrapped(d, '%d players  |  %d x %d cells' % (count, R - L, T - B), (right_start, y), tw,
                          H - y - margin, small, (208, 208, 204), max_lines=2)
        y += int(H * .05)
        for color, label in (((235, 65, 55), 'Starting location'), ((90, 170, 255), 'Minerals'), ((60, 220, 90), 'Vespene gas')):
            if y + small * 1.5 > H - margin: break
            r = max(3, int(small * .25)); cy = y + int(small * .55)
            d.ellipse((right_start, cy - r, right_start + 2 * r, cy + r), fill=color)
            d.text((right_start + 4 * r, y), label, font=_font(small), fill=(208, 208, 204))
            y += int(small * 1.8)
    return out


def text_problems(key, value):
    """Forge text limits that keep loading-screen text readable and reduce the risk of clipping."""
    out = []
    v = value.replace('<n/>', '\n').replace('\r\n', '\n')
    visible = re.sub(r'<[^>]*>', '', v)
    limit = 60 if key == 'LoadingScreen/Title' else 300
    lines = v.split('\n')
    if len(visible) > limit:
        out.append('%s has %d characters (maximum %d); shorten it' % (key, len(visible), limit))
    max_lines = 1 if key == 'LoadingScreen/Title' else 5
    if len(lines) > max_lines:
        out.append('%s has %d lines (maximum %d)' % (key, len(lines), max_lines))
    if any(len(word) > 60 for word in visible.split()):
        out.append('%s contains an unbroken word longer than 60 characters' % key)
    if any(ord(ch) < 32 and ch not in '\n\t' for ch in v):
        out.append('%s contains control characters' % key)
    return out


def _find(files, name):
    if name in files: return name
    low = name.lower()
    return next((k for k in files if k.lower() == low), None)


def _parse_strings(data):
    text = data.decode('utf-8-sig')
    out = {}
    for line in text.splitlines():
        if '=' in line:
            k, v = line.split('=', 1); out[k] = v
    return out


def _merge_strings(data, updates, remove=()):
    bom = data.startswith(b'\xef\xbb\xbf')
    text = data.decode('utf-8-sig')
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = []
    for line in text.splitlines():
        k = line.split('=', 1)[0] if '=' in line else None
        if k in updates or k in remove: continue
        lines.append(line)
    for k, v in updates.items():
        lines.append('%s=%s' % (k, v.replace('\r\n', '\n').replace('\n', '<n/>')))
    return (b'\xef\xbb\xbf' if bom else b'') + (nl.join(lines) + nl).encode('utf-8')


def _shorten(text, limit):
    """Default text only: take a whole leading part ending at a word boundary."""
    text = ' '.join(str(text).split())
    if len(text) <= limit: return text
    cut = text[:limit - 3].rsplit(' ', 1)[0].rstrip(' ,;:-')
    return (cut or text[:limit - 3]) + '...'


def override_problems(override):
    """Problems with an explicit loading-screen override declaration."""
    if not isinstance(override, dict):
        return ["loading screen override must be an object with 'source' and 'reason'"]
    errors = []
    if override.get('source') not in ('composed', 'custom'):
        errors.append("loading screen override source must be 'composed' or 'custom'")
    reason = override.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        errors.append('loading screen override needs a non-empty reason')
    unknown = sorted(str(k) for k in set(override) - {'source', 'reason'})
    if unknown:
        errors.append('loading screen override has unknown fields: %s' % ', '.join(unknown))
    return errors


def apply(files, image=None, kind=None, title=None, tip=None, body=None, restart_tip=None,
          size=DEFAULT_SIZE, fit='contain', override=None):
    """Add or replace the loading screen in an archive file dictionary, in place; return the embedded image path.

    image: PNG/JPEG/TGA/DDS path, bytes or PIL Image for a mod or campaign map. Without it, a ladder map gets its own
    top-down map and any other map gets a composition made from this map. kind defaults to the forge manifest.
    override: dict(source='composed' or 'custom', reason='...'), recorded in the forge manifest; allows composed or
    custom artwork on a map of any kind.
    Call it after the final terrain and objects are in files and before writing the archive.
    Removes stale MPQ (listfile) and (attributes) entries, which the archive writer regenerates.
    """
    size = _valid_size(size)
    info_key = _find(files, 'MapInfo')
    if info_key is None: raise ValueError('loading screen: files have no MapInfo; add the loading screen to a map, not to a standalone mod')
    mi = mapinfo.parse(files[info_key])
    mkey = next((d + 'manifest.json' for d in reader.FORGE_DIRS if d + 'manifest.json' in files), None)
    meta = json.loads(files[mkey]) if mkey else {}
    kind = kind or meta.get('kind') or 'mission'
    if override is not None:
        problems = override_problems(override)
        if problems: raise ValueError('loading screen: ' + '; '.join(problems))
        if not mkey:
            raise ValueError('loading screen: an override needs a forge manifest (StarSkillForge\\manifest.json) to record it')
        if override['source'] == 'custom' and image is None:
            raise ValueError("loading screen: a 'custom' override requires image")
        if override['source'] == 'composed' and image is not None:
            raise ValueError("loading screen: a 'composed' override does not take image; use 'custom'")
        override = dict(source=override['source'], reason=override['reason'].strip())
    elif kind in MELEE_KINDS and image is not None:
        raise ValueError('loading screen: ladder and melee maps use their own top-down map; omit image or declare an explicit override with a reason (GEN-LOADING-01)')
    skey = _find(files, STRINGS_PATH) or STRINGS_PATH
    existing = _parse_strings(files.get(skey, b''))
    given = dict(title=title, tip=tip, body=body, restart_tip=restart_tip)
    updates = {}
    for field, key in FIELDS.items():
        val = given[field]
        if val is None:
            prev = existing.get(key, '').strip()
            if prev:
                val = prev
            elif field == 'title':
                val = _shorten(existing.get('DocInfo/Name', '') or 'StarCraft II', 60)
            elif field == 'tip':
                val = DEFAULT_TIPS['ladder' if kind in MELEE_KINDS else 'mission']
            else:
                continue
        if not isinstance(val, str): raise ValueError('loading screen: %s must be text' % field)
        val = val.strip()
        if not val and field in ('title', 'tip'):
            raise ValueError('loading screen: %s must not be empty' % field)
        problems = text_problems(key, val)
        if problems: raise ValueError('loading screen: ' + '; '.join(problems))
        if val: updates[key] = val

    if image is not None:
        canvas = fit_image(image, size, fit); source = 'custom'
    else:
        plain_title = re.sub(r'<[^>]*>', '', updates['LoadingScreen/Title']).strip()
        compose_kind = 'mod' if override is not None else kind
        canvas = compose_map(files, compose_kind, plain_title, size)
        source = 'minimap' if kind in MELEE_KINDS and override is None else 'composed'
    dds = encode_dds(canvas)

    old = mi.get('loading_image', '')
    previous = meta.get('loading_screen') or {}
    # Remove only a previous image that this helper itself wrote.
    if old and previous.get('path') == old and old.lower() != ARCHIVE_PATH.lower():
        ok = _find(files, old)
        if ok is not None: del files[ok]
    dest = _find(files, ARCHIVE_PATH)
    if dest is not None:
        if not (previous.get('path', '').lower() == dest.lower() and previous.get('sha256') == hashlib.sha256(files[dest]).hexdigest()):
            raise ValueError('loading screen: archive path %s is already used by another file' % ARCHIVE_PATH)
        del files[dest]
    files[ARCHIVE_PATH] = dds
    mi.update(loading_type=1, loading_image=ARCHIVE_PATH, loading_scale=1)
    anchor, ox, oy, tw, th = mi['loading_text']
    if not (-1 <= anchor <= 8 and -1600 <= ox <= 1600 and -1200 <= oy <= 1200 and 0 < tw <= 1600 and 0 < th <= 1200):
        mi['loading_text'] = [-1, 0, 0, 800, 600]
    files[info_key] = mapinfo.write(mi)
    remove = [FIELDS[f] for f in ('body', 'restart_tip') if given[f] is not None and FIELDS[f] not in updates]
    files[skey] = _merge_strings(files.get(skey, b''), updates, remove)
    if mkey:
        meta['loading_screen'] = dict(path=ARCHIVE_PATH, source=source, size=list(size), sha256=hashlib.sha256(dds).hexdigest())
        if override is not None:
            meta['loading_screen']['override'] = override
        files[mkey] = json.dumps(meta, indent=1).encode()
    # The writer refuses or would copy stale bookkeeping files; drop them so it regenerates them.
    for name in [n for n in files if n.lower() in ARCHIVE_METADATA]:
        del files[name]
    return ARCHIVE_PATH
