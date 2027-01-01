"""Extract and import assets of The Incredible Hulk (Xbox 360).

The game files are only read. An import writes a normal Project GAMMA mod, so disabling the mod restores the original
game.

Edit or upscale the extracted files with any tool between extract and import.

Usage (needs Python 3.10 or newer, Pillow and numpy, and ffmpeg for movies):
  python hulk_assets.py list     <game> [--type textures] [--match hulk*]
  python hulk_assets.py extract  <game> <folder> [--type textures] [--match hulk*] [--ffmpeg <path>]
  python hulk_assets.py import   <game> <folder> <mod folder> [--ffmpeg <path>] [--video-height 1080]
  python hulk_assets.py verify   <game> [--limit 200]

<game> is the folder that holds default.xex. <mod folder> is a new folder. Its name becomes the mod ID. To test at once,
use <installation>\\Mods\\MyMod, then run: python gamma_mod.py --root <installation> enable MyMod

Format notes come from AD010 (Hulk PC 2008 research, MIT). The texture tiling matches Xenia (BSD).
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

import gamma_mod

TYPES = ("textures", "models", "audio", "movies", "raw")
FOOTER = 52  # GPU descriptor at the end of every texture record.
FORMATS = {0x02: ("R8", 1, 1), 0x06: ("RGBA8", 1, 4), 0x12: ("BC1", 4, 8), 0x13: ("BC2", 4, 16),
           0x14: ("BC3", 4, 16), 0x1D: ("RGBA16F", 1, 8)}
STATE = ".hulk-assets.json"
MAX_TEXTURE = 4096  # Limits of the player's texture loader.
MAX_TEXTURE_FILE = 32 << 20
MAX_TEXTURES, MAX_TEXTURE_TOTAL = 2048, 512 << 20
MOVIE_HEIGHTS = (720, 1080)  # The game decodes movies on one processor thread. 1080 runs too slowly on many PCs.
MOVIE_BITRATE = 25_000_000  # Highest rate of imported movies in bits per second.
VIDEO_SUFFIXES = {".mkv", ".mp4", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".m2v", ".m1v"}


class AssetError(Exception):
    """A problem with one file that is reported to the user."""


def crc(name: str) -> int:
    return zlib.crc32(name.upper().encode("ascii")) & 0xFFFFFFFF


def be32(data: bytes, at: int) -> int:
    return struct.unpack_from(">I", data, at)[0]


def cstring(data: bytes, at: int) -> tuple[str, int]:
    end = data.index(0, at)
    return data[at:end].decode("ascii"), end + 1


# Archives


@dataclass(frozen=True)
class Record:
    key: int
    offset: int
    size: int


class Archives:
    """One index.ind and the .ARC files next to it."""

    def __init__(self, folder: Path):
        self.folder = folder
        raw = (folder / "index.ind").read_bytes()
        count = be32(raw, 0)
        if not 2 <= count <= 128 or count % 2:
            raise AssetError(f"{folder / 'index.ind'} is not an Xbox 360 index.")
        offsets = struct.unpack_from(f">{count + 1}I", raw, 4)
        self.groups: dict[str, dict[int, Record]] = {}
        for i in range(0, count, 2):
            name = raw[offsets[i]:offsets[i + 1]].split(b"\0", 1)[0].decode("ascii")
            table = offsets[i + 1]
            n = be32(raw, table)
            keys = struct.unpack_from(f">{n}I", raw, table + 4)
            self.groups[name] = {
                key: Record(key, *struct.unpack_from(">II", raw, table + 4 + 4 * n + 12 * j)) for j, key in enumerate(keys)}

    def path(self, group: str) -> Path:
        return self.folder / (group.upper()[:8] + ".ARC")

    def read(self, group: str, record: Record) -> bytes:
        with self.path(group).open("rb") as stream:
            stream.seek(record.offset)
            data = stream.read(record.size)
        if len(data) != record.size:
            raise AssetError(f"{self.path(group).name} is shorter than its index says.")
        return data


@lru_cache
def open_archives(folder: Path) -> Archives:
    return Archives(folder)


def data_folder(game: Path) -> Path:
    for folder in (game / "data" / "xenon", game / "xenon", game):
        if (folder / "index.ind").is_file():
            return folder
    raise AssetError(f"No index.ind was found under {game}.")


def all_archives(game: Path) -> list[Archives]:
    root = data_folder(game)
    folders = [root] + sorted(p.parent for p in root.glob("*/index.ind"))
    return [open_archives(folder) for folder in folders]


# Textures


@dataclass(frozen=True)
class Mip:
    streamed: bool
    width: int
    height: int
    offset: int
    pitch: int  # Storage size in blocks.
    rows: int
    x: int = 0  # Position in blocks inside a packed tail.
    y: int = 0


@dataclass
class Texture:
    name: str
    format: str
    block: int
    block_bytes: int
    mips: list[Mip]
    code: int = 0  # Xbox 360 format number.
    faces: int = 1


def padded(texels: int, block: int) -> int:
    return ((texels + block - 1) // block + 31) & ~31


def log2_ceil(value: int) -> int:
    return (value - 1).bit_length()


def descriptor(data: bytes) -> tuple[int, int, int, int]:
    at = len(data) - FOOTER
    code, size = be32(data, at + 32), be32(data, at + 36)
    if be32(data, at) != 3 or code not in FORMATS:
        raise AssetError("The texture descriptor is unknown.")
    return code, (size & 0x1FFF) + 1, ((size >> 13) & 0x1FFF) + 1, size >> 26


def parse_texture(resident: bytes, stream: bytes | None) -> Texture:
    if resident[:4] != b"LFXT":
        raise AssetError("This is not a texture record.")
    name, base = cstring(resident, 4)
    code, width, height, depth = descriptor(resident)
    label, block, size = FORMATS[code]
    end = len(resident) - FOOTER
    maximum = (be32(resident, len(resident) - 8) >> 6) & 15
    count = maximum + 1

    def levels(w: int, h: int, n: int, offset: int, streamed: bool) -> tuple[list[Mip], int]:
        result = []
        for i in range(n):
            mw, mh = max(1, w >> i), max(1, h >> i)
            pitch, rows = padded(mw, block), padded(mh, block)
            result.append(Mip(streamed, mw, mh, offset, pitch, rows))
            offset += pitch * rows * size
        return result, offset

    def packed(w: int, h: int, n: int, offset: int) -> tuple[list[Mip], int]:
        """Small levels share the last allocation."""
        lw, lh = log2_ceil(w), log2_ceil(h)
        tail = max(0, min(lw, lh) - 4)
        result, starts = [], {}
        for i in range(n):
            level = min(i, tail)
            if level not in starts:
                pitch = padded(max(1, (1 << lw) >> level) if level else w, block)
                rows = padded(max(1, (1 << lh) >> level) if level else h, block)
                starts[level] = (offset, pitch, rows)
                offset += pitch * rows * size
            x = y = 0
            if i >= tail:
                j = i - tail
                if j < 3:
                    shift = (16 >> j) // block
                    x, y = (0, shift) if lw > lh else (shift, 0)
                else:
                    shift = ((1 << (max(lw, lh) - tail)) >> (j - 2)) // block
                    x, y = (shift, 0) if lw > lh else (0, shift)
            start, pitch, rows = starts[level]
            result.append(Mip(False, max(1, w >> i), max(1, h >> i), start, pitch, rows, x, y))
        return result, offset

    if depth == 5:
        bytes_per_face = padded(width, block) * padded(height, block) * size
        mips, _ = levels(width, height, 1, end - 6 * bytes_per_face, False)
        return Texture(name, label, block, size, mips, code, 6)
    # The resident data ends at the descriptor, so its start follows from its length.
    for build in ((lambda o: levels(width, height, count, o, False)), (lambda o: packed(width, height, count, o))):
        _, length = build(0)
        start = end - length
        if start > base and be32(resident, start - 4) == length + FOOTER:
            mips, _ = build(start)
            break
    else:
        raise AssetError("The mip layout is unknown.")
    if stream:
        s_code, s_width, s_height, _ = descriptor(stream)
        s_count = ((be32(stream, len(stream) - 8) >> 6) & 15) + 1
        high, cursor = levels(s_width, s_height, s_count, 4, True)
        if s_code != code or cursor != len(stream) - FOOTER or (s_width >> s_count, s_height >> s_count) != (width, height):
            raise AssetError("The streamed levels do not match the texture.")
        mips = high + mips
    return Texture(name, label, block, size, mips, code)


def tile_offsets(mip: Mip, block: int, block_bytes: int) -> np.ndarray:
    """Byte offset of every block of a level inside its 32x32-block tiled storage."""
    bw, bh = (mip.width + block - 1) // block, (mip.height + block - 1) // block
    y, x = np.mgrid[mip.y:mip.y + bh, mip.x:mip.x + bw].astype(np.int64)
    log = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}[block_bytes]
    outer = ((y >> 5) * (mip.pitch >> 5) + (x >> 5)) << 6
    value = (outer | (((y >> 1) & 7) << 3) | (x & 7)) << log
    pipe = ((x >> 3) & 3) ^ (((y >> 3) & 1) << 1)
    return (((y & 1) << 4) | (pipe << 6) | (((y >> 4) & 1) << 11) | (value & 15) | (((value >> 4) & 1) << 5)
            | (((value >> 5) & 7) << 8) | ((value >> 8) << 12))


def read_level(texture: Texture, index: int, resident: bytes, stream: bytes | None, face: int = 0) -> bytes:
    mip = texture.mips[index]
    source = np.frombuffer(stream if mip.streamed else resident, np.uint8)
    offsets = tile_offsets(mip, texture.block, texture.block_bytes)
    start = mip.offset + face * mip.pitch * mip.rows * texture.block_bytes
    return source[start + offsets[..., None] + np.arange(texture.block_bytes)].tobytes()


def swap16(data: bytes) -> bytes:
    return np.frombuffer(data, ">u2").astype("<u2").tobytes()


def dds(label: str, width: int, height: int, levels: list[bytes], faces: int = 1,
        extended: bool = False) -> bytes:
    """Levels hold little-endian PC data, all levels of one face after another. The HD loader needs the extended header."""
    mips = len(levels) // faces
    fourcc = {"BC1": b"DXT1", "BC2": b"DXT3", "BC3": b"DXT5"}.get(label, b"DX10") if not extended else b"DX10"
    dxgi = {"R8": 61, "RGBA8": 28, "RGBA16F": 10, "BC1": 71, "BC2": 74, "BC3": 77}[label]
    caps2 = 0xFE00 if faces == 6 else 0
    head = struct.pack("<4s7I44x2I4s5I5I", b"DDS ", 124, 0x000A1007, height, width, len(levels[0]), 0, mips,
                       32, 4, fourcc, 0, 0, 0, 0, 0, 0x401008 if mips > 1 or faces > 1 else 0x1000, caps2, 0, 0, 0)
    if fourcc == b"DX10":
        head += struct.pack("<5I", dxgi, 3, 4 if faces == 6 else 0, 1, 0)
    return head + b"".join(levels)


def swap_red_blue(data: bytes) -> bytes:
    """RGBA pixels as BGRA, or the other way round."""
    return np.frombuffer(data, np.uint8).reshape(-1, 4)[:, [2, 1, 0, 3]].tobytes()


def pc_level(label: str, data: bytes) -> bytes:
    """The archives keep blocks in PC byte order, except BGRA pixels and half floats."""
    if label == "RGBA8":
        return swap_red_blue(data)
    return swap16(data) if label == "RGBA16F" else data


def to_image(label: str, width: int, height: int, data: bytes) -> Image.Image | None:
    if label in ("BC1", "BC2", "BC3"):
        return Image.frombytes("RGBA", (width, height), data, "bcn", int(label[2]))
    if label == "RGBA8":
        return Image.frombytes("RGBA", (width, height), pc_level(label, data))
    if label == "R8":
        return Image.frombytes("L", (width, height), data)
    return None


def pack_key(texture: Texture, mip: Mip, data: bytes) -> int:
    """The name the player gives a texture: a hash of its format, its size and the untiled bytes of its first level."""
    return player_hash(data, player_hash(struct.pack("<3I", texture.code, mip.width, mip.height)))


def player_hash(data: bytes, seed: int = 0) -> int:
    """Hash64 of the player."""
    mask, factor = 0xFFFFFFFFFFFFFFFF, 0x9E3779B97F4A7C15
    value = seed ^ len(data) * factor & mask
    whole = len(data) & ~7
    for (word,) in struct.iter_unpack("<Q", data[:whole]):
        value = (value ^ word) * factor & mask
        value ^= value >> 29
    value = (value ^ int.from_bytes(data[whole:], "little")) * factor & mask
    return value ^ value >> 32


# Models


def parse_meshes(data: bytes) -> tuple[str, list[dict]]:
    if data[:6] != b"\0\1\0\0\0\0":
        raise AssetError("This is not an Xbox 360 model.")
    name, at = cstring(data, 6)
    surfaces = be32(data, at + 1)
    names = []
    cursor = at + 5
    for _ in range(surfaces):
        try:
            material, meta = cstring(data, cursor)
            cursor = meta + 44 + be32(data, meta + 32)
            if be32(data, meta + 20) != 1 or cursor > len(data):
                raise ValueError
            names.append(material)
        except (ValueError, struct.error, UnicodeDecodeError):
            cursor = at + 5
            break
    meshes = []
    at = cursor
    while at + 15 < len(data):
        mesh = None
        if data[at] == 1 and be32(data, at + 1) == 0 or be32(data, at + 8) == 0x0200000C and be32(data, at + 1) < surfaces:
            mesh = parse_mesh(data, at)
        if mesh:
            mesh["material"] = names[be32(data, at + 1)] if be32(data, at + 1) < len(names) else ""
            meshes.append(mesh)
            at = mesh["vertices"] + mesh["count"] * mesh["stride"]
        else:
            at += 1
    return name, meshes


def parse_mesh(data: bytes, at: int) -> dict | None:
    attributes, stride = data[at + 5], data[at + 6]
    counts = at + 8 + attributes * 4
    if not 1 <= attributes <= 16 or not 12 <= stride <= 192 or stride % 4 or data[at + 7] or counts + 7 > len(data):
        return None
    indices = int.from_bytes(data[counts:counts + 3], "big")
    count = be32(data, counts + 3)
    if not 3 <= indices <= 65535 or indices % 3 or not 3 <= count <= 65535:
        return None
    ib = counts + 7
    vb = ib + 2 * indices
    if vb + count * stride > len(data):
        return None
    index = np.frombuffer(data, ">u2", indices, ib)
    if index.max() != count - 1:
        return None
    position = vertex_field(data, vb, stride, count, 0, ">f4", 3)
    if not np.isfinite(position).all() or np.abs(position).max() > 1e6:
        return None
    # Declaration entries hold type, usage, usage index and the end offset of the attribute.
    offset, uv, normal = 0, None, None
    for i in range(attributes):
        kind, usage, usage_index, end = data[at + 8 + 4 * i:at + 12 + 4 * i]
        if usage == 5 and usage_index == 0 and uv is None:
            uv = offset
        if usage == 3 and normal is None:
            normal = offset
        offset = end
    return {"indices": ib, "index_count": indices, "vertices": vb, "count": count, "stride": stride, "uv": uv, "normal": normal}


def vertex_field(data: bytes, start: int, stride: int, count: int, offset: int, kind: str, lanes: int) -> np.ndarray:
    width = np.dtype(kind).itemsize * lanes
    rows = np.lib.stride_tricks.as_strided(
        np.frombuffer(data, np.uint8, (count - 1) * stride + offset + width, start)[offset:], (count, width), (stride, 1))
    return rows.copy().view(kind).reshape(count, lanes)


def mesh_to_obj(name: str, meshes: list[dict], data: bytes) -> str:
    lines = ["# Extracted by hulk_assets.py. Move vertices freely, but keep their number and order.", f"o {name}"]
    first = 1
    for i, mesh in enumerate(meshes):
        lines.append(f"g mesh_{i}")
        if mesh["material"]:
            lines.append(f"usemtl {mesh['material']}")
        position = vertex_field(data, mesh["vertices"], mesh["stride"], mesh["count"], 0, ">f4", 3)
        lines += ["v %.9g %.9g %.9g" % tuple(v) for v in position]
        if mesh["uv"] is not None:
            uv = vertex_field(data, mesh["vertices"], mesh["stride"], mesh["count"], mesh["uv"], ">f2", 2)
            lines += ["vt %.9g %.9g" % (u, 1 - v) for u, v in uv.astype(np.float64)]
        index = np.frombuffer(data, ">u2", mesh["index_count"], mesh["indices"]).astype(int).reshape(-1, 3) + first
        lines += ["f " + " ".join(f"{v}/{v}" if mesh["uv"] is not None else str(v) for v in face) for face in index]
        first += mesh["count"]
    return "\n".join(lines) + "\n"


def obj_to_model(text: str, data: bytes) -> bytes:
    _, meshes = parse_meshes(data)
    lists = {"v": [], "vt": []}
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] in lists:
            lists[parts[0]].append([float(x) for x in parts[1:4 if parts[0] == "v" else 3]])
    total = sum(m["count"] for m in meshes)
    if len(lists["v"]) != total:
        raise AssetError(f"The model needs exactly {total} vertices, but the file has {len(lists['v'])}. "
                         "Export it with vertex order kept and without splitting or merging vertices.")
    with_uv = sum(m["count"] for m in meshes if m["uv"] is not None)
    use_uv = len(lists["vt"]) == with_uv
    result = np.frombuffer(data, np.uint8).copy()
    first = first_uv = 0
    for mesh in meshes:
        rows = np.lib.stride_tricks.as_strided(result[mesh["vertices"]:], (mesh["count"], mesh["stride"]), (mesh["stride"], 1))
        position = np.array(lists["v"][first:first + mesh["count"]], ">f4")
        old = vertex_field(data, mesh["vertices"], mesh["stride"], mesh["count"], 0, ">f4", 3)
        changed = np.abs(position - old).max(1) > np.maximum(np.abs(old).max(1), 1) * 1e-6
        rows[changed, :12] = position[changed].copy().view(np.uint8).reshape(-1, 12)
        first += mesh["count"]
        if use_uv and mesh["uv"] is not None:
            uv = np.array(lists["vt"][first_uv:first_uv + mesh["count"]], np.float64)
            uv[:, 1] = 1 - uv[:, 1]
            first_uv += mesh["count"]
            old = vertex_field(data, mesh["vertices"], mesh["stride"], mesh["count"], mesh["uv"], ">f2", 2).astype(np.float64)
            # Some original UV rows contain non-finite padding. Preserve these byte for byte.
            valid = np.isfinite(old).all(1)
            if not np.isfinite(uv[valid]).all() or (np.abs(uv[valid]) > np.finfo(np.float16).max).any():
                raise AssetError("UV coordinates must be finite and fit the original format.")
            changed = np.zeros(len(old), dtype=bool)
            changed[valid] = np.abs(uv[valid] - old[valid]).max(1) > np.maximum(np.abs(old[valid]).max(1), 1) * 1e-5
            rows[changed, mesh["uv"]:mesh["uv"] + 4] = uv[changed].astype(">f2").view(np.uint8).reshape(-1, 4)
    return result.tobytes()


# Audio

IMA_STEPS = np.array([
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
    130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166,
    1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845,
    8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767])
IMA_MOVES = np.array([-1, -1, -1, -1, 2, 4, 6, 8] * 2)


@dataclass(frozen=True)
class Sample:
    name: str
    frames: int
    mode: int
    rate: int
    channels: int
    offset: int  # Inside the bank record.
    size: int

    @property
    def codec(self) -> str:
        if self.mode & 0x200:
            return "mpeg"
        if self.mode & 0x400000:
            return "ima"
        return "xma" if self.mode & 0x1000000 else "pcm"


def parse_bank(data: bytes) -> tuple[str, list[Sample]]:
    name, end = cstring(data, 0)
    at = end + 8
    if data[at:at + 4] != b"FSB3":
        raise AssetError("This is not an FSB3 sound bank.")
    count, headers = struct.unpack_from("<2I", data, at + 4)
    cursor, payload = at + 24, at + 24 + headers
    samples = []
    for _ in range(count):
        size, label, frames, length = struct.unpack_from("<H30s2I", data, cursor)
        mode, rate = struct.unpack_from("<2I", data, cursor + 48)
        channels = struct.unpack_from("<H", data, cursor + 62)[0]
        samples.append(Sample(label.split(b"\0")[0].decode("ascii"), frames, mode, rate, channels, payload, length))
        payload += length
        cursor += size
    if payload > len(data):
        raise AssetError("The sound bank is truncated.")
    return name.removesuffix(".fsb"), samples


def ima_decode(data: bytes, channels: int, frames: int) -> np.ndarray:
    """Decodes all 64-frame blocks at once."""
    blocks = np.frombuffer(data, np.uint8, frames // 64 * 36 * channels).reshape(-1, 36 * channels)
    pcm = np.zeros((len(blocks), 64, channels), np.int16)
    for c in range(channels):
        value = blocks[:, 4 * c:4 * c + 2].copy().view("<i2")[:, 0].astype(int)
        index = blocks[:, 4 * c + 2].astype(int)
        pcm[:, 0, c] = value
        for n in range(63):
            raw = blocks[:, 4 * channels + 4 * c + n // 8 * 4 * channels + n % 8 // 2]
            code = (raw >> (4 * (n & 1))).astype(int) & 15
            step = IMA_STEPS[index]
            delta = (step >> 3) + (code & 1) * (step >> 2) + (code >> 1 & 1) * (step >> 1) + (code >> 2 & 1) * step
            value = np.clip(value + np.where(code & 8, -delta, delta), -32768, 32767)
            index = np.clip(index + IMA_MOVES[code], 0, 88)
            pcm[:, n + 1, c] = value
    return pcm.reshape(-1, channels)


def ima_encode(pcm: np.ndarray) -> bytes:
    """Every block restarts the predictor, so blocks are encoded independently. The step index is tried at 89 values."""
    channels = pcm.shape[1]
    count = len(pcm) // 64
    source = pcm[:count * 64].reshape(count, 64, channels).astype(int)
    out = np.zeros((count, 36 * channels), np.uint8)
    for c in range(channels):
        target = source[:, :, c]
        best_error = np.full(count, np.iinfo(np.int64).max)
        best = np.zeros((count, 63), np.uint8)
        best_index = np.zeros(count, np.uint8)
        guess = np.searchsorted(IMA_STEPS, np.abs(np.diff(target, axis=1)).mean(1)).clip(0, 88)
        for shift in (-16, -10, -5, 0, 5, 10):
            start = (guess + shift).clip(0, 88)
            value, index = target[:, 0].copy(), start.copy()
            codes, error = np.zeros((count, 63), np.uint8), np.zeros(count, np.int64)
            for n in range(63):
                step = IMA_STEPS[index]
                want = target[:, n + 1] - value
                size = np.abs(want)
                bits = np.minimum(size * 4 // step, 7)
                delta = (step >> 3) + (bits & 1) * (step >> 2) + (bits >> 1 & 1) * (step >> 1) + (bits >> 2 & 1) * step
                value = np.clip(value + np.where(want < 0, -delta, delta), -32768, 32767)
                codes[:, n] = bits | np.where(want < 0, 8, 0)
                index = np.clip(index + IMA_MOVES[bits], 0, 88)
                error += (target[:, n + 1] - value) ** 2
            better = error < best_error
            best_error[better], best[better], best_index[better] = error[better], codes[better], start[better]
        out[:, 4 * c:4 * c + 2] = target[:, :1].astype("<i2").view(np.uint8)
        out[:, 4 * c + 2] = best_index
        for n in range(63):
            out[:, 4 * channels + 4 * c + n // 8 * 4 * channels + n % 8 // 2] |= best[:, n] << (4 * (n & 1))
    return out.tobytes()


def write_wav(path: Path, pcm: np.ndarray, rate: int) -> None:
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(pcm.shape[1])
        stream.setsampwidth(2)
        stream.setframerate(rate)
        stream.writeframes(pcm.astype("<i2").tobytes())


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    try:
        with wave.open(str(path), "rb") as stream:
            if stream.getsampwidth() != 2:
                raise AssetError("Save the sound as a 16-bit PCM WAV file.")
            pcm = np.frombuffer(stream.readframes(stream.getnframes()), "<i2").reshape(-1, stream.getnchannels())
            return pcm, stream.getframerate()
    except wave.Error as error:
        raise AssetError(f"The WAV file cannot be read: {error}.") from error


def fit_pcm(pcm: np.ndarray, rate: int, sample: Sample) -> np.ndarray:
    """Converts to the sample's rate, channels and length."""
    pcm = pcm.astype(np.float64)
    if pcm.shape[1] != sample.channels:
        pcm = np.repeat(pcm.mean(1, keepdims=True), sample.channels, 1)
    if rate != sample.rate:
        at = np.arange(int(len(pcm) * sample.rate / rate)) * rate / sample.rate
        pcm = np.stack([np.interp(at, np.arange(len(pcm)), pcm[:, c]) for c in range(sample.channels)], 1)
    if len(pcm) > sample.frames:
        print(f"  {sample.name}: cut from {len(pcm) / sample.rate:.2f} s to the original {sample.frames / sample.rate:.2f} s.")
    pcm = pcm[:sample.frames]
    pcm = np.concatenate([pcm, np.zeros((sample.frames - len(pcm), sample.channels))])
    return np.clip(np.round(pcm), -32768, 32767).astype(np.int16)


# Extract


# Movies


@dataclass(frozen=True)
class Chunk:
    """One chunk of a CRI USM movie. The payload starts after a 32 byte header."""
    kind: bytes  # CRID, @SFV (video) or @SFA (sound).
    head: bytes
    payload: bytes

    @property
    def channel(self) -> int:
        return self.head[12]

    @property
    def is_data(self) -> bool:
        return self.head[15] == 0

    def pack(self) -> bytes:
        padding = -len(self.payload) % 32
        head = bytearray(self.head)
        struct.pack_into(">I", head, 4, 24 + len(self.payload) + padding)
        struct.pack_into(">H", head, 10, padding)
        return bytes(head) + self.payload + bytes(padding)


def read_movie(data: bytes) -> list[Chunk]:
    chunks, at = [], 0
    while at < len(data):
        kind = data[at:at + 4]
        size, offset, padding = struct.unpack_from(">IxBH", data, at + 4)
        if kind not in (b"CRID", b"@SFV", b"@SFA") or offset != 24 or at + 8 + size > len(data):
            raise AssetError("This is not a supported CRI USM movie.")
        chunks.append(Chunk(kind, data[at:at + 32], data[at + 32:at + 8 + size - padding]))
        at += 8 + size
    return chunks


def table_fields(table: bytes) -> list[dict[str, tuple[int, str, int]]]:
    """Numbers of a CRI @UTF table: offset, format and value of each named field, for every row."""
    codes = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "Q", 7: "q", 8: "f", 9: "d", 10: "I", 11: "Q"}
    if table[:4] != b"@UTF":
        raise AssetError("The movie has no header table.")
    rows, strings = struct.unpack_from(">II", table, 8)
    columns, width, count = struct.unpack_from(">HHI", table, 24)
    at, result = 32, [{} for _ in range(count)]
    cursors = [8 + rows + i * width for i in range(count)]
    for _ in range(columns):
        flags = table[at]
        start = 8 + strings + be32(table, at + 1)
        name = table[start:table.index(0, start)].decode("ascii")
        code = ">" + codes[flags & 15]
        at += 5
        if flags >> 4 == 3:  # One value for all rows.
            for row in result:
                row[name] = (at, code, struct.unpack_from(code, table, at)[0])
            at += struct.calcsize(code)
        elif flags >> 4 == 5:
            for i, row in enumerate(result):
                row[name] = (cursors[i], code, struct.unpack_from(code, table, cursors[i])[0])
                cursors[i] += struct.calcsize(code)
    return result


def set_fields(table: bytes, row: int, **values: int) -> bytes:
    fields, result = table_fields(table)[row], bytearray(table)
    for name, value in values.items():
        struct.pack_into(fields[name][1], result, fields[name][0], value)
    return bytes(result)


def split_pictures(stream: bytes) -> list[bytes]:
    """Cuts an MPEG-1 stream so that each part holds one picture and the headers before it."""
    starts, at, header, pictures = [], 0, None, 0
    while (at := stream.find(b"\0\0\1", at)) >= 0 and at + 3 < len(stream):
        code = stream[at + 3]
        if code in (0xB3, 0xB8) and header is None:
            header = at
        elif code == 0:
            starts.append(at if header is None else header)
            header = None
            pictures += 1
        at += 4
    if not pictures or starts[0] != 0:
        raise AssetError("The converted video is not an MPEG-1 stream.")
    return [stream[a:b] for a, b in zip(starts, [*starts[1:], len(stream)])]


def is_picture(chunk: Chunk) -> bool:
    return chunk.kind == b"@SFV" and chunk.is_data


def replace_pictures(chunks: list[Chunk], pictures: list[bytes], width: int, height: int) -> bytes:
    """Puts new pictures in the place of the old ones. Sound, timing and chunk order stay as they are."""
    old_size = sum(len(c.payload) for c in chunks if is_picture(c))
    new_size = sum(map(len, pictures))
    largest = ((max(map(len, pictures)) + 31) & ~31) + 32
    following = iter(pictures)
    result = []
    for chunk in chunks:
        payload = chunk.payload
        if is_picture(chunk):
            payload = next(following)
        elif chunk.kind == b"@SFV" and payload[:4] == b"@UTF":
            payload = set_fields(payload, 0, width=width, height=height, mat_width=width, mat_height=height, ixsize=largest)
        result.append(Chunk(chunk.kind, chunk.head, payload))
    # The first chunk lists the whole file and its streams. The game sizes its read buffer from it.
    table = result[0].payload
    rows = table_fields(table)
    video = next(i for i, row in enumerate(rows) if row["stmid"][2] == 0x40534656)
    old_rate = rows[video]["avbps"][2]
    rate = round(old_rate * new_size / old_size)
    for index in (0, video):
        row = {name: field[2] for name, field in rows[index].items()}
        table = set_fields(table, index, avbps=row["avbps"] + rate - old_rate,
                           minbuf=row["minbuf"] + max(0, rate - old_rate) // 16)
    growth = sum(len(c.pack()) for c in result) - sum(len(c.pack()) for c in chunks)
    table = set_fields(table, 0, filesize=rows[0]["filesize"][2] + growth)
    table = set_fields(table, video, filesize=rows[video]["filesize"][2] + new_size - old_size)
    # The first chunk is always padded to 2048 bytes.
    padding = 2048 - 32 - len(table)
    head = bytearray(result[0].head)
    struct.pack_into(">I", head, 4, 2040)
    struct.pack_into(">H", head, 10, padding)
    return bytes(head) + table + bytes(padding) + b"".join(c.pack() for c in result[1:])


def movie_info(chunks: list[Chunk]) -> dict[str, int]:
    table = next(c.payload for c in chunks if c.kind == b"@SFV" and c.payload[:4] == b"@UTF")
    return {name: field[2] for name, field in table_fields(table)[0].items()}


def movie_rate(info: dict[str, int]) -> str:
    return "30000/1001" if info["framerate_n"] == 29970 else f"{info['framerate_n']}/{info['framerate_d']}"


def run_ffmpeg(ffmpeg: str, *arguments: object) -> None:
    try:
        done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-y", *map(str, arguments)], capture_output=True, text=True)
    except FileNotFoundError:
        raise AssetError("Movies need ffmpeg. Install it or pass --ffmpeg <path to ffmpeg.exe>.") from None
    if done.returncode:
        raise AssetError((done.stderr.strip().splitlines() or ["ffmpeg failed."])[-1])


def extract_movie(source: Path, target: Path, ffmpeg: str) -> None:
    """Writes one MKV with the untouched video and every language as a FLAC track."""
    chunks = read_movie(source.read_bytes())
    info = movie_info(chunks)
    channels = sorted({c.channel for c in chunks if c.kind == b"@SFA"})
    target.parent.mkdir(parents=True, exist_ok=True)
    parts = [target.with_suffix(".m1v"), *(target.with_suffix(f".{n}.adx") for n in channels)]
    try:
        parts[0].write_bytes(b"".join(c.payload for c in chunks if is_picture(c)))
        for channel, part in zip(channels, parts[1:]):
            part.write_bytes(b"".join(c.payload for c in chunks if c.kind == b"@SFA" and c.channel == channel and c.is_data))
        inputs = ["-fflags", "+genpts", "-framerate", movie_rate(info), "-f", "mpegvideo", "-i", parts[0]]
        maps = ["-map", "0:v"]
        for i, part in enumerate(parts[1:], 1):
            inputs += ["-f", "adx", "-i", part]
            maps += ["-map", f"{i}:a"]
        # ffmpeg places every picture after the first one frame late when it numbers a bare stream.
        times = "setts=pts='if(N,PTS-DURATION,PTS)':dts=DTS-DURATION"
        run_ffmpeg(ffmpeg, *inputs, *maps, "-c:v", "copy", "-bsf:v", times, "-avoid_negative_ts", "disabled", "-c:a", "flac", "-f", "matroska", target)
    finally:
        for part in parts:
            part.unlink(missing_ok=True)


def import_movie(original: Path, video: Path, target: Path, ffmpeg: str, limit: int) -> None:
    """Converts any video to the game's MPEG-1 format and puts it in a copy of the original movie."""
    chunks = read_movie(original.read_bytes())
    info = movie_info(chunks)
    frames = sum(is_picture(c) for c in chunks)
    lead = next(c.payload for c in chunks if is_picture(c))
    lead = lead[:lead.index(b"\0\0\1\xb3")]
    stream = target.with_suffix(".m1v")
    box = f"min({limit * 16 // 9}\\,iw)", f"min({limit}\\,ih)"
    # The last picture is repeated when the edited video is slightly short.
    filters = (f"fps={movie_rate(info)},scale={box[0]}:{box[1]}:force_original_aspect_ratio=decrease:force_divisible_by=4:"
               "flags=lanczos,setsar=1,tpad=stop_mode=clone:stop_duration=0.5,format=yuv420p")
    try:
        # Quality 2 is close to lossless. The limit keeps the busiest scenes within what the game reads in time.
        run_ffmpeg(ffmpeg, "-i", video, "-map", "0:v:0", "-an", "-vf", filters, "-frames:v", frames, "-c:v", "mpeg1video",
                   "-q:v", 2, "-maxrate", MOVIE_BITRATE, "-bufsize", MOVIE_BITRATE // 4, "-g", 12, "-bf", 2, "-f", "mpeg1video", stream)
        body = stream.read_bytes()
    finally:
        stream.unlink(missing_ok=True)
    pictures = split_pictures(body)
    if len(pictures) != frames:
        raise AssetError(f"The video has {len(pictures)} frames at {movie_rate(info)} fps. The original has {frames}.")
    size = int.from_bytes(body[4:7], "big")
    width, height = size >> 12, size & 0xFFF
    if abs(width * info["height"] / (height * info["width"]) - 1) > 0.01:
        raise AssetError(f"Keep the {info['width']}:{info['height']} shape of the original.")
    pictures[0] = lead + pictures[0]
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(replace_pictures(chunks, pictures, width, height))
    temporary.replace(target)


def edited_movie(folder: Path, name: str, digest: str) -> Path | None:
    """The changed MKV, or a video with the same name and another extension, such as 1112A.mp4."""
    path = folder / name
    others = [p for p in path.parent.glob(path.stem + ".*") if p.suffix.lower() in VIDEO_SUFFIXES and p != path]
    if len(others) > 1:
        raise AssetError("Keep only one edited video for this movie.")
    if others:
        return others[0]
    return path if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != digest else None


class Extractor:
    def __init__(self, folder: Path):
        self.folder = folder
        self.manifest: dict[str, dict] = {}
        self.failed: list[str] = []

    def put(self, relative: str, data: bytes, **source) -> None:
        path = self.folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.manifest[relative] = {"sha256": hashlib.sha256(data).hexdigest(), **source}


def safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "._- " else "_" for c in name)


def wanted(name: str, pattern: str | None) -> bool:
    return not pattern or fnmatch.fnmatch(name.lower(), pattern.lower())


def texture_records(archives: Archives):
    streams = archives.groups.get("TexStreams", {})
    for record in archives.groups.get("Textures", {}).values():
        data = archives.read("Textures", record)
        try:
            name = cstring(data, 4)[0]
        except (ValueError, UnicodeDecodeError):
            name = f"{record.key:08X}"
        yield name, record, data, streams.get(crc(name + "_STREAM"))


def bank_records(archives: Archives):
    for group in ("WaveBanks", "Sounds"):
        for record in archives.groups.get(group, {}).values():
            data = archives.read(group, record)
            if b"FSB3" in data[:160]:
                yield group, record, data


def extract_texture(out: Extractor, prefix: str, archives: Archives, record: Record, data: bytes, streamed: Record | None) -> str:
    stream = archives.read("TexStreams", streamed) if streamed else None
    texture = parse_texture(data, stream)
    base = f"{prefix}textures/{safe(texture.name)}"
    first = texture.mips[0]
    if texture.faces == 1 and texture.format != "RGBA16F":
        image = to_image(texture.format, first.width, first.height, read_level(texture, 0, data, stream))
        path = out.folder / f"{base}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, compress_level=1)
        out.manifest[f"{base}.png"] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "type": "texture",
                                       "folder": archives.folder.name, "key": record.key}
    else:
        levels = [pc_level(texture.format, read_level(texture, i, data, stream, face))
                  for face in range(texture.faces) for i in range(len(texture.mips))]
        out.put(f"{base}.dds", dds(texture.format, first.width, first.height, levels, texture.faces), type="reference")
    return texture.name


def named_archives(game: Path):
    """Yields every archive set with the folder prefix of its output names."""
    root = data_folder(game)
    for archives in all_archives(game):
        yield archives, "" if archives.folder == root else archives.folder.name + "/"


def open_texture(archives, data: bytes):
    """Returns a texture record and the high resolution levels that the game streams for it, or None."""
    record = archives.groups.get("TexStreams", {}).get(crc(cstring(data, 4)[0] + "_STREAM"))
    stream = archives.read("TexStreams", record) if record else None
    return parse_texture(data, stream), stream


def extract(game: Path, folder: Path, kinds: list[str], pattern: str | None, ffmpeg: str) -> int:
    out = Extractor(folder)
    root = data_folder(game)
    counts = dict.fromkeys(kinds, 0)

    def guard(label: str, kind: str, action) -> None:
        try:
            counts[kind] += action() is not False
        except (AssetError, ValueError, IndexError, KeyError, struct.error, UnicodeDecodeError) as error:
            out.failed.append(f"{label}: {error}")

    for archives, prefix in named_archives(game):
        if "textures" in kinds:
            with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
                jobs = []
                for name, record, data, streamed in texture_records(archives):
                    if wanted(name, pattern):
                        jobs.append((name, pool.submit(extract_texture, out, prefix, archives, record, data, streamed)))
                    if len(jobs) >= 64:
                        name, job = jobs.pop(0)
                        guard(name, "textures", job.result)
                for name, job in jobs:
                    guard(name, "textures", job.result)
        if "models" in kinds:
            for record in archives.groups.get("Models", {}).values():
                data = archives.read("Models", record)

                def model(data=data, record=record):
                    name, meshes = parse_meshes(data)
                    if not wanted(name, pattern) or not meshes:
                        return False
                    out.put(f"{prefix}models/{safe(name)}.obj", mesh_to_obj(name, meshes, data).encode(), type="model",
                            folder=archives.folder.name, key=record.key)
                guard(f"model {record.key:08X}", "models", model)
        if "audio" in kinds:
            for group, record, data in bank_records(archives):
                def bank(group=group, data=data, record=record):
                    name, samples = parse_bank(data)
                    if not wanted(name, pattern):
                        return False
                    for i, sample in enumerate(samples):
                        path = f"{prefix}audio/{safe(name)}/{i:03}_{safe(sample.name)}"
                        source = {"folder": archives.folder.name, "group": group, "key": record.key, "sample": i}
                        payload = data[sample.offset:sample.offset + sample.size]
                        if sample.codec == "ima":
                            target = out.folder / f"{path}.wav"
                            target.parent.mkdir(parents=True, exist_ok=True)
                            write_wav(target, ima_decode(payload, sample.channels, sample.frames // 64 * 64), sample.rate)
                            out.manifest[f"{path}.wav"] = {"sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                                                           "type": "sound", **source}
                        else:
                            suffix = {"mpeg": "mp2", "xma": "xma", "pcm": "pcm"}[sample.codec]
                            out.put(f"{path}.{suffix}", payload, type="payload", **source)
                guard(f"bank {record.key:08X}", "audio", bank)
        if "raw" in kinds:
            for group, records in archives.groups.items():
                for record in records.values():
                    if group in ("Textures", "TexStreams", "Models", "WaveBanks") or not wanted(group, pattern):
                        continue
                    guard(f"{group} {record.key:08X}", "raw", lambda g=group, r=record: out.put(
                        f"{prefix}raw/{g}/{r.key:08X}.bin", archives.read(g, r), type="record",
                        folder=archives.folder.name, group=g, key=r.key))
    if "movies" in kinds:
        def movie(path: Path) -> None:
            name = f"{path.parent.name}/{path.stem}.mkv"
            extract_movie(path, folder / name, ffmpeg)
            out.manifest[name] = {"sha256": hashlib.sha256((folder / name).read_bytes()).hexdigest(), "type": "movie",
                                  "folder": path.parent.name, "file": path.name}
        with ThreadPoolExecutor(4) as pool:
            jobs = [(p.name, pool.submit(movie, p)) for p in sorted(root.glob("*movies/*.USM")) if wanted(p.stem, pattern)]
            for name, job in jobs:
                guard(name, "movies", job.result)
    folder.mkdir(parents=True, exist_ok=True)
    state = folder / STATE
    if state.exists():
        out.manifest = json.loads(state.read_text(encoding="utf-8")) | out.manifest
    state.write_text(json.dumps(out.manifest, indent=0), encoding="utf-8")
    labels = {"audio": "sound banks", "raw": "raw records"}
    print("Extracted " + ", ".join(f"{n} {labels.get(kind, kind)}" for kind, n in counts.items()) + f" to {folder}.")
    report_failures(out.failed)
    return 0


def report_failures(failed: list[str]) -> None:
    if failed:
        print(f"Skipped {len(failed)} files:")
        for line in failed[:20]:
            print(f"  {line}")
        if len(failed) > 20:
            print(f"  and {len(failed) - 20} more.")


# Import


def bc_encode(image: Image.Image, label: str) -> bytes:
    """Encodes one level with Pillow. The size must be a multiple of 4, or smaller than 4."""
    width, height = max(4, (image.width + 3) & ~3), max(4, (image.height + 3) & ~3)
    if image.size != (width, height):
        image = Image.fromarray(np.pad(np.asarray(image), ((0, height - image.height), (0, width - image.width), (0, 0)), "edge"))
    from io import BytesIO
    stream = BytesIO()
    image.save(stream, "DDS", pixel_format={"BC1": "DXT1", "BC2": "DXT3", "BC3": "DXT5"}[label])
    return stream.getvalue()[128:]


def texture_levels(path: Path, texture: Texture) -> list[tuple[int, int, bytes]]:
    """Every level of an edited picture down to one pixel, in the format of the original texture."""
    with Image.open(path) as source:
        image = source.convert("RGBA")
    first = texture.mips[0]
    if texture.format not in ("BC1", "BC2", "BC3", "RGBA8"):
        raise AssetError(f"{texture.format} textures can be extracted but not imported.")
    if image.width * first.height != image.height * first.width:
        raise AssetError(f"Keep the {first.width}:{first.height} shape of the original.")
    if image.width % 4 or image.height % 4 or max(image.size) > MAX_TEXTURE:
        raise AssetError(f"The width and height must be multiples of 4 and at most {MAX_TEXTURE}.")
    levels = []
    while True:
        # The player reads uncompressed pixels in the order of the archives.
        body = (bc_encode(image, texture.format) if texture.format != "RGBA8"
                else swap_red_blue(image.tobytes()))
        levels.append((*image.size, body))
        if max(image.size) == 1:
            return levels
        size = (max(1, image.width // 2), max(1, image.height // 2))
        image = Image.merge("RGBA", [c.resize(size, Image.Resampling.BOX) for c in image.split()])


def build_texture(path: Path, texture: Texture) -> bytes:
    """A DDS for direct replacement. Its smallest level is one block."""
    levels = texture_levels(path, texture)
    count = 1 if len(texture.mips) == 1 else 1 + sum(max(width, height) > 4 for width, height, _ in levels)
    return dds(texture.format, *levels[0][:2], [body for _, _, body in levels[:count]])


def write_archive(original: Path, target: Path, edits: list[tuple[int, bytes]]) -> None:
    """Copies one archive and applies the edits to the copy."""
    edits.sort()
    for (offset, data), (following, _) in zip(edits, edits[1:]):
        if offset + len(data) > following:
            raise AssetError(f"Two imports change the same bytes of {original.name}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(original, target)
    with target.open("r+b") as stream:
        for offset, data in edits:
            stream.seek(offset)
            stream.write(data)


def differences(old: bytes, new: bytes, base: int) -> list[tuple[int, bytes]]:
    """Changed ranges, joined when they are closer than 32 bytes."""
    if len(old) != len(new):
        raise AssetError("The size of the record changed.")
    changed = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8))
    if not len(changed):
        return []
    groups = np.split(changed, np.flatnonzero(np.diff(changed) > 32) + 1)
    return [(base + int(g[0]), new[int(g[0]):int(g[-1]) + 1]) for g in groups]


def import_texture(archive_folder: Path, key: int, path: Path, output: Path) -> None:
    """Writes one replacement for each level that can be the largest one in memory."""
    source = open_archives(archive_folder)
    data = source.read("Textures", source.groups["Textures"][key])
    texture, stream = open_texture(source, data)
    levels = texture_levels(path, texture)
    output.mkdir(parents=True, exist_ok=True)
    # The game loads small levels of a streamed texture first. Each gets a replacement that is smaller to match.
    for i, mip in enumerate(texture.mips if stream else texture.mips[:1]):
        if i and (mip.x or mip.y or min(mip.width, mip.height) < 16):
            break
        rest = levels[i:] if levels[i][0] % 4 == 0 and levels[i][1] % 4 == 0 else levels[:1]
        body = dds(texture.format, *rest[0][:2], [level for _, _, level in rest], extended=True)
        if len(body) > MAX_TEXTURE_FILE:
            raise AssetError(f"The replacement needs {len(body) >> 20} MB. The player accepts {MAX_TEXTURE_FILE >> 20} MB.")
        (output / f"{pack_key(texture, mip, read_level(texture, i, data, stream)):016x}.dds").write_bytes(body)


def import_assets(game: Path, folder: Path, mod: Path, ffmpeg: str, video_height: int) -> int:
    """Publish a complete new mod folder. Never clean up files owned by another mod."""
    gamma_mod.mod_id(mod.name)
    if mod.exists() or mod.is_symlink():
        raise AssetError(f"{mod} already exists. Choose a new folder. Existing files were left alone.")
    if mod.resolve().is_relative_to(folder.resolve()) or mod.resolve().is_relative_to(game.resolve()):
        raise AssetError("Choose a destination outside the original game data and work folders.")
    manifest = json.loads((folder / STATE).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise AssetError("Expected an object in the asset manifest.")
    for name, entry in manifest.items():
        relative = Path(name)
        if (not name or relative.anchor or "\\" in name or ":" in name or ".." in relative.parts
                or not (folder / relative).resolve().is_relative_to(folder.resolve()) or not isinstance(entry, dict)):
            raise AssetError(f"Invalid asset path in the manifest: {name}")
        for field in ("folder", "group", "file"):
            if field in entry:
                value = entry[field]
                if (not isinstance(value, str) or value in ("", ".", "..")
                        or any(c in value for c in "/\\:")):
                    raise AssetError(f"Invalid {field} in the manifest: {name}")
    mod.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".gamma-", dir=mod.parent) as temp:
        stage = Path(temp) / "output"
        count, failed = stage_import(game, folder, stage, ffmpeg, video_height, manifest)
        if failed:
            report_failures(failed)
            print("No changes were published.")
            return 1
        if not count:
            print("No changed files. No output was created.")
            return 0
        if mod.exists() or mod.is_symlink():
            raise AssetError("The destination appeared during import. Pick a fresh folder.")
        (stage / "mod.json").write_text(json.dumps({"schema": 1, "id": mod.name, "name": mod.name, "version": "1.0.0"},
                                                   indent=2) + "\n", encoding="utf-8")
        gamma_mod.check(stage)
        stage.rename(mod)
    print(f"Imported {count} changed files into {mod}. The game files were not modified.")
    return 0


def stage_import(game: Path, folder: Path, mod: Path, ffmpeg: str, video_height: int, manifest: dict):

    archives = {a.folder.name: a for a in all_archives(game)}
    root = data_folder(game)
    edits: dict[tuple[str, str], list[tuple[int, bytes]]] = {}
    banks: dict[tuple[str, str, int], list[tuple[int, Path]]] = {}
    failed, count = [], 0
    target_root = mod / "game" / "data" / "xenon"
    target_root.mkdir(parents=True)

    def inside(parent: str) -> Path:
        """Language archives and movies sit in subfolders of the data folder."""
        return target_root if parent == root.name else target_root / parent

    changed = [(name, entry) for name, entry in manifest.items() if entry["type"] != "movie" and (folder / name).is_file()
               and hashlib.sha256((folder / name).read_bytes()).hexdigest() != entry["sha256"]]
    jobs = {}
    pool = ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2))
    for name, entry in changed:
        path = folder / name
        try:
            kind = entry["type"]
            if kind == "texture":
                jobs[name] = pool.submit(import_texture, archives[entry["folder"]].folder, entry["key"], path, mod / "game" / "GammaHD")
                continue
            elif kind == "model":
                source = archives[entry["folder"]]
                record = source.groups["Models"][entry["key"]]
                data = source.read("Models", record)
                edits.setdefault((entry["folder"], "MODELS.ARC"), []).extend(
                    differences(data, obj_to_model(path.read_text(encoding="utf-8"), data), record.offset))
            elif kind in ("sound", "payload"):
                banks.setdefault((entry["folder"], entry["group"], entry["key"]), []).append((entry["sample"], path))
            elif kind == "record":
                source = archives[entry["folder"]]
                record = source.groups[entry["group"]][entry["key"]]
                edits.setdefault((entry["folder"], source.path(entry["group"]).name), []).extend(
                    differences(source.read(entry["group"], record), path.read_bytes(), record.offset))
            else:
                raise AssetError("This file type can be extracted but not imported.")
            count += 1
        except (AssetError, KeyError, ValueError, OSError) as error:
            failed.append(f"{name}: {error}")
    for name, job in jobs.items():
        try:
            job.result()
            count += 1
        except (AssetError, KeyError, ValueError, IndexError, OSError) as error:
            failed.append(f"{name}: {error}")
    pool.shutdown()
    for (language, group, key), sounds in banks.items():
        source = archives[language]
        record = source.groups[group][key]
        data = source.read(group, record)
        samples = parse_bank(data)[1]
        for index, path in sounds:
            sample = samples[index]
            try:
                if path.suffix == ".wav":
                    pcm = fit_pcm(*read_wav(path), sample)
                    body = ima_encode(pcm)
                else:
                    body = path.read_bytes()
                if len(body) > sample.size:
                    raise AssetError(f"The sound must not be larger than the original {sample.size} bytes.")
                body += bytes(sample.size - len(body))
                old = data[sample.offset:sample.offset + sample.size]
                edits.setdefault((language, source.path(group).name), []).extend(
                    differences(old, body, record.offset + sample.offset))
            except AssetError as error:
                failed.append(f"{path.name}: {error}")
                count -= 1
    replacements = list((mod / "game" / "GammaHD").glob("*.dds"))
    if len(replacements) > MAX_TEXTURES or sum(p.stat().st_size for p in replacements) > MAX_TEXTURE_TOTAL:
        failed.append(f"textures: one mod can hold {MAX_TEXTURES} files and {MAX_TEXTURE_TOTAL >> 20} MB. Split the import.")
    for (parent, file), changes in edits.items():
        if changes and not failed:
            write_archive(archives[parent].folder / file, inside(parent) / file, changes)
    for name, entry in manifest.items():
        if entry["type"] != "movie":
            continue
        try:
            if video := edited_movie(folder, name, entry["sha256"]):
                target = inside(entry["folder"]) / entry["file"]
                target.parent.mkdir(parents=True, exist_ok=True)
                import_movie(root / entry["folder"] / entry["file"], video, target, ffmpeg, video_height)
                count += 1
        except (AssetError, OSError) as error:
            failed.append(f"{name}: {error}")
    return count, failed


# List and verify


def list_assets(game: Path, kinds: list[str], pattern: str | None) -> int:
    for archives, prefix in named_archives(game):
        if "textures" in kinds:
            for name, _, data, streamed in texture_records(archives):
                if wanted(name, pattern):
                    code, width, height, _ = descriptor(archives.read("TexStreams", streamed) if streamed else data)
                    print(f"{prefix}textures/{name}  {width}x{height}  {FORMATS[code][0]}")
        if "models" in kinds:
            for record in archives.groups.get("Models", {}).values():
                name = cstring(archives.read("Models", record), 6)[0]
                if wanted(name, pattern):
                    print(f"{prefix}models/{name}  {record.size} bytes")
        if "audio" in kinds:
            for _, _, data in bank_records(archives):
                name, samples = parse_bank(data)
                if wanted(name, pattern):
                    print(f"{prefix}audio/{name}  {len(samples)} sounds  {samples[0].codec}")
    if "movies" in kinds:
        for path in sorted(data_folder(game).glob("*movies/*.USM")):
            if wanted(path.stem, pattern):
                print(f"{path.parent.name}/{path.name}  {path.stat().st_size} bytes")
    return 0


def verify(game: Path, limit: int) -> int:
    """Checks that unchanged assets convert back to the same bytes."""
    archives = all_archives(game)[0]
    problems, counts, codecs = [], {"textures": 0, "models": 0, "banks": 0}, {}

    def sample(items: list) -> list:
        return items[::max(1, len(items) // limit)] if limit else items

    for record in sample(list(archives.groups["Textures"].values())):
        data = archives.read("Textures", record)
        try:
            texture, stream = open_texture(archives, data)
            for i, mip in enumerate(texture.mips):
                offsets = tile_offsets(mip, texture.block, texture.block_bytes)
                size = mip.pitch * mip.rows * texture.block_bytes
                if len(np.unique(offsets)) != offsets.size or offsets.max() + texture.block_bytes > size:
                    raise AssetError(f"Level {i} overlaps or leaves its storage.")
                read_level(texture, i, data, stream)
            counts["textures"] += 1
        except (AssetError, ValueError, IndexError, struct.error) as error:
            problems.append(f"texture {record.key:08X}: {error}")
    for record in sample(list(archives.groups["Models"].values())):
        data = archives.read("Models", record)
        try:
            name, meshes = parse_meshes(data)
            if meshes and obj_to_model(mesh_to_obj(name, meshes, data), data) != data:
                raise AssetError(f"{name} changed after a round trip.")
            counts["models"] += bool(meshes)
        except (AssetError, ValueError, IndexError, struct.error) as error:
            problems.append(f"model {record.key:08X}: {error}")
    for _, record, data in sample(list(bank_records(archives))):
        try:
            for item in parse_bank(data)[1]:
                codecs[item.codec] = codecs.get(item.codec, 0) + 1
            counts["banks"] += 1
        except (AssetError, ValueError, struct.error) as error:
            problems.append(f"bank {record.key:08X}: {error}")
    print(f"Checked {counts['textures']} textures, {counts['models']} models with geometry and {counts['banks']} sound banks "
          f"({', '.join(f'{n} {c}' for c, n in sorted(codecs.items()))}).")
    report_failures(problems)
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, *paths: str, kinds: bool = False, match: bool = False) -> argparse.ArgumentParser:
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
        if kinds:
            command.add_argument("--type", action="append", choices=TYPES, help="Asset type. Repeat it for several types.")
        if match:
            command.add_argument("--match", help="Only names that match this pattern, such as hulk*.")
        return command

    add("list", "game", kinds=True, match=True)
    extractor = add("extract", "game", "folder", kinds=True, match=True)
    importer = add("import", "game", "folder", "mod")
    importer.add_argument("--video-height", type=int, choices=MOVIE_HEIGHTS, default=MOVIE_HEIGHTS[0],
                          help="Larger movies are scaled down to this height. The default is 720.")
    for command in (extractor, importer):
        command.add_argument("--ffmpeg", default="ffmpeg", help="Path of ffmpeg, for movies. The default is ffmpeg on PATH.")
    add("verify", "game").add_argument("--limit", type=int, default=0, help="Check about this many of each type.")
    options = parser.parse_args()
    try:
        if options.command == "list":
            return list_assets(options.game, options.type or ["textures", "models", "audio", "movies"], options.match)
        if options.command == "extract":
            return extract(options.game, options.folder, options.type or ["textures", "models", "audio"], options.match,
                           options.ffmpeg)
        if options.command == "import":
            return import_assets(options.game, options.folder, options.mod, options.ffmpeg, options.video_height)
        return verify(options.game, options.limit)
    except (AssetError, OSError, ValueError, KeyError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
