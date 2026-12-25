"""Offline checks for key events, image transfers and unplugging."""

import tempfile
import threading
from pathlib import Path

from PIL import Image

from mac_hid import KEY_MAP, PREFIX, RawDeck, pressed_key


def event(key, state):
    return list(b"ACK\0\0OK\0\0") + [KEY_MAP[key - 1], state] + [0] * 500


assert [pressed_key(event(k, 1)) for k in range(1, 16)] == [*range(1, 16)]
assert pressed_key(event(5, 0)) is None  # Release.
assert pressed_key(list(b"ACK\0\0OK") + [0] * 500) is None  # Plain ACK.
assert pressed_key([]) is None  # Read timeout.


class FakeHandle:
    def __init__(self, events):
        self.events, self.sent, self.closed = events, [], False

    def write(self, packet):
        self.sent.append(packet)
        return len(packet)

    def read(self, size, timeout):
        if not self.events:
            raise OSError("read error")  # Unplugged.
        return self.events.pop(0)

    def close(self):
        self.closed = True


handle = FakeHandle([event(7, 1), event(7, 0), [], event(15, 1)])
deck = RawDeck(handle)
with tempfile.TemporaryDirectory() as tmp:
    icon = Path(tmp) / "icon.png"
    Image.new("RGBA", (300, 200), "red").save(icon)
    before = len(handle.sent)
    deck.set_key_image(7, icon)
transfer = handle.sent[before:]
assert transfer[0].startswith(b"\0" + PREFIX + b"BAT")
assert transfer[-1].startswith(b"\0" + PREFIX + b"STP")
assert all(len(packet) == 1025 for packet in handle.sent)

pressed, lost = [], threading.Event()
deck.listen(pressed.append, lost.set)
assert lost.wait(5)
deck.close()
assert pressed == [7, 15]
assert handle.closed
print("ok")
