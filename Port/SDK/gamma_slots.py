"""Offline ARC slot deltas for Project GAMMA Beta 4. Requires the installed mod SDK."""
import argparse
import hashlib
import json
from contextlib import nullcontext
from pathlib import Path
import shutil
import stat
import sys
import zipfile
import zlib

import gamma_world as world
from gamma_mod import child, mod_id, new_path, publish, require, safe, staging, check

ARCHIVES = ("MODELS", "TEXTURES", "DATASETS")
SUB = Path("game/data/xenon")
LIMIT = 64 << 20
FORMAT = "gamma-slots-1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def difference(a, b):
    require(len(a) == len(b), "Slot size changed")
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(len(a), "little")


def original_archive(root, name):
    # Beta 4 can share this exact immutable file between RU and USA installs.
    # This exception never applies to mod inputs, outputs or arbitrary hardlinks.
    if name == "MODELS":
        path = safe(root) / "MODELS.ARC"
        if path.exists():
            st = path.lstat()
            if stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
                require(not getattr(st, "st_file_attributes", 0) & 0x400, "Reparse point")
                require(digest(path) ==
                        "dca8e25e645da7d855642c6d04aa88db37a0bc051d29478d8b5db621c198188c",
                        "Unknown shared MODELS.ARC")
                return path
    return safe(child(root, name + ".ARC"))


def layout(root):
    root = safe(root)
    groups, expected = world.read_index(root)
    expected_textures, _ = world.g.index(root)
    paths, slots = {}, {}
    for name in ARCHIVES:
        path = original_archive(root, name)
        paths[name] = path
        end = 0
        size = path.stat().st_size
        for key, (pos, length, _) in sorted(groups[name.lower().encode()].items(),
                                            key=lambda pair: pair[1][0]):
            require(end <= pos and 0 < length <= LIMIT and pos + length <= size,
                    f"Invalid {name} index at {key:08X}")
            slots[f"{name}/{key:08X}"] = (name, pos, length)
            end = pos + length
    require(digest(paths["DATASETS"]) == expected, "Wrong DATASETS.ARC for this index")
    require(digest(paths["TEXTURES"]) == expected_textures, "Wrong TEXTURES.ARC for this index")
    return paths, slots


def unchanged(a, b, count):
    while count:
        n = min(count, 1 << 20)
        block = a.read(n)
        require(len(block) == n and block == b.read(n), "Changed bytes outside indexed slots")
        count -= n


def changes(original, edited, slots, name):
    size = original.stat().st_size
    require(size == edited.stat().st_size, f"Size changed in {name}")
    with original.open("rb") as a, edited.open("rb") as b:
        for key, (group, pos, n) in slots.items():
            if group != name:
                continue
            require(pos >= a.tell(), "Overlapping slots")
            unchanged(a, b, pos - a.tell())
            old, new = a.read(n), b.read(n)
            require(len(old) == len(new) == n, "Truncated slot")
            if old != new:
                yield key, old, new
        unchanged(a, b, size - a.tell())


def make(root, source, out):
    source, out = safe(source), new_path(out)
    require(not out.resolve().is_relative_to(root.resolve()) and
            not out.resolve().is_relative_to(source.resolve()), "Use an independent output")
    check(source)
    paths, slots = layout(root)
    meta = json.loads(safe(source / "mod.json").read_text(encoding="utf-8-sig"))
    info = {"format": FORMAT, "id": mod_id(meta["id"]), "base": {}, "slots": {}}
    allowed = {"mod.json", "preview.png"} | {
        (SUB / (name + ".ARC")).as_posix().lower() for name in ARCHIVES}
    for path in source.rglob("*"):
        if safe(path).is_file():
            require(path.relative_to(source).as_posix().lower() in allowed,
                    f"Unsupported file, refusing partial export: {path.name}")
    folder = source
    for part in SUB.parts:
        folder = safe(child(folder, part))
    with staging(out.parent) as tmp:
        packet = tmp / "patch"
        with zipfile.ZipFile(packet, "x", zipfile.ZIP_DEFLATED) as z:
            z.write(safe(source / "mod.json"), "mod.json")
            preview = child(source, "preview.png")
            if preview.is_file():
                require(preview.stat().st_size <= 16 << 20, "Oversized preview")
                z.write(preview, "preview.png")
            for name, original in paths.items():
                edited = child(folder, name + ".ARC")
                if not edited.exists():
                    continue
                for key, old, new in changes(original, edited, slots, name):
                    if name not in info["base"]:
                        info["base"][name] = digest(original)
                    info["slots"][key] = sha(new)
                    z.writestr(key, difference(old, new))
                    print("+", key, len(new))
            require(info["slots"], "No changed slots")
            z.writestr("patch.json", json.dumps(info, sort_keys=True))
        publish(packet, out)
    print(f'{len(info["slots"])} slots, {out.stat().st_size} bytes')


def read_patch(z, slots, hashes):
    members = z.infolist()
    names = {m.filename for m in members}
    require(len(names) == len(members) <= len(slots) + 3 and {"patch.json", "mod.json"} <= names,
            "Duplicate, missing or excessive entries")
    for item in members:
        require(item.compress_type in (0, 8) and not item.flag_bits & 1 and
                not stat.S_ISLNK(item.external_attr >> 16), "Unsupported ZIP entry")
        if item.filename == "preview.png":
            require(item.file_size <= 16 << 20, "Oversized preview")
        elif item.filename == "mod.json":
            require(item.file_size <= 65536, "Oversized mod metadata")
        elif item.filename == "patch.json":
            require(item.file_size <= 2 << 20, "Oversized manifest")
        else:
            require(item.filename in slots and item.file_size == slots[item.filename][2],
                    f"Unknown or wrong-sized slot {item.filename}")
    info = json.loads(z.read("patch.json"))
    require(isinstance(info, dict) and info.get("format") == FORMAT, "Unknown patch format")
    mod_id(info.get("id"))
    records = info.get("slots")
    require(isinstance(records, dict) and records and set(records) == names - {"patch.json", "mod.json", "preview.png"},
            "Manifest does not match entries")
    groups = {slots[k][0] for k in records}
    require(info.get("base") == {g: hashes[g] for g in groups}, "Base archive mismatch")
    meta = json.loads(z.read("mod.json").decode("utf-8-sig"))
    require(isinstance(meta, dict) and meta.get("id") == info["id"], "Mod ID mismatch")
    return records, meta


def compose(root, patches, out=None):
    if out:
        out = new_path(out)
        require(not out.resolve().is_relative_to(root.resolve()), "Output inside game data")
        mid = mod_id(out.name)
    paths, slots = layout(root)
    hashes = {name: digest(path) for name, path in paths.items()}
    owners, sources = {}, []
    # Use the same validation for inspection, but do not copy archives in dry runs.
    with staging(out.parent) if out else nullcontext() as tmp:
        if out:
            dest = tmp / "mod"
            (dest / SUB).mkdir(parents=True)
        for patch in patches:
            patch = safe(patch)
            require(patch.stat().st_size <= 2 << 30, "Patch too large")
            with zipfile.ZipFile(patch) as z:
                records, meta = read_patch(z, slots, hashes)
                sources.append(meta)
                if "preview.png" in z.namelist():
                    preview = z.read("preview.png")
                    if out and len(patches) == 1:
                        (dest / "preview.png").write_bytes(preview)
                for key, expected in records.items():
                    name, pos, length = slots[key]
                    with paths[name].open("rb") as f:
                        f.seek(pos)
                        new = difference(f.read(length), z.read(key))
                    require(sha(new) == expected, f"Readback hash mismatch: {key}")
                    if key in owners:
                        previous, owner = owners[key]
                        require(previous == expected, f"Conflict {key}: {owner} vs {patch.name}")
                        print("identical", key, patch.name)
                        continue
                    owners[key] = expected, patch.name
                    print(key, patch.name)
                    if out:
                        target = dest / SUB / (name + ".ARC")
                        if not target.exists():
                            shutil.copyfile(paths[name], target)
                            require(digest(target) == hashes[name], "Source changed during build")
                        with target.open("r+b") as f:
                            f.seek(pos)
                            f.write(new)
                            f.seek(pos)
                            require(sha(f.read(length)) == expected, f"Write failed: {key}")
        require(owners, "No records")
        if out:
            if len(sources) == 1:
                meta = dict(sources[0], id=mid)
            else:
                meta = dict(schema=1, id=mid, name=mid, version="1.0.0", sources=sources)
            require(len(json.dumps(meta)) <= 65536, "Combined metadata too large")
            (dest / "mod.json").write_text(json.dumps(meta), encoding="utf-8")
            check(dest)
            publish(dest, out)
    print(f"PASS {len(owners)} unique slots")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("make", "inspect", "build"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--xenon", type=Path, required=True)
        if action != "inspect":
            cmd.add_argument("--out", type=Path, required=True)
        if action == "make":
            cmd.add_argument("--mod", type=Path, required=True)
        else:
            cmd.add_argument("patches", type=Path, nargs="+")
    args = parser.parse_args()
    if args.action == "make":
        make(args.xenon, args.mod, args.out)
    else:
        compose(args.xenon, args.patches, getattr(args, "out", None))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, zlib.error, EOFError) as error:
        sys.exit(f"GAMMA slots: {error}")
