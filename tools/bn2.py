#!/usr/bin/env python3
"""The .BN2 archives of Silent Moebius: packed copies of the .BIN program files next to them. The game loads these.

  bn2.py EXTRACT_DIR      self-check: unpack, compare with the .BIN files, rebuild

u32 count, count x u32 offset; each offset points 28 bytes past the start of its entry:
  -28 name, 12 bytes (letters and dot ^ 0xC0 / 0x40), -16 u32 size, -12 u32 packed size, -8 file date and time, -4 u16 3, u16 2
  +0 u32 packed size rounded up to 4, plus 16, +4 u32 3, +8 u16 9, u16 1 if another entry follows, +12 u32 0, +16 packed data (filled up with "0123")
Packed data: flag words of 16 bits, lowest bit first; the next word is read as soon as the last bit is used.
  1          one byte as it is
  0 0 a b    copy ab + 2 bytes, distance in the next byte (never 0: the game does not read that as 256)
  0 1        two bytes d, e: distance d | (e & 0xF8) << 5, length (e & 7) + 2; if e & 7 is 0 a third byte follows: length - 1, 0 = end"""
import glob, os, struct, sys


def unpack(d, i=0):
    """-> (data, position after it)"""
    out = bytearray(); flags, left = d[i] | d[i + 1] << 8, 16; i += 2
    def bit():
        nonlocal flags, left, i
        b = flags & 1; flags >>= 1; left -= 1
        if not left: flags, left = d[i] | d[i + 1] << 8, 16; i += 2
        return b
    while True:
        if bit(): out.append(d[i]); i += 1; continue
        if bit():
            back, n = d[i] | (d[i + 1] & 0xF8) << 5, (d[i + 1] & 7) + 2; i += 2
            if n == 2:
                n = d[i] + 1; i += 1
                if n == 1: return bytes(out), i
                if n == 2: continue
        else: n = bit() * 2; n += bit() + 2; back = d[i]; i += 1
        assert 0 < back <= len(out), ('distance', hex(i), back, len(out))
        for _ in range(n): out.append(out[-back])


def pack(d):
    """greedy with one step of looking ahead; the game's unpacker is the only reader, so any valid stream will do"""
    n = len(d); table = {}; out = bytearray(2); at, flags, used = 0, 0, 0
    def bits(*b):
        nonlocal at, flags, used
        for x in b:
            flags |= x << used; used += 1
            if used == 16: out[at:at + 2] = struct.pack('<H', flags); at = len(out); out.extend(b'\0\0'); flags = used = 0
    def find(i):
        best, dist = 0, 0; top = min(253, n - i)          # lengths and distances as in the original files, not beyond
        for j in reversed(table.get(d[i:i + 3], ())):
            if i - j > 7936: break
            if best and d[j + best:j + best + 1] != d[i + best:i + best + 1]: continue
            k = 3
            while k < top and d[j + k] == d[i + k]: k += 1
            if k > best:
                best, dist = k, i - j
                if k == top: break
        if best < 3:
            j = d.rfind(d[i:i + 2], max(0, i - 255), i + 1) if i + 2 <= n else -1
            if 0 <= j < i: return 2, i - j
            return 0, 0
        return best, dist
    def note(i): table.setdefault(d[i:i + 3], []).append(i)
    i = 0; nxt = None
    while i < n:
        k, dist = nxt or find(i); nxt = None; note(i)
        if k > 2 and k < 32 and i + 1 < n:
            nxt = find(i + 1)
            if nxt[0] <= k: nxt = None
            else: k = 0
        if k < 2: bits(1); out.append(d[i]); i += 1; continue
        # the flag is read before the bytes that belong to it: bits() may open the next flag word, which then comes first
        if k <= 5 and dist <= 255: bits(0, 0, k - 2 >> 1, k - 2 & 1); out.append(dist & 255)
        elif k <= 9: bits(0, 1); out += bytes((dist & 255, dist >> 5 & 0xF8 | k - 2))
        else: bits(0, 1); out += bytes((dist & 255, dist >> 5 & 0xF8, k - 1))
        for j in range(i + 1, i + k): note(j)
        i += k
    bits(0, 1); out += b'\0\0\0'; out[at:at + 2] = struct.pack('<H', flags)
    return bytes(out)


def entries(d):
    """[(position of the entry, size, packed size)]"""
    n = struct.unpack_from('<I', d)[0]
    return [(a,) + struct.unpack_from('<II', d, a - 16) for a in struct.unpack_from('<%dI' % n, d, 4)]


def repack(d, new, packed={}):
    """a .BN2 file with new contents (a list of bytes); packed: known results, to save time"""
    E = entries(d); assert len(E) == len(new); out = bytearray(d[:4 + 4 * len(E)])
    for k, ((a, _, _), x) in enumerate(zip(E, new)):
        p = packed.get(x) or pack(x); h = bytearray(d[a - 28:a + 16]); packed[x] = p
        struct.pack_into('<II', h, 12, len(x), len(p)); struct.pack_into('<I', h, 28, (len(p) + 3 & ~3) + 16)
        struct.pack_into('<I', out, 4 + 4 * k, len(out) + 28); out += h + p + b'0123'[:-len(p) % 4]
    return bytes(out)


if __name__ == '__main__':
    n = 0
    for f in sorted(glob.glob(sys.argv[1] + '/**/*.BN2', recursive=True)):
        d = open(f, 'rb').read(); parts = [unpack(d, a + 16) for a, _, _ in entries(d)]
        assert [(len(o), e - a - 16) for (o, e), (a, _, _) in zip(parts, entries(d))] == [x[1:] for x in entries(d)], f
        assert parts[-1][0] == open(f.replace('.BN2', '.BIN'), 'rb').read(), f
        theirs = {o: d[a + 16:e] for (o, e), (a, _, _) in zip(parts, entries(d))}
        assert repack(d, [o for o, _ in parts], theirs) == d, f          # the container, byte for byte
        o = parts[-1][0]; assert unpack(pack(o))[0] == o, f; n += 1      # the packing
    print('ok', n, 'archives')
