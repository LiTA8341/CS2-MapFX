"""Read VPK archives and build a new inline map using only known content."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

HEADER = struct.Struct("<7I")
RECORD = struct.Struct("<IHHIIH")
INLINE = 0x7FFF
SIGNATURE = 0x55AA1234
PACK_BYTES = 329793498
PACK_SHA256 = "b96d24a8af7c59f1ecc59d5190fceb43629e1362c537618263086aa54403232d"
# Inner VPK identities, independent of how Steam splits the Workshop volumes.
FROST_PACK = (338969374, "cca8d90420f94e8b5c2544c143cbafc5e39ad822d4605fe373baf178127d9d46")
WEATHER_PACK = (835430257, "61e51b609778d56a7f8490a175567a07277be8633b24b96b0c7f7819f3c41259")
PACK_NAME = "map_visual_effects.vpk"
NESTED = ("materials/" + PACK_NAME, PACK_NAME)
BLOCK = 2**20


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def exact(stream: BinaryIO, count):
    data = stream.read(count)
    require(len(data) == count, "VPK 文件不完整，请检查下载。")
    return data


def check_key(key):
    require(re.fullmatch(r"[A-Za-z0-9_./ -]+", key), "无效的资源路径。")
    for part in key.split("/"):
        reserved = (
            os.path.isreserved(part) if hasattr(os.path, "isreserved") else Path(part).is_reserved()
        )
        require(part and not part.endswith((" ", ".")) and not reserved, "无效的资源路径。")
    return key


@dataclass(frozen=True)
class Entry:
    pos: int
    crc: int
    preload: bytes
    archive: int
    offset: int
    length: int

    @property
    def size(self):
        return self.length + len(self.preload)


class VPK:
    """The directory is kept in memory. Data blocks and numbered volumes are read on demand."""

    def __init__(self, path: Path | bytes, wanted=None):
        self.source = path
        with self.open() as stream:
            signature, version, tree_size = struct.unpack("<III", exact(stream, 12))
            require(
                signature == SIGNATURE and version in (1, 2) and 0 < tree_size <= 32 * BLOCK,
                "无法识别的 VPK 目录。",
            )
            if version == 2:
                self.data_size, *_ = struct.unpack("<IIII", exact(stream, 16))
            else:
                self.data_size = None
            self.tree = exact(stream, tree_size)
            self.start = stream.tell()
        self.entries = {}
        self.parse(wanted)

    def open(self, volume=INLINE):
        if volume == INLINE:
            if isinstance(self.source, bytes):
                return io.BytesIO(self.source)
            return self.source.open("rb")
        require(
            isinstance(self.source, Path) and self.source.name.lower().endswith("_dir.vpk"),
            "请从分卷的 _dir.vpk 文件打开。",
        )
        part = self.source.with_name(f"{self.source.name[:-8]}_{volume:03}.vpk")
        return part.open("rb")

    def parse(self, wanted):
        tree = self.tree
        cursor = 0

        def token():
            nonlocal cursor
            end = tree.find(b"\0", cursor, cursor + 4097)
            require(end >= 0, "VPK 目录字符串损坏。")
            value = tree[cursor:end].decode("utf-8")
            cursor = end + 1
            return value

        while ext := token():
            while folder := token():
                while stem := token():
                    pos = cursor
                    crc, n, volume, offset, length, end = RECORD.unpack_from(tree, cursor)
                    cursor += RECORD.size
                    require(end == 65535 and cursor + n <= len(tree), "VPK 目录条目损坏。")
                    key = (
                        (folder + "/" if folder != " " else "")
                        + stem
                        + ("." + ext if ext != " " else "")
                    )
                    if wanted is None or key in wanted:
                        require(key not in self.entries, "VPK 包含重复条目。")
                        self.entries[key] = Entry(
                            pos, crc, tree[cursor : cursor + n], volume, offset, length
                        )
                    cursor += n
                    if wanted and len(self.entries) == len(wanted):
                        return

    def blocks(self, key):
        e = self.entries[key]
        start = e.offset
        if e.archive == INLINE:
            if self.data_size is not None:
                require(e.offset + e.length <= self.data_size, "VPK 数据越界。")
            start += self.start
        crc = zlib.crc32(e.preload)
        yield e.preload
        if e.length:
            with self.open(e.archive) as f:
                f.seek(start)
                left = e.length
                while left:
                    data = exact(f, min(BLOCK, left))
                    crc = zlib.crc32(data, crc)
                    yield data
                    left -= len(data)
        require(crc == e.crc, f"VPK 资源校验失败 {key}")

    def read(self, key):
        require(self.entries[key].size <= 256 * BLOCK, "资源尺寸超限。")
        return b"".join(self.blocks(key))


def supported_packs():
    return ((PACK_BYTES, PACK_SHA256), FROST_PACK, WEATHER_PACK)


def pack_sizes():
    return tuple(size for size, _ in supported_packs())


def inner_key(outer):
    for key in NESTED:
        if key in outer.entries and outer.entries[key].size in pack_sizes():
            return key
    raise ValueError("资源包版本不匹配，请更新工坊资源包。")


def pack_size(path):
    """Lightweight format hint only. Pack always checks the full payload hash."""
    size = path.stat().st_size
    if size in pack_sizes():
        return size
    outer = VPK(path, set(NESTED))
    return outer.entries[inner_key(outer)].size


class Pack:
    """Only a pinned, verified resource pack can supply build inputs."""

    def __init__(self, path, temp):
        size = path.stat().st_size
        if size not in pack_sizes():
            outer = VPK(path, set(NESTED))
            name = inner_key(outer)
            path = temp / PACK_NAME
            with path.open("xb") as f:
                for data in outer.blocks(name):
                    f.write(data)
        identity = (path.stat().st_size, file_hash(path))
        require(identity in supported_packs(), "资源包版本不匹配或下载损坏。")
        self.weather_layers = identity == WEATHER_PACK
        self.archive = VPK(path)
        self.files = json.loads(self.archive.read("mapfx/index.json"))["files"]

    def read(self, name):
        meta = self.files[name]
        body = self.archive.read("mapfx/" + name)
        require(len(body) == meta["bytes"] and sha(body) == meta["sha256"], "资源损坏 " + name)
        return body

    def json(self, name):
        return json.loads(self.read(name))


def build_map(original, output, replacements, info):
    """Preserve the original data section. Point changed directory entries at appended data."""
    tree = bytearray(original.tree)
    size = original.data_size
    require(
        size is not None and len(original.entries) == info["expected_output_entry_count"],
        "地图目录版本不兼容。",
    )
    extra = []
    for name, body in sorted(replacements.items()):
        entry = original.entries[name]
        require(not entry.preload and entry.archive == INLINE, "不支持的地图条目。")
        RECORD.pack_into(tree, entry.pos, zlib.crc32(body), 0, INLINE, size, len(body), 65535)
        size += len(body)
        extra.append(body)
    header = HEADER.pack(SIGNATURE, 2, len(tree), size, 0, 48, 0)
    require(len(header) + len(tree) + size + 48 == info["expected_output_size"], "地图尺寸不匹配。")
    checksum = hashlib.md5(usedforsecurity=False)
    output.parent.mkdir(exist_ok=True)
    with output.open("xb") as out, original.open() as src:

        def put(data):
            out.write(data)
            checksum.update(data)

        put(header)
        put(tree)
        src.seek(original.start)
        left = original.data_size
        while left:
            data = exact(src, min(left, BLOCK))
            put(data)
            left -= len(data)
        for body in extra:
            put(body)
        for data in (tree, b""):
            put(hashlib.md5(data, usedforsecurity=False).digest())
        out.write(checksum.digest())
    require(file_hash(output) == info["expected_output_sha256"], "重建地图未通过 SHA-256 校验。")
