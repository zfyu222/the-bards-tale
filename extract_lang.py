"""Export English Snowblind VAT strings with their resource identities."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Tools" / "localization"))
from workflow_resource_occurrences import export_occurrences, sha


@dataclass(frozen=True)
class Entry:
    string_id: int
    offset: int
    text: str


def parse_table(data):
    units = [unit for unit, in struct.iter_unpack("<H", data)]
    if not units or units[-1] != 0xFFFF:
        raise ValueError("Missing VAT end marker")
    entries = {}
    cursor = 0
    while cursor < len(units) - 1:
        string_id = units[cursor]
        if string_id == 0xFFFF or string_id in entries:
            raise ValueError(f"Unexpected VAT string ID {string_id} at byte {cursor * 2}")
        end = units.index(0, cursor + 1, len(units) - 1)
        text = data[(cursor + 1) * 2:end * 2].decode("utf-16-le")
        entries[string_id] = Entry(string_id, cursor * 2, text)
        cursor = end + 1
    return entries


def menu_labels(path):
    labels = {}
    menu_id = ""
    for line in path.read_text(encoding="cp1252").splitlines():
        field = re.fullmatch(r"\s*(id|text)\s*=\s*([^;]+?)\s*(?:;.*)?", line, re.I)
        if line.startswith("["):
            menu_id = ""
        if field and field[1].lower() == "id":
            menu_id = field[2]
        if field and field[1].lower() == "text" and field[2].isdecimal() and menu_id:
            labels.setdefault(int(field[2]), []).append(menu_id)
    return labels


def extract(game, source):
    mapping = source.with_suffix(".mapping.json")
    context = source.with_suffix(".context.json")
    if context.exists():
        raise FileExistsError(context)
    labels = menu_labels(game / "Res/Sys/menusdx_en.rni")
    rows, contexts, locations, files = [], {}, [], {}
    for path in sorted(game.glob("Res/Levels/*/vat/English.lang")):
        resource = path.relative_to(game).as_posix()
        data = path.read_bytes()
        entries = parse_table(data)
        rebuilt = b"".join(
            struct.pack("<H", entry.string_id) + entry.text.encode("utf-16-le") + b"\0\0"
            for entry in entries.values()
        ) + b"\xff\xff"
        if rebuilt != data:
            raise ValueError(f"VAT round trip differed: {resource}")
        files[resource] = {"sha256": sha(path), "entries": len(entries)}
        for entry in entries.values():
            if not entry.text.strip() or (entry.string_id == 0 and entry.text.strip() == "!MissingString!"):
                continue
            locator = f"{resource}#ID={entry.string_id}"
            rows.append({"resource": locator, "source": entry.text})
            locations.append({"entry_id": entry.string_id, "byte_offset": entry.offset})
            group = path.parts[-3]
            details = {"resource": locator, "group": group}
            if group == "Glob" and entry.string_id in labels:
                details.update(text_type="UI", note="菜单控件 " + "、".join(labels[entry.string_id]))
            contexts[str(len(rows))] = details
    if not rows:
        raise ValueError("No English VAT strings found")
    count = export_occurrences(rows, source, mapping)
    metadata = json.loads(mapping.read_text(encoding="utf-8"))
    metadata.update(encoding="utf-16-le", files=files)
    for record, location in zip(metadata["records"], locations, strict=True):
        record.update(location)
    mapping.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    context.write_text(json.dumps(contexts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "entries": sum(f["entries"] for f in files.values()),
                      "records": count, "unique_texts": len({row["source"] for row in rows})}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    extract(args.game, args.source)
