"""Read the pack's SPHY v1 patch format for a pinned local map."""

import io
import struct

import zstandard as zstd

from .archive import exact, require

MAX_FRAME = 160 << 20
STRIDE = 1 << 17


def sections(model):
    offset, count = struct.unpack_from("<II", model, 8)
    start = 8 + offset
    records = struct.iter_unpack("<4sII", model[start : start + count * 12])
    [(pos, length)] = [
        (start + 12 * i + 4 + rel, n) for i, (tag, rel, n) in enumerate(records) if tag == b"PHYS"
    ]
    stop = pos + length - 4
    require(
        stop <= len(model) - 4
        and model[pos : pos + 4] == b"\x053VK"
        and model[stop : stop + 4] == b"\0\xdd\xee\xff",
        "地图物理数据格式不兼容。",
    )
    first, a, second, b = struct.unpack_from("<IIII", model, pos + 72)
    (third,) = struct.unpack_from("<I", model, pos + 60)
    cursor = pos + 120
    yield model[:cursor]
    decoder = zstd.ZstdDecompressor()
    for raw, length in zip((first, second, third), (a, b, stop - cursor - a - b)):
        require(0 < raw <= MAX_FRAME and 0 < length <= stop - cursor, "雪地物理块尺寸错误。")
        data = decoder.decompress(
            model[cursor : cursor + length], max_output_size=raw, allow_extra_data=False
        )
        require(len(data) == raw, "雪地物理块数据不完整。")
        yield data
        cursor += length
    yield model[stop:]


def apply_delta(model, delta, size):
    reader = io.BytesIO(delta)
    kind = exact(reader, 5)
    require(kind in (b"SPHY\1", b"WPHY\1"), "不支持的地表物理补丁格式。")
    encoder = zstd.ZstdCompressor(level=3 if kind == b"WPHY\1" else 5)
    result = bytearray()
    for index, source in enumerate(sections(model)):
        (length,) = struct.unpack("<I", exact(reader, 4))
        require(length <= MAX_FRAME, "积雪补丁超限。")
        buf = bytearray()
        while len(buf) < length:
            offset, count = struct.unpack("<II", exact(reader, 8))
            require(offset <= len(source) and 0 < count <= STRIDE + 1024, "积雪补丁索引错误。")
            chunk = exact(reader, count)
            expected = min(STRIDE, length - len(buf))
            require(zstd.frame_content_size(chunk) == expected, "积雪补丁帧尺寸错误。")
            dictionary = zstd.ZstdCompressionDict(
                source[offset : offset + STRIDE * 4], zstd.DICT_TYPE_RAWCONTENT
            )
            decoded = zstd.ZstdDecompressor(dict_data=dictionary).decompress(
                chunk, allow_extra_data=False
            )
            require(len(decoded) == expected, "积雪补丁解码失败。")
            buf.extend(decoded)
        result.extend(buf if index in (0, 4) else encoder.compress(buf))
    require(len(result) == size and not reader.read(1), "雪地物理数据校验失败。")
    return result
