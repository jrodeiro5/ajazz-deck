"""Offline checks for image framing, mapping and orientation."""

import io

from PIL import Image
from probe import encode_image, image_reports

for key in range(1, 16):
    data = bytes(range(256)) * 257 + b"x"
    header, *chunks, stop = image_reports(data, key)
    hardware = 13 - 3 * ((key - 1) % 5) + (key - 1) // 5
    assert header[:14] == b"\0CRT\0\0BAT\0\1\1\1" + bytes([hardware])
    assert all(len(p) == 1025 and p[0] == 0 for p in (header, *chunks, stop))
    assert b"".join(p[1:] for p in chunks) == data + bytes(-len(data) % 1024)
    assert stop == b"\0CRT\0\0STP" + bytes(1016)

# A full final report needs neither padding nor an extra chunk.
assert len(list(image_reports(bytes(1024), 1))) == 3

with Image.open(io.BytesIO(encode_image(None))) as tile:
    assert tile.size == (95, 95)
    assert tile.getpixel((10, 47))[0] > 200  # Arrow points left on the wire.
    assert tile.getpixel((85, 47))[0] < 30
