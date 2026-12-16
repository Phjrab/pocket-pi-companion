"""Expand whisper.cpp Q5_0 weights exactly to Q8_0 for ARM dot-product kernels."""
import argparse
import math
from pathlib import Path
import struct


def expand_blocks(data):
    import numpy as np
    # Each block has one fp16 scale, 32 high bits and 16 paired nibbles.
    src = np.frombuffer(data, dtype=np.uint8).reshape(-1, 22)
    dst = np.empty((len(src), 34), dtype=np.uint8)
    dst[:, :2] = src[:, :2]
    dst[:, 2:18] = src[:, 6:] & 15
    dst[:, 18:] = src[:, 6:] >> 4
    dst[:, 2:] |= np.unpackbits(src[:, 2:6], axis=1, bitorder="little") << 4
    dst[:, 2:] -= 16  # signed Q8_0, same scale and same integer values
    return dst.tobytes()


def convert(source, target):
    def read(n):
        if n < 0 or n > 1024 ** 3:
            raise ValueError("Invalid field size")
        data = source.read(n)
        if len(data) != n:
            raise ValueError("Truncated Whisper model")
        return data

    def copy_int():
        data = read(4)
        target.write(data)
        return int.from_bytes(data, "little")

    header = struct.unpack("<12I", read(48))
    if header[0] != 0x67676D6C or header[-1] != 2008:
        raise ValueError("Expected whisper.cpp GGML Q5_0 v2")
    target.write(struct.pack("<12I", *header[:-1], 2007))
    target.write(read(copy_int() * copy_int() * 4))  # mel filters
    for _ in range(copy_int()):
        target.write(read(copy_int()))  # vocabulary
    count = 0
    while prefix := source.read(12):
        ndim, name_len, kind = struct.unpack("<3I", prefix)
        if ndim not in (1, 2, 3) or kind not in (0, 1, 6):
            raise ValueError("Unsupported tensor")
        target.write(struct.pack("<3I", ndim, name_len, 8 if kind == 6 else kind))
        elements = math.prod(copy_int() for _ in range(ndim))
        target.write(read(name_len))
        if kind != 6:
            target.write(read(elements * (4 if kind == 0 else 2)))
            continue
        if elements % 32:
            raise ValueError("Incomplete Q5_0 block")
        blocks = elements // 32
        while blocks:
            batch = min(blocks, 65536)
            target.write(expand_blocks(read(batch * 22)))
            blocks -= batch
        count += 1
    if not count:
        raise ValueError("No Q5_0 tensors")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    with args.source.open("rb") as src, args.target.open("xb") as dst:
        try:
            print("Expanded tensors", convert(src, dst))
        except BaseException:
            args.target.unlink()
            raise
