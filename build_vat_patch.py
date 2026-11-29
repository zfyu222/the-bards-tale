"""Build English-slot VAT tables and the matching PC bitmap fonts in a staging directory."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import Struct, pack, pack_into, unpack_from

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from export_textures import LUMP, TEX
from extract_lang import parse_table
from workflow_resource_occurrences import project_resolutions


FONT_HEADER = Struct("<HHIIII")
GLYPH = Struct("<8H")
CONTROL_CODES = re.compile(r"[{}|~\x80-\x86\u2600-\u263f]")


def rebuild_languages(project, game, destination, source, translated, remap):
    mapping = json.loads(source.with_suffix(".mapping.json").read_text(encoding="utf-8"))
    resolver = project_resolutions(project, source, translated)
    glyphs = set()
    for resource, meta in mapping["files"].items():
        original = (game / resource).read_bytes()
        if sha256(original).hexdigest() != meta["sha256"]:
            raise ValueError(f"Unsupported source language table: {resource}")
        entries = parse_table(original)
        rebuilt = bytearray()
        for entry in entries.values():
            locator = f"{resource}#ID={entry.string_id}"
            value = entry.text
            if locator in resolver.mapping:
                value = resolver.resolve(locator, value)
                if not value.strip() or "\0" in value:
                    raise ValueError(f"Invalid translation: {locator}")
                if Counter(CONTROL_CODES.findall(value)) != Counter(CONTROL_CODES.findall(entry.text)):
                    raise ValueError(f"Game control codes changed: {locator}")
                glyphs.update(char for char in value if ord(char) >= 0xA0 and char.isprintable()
                              and not CONTROL_CODES.fullmatch(char))
                value = value.translate(remap)
            rebuilt += pack("<H", entry.string_id) + value.encode("utf-16-le") + b"\0\0"
        rebuilt += b"\xff\xff"
        check = parse_table(rebuilt)
        if list(check) != list(entries):
            raise ValueError(f"VAT record IDs changed: {resource}")
        path = destination / resource
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(rebuilt)
    resolver.finish()
    return glyphs


def rebuild_font(payload, glyphs, font_path, remap):
    count, metrics, pair_count, glyph_offset, kern_offset, texture_offset = FONT_HEADER.unpack_from(payload)
    if glyph_offset not in (532, 536) or glyph_offset + count * GLYPH.size != kern_offset:
        raise ValueError("Unknown PC font layout")
    records = [
        GLYPH.unpack_from(payload, glyph_offset + index * GLYPH.size)
        for index in range(count)
    ]
    existing_codes = {row[0] for row in records}
    extra = sorted({ord(char) for char in glyphs} - existing_codes)
    if not extra:
        return payload
    if extra[-1] > 0xFFFF:
        raise ValueError("PC bitmap font supports BMP glyphs")
    tex = payload[texture_offset:]
    width, height, flags, palette_at = TEX.unpack_from(tex)
    pixel_at = palette_at + 1024
    if palette_at != 56 or len(tex) != pixel_at + width * height:
        raise ValueError("Unknown PC font texture layout")

    cap = next(row for row in records if row[0] == ord("H"))
    font_size = cap[4] - cap[3] + 2
    font = ImageFont.truetype(str(font_path), font_size)
    boxes = {cp: font.getbbox(chr(cp), stroke_width=1) for cp in extra}
    cell = 2 + max(max(right - left, bottom - top) for left, top, right, bottom in boxes.values())
    width_expanded = max(width, 1024)
    columns = width_expanded // cell
    height_expanded = height + cell * ((len(extra) + columns - 1) // columns)
    if height_expanded > 2048:
        width_expanded = max(width, 2048)
        columns = width_expanded // cell
        height_expanded = height + cell * ((len(extra) + columns - 1) // columns)
    if height_expanded > 2048:
        raise ValueError("Chinese glyph atlas exceeds 2048 pixels in height")
    palette = list(zip(*[tex[palette_at + i:pixel_at:4] for i in range(4)]))
    dark = min(range(256), key=lambda i: sum(x * x for x in palette[i][:3]) + (255 - palette[i][3]) ** 2)
    transparent = min(range(256), key=lambda i: palette[i][3])
    atlas = Image.new("P", (width_expanded, height_expanded), transparent)
    atlas.paste(Image.frombytes("P", (width, height), tex[pixel_at:]), (0, 0))
    white_ramp = bytes(min(range(256), key=lambda i: sum((255 - x) ** 2 for x in palette[i][:3]) +
                           4 * (palette[i][3] - level) ** 2) for level in range(256))

    for index, cp in enumerate(extra):
        value = chr(cp)
        left, top, right, bottom = boxes[cp]
        tile_w, tile_h = max(1, right - left), max(1, bottom - top)
        if tile_w >= cell or tile_h >= cell:
            raise ValueError(f"Glyph outside {cell}px cell: U+{cp:04X}")
        mask = Image.new("L", (tile_w, tile_h))
        ImageDraw.Draw(mask).text((-left, -top), value, font=font, fill=255, stroke_width=0)
        outline = Image.new("L", mask.size)
        ImageDraw.Draw(outline).text((-left, -top), value, font=font, fill=255, stroke_width=1)
        indexed = bytes(white_ramp[ink] if ink >= 32 else dark if edge >= 150 else transparent
                        for ink, edge in zip(mask.tobytes(), outline.tobytes(), strict=True))
        x = index % columns * cell
        y = height + index // columns * cell
        atlas.paste(Image.frombytes("P", mask.size, indexed), (x, y))
        glyph_code = remap.get(cp, cp)
        if glyph_code in existing_codes:
            raise ValueError(f"Glyph code collision: U+{glyph_code:04X}")
        existing_codes.add(glyph_code)
        records.append((glyph_code, x, x + tile_w, y, y + tile_h, max(0, cap[5] - 1),
                        max(1, round(font.getlength(value))), 0xFFFF))
    new_kern = glyph_offset + len(records) * GLYPH.size
    new_texture = new_kern + texture_offset - kern_offset
    header = FONT_HEADER.pack(len(records), metrics, pair_count, glyph_offset, new_kern, new_texture)
    texture = TEX.pack(width_expanded, height_expanded, flags, palette_at)
    direct_lookup = bytearray(payload[FONT_HEADER.size:glyph_offset])
    for index, cp in enumerate(extra, count):
        if cp < 256:
            pack_into("<H", direct_lookup, cp * 2, index)
    return (header + direct_lookup +
            b"".join(GLYPH.pack(*record) for record in records) + payload[kern_offset:texture_offset] +
            texture + tex[TEX.size:pixel_at] + atlas.tobytes())


def rebuild_archive(original, chars, font, remap):
    count, = unpack_from("<I", original)
    records = [LUMP.unpack_from(original, 4 + index * LUMP.size) for index in range(count)]
    directory = bytearray(pack("<I", count))
    data = bytearray()
    base = 4 + count * LUMP.size
    for name, offset, size in records:
        member = original[offset:offset + size]
        if name.split(b"\0", 1)[0].lower().endswith(b".fnt"):
            member = rebuild_font(member, chars, font, remap)
        data += bytes(-(base + len(data)) % 128)
        directory += LUMP.pack(name, base + len(data), len(member))
        data += member
    return directory + data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--originals", type=Path, help="Original resource tree for a patched installation")
    parser.add_argument("--translated", required=True, type=Path)
    parser.add_argument("--validation", required=True, type=Path)
    parser.add_argument("--font", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    game = args.originals or args.project / "Game"
    source = args.project / "the-bards-tale_text.csv"
    validation = json.loads(args.validation.read_text(encoding="utf-8-sig"))
    if (validation.get("status") != "passed" or validation.get("semantic_review") != "full"
            or validation.get("source_sha256") != sha256(source.read_bytes()).hexdigest()
            or validation.get("translation_sha256") != sha256(args.translated.read_bytes()).hexdigest()):
        raise ValueError("Expected fully reviewed translation bound to this source")
    resolver = project_resolutions(args.project, source, args.translated)
    original_codes = {ord(char) for text in resolver.targets for char in text}
    high_codes = sorted(code for code in original_codes if code >= 0x8000)
    available_codes = (code for code in range(0x800, 0x1800) if code not in original_codes)
    remap = dict(zip(high_codes, available_codes))
    if len(remap) != len(high_codes):
        raise ValueError("Reserved glyph code range exhausted")
    args.out.mkdir(parents=True, exist_ok=False)
    chars = rebuild_languages(args.project, game, args.out, source, args.translated, remap)
    original = (game / "Res/font.lmp").read_bytes()
    with TTFont(args.font, fontNumber=0) as font:
        missing = {ord(char) for char in chars if ord(char) > 0xFF} - set(font.getBestCmap())
    if missing:
        raise ValueError("Input font missing glyphs: " + ", ".join(f"U+{cp:04X}" for cp in sorted(missing)))
    (args.out / "Res/font.lmp").write_bytes(rebuild_archive(original, chars, args.font, remap))
    print(json.dumps({"tables": len(list(args.out.glob("Res/Levels/*/vat/English.lang"))),
                      "new_character_candidates": len(chars)}))
