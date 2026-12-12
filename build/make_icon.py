"""Generate a crisp 1024x1024 CubeSat app icon PNG (zero external deps)."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


def _write_png(path: Path, width: int, height: int, rgba: bytearray) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def main() -> None:
    w = h = 512
    buf = bytearray(w * h * 4)

    def set_px(x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        if 0 <= x < w and 0 <= y < h:
            idx = (y * w + x) * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = a

    # Rounded square space background gradient
    rad = 96
    for y in range(h):
        for x in range(w):
            dx = max(0, rad - x, x - (w - 1 - rad))
            dy = max(0, rad - y, y - (h - 1 - rad))
            dist = math.hypot(dx, dy)
            if dist <= rad:
                t = (x + y) / (w + h)
                r = int(12 + 10 * t)
                g = int(19 + 26 * t)
                b = int(32 + 42 * t)
                alpha = 255 if dist <= rad - 1.5 else int(255 * max(0.0, rad - dist) / 1.5)
                set_px(x, y, r, g, b, alpha)

    # Orbital ring
    cx, cy = w // 2, h // 2
    for y in range(h):
        for x in range(w):
            nx = (x - cx) * 0.78 + (y - cy) * 0.62
            ny = -(x - cx) * 0.62 + (y - cy) * 0.78
            d = abs(math.hypot(nx / 1.45, ny / 0.55) - 135)
            if d < 5.5:
                set_px(x, y, 0, 173, 181, 255)

    # Solar wings (left & right)
    for y in range(214, 298):
        for x in range(88, 178):
            col = (34, 139, 190) if (x % 18 > 2 and y % 21 > 2) else (16, 48, 74)
            set_px(x, y, *col)
        for x in range(334, 424):
            col = (34, 139, 190) if (x % 18 > 2 and y % 21 > 2) else (16, 48, 74)
            set_px(x, y, *col)

    # CubeSat chassis
    for y in range(184, 328):
        for x in range(184, 328):
            border = x < 194 or x > 318 or y < 194 or y > 318
            if border:
                set_px(x, y, 0, 188, 196)
            else:
                set_px(x, y, 28, 39, 54)

    # Inner status LED dot + antenna
    for y in range(236, 276):
        for x in range(236, 276):
            if math.hypot(x - cx, y - cy) <= 18:
                set_px(x, y, 110, 231, 183)
    for y in range(130, 184):
        for x in range(253, 259):
            set_px(x, y, 200, 220, 240)

    out = Path(__file__).resolve().parent / "icon.png"
    _write_png(out, w, h, buf)
    print(f"Generated {out}")


if __name__ == "__main__":
    main()
