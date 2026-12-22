"""Drawing Govee's scenes on screen."""

from __future__ import annotations

from custom_components.govee_eaves.scene_view import parse, scene_colors, scene_frames
from custom_components.govee_eaves.scenes import Scene

# "Christmas Bell"-like: one green and red layer over everything, one white one that sparkles.
BASE = "1d 00 00 00 01 02 01 33 33 03 80 14 14 02 80 14 02 00 ff 00 ff 00 00 00 00 80 00 00 80 01"
SPARKLE = "1a 00 02 0f 04 00 01 ff b4 02 ff 0a 0a 03 ff 14 01 ff ff ff 10 00 f7 00 00 80 01"


def test_layers_are_read_and_drawn() -> None:
    scene = Scene(1, bytes.fromhex(f"02 {BASE} {SPARKLE}"))
    first, second = parse(scene.param)
    assert (first.colors, second.colors) == ([(0, 255, 0), (255, 0, 0)], [(255, 255, 255)])
    assert (first.kind, second.kind, second.a, second.b) == (0, 2, 15, 4)
    assert scene_colors(scene) == [(0, 255, 0), (255, 0, 0), (255, 255, 255)]
    frames = scene_frames(scene, 72)
    assert all(len(frame) == 72 for frame in frames)
    assert len({str(frame) for frame in frames}) > 10, "it moves"
    assert frames == scene_frames(scene, 72), "the same every time"


def test_unknown_data_is_not_guessed() -> None:
    assert scene_frames(Scene(1, b"abc"), 6) is None
    assert scene_frames(Scene(1, bytes.fromhex(f"01 {BASE} 00")), 6) is None
    assert scene_frames(Scene(9, b""), 6) is None
    assert scene_colors(Scene(1, b"abc")) == []
    assert len(scene_frames(Scene(22, b""), 6)[0]) == 6
