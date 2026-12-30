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


# --- sketches (first-generation Permanent Outdoor Lights) ----------------------------------

# Sent by the Govee app's sketch tool to a real H705C with 84 bulbs: the first five red, the
# rest blue, at full brightness (github.com/gdeboos/ha-liday-show issue 583).
SKETCH_CAPTURE = [
    "a3000102030900640000ff0105ff0000000102c9",
    "a3ff03040000000000000000000000000000005b",
    "33050a840300000000000000000000000000" "00bb",
]


def test_sketch_matches_capture():
    colors = [(255, 0, 0)] * 5 + [(0, 0, 255)] * 79
    assert [f.hex() for f in protocol.sketch_frames(colors, 100)] == SKETCH_CAPTURE


def test_sketch_puts_the_most_common_color_in_the_background():
    data = protocol.sketch_data([(1, 1, 1), (9, 9, 9), (9, 9, 9), (2, 2, 2)], 40)
    # 17 bytes, so nothing has to be added to reach the second frame.
    assert data == bytes(
        [0x09, 0x00, 40, 9, 9, 9, 2, 1, 1, 1, 1, 0, 1, 2, 2, 2, 3]
    )


def test_short_sketch_also_names_background_lights():
    # Three green lights on black take 14 bytes, exactly the first frame. Light 71 is named
    # too, in the background color, so the second frame isn't empty.
    colors = [(0, 255, 0) if i in (4, 5, 6) else (0, 0, 0) for i in range(72)]
    assert protocol.sketch_data(colors) == bytes(
        [0x09, 0x00, 100, 0, 0, 0, 2, 3, 0, 255, 0, 4, 5, 6, 1, 0, 0, 0, 71]
    )


@pytest.mark.parametrize("total", [36, 72, 108])
@pytest.mark.parametrize("picked", range(0, 12))
def test_every_sketch_has_data_in_its_second_frame(total, picked):
    """The only layout seen working on first-generation lights. A single frame (0.6.0) and
    an empty second frame (0.6.1) both did nothing on a real set."""
    colors = [(0, 255, 0)] * picked + [(0, 0, 0)] * (total - picked)
    frames = protocol.sketch_frames(colors)
    assert frames[0][:2].hex() == "a300"
    assert frames[-2][:2].hex() == "a3ff"
    assert len(frames) >= 3
    assert any(frames[-2][2:19])
    data = frames[0][5:19] + b"".join(f[2:19] for f in frames[1:-1])
    shown, pos = {}, 7
    for _ in range(data[6]):
        n = data[pos]
        shown |= dict.fromkeys(data[pos + 4 : pos + 4 + n], tuple(data[pos + 1 : pos + 4]))
        pos += 4 + n
    assert [shown.get(i, tuple(data[3:6])) for i in range(total)] == colors


def test_sketch_brightness_is_clamped():
    assert protocol.sketch_data([(1, 2, 3)], 300)[2] == 100
    assert protocol.sketch_data([(1, 2, 3)], -5)[2] == 0


def test_short_upload_still_has_two_frames():
    # Sketches are made long enough to never get here; see the test above.
    frames = protocol.upload_frames(protocol.SKETCH_KIND, bytes(range(1, 8)))
    assert [f.hex() for f in frames] == [
        protocol.ble_frame(bytes([0xA3, 0x00, 0x01, 0x02, 0x03, *range(1, 8)])).hex(),
        protocol.ble_frame(bytes([0xA3, 0xFF])).hex(),
    ]


def test_upload_that_exactly_fills_the_first_frame():
    frames = protocol.upload_frames(protocol.SKETCH_KIND, bytes(range(1, 15)))
    assert [f[:4].hex() for f in frames] == ["a3000102", "a3ff0000"]


def test_long_upload_numbers_its_frames():
    data = bytes(range(1, 14 + 17 * 3 + 6))
    frames = protocol.upload_frames(protocol.SKETCH_KIND, data)
    assert [f[:2].hex() for f in frames] == ["a300", "a301", "a302", "a303", "a3ff"]
    assert frames[0][2:5] == bytes([0x01, 5, 0x03])
    joined = frames[0][5:19] + b"".join(f[2:19] for f in frames[1:])
    assert joined.rstrip(b"\0") == data
    assert all(len(f) == 20 and protocol.xor_checksum(f) == 0 for f in frames)


@pytest.mark.parametrize("count", [1, 72, 108, 256])
def test_sketch_of_every_bulb_a_different_color(count):
    colors = [(i % 256, (i * 7) % 256, (i * 13) % 256) for i in range(count)]
    frames = protocol.sketch_frames(colors)
    assert frames[-1] == protocol.ble_frame(protocol.SKETCH_END)
    assert all(len(f) == 20 and protocol.xor_checksum(f) == 0 for f in frames)
    # Put the upload back together and read it as a sketch again.
    upload = frames[:-1]
    data = upload[0][5:19] + b"".join(f[2:19] for f in upload[1:])
    background, groups = data[3:6], data[6]
    shown = {}
    pos = 7
    for _ in range(groups):
        n, rgb = data[pos], tuple(data[pos + 1 : pos + 4])
        for light in data[pos + 4 : pos + 4 + n]:
            shown[light] = rgb
        pos += 4 + n
    assert [shown.get(i, tuple(background)) for i in range(count)] == colors


def test_sketch_limits():
    with pytest.raises(ValueError):
        protocol.sketch_data([])
    with pytest.raises(ValueError):
        protocol.sketch_data([(0, 0, 0)] * 257)
