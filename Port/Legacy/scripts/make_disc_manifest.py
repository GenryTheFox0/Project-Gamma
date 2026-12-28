"""Write a Disc.manifest (SHA-256, size and path per file) from an Xbox 360 disc image.

Input: an ISO or XISO, opened read-only. Output: a manifest for Source/.
Run: python scripts/make_disc_manifest.py <image.iso> <output.manifest>
"""
import hashlib
import struct
import sys
from pathlib import Path

PARTITIONS = (0, 0xFD90000, 0x18300000, 0x2080000)
SECTOR = 2048


def read_at(image, offset, size):
    image.seek(offset)
    data = image.read(size)
    if len(data) != size:
        raise ValueError("The disc image is truncated.")
    return data


def list_files(image, base, sector, size, prefix=""):
    """Yield (path, offset, size) for every file below one XDVDFS directory."""
    table = read_at(image, base + sector * SECTOR, size)
    pending, seen = [0], set()
    while pending:
        at = pending.pop()
        if at in seen:
            raise ValueError("The disc directory contains a loop.")
        seen.add(at)
        left, right, start, length, attributes, name_length = struct.unpack_from("<HHIIBB", table, at)
        if left == 0xFFFF:
            continue
        pending += [child * 4 for child in (left, right) if child]
        name = prefix + table[at + 14:at + 14 + name_length].decode("latin1")
        if attributes & 16:
            if length:
                yield from list_files(image, base, start, length, name + "/")
        else:
            yield name, base + start * SECTOR, length


def hash_file(image, offset, size):
    digest = hashlib.sha256()
    image.seek(offset)
    while size:
        block = image.read(min(size, 4 << 20))
        if not block:
            raise ValueError("The disc image is truncated.")
        digest.update(block)
        size -= len(block)
    return digest.hexdigest().upper()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as image:
        for base in PARTITIONS:
            image.seek(base + 32 * SECTOR)
            header = image.read(28)
            if header[:20] == b"MICROSOFT*XBOX*MEDIA":
                break
        else:
            sys.exit("This is not an Xbox 360 disc image.")
        root, size = struct.unpack_from("<II", header, 20)
        # The console system update is not part of the game.
        files = [f for f in list_files(image, base, root, size) if not f[0].startswith("$SystemUpdate/")]
        # Hash in disc order, then list default.xex first as the importer requires.
        lines = {name: f"{hash_file(image, at, n)} {n} {name}" for name, at, n in sorted(files, key=lambda f: f[1])}
    names = sorted(lines, key=lambda n: (n.lower() != "default.xex", n.lower()))
    Path(sys.argv[2]).write_text("".join(lines[n] + "\r\n" for n in names), encoding="ascii", newline="")
    print(f"Wrote {len(names)} files, {sum(f[2] for f in files)} bytes.")


if __name__ == "__main__":
    main()
