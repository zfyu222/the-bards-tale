"""Build English-slot VAT tables and the matching PC bitmap fonts in a staging directory."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import Struct, pack, pack_into, unpack_from
from unicodedata import category

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from export_textures import LUMP, TEX
from extract_lang import parse_table
from workflow_resource_occurrences import project_resolutions


FONT_HEADER = Struct("<HHIIII")
GLYPH = Struct("<8H")
CONTROL_CODES = re.compile(r"[{}|~\x80-\x86\u2600-\u263f]")
FIRST_ENGINE_TOKEN = 0xDE5
# PC executable conversion table at 0x7ac3d0, before bitmap glyph lookup.
ENGINE_TOKENS = frozenset({10, 0x263A, 0x2626, 0x2602, *range(0x2610, 0x261F),
                           *map(ord, "{}|~"), *range(0x83, 0x87)})
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
URL = re.compile(r"https?://[!-~]+")
FORMAT_ATOM = re.compile(URL.pattern + r"|\{[^{}\r\n]*\}|%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?[sdifuxX%]|</?[A-Za-z][^<>\r\n]*>|.", re.DOTALL)
ENGINE_BREAKS = frozenset(" \r\n")
CLAUSE_END = frozenset("，。！？；：、,.!?;:…")
NO_LINE_START = CLAUSE_END | frozenset("）】》〉」』〕］｝”’)]}—·")
NO_LINE_END = frozenset("（【《〈「『〔［｛“‘([{—·")
# The PC subtitle fitter has a 560-unit text box. Reserve room for smaller
# dialogue boxes and for spacing or kerning between tokens.
MAX_UNBROKEN_ADVANCE = 384


def break_cjk_runs(value, advances):
    """Insert renderer-recognized soft break points while keeping text and tokens intact."""
    if not HAN.search(value):
        return value, 0, 0, []
    atoms = FORMAT_ATOM.findall(value)
    prefix = [0]
    protected_urls = []
    for atom in atoms:
        width = sum(advances.get(char, 0) for char in atom)
        if URL.fullmatch(atom) and width > MAX_UNBROKEN_ADVANCE:
            protected_urls.append(width)
            width = 0
        prefix.append(prefix[-1] + width)
    breaks = set()
    widest = 0
    start = 0
    for end in range(len(atoms) + 1):
        if end < len(atoms) and atoms[end] not in ENGINE_BREAKS:
            continue
        while prefix[end] - prefix[start] > MAX_UNBROKEN_ADVANCE:
            options = []
            for index in range(start + 1, end):
                width = prefix[index] - prefix[start]
                if width > MAX_UNBROKEN_ADVANCE:
                    break
                left, right = atoms[index - 1][-1], atoms[index][0]
                if (left in NO_LINE_END or right in NO_LINE_START or category(right).startswith("M")
                        or CONTROL_CODES.fullmatch(left) or CONTROL_CODES.fullmatch(right)):
                    continue
                if HAN.fullmatch(left) or HAN.fullmatch(right) or (left in CLAUSE_END and not left.isascii()):
                    options.append((index, width, left in CLAUSE_END))
            if not options:
                break
            index, width, _ = max(options, key=lambda item: (item[2] and item[1] >= MAX_UNBROKEN_ADVANCE // 2, item[1]))
            breaks.add(index)
            widest = max(widest, width)
            start = index
        widest = max(widest, prefix[end] - prefix[start])
        start = end + 1
    result = "".join((" " if index in breaks else "") + atom for index, atom in enumerate(atoms))
    return result, len(breaks), widest, protected_urls


def rebuild_languages(game, destination, source, resolver, remap, advances):
    mapping = json.loads(source.with_suffix(".mapping.json").read_text(encoding="utf-8"))
    layout = {"checked": 0, "changed": {}, "over_budget": {}, "protected_urls_over_budget": {}}
    for resource, meta in mapping["files"].items():
        original = (game / resource).read_bytes()
        if sha256(original).hexdigest() != meta["sha256"]:
            raise ValueError(f"Unsupported source language table: {resource}")
        entries = parse_table(original)
        rebuilt = bytearray()
        expected = {}
        for entry in entries.values():
            locator = f"{resource}#ID={entry.string_id}"
            value = entry.text
            if locator in resolver.mapping:
                value = resolver.resolve(locator, value)
                if not value.strip() or "\0" in value:
                    raise ValueError(f"Invalid translation: {locator}")
                if Counter(CONTROL_CODES.findall(value)) != Counter(CONTROL_CODES.findall(entry.text)):
                    raise ValueError(f"Game control codes changed: {locator}")
                layout["checked"] += 1
                unwrapped = value
                value, count, widest, protected_urls = break_cjk_runs(value, advances)
                if value.replace(" ", "") != unwrapped.replace(" ", ""):
                    raise ValueError(f"Soft breaks changed the translation: {locator}")
                if count:
                    layout["changed"][locator] = {"breaks": count, "longest_run": widest}
                if widest > MAX_UNBROKEN_ADVANCE:
                    layout["over_budget"][locator] = widest
                if protected_urls:
                    layout["protected_urls_over_budget"][locator] = protected_urls
                value = value.translate(remap)
            expected[entry.string_id] = value
            rebuilt += pack("<H", entry.string_id) + value.encode("utf-16-le") + b"\0\0"
        rebuilt += b"\xff\xff"
        check = parse_table(rebuilt)
        if list(check) != list(entries) or any(check[k].text != v for k, v in expected.items()):
            raise ValueError(f"VAT round trip failed: {resource}")
        path = destination / resource
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(rebuilt)
    resolver.finish()
    return layout


def font_records(payload):
    count, metrics, pair_count, glyph_offset, kern_offset, texture_offset = FONT_HEADER.unpack_from(payload)
    if glyph_offset not in (532, 536) or glyph_offset + count * GLYPH.size != kern_offset:
        raise ValueError("Unknown PC font layout")
    return [
        GLYPH.unpack_from(payload, glyph_offset + index * GLYPH.size)
        for index in range(count)
    ]


def stock_icon(payload, code):
    rows = font_records(payload)
    row = next(row for row in rows if row[0] == code)
    _, x, right, y, bottom, top, advance, _ = row
    cap_top = next(row[5] for row in rows if row[0] == ord("H"))
    tex = payload[FONT_HEADER.unpack_from(payload)[5]:]
    width, height, _, palette_at = TEX.unpack_from(tex)
    pixels = Image.frombytes("P", (width, height), tex[palette_at + 1024:])
    palette = list(zip(*(tex[palette_at + i:palette_at + 1024:4] for i in range(4))))
    return pixels.crop((x, y, right, bottom)), palette, top - cap_top, advance


def rebuild_font(payload, extra, first_shared, font_path, remap, icon_sources):
    _, metrics, pair_count, glyph_offset, kern_offset, texture_offset = FONT_HEADER.unpack_from(payload)
    records = font_records(payload)
    existing_codes = {row[0] for row in records}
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
    boxes = {cp: font.getbbox(chr(cp), stroke_width=1) for cp in extra if cp not in icon_sources}
    icons = {cp: stock_icon(payload if cp in existing_codes else donor, cp) for cp, donor in icon_sources.items()}
    ideograph_top = font.getbbox("国", stroke_width=1)[1]
    sizes = [max(right - left, bottom - top) for left, top, right, bottom in boxes.values()]
    sizes.extend(max(icon.size) for icon, _, _, _ in icons.values())
    cell = 2 + max(sizes)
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

    # A converted VAT buffer stores glyph indices and may be drawn by another font.
    # Preserve the stock rows and align the new rows at a common starting index.
    records.extend([(0xFFFF, *records[0][1:])] * (first_shared - len(records)))
    if len(records) + len(extra) > FIRST_ENGINE_TOKEN:
        raise ValueError("Shared glyph indices would overlap reserved engine tokens")
    for index, cp in enumerate(extra):
        x = index % columns * cell
        y = height + index // columns * cell
        glyph_code = remap.get(cp, cp)
        if glyph_code in existing_codes:
            raise ValueError(f"Glyph code collision: U+{glyph_code:04X}")
        existing_codes.add(glyph_code)
        if cp in icons:
            icon, donor_palette, offset, advance = icons[cp]
            if donor_palette != palette:
                indexed = {}
                for entry in set(icon.tobytes()):
                    color = donor_palette[entry]
                    indexed[entry] = min(range(256), key=lambda i: sum(
                        (a - b) ** 2 for a, b in zip(palette[i], color, strict=True)))
                icon = Image.frombytes("P", icon.size, bytes(indexed[entry] for entry in icon.tobytes()))
            atlas.paste(icon, (x, y))
            records.append((glyph_code, x, x + icon.width, y, y + icon.height, max(0, cap[5] + offset), advance, 0xFFFF))
            continue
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
        atlas.paste(Image.frombytes("P", mask.size, indexed), (x, y))
        # The atlas tile is cropped at its own top. Restore its offset within the text line.
        line_top = max(0, cap[5] - 1 + top - ideograph_top)
        records.append((glyph_code, x, x + tile_w, y, y + tile_h, line_top,
                        max(1, round(font.getlength(value))), 0xFFFF))
    new_kern = glyph_offset + len(records) * GLYPH.size
    new_texture = new_kern + texture_offset - kern_offset
    header = FONT_HEADER.pack(len(records), metrics, pair_count, glyph_offset, new_kern, new_texture)
    texture = TEX.pack(width_expanded, height_expanded, flags, palette_at)
    direct_lookup = bytearray(payload[FONT_HEADER.size:glyph_offset])
    for index, cp in enumerate(extra, first_shared):
        code = remap.get(cp, cp)
        if code < 256:
            pack_into("<H", direct_lookup, code * 2, index)
    return (header + direct_lookup +
            b"".join(GLYPH.pack(*record) for record in records) + payload[kern_offset:texture_offset] +
            texture + tex[TEX.size:pixel_at] + atlas.tobytes())


def font_members(archive):
    count, = unpack_from("<I", archive)
    for index in range(count):
        name, offset, size = LUMP.unpack_from(archive, 4 + index * LUMP.size)
        if name.split(b"\0", 1)[0].lower().endswith(b".fnt"):
            yield archive[offset:offset + size]


def first_indices(payload):
    indices = {}
    for index, row in enumerate(font_records(payload)):
        indices.setdefault(row[0], index)
    return indices


def rebuild_archive(original, extra, first_shared, font, remap, icon_sources):
    count, = unpack_from("<I", original)
    records = [LUMP.unpack_from(original, 4 + index * LUMP.size) for index in range(count)]
    directory = bytearray(pack("<I", count))
    data = bytearray()
    base = 4 + count * LUMP.size
    for name, offset, size in records:
        member = original[offset:offset + size]
        if name.split(b"\0", 1)[0].lower().endswith(b".fnt"):
            member = rebuild_font(member, extra, first_shared, font, remap, icon_sources)
        data += bytes(-(base + len(data)) % 128)
        directory += LUMP.pack(name, base + len(data), len(member))
        data += member
    return directory + data


def glyph_advances(archive, remap):
    advances = {}
    original_codes = {mapped: code for code, mapped in remap.items()}
    for font in font_members(archive):
        records = font_records(font)
        if records[0][0] != ord(" "):
            raise ValueError("The line fitter expects the space glyph at index zero")
        for code, _, _, _, _, _, advance, _ in records:
            if code == 0xFFFF or (code in remap and code not in original_codes):
                continue
            char = chr(original_codes.get(code, code))
            advances[char] = max(advances.get(char, 0), advance)
    return advances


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
    targets = list(resolver.targets)
    targets.extend(value for choices in resolver.scoped.values() for value in choices.values())
    original_codes = {ord(char) for text in targets for char in text}
    original = (game / "Res/font.lmp").read_bytes()
    stock_payloads = list(font_members(original))
    stock_fonts = [font_records(payload) for payload in stock_payloads]
    stock_indices = [first_indices(payload) for payload in stock_payloads]
    if not stock_indices:
        raise ValueError("No PC font records found")
    visible = {code for code in original_codes if code not in ENGINE_TOKENS}
    added = set()
    aliased = set()
    for code in visible:
        locations = {indices.get(code) for indices in stock_indices}
        if locations == {None}:
            added.add(code)
        elif len(locations) != 1:
            added.add(code)
            aliased.add(code)
    high_codes = sorted(code for code in original_codes if code >= 0x8000)
    reserved = original_codes.union(*(indices.keys() for indices in stock_indices))
    available_codes = (code for code in range(0x800, 0x1800) if code not in reserved)
    needs_alias = high_codes + sorted(aliased.difference(high_codes))
    remap = dict(zip(needs_alias, available_codes))
    if len(remap) != len(needs_alias):
        raise ValueError("Reserved glyph code range exhausted")
    icon_sources = {}
    for payload, indices in zip(stock_payloads, stock_indices, strict=True):
        for code in added & indices.keys():
            if 0x2600 <= code <= 0x263F:
                icon_sources.setdefault(code, payload)
    with TTFont(args.font, fontNumber=0) as font:
        missing = added - icon_sources.keys() - set(font.getBestCmap())
    if missing:
        raise ValueError("Input font missing glyphs: " + ", ".join(f"U+{cp:04X}" for cp in sorted(missing)))
    shared_start = max(map(len, stock_fonts))
    font_archive = rebuild_archive(original, sorted(added), shared_start, args.font, remap, icon_sources)
    new_indices = [first_indices(payload) for payload in font_members(font_archive)]
    for code in visible:
        encoded = remap.get(code, code)
        indices = {font.get(encoded) for font in new_indices}
        if None in indices or len(indices) != 1:
            raise ValueError(f"Visible glyph is incompatible across PC fonts: U+{code:04X}")
    widths = glyph_advances(font_archive, remap)
    args.out.mkdir(parents=True, exist_ok=False)
    layout = rebuild_languages(game, args.out, source, resolver, remap, widths)
    for path in args.out.glob("Res/Levels/*/vat/English.lang"):
        for entry in parse_table(path.read_bytes()).values():
            for code in set(map(ord, entry.text)) - ENGINE_TOKENS:
                indices = {font.get(code) for font in new_indices}
                if None in indices or len(indices) != 1:
                    raise ValueError(f"Incompatible installed glyph U+{code:04X}: {path} ID={entry.string_id}")
    summary = {"tables": len(list(args.out.glob("Res/Levels/*/vat/English.lang"))),
               "shared_glyphs": len(added), "visible_glyphs_checked": len(visible),
               "shared_stock_icons": len(icon_sources),
               "aliased_stock_glyphs": len(aliased), "records_checked": layout["checked"],
               "records_with_soft_breaks": len(layout["changed"]),
               "runs_over_budget": len(layout["over_budget"]),
               "unbroken_advance_budget": MAX_UNBROKEN_ADVANCE}
    (args.out / "layout-report.json").write_text(json.dumps({**summary, **layout}, indent=2) + "\n", encoding="utf-8")
    if layout["over_budget"]:
        raise ValueError("Unbreakable text runs remain. See layout-report.json")
    (args.out / "Res/font.lmp").write_bytes(font_archive)
    print(json.dumps(summary))
