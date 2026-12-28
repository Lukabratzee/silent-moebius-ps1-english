#!/usr/bin/env python3
"""Functions in SLPS_018.03 that no program file mentions (jump, branch, word or lui pair): room for new code and text.   unused.py EXTRACT_DIR [MIN]"""
import struct, sys
import strings


def unused(root, least=256):
    F = strings.files(root); b, d = F['SLPS_018.03']; W = struct.unpack('<%dI' % (len(d) // 4), d); used = set()
    for n, (base, x) in F.items():
        for o, k, a in strings.refs(x): used.add(a & ~3)
        for k in range(len(x) // 4):
            w = struct.unpack_from('<I', x, 4 * k)[0]; pc = base + 4 * k; op = w >> 26
            if op in (2, 3): used.add(0x80000000 | (w & 0x3ffffff) << 2)
            elif op in (1, 4, 5, 6, 7) and n == 'SLPS_018.03': used.add(pc + 4 + (((w & 0xffff) ^ 0x8000) - 0x8000) * 4)
    # functions: after 'jr ra' + delay slot, when nothing branches over that point
    lo, hi = 0x461c // 4, 0x72000 // 4; starts = [lo]
    for k in range(lo, hi):
        if W[k] == 0x03e00008: starts.append(k + 2)
    out = []; run = None
    for a, e in zip(starts, starts[1:]):
        free = not any(b + 4 * k in used for k in range(a, e) if not (k > a and own(W, b, a, e, b + 4 * k))) and any(W[a:e])
        if free: run = [run[0], e] if run and run[1] == a else [a, e]
        if (not free or e == starts[-1]) and run:
            if (run[1] - run[0]) * 4 >= least: out.append((b + 4 * run[0], b + 4 * run[1]))
            run = None
    return out


def own(W, b, a, e, t):
    """is t only reached by branches from inside a..e? (then it does not make the function used)"""
    global SRC
    try: SRC
    except NameError:
        SRC = {}
        for k, w in enumerate(W):
            op = w >> 26
            if op in (1, 4, 5, 6, 7): SRC.setdefault(b + 4 * k + 4 + (((w & 0xffff) ^ 0x8000) - 0x8000) * 4, []).append(k)
            elif op in (2, 3): SRC.setdefault(0x80000000 | (w & 0x3ffffff) << 2, []).append(k)
            elif 0x80010000 <= w < 0x80093000: SRC.setdefault(w & ~3, []).append(k)
    s = SRC.get(t); return bool(s) and all(a <= k < e for k in s)


if __name__ == '__main__':
    r = unused(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 256)
    for a, e in r: print(hex(a), hex(e), e - a)
    print(sum(e - a for a, e in r), 'bytes')
