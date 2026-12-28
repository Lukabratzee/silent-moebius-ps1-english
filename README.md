# サイレントメビウス 幻影の堕天使 (Silent Möbius: Gen'ei no Datenshi) — PS1 English translation

PlayStation, TechnoSoft / Bandai Visual, 1998, serial **SLPS-01803** (NTSC-J). In English: *Silent Möbius: Phantom Fallen Angel*.

An adventure with real-time battles, after Kia Asamiya's manga: Tokyo in 2027, where the women of AMP, the
Attacked Mystification Police Department, fight the Lucifer Hawks.

This patch translates **all text, all pictures with text, and the films** (as subtitles). The voices stay Japanese.

## Playing it
You need your own dump of the disc as one `.bin` file: 551,809,776 bytes, CRC32 `6b6ddeeb`, MD5 `947c5d64fddab1551f6617fda9f29f9f`
(the Redump image "Silent Moebius - Gen'ei no Datenshi (Japan)").

1. Download the `.xdelta` file: **[version 1.0](https://github.com/Lukabratzee/silent-moebius-ps1-english/releases/tag/v1.0)**.
2. Apply it to the `.bin`, with [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher), xdelta UI, or
   `xdelta3 -d -s "original.bin" patch.xdelta "sm_en.bin"`
3. Put this into a text file `sm_en.cue` next to it and open that in the emulator:
   ```
   FILE "sm_en.bin" BINARY
     TRACK 01 MODE2/2352
       INDEX 01 00:00:00
   ```

## Making it better
Everything is here, and no game data is. The English is in two plain text files:

| file | what |
|---|---|
| [`translation/script.tsv`](translation/script.tsv) | all texts: an ID, a tab, the English |
| [`translation/films.tsv`](translation/films.tsv) | subtitles: film, from, to, the English |

Change a line, build, play:
```
python3 -m venv .venv && .venv/bin/pip install pillow
mkdir -p disc work build                                          # put your dump in disc/
.venv/bin/python tools/iso_extract.py disc/<dump>.bin extract
.venv/bin/python tools/build.py --dump                            # Japanese texts with their IDs -> work/script.txt
.venv/bin/python tools/build.py disc/<dump>.bin build/en.bin      # English disc and its .cue
```
The build stops with a message if a text is too long. How the game works, where the texts are and where the patch hooks in:
**[docs/WRITEUP.md](docs/WRITEUP.md)**. State of things and known issues: [docs/STATUS.md](docs/STATUS.md).

## About the translation
Made with Claude (Anthropic's AI model): the script was translated from the Japanese text, the films from a transcript of the speech that a
speech-recognition program (Whisper) wrote. No professional translator has read it. If you know Japanese, or the manga's official English names, corrections are very
welcome: open an issue or a pull request.

## Credits
- Game: TechnoSoft, Bandai Visual, Studio Tron, Kadokawa Shoten; original story Kia Asamiya. All rights to the game are theirs.
- Letters in the game: [Spleen](https://github.com/fcambus/spleen) by Frederic Cambus (BSD-2-Clause).
- Letters in pictures and films: Roboto Condensed (SIL Open Font License).
