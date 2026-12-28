#!/usr/bin/env python3
"""Build the English disc of Silent Moebius: Gen'ei no Datenshi (PS1).

  build.py ORIGINAL.bin OUT.bin [SCRIPT.tsv]     default translation/script.tsv
  build.py --dump                                Japanese script with IDs -> work/script.txt (never commit it)

SCRIPT.tsv: ID <tab> English in the notation of text.py. The ID is taken from the Japanese text itself, so a text that occurs in several files
is translated once. ID@FILE overrides it for one file.
What changes on the disc:
  SLPS_018.03   letter hook and font (hook.py), its texts; same size, same place. Longer texts go into functions nobody calls (unused.py)
  *.BIN, *.BN2  the overlays with their texts, and the packed copies of them (the game reads the plain ones, at least at the start); a file that no longer fits is appended to the disc and its
                directory record changed. The game finds files by name.
Every text is found through pointers (strings.py); texts that grow are moved and the pointers changed."""
import collections, hashlib, os, re, shutil, struct, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bn2, hook, strings, text
import film, pictures
from unused import unused
from discio import Disc
from psx_sector import fix_form1

EXT = HERE + '/../extract'
EXE = 'SLPS_018.03'
AREA_END = 0x800E73E0        # fixed buffers of the game start here
SEC = 2352
ident = lambda raw: hashlib.sha1(raw).hexdigest()[:8]


def units(F):
    """{file: {offset of the first byte a pointer aims at: (offset of the text, raw, [(file, offset, kind)])}}, {file: [raw with no pointer]}"""
    R = {n: strings.refs(d) for n, (b, d) in F.items()}; out = {}; lost = {}
    for n, (b, d) in F.items():
        S = strings.strings(d); hit = collections.defaultdict(list); U = out[n] = {}; lost[n] = []
        for m in R:
            if m != n and not n.startswith('SLPS'): continue
            for o, k, a in R[m]:
                if b <= a < b + len(d): hit[a - b].append((m, o, k))
        for o, raw in S.items():
            if o + 2 in hit and o not in hit and raw[1] < 0x80: o += 2; raw = raw[2:]        # two bytes of a table that look like letters
            starts = [o - i for i in range(4) if o - i in hit and not any(d[o - i:o])]
            if starts: U[min(starts)] = (o, raw, [(i, hit[i]) for i in starts])
            else: lost[n].append((o, raw))
    return out, lost


def load_script(path):
    T = {}
    for l in open(path, encoding='utf-8'):
        l = l.rstrip('\n')
        if l and l[0] != '#': k, en = l.split('\t')[:2]; assert k not in T, k; T[k] = en
    return T


class Room:
    """free byte ranges; addresses, not offsets"""
    def __init__(s, ranges=()): s.r = sorted([list(x) for x in ranges])
    def take(s, n):
        fit = [x for x in s.r if x[1] - x[0] >= n]
        if not fit: return None
        x = min(fit, key=lambda x: x[1] - x[0]); a = x[0]; x[0] += n; return a


def translate(F, T, report=print):
    """-> {file: bytearray} with the English texts in place"""
    U, lost = units(F); D = {n: bytearray(d) for n, (b, d) in F.items()}; missing = 0
    code = [(hook.CODE, hook.CODE_END), (hook.FONT2, hook.FONT2_END)]
    spare = Room([r for r in unused(EXT, 128) if not any(r[0] < e and a < r[1] for a, e in code)])     # in the EXE: for the EXE and GAME.BIN
    for n, (b, d) in F.items():
        new = {}
        for u, (o, raw, at) in U[n].items():
            en = T.get('%s@%s' % (ident(raw), n), T.get(ident(raw)))
            if en is None: missing += 1; continue
            new[u] = d[u:o] + text.encode(en) + b'\0'
        for o, raw in lost[n]:
            en = T.get(ident(raw))
            if en is not None:
                x = text.encode(en)
                if len(x) > len(raw): report('nothing points at it and it does not fit, left in Japanese:', n, hex(b + o)); continue
                D[n][o:o + len(raw)] = x + b'\0' * (len(raw) - len(x))
        # the bytes the translated texts leave behind; the padding zeros between neighbours belong to them
        slots = sorted((b + u, b + U[n][u][0] + len(U[n][u][1]) + 1) for u in new); room = []
        for a, e in slots:
            if room and a - room[-1][1] < 4 and not any(d[room[-1][1] - b:a - b]): room[-1][1] = max(e, room[-1][1])
            else: room.append([a, e])
        for a, e in room: D[n][a - b:e - b] = bytes(e - a)
        room = Room(room); placed = {}; moved = 0
        for u in sorted(new, key=lambda u: -len(new[u])):
            x = new[u]
            a = placed.get(x) or room.take(len(x))
            if a is None and n.startswith('AREA'):
                a = b + len(D[n]); D[n] += x; assert a + len(x) <= AREA_END, n + ' is too long'
            elif a is None:
                a = spare.take(len(x)); assert a, n + ': no room left'; moved += len(x)
                D[EXE][a - 0x80010000:a - 0x80010000 + len(x)] = x
            if a not in placed.values() and b <= a < b + len(D[n]) : D[n][a - b:a - b + len(x)] = x
            placed[x] = a
            for start, refs in U[n][u][2]:
                to = a + start - u
                for m, off, kind in refs:
                    if kind == 'w': struct.pack_into('<I', D[m], off, to)
                    else:
                        struct.pack_into('<H', D[m], kind, (to + 0x8000) >> 16); struct.pack_into('<H', D[m], off, to & 0xffff)
        if new: report('%-18s %4d texts, %+6d bytes at the end, %5d bytes to the EXE' % (n, len(new), len(D[n]) - len(d), moved))
    report('%d places still Japanese; %d bytes left in the EXE' % (missing, sum(e - a for a, e in spare.r)))
    return D


def bcd(v): return v // 10 << 4 | v % 10


def append_file(path, data):
    lba = os.path.getsize(path) // SEC; data += bytes(-len(data) % 2048); n = len(data) // 2048
    with open(path, 'ab') as f:
        for i in range(n):
            a = lba + i + 150; s = bytearray(SEC); s[1:11] = b'\xff' * 10; s[12:16] = bytes((bcd(a // 4500), bcd(a // 75 % 60), bcd(a % 75), 2))
            s[16:24] = bytes((0, 0, 0x89 if i == n - 1 else 8, 0)) * 2; s[24:2072] = data[2048 * i:2048 * (i + 1)]; f.write(fix_form1(s))
    return lba


def write_files(out, files, sectors=()):
    """files: {path on the disc: bytes}; sectors: [(sector, bytes)]"""
    import json
    where = {x['path']: x for x in json.load(open(EXT + '/layout.json'))}; both = lambda v: struct.pack('<I', v) + struct.pack('>I', v)
    grown = {n: append_file(out, d) for n, d in files.items() if len(d) > -(-where[n]['size'] // 2048) * 2048}
    disc = Disc(out)
    for n, d in files.items():
        w = where[n]; old = both(w['lba']) + both(w['size']); lba = grown.get(n, w['lba'])
        if n not in grown: disc.write(lba, 0, d)
        if (lba, len(d)) != (w['lba'], w['size']):
            p = disc.m.find(old, 16 * SEC); assert p > 0, n; sec = p // SEC
            disc.write(sec, p - sec * SEC - 24, both(lba) + both(len(d)))
    for lba, d in sectors: disc.write(lba, 0, d)
    if grown: disc.write(16, 80, both(os.path.getsize(out) // SEC))
    disc.finish(); return grown


def main():
    F = strings.files(EXT)
    if sys.argv[1] == '--dump':
        U, lost = units(F); seen = {}
        for n in F:
            for o, raw, mark in sorted([(o, raw, '') for u, (o, raw, at) in U[n].items()] + [(o, raw, '!') for o, raw in lost[n]]):
                seen.setdefault(raw, []).append('%s:%x%s' % (n, F[n][0] + o, mark))
        with open(HERE + '/../work/script.txt', 'w', encoding='utf-8') as f:
            for raw, w in seen.items(): f.write('%s\t%s\t%s\t%s\n' % (ident(raw), w[0], len(w), text.show(raw)))
        assert len({ident(r) for r in seen}) == len(seen); return print(len(seen), 'texts')
    src, out = sys.argv[1:3]; T = load_script(sys.argv[3] if len(sys.argv) > 3 else HERE + '/../translation/script.tsv')
    D = translate(F, T)
    # the support skills' captions: 10 pointers (the last one is empty), then 10 bytes with their lengths in 16-pixel cells
    b, x = F['BIN/BATTLE.BIN'][0], D['BIN/BATTLE.BIN']; at = 0x8011074C - b
    for i in range(9):
        p = struct.unpack_from('<I', x, at + 4 * i)[0] - b; q = F['BIN/BATTLE.BIN'][1]; j = struct.unpack_from('<I', q, at + 4 * i)[0] - b
        assert q[at + 40 + i] * 2 == q.index(0, j) - j; x[at + 40 + i] = (x.index(0, p) - p + 1) // 2
    for a, x in hook.patches(): D[EXE][a - 0x80010000:a - 0x80010000 + len(x)] = x
    at = D[EXE].index(b'L.CHANG\0NAMI'); D[EXE][at:at + 7] = b'L.CHENG'        # result screen; everywhere else the game writes CHENG
    files = {EXE: open(EXT + '/' + EXE, 'rb').read()[:0x800] + bytes(D[EXE])}
    parts = {bytes(D[n]) for n in F if os.path.exists(EXT + '/' + n.replace('.BIN', '.BN2'))}
    with ProcessPoolExecutor(6) as p: packed = dict(zip(parts, p.map(bn2.pack, parts)))
    for n in F:
        m = n.replace('.BIN', '.BN2')
        if n != EXE and D[n] != F[n][1]: files[n] = bytes(D[n])
        if n == EXE or not os.path.exists(EXT + '/' + m): continue
        files[m] = bn2.repack(open(EXT + '/' + m, 'rb').read(), ([bytes(D['BIN/GAME.BIN'])] if n.startswith('AREA') else []) + [bytes(D[n])], packed)
    files.update(pictures.run(EXT)); shutil.copyfile(src, out); movies = film.patch(EXT, src); grown = write_files(out, files, movies); print(len(files), 'files and', len(movies), 'film sectors written,', len(grown), 'of them moved to the end')
    open(os.path.splitext(out)[0] + '.cue', 'w').write('FILE "%s" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n' % os.path.basename(out))


if __name__ == '__main__': main()
