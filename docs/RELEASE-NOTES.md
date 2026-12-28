# Silent Möbius: Phantom Fallen Angel (PlayStation), English v1.0

*Silent Möbius: Gen'ei no Datenshi* (TechnoSoft / Bandai Visual, 1998) is an adventure with real-time battles, after Kia Asamiya's manga. Tokyo, 2027: the women of
AMP, the Attacked Mystification Police Department, fight the Lucifer Hawks. Then Lebia Maverick, the team's own computer genius, turns against them.
The game only came out in Japan. This patch puts it into English.

## What is in English
- the whole story, all conversations, items, menus, settings and messages
- the battle screen with its orders and skills
- the title, prologue, credits, staff roll and shop signs
- **subtitles for every film with speech**, about ten minutes in all, and the title at the end of the opening

**Still in Japanese:** the voices, and small lettering painted into the backgrounds of the films.

## Please know
**This translation was made with AI** (Claude, by Anthropic), from the game's own Japanese text. For the films a speech-recognition program wrote down what is said, and that
was translated. No professional translator has checked it. Names follow the usual English spelling where we know it; some staff names are a best reading of the kanji.
If you find a mistake, please open an issue, if possible with a screenshot. If you would rather write your own translation, everything you need is here (see below).

## How to patch
You need your own copy of the Japanese game, SLPS-01803, as one `.bin` file (MODE2/2352):

| | size | CRC32 |
|---|---|---|
| original | 551,809,776 bytes | `6b6ddeeb` |
| after patching | 551,809,776 bytes | `065b95d9` |

1. Download `silent-moebius-ps1-en-v1.0.xdelta` below.
2. Windows: open [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher/releases), choose your `.bin`, the patch, and apply.
   Mac or Linux: `xdelta3 -d -s "original.bin" silent-moebius-ps1-en-v1.0.xdelta silent-moebius-en.bin`
3. Next to the new file, make a text file `silent-moebius-en.cue`:
   ```
   FILE "silent-moebius-en.bin" BINARY
     TRACK 01 MODE2/2352
       INDEX 01 00:00:00
   ```
4. Open the `.cue` in your emulator. Tested in DuckStation; not tested on a real console.

If the patch reports a checksum error, your dump is a different one.
The patch is 134 MB because it carries the film frames that were drawn anew for the subtitles.

**Buttons:** ○ confirms and talks, × cancels, △ opens the menu, SELECT the weapons. In battle START pauses, L1/R1 choose the character, □ and ○ use Lebia's and Yuki's skills.
All can be changed under Settings.

## How it was done
Everything needed to change or improve this is in the repository; no game data is included. The full description, with every address, is
[docs/WRITEUP.md](WRITEUP.md). In short:

- **The text** is Shift-JIS inside the program files: `SLPS_018.03`, `BIN/GAME.BIN`, `BIN/BATTLE.BIN` and one `AREA?/AREA??.BIN` per place. The builder finds every text
  through the pointers to it, writes the English, and moves what doesn't fit to free space.
- **The letters:** the game draws one wide character for every two bytes. The patch hooks into the letter routine at 0x80034424: two bytes of 0xA0 or more are taken as two
  English letters and drawn side by side in the space of one Japanese character. So everything else in the game works as before, with 54 letters in a line.
- **Room:** 81 functions in the program are never called. The new code, the font and the longer texts live there.
- **Battles** are loaded from packed copies (`.BN2`); the tools unpack and pack that format.
- **Pictures** are redrawn by a script from your own disc, with their own colours and sizes.
- **Films:** a small PS1 movie encoder draws the subtitles into the black bar. Only the blocks under the letters are redrawn, no sector moves, and the sound is untouched.

### Improve the translation
All texts are in `translation/script.tsv`, the subtitles with their times in `translation/films.tsv`. Change a line, put your own dump in `disc/`, run `tools/build.py`, and you
have a new disc. The README has the commands, and the write-up explains how to open the game's hidden developer menu and jump to any place.

## Licence
Tools and translation: MIT. Letters: Spleen (BSD-2-Clause), Roboto Condensed (SIL Open Font License). This is a fan project, not connected with
TechnoSoft, Bandai or Kia Asamiya. Please buy the original game.
