"""Offline checks for key events, image transfers and unplugging."""

import io
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from mac_hid import KEY_MAP, MODELS, PREFIX, USAGE_PAGE, RawDeck, pressed_key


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


# Every known model: discovery, image transfer and key events.
for (vid, pid), model in MODELS.items():
    grid = (model.columns, model.rows)
    assert len(set(model.keys)) == model.columns * model.rows >= model.screens
    info = {"vendor_id": vid, "product_id": pid, "path": b"deck"}
    fake = Mock()
    fake.enumerate.return_value = [
        {**info, "usage_page": 1, "path": b"a keyboard interface"},
        {**info, "usage_page": USAGE_PAGE},
        {**info, "usage_page": USAGE_PAGE, "product_id": 0xDEAD, "path": b"a"},
    ]
    handle = fake.device.return_value = FakeHandle([])
    handle.open_path = Mock()
    with patch.dict(sys.modules, {"hid": fake}):
        deck = RawDeck.find(*grid)
        try:
            RawDeck.find(8, 4)
        except RuntimeError as exc:
            assert model.name in str(exc)
        else:
            raise AssertionError("opened a deck with another grid")
    handle.open_path.assert_called_once_with(b"deck")
    with tempfile.TemporaryDirectory() as tmp:
        icon = Path(tmp) / "icon.png"
        # Red top half: shows which way the deck's panel is mounted.
        art = Image.new("RGB", (96, 96), "blue")
        art.paste("red", (0, 0, 96, 48))
        art.save(icon)
        handle.sent.clear()
        deck.set_key_image(model.screens, icon)
        if model.screens < len(model.keys):
            try:
                deck.set_key_image(model.screens + 1, icon)
            except ValueError:
                pass
            else:
                raise AssertionError("sent an image to a key without a display")
    assert {len(packet) for packet in handle.sent} == {model.size + 1}
    head, *body, stop = [packet[1:] for packet in handle.sent]
    length = int.from_bytes(head[8:12], "big")
    assert head[12] == model.keys[model.screens - 1] and stop.startswith(PREFIX)
    tile = Image.open(io.BytesIO(b"".join(body)[:length])).convert("RGB")
    assert tile.size == (model.tile, model.tile)
    corners = {1: (2, model.tile // 2), -1: (model.tile - 3, model.tile // 2)}
    turn = {None: (model.tile // 2, 2), Image.Transpose.ROTATE_90: corners[1]}
    red, _, blue = tile.getpixel(turn.get(model.turn, corners[-1]))
    assert red > 200 and blue < 60, model
    for key, hardware in enumerate(model.keys, 1):
        press = [*b"ACK\0\0OK\0\0", hardware, 1]
        release = [*press[:-1], 0]
        assert pressed_key(press, model) == key
        assert pressed_key(release, model) == (None if model.releases else key)
print("ok")
