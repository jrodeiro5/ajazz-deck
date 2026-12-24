"""AKP153E rev. 2 Linux probe. No hardware writes without --device."""

import argparse
import io
import time
from pathlib import Path

from PIL import Image, ImageDraw

KEY_MAP = (13, 10, 7, 4, 1, 14, 11, 8, 5, 2, 15, 12, 9, 6, 3)
SIZE = 1024
PREFIX = b"CRT\0\0"


def encode_image(path: Path | None) -> bytes:
    """Encode an upright image or an asymmetric orientation test."""
    if path:
        with Image.open(path) as source:
            image = source.convert("RGB").resize((95, 95), Image.Resampling.LANCZOS)
    else:
        image = Image.new("RGB", (95, 95), "black")
        draw = ImageDraw.Draw(image)
        draw.polygon([(47, 4), (84, 40), (10, 40)], fill="white")
        draw.rectangle((38, 40, 56, 70), fill="white")
        draw.text((6, 73), "UP", fill="orange", font_size=19)
    buf = io.BytesIO()
    image.transpose(Image.Transpose.ROTATE_90).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def report(payload: bytes) -> bytes:
    """hidapi takes a separate leading report ID in the write buffer."""
    if len(payload) > SIZE:
        raise ValueError("Oversized HID payload")
    return b"\0" + payload.ljust(SIZE, b"\0")


def image_reports(jpeg: bytes, key: int):
    """Yield the complete, uninterrupted transfer for one logical key."""
    if not 1 <= key <= len(KEY_MAP):
        raise ValueError("Expected logical key 1–15")
    yield report(
        PREFIX + b"BAT" + len(jpeg).to_bytes(4, "big") + bytes([KEY_MAP[key - 1]])
    )
    for offset in range(0, len(jpeg), SIZE):
        yield report(jpeg[offset : offset + SIZE])
    yield report(PREFIX + b"STP")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=int, choices=range(1, 16), default=5)
    parser.add_argument("--image", type=Path)
    parser.add_argument(
        "--device", action="store_true", help="Clear the deck and send one tile"
    )
    args = parser.parse_args()
    jpeg = encode_image(args.image)
    packets = list(image_reports(jpeg, args.key))
    print(
        f"Key {args.key} → hardware {KEY_MAP[args.key - 1]}: {len(jpeg)} JPEG bytes, {len(packets)} reports"
    )
    if not args.device:
        print("Dry run. No device opened.")
        return

    import hid

    paths = {
        d["path"] for d in hid.enumerate(0x0300, 0x3010) if d["usage_page"] == 0xFFA0
    }
    if len(paths) != 1:
        parser.error(
            f"Expected one 0300:3010 interface on usage page FFA0, found {len(paths)}"
        )
    with hid.Device(path=paths.pop()) as device:

        def send(packet):
            if device.write(packet) != len(packet):
                raise OSError("Short HID write")

        send(report(PREFIX + b"DIS"))
        time.sleep(0.2)
        send(report(PREFIX + b"CLE\0\0\0\xff"))
        send(report(PREFIX + b"STP"))
        for packet in packets:
            send(packet)
        print("Check the physical display for 10 seconds. An ACK alone is not proof.")
        for _ in range(10):
            send(report(PREFIX + b"LIG\0\0\x50"))
            time.sleep(1)


if __name__ == "__main__":
    main()
