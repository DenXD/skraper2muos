# skraper2muos

Convert [Skraper](https://www.skraper.net/) (or any EmulationStation-style scraper)
output into a [muOS](https://muos.dev) artwork catalogue: box art + game descriptions,
named and sized the way muOS actually expects them.

```
ROMS/snes/gamelist.xml + scraped images
        │
        ▼
MUOS/info/catalogue/Nintendo SNES - SFC/box/ActRaiser (USA).png
MUOS/info/catalogue/Nintendo SNES - SFC/text/ActRaiser (USA).txt
```

## Why

muOS shows artwork from `MUOS/info/catalogue/<System>/box/<rom name>.png`
([docs](https://muos.dev/installation/artwork)), but getting there by hand involves
several traps this tool handles for you:

- **Exact catalogue names.** They're not what you'd guess: `Nintendo NES - Famicom`,
  `Nintendo SNES - SFC` (with spaces), `Sega Mega Drive - Genesis`, `DOOM`,
  `External - Ports`… A wrong name means art silently never shows. The built-in map
  was verified against the folders muOS 2508 (Goose) creates itself.
- **Image size.** muOS draws artwork at native pixel size and its own resize settings
  cause tearing, so images must be pre-sized. Default here is 320×240 — right for
  640×480 devices (RG35XX family). Scrapers often export larger (e.g. 800×600),
  which covers the whole screen.
- **Filename matching.** Artwork must match the ROM filename exactly, and muOS looks
  only in the catalogue root — ROM subfolders are flattened automatically.
- **Descriptions.** `gamelist.xml` metadata becomes `text/<rom name>.txt`
  (description + genre, players, developer, publisher, year, rating).
  On the device: highlight a game and press **MENU** to read it.

## Usage

```sh
# straight onto the SD card
python3 skraper2muos.py --roms /Volumes/SDCARD/ROMS --out /Volumes/SDCARD

# scraped images live in one flat folder (Skraper image mix output)
python3 skraper2muos.py --roms ./ROMS --box ./box --out ./output

# only some systems, custom size
python3 skraper2muos.py --roms ./ROMS --out ./output --systems snes,md --size 400x300
```

Images are found via the `<image>` path in each `gamelist.xml` when present,
falling back to `--box`, a flat folder of `<rom name>.png` files (what Skraper's
image-mix XMLs produce, e.g. antiKk's *muOS Box Art Mix*).

ROM folders are matched by name (`snes`, `md`, `gg`, `psx`, …) — the same keys muOS'
own name lookup and automatic core assignment understand. Unknown folder names are
skipped with a warning; add your own with `--map my-map.json`:

```json
{ "roms-doom": "DOOM", "handhelds": "Nintendo Game Boy" }
```

## Requirements

- Python 3.8+, no dependencies required.
- [Pillow](https://pypi.org/project/pillow/) recommended for resizing
  (`pip install Pillow`). Without it, macOS falls back to the built-in `sips`;
  on other platforms images are copied unresized.

## Tips

- **Folder display names**: muOS pretty-prints ROM folder names via
  `MUOS/info/name/folder.json` on the card. If your folder shows raw (e.g. `prboom`),
  add a line there: `"prboom": "DOOM"`.
- **macOS + FAT32**: if you copy the output to the card with Finder or `cp`, delete
  the AppleDouble junk after: `find /Volumes/SDCARD/MUOS -name '._*' -delete`
  (or run this tool with `--out /Volumes/SDCARD` directly — Python doesn't create them).
- **SD2 works**: recent muOS can keep the catalogue on the second (games) card;
  it creates the folder skeleton there on first boot.
- ROMs without artwork are listed in `<out>/skraper2muos-missing.txt` — handy as a
  rescrape list.

## License

MIT
