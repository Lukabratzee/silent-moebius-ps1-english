# How the translation works

Written for anyone who wants to improve the translation or do the same to another game. Addresses are for SLPS-01803.

## 1. What is on the disc
| files | what |
|---|---|
| `SLPS_018.03` | the program; loaded at 0x80010000 (file offset + 0x800). Texts of menus, items and general talk |
| `BIN/GAME.BIN` | walking around, loaded at 0x800A23D0 |
| `BIN/BATTLE.BIN` | battles, same address |
| `AREA?/AREA??.BIN` | one per place, loaded at 0x800C43D0: its code and most of the story |
| `*.BN2` | packed copies of the `.BIN` files. Places are loaded from the plain file, battles from the packed one; the patch writes both |
| `*.PAC` | archives of pictures (TIM) and models |
| `STR/*.STR` | 14 films |

Files are found by name, so a file may move. In the present patch none has to.

## 2. Text
Shift-JIS, in the middle of the program files, with control codes in plain letters: `FL41` = portrait 41 on the left, `w8` wait, `C2` colour,
`＠` new line, `*` next box, `…` (81 CD) end. [`tools/text.py`](../tools/text.py) lists them. The interpreter is at 0x80032320 (jump table 0x80011078).

Everything is found through pointers: 32-bit words or `lui`/`addiu` pairs ([`tools/strings.py`](../tools/strings.py)). The builder writes the
English in the old space; what doesn't fit goes to free space and its pointers are changed. IDs in `script.tsv` are made from the
Japanese text itself, so a text that occurs in several files is translated once (`ID@FILE` for an exception).

**Trap:** GAME.BIN has a table (about 0x800C10C8-0x800C1240) of addresses *inside area files*. Some have the same value as a text in a different area.
Changing those as if they were text pointers made two places go black. Only the program's own texts are pointed at from other files.

## 3. Letters: the hook
The game draws one 16-pixel cell per 2 bytes, 27 cells a line: far too wide for English. Every text goes through one function, 0x800343D8, which asks the
BIOS for the picture of a character. **The patch hooks in at 0x80034424**, just before that call ([`tools/hook.py`](../tools/hook.py)): if both bytes are 0xA0 or more, they are two
letters (ASCII + 0x80), and the new code puts a 16-pixel picture together from two 8-pixel letters. Everything else, such as line lengths, cursor and typing sound, needs no change:
the game still sees one character. A line holds 54 letters.

Where does the code go? The program has 81 functions that nothing calls ([`tools/unused.py`](../tools/unused.py) finds them). They hold
the new code, the font and longer texts. To be sure, they were all filled with `break` instructions on the original disc: the game played on. About 26 KB are still free.

Battle captions: next to the 10 pointers at 0x8011074C are 10 bytes with the texts' lengths. The builder fills them in.

## 4. Packed files
`.BN2` and `.PAC` have the same form; it is described at the top of [`tools/bn2.py`](../tools/bn2.py), which unpacks and packs.

**Trap:** in a short copy a distance byte of 0 could mean 256, and many programs of this kind read it so. This game doesn't: battles hung. The packer uses
only lengths and distances that occur in the original files.

## 5. Pictures
[`tools/pictures.py`](../tools/pictures.py) redraws them from the player's own disc: title, credits, prologue cards, staff roll, battle panel, shop
signs. Same size, same palette, same place. `tools/pictures.py extract OUTDIR` saves them as PNGs.

## 6. Films
Usual PS1 movies, 512x240, 15 frames a second. [`tools/film.py`](../tools/film.py) reads and writes the picture code (MDEC, versions 2 and 3) without any library.
- **Subtitles** lie in the black bar under the picture. Only the 16x16 blocks under the letters are drawn anew. If a frame then needs more than its 8 or 9 sectors, the whole
  frame is stored a little coarser, as the original does with busy frames.
- The title card at the end of the opening is redrawn, with its dissolve and the flash.
- No sector moves, the sound is untouched.

## 7. Trying things out
- **Developer menu:** set the word at 0x8009231C to 1 (debugger or cheat `8009231C 0001`), hold **L2** and choose GAME START. Up/down choose the row, left/right change it, START goes.
  The second row is the map, 0-26 (1, 5, 24 and 25 are empty, on the original disc too), the third the entrance.
- **Any film:** the opening is found by the name `OPENING` at 0x80092570. Write another film's name there before the credits end.
- `python3 tools/bn2.py extract`, `tools/film.py extract DISC.bin`, `tools/text.py`: self-checks; each prints "ok".

## 8. Still Japanese, on purpose
- The voices.
- About 190 item texts in GAME.BIN that belong to a different TechnoSoft game and never appear, the developer menu, and four texts nothing points at.
- Small lettering in the painted backgrounds of the films.
