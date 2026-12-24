#!/usr/bin/env python3
"""Generate a simple legacy launcher PNG (192x192) without external libraries."""
import math
import os
import struct
import zlib

SIZE = 192
SS = 3  # supersample


def hexrgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend(dst, src, a):
    return tuple(int(d + (s - d) * a) for d, s in zip(dst, src))


BG = hexrgb("#101613")
GOLD = hexrgb("#D8B26A")
GOLD_DIM = hexrgb("#8a744a")
RED = hexrgb("#E0553A")
CREAM = hexrgb("#F4EDE0")


def sample(x, y):
    # x, y in [-1, 1], y down
    r = math.hypot(x, y)
    col = BG
    # rounded-square background already square; subtle radial light
    col = blend(col, (40, 62, 50), max(0.0, 0.45 - 0.45 * r))
    if 0.78 <= r <= 0.84:
        col = blend(col, GOLD, 0.92)
    elif 0.55 <= r <= 0.575:
        col = blend(col, GOLD_DIM, 0.55)
    # needles as two triangles
    def in_tri(px, py, a, b, c):
        def sign(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        d1 = sign((px, py), a, b)
        d2 = sign((px, py), b, c)
        d3 = sign((px, py), c, a)
        neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
        pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
        return not (neg and pos)
    if in_tri(x, y, (0, -0.60), (0.095, 0), (-0.095, 0)):
        col = RED
    elif in_tri(x, y, (0, 0.60), (0.095, 0), (-0.095, 0)):
        col = blend(col, GOLD, 0.55)
    if r <= 0.045:
        col = CREAM
    elif r <= 0.062:
        col = GOLD
    return col


def render():
    rows = []
    for py in range(SIZE):
        row = bytearray([0])
        for px in range(SIZE):
            acc = [0.0, 0.0, 0.0]
            for sy in range(SS):
                for sx in range(SS):
                    fx = (px + (sx + 0.5) / SS) / SIZE * 2 - 1
                    fy = (py + (sy + 0.5) / SS) / SIZE * 2 - 1
                    c = sample(fx, fy)
                    acc[0] += c[0]
                    acc[1] += c[1]
                    acc[2] += c[2]
            n = SS * SS
            row += bytes((int(acc[0] / n), int(acc[1] / n), int(acc[2] / n), 255))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    return png


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "res", "mipmap-xxxhdpi", "ic_launcher.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(render())
    print("wrote", os.path.normpath(out))
