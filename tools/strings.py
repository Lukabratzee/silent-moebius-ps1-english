#!/usr/bin/env python3
"""Find every Japanese string in the program files and everything that points at it.

  strings.py EXTRACT_DIR       summary, and the strings nobody points at

Program files: SLPS_018.03 (loaded at 0x80010000), BIN/GAME.BIN, BIN/BATTLE.BIN and AREA?/AREA??.BIN (overlays). A pointer is a plain 32-bit word
(script tables) or a lui + addiu pair (code); it may aim up to 3 bytes before the text (a small header of zeros)."""
import collections, glob, os, re, struct, sys

GAME, AREA = 0x800A23D0, 0x800C43D0
CH = rb'(?:[\x81-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]|[\x20-\x7e\n]|\xc3\xdd)'
RUN = re.compile(rb'(?<![\x81-\x9f\xe0-\xea])' + CH + rb'{2,}(?=\0)')
KANA = re.compile('[ぁ-んァ-ヶ一-龠々ー「」『』＜＞！？０-９Ａ-Ｚ]')


def files(root):
    """{name: (load address, bytes)}"""
    out = {'SLPS_018.03': (0x80010000, open(root + '/SLPS_018.03', 'rb').read()[0x800:])}
    for f in sorted(glob.glob(root + '/BIN/*.BIN') + glob.glob(root + '/AREA*/*.BIN')):
        n = os.path.relpath(f, root).replace(os.sep, '/'); out[n] = (GAME if n.startswith('BIN') else AREA, open(f, 'rb').read())
    return out


def strings(d):
    """{offset: bytes}"""
    out = {}
    for m in RUN.finditer(d):
        try: t = m[0].replace(b'\xc3\xdd', b'..').decode('cp932')
        except UnicodeDecodeError: continue
        n = len(KANA.findall(t))
        if n >= 2 and n * 2 >= len(re.sub('[!-~ \u3000]', '', t)): out[m.start()] = m[0]
    return out


def refs(d):
    """[(offset, kind, address)]: kind 'w' word, or the offset of the lui"""
    W = struct.unpack('<%dI' % (len(d) // 4), d[:len(d) // 4 * 4]); out = []; hi = {}
    for k, w in enumerate(W):
        if 0x80010000 <= w < 0x80200000: out.append((4 * k, 'w', w))
        op = w >> 26; s = w >> 21 & 31
        if op == 15: hi[w >> 16 & 31] = (4 * k, w & 0xffff)
        elif op == 9 and s in hi and 4 * k - hi[s][0] < 128:
            out.append((4 * k, hi[s][0], (hi[s][1] << 16) + ((w & 0xffff) ^ 0x8000) - 0x8000))
    return out


if __name__ == '__main__':
    F = files(sys.argv[1]); R = {n: refs(d) for n, (b, d) in F.items()}
    for n, (b, d) in F.items():
        S = strings(d); hit = collections.defaultdict(list)
        # only the EXE's texts are pointed at from other files. GAME.BIN has a table of addresses inside the areas (0x800C10C8): not text, although some match one
        for m in R:
            if m != n and not n.startswith('SLPS'): continue
            for o, k, a in R[m]: hit[a - b].append((m, o, k))
        lost = [o for o in S if not any(o - i in hit and not any(d[o - i:o]) for i in range(4))]
        print('%-18s %6d bytes, ends %x: %4d strings %6d bytes, %3d with no pointer' % (n, len(d), b + len(d), len(S), sum(map(len, S.values())), len(lost)))
        for o in lost[:4]: print('      %x %s' % (o + b, S[o].decode('cp932')[:70].replace('\n', '/')))
