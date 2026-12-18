"""Packet tests. The H705E frames were captured from the Govee app by the govee-local-api
project (tests/fixtures/h705e_segment_colors.json there)."""

import base64
import importlib.util
import json
import pathlib

import pytest

_PATH = pathlib.Path(__file__).parents[1] / "custom_components" / "govee_eaves" / "protocol.py"
_spec = importlib.util.spec_from_file_location("protocol", _PATH)
protocol = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(protocol)

CAPTURED = [
    (21, (255, 0, 0), "33051501ff0000000000000000001000000000cd"),
    (21, (255, 127, 0), "33051501ff7f00000000000000001000000000b2"),
    (21, (255, 255, 0), "33051501ffff0000000000000000100000000032"),
    (20, (255, 0, 0), "33051501ff0000000000000000000800000000d5"),
    (20, (255, 127, 0), "33051501ff7f00000000000000000800000000aa"),
    (19, (255, 0, 0), "33051501ff0000000000000000000400000000d9"),
]


@pytest.mark.parametrize("segment,rgb,frame", CAPTURED)
def test_matches_govee_app_capture(segment, rgb, frame):
    assert protocol.segment_color_frame([segment], rgb).hex() == frame


@pytest.mark.parametrize("segment", range(1, 57))
def test_every_segment_frame_is_well_formed(segment):
    frame = protocol.segment_color_frame([segment], (1, 2, 3))
    assert len(frame) == 20
    assert frame[:7] == bytes([0x33, 0x05, 0x15, 0x01, 1, 2, 3])
    assert frame[7:12] == bytes(5)
    assert int.from_bytes(frame[12:19], "little") == 1 << (segment - 1)
    assert protocol.xor_checksum(frame) == 0


def test_several_segments_share_one_frame():
    frame = protocol.segment_color_frame([1, 3, 27], (0, 255, 0))
    assert int.from_bytes(frame[12:19], "little") == (1 << 0) | (1 << 2) | (1 << 26)


def test_grouping_makes_one_frame_per_color():
    red, green = (255, 0, 0), (0, 255, 0)
    frames = protocol.segment_color_frames({1: red, 2: green, 3: red, 4: green, 5: red})
    assert len(frames) == 2
    masks = sorted(int.from_bytes(f[12:19], "little") for f in frames)
    assert masks == sorted([0b10101, 0b01010])


@pytest.mark.parametrize("bad", [0, 57, -1])
def test_segment_out_of_range(bad):
    with pytest.raises(ValueError):
        protocol.segment_color_frame([bad], (255, 0, 0))


def test_color_clamped():
    frame = protocol.segment_color_frame([1], (-5, 300, 128))
    assert frame[4:7] == bytes([0, 255, 128])


def test_pattern():
    r, g, b = (255, 0, 0), (0, 255, 0), (0, 0, 255)
    assert protocol.expand_pattern([r, g], 5) == [r, g, r, g, r]
    assert protocol.expand_pattern([r, g], 5, block=2) == [r, r, g, g, r]
    assert protocol.expand_pattern([r, g, b], 4) == [r, g, b, r]


def test_scale():
    assert protocol.scale((255, 128, 0), 255) == (255, 128, 0)
    assert protocol.scale((255, 128, 0), 0) == (0, 0, 0)
    assert protocol.scale((200, 100, 50), 128) == (100, 50, 25)


def test_razer_frame_layout():
    pkt = protocol.razer_frame([(255, 0, 0), (0, 0, 255)])
    assert pkt[:4] == bytes([0xBB, 0x00, 0x08, 0xB0])  # length = 2 + 3 * 2
    assert pkt[4:6] == bytes([0x00, 0x02])
    assert pkt[6:12] == bytes([255, 0, 0, 0, 0, 255])
    assert protocol.xor_checksum(pkt) == 0


def test_razer_limits():
    assert len(protocol.razer_frame([(1, 1, 1)] * 255)) == 4 + 2 + 765 + 1
    with pytest.raises(ValueError):
        protocol.razer_frame([(1, 1, 1)] * 256)
    with pytest.raises(ValueError):
        protocol.razer_frame([])


def test_razer_on_off_checksums():
    assert protocol.xor_checksum(protocol.RAZER_ON) == 0
    assert protocol.xor_checksum(protocol.RAZER_OFF) == 0


def test_messages_are_govee_json():
    msg = json.loads(protocol.pt_real_message([protocol.segment_color_frame([2], (1, 2, 3))]))
    assert msg["msg"]["cmd"] == "ptReal"
    frame = base64.b64decode(msg["msg"]["data"]["command"][0])
    assert frame == protocol.segment_color_frame([2], (1, 2, 3))
    assert json.loads(protocol.turn_message(True)) == {"msg": {"cmd": "turn", "data": {"value": 1}}}
    razer = json.loads(protocol.razer_message(protocol.RAZER_ON))
    assert base64.b64decode(razer["msg"]["data"]["pt"]) == protocol.RAZER_ON
