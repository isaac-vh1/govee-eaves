"""Govee LAN packet building. Pure Python, no Home Assistant imports, so it can be unit tested.

Everything here goes to the light's controller as JSON over UDP port 4003:

* ``turn`` / ``brightness``: documented LAN commands.
* ``ptReal``: undocumented. Carries Govee's 20-byte Bluetooth frames, base64 encoded.
  Segment colors use frame ``33 05 15 01 R G B 00 00 00 00 00 <7-byte little-endian mask>``
  followed by an XOR checksum. This exact layout was checked against Govee app captures on
  the H705E (Permanent Outdoor Lights 2, 100 ft) by the govee-local-api project.
* ``razer``: undocumented "DreamView" streaming mode, one color per light. Confirmed working
  bulb by bulb on a real H705E (72 bulbs).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterable, Mapping, Sequence

RGB = tuple[int, int, int]

COMMAND_PORT = 4003
FRAME_BODY_SIZE = 19  # 20-byte frame minus the checksum byte
MAX_MASK_BYTES = 7
MAX_SEGMENTS = MAX_MASK_BYTES * 8  # 56
MAX_STREAM_LIGHTS = 255  # the razer frame stores the light count in one byte

RAZER_ON = bytes.fromhex("bb0001b1010a")
RAZER_OFF = bytes.fromhex("bb0001b1000b")


def clamp_rgb(rgb: Sequence[int]) -> RGB:
    """Force a color into three 0-255 ints."""
    if len(rgb) != 3:
        raise ValueError(f"a color needs 3 values (r, g, b), got {list(rgb)}")
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return (r, g, b)


def xor_checksum(data: bytes) -> int:
    result = 0
    for byte in data:
        result ^= byte
    return result


def ble_frame(body: bytes) -> bytes:
    """Pad a frame body to 19 bytes and append the XOR checksum (20 bytes total)."""
    if len(body) > FRAME_BODY_SIZE:
        raise ValueError(f"frame body is {len(body)} bytes; the limit is {FRAME_BODY_SIZE}")
    body = bytes(body).ljust(FRAME_BODY_SIZE, b"\x00")
    return body + bytes([xor_checksum(body)])


def segment_mask(segments: Iterable[int]) -> bytes:
    """7-byte little-endian bitmask. Segments are numbered from 1, as in the Govee app."""
    mask = 0
    for seg in segments:
        if not 1 <= seg <= MAX_SEGMENTS:
            raise ValueError(f"segment {seg} is out of range 1-{MAX_SEGMENTS}")
        mask |= 1 << (seg - 1)
    if mask == 0:
        raise ValueError("no segments given")
    return mask.to_bytes(MAX_MASK_BYTES, "little")


def segment_color_frame(segments: Iterable[int], rgb: Sequence[int]) -> bytes:
    """One frame that paints every listed segment the same color."""
    color = clamp_rgb(rgb)
    body = bytes([0x33, 0x05, 0x15, 0x01, *color, 0, 0, 0, 0, 0]) + segment_mask(segments)
    return ble_frame(body)


def scene_frames(code: int, param: bytes = b"") -> list[bytes]:
    """Frames that play a scene from Govee's scene list.

    A scene's parameters go first, as ``a3`` frames: ``01 <frame count> 02`` and the
    parameters, cut into 17-byte pieces. Pieces are numbered from 0, except that the last
    is always ``ff``. ``33 05 04 <code, little-endian>`` then starts the scene. The layout
    follows govee2mqtt and govee-local-api.
    """
    frames = []
    if param:
        size = FRAME_BODY_SIZE - 2
        count = (len(param) + 3 + size - 1) // size
        data = bytes([0x01, count, 0x02]) + param
        for i in range(count):
            index = 0xFF if i == count - 1 else i
            frames.append(ble_frame(bytes([0xA3, index]) + data[i * size : (i + 1) * size]))
    frames.append(ble_frame(bytes([0x33, 0x05, 0x04]) + code.to_bytes(2, "little")))
    return frames


def group_by_color(colors: Mapping[int, Sequence[int]]) -> dict[RGB, list[int]]:
    """{segment: color} -> {color: [segments]}, so each distinct color is a single frame."""
    groups: dict[RGB, list[int]] = {}
    for seg, rgb in sorted(colors.items()):
        groups.setdefault(clamp_rgb(rgb), []).append(seg)
    return groups


def segment_color_frames(colors: Mapping[int, Sequence[int]]) -> list[bytes]:
    """Frames for a whole {segment: color} map, one frame per distinct color."""
    return [segment_color_frame(segs, rgb) for rgb, segs in group_by_color(colors).items()]


def razer_frame(colors: Sequence[Sequence[int]]) -> bytes:
    """Build a light-by-light streaming packet.

    Layout: 0xBB, a 16-bit big-endian body length, 0xB0, then the body (blend mode 0x00,
    the light count, three bytes per light) and finally the XOR of everything before it.
    """
    count = len(colors)
    if not 1 <= count <= MAX_STREAM_LIGHTS:
        raise ValueError(f"a stream frame holds 1 to {MAX_STREAM_LIGHTS} lights, got {count}")
    out = bytearray(b"\xbb\x00\x00\xb0\x00")
    out.append(count)
    for rgb in colors:
        out.extend(clamp_rgb(rgb))
    body_length = len(out) - 4
    out[1:3] = body_length.to_bytes(2, "big")
    out.append(xor_checksum(out))
    return bytes(out)


def expand_pattern(colors: Sequence[Sequence[int]], count: int, block: int = 1) -> list[RGB]:
    """Repeat a color pattern across ``count`` positions, ``block`` positions per color.

    expand_pattern([red, green], 5)          -> red, green, red, green, red
    expand_pattern([red, green], 5, block=2) -> red, red, green, green, red
    """
    if not colors:
        raise ValueError("the pattern needs at least one color")
    if block < 1:
        raise ValueError("block must be 1 or more")
    palette = [clamp_rgb(c) for c in colors]
    return [palette[(i // block) % len(palette)] for i in range(count)]


def scale(rgb: Sequence[int], brightness: int) -> RGB:
    """Scale a color by a 0-255 Home Assistant brightness."""
    factor = max(0, min(255, brightness)) / 255
    return clamp_rgb([round(c * factor) for c in rgb])


# --- JSON messages -------------------------------------------------------------------------


def _message(cmd: str, data: dict) -> bytes:
    return json.dumps({"msg": {"cmd": cmd, "data": data}}, separators=(",", ":")).encode()


def turn_message(on: bool) -> bytes:
    return _message("turn", {"value": 1 if on else 0})


def brightness_message(percent: int) -> bytes:
    return _message("brightness", {"value": max(1, min(100, int(percent)))})


def pt_real_message(frames: Sequence[bytes]) -> bytes:
    return _message("ptReal", {"command": [base64.b64encode(f).decode() for f in frames]})


def razer_message(packet: bytes) -> bytes:
    return _message("razer", {"pt": base64.b64encode(packet).decode()})
