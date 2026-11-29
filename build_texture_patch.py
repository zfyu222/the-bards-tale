"""Repack visually approved indexed textures into original PC LMP archives."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from export_textures import decode_indexed, iter_textures, TEX


def digest(data):
    return sha256(data).hexdigest()


def encode_texture(original, edited):
    before = np.asarray(decode_indexed(original))
    after = np.asarray(edited.convert("RGBA"))
    if before.shape != after.shape:
        raise ValueError("TEX dimensions changed")
    _, _, _, palette_offset = TEX.unpack_from(original)
    pixel_offset = palette_offset + 1024
    indices = np.frombuffer(original[pixel_offset:], dtype=np.uint8).copy()
    changed = np.any(before != after, axis=2).ravel()
    rgba = after.reshape(-1, 4)[changed]
    unique, inverse = np.unique(rgba, axis=0, return_inverse=True)
    palette = np.frombuffer(original[palette_offset:pixel_offset], dtype=np.uint8).reshape(256, 4)

    def premultiply(colors):
        values = colors.astype(np.float32)
        values[:, :3] *= values[:, 3:4] / 255
        values[:, 3] *= 1.5
        return values

    table = premultiply(palette)
    remapped = []
    for first in range(0, len(unique), 2048):
        colors = premultiply(unique[first:first + 2048])
        errors = ((colors[:, None, :] - table[None, :, :]) ** 2).sum(axis=2)
        remapped.extend(errors.argmin(axis=1).tolist())
    indices[changed] = np.asarray(remapped, dtype=np.uint8)[inverse]
    return original[:pixel_offset] + indices.tobytes()


def build(game, verified, mapping_path, out, previews, originals=None):
    manifest = json.loads((verified / "IMAGE_PATCH_MANIFEST.json").read_text(encoding="utf-8"))
    if manifest["status"] != "ready_for_engine_adapter" or manifest["visual_review"]["status"] != "static_pass":
        raise ValueError("Expected visually approved texture collection")
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    sources = defaultdict(dict)
    for region in mapping["regions"]:
        for source in region["sources"]:
            sources[region["image_id"]][source["path"]] = source["provenance"]
    archives = defaultdict(dict)
    for entry in manifest["files"]:
        texture = (verified / entry["path"]).resolve()
        if not texture.is_relative_to(verified.resolve()) or digest(texture.read_bytes()) != entry["sha256"]:
            raise ValueError(f"Invalid approved texture: {texture}")
        key = entry["image_id"]
        if key not in sources:
            raise ValueError(f"Missing provenance for {key}")
        with Image.open(texture) as image:
            for origin in sources[key].values():
                path = Path(origin["asset"])
                if path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".lmp":
                    raise ValueError(f"Unsupported texture archive: {path}")
                index = origin["member_index"]
                if index in archives[path]:
                    raise ValueError(f"Conflicting patch for {path} member {index}")
                archives[path][index] = (origin, image.copy(), key)

    previews.mkdir(parents=True, exist_ok=False)
    for path, replacements in sorted(archives.items()):
        backup = originals / path if originals else None
        source = backup if backup and backup.is_file() else game / path
        original = source.read_bytes()
        archive_hash = digest(original)
        output = bytearray(original)
        members = {i: (name, offset, data) for i, name, offset, data in iter_textures(original)}
        for index, (origin, image, key) in replacements.items():
            name, offset, data = members[index]
            if (archive_hash != origin["archive_sha256"] or name != origin["texture_name"]
                    or offset != origin["byte_offset"] or len(data) != origin["size"]
                    or digest(data) != origin["member_sha256"]):
                raise ValueError(f"Original TEX provenance mismatch: {path} {name}")
            edited = encode_texture(data, image)
            output[offset:offset + len(data)] = edited
            decode_indexed(edited).save(previews / f"{path.stem}-{index}-{key[:10]}.png")
        destination = out / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as target:
            target.write(output)
    return {"archives": len(archives), "members": sum(len(r) for r in archives.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True, type=Path)
    parser.add_argument("--verified", required=True, type=Path)
    parser.add_argument("--mapping", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--previews", required=True, type=Path)
    parser.add_argument("--originals", type=Path, help="Verified backups for already patched archives")
    args = parser.parse_args()
    print(json.dumps(build(args.game, args.verified, args.mapping, args.out, args.previews, args.originals)))
