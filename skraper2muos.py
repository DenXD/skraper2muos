#!/usr/bin/env python3
"""skraper2muos - convert Skraper/EmulationStation scraper output into a muOS artwork catalogue.

Takes your ROM folders (with gamelist.xml files) and scraped box art, and
produces the folder structure muOS expects:

    <out>/MUOS/info/catalogue/<System>/box/<rom name>.png
    <out>/MUOS/info/catalogue/<System>/text/<rom name>.txt

See https://muos.dev/installation/artwork for the muOS side of things.
"""

import argparse
import glob
import os
import shutil
import struct
import subprocess
import sys
import json
import xml.etree.ElementTree as ET

try:
    from PIL import Image

    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

# ROM folder name -> muOS catalogue name.
# Catalogue names verified against the folders muOS (2508 Goose) creates itself
# in MUOS/info/catalogue. Folder keys follow muOS' own name lookup table
# (MUOS/info/name/folder.json), so auto core assignment recognises them too.
DEFAULT_MAP = {
    "a2600": "Atari 2600",
    "amiga": "Commodore Amiga",
    "arcade": "Arcade",
    "atari": "Atari 2600",
    "atari2600": "Atari 2600",
    "c64": "Commodore C64",
    "dc": "Sega Dreamcast",
    "doom": "DOOM",
    "dreamcast": "Sega Dreamcast",
    "ds": "Nintendo DS",
    "gb": "Nintendo Game Boy",
    "gba": "Nintendo Game Boy Advance",
    "gbc": "Nintendo Game Boy Color",
    "genesis": "Sega Mega Drive - Genesis",
    "gg": "Sega Game Gear",
    "lynx": "Atari Lynx",
    "md": "Sega Mega Drive - Genesis",
    "mdcd": "Sega Mega CD - Sega CD",
    "ms": "Sega Master System",
    "n64": "Nintendo N64",
    "nds": "Nintendo DS",
    "neogeo": "SNK Neo Geo",
    "nes": "Nintendo NES - Famicom",
    "pce": "NEC PC Engine",
    "pcengine": "NEC PC Engine",
    "pico8": "PICO-8",
    "ports": "External - Ports",
    "prboom": "DOOM",
    "ps": "Sony PlayStation",
    "ps1": "Sony PlayStation",
    "psp": "Sony PlayStation Portable",
    "psx": "Sony PlayStation",
    "scummvm": "ScummVM",
    "sega32x": "Sega 32X",
    "segacd": "Sega Mega CD - Sega CD",
    "sms": "Sega Master System",
    "snes": "Nintendo SNES - SFC",
}

SKIP_EXT = {
    ".xml", ".txt", ".dat", ".sav", ".srm", ".st", ".cfg", ".ini", ".db",
    ".png", ".jpg", ".log", ".bak", ".json",
}


def parse_size(value):
    if value in ("0", "none", "off"):
        return None
    try:
        w, h = value.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("size must look like 320x240, or 0 to disable")


def rom_basenames(system_path):
    bases = set()
    for root, dirs, files in os.walk(system_path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "media"]
        for f in files:
            if f.startswith(".") or f.startswith("._"):
                continue
            base, ext = os.path.splitext(f)
            if ext.lower() in SKIP_EXT:
                continue
            bases.add(base)
    return bases


def load_gamelists(system_path):
    """Map ROM basename -> (<game> element, gamelist directory)."""
    games = {}
    pattern = os.path.join(glob.escape(system_path), "**", "gamelist.xml")
    for gl in glob.glob(pattern, recursive=True):
        try:
            root = ET.parse(gl).getroot()
        except ET.ParseError as e:
            print(f"  warning: cannot parse {gl}: {e}", file=sys.stderr)
            continue
        gl_dir = os.path.dirname(gl)
        for game in root.iter("game"):
            path = game.findtext("path")
            if not path:
                continue
            base = os.path.splitext(os.path.basename(path))[0]
            games[base] = (game, gl_dir)
    return games


def game_text(game):
    parts = []
    desc = (game.findtext("desc") or "").strip()
    if desc:
        parts.append(desc)
    facts = []
    for tag, label in (
        ("genre", "Genre"),
        ("players", "Players"),
        ("developer", "Developer"),
        ("publisher", "Publisher"),
    ):
        value = (game.findtext(tag) or "").strip()
        if value:
            facts.append(f"{label}: {value}")
    released = (game.findtext("releasedate") or "").strip()
    if len(released) >= 4 and released[:4].isdigit():
        facts.append(f"Released: {released[:4]}")
    rating = (game.findtext("rating") or "").strip()
    try:
        facts.append(f"Rating: {round(float(rating) * 10, 1):g}/10")
    except ValueError:
        pass
    if facts:
        parts.append("\n".join(facts))
    return "\n\n".join(parts)


def png_dimensions(path):
    try:
        with open(path, "rb") as fh:
            header = fh.read(24)
        if header[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", header[16:24])
    except OSError:
        pass
    return None


_SIPS_WARNED = False


def place_image(src, dest, size):
    """Copy src image to dest (always .png), scaled to fit inside `size`."""
    global _SIPS_WARNED
    if HAVE_PIL:
        img = Image.open(src)
        if size and (img.width > size[0] or img.height > size[1]):
            img.thumbnail(size, Image.LANCZOS)
            img.save(dest)
        elif not src.lower().endswith(".png"):
            img.save(dest)
        else:
            shutil.copyfile(src, dest)
        return

    if sys.platform == "darwin":
        cmd = ["sips", "-s", "format", "png"]
        dims = png_dimensions(src)
        if size and dims:
            scale = min(size[0] / dims[0], size[1] / dims[1], 1.0)
            if scale < 1.0:
                cmd += ["-z", str(round(dims[1] * scale)), str(round(dims[0] * scale))]
        subprocess.run(cmd + [src, "--out", dest], check=True, capture_output=True)
        return

    if size and not _SIPS_WARNED:
        print("warning: Pillow not installed, images copied without resizing "
              "(pip install Pillow)", file=sys.stderr)
        _SIPS_WARNED = True
    shutil.copyfile(src, dest)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--roms", required=True,
                    help="ROMS root containing one folder per system (e.g. /Volumes/SDCARD/ROMS)")
    ap.add_argument("--out", required=True,
                    help="where to create MUOS/info/catalogue - can be the SD card root itself")
    ap.add_argument("--box",
                    help="flat folder of scraped images named <rom name>.png "
                         "(fallback when gamelist.xml has no usable <image> paths)")
    ap.add_argument("--size", type=parse_size, default=(320, 240), metavar="WxH",
                    help="max box art size, images are scaled to fit (default 320x240, "
                         "right for 640x480 devices like RG35XX; 0 disables resizing)")
    ap.add_argument("--map", dest="map_file",
                    help="JSON file with extra {\"rom folder\": \"muOS catalogue name\"} "
                         "entries, merged over the built-in map")
    ap.add_argument("--systems", help="comma-separated list of ROM folders to process (default: all)")
    ap.add_argument("--no-text", action="store_true",
                    help="skip generating text descriptions from gamelist.xml")
    args = ap.parse_args()

    system_map = dict(DEFAULT_MAP)
    if args.map_file:
        with open(args.map_file) as fh:
            system_map.update(json.load(fh))

    box_index = {}
    if args.box:
        for f in os.listdir(args.box):
            base, ext = os.path.splitext(f)
            if ext.lower() in (".png", ".jpg", ".jpeg") and not f.startswith("._"):
                box_index[base] = os.path.join(args.box, f)

    only = {s.strip() for s in args.systems.split(",")} if args.systems else None
    catalogue_root = os.path.join(args.out, "MUOS", "info", "catalogue")
    total_box = total_text = 0
    missing = []

    for folder in sorted(os.listdir(args.roms), key=str.lower):
        system_path = os.path.join(args.roms, folder)
        if not os.path.isdir(system_path) or folder.startswith("."):
            continue
        if only and folder not in only:
            continue
        catalogue = system_map.get(folder) or system_map.get(folder.lower())
        if not catalogue:
            print(f"{folder}: no muOS catalogue mapping, skipped (add it via --map)")
            continue

        box_dest = os.path.join(catalogue_root, catalogue, "box")
        text_dest = os.path.join(catalogue_root, catalogue, "text")
        os.makedirs(box_dest, exist_ok=True)
        os.makedirs(text_dest, exist_ok=True)

        games = load_gamelists(system_path)
        bases = rom_basenames(system_path)
        n_box = n_text = 0
        for base in sorted(bases):
            game, gl_dir = games.get(base, (None, None))

            src = None
            if game is not None:
                image = (game.findtext("image") or "").strip()
                if image:
                    candidate = os.path.normpath(os.path.join(gl_dir, image))
                    if os.path.isfile(candidate):
                        src = candidate
            if src is None:
                src = box_index.get(base)
            if src:
                place_image(src, os.path.join(box_dest, base + ".png"), args.size)
                n_box += 1
            else:
                missing.append(f"{folder}\t{base}")

            if game is not None and not args.no_text:
                text = game_text(game)
                if text:
                    with open(os.path.join(text_dest, base + ".txt"), "w",
                              encoding="utf-8") as fh:
                        fh.write(text + "\n")
                    n_text += 1

        total_box += n_box
        total_text += n_text
        print(f"{folder:12} -> {catalogue:30} box {n_box}/{len(bases)}  text {n_text}/{len(bases)}")

    if missing:
        report = os.path.join(args.out, "skraper2muos-missing.txt")
        with open(report, "w", encoding="utf-8") as fh:
            fh.write("\n".join(missing) + "\n")
        print(f"\n{len(missing)} ROMs without artwork listed in {report}")
    print(f"total: {total_box} box images, {total_text} descriptions -> {catalogue_root}")


if __name__ == "__main__":
    main()
