"""End-to-end check against a virtual deck that the OS sees as real USB hardware.

Serves an emulated deck over USB/IP on localhost. Attach it with a USB/IP client
(usbip-win2 on Windows), then the real daemon must find it, draw an icon and run
the command of a pressed key. Needs no deck, but does need the client's driver.

    python test_usbip.py path/to/usbip.exe 0300:3010
"""

import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import yaml
from PIL import Image

from mac_hid import MODELS, PREFIX, Model

BUS = b"1-1"


class VirtualDeck:
    """One HID device: vendor usage page 0xFFA0, interrupt IN 0x81 and OUT 0x02."""

    def __init__(self, vid: int, pid: int, model: Model):
        self.vid, self.pid, self.model = vid, pid, model
        self.reports: list[bytes] = []
        self.events: list[bytes] = []
        self.waiting: list[int] = []  # Sequence numbers of pending IN transfers.
        self.lock = threading.Lock()
        size = struct.pack("<H", model.size)
        self.hid_report = (
            b"\x06\xa0\xff\x09\x01\xa1\x01\x15\x00\x26\xff\x00\x75\x08"
            b"\x96\x00\x02\x09\x01\x81\x02\x96" + size + b"\x09\x01\x91\x02\xc0"
        )
        hid = struct.pack("<BBHBBBH", 9, 0x21, 0x111, 0, 1, 0x22, len(self.hid_report))
        self.device = struct.pack(
            "<BBHBBBBHHHBBBB", 18, 1, 0x200, 0, 0, 0, 64, vid, pid, 0x100, 1, 2, 0, 1
        )
        body = (
            struct.pack("<BBBBBBBBB", 9, 4, 0, 0, 2, 3, 0, 0, 0)
            + hid
            + struct.pack("<BBBBHB", 7, 5, 0x81, 3, 512, 1)
            + struct.pack("<BBBBHB", 7, 5, 0x02, 3, 1024, 1)
        )
        self.config = struct.pack("<BBHBBBBB", 9, 2, 9 + len(body), 1, 1, 0, 0x80, 50)
        self.config += body
        self.server = socket.create_server(("127.0.0.1", 3240))
        threading.Thread(target=self._serve, daemon=True).start()

    def press(self, key: int) -> None:
        hardware = self.model.keys[key - 1]
        # Older firmware sends one event per press, without a state.
        for state in (1, 0) if self.model.releases else (0,):
            event = b"ACK\0\0OK\0\0" + bytes([hardware, state])
            self.events.append(event.ljust(512, b"\0"))
        with self.lock:
            self._deliver()

    def _serve(self):
        while True:
            self.sock, _ = self.server.accept()
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                self._session()
            except (OSError, EOFError):
                pass
            self.waiting.clear()

    def _recv(self, count):
        data = b""
        while len(data) < count:
            chunk = self.sock.recv(count - len(data))
            if not chunk:
                raise EOFError
            data += chunk
        return data

    def _info(self):
        path = b"/sys/devices/virtual/deck"
        return struct.pack(
            ">256s32sIIIHHHBBBBBB",
            *(path, BUS, 1, 2, 3, self.vid, self.pid, 0x100, 0, 0, 0, 1, 1, 1),
        )

    def _session(self):
        version, code, _ = struct.unpack(">HHI", self._recv(8))
        if code == 0x8005:  # List devices.
            head = struct.pack(">HHII", version, 5, 0, 1)
            self.sock.sendall(head + self._info() + b"\x03\0\0\0")
            return
        self._recv(32)
        self.sock.sendall(struct.pack(">HHI", version, 3, 0) + self._info())
        while True:
            command, seq, _, inward, endpoint = struct.unpack(">5I", self._recv(20))
            rest = self._recv(28)
            if command == 2:  # Unlink.
                target = struct.unpack(">I", rest[:4])[0]
                with self.lock:
                    found = target in self.waiting
                    if found:
                        self.waiting.remove(target)
                    status = -104 if found else 0
                    self.sock.sendall(struct.pack(">5Ii24x", 4, seq, 0, 0, 0, status))
                continue
            length = struct.unpack(">I", rest[4:8])[0]
            data = b"" if inward else self._recv(length)
            with self.lock:
                if endpoint == 0:
                    answer = self._control(rest[20:], data)
                    self._reply(seq, answer, len(data))
                elif inward:
                    self.waiting.append(seq)
                    self._deliver()
                else:
                    self.reports.append(data)
                    self._reply(seq, b"", len(data))

    def _reply(self, seq, data, sent=0, status=0):
        if data is None:  # Unsupported request: stall.
            data, status = b"", -32
        size = len(data) or sent
        head = struct.pack(">5IiIIII8x", 3, seq, 0, 0, 0, status, size, 0, 0, 0)
        self.sock.sendall(head + data)

    def _deliver(self):
        while self.events and self.waiting:
            self._reply(self.waiting.pop(0), self.events.pop(0))

    def _control(self, setup, data):
        kind, request, value, _, length = struct.unpack("<BBHHH", setup)
        if not kind & 0x80:
            if kind == 0x21 and request == 9:  # Output report over endpoint 0.
                self.reports.append(data)
            return b""
        if request == 6:
            strings = {0: b"\x09\x04"}
            answer = {
                1: self.device,
                2: self.config,
                3: strings.get(value & 0xFF, "Virtual deck".encode("utf-16le")),
                0x22: self.hid_report,
            }.get(value >> 8)
            if value >> 8 == 3:
                answer = bytes([len(answer) + 2, 3]) + answer
            return answer and answer[:length]
        return {0: b"\0\0", 8: b"\1", 10: b"\0"}.get(request)


def wait_for(what, check, seconds=60):
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            raise AssertionError(f"Timed out: {what}")
        time.sleep(0.1)
    print("ok:", what, flush=True)


def main(usbip, vid_pid):
    sys.stdout.reconfigure(encoding="utf-8")
    vid, pid = (int(part, 16) for part in vid_pid.split(":"))
    model = MODELS[vid, pid]
    deck = VirtualDeck(vid, pid, model)
    here = Path(__file__).parent
    with tempfile.TemporaryDirectory() as folder:
        icon, proof = Path(folder, "icon.png"), Path(folder, "pressed.txt")
        art = Image.new("RGB", (96, 96), "blue")
        art.paste("red", (0, 0, 96, 48))
        art.save(icon)
        write = f"open({str(proof)!r}, 'a').write('x')"
        Path(folder, "press.py").write_text(write, encoding="utf-8")
        script = f'"{sys.executable}" "{Path(folder, "press.py")}"'
        config = Path(folder, "buttons.yaml")
        layout = {"columns": model.columns, "rows": model.rows}
        entry = {"label": "Añadir ✓", "command": script, "image": str(icon)}
        text = yaml.safe_dump({"layout": layout, "buttons": {2: entry}})
        config.write_text(text, encoding="utf-8")

        def daemon(action):
            result = subprocess.run(
                [sys.executable, str(here / "cli.py"), "daemon", action],
                env={**os.environ, "AJAZZ_CONFIG": str(config)},
                capture_output=True,
                encoding="utf-8",
            )
            print(result.stdout.strip(), result.stderr.strip(), flush=True)
            assert result.returncode == 0
            return result.stdout

        def seen(command):
            return any(r.startswith(PREFIX + command) for r in [*deck.reports])

        attach = [usbip, "attach", "-r", "127.0.0.1", "-b", BUS.decode()]
        subprocess.run(attach, check=True, timeout=60)
        try:
            daemon("start")
            wait_for("daemon opened the deck", lambda: seen(b"DIS"))
            wait_for("icon sent", lambda: seen(b"BAT"))
            wait_for("heartbeat", lambda: seen(b"LIG"))
            assert {len(r) for r in deck.reports} == {model.size}
            start = next(i for i, r in enumerate(deck.reports) if r[5:8] == b"BAT")
            assert deck.reports[start][12] == model.keys[1]
            assert deck.reports[start + 1].startswith(b"\xff\xd8"), "not a JPEG"
            deck.press(2)
            wait_for("key press ran its command", proof.exists)
            time.sleep(1)
            assert proof.read_text() == "x", "the command ran more than once"
            assert "running" in daemon("status")
            count = len(deck.reports)
            daemon("restart")
            wait_for(
                "deck reopened",
                lambda: any(r[5:8] == b"DIS" for r in deck.reports[count:]),
            )
        finally:
            daemon("stop")
            subprocess.run([usbip, "detach", "--all"], timeout=60)
            log = here / "deck.log"
            if log.exists():
                print(log.read_text(encoding="utf-8")[-4000:])
        assert "stopped" in daemon("status")
    print(f"{model.name}: ok")


if __name__ == "__main__":
    main(*sys.argv[1:])
