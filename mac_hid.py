"""Direct HID access to an AKP153E rev. 2. The macOS daemon uses it instead of the SDK."""

import io
import threading
import time
from pathlib import Path

from PIL import Image

VID, PID, USAGE_PAGE = 0x0300, 0x3010, 0xFFA0
# Logical keys run left to right, top to bottom.
KEY_MAP = (13, 10, 7, 4, 1, 14, 11, 8, 5, 2, 15, 12, 9, 6, 3)
SIZE = 1024
PREFIX = b"CRT\0\0"


def encode_tile(image: Image.Image) -> bytes:
    """Encode an upright image as the rotated 95x95 JPEG the deck expects."""
    tile = image.convert("RGB").resize((95, 95), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    tile.transpose(Image.Transpose.ROTATE_90).save(buf, "JPEG", quality=90)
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


def pressed_key(data) -> int | None:
    """Return the logical key for a press. Ignore releases and plain ACKs."""
    if len(data) > 10 and bytes(data[:3]) == b"ACK" and data[10] == 1:
        if data[9] in KEY_MAP:
            return KEY_MAP.index(data[9]) + 1
    return None


class RawDeck:
    """One open deck. Offers the few SDK methods that deck.py calls."""

    firmware_version = "unknown (raw HID)"

    def __init__(self, handle, path=b""):
        self.path = path
        self._handle = handle
        self._lock = threading.Lock()  # An image transfer must not be interrupted.
        self._stop = threading.Event()
        self._threads = []
        self._send(PREFIX + b"DIS")
        time.sleep(0.2)
        self._send(PREFIX + b"CLE\0\0\0\xff")
        self._send(PREFIX + b"STP")

    @classmethod
    def find(cls):
        import hid

        paths = {
            d["path"] for d in hid.enumerate(VID, PID) if d["usage_page"] == USAGE_PAGE
        }
        if not paths:
            raise RuntimeError("No AJAZZ deck found (VID=0x0300, PID=0x3010)")
        path = min(paths)
        handle = hid.device()
        handle.open_path(path)
        try:
            return cls(handle, path)
        except Exception:
            handle.close()
            raise

    def _write(self, packet: bytes) -> None:
        if self._handle.write(packet) != len(packet):
            raise OSError("Short HID write")

    def _send(self, payload: bytes) -> None:
        with self._lock:
            self._write(report(payload))

    def set_key_image(self, key: int, path: str | Path) -> None:
        with Image.open(path) as image:
            packets = list(image_reports(encode_tile(image), key))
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
            key = pressed_key(self._handle.read(SIZE, 200))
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
