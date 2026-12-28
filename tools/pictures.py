#!/usr/bin/env python3
"""The pictures with Japanese text, redrawn in English from the player's own disc.

  pictures.py EXTRACT_DIR OUT_DIR     draw them all and save PNGs to look at (and check the archive code)

Every .PAC is an archive like .BN2 (see bn2.py); an entry's word at +4 says 3 = packed, 0 = stored. The pictures are plain TIMs, 4 or 8 bits.
All drawing is done in palette numbers of the original picture, sizes and places stay the same, so no program code changes."""
import glob, os, struct, sys, zlib
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
import bn2

HERE = os.path.dirname(os.path.abspath(__file__)); ROBOTO = HERE + '/../assets/RobotoCondensed.ttf'


# ---- archives and TIMs
def name_at(d, a): return bytes(c ^ (0x40 if 0x40 <= c < 0x80 else 0xC0) if c else 0 for c in d[a - 28:a - 16]).split(b'\0')[0].decode('latin1')
def content(d, a, size, packed): return bn2.unpack(d, a + 16)[0] if struct.unpack_from('<I', d, a + 4)[0] == 3 else d[a + 16:a + 16 + size]


def replace(d, new, packed={}):
    """archive d with new contents {entry number: bytes}; all other entries are copied as they are"""
    E = bn2.entries(d); out = bytearray(d[:4 + 4 * len(E)]); ends = [a - 28 for a, _, _ in E[1:]] + [len(d)]
    for k, ((a, _, _), end) in enumerate(zip(E, ends)):
        blob = bytearray(d[a - 28:end])
        if k in new:
            x = new[k]; p = packed.get(x) or bn2.pack(x); packed[x] = p; assert bn2.unpack(p)[0] == x
            blob = blob[:44]; struct.pack_into('<II', blob, 12, len(x), len(p)); struct.pack_into('<I', blob, 28, (len(p) + 3 & ~3) + 16); struct.pack_into('<I', blob, 32, 3)
            blob += p + b'0123'[:-len(p) % 4]
        struct.pack_into('<I', out, 4 + 4 * k, len(out) + 28); out += blob
    return bytes(out)


class Tim:
    def __init__(s, d):
        s.d = d; n, _, _, w, h = struct.unpack_from('<I4H', d, 8); s.pal = struct.unpack_from('<%dH' % (w * h), d, 20); s.at = 8 + n + 12
        w, s.h = struct.unpack_from('<2H', d, s.at - 4); s.bits = 4 << (d[4] & 7); s.w = w * 16 // s.bits; raw = d[s.at:s.at + s.w * s.h * s.bits // 8]
        s.im = Image.frombytes('L', (s.w, s.h), bytes(v for b in raw for v in (b & 15, b >> 4)) if s.bits == 4 else raw)       # palette numbers
    def bytes(s):
        p = s.im.tobytes(); p = p if s.bits == 8 else bytes(a | b << 4 for a, b in zip(p[::2], p[1::2])); return s.d[:s.at] + p + s.d[s.at + len(p):]
    def rgb(s, i): c = s.pal[i]; return (c & 31) << 3, (c >> 5 & 31) << 3, (c >> 10 & 31) << 3
    def near(s, c): return min(range(min(len(s.pal), 1 << s.bits)), key=lambda i: sum((a - b) ** 2 for a, b in zip(s.rgb(i), c)) + (999 if s.pal[i] == 0 and c != (0, 0, 0) else 0))
    def show(s): o = Image.new('RGB', s.im.size); o.putdata([s.rgb(i) for i in s.im.tobytes()]); return o


# ---- pixel letters (Spleen)
def spleen(name):
    out = {}; lines = iter(open(HERE + '/../assets/spleen-%s.bdf' % name, encoding='latin1'))
    for l in lines:
        if l.startswith('ENCODING'): code = int(l.split()[1])
        if l.startswith('BITMAP'):
            rows = []
            for l in lines:
                if l.startswith('ENDCHAR'): break
                rows.append(int(l, 16) << (8 - 4 * len(l.strip())) & 0xFF if len(l.strip()) < 3 else int(l, 16))
            if 32 <= code < 127: out[chr(code)] = rows
    return out
PIX = {}


def pixels(text, font, step=None, trim=False):
    """mask of a line of pixel letters, cropped to the ink; trim: letters as wide as they are"""
    if font not in PIX: PIX[font] = spleen(font)
    fw, fh = map(int, font.split('x')); G = PIX[font]; x = 0; m = Image.new('L', (len(text) * max(step or 0, fw) + 8, fh))
    for c in text:
        cols = [i for i in range(8) if any(r >> 7 - i & 1 for r in G[c])] or [0, 1, 2]; a, w = (cols[0], cols[-1] - cols[0] + 1) if trim else (0, fw)
        for y, r in enumerate(G[c]):
            for i in range(8 - a):
                if r << a + i & 0x80: m.putpixel((x + i, y), 255)
        x += (w + 1) if trim else (step or fw)
    return m.crop(m.getbbox())


def put(im, mask, cx, cy, colour):
    x, y = round(cx - mask.width / 2), round(cy - mask.height / 2); assert x >= 0 and y >= 0 and x + mask.width <= im.width and y + mask.height <= im.height, (im.size, mask.size, x, y)
    im.paste(colour, (x, y), mask)


# ---- smooth letters (Roboto Condensed), slanted like the original
def line(text, size, weight=500, slant=.2):
    k = 4; f = ImageFont.truetype(ROBOTO, size * k, layout_engine=ImageFont.Layout.BASIC); f.set_variation_by_axes([weight]); w = int(f.getlength(text)); a, de = f.getmetrics(); h = a + de
    m = Image.new('L', (w + int(h * slant) + 4 * k, h)); ImageDraw.Draw(m).text((k, 0), text, 255, font=f)
    m = m.transform(m.size, Image.AFFINE, (1, slant, -slant * a, 0, 1, 0), Image.BILINEAR); return m.resize((m.width // k, m.height // k), Image.BOX)


def cards(size, lines, font=14, weight=500):
    """lines: [(centre y, text) or (centre y, text, size)] centred on a black card; 16 greys"""
    im = Image.new('L', size)
    for y, t, *f in lines:
        s = f[0] if f else font; m = line(t, s, weight)
        while m.width > size[0]: s -= 1; m = line(t, s, weight)
        im.paste(255, ((size[0] - m.width) // 2, max(0, min(size[1] - m.height, round(y - m.height / 2)))), m)
    return im.point(lambda v: (v + 8) // 17)


def spread(size, text, font=14, weight=500):
    """a card of evenly spaced lines; an empty line is half as high"""
    T = text.split('|'); u = [1 if t else .5 for t in T]; step = min(26, size[1] / sum(u)); y = (size[1] - step * sum(u)) / 2; out = []
    for t, k in zip(T, u):
        if t: out.append((y + step * k / 2, t))
        y += step * k
    return cards(size, out, font, weight)


TELOP = ["A.D. 1999.|An unprecedented disaster, the|Silent Crisis, strikes the Earth.|Mankind faces extinction.",
    "Mankind seemed to be doomed.|But some escaped the disaster,|gathered in cities that|the spirits protected,|and rebuilt civilization.|They never stopped advancing,|and now their science|surpasses that of the past.",
    "Tokyo above all, thanks to its|advanced computer technology,|has become a huge megalopolis.||But in that city,|bizarre murders occur one after|another, and people live in fear.",
    "3rd Attraction:|these strange incidents,|known as Creature Traps,|are caused by monsters|from another world:|the Lucifer Hawks.",
    "Lucifer Hawks live on Nemesis,|a planet in a parallel world.|The Silent Crisis|opened the way for them:|they cross space and time|and prey on human beings.",
    "Beings of magic, so savage|that ordinary weapons|alone could hardly|drive them back.",
    "And so, to protect the city|and its people from them,||magic, sorcery, psychic powers, electronics:||people with all kinds of special abilities|were secretly brought together...",
    "The special police against Lucifer Hawks,||Attacked Mystification Police|Department,||was formed.",
    "Known as the AMP.||Today|these women are the only ones|who can stand up to the Lucifer Hawks.",
    "The year is||A.D. 2027."]

STAFF = [(30, None, '"Silent Möbius: Phantom Fallen Angel"'), (133, None, 'CAST'),
    (185, 'Katsumi Liqueur', 'Naoko Matsui'), (211, 'Kiddy Phenil', 'Hiromi Tsuru'), (237, 'Nami Yamigumo', 'Chieko Honda'), (263, 'Yuki Saiko', 'Maya Okamoto'),
    (289, 'Lebia Maverick', 'Miho Nagahori'), (315, 'Lum Cheng', 'Akiko Hiramatsu'), (341, 'Stefan', 'Mitsuru Miyamoto'), (367, '', 'Hiroki Takahashi'), (445, None, 'STAFF'),
    (496, 'Original Story & Supervision', 'Kia Asamiya (Studio Tron)'), (522, 'Chief Director & Storyboards', 'Michitaka Kikuchi (Studio Tron)'),
    (574, 'Animation Director & Direction', 'Masanori Nishii (Minamimachi Bugyosho)'), (600, 'Creature Design', 'Yasuhiro Moriki'), (626, 'Guest Character Design', 'Seiki Tanaka'),
    (652, 'Scenario', 'Yuko Nakada'), (678, 'Literary Advisor', 'Katsuhiko Takayama (Hiroyuki Kawasaki Script Lab)'), (704, 'Key Animation', 'Masanori Nishii   Norikatsu Nakano'),
    (730, '', 'Akira Takada   Toshinari Yamashita'), (756, '', 'Ryuta Nakahara'), (782, 'Animation', 'Zero-G Room'), (808, '', 'Anime Torotoro'), (834, 'Colour Setting', 'Takuya Kawami'),
    (860, 'Digital Colouring', 'Yukari Fujiki   Keiko Horio'), (886, '', 'Sayuri Tanigawa   Yoshimi Saito'), (912, 'Rendering & Digital Effects', 'Yutaka Nagaushi'),
    (938, 'Art Director', 'Eiji Iwase'), (964, 'Backgrounds', 'Studio Tulip'), (990, '', 'Toshiko Kaizu   Hitomi Ogawa'), (1016, '', 'Sachiko Niimura   Toyoko Wada'),
    (1042, '', 'Yumiko Ozeki   Kazue Chiba'), (1068, 'Sound Director', 'Toshiki Kameyama'), (1094, 'Sound Production', 'Omnibus Promotion'),
    (1120, 'Sound Effects', 'Masahiro Shoji (Fizz Sound Creation)'), (1146, 'Recording Studio', 'Tokyo TV Center'), (1172, 'Animation Producer', 'Motoki Ueda (Radix)'),
    (1224, 'Music', 'Kenichi Sudo'), (1250, 'Music Cooperation', 'Shunji Inoue (AYERS)'), (1302, 'Production Cooperation', 'Shinichiro Yokoyama (Sotsu Agency)'),
    (1354, 'Publicity', 'Shoji Kawagoe'), (1380, '', 'Jun Kumagai'), (1432, 'Publicity Cooperation', 'Shinichi Matsuoka (Dan)'), (1458, 'Press', 'Mitsuyo Sasaki (Spice Communications)'),
    (1484, 'Special Thanks', 'Soichi Tsuji (Kadokawa Shoten, Comic Dragon)'), (1510, '', 'Tohoru Tsukishima'),
    (1562, 'Executive Producer', 'Kazumi Kawashiro'), (1588, 'Producers', 'Y. Ueno'), (1614, '', 'Jinichiro Koyama'),
    (1666, 'Game Production', 'Tecno Soft'), (1692, 'Animation Production', 'Radix'), (1718, 'Planning & Production', 'Bandai Visual')]


def staff():
    """one picture of 512 x 1792 cut into four"""
    im = Image.new('L', (512, 1792))
    for y, a, b in STAFF:
        for t, right in ((a, 248), (b, None)):
            if not t: continue
            s = 15; m = line(t, s)
            while m.width > (500 if a is None else 244): s -= 1; m = line(t, s)
            im.paste(255, ((512 - m.width) // 2 if a is None else right - m.width if right else 262, y - m.height // 2 + 5), m)
    return im.point(lambda v: (v + 8) // 17)


def copyright(w, h, size):
    """two lines; the first is twice as wide as the picture and continues in the third row"""
    A, B = '©1998 Studio Tron, Kadokawa Shoten / Bandai Visual, Sotsu Agency, TV Tokyo', '©1998 Tecno Soft / Bandai Visual'
    row = h // 3; im = Image.new('L', (w, h)); x = 6; a = line(A, size, 400); wide = Image.new('L', (2 * w, row)); assert a.width + x <= 2 * w, a.width
    wide.paste(a, (x, (row - a.height) // 2)); im.paste(wide.crop((0, 0, w, row)), (0, 0)); im.paste(wide.crop((w, 0, 2 * w, row)), (0, 2 * row))
    b = line(B, size, 400); im.paste(b, (x, row + (row - b.height) // 2)); return im.point(lambda v: (v + 8) // 17)


# ---- the title logo: straight strokes, slanted cuts, two long tails, like the Japanese one. Boxes of 10 x 10 per letter
LOGO = {'S': [(10, 0), (1.5, 0), (0, 1.4), (0, 5.4), (1.2, 6.2), (6.6, 6.2), (6.6, 7.4), (0, 7.4), (0, 10), (8.6, 10), (10, 8.7), (10, 4.6), (8.8, 3.8), (3.4, 3.8), (3.4, 2.6), (10, 2.6)],
    'I': [(1, 0), (9, 0), (9, 10), (1, 10)], 'L': [(0, 0), (3.4, 0), (3.4, 7.2), (10, 5.6), (10, 8.4), (3.4, 10), (0, 10)],
    'E': [(0, 0), (10, 0), (10, 2.6), (3.4, 2.6), (3.4, 3.8), (8.8, 3.8), (8.8, 6.2), (3.4, 6.2), (3.4, 7.4), (10, 7.4), (10, 10), (0, 10)],
    'N': [(0, 0), (3.2, 0), (6.8, 5), (6.8, 0), (10, 0), (10, 10), (7, 10), (3.2, 4.8), (3.2, 10), (0, 10)],
    'T': [(0, 0), (10, 0), (10, 2.8), (6.7, 2.8), (6.7, 10), (3.3, 10), (3.3, 2.8), (0, 2.8)],
    'M': [(0, 0), (2.8, 0), (5, 3.6), (7.2, 0), (10, 0), (10, 10), (7.4, 10), (7.4, 4.6), (5, 8.2), (2.6, 4.6), (2.6, 10), (0, 10)],
    'O': [(1.5, 0), (8.5, 0), (10, 1.4), (10, 8.6), (8.5, 10), (1.5, 10), (0, 8.6), (0, 1.4)], 'B': [(0, 0), (8.4, 0), (9.6, 1.2), (9.6, 4), (8.7, 4.9), (10, 6), (10, 8.8), (8.7, 10), (0, 10)],
    'U': [(0, 0), (3.4, 0), (3.4, 7.3), (6.6, 7.3), (6.6, 0), (10, 0), (10, 8.6), (8.5, 10), (1.5, 10), (0, 8.6)]}
HOLES = {'O': [[(3.4, 2.7), (6.6, 2.7), (6.6, 7.3), (3.4, 7.3)]], 'B': [[(3.4, 2.4), (6.4, 2.4), (6.4, 3.9), (3.4, 3.9)], [(3.4, 6.1), (6.7, 6.1), (6.7, 7.6), (3.4, 7.6)]]}


def logo_mask():
    k = 4; im = Image.new('L', (480 * k, 112 * k)); d = ImageDraw.Draw(im); x = 9; top, h = 23, 58
    W = {'I': 19, 'M': 44, ' ': 7}
    text = 'SILENT MOBIUS'; tw = sum(W.get(c, 34) + 3 for c in text) - 3; x = (480 - tw) / 2 + 2
    P = lambda pts, x0, w: [(k * (x0 + px * w / 10 + (5 - py) * .9), k * (top + py * h / 10)) for px, py in pts]
    for n, c in enumerate(text):
        w = W.get(c, 34)
        if c != ' ':
            d.polygon(P(LOGO[c], x, w), fill=255)
            for q in HOLES.get(c, ()): d.polygon(P(q, x, w), fill=0)
            if n == 0: d.polygon(P([(0, 7.4), (6, 7.4), (6, 10), (-2.2, 13.4), (-2.2, 10.8), (0, 10)], x, w), fill=255)        # the tails
            if n == len(text) - 1: d.polygon(P([(4, 7.4), (10, 7.4), (10, 10), (11.8, 12), (11.8, 14.2), (4, 10)], x, w), fill=255)
            if c == 'O':
                for a in (1.2, 5.6): d.polygon(P([(a, -2.6), (a + 3.2, -2.6), (a + 3.2, -.7), (a, -.7)], x, w), fill=255)
        x += w + 3
    return im.resize((480, 112), Image.BOX)


def title(grey, red):
    """grey: smlogo_0, two halves of 240 x 112 one above the other (outline and dark fill); red: smlogo_1, the texture laid over it 4 pixels up and left"""
    m = logo_mask(); solid = m.point(lambda v: 255 * (v > 127)); inner = solid.filter(ImageFilter.MinFilter(3)); dark = grey.near((0x38, 0x30, 0x30)); O = grey.im
    old = Image.new('L', (480, 112)); old.paste(O.crop((0, 0, 240, 112)), (0, 0)); old.paste(O.crop((0, 112, 240, 224)), (240, 0))
    empty = 15; light = max(range(15), key=lambda i: sum(grey.rgb(i)))
    # texture for the fill: the original's own pixels, taken from the nearest filled place in the same row pattern
    def texture(src, ok):
        rows = [[src.getpixel((x, y)) for x in range(480) if ok(src, x, y)] for y in range(112)]; best = max(rows, key=len); good = [r for r in rows if len(r) > 120] or [best]
        t = Image.new('L', (480, 112))
        for y in range(112):
            r = good[y % (2 * len(good)) if y % (2 * len(good)) < len(good) else 2 * len(good) - 1 - y % (2 * len(good))]
            for x in range(480): j = x % (2 * len(r)); t.putpixel((x, y), r[j if j < len(r) else 2 * len(r) - 1 - j])
        return t
    bright = {i for i in range(16) if sum(grey.rgb(i)) > 300}
    new = Image.new('L', (480, 112), empty)
    new.paste(texture(old, lambda s, x, y: s.getpixel((x, y)) != empty and s.getpixel((x, y)) not in bright), (0, 0), solid)
    new.paste(light, (0, 0), ImageChops.subtract(solid, inner))
    sub = Image.new('L', (480, 20))
    x = 0
    for c in 'PHANTOM FALLEN ANGEL':
        g = line(c, 15, 400, 0) if c != ' ' else None
        if g: b = g.getbbox(); sub.paste(g.crop((b[0], 0, b[2], g.height)), (x, 0)); x += b[2] - b[0] + 5
        else: x += 9
    b = sub.getbbox(); sub = sub.crop(b); greys = sorted((i for i in range(15) if abs(grey.rgb(i)[0] - grey.rgb(i)[2]) < 60), key=lambda i: sum(grey.rgb(i)))
    x0, y0 = (480 - sub.width) // 2, 94
    for y in range(sub.height):
        for x in range(sub.width):
            v = sub.getpixel((x, y))
            if v > 40: new.putpixel((x0 + x, y0 + y), greys[min(len(greys) - 1, v * len(greys) // 256)])
    grey.im = Image.new('L', (240, 224), empty); grey.im.paste(new.crop((0, 0, 240, 112)), (0, 0)); grey.im.paste(new.crop((240, 0, 480, 112)), (0, 112))
    fill = Image.new('L', (480, 112), 0); fill.paste(texture(red.im, lambda s, x, y: s.getpixel((x, y)) != 0), (0, 0), inner)
    red.im = ImageChops.offset(fill, -4, -4)


# ---- the battle panel: the game cycles the colours of a label from left to right, so the letters keep the numbers of their column
def label(im, x, y, text, font, w, h, cols):
    m = pixels(text, font, trim=True); assert m.width <= w, (text, m.width); d = ImageDraw.Draw(im); d.rectangle((x, y, x + w - 1, y + h - 1), 0); ox = x + (w - m.width) // 2; oy = y + (h - m.height) // 2
    for j in range(m.height):
        for i in range(m.width):
            if m.getpixel((i, j)): im.putpixel((ox + i, oy + j), cols[ox + i - x])


def battle(t):
    im = t.im
    for k, text in enumerate(('MELEE', 'RANGED', 'PHYS.DEF', 'MIND DEF', 'BIND', 'BARRIER')):
        x, y, w, h = 25, 1 + 14 * k, 58, 11; cols = []
        for i in range(w):
            c = [im.getpixel((x + i, y + j)) for j in range(h)]; c = [v for v in c if v]; cols.append(max(set(c), key=c.count) if c else None)
        seen = [i for i in range(w) if cols[i] is not None]; cols = [cols[min(seen, key=lambda s: abs(s - i))] for i in range(w)]
        label(im, x, y, text, '6x12', w, h, cols)
    for k, text in enumerate(('NAVIGATE', 'ACCELERATE', 'JAMMING', 'ESCAPE', 'STOSSWIND', 'PSI ASSIST', 'PSI SHIELD', 'PSI BOOST', 'TREATMENT', 'RING')):
        label(im, 1, 85 + 12 * k, text, '5x8', 62, 10, [im.getpixel((0, 84))] * 62)


# ---- shop signs and posters: [clear what, [(text, font, centre x, centre y, colour)]]
def sign(rects, texts):
    def f(t):
        d = ImageDraw.Draw(t.im)
        for x0, y0, x1, y1, bg in rects:
            if bg == 'row':
                for y in range(y0, y1 + 1): d.line((x0, y, x1, y), t.im.getpixel((x0, y)))
            else: d.rectangle((x0, y0, x1, y1), t.near(bg))
        for s, font, x, y, c in texts: put(t.im, pixels(s, font), x, y, t.near(c))
    return f


def ticker(t):
    m = Image.new('L', (128, 16)); put(m, pixels('ACID RAIN 200%!', '8x16'), 64, 8, 255); t.im.paste(t.near((16, 24, 24)), (0, 0) + t.im.size); t.im.paste(t.near((232, 152, 16)), (0, 0), m.transpose(Image.ROTATE_270))


syllable = lambda s: sign([(3, 4, 28, 28, 'row')], [(s, '8x16', 16, 16, (248, 224, 32))])
BLACK, S, M, L = (0, 0, 0), '5x8', '6x12', '8x16'
SIGNS = {  # by the CRC32 of the palette numbers: some names are used twice
    0xe8f2ceed: sign([(2, 1, 30, 15, (208, 184, 152))], [('SALE', M, 16, 8, (112, 72, 40))]),                                           # kan_00 "special price"
    0x8a498399: sign([(3, 2, 28, 28, (176, 160, 160))], [('PEER', M, 16, 9, (160, 24, 40)), ('LESS', M, 16, 21, (160, 24, 40))]),       # kan_01 "without equal"
    0xad70db7a: sign([(1, 1, 30, 30, (208, 136, 16))], [('MAKE', S, 16, 6, (112, 64, 8)), ('JAPAN', S, 16, 16, (112, 64, 8)), ('INDIA', S, 16, 26, (112, 64, 8))]),   # kan_02 "plan to turn Japan into India", a song
    0xaf3076fe: sign([(1, 4, 30, 27, (8, 72, 72))], [('PEACE', S, 16, 11, (120, 184, 160)), ('GATE', S, 16, 21, (120, 184, 160))]),     # kan_05
    0x95cb55d2: sign([(2, 1, 13, 14, 'row'), (18, 17, 29, 30, 'row'), (17, 1, 29, 14, 'row'), (2, 17, 14, 30, 'row')],
        [('CO', M, 8, 8, (96, 56, 24)), ('MP', M, 24, 8, (96, 56, 24)), ('UT', M, 8, 24, (96, 56, 24)), ('ER', M, 24, 24, (96, 56, 24))]),    # kan_07 "electronic brain"
    0x326097c7: sign([(8, 4, 23, 27, (224, 224, 224)), (4, 8, 27, 23, (224, 224, 224))], [('VEG', M, 16, 16, (16, 72, 160))]),                                           # kan_01 "greens"
    0x94f286a9: sign([(9, 2, 22, 15, 'row'), (6, 16, 24, 30, 'row')], [('MAH', S, 16, 9, (232, 176, 120)), ('JONG', S, 16, 23, (232, 176, 120))]),    # kan_02
    0x370ebe3a: sign([(2, 2, 29, 29, BLACK)], [('NO', M, 16, 9, (0, 232, 232)), ('MERCY', S, 16, 22, (232, 24, 40))]),                  # neon_01
    0xd1dd63ac: sign([(2, 17, 9, 29, BLACK), (22, 18, 29, 29, BLACK), (2, 21, 29, 29, BLACK)], [('DRAGON', S, 16, 25, (232, 40, 24))]),                                                 # neon_02 "fire dragon"
    0xfaffb788: sign([(1, 7, 62, 23, (40, 0, 16))], [('MATSUTAKE', M, 32, 15, (216, 56, 120))]),                                        # neon_d "Matsutake Electric"
    0x1806dc89: sign([(8, 3, 23, 60, BLACK)], [(c, L, 16, 11 + 14 * k, (232, 104, 24)) for k, c in enumerate('SALE')]),                 # neon_d2 "discount shop"
    0x880493c8: sign([(2, 2, 13, 14, BLACK), (18, 2, 29, 14, BLACK), (2, 18, 13, 29, BLACK), (18, 18, 29, 29, BLACK)],
        [('B', L, 8, 8, (248, 224, 24)), ('O', L, 24, 8, (248, 176, 24)), ('L', L, 8, 24, (240, 120, 24)), ('T', L, 24, 24, (240, 32, 24))]),   # neon_c "quick as lightning"
    0xaf2b62bd: sign([(1, 1, 30, 14, (240, 224, 168)), (1, 17, 30, 31, (24, 72, 144))], [('FINAL', S, 16, 8, (208, 24, 32)), ('WEAPON', S, 16, 24, (120, 184, 232))]),  # robo_00
    0xa18014cd: sign([(3, 4, 25, 27, (208, 208, 208))], [('MIND', S, 14, 11, (72, 72, 72)), ('FIRE', S, 14, 21, (72, 72, 72))]),        # kyuto_04 "beware of fire"
    0x719835f0: sign([(31, 24, 46, 46, 'row')], [('BE', M, 38, 30, (120, 136, 48)), ('AR', M, 38, 40, (120, 136, 48))]),                # bear
    0x7e15eb4c: syllable('DO'), 0x1226c635: syllable('DOU'), 0x30566a3d: syllable('KIN'), 0x1f244538: syllable('RI')}                   # one shop name on four plates


def drawn(t):
    def f(old): old.im = t
    return f


def jobs(name, t):
    """the drawing for one picture, or None"""
    n = name.split('.')[0]; size = (t.w, t.h)
    if n.startswith('telop_'): return drawn(spread(size, TELOP[int(n[6:])]))
    if n == 'credit0': return drawn(cards(size, [(22, 'Original Story', 16), (70, 'Kia Asamiya', 20)]))
    if n == 'credit1': return drawn(cards(size, [(22, 'Director & Storyboards', 16), (70, 'Michitaka Kikuchi', 20)]))
    if n == 'credit2': return drawn(cards(size, [(20, 'Planning & Production', 16), (60, 'Bandai Visual Co., Ltd.', 20)]))
    if n.startswith('staff_'): i = int(n[6:]); return drawn(staff().crop((0, 512 * i, 512, 512 * i + t.h)))
    if n == 'copy_r': return drawn(copyright(240, t.h, 13))
    if n == 'win_tim0' and size == (256, 252): return battle
    if n == 'jimaku_b': return ticker
    return SIGNS.get(zlib.crc32(t.im.tobytes()))


def run(extract, save=None):
    """{path of the .PAC: new contents}"""
    out = {}; done = {}; packed = {}
    for f in sorted(glob.glob(extract + '/**/*.PAC', recursive=True)):
        d = open(f, 'rb').read(); new = {}; logo = {}
        for k, e in enumerate(bn2.entries(d)):
            n = name_at(d, e[0])
            if not n.endswith('.tim'): continue
            x = content(d, *e)
            if x[:4] != b'\x10\0\0\0' or not x[4] & 8 or x[4] & 7 > 1: continue
            if (n, x) in done:
                if done[n, x]: new[k] = done[n, x]
                continue
            if n.startswith('smlogo_'):
                logo[n] = k, Tim(x)
                if len(logo) == 2:
                    title(logo['smlogo_0.tim'][1], logo['smlogo_1.tim'][1])
                    for q, (i, t) in logo.items():
                        new[i] = t.bytes()
                        if save: t.show().save('%s/%s.png' % (save, q[:-4]))
                continue
            t = Tim(x); job = jobs(n, t)
            if job:
                size = t.im.size; job(t); assert t.im.size == size, n
                if save: t.show().save('%s/%s_%s.png' % (save, os.path.basename(f)[:-4], n[:-4]))
            done[n, x] = t.bytes() if job else None
            if job: new[k] = done[n, x]
        if new: out[os.path.relpath(f, extract).replace(os.sep, '/')] = replace(d, new, packed)
    return out


if __name__ == '__main__':
    for f in glob.glob(sys.argv[1] + '/**/*.PAC', recursive=True): d = open(f, 'rb').read(); assert replace(d, {}) == d, f
    os.makedirs(sys.argv[2], exist_ok=True); o = run(sys.argv[1], sys.argv[2])
    for f, x in o.items(): print(f, os.path.getsize(sys.argv[1] + '/' + f), '->', len(x))
