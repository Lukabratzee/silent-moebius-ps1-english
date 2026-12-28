#!/usr/bin/env python3
"""addlines.py < BATCH: add translations to translation/script.tsv.

BATCH: NUMBER <tab> English, NUMBER = line of work/script.txt (build.py --dump). The codes at the start and end of each box ({FL41} ... {ED}) are taken
from the Japanese and need not be typed; codes inside the text do; {1} or {Z}
inside the text stands for the next portrait code of the Japanese. Boxes are separated by {*} as in the Japanese."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build, text

J = [l.rstrip('\n').split('\t') for l in open(HERE + '/../work/script.txt')]
TSV = HERE + '/../translation/script.tsv'
CODES = r'(?:\{(?!\*)[^}]*\})*'


def full(ja, en):
    a, b = ja.split('{*}'), en.split('{*}'); assert len(a) == len(b), 'boxes: %d in Japanese, %d in English' % (len(a), len(b)); out = []
    for x, y in zip(a, b):
        head, tail = re.match(CODES, x)[0], re.search(CODES + '$', x)[0]
        if head == x: tail = ''
        inner = iter(re.findall(r'\{F[^}]*\}', x[len(head):])); y = re.sub(r'\{[0-9Z]\}', lambda m: next(inner), y)
        lead = re.match(CODES, y)[0]
        if head.endswith(lead): y = y[len(lead):]
        if not y: head = ''
        if y.endswith(tail) and tail: tail = ''
        out.append(head + y + tail)
    return '{*}'.join(out)


if __name__ == '__main__':
    T = build.load_script(TSV) if os.path.exists(TSV) else {}; n = 0
    for l in sys.stdin:
        l = l.rstrip('\n')
        if not l: continue
        k, en = l.split('\t', 1); i = J[int(k) - 1]; en += '{*}' * (i[3].endswith('{*}') and not en.endswith('{*}')); e = full(i[3], en)
        c = lambda s: sorted(x for x in re.findall(r'\{[^}]*\}', s) if x not in ('{>}', '{!!}'))
        if c(e) != c(i[3]): print(k, 'codes differ:', [x for x in c(i[3]) if c(i[3]).count(x) > c(e).count(x)], 'missing', [x for x in c(e) if c(e).count(x) > c(i[3]).count(x)], 'extra')
        text.encode(e); T[i[0]] = e; n += 1
    order = {j[0]: k for k, j in enumerate(J)}
    with open(TSV, 'w', encoding='utf-8') as f:
        f.write('# ID, English. See tools/text.py for the notation, tools/build.py for the IDs\n')
        for k in sorted(T, key=lambda k: order.get(k.split('@')[0], 1e9)): f.write('%s\t%s\n' % (k, T[k]))
    print(n, 'added;', len(T), 'of', len(J), '; next missing', [k + 1 for k, j in enumerate(J) if j[0] not in T][:1])
