#!/usr/bin/env python3
"""The game's text <-> a readable notation.

Codes are written in braces, exactly as in the game: {FL41} left portrait 41, {FR01} right, {FLZZ} none, {w8} {wf} wait, {S6} speed, {C2} {c0} colour,
{E0} sound, {M..} ... ; | = new line (the game's full-width @), {*} next speaker, {>} wait for a button, {ED} end of the box.
English letters travel in pairs (see hook.py), so a code in the middle of a line moves by up to one letter."""
import re

CODE = re.compile(r'!!|[Vv](?:LUM|BK1|BK2|LH1|LH2)[0-9]{2}|[Vv][A-Z]+[0-9]*|[Cc][Rr]|[Pp][A-Z0-9]|LR|[LR][12]|i[0-9]{3}|[Ff][LlRr](?:[0-9]{2}|[Zz]{2})|[Ff][LlRr][0-9Zz]-?|[Ff][LR]Z-|[WwSs][0-9A-Za-z]|[CcEe][0-9]|MO|[Dd][LR]|%s|[!-~]')
WIDE = 54          # letters in a line


def show(raw):
    """bytes -> notation"""
    out = []; i = 0
    while i < len(raw):
        if raw[i] >= 0x80 and raw[i:i + 2] == b'\x81\xcd': out.append('{ED}'); i += 2
        elif raw[i:i + 2] == b'\x81\x97': out.append('|'); i += 2
        elif raw[i:i + 2] == b'\xc3\xdd': out.append('‥'); i += 2      # the game's own glyph for half an ellipsis
        elif raw[i] >= 0x80: out.append(raw[i:i + 2].decode('cp932')); i += 2
        else:
            j = i
            while j < len(raw) and raw[j] < 0x80: j += 1
            s = raw[i:j].decode('ascii'); out += ['{%s}' % c for c in CODE.findall(s.replace('\n', '\\'))]; i = j
    return ''.join(out)


SIGNS = str.maketrans({'“': '"', '”': '"', '’': "'", '‘': "'", '…': '...', '—': '--', '–': '-', '×': 'x'})


def wrap(s, wide=WIDE):
    """one paragraph of notation -> lines of at most `wide` letters"""
    out, line, n = [], '', 0
    for w in re.findall(r' *(?:\{[^}]*\}|[^ {])+|\s+$', s):
        k = len(re.sub(r'\{[^}]*\}', '', w))
        if n and n + k > wide: out.append(line); line = ''; n = 0; w = w.lstrip(' '); k = len(re.sub(r'\{[^}]*\}', '', w))
        line += w; n += k
    return out + [line]


def lines(s, wide=WIDE):
    """[[line, ...], ...]: the lines of each box"""
    return [[l for p in box.split('|') for l in wrap(p, wide)] for box in re.split(r'\{\*\}', s.translate(SIGNS))]


def one(line):
    """one line of notation -> bytes"""
    text, codes, out = '', [], b''
    for t in re.findall(r'\{[^}]*\}|.', line):
        if t[1:2] == 'P': text += ' ' * (len(text) % 2)      # a button picture stands exactly between two pairs
        if t[0] == '{' and len(t) > 1: codes.append((len(text), {'{ED}': b'\x81\xcd'}.get(t) or t[1:-1].encode('ascii')))
        else: text += t
    if codes and codes[-1][0] == len(text): codes = [(p + 1 if p == len(text) else p, c) for p, c in codes]   # codes at the end come after the last pair
    text += ' ' * (len(text) % 2); k = 0
    for i in range(0, len(text) + 2, 2):
        while k < len(codes) and codes[k][0] <= i + 1 and (codes[k][0] <= i or i < len(text)) or k < len(codes) and i >= len(text): out += codes[k][1]; k += 1
        for c in text[i:i + 2]: assert ' ' <= c <= '~', (c, line); out += bytes([ord(c) + 0x80])
    return out


def encode(s, wide=WIDE, tall=2):
    """the window shows two lines: wait for a button before a third one pushes the first out. '=...' is stored as it is, in Shift-JIS"""
    if s[0] == '=': return s[1:].encode('cp932')
    out = []
    for box in lines(s, wide):
        x = [one(l) for l in box]
        for i in range(tall - 1, len(x) - 1, tall):
            if not x[i].endswith(b'>'): x[i] += b'>'
        out.append(b'\x81\x97'.join(x))
    return b'*'.join(out)


if __name__ == '__main__':
    assert show('FL41「懐か」∀'.encode('cp932')[:-2] + b'\x81\xcd') == '{FL41}「懐か」{ED}'
    d = lambda b: b.replace(b'\x81\xcd', b'[ED]').replace(b'\x81\x97', b'|'); a = lambda b: ''.join(chr(c & 127) for c in d(b))
    assert a(encode('{FL41}"It brings back memories..."{ED}')) == 'FL41"It brings back memories..."[ED]', a(encode('{FL41}"It brings back memories..."{ED}'))
    assert a(encode('ab{w8}cde{*}{FR01}x')) == 'abw8cde *FR01x ' and a(encode('abc{w8}de|f')) == 'abw8cde |f '
    assert [len(re.sub(r'\{.*?\}', '', l)) <= 54 for l in lines('word ' * 40)[0]] == [True] * 4
    print('ok')
