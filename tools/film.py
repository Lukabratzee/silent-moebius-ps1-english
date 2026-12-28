#!/usr/bin/env python3
"""English in the films (STR/*.STR): subtitles in the black bar under the picture, and the title at the end of the opening.

The films are normal PS1 movies: 512x240, 15 frames a second, 2352-byte sectors, 7 of 8 for the picture, 8 or 9 sectors a frame (up to 18,144 bytes
of MDEC data, coding "version 2" or "version 3"). The picture ends at about line 210; below it all frames are
black. A subtitle changes only the blocks it touches; the rest of the picture is kept as codes and only quantised a little coarser when the
frame would not fit its sectors any more. Nothing moves on the disc and the sound is untouched.

  film.py EXTRACT_DIR DISC.bin                       self-check: take every 97th frame apart and rebuild it bit for bit
  film.py EXTRACT_DIR DISC.bin NAME OUT.png N ...    look at the new frames N of a film"""
import concurrent.futures, functools, hashlib, json, math, os, pickle, re, struct, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, SEC, DATA, FPS = 512, 240, 2352, 2016, 15
HERE = os.path.dirname(os.path.abspath(__file__)); FONT = HERE + '/../assets/RobotoCondensed.ttf'; SUBS = HERE + '/../translation/films.tsv'

ZIGZAG = sorted(range(64), key=lambda i: (i // 8 + i % 8, i // 8 if (i // 8 + i % 8) % 2 else i % 8))
QUANT = (2, 16, 19, 22, 26, 27, 29, 34, 16, 16, 22, 24, 27, 29, 34, 37, 19, 22, 26, 27, 29, 34, 34, 38, 22, 22, 26, 27, 29, 34, 37, 40,
         22, 26, 27, 29, 32, 35, 40, 48, 26, 27, 29, 32, 35, 40, 48, 58, 26, 27, 29, 34, 38, 46, 56, 69, 27, 29, 35, 38, 46, 56, 69, 83)
CODES = {(0, 1): '11', (1, 1): '011', (0, 2): '0100', (2, 1): '0101', (0, 3): '00101', (4, 1): '00110', (3, 1): '00111'}    # MPEG-1 table B.14
for _head, _n, _list in (('0001', 2, '7,1 6,1 1,2 5,1'), ('00001', 2, '2,2 9,1 0,4 8,1'), ('00100', 3, '13,1 0,6 12,1 11,1 3,2 1,3 0,5 10,1'),
        ('0000001', 3, '16,1 5,2 0,7 2,3 1,4 15,1 14,1 4,2'),
        ('00000001', 4, '0,11 8,2 4,3 0,10 2,4 7,2 21,1 20,1 0,9 19,1 18,1 1,5 3,3 0,8 6,2 17,1'),
        ('000000001', 4, '10,2 9,2 5,3 3,4 2,5 1,7 1,6 0,15 0,14 0,13 0,12 26,1 25,1 24,1 23,1 22,1'),
        ('0000000001', 4, ' '.join('0,%d' % n for n in range(31, 15, -1))),
        ('00000000001', 4, ' '.join(['0,%d' % n for n in range(40, 31, -1)] + ['1,%d' % n for n in range(14, 7, -1)])),
        ('000000000001', 4, '1,18 1,17 1,16 1,15 6,3 16,2 15,2 14,2 13,2 12,2 11,2 31,1 30,1 29,1 28,1 27,1')):
    for _i, _p in enumerate(_list.split()): CODES[tuple(map(int, _p.split(',')))] = _head + format(_i, '0%db' % _n)
READ = {v: k for k, v in CODES.items()}
COS = [[round((math.sqrt(.125) if u == 0 else .5) * math.cos((2 * x + 1) * u * math.pi / 16), 9) for x in range(8)] for u in range(8)]      # rounded: the same bytes on every computer
CODE = '(?:' + '|'.join(sorted((v + '[01]' for v in CODES.values()), key=len)) + '|000001[01]{16})'; ONE = re.compile(CODE); AC = re.compile('((?:%s)*)10' % CODE)
CHROMA = ('00', '01', '10', '110', '1110', '11110', '111110', '1111110', '11111110'); LUMA = ('100', '00', '01', '101', '110', '1110', '11110', '111110', '1111110')
SIZE = [{c: n for n, c in enumerate(t)} for t in (CHROMA, LUMA)]; HEAD = [re.compile('|'.join(sorted(t, key=len))) for t in (CHROMA, LUMA)]
BLOCKS = W // 16 * (H // 16) * 6       # order: columns of 16x16 blocks from the left, each from the top; Cr, Cb, then four times Y
WORDS = 14336      # decoded size: the most any original frame has is 14,496


def split(data):
    """frame data -> (q, version, [[DC, AC codes]])"""
    n, magic, q, version = struct.unpack_from('<4H', data); assert magic == 0x3800 and version in (2, 3)
    x = bytearray(data[8:]); x[::2], x[1::2] = x[1::2], x[::2]; bits = format(int.from_bytes(x, 'big'), '0%db' % (8 * len(x))); at = 0; out = []; last = [0, 0, 0]
    for i in range(BLOCKS):
        if version == 2: dc = int(bits[at:at + 10], 2); dc -= 1024 * (dc > 511); at += 10
        else:
            c = min(i % 6, 2); m = HEAD[c == 2].match(bits, at); size = SIZE[c == 2][m[0]]; at = m.end(); d = 0
            if size: d = int(bits[at:at + size], 2); d -= ((1 << size) - 1) * (d < 1 << size - 1); at += size
            last[c] += d * 4; dc = last[c]
        m = AC.match(bits, at); at = m.end(); out.append((dc, m[1]))
    return q, version, out


def join(q, version, blocks):
    out = []; last = [0, 0, 0]; count = 0
    for i, (dc, ac) in enumerate(blocks):
        if version == 2: out.append(format(dc & 1023, '010b'))
        else:
            c = min(i % 6, 2); d = round((dc - last[c]) / 4); last[c] += d * 4; size = abs(d).bit_length()
            out.append((LUMA if c == 2 else CHROMA)[size] + (format(d if d > 0 else d + (1 << size) - 1, '0%db' % size) if size else ''))
        out.append(ac + '10'); count += 2 + len(ONE.findall(ac))
    bits = ''.join(out) + ('0111111111' if version == 2 else '1111111111'); bits += '0' * (-len(bits) % 32)
    x = bytearray(int(bits, 2).to_bytes(len(bits) // 8, 'big')); x[::2], x[1::2] = x[1::2], x[::2]
    return struct.pack('<4H', ((count + 1) // 2 + 31) // 32 * 32, 0x3800, q, version) + bytes(x)


@functools.lru_cache(200000)
def coarser(ac, q, q2):
    """AC codes for quantiser q -> for q2"""
    out = ''; run = 0
    for t in ONE.findall(ac):
        if t.startswith('000001') and len(t) == 22: r, lv = int(t[6:12], 2), int(t[12:], 2); lv -= 1024 * (lv > 511)
        else: r, lv = READ[t[:-1]]; lv = -lv if t[-1] == '1' else lv
        run += r; lv = round(lv * q / q2)
        if lv: out += code(run, lv); run = 0
        else: run += 1
    return out


def code(run, lv):
    c = CODES.get((run, abs(lv))); return c + '01'[lv < 0] if c else '000001' + format(run, '06b') + format(lv & 1023, '010b')


@functools.lru_cache(200000)
def codes(s, q):
    """8x8 samples (0 = middle grey) -> (DC, AC codes)"""
    if len(set(s)) == 1: return max(-512, min(508, s[0] * 4)), ''
    rows = [[sum(s[8 * j + i] * COS[u][i] for i in range(8)) for u in range(8)] for j in range(8)]; c = [sum(rows[j][u] * COS[v][j] for j in range(8)) for v in range(8) for u in range(8)]; ac = ''; run = 0
    for z in ZIGZAG[1:]:
        lv = max(-511, min(511, round(c[z] * 8 / QUANT[z] / q)))
        if not lv: run += 1; continue
        ac += code(run, lv); run = 0
    return max(-512, min(508, round(c[0] / 2 / 4) * 4)), ac


@functools.lru_cache(20000)
def samples(dc, ac, q):
    """(DC, AC codes) -> 8x8 samples"""
    if not ac: return (round(dc / 4),) * 64
    c = [0.0] * 64; c[0] = dc * 2.0; k = 0
    for t in ONE.findall(ac):
        if t.startswith('000001') and len(t) == 22: run, lv = int(t[6:12], 2), int(t[12:], 2); lv -= 1024 * (lv > 511)
        else: run, lv = READ[t[:-1]]; lv = -lv if t[-1] == '1' else lv
        k += run + 1; c[ZIGZAG[k]] = lv * QUANT[ZIGZAG[k]] * q / 8
    rows = [[sum(c[8 * v + u] * COS[u][x] for u in range(8) if c[8 * v + u]) for x in range(8)] for v in range(8)]
    return tuple(max(-128, min(127, round(sum(rows[v][x] * COS[v][y] for v in range(8))))) for y in range(8) for x in range(8))


def picture(data):
    """frame data -> grey picture (to look at; colours left out)"""
    q, version, B = split(data); im = Image.new('L', (W, H))
    for i in range(BLOCKS):
        mx, my, b = i // 6 // 15, i // 6 % 15, i % 6 - 2
        if b >= 0: im.paste(Image.frombytes('L', (8, 8), bytes(v + 128 for v in samples(*B[i], q))), (mx * 16 + b % 2 * 8, my * 16 + b // 2 * 8))
    return im


def overlay(data, light, mask, room):
    """lay the grey picture `light` over a frame where `mask` is set; only the 16x16 blocks it touches are coded again"""
    q, version, B = split(data); L, M = light.load(), mask.load(); new = {}
    for i in range(0, BLOCKS, 6):
        ox, oy = i // 6 // 15 * 16, i // 6 % 15 * 16
        if not mask.crop((ox, oy, ox + 16, oy + 16)).getbbox(): continue
        for b in range(6):
            s = samples(*B[i + b], q)
            if b < 2: s = tuple(round(v * (1 - M[ox + k % 8 * 2, oy + k // 8 * 2] / 255)) for k, v in enumerate(s))
            else:
                x, y = ox + b % 2 * 8, oy + (b - 2) // 2 * 8
                s = tuple(round(v + (L[x + k % 8, y + k // 8] - 128 - v) * M[x + k % 8, y + k // 8] / 255) for k, v in enumerate(s))
            new[i + b] = s
    for q2 in range(q, 64):        # the finest quantiser that fits the frame's sectors and the most words a frame of the original has
        x = join(q2, version, [codes(new[i], q2) if i in new else (dc, ac if q2 == q else coarser(ac, q, q2)) for i, (dc, ac) in enumerate(B)])
        if len(x) <= room and struct.unpack_from('<H', x)[0] <= WORDS: return x


# ---- the new pictures
def line(text, height, wide, bold=600):
    """one line of text as a mask; the films' dots are narrow (512 across a 4:3 screen), so letters are drawn 1.6 times as wide"""
    f = ImageFont.truetype(FONT, height * 4, layout_engine=ImageFont.Layout.BASIC); f.set_variation_by_axes([bold]) if hasattr(f, 'set_variation_by_axes') else None
    w = math.ceil(f.getlength(text)); im = Image.new('L', (w + 16, height * 5)); ImageDraw.Draw(im).text((8, 0), text, 255, f)
    return im.resize((round((w + 16) / 4 * 1.6 * wide), round(height * 5 / 4)), Image.Resampling.LANCZOS)


@functools.lru_cache(8)
def subtitle(text):
    """-> (grey picture, mask): white letters with a black edge; the last line lies in the black bar, a first of two on the edge of the picture"""
    light = Image.new('L', (W, H)); rows = text.split('|'); assert len(rows) <= 2, text
    for i, t in enumerate(rows):
        m = line(t, 14, 1); assert m.width <= 472, ('too long', t, m.width); t = Image.new('L', (W, H)); t.paste(m, ((W - m.width) // 2, 209 - 15 * (len(rows) - 1 - i))); light = ImageChops.lighter(light, t)
    return light, light.filter(ImageFilter.MaxFilter(3)).point(lambda v: min(255, v * 2))


# end of the opening: "SILENT MOEBIUS" dissolves into the growing title of this game, then all goes white. Brightness behind the title from frame 2915 on:
FLASH = [7, 24, 42, 60, 82, 97, 111, 127, 142, 160, 171, 183, 195, 206, 220, 228, 238, 245]
TITLE = range(2825, 2915 + len(FLASH))


def title(film, n):
    back = FLASH[n - 2915] if n >= 2915 else 0; level = min(1, (n - 2824) / 18); light = Image.new('L', (W, H), back)
    if level < 1:
        old = picture(film.frame(2824)); k = 1 - .00268 * (n - 2824); old = old.resize((round(W * k), round(H * k)), Image.Resampling.LANCZOS)
        light.paste(old.point(lambda v: round(v * (1 - level))), (round(255 - 255 * k), round(120 - 120 * k)))
    m = line('PHANTOM FALLEN ANGEL', 40, 1, 500); m = m.crop(m.getbbox()); w = 262 + 1.75 * (n - 2843); m = m.resize((round(w), round(w * .062)), Image.Resampling.LANCZOS)
    t = Image.new('L', (W, H)); t.paste(m, ((W - m.width) // 2 + 3, 122 - m.height // 2)); t = t.point(lambda v: round(v * level))
    if n >= 2915: t = t.filter(ImageFilter.GaussianBlur((n - 2914) * .3))
    light = ImageChops.lighter(light, Image.composite(Image.new('L', (W, H), 255), light, t)); area = Image.new('L', (W, H)); area.paste(255, (0, 96, W, 144))
    return light, area


def subtitles():
    """translation/films.tsv -> {film: {frame: text}}"""
    out = {}
    for r in open(SUBS, encoding='utf-8').read().split('\n'):
        if not r or r[0] == '#': continue
        name, a, b, text = r.split('\t'); at = out.setdefault(name, {})
        for n in range(round(float(a) * FPS) + 1, round(float(b) * FPS) + 1): assert n not in at, ('two at once', r); at[n] = text
    return out


def frame(film, n, text):
    data = film.frame(n); room = len(data)
    if film.name == 'OPENING' and n in TITLE: data = overlay(data, *title(film, n), room)
    return overlay(data, *subtitle(text), room) if text else data


def one(job):
    """up to 60 frames; kept in work/films, so that a new build only does the changed ones"""
    ex, disc, name, part = job; film = Film(ex, disc, name)
    key = hashlib.md5(open(os.path.abspath(__file__), 'rb').read() + repr((name, part)).encode() + b''.join(film.frame(n) for n, t in part)).hexdigest(); kept = ex + '/../work/films/' + key
    if os.path.exists(kept): return pickle.load(open(kept, 'rb'))
    out = [s for n, text in part for s in film.sectors(n, frame(film, n, text))]; os.makedirs(os.path.dirname(kept), exist_ok=True); pickle.dump(out, open(kept + '.tmp', 'wb')); os.replace(kept + '.tmp', kept); return out


def patch(ex, disc):
    """-> [(sector, its 2,048 bytes)] of all changed frames"""
    subs = subtitles(); subs.setdefault('OPENING', {}); [subs['OPENING'].setdefault(n, '') for n in TITLE]; jobs = []
    for name, at in subs.items():
        last = max(Film(ex, disc, name).at); assert max(at) <= last, (name, max(at), last); at = sorted(at.items()); jobs += [(ex, disc, name, [x for x in at if x[0] // 60 == k]) for k in sorted({x[0] // 60 for x in at})]
    with concurrent.futures.ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool: return [s for r in pool.map(one, jobs) for s in r]


class Film:
    def __init__(s, extract, disc, name):
        w = next(x for x in json.load(open(extract + '/layout.json')) if x['path'] == 'STR/%s.STR' % name); s.lba = w['lba']; s.at = {}; s.name = name
        with open(disc, 'rb') as f: f.seek(s.lba * SEC); s.raw = f.read(w['size'] // 2048 * SEC)
        for k in range(len(s.raw) // SEC):
            h = struct.unpack_from('<4HI', s.raw, k * SEC + 24)
            if h[0] == 0x160 and h[1] == 0x8001 and s.raw[k * SEC + 18] == 0x48: s.at.setdefault(h[4], []).append(k)
    def frame(s, n): return b''.join(s.raw[k * SEC + 56:k * SEC + 56 + DATA] for k in s.at[n])
    def sectors(s, n, data):
        """-> [(sector on the disc, its 2,048 bytes)]"""
        out = []
        for i, k in enumerate(s.at[n]):
            head = bytearray(s.raw[k * SEC + 24:k * SEC + 56]); struct.pack_into('<I', head, 12, len(data)); head[20:28] = data[:8]
            out.append((s.lba + k, bytes(head) + data[i * DATA:(i + 1) * DATA].ljust(DATA, b'\0')))
        return out


if __name__ == '__main__':
    ex, disc = sys.argv[1:3]
    if len(sys.argv) < 4:
        n = 0
        for x in json.load(open(ex + '/layout.json')):
            if not x['path'].startswith('STR/'): continue
            f = Film(ex, disc, x['path'][4:-4])
            for k in sorted(f.at)[5::97]: d = f.frame(k); j = join(*split(d)); assert d.startswith(j) and not any(d[len(j):]), (x['path'], k); n += 1
        print('ok', n, 'frames')
    else:
        film = Film(ex, disc, sys.argv[3]); subs = subtitles().get(film.name, {}); ns = list(map(int, sys.argv[5:])); sheet = Image.new('L', (4 * 480, -(-len(ns) // 4) * 360))
        for i, n in enumerate(ns): sheet.paste(picture(frame(film, n, subs.get(n, ''))).resize((480, 360)), (i % 4 * 480, i // 4 * 360))
        sheet.save(sys.argv[4])
