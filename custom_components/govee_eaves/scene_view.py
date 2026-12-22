"""An approximate picture of Govee's own scenes, for showing them on screen.

A scene is a list of layers. The layout below was worked out from the 108 scenes in the
H705E's list that have one: the lengths add up in every one of them. The colors and the part
of the run a layer covers are read directly. How speeds translate to seconds, and exactly how
colors spread over the bulbs, are estimates, so this never claims to match the lights.

One layer: ``area kind a b smooth``, then ``n`` brightness blocks of
``max min type speed hold hold``, then ``type speed hold`` for the colors, the colors, and
two movements of ``type ? speed`` with a closing byte.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .protocol import RGB
from .scenes import Scene

INTERVAL = 0.125
STEPS = 240

RAINBOW: list[RGB] = [
    (255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255), (139, 0, 255)
]
KIND_ALL, KIND_ONE, KIND_RANDOM, KIND_REPEAT = 0, 1, 2, 3


@dataclass(frozen=True)
class Layer:
    start: int  # tenths of the run
    length: int
    kind: int
    a: int
    b: int
    smooth: bool
    high: float
    low: float
    pulse: float  # per second
    colors: list[RGB]
    change: float  # colors per second
    move: float  # bulbs per second, negative towards bulb 1


def _rate(speed: int, slow: float, fast: float) -> float:
    """0x80 is the slowest speed and 0xff the fastest; anything below stands still."""
    return 0.0 if speed <= 0x80 else slow + (fast - slow) * (speed - 0x80) / 0x7F


def parse(param: bytes) -> list[Layer]:
    """Raises ValueError or IndexError when the data doesn't have the known layout."""
    layers = []
    at = 1
    for _ in range(param[0]):
        size = param[at]
        data = param[at + 1 : at + 1 + size]
        at += 1 + size
        area, kind, a, b, smooth, blocks = data[:6]
        pos = 6 + blocks * 6
        _color_type, color_speed, _hold, count = data[pos : pos + 4]
        pos += 4
        if len(data) != pos + count * 3 + 7 or not blocks or not count:
            raise ValueError("unknown layer layout")
        colors = [tuple(data[pos + i * 3 : pos + i * 3 + 3]) for i in range(count)]
        pos += count * 3
        move = 0.0
        for kind_of_move, speed in ((data[pos], data[pos + 2]), (data[pos + 3], data[pos + 5])):
            if kind_of_move:
                move += _rate(speed, 1, 9) * (-1 if kind_of_move & 2 else 1)
        high, low, _type, pulse = data[6:10]
        layers.append(
            Layer(
                start=area & 0x0F,
                length=min(10, area >> 4) or 10,
                kind=kind,
                a=a,
                b=b,
                smooth=smooth == 2,
                high=high / 255,
                low=low / 255,
                pulse=_rate(pulse, 0.1, 2.0),
                colors=colors,
                change=_rate(color_speed, 0.1, 1.5),
                move=move,
            )
        )
    if at != len(param):
        raise ValueError("unknown scene layout")
    return layers


def _mix(colors: list[RGB], at: float, smooth: bool) -> RGB:
    first = colors[int(at) % len(colors)]
    if not smooth:
        return first
    second, part = colors[(int(at) + 1) % len(colors)], at % 1
    return tuple(round(x + (y - x) * part) for x, y in zip(first, second, strict=True))


def _draw(frame: list[RGB], layer: Layer, number: int, t: float) -> None:
    count = len(frame)
    begin = count * layer.start // 10
    size = max(1, count * layer.length // 10)
    sections = max(1, layer.a if layer.kind == KIND_RANDOM else layer.b)
    for i in range(size):
        p = (i - layer.move * t) % size
        phase = 0.0
        if layer.kind == KIND_REPEAT:
            width = max(1, layer.a) + layer.b
            section = int(p // width)
            if p % width >= max(1, layer.a):
                continue
            place = float(section)
        else:
            exact = p * sections / size
            section = int(exact)
            place = exact if layer.smooth and layer.kind == KIND_ALL else float(section)
        if layer.kind == KIND_RANDOM:
            seed = number * 1009 + section
            phase = random.Random(seed).random()
            turn = int(layer.pulse * t + phase)
            dice = random.Random(seed * 7919 + turn)
            if dice.random() * sections >= layer.b:
                continue
            place = float(dice.randrange(len(layer.colors)))
        elif layer.kind == KIND_ONE and section != int(t * max(layer.pulse, 0.5)) % sections:
            continue
        blend = layer.smooth and layer.kind != KIND_RANDOM
        r, g, b = _mix(layer.colors, place + layer.change * t, blend)
        level = layer.high
        if layer.pulse:
            wave = 0.5 - 0.5 * math.cos(2 * math.pi * (layer.pulse * t + phase))
            level = layer.low + (layer.high - layer.low) * wave
        color = (round(r * level), round(g * level), round(b * level))
        if any(color):  # dark parts let the layer below show
            frame[(begin + i) % count] = color


def scene_colors(scene: Scene, most: int = 4) -> list[RGB]:
    """The scene's main colors, for a small sample. Empty when they aren't known."""
    if not scene.param:
        return {22: RAINBOW[:most], 3: RAINBOW[:most], 40: [(255, 255, 255)]}.get(scene.code, [])
    try:
        layers = parse(scene.param)
    except (ValueError, IndexError):
        return []
    left = list(dict.fromkeys(c for layer in layers for c in layer.colors if any(c)))
    colors = left[:1]
    while left and len(colors) < most:  # the one least like those already picked
        far = {c: min(math.dist(c, picked) for picked in colors) for c in left}
        best = max(far, key=far.get)
        if far[best] < 60:
            break
        colors.append(best)
    return colors


def _built_in(code: int, count: int, t: float) -> list[RGB] | None:
    """The few scenes that are only a number."""
    if code == 22:  # Rainbow
        return [_mix(RAINBOW, i * 6 / count + t, True) for i in range(count)]
    if code == 3:  # Gradient
        return [_mix(RAINBOW, t / 3, True)] * count
    if code == 40:  # White Light
        return [(255, 255, 255)] * count
    return None


def scene_frames(scene: Scene, count: int) -> list[list[RGB]] | None:
    """The approximate frames for a scene, or None when it can't be drawn."""
    times = [step * INTERVAL for step in range(STEPS)]
    if not scene.param:
        frames = [_built_in(scene.code, count, t) for t in times]
        return None if frames[0] is None else frames
    try:
        layers = parse(scene.param)
    except (ValueError, IndexError):
        return None
    result = []
    for t in times:
        frame: list[RGB] = [(0, 0, 0)] * count
        for number, layer in enumerate(layers):
            _draw(frame, layer, number, t)
        result.append(frame)
    return result
