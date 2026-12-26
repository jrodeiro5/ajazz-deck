"""Direct HID access. The macOS and Windows daemons use it instead of the SDK."""

import io
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

USAGE_PAGE = 0xFFA0
# Logical keys run left to right, top to bottom.
KEY_MAP = (13, 10, 7, 4, 1, 14, 11, 8, 5, 2, 15, 12, 9, 6, 3)
SIZE = 1024
PREFIX = b"CRT\0\0"


@dataclass(frozen=True)
class Model:
    """What differs between decks that speak the CRT protocol."""

    name: str
    columns: int = 5
    rows: int = 3
    keys: tuple[int, ...] = KEY_MAP  # Hardware ID of each logical key.
    screens: int = 15  # Keys after this one have no display.
    size: int = SIZE  # Output report payload.
    tile: int = 95
    turn: Image.Transpose | None = Image.Transpose.ROTATE_90
    releases: bool = True  # False: the deck reports presses only.


def _old(name):
    return Model(name, size=512, tile=85, releases=False)


def _akp03(name, **changes):
    keys = (1, 2, 3, 4, 5, 6, 0x25, 0x30, 0x31)  # The knobs are ignored.
    return Model(name, 3, 3, keys, screens=6, **changes)


def _akp03_old(name):
    return _akp03(name, tile=60, turn=None, releases=False)


def _akp03_new(name):
    return _akp03(name, tile=64, turn=Image.Transpose.ROTATE_270)


AKP153E_REV2 = Model("AJAZZ AKP153E rev. 2")
# Only AKP153E rev. 2 was tested on hardware. The other entries follow
# 4ndv/opendeck-akp153 and 4ndv/opendeck-akp03, which support those decks.
MODELS = {
    (0x0300, 0x3010): AKP153E_REV2,
    (0x0300, 0x3011): Model("AJAZZ AKP153R rev. 2"),
    (0x6603, 0x1014): Model("Mirabox HSV293SV3"),
    (0x6603, 0x1005): Model("Mirabox HSV293SV3"),
    (0x0B00, 0x1005): Model("Mars Gaming MSD-ONE"),
    (0x1500, 0x3003): Model("Soomfon Stream Controller"),
    (0x1500, 0x3004): Model("Exibel XF-A3503A"),
    (0x1500, 0x3005): Model("Streonor S15"),
    (0x0100, 0x1008): Model("Anko Shortcut Dock"),
    (0x1200, 0x2014): Model("Mad Dog GK150K v3"),
    (0x5548, 0x6674): _old("AJAZZ AKP153"),
    (0x0300, 0x1010): _old("AJAZZ AKP153E"),
    (0x0300, 0x1020): _old("AJAZZ AKP153R"),
    (0x5548, 0x6670): _old("Mirabox HSV293S"),
    (0x0B00, 0x1000): _old("Mars Gaming MSD-ONE"),
    (0x0C00, 0x1000): _old("Mad Dog GK150K"),
    (0x0A00, 0x1001): _old("Risemode Vision 01"),
    (0x0500, 0x1001): _old("TMICE Stream Controller"),
    (0x0600, 0x1000): _old("Womier D15"),
    (0x0400, 0x1000): _old("Monstargear TS115"),
    (0x0300, 0x1001): _akp03_old("AJAZZ AKP03"),
    (0x0300, 0x1002): _akp03_old("AJAZZ AKP03E"),
    (0x0300, 0x1003): _akp03_old("AJAZZ AKP03R"),
    (0x0300, 0x3002): _akp03_new("AJAZZ AKP03E rev. 2"),
    (0x0300, 0x3003): _akp03_new("AJAZZ AKP03R rev. 2"),
    (0x6602, 0x1000): _akp03_old("Mirabox N3"),
    (0x6602, 0x1002): _akp03_old("Mirabox N3"),
    (0x6603, 0x1002): _akp03_new("Mirabox N3"),
    (0x6603, 0x1003): _akp03_new("Mirabox N3"),
}


def encode_tile(image: Image.Image, model: Model = AKP153E_REV2) -> bytes:
    """Encode an upright image as the rotated JPEG the deck expects."""
    side = (model.tile, model.tile)
    tile = image.convert("RGB").resize(side, Image.Resampling.LANCZOS)
    if model.turn is not None:
        tile = tile.transpose(model.turn)
    buf = io.BytesIO()
    tile.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def report(payload: bytes, size: int = SIZE) -> bytes:
    """hidapi takes a separate leading report ID in the write buffer."""
    if len(payload) > size:
        raise ValueError("Oversized HID payload")
    return b"\0" + payload.ljust(size, b"\0")


def image_reports(jpeg: bytes, key: int, model: Model = AKP153E_REV2):
    """Yield the complete, uninterrupted transfer for one logical key."""
    if not 1 <= key <= model.screens:
        raise ValueError(f"Expected logical key 1–{model.screens}")
    head = PREFIX + b"BAT" + len(jpeg).to_bytes(4, "big")
    yield report(head + bytes([model.keys[key - 1]]), model.size)
    for offset in range(0, len(jpeg), model.size):
        yield report(jpeg[offset : offset + model.size], model.size)
    yield report(PREFIX + b"STP", model.size)


def pressed_key(data, model: Model = AKP153E_REV2) -> int | None:
    """Return the logical key for a press. Ignore releases and plain ACKs."""
    if len(data) > 10 and bytes(data[:3]) == b"ACK" and data[9] in model.keys:
        if data[10] == 1 or not model.releases:
            return model.keys.index(data[9]) + 1
    return None


class RawDeck:
    """One open deck. Offers the few SDK methods that deck.py calls."""

    firmware_version = "unknown (raw HID)"

    def __init__(self, handle, path=b"", model=AKP153E_REV2):
        self.path = path
        self.model = model
        self._handle = handle
        self._lock = threading.Lock()  # An image transfer must not be interrupted.
        self._stop = threading.Event()
        self._threads = []
        self._send(PREFIX + b"DIS")
        time.sleep(0.2)
        self._send(PREFIX + b"CLE\0\0\0\xff")
        self._send(PREFIX + b"STP")

    @classmethod
    def find(cls, columns=5, rows=3):
        """Open the first known deck whose grid matches the configured layout."""
        import hid

        found = {
            d["path"]: MODELS[d["vendor_id"], d["product_id"]]
            for d in hid.enumerate()
            if d["usage_page"] == USAGE_PAGE
            and (d["vendor_id"], d["product_id"]) in MODELS
        }
        paths = [p for p, m in found.items() if (m.columns, m.rows) == (columns, rows)]
        if not paths:
            others = "".join(
                f". {m.name} needs layout {m.columns} × {m.rows}"
                for m in found.values()
            )
            raise RuntimeError(f"No {columns} × {rows} deck found{others}")
        path = min(paths)
        handle = hid.device()
        handle.open_path(path)
        try:
            return cls(handle, path, found[path])
        except Exception:
            handle.close()
            raise

    def _write(self, packet: bytes) -> None:
        if self._handle.write(packet) != len(packet):
            raise OSError("Short HID write")

    def _send(self, payload: bytes) -> None:
        with self._lock:
            self._write(report(payload, self.model.size))

    def set_key_image(self, key: int, path: str | Path) -> None:
        with Image.open(path) as image:
            packets = list(
                image_reports(encode_tile(image, self.model), key, self.model)
            )
        with self._lock:
            for packet in packets:
                self._write(packet)

    def refresh(self) -> None:
        """Each image transfer already ends with STP, which displays it."""

    def listen(self, on_press, on_lost) -> None:
        """Call on_press(key) for each press and on_lost() once if the deck goes away."""
        lost = threading.Lock()

        def guard(step):
            try:
                while not self._stop.is_set():
                    step()
            except (OSError, ValueError):
                if lost.acquire(blocking=False) and not self._stop.is_set():
                    self._stop.set()
                    on_lost()

        def read():
            key = pressed_key(self._handle.read(SIZE, 200), self.model)
            if key:
                on_press(key)

        def heartbeat():  # The screen sleeps after about 2 s without it.
            self._send(PREFIX + b"LIG\0\0\x50")
            self._stop.wait(1)

        for step in (read, heartbeat):
            thread = threading.Thread(target=guard, args=(step,), daemon=True)
            thread.start()
            self._threads.append(thread)

    def close(self) -> None:
        self._stop.set()
        for thread in self._threads:
            if thread is not threading.current_thread():
                thread.join(12)  # A command may run for up to 10 s.
        self._handle.close()
