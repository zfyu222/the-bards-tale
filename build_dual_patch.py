"""Add the verified GOG edition to the existing Steam patch ZIP."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value, *, bom=False):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8-sig" if bom else "utf-8")


def build(steam_zip, gog, gog_patch, installer, output):
    layout = json.loads((gog_patch / "layout-report.json").read_text(encoding="utf-8"))
    if layout["records_checked"] != 6339 or layout["runs_over_budget"]:
        raise ValueError("The GOG translation build did not pass layout validation")
    with ZipFile(steam_zip) as source:
        manifest = json.loads(source.read("PATCH_MANIFEST.json"))
        config_name = "汉化工具/config.json"
        script_name = "汉化工具/patch.ps1"
        config = json.loads(source.read(config_name).decode("utf-8-sig"))
        edition = {"name": "GOG 2.2.b (67699)", "exe_sha256": digest((gog / config["exe"]).read_bytes()),
                   "originals": [], "files": []}
        if edition["exe_sha256"] != "27c5597f510435dd86cebb764576f180ccd0fc1257339acf4c94f13db01212b4":
            raise ValueError("Unexpected GOG build")
        originals = {row["path"]: row["sha256"] for row in config["originals"]}
        assets = {}
        for row in manifest["files"]:
            path = row["path"]
            steam_data = source.read(row["archive_path"])
            if digest(steam_data) != row["sha256"]:
                raise ValueError(f"Steam payload hash mismatch: {path}")
            assets[row["archive_path"]] = steam_data
            original_hash = digest((gog / path).read_bytes())
            if original_hash != originals[path]:
                edition["originals"].append({"path": path, "sha256": original_hash})
            replacement = gog_patch / path
            if replacement.is_file():
                data = replacement.read_bytes()
                if data != steam_data:
                    archive_path = f"汉化文件/GOG/{path}"
                    edition["files"].append(dict(path=path, archive_path=archive_path, sha256=digest(data), size=len(data)))
                    assets[archive_path] = data
            if original_hash != originals[path] and not any(e["path"] == path for e in edition["files"]):
                raise ValueError(f"No GOG replacement for differing original: {path}")
        config["editions"] = [edition]
        manifest["archive"] = output.name
        manifest["editions"] = [edition]
        for row in manifest["auxiliary"]:
            name = row["path"]
            data = source.read(name)
            if name == config_name:
                data = json_bytes(config, bom=True)
            elif name == script_name:
                data = installer.read_text(encoding="utf-8-sig").encode("utf-8-sig")
            row.update(sha256=digest(data), size=len(data))
            assets[name] = data
        guide = source.read("补丁说明.txt").decode("utf-8-sig")
        guide = guide.replace("Steam Build 7828788", "Steam Build 7828788 / GOG 2.2.b (67699)", 1)
        guide += "- v1.0 兼容更新：同一补丁支持 Steam 和 GOG 版本。\n"
    sums = "".join(f"{digest(data)}  {name}\n" for name, data in assets.items())
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name, data in assets.items():
            archive.writestr(name, data)
        archive.writestr("补丁说明.txt", guide.encode("utf-8-sig"))
        archive.writestr("PATCH_MANIFEST.json", json_bytes(manifest))
        archive.writestr("SHA256SUMS.txt", sums.encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("steam_zip", "gog", "gog_patch", "installer", "output"):
        parser.add_argument(arg, type=Path)
    build(**vars(parser.parse_args()))
