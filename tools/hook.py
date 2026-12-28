"""Two English letters in the place of one Japanese character.

The game's text is Shift-JIS and every loop that handles it steps 2 bytes and one 16-pixel cell at a time. All of them draw through one function,
0x800343D8(text, position, colour), which asks the BIOS for a 16 x 15 picture of the character. New code in front of that BIOS call looks at
the two bytes: if both are 0xA0 or more they are two letters (ASCII + 0x80), and it puts together a picture from two 8-pixel letters.
Real characters with a first byte below 0xA0 (kana, signs, the common kanji) and the game's own glyphs still go the old way.
Letters: Spleen 8x16 (BSD-2-Clause, assets/)."""
import os, re
from mipsasm import assemble

SITE = 0x80034424                                  # lbu a0,0(s0) / lbu v0,1(s0) ... jal Krom2RawAdd
CODE, CODE_END = 0x80024EA8, 0x80025318            # functions nobody calls (tools/unused.py): code, picture buffer, letters 0x20-0x5F
FONT2, FONT2_END = 0x80030B34, 0x80030DD4          # letters 0x60-0x7E
ROWS = 14
ASM = '''
  lbu   $t0, 0($s0)
  lbu   $t1, 1($s0)
  sltiu $t2, $t0, 0xA0
  bnez  $t2, japanese
  sltiu $t2, $t1, 0xA0
  beqz  $t2, english
  addiu $t0, $t0, -0xA0
  addiu $t0, $t0, 0xA0
japanese:
  move  $a0, $t0
  j     0x8003442C
  move  $v0, $t1
english:
  lui   $t6, {f1h}
  ori   $t6, $t6, {f1l}
  sltiu $t2, $t0, 64
  bnez  $t2, left
  move  $t4, $t6
  lui   $t4, {f2h}
  ori   $t4, $t4, {f2l}
  addiu $t0, $t0, -64
left:
  sll   $t2, $t0, 4
  sll   $t0, $t0, 1
  subu  $t2, $t2, $t0
  addu  $t4, $t4, $t2
  addiu $t1, $t1, -0xA0
  sltiu $t2, $t1, 64
  bnez  $t2, right
  move  $t5, $t6
  lui   $t5, {f2h}
  ori   $t5, $t5, {f2l}
  addiu $t1, $t1, -64
right:
  sll   $t2, $t1, 4
  sll   $t1, $t1, 1
  subu  $t2, $t2, $t1
  addu  $t5, $t5, $t2
  lui   $t3, {bh}
  ori   $t3, $t3, {bl}
  addiu $t7, $t3, 28
row:
  lbu   $t0, 0($t4)
  lbu   $t1, 0($t5)
  addiu $t4, $t4, 1
  sb    $t0, 0($t3)
  sb    $t1, 1($t3)
  addiu $t3, $t3, 2
  bne   $t3, $t7, row
  addiu $t5, $t5, 1
  j     0x800344F4
  addiu $t3, $t3, -28
'''


def glyphs(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'spleen-8x16.bdf')):
    """96 letters from 0x20, 14 rows each (rows 1-14 of the cell; 0 and 15 are empty in all of them)"""
    g = {int(m[1]): bytes(int(x, 16) for x in m[2].split()) for m in re.finditer(r'ENCODING (\d+)\n.*?BITMAP\n(.*?)ENDCHAR', open(path).read(), re.S)}
    assert not any(g[c][0] | g[c][15] for c in range(32, 127))
    return [g[c][1:15] for c in range(32, 127)] + [bytes(ROWS)]


def patches():
    """[(address, bytes)]"""
    G = glyphs(); hl = lambda a: (a >> 16, a & 0xffff)
    n = len(assemble(ASM.format(f1h=0, f1l=0, f2h=0, f2l=0, bh=0, bl=0), CODE)); buf = CODE + n; f1 = buf + 32
    code = assemble(ASM.format(**dict(zip(('f1h', 'f1l', 'f2h', 'f2l', 'bh', 'bl'), hl(f1) + hl(FONT2) + hl(buf)))), CODE)
    a, b = code + bytes(32) + b''.join(G[:64]), b''.join(G[64:])
    assert len(a) <= CODE_END - CODE and len(b) <= FONT2_END - FONT2
    return [(SITE, assemble('j %#x\nnop' % CODE, SITE)), (CODE, a), (FONT2, b)]


if __name__ == '__main__':
    for a, x in patches(): print(hex(a), len(x))
