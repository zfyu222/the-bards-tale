"""Export indexed PC textures from Snowblind LMP archives."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct

from PIL import Image


LUMP = Struct("<56sII")
TEX = Struct("<HHII")


def iter_textures(data):
    count = int.from_bytes(data[:4], "little")
    directory_end = 4 + count * LUMP.size
    if len(data) < directory_end:
        raise ValueError("Truncated LMP directory")
    for index in range(count):
        name, offset, size = LUMP.unpack_from(data, 4 + index * LUMP.size)
        name = name.split(b"\0", 1)[0].decode("ascii")
        if not name.lower().endswith(".tex"):
            continue
        if offset < directory_end or offset + size > len(data):
            raise ValueError(f"LMP member {name} is out of bounds")
        yield index, name, offset, data[offset:offset + size]


def decode_indexed(data):
    width, height, _, palette_offset = TEX.unpack_from(data)
    pixel_offset = palette_offset + 256 * 4
    if palette_offset != 56 or not width or not height or len(data) != pixel_offset + width * height:
        raise ValueError("Unsupported indexed PC TEX layout")
    image = Image.frombytes("P", (width, height), data[pixel_offset:])
    image.putpalette(data[palette_offset:pixel_offset], "RGBA")
    return image.convert("RGBA")


def export(game, output):
    images = output / "images"
    images.mkdir(parents=True, exist_ok=False)
    provenance, skipped = {}, []
    for archive in sorted((game / "Res").rglob("*.lmp")):
        resource = archive.relative_to(game)
        data = archive.read_bytes()
        archive_sha = sha256(data).hexdigest()
        try:
            members = list(iter_textures(data))
        except ValueError as error:
            skipped.append({"asset": resource.as_posix(), "reason": str(error)})
            continue
        for index, name, offset, payload in members:
            try:
                image = decode_indexed(payload)
            except (ValueError, LookupError) as error:
                skipped.append({"asset": resource.as_posix(), "texture_name": name, "reason": str(error)})
                continue
            filename = resource.with_suffix("") / f"{index:03d}-{Path(name).stem}.png"
            destination = images / filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.save(destination)
            provenance[filename.as_posix()] = {
                "asset": resource.as_posix(), "texture_name": name, "member_index": index,
                "byte_offset": offset, "size": len(payload), "archive_sha256": archive_sha,
                "member_sha256": sha256(payload).hexdigest(),
            }
    for path in sorted(game.glob("Config/**/*.dds")):
        resource = path.relative_to(game)
        filename = resource.with_suffix(".png")
        destination = images / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(path) as image:
            image.convert("RGBA").save(destination)
        provenance[filename.as_posix()] = {"asset": resource.as_posix(),
                                           "member_sha256": sha256(path.read_bytes()).hexdigest()}
    for filename, value in (("provenance.json", provenance), ("skipped.json", skipped)):
        (output / filename).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"exported": len(provenance), "unsupported_members_or_archives": len(skipped)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.game, args.output)
