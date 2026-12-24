# AKP153E Raw HID Protocol — Research Notes

Reverse-engineering progress for direct HID communication with the AJAZZ AKP153E macro pad,
bypassing the vendor StreamDock SDK.

## Working image upload (AKP153E rev. 2, macOS)

Confirmed on 2026-12-24: icons and live labels appeared on all 15 keys using
Swift and IOKit, without the StreamDock SDK. The confirmation was visual, not
just an ACK. The firmware version of this unit was not verified.

Match VID `0x0300`, PID `0x3010`, primary usage page `0xFFA0`. Use
`IOHIDDeviceSetReport` with output report ID 0, passed separately. Every
report is **1024 bytes**, padded on the right with zeros. Command reports
start with `43 52 54 00 00` (ASCII `CRT` and two zeros); image data does not.

1. Send `DIS`, wait about 200 ms, then send `CLE 00 00 00 FF` and `STP`.
   Keep sending `LIG 00 00 50` once a second (hex `50` = 80% brightness).
2. Render a 95×95 RGB tile, rotate 90° counterclockwise and encode as JPEG
   (quality 0.9). Use the hardware key mapping below.
3. Send `BAT` followed by the **four-byte big-endian** JPEG length (before
   padding) and the one-byte hardware key ID. For a 775-byte JPEG on key 1,
   the report starts with `43 52 54 00 00 42 41 54 00 00 03 07 01`.
4. Send the JPEG in raw 1024-byte chunks. Zero-pad only the last short chunk.
   Send a command report containing `STP` to display the tile. Repeat steps
   2–4 for each changed key. The working implementation does not wait for
   an ACK between reports.

The earlier header already had two zero bytes before the 16-bit length, so
for small JPEGs its bytes were identical. The successful run changed both
report size and image dimensions; it did not isolate a single cause.

```mermaid
sequenceDiagram
    participant H as Host
    participant D as AKP153E
    H->>D: DIS
    Note over H,D: Wait 200 ms
    H->>D: CLE + STP (separate reports)
    loop Each changed key
        H->>D: BAT + byte count + key ID
        loop JPEG chunks
            H->>D: Raw data, padded to 1024 bytes
        end
        H->>D: STP
    end
    Note over H,D: Send LIG every second between transfers
```

## Linux probe

From the repository root, run these offline checks first:

```bash
uv run python research/hid-protocol/test_probe.py
uv run python research/hid-protocol/probe.py --key 5
```

Stop the SDK daemon before testing hardware. Confirm that the device has
1024-byte output reports. The probe requires exactly one matching interface
(0300:3010, usage page FFA0). Only `--device` writes to it:

```bash
uv run python research/hid-protocol/probe.py --device --key 5
```

This clears the deck. Check for an upright arrow and “UP” on the top-right
key during the ten-second heartbeat. Pass `--image path/to/tile.png` to
send your own image. The leading zero that hidapi requires is additional
to the 1024-byte payload. No Linux hardware result has been recorded yet.

## Earlier Linux hidapi experiment

The remaining notes describe the historical `probe.py` experiment, not the
working macOS settings. The 1024-byte sequence has not been verified on Linux.

**Firmware tested:** V3.AKP153E.01.002
**Protocol source:** https://gist.github.com/ZCube/430fab6039899eaa0e18367f60d36b3c
**Research environment:** ~/ajazz-test (personal sandbox, not this repo)

---

## Hardware

- **VID/PID:** 0x0300 / 0x3010
- **Device path:** `/dev/hidraw1` (may vary — check `ls /dev/hidraw*`)
- **Packet size:** 512 bytes (all packets, zero-padded)
- **Report ID:** prepend `0x00` before every `hid.write()` call (hidapi requirement)
- **Image size attempted:** 85×85 px, JPEG format

---

## What Works (confirmed with hardware)

### Open device

```python
import hid
device = hid.Device(path=b'/dev/hidraw1')
```

No SDK needed. Direct hidapi access.

### Packet format

All packets are exactly 512 bytes. Pad with zeros, then prepend `0x00` (report ID):

```python
packet = data + [0] * (512 - len(data))
device.write(bytes([0x00] + packet))
```

### Set Brightness

Turns the screen on. Send once to wake, then every ~1s as heartbeat.

```
[0x43, 0x52, 0x54, 0x00, 0x00, 0x4C, 0x49, 0x47, 0x00, 0x00, PCT]
```

`PCT` = brightness percentage, 0–100. **Device goes to sleep ~2s without a heartbeat.**

### Clear all (black screen)

```
[0x43, 0x52, 0x54, 0x00, 0x00, 0x43, 0x4C, 0x45, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00, 0x00]
```

### Clear + show AJAZZ logo

```
[0x43, 0x52, 0x54, 0x00, 0x00, 0x43, 0x4C, 0x45, 0x00, 0x00, 0x44, 0x43, 0x00, 0x00, 0x00, 0x00]
```

### ACK response

Device replies after each command. ACK starts with:

```
[0x41, 0x43, 0x4B, 0x00, 0x00, 0x4F, 0x4B, ...]
```

`ACK` = `0x41 0x43 0x4B`, `OK` = `0x4F 0x4B` in ASCII.

### Key events

Button press/release arrives in the read buffer. Hardware key index is at byte 9,
state byte at byte 10 (`0x01` = press, other = release).

### Logical → hardware key mapping

The physical button layout maps to hardware key indices as follows:

```
Logical:  1   2   3   4   5   6   7   8   9  10  11  12  13  14  15
Hardware: 13  10   7   4   1  14  11   8   5   2  15  12   9   6   3
```

(Derived from SDK source reverse-engineering.)

---

## Failed 512-byte upload in the Linux probe

The protocol sends without error and receives ACK, but **the image never appears**.

**Sequence attempted:**

1. **Header packet** — announces image size and target hardware key:

   ```
   [0x43, 0x52, 0x54, 0x00, 0x00, 0x42, 0x41, 0x54, 0x00, 0x00, SIZE_HI, SIZE_LO, HW_KEY, 0x00, 0x00, 0x00]
   ```

   `SIZE_HI`/`SIZE_LO` = big-endian JPEG byte count.
   `HW_KEY` = hardware key index from the mapping above.

2. **Data chunks** — raw JPEG bytes in 512-byte packets (no framing, just raw data).

3. **Stop/flush packet:**

   ```
   [0x43, 0x52, 0x54, 0x00, 0x00, 0x53, 0x54, 0x50]
   ```

**Image encoding used:**
- Resize to 85×85 px
- Rotate 90° (observed in SDK; reason unknown)
- Convert to RGB
- Encode as JPEG (quality=95 → ~775 bytes → `SIZE_HI=0x03, SIZE_LO=0x07`)

**Tested with:** `hw_key=1` (logical button 5 per the mapping above).

**ACK received:** Yes — the device acknowledges the packets but ignores the image.

## Next Linux test

Check the HID output report size on the target interface before running
`probe.py --device`. Keep hidapi's report ID convention separate from the payload.
Verify the result on the display with an asymmetric image and a readable
label, not just an ACK.

---

## SDK Findings

The vendor StreamDock SDK (`vendor/StreamDock/`) wraps a compiled C library
(`libtransport*.so`). Key observations:

- `transport_wakeup_screen()` **never turns on the screen** on this firmware.
- SDK heartbeat (`_heartbeat_worker`) sends `transport_heartbeat()` every **10 seconds** —
  the device sleeps after ~2s, so this is insufficient.
- The C library likely sends commands tailored for a different firmware version.
- **Conclusion:** Direct HID is more reliable than the SDK for this firmware.
