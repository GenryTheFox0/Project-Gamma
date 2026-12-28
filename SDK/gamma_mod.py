"""Project GAMMA Beta 2 data mod SDK. Python 3.10+, standard library only."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tempfile
import unicodedata
import zipfile
import zlib

ID = re.compile(r"[A-Za-z0-9_-]{1,48}")
DEVICE = re.compile(r"(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|CLOCK\$|COM[0-9¹²³]|LPT[0-9¹²³])", re.I)
FILES = {".arc", ".ind", ".bin", ".usm", ".dat", ".txt", ".json", ".csv", ".tsv",
         ".xml", ".ini", ".cfg", ".dds", ".png", ".tga", ".wav", ".ogg", ".flac", ".mp3"}
EXEC = set("exe xex xbe dll com bat cmd ps1 psm1 psd1 msi msp scr pif sys vbs vbe js jse wsf wsh hta "
           "lnk url reg cpl asi py pyw pyc pyd sh bash lua jar chm sct inf".split())
UI = {"ui/Title.png": (1280,720), "ui/Loading.png": (1360,752),"preview.png":None}
MIB = 1024 * 1024
MAX_FILES, MAX_TOTAL = 8192, 8192 * MIB
MANIFEST_LIMIT = 65536


class Error(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Error(message)


def key(s):
    return unicodedata.normalize("NFC", s).upper().casefold()


def component(s):
    require(s and s not in (".", "..") and s[-1] not in " .", f"Invalid name {s!r}")
    require(not any(c in '<>:"/\\|?*' or ord(c) < 32 or ord(c) == 127 for c in s),
            f"Unsafe Windows name {s!r}")
    require(not DEVICE.fullmatch(s.split(".")[0].rstrip()) and not re.search(r"~[0-9]", s),
            f"Reserved Windows name {s!r}")
    require(s == unicodedata.normalize("NFC", s) and len(s.encode("utf-16le")) <= 510,
            f"Invalid or overlong UTF-16 name {s!r}")
    require(not (set(s.lower().split(".")[1:]) & EXEC), f"Executable path blocked {s!r}")


def mod_id(value):
    require(isinstance(value, str) and ID.fullmatch(value), f"Invalid mod id {value!r}")
    component(value)
    return value


def safe(path, *, missing=False):
    """Check all ancestors before descent, including broken links and junctions."""
    path = Path(path).absolute()
    for entry in [*reversed(path.parents), path]:
        try:
            st = entry.lstat()
        except FileNotFoundError:
            if missing:
                return path
            raise
        require(not stat.S_ISLNK(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & 0x400),
                f"Link or reparse point blocked: {entry}")
        require(stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode), f"Special file blocked: {entry}")
        require(not stat.S_ISREG(st.st_mode) or st.st_nlink == 1, f"Hardlink blocked: {entry}")
    return path


def child(parent, name):
    """Resolve Windows spelling consistently on case-sensitive author machines."""
    matches = [p for p in parent.iterdir() if key(p.name) == key(name)]
    require(len(matches) <= 1, f"Windows name collision: {name}")
    return safe(matches[0]) if matches else parent / name


def new_path(path):
    path = safe(path, missing=True)
    require(path.parent.is_dir(), f"Parent not found: {path.parent}")
    component(path.name)
    require(not child(path.parent, path.name).exists(), f"Already exists: {path}")
    return path


class Inventory:
    def __init__(self):
        self.items = {}
        self.names = {}
        self.explicit = set()
        self.total = 0

    def add(self, name, size, is_dir, source):
        require(len(self.explicit) < MAX_FILES, "Too many entries")
        require(isinstance(name, str) and len(name) <= 1024, "Path too long")
        parts = name.split("/")
        require(len(parts) <= 24, f"Path too deep: {name!r}")
        for i, part in enumerate(parts):
            component(part)
            if parts[0] == "game":
                require(key(part) not in {"saves", "backups", "settings.ini"} and
                        not key(part).endswith((".sav",".header")),
                        f"Protected game path {name!r}")
            prefix = "/".join(parts[:i+1])
            entry = (prefix, is_dir or i < len(parts)-1)
            require(self.names.setdefault(key(prefix), entry) == entry, f"Windows collision: {prefix!r}")
        require(key(name) not in self.explicit, f"Duplicate entry {name!r}")
        self.explicit.add(key(name))
        if is_dir:
            require(size == 0 and (parts[0] == "game" or name == "ui"), f"Invalid folder {name!r}")
            return
        require(name == "mod.json" or name in UI or
                (parts[0] == "game" and len(parts) > 1 and Path(name).suffix.lower() in FILES),
                f"Unsupported file {name!r}")
        limit = MANIFEST_LIMIT if name == "mod.json" else 64*MIB if name in UI else 2048*MIB
        self.total += size
        require(0 <= size <= limit and self.total <= MAX_TOTAL, f"Size limit exceeded: {name!r}")
        self.items[name] = (source, size)

    def folder(self, path, prefix=""):
        for p in sorted(path.iterdir(), key=lambda p:key(p.name)):
            safe(p)
            is_dir = p.is_dir()
            name = prefix + p.name
            self.add(name, 0 if is_dir else p.stat().st_size, is_dir, p)
            if is_dir:
                self.folder(p, name+"/")

    def archive(self, z):
        require(len(z.infolist()) <= MAX_FILES, "Too many ZIP entries")
        for item in z.infolist():
            name = item.orig_filename
            require(name == item.filename and "\\" not in name, f"Invalid ZIP name {name!r}")
            require(not (item.flag_bits & 1), "Encrypted ZIP entries are unsupported")
            require(item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    f"Use stored or deflate compression: {name!r}")
            kind = stat.S_IFMT(item.external_attr >> 16)
            directory = item.is_dir()
            require(kind in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                    and not (item.external_attr & 0x400)
                    and (directory or not (item.external_attr & 0x10)),
                    f"Special ZIP entry blocked: {name!r}")
            self.add(name[:-1] if directory else name, item.file_size, directory, item)

    def manifest(self, archive=None, fallback=None):
        require(any(name not in ("mod.json","preview.png") for name in self.items), "A mod needs at least one data file")
        if "mod.json" not in self.items:
            require(fallback is not None, "Missing mod.json in ZIP root")
            return {"schema":1, "id":mod_id(fallback), "name":fallback, "version":"0"}
        source, size = self.items["mod.json"]
        with reader(source, archive) as stream:
            raw = stream.read(MANIFEST_LIMIT+1)
        require(len(raw) == size, "Changed mod.json")
        def unique(pairs):
            obj = dict(pairs)
            require(len(obj)==len(pairs), "Duplicate mod.json key")
            return obj
        m = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        require(isinstance(m, dict) and type(m.get("schema")) is int and m["schema"] == 1,
                "mod.json requires schema 1")
        mod_id(m.get("id"))
        for k in ("name", "version"):
            s = m.get(k)
            require(isinstance(s, str) and 0 < len(s.strip()) <= 128 and s.isprintable(),
                    f"Invalid mod.json {k}")
        return m


def reader(source, archive):
    return archive.open(source) if archive else safe(source).open("rb")


def png(data, name):
    require(data[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG signature: {name}")
    pos, image = 8, False
    while pos+12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        end = pos+8+size
        require(end+4 <= len(data) and zlib.crc32(memoryview(data)[pos+4:end]) ==
                struct.unpack_from(">I",data,end)[0], f"Invalid PNG chunk: {name}")
        if pos == 8:
            require(tag == b"IHDR" and size == 13, f"Invalid PNG header: {name}")
            width, height = struct.unpack_from(">II",data,pos+8)
            if name == "preview.png":
                require(0<width<=4096 and 0<height<=4096,"preview.png exceeds 4096x4096")
            else:
                require((width,height) == UI[name], f"Expected {UI[name][0]}x{UI[name][1]}: {name}")
        if tag == b"IDAT" and size:
            image = True
        pos = end+4
        if tag == b"IEND":
            require(image and size == 0 and pos == len(data), f"Invalid PNG end: {name}")
            return
    raise Error(f"Incomplete PNG: {name}")


def transfer(inv, archive=None, folder=None, output=None, quick=False):
    for name, (source, size) in sorted(inv.items.items()):
        with contextlib.ExitStack() as stack:
            src = stack.enter_context(reader(source,archive))
            dst = None
            if folder:
                target = safe(folder / name, missing=True)
                target.parent.mkdir(parents=True,exist_ok=True)
                safe(target.parent)
                dst = stack.enter_context(target.open("xb"))
            if output:
                entry = zipfile.ZipInfo(name)
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.file_size = size
                entry.external_attr = (stat.S_IFREG | 0o644) << 16
                dst = stack.enter_context(output.open(entry,"w"))
            header = src.read(512)
            require(not header.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(
                (b"MZ",b"XEX1",b"XEX2",b"#!",b"\x7fELF",b"\xfe\xed\xfa\xcf")),
                    f"Executable content blocked: {name!r}")
            if quick and name not in UI:
                continue
            if name in UI:
                header += src.read(size+1)
                png(header, name)
            total = 0
            chunk = header
            while chunk:
                total += len(chunk)
                require(total <= size, f"File grew during validation: {name!r}")
                if dst:
                    dst.write(chunk)
                chunk = src.read(MIB)
            require(total == size, f"Truncated file: {name!r}")


@contextlib.contextmanager
def staging(parent):
    parent = safe(parent)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".gamma-") as directory:
        stage = safe(directory)
        require(stage.resolve().parent == parent.resolve(), "Untrusted staging folder")
        yield stage


def publish(src, dest):
    safe(src)
    new_path(dest)
    require(src.resolve().parent.parent == dest.parent.resolve(), "Invalid staging destination")
    src.rename(dest)


def init(path):
    dest = new_path(path)
    name = mod_id(dest.name)
    with staging(dest.parent) as tmp:
        packet = tmp/"packet"
        (packet/"game/data/xenon").mkdir(parents=True)
        (packet/"ui").mkdir()
        (packet/"mod.json").write_text(json.dumps(
            {"schema":1,"id":name,"name":name,"version":"1.0.0"},indent=2)+"\n",encoding="utf-8")
        (packet/"game/data/xenon/gamma-sdk-sample.txt").write_text(
            "Synthetic Project GAMMA SDK test file.\n",encoding="ascii")
        publish(packet,dest)
    print(f"Created {dest}")


def check(path):
    path = safe(path)
    inv = Inventory()
    if path.is_dir():
        inv.folder(path)
        manifest = inv.manifest(fallback=path.name)
        transfer(inv)
    else:
        with zipfile.ZipFile(path) as z:
            inv.archive(z)
            manifest = inv.manifest(z)
            transfer(inv,archive=z)
    print(f"OK {manifest['id']}  {len(inv.items)} files  {inv.total} bytes")


def pack(path, output=None):
    path = safe(path)
    inv = Inventory()
    inv.folder(path)
    manifest = inv.manifest()
    dest = new_path(output or (path.parent/(manifest["id"]+".zip")))
    require(dest.suffix.lower() == ".zip" and not dest.resolve().is_relative_to(path.resolve()),
            "Write a .zip outside the source folder")
    with staging(dest.parent) as tmp:
        zip_path = tmp/"package.zip"
        with zipfile.ZipFile(zip_path,"x",allowZip64=True) as z:
            transfer(inv,output=z)
        publish(zip_path,dest)
    print(f"Packed {manifest['id']} -> {dest}")


def mod_dir(root):
    root = safe(root)
    require(safe(root/"Gamma/Direct/GAMMA.exe").is_file(), "Expected Gamma/Direct/GAMMA.exe")
    mods = child(root, "Mods")
    require(not mods.exists() or mods.is_dir(), "Mods is not a directory")
    return mods


def order(mods):
    path = child(mods,"enabled.txt") if mods.exists() else mods/"enabled.txt"
    if not path.exists():
        return path,[]
    require(path.is_file() and path.stat().st_size <= 65536,"Invalid enabled.txt")
    lines = path.read_bytes().decode("utf-8-sig").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    parsed = []
    for line in lines:
        line = line.rstrip("\r")
        name = line.partition("#")[0].strip(" \t\r")
        parsed.append((mod_id(name) if name else "",line))
    return path,parsed


def write_order(mods, name, on):
    path, rows = order(mods)
    lines = []
    for entry,line in rows:
        if key(entry) != key(name):
            lines.append(line)
        elif "#" in line:
            lines.append(line[line.index("#"):])
    if on:
        lines.append(name)
    data = "".join(line+"\n" for line in lines).encode("utf-8")
    require(len(data)<=65536, "enabled.txt exceeds the runtime limit of 65536 bytes")
    with staging(mods) as tmp:
        new = tmp/"order"
        new.write_bytes(data)
        safe(path,missing=True)
        os.replace(new,path)


def inspect_mod(path, verify=False):
    require(path.is_dir(), f"Not installed: {path.name}")
    inv = Inventory()
    inv.folder(path)
    m = inv.manifest(fallback=path.name)
    require(key(m["id"]) == key(path.name), f"Manifest id does not match {path.name}")
    transfer(inv,quick=not verify)
    return inv


def install(root, archive, enable=False):
    mods = mod_dir(root)
    with zipfile.ZipFile(safe(archive)) as z:
        inv = Inventory()
        inv.archive(z)
        m = inv.manifest(z)
        name = m["id"]
        mods.mkdir(exist_ok=True)
        dest = new_path(mods/name)
        _, rows = order(mods)
        require(enable or not any(key(e)==key(name) for e,_ in rows),
                f"Stale enabled entry for {name}. Disable it first or install with --enable")
        with staging(mods) as tmp:
            packet = tmp/"packet"
            packet.mkdir()
            transfer(inv,archive=z,folder=packet)
            publish(packet,dest)
    print(f"Installed {name}")
    if enable:
        write_order(mods,name,True)
        print(f"Enabled {name}")


def toggle(root, name, on):
    mods = mod_dir(root)
    mod_id(name)
    require(mods.is_dir(),"No mods installed")
    path = child(mods,name)
    if on:
        inspect_mod(path,verify=True)
    elif not path.exists():
        require(any(key(e)==key(name) for e,_ in order(mods)[1]),f"Unknown mod: {name}")
    write_order(mods,path.name,on)
    print(("Enabled " if on else "Disabled ")+path.name)


def listing(root):
    mods = mod_dir(root)
    _, rows = order(mods)
    active = {}
    for name,_ in rows:
        if name:
            active.pop(key(name),None)
            active[key(name)] = name
    installed = {}
    if mods.exists():
        for folder in mods.iterdir():
            if not ID.fullmatch(folder.name):
                continue
            safe(folder)
            if folder.is_dir():
                k = key(mod_id(folder.name))
                require(k not in installed, f"Windows name collision: {folder.name}")
                installed[k] = folder
    owners = {}
    for i,k in enumerate(active,1):
        if k not in installed:
            print(f"[missing] {active[k]}")
            continue
        folder = installed.pop(k)
        inv = inspect_mod(folder)
        print(f"[{i}] {folder.name}")
        for name in inv.items:
            if name not in ("mod.json","preview.png"):
                owners.setdefault(key(name),[]).append((folder.name,name))
    for k in sorted(installed):
        print(f"[off] {installed[k].name}")
    if not active and not installed:
        print("No mods installed")
    for k in sorted(owners):
        group = owners[k]
        if len(group)>1:
            winner,name = group[-1]
            print(f"CONFLICT {name}  {' < '.join(a for a,_ in group)}  winner={winner}")
        for i in range(1,len(k.split("/"))):
            prefix = "/".join(k.split("/")[:i])
            if prefix in owners:
                print(f"FILE/DIRECTORY CONFLICT {prefix}  {owners[prefix][-1][0]} / {group[-1][0]}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    root_options = dict(type=Path, help="Game root containing Gamma/Direct/GAMMA.exe")
    parser.add_argument("--root",default=Path.cwd(),**root_options)
    commands = parser.add_subparsers(dest="action",required=True)
    for action,help_text in [
            ("init","Create a sample mod folder"),("check","Validate a folder or ZIP"),
            ("pack","Create a mod ZIP"),("install","Install a ZIP without overwriting existing mods"),
            ("enable","Enable and assign highest priority"),("disable","Disable without deletion"),
            ("list","Show installed mods, load order and active path conflicts")]:
        p = commands.add_parser(action,help=help_text)
        if action in ("enable","disable","install","list"):
            p.add_argument("--root",default=argparse.SUPPRESS,**root_options)
        if action in ("init","check","pack","install"):
            p.add_argument("path",type=Path)
        if action == "pack":
            p.add_argument("-o","--output",type=Path)
        if action == "install":
            p.add_argument("--enable",action="store_true")
        if action in ("enable","disable"):
            p.add_argument("id")
    args = parser.parse_args(argv)
    try:
        if args.action == "init":
            init(args.path)
        elif args.action == "check":
            check(args.path)
        elif args.action == "pack":
            pack(args.path,args.output)
        elif args.action == "install":
            install(args.root,args.path,args.enable)
        elif args.action == "list":
            listing(args.root)
        else:
            toggle(args.root,args.id,args.action == "enable")
        return 0
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,zipfile.LargeZipFile,zlib.error,
            EOFError,struct.error,OverflowError) as err:
        print(f"ERROR: {err}",file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
