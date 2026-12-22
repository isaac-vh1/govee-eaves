"""Animated effects for streaming mode. Pure Python, no Home Assistant imports.

Each effect is an endless iterator of frames: one list of ``count`` colors per step. The
device sends one frame per step, so speed is simply steps per second.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator, Sequence

from .protocol import RGB, clamp_rgb

OFF: RGB = (0, 0, 0)

CHASE = "chase"
TWINKLE = "twinkle"
COLOR_WIPE = "color_wipe"
CANDY_CANE = "candy_cane"

# Used when the call gives no colors / no block.
DEFAULT_COLORS: dict[str, list[RGB]] = {
    CHASE: [(255, 0, 0), (0, 255, 0)],
    TWINKLE: [(60, 35, 10), (255, 200, 120)],  # dim warm white, bright warm sparkles
    COLOR_WIPE: [(255, 0, 0), (0, 255, 0), (255, 255, 255)],
    CANDY_CANE: [(255, 0, 0), (255, 255, 255)],
}
DEFAULT_BLOCK: dict[str, int] = {CHASE: 1, TWINKLE: 1, COLOR_WIPE: 1, CANDY_CANE: 3}

# Names in the main light's effect list.
LABELS: dict[str, str] = {
    CANDY_CANE: "Candy cane scroll",
    CHASE: "Chase",
    COLOR_WIPE: "Color wipe",
    TWINKLE: "Twinkle",
}

DEFAULT_INTERVAL = 0.2  # seconds per step when no speed is given

Frames = Iterator[list[RGB]]


def chase(colors: Sequence[RGB], count: int, block: int) -> Frames:
    """Groups of ``block`` lit bulbs with two groups' worth of dark between, moving along.
    Each group takes the next color in the list."""
    period = block * 3
    step = 0
    while True:
        frame = []
        for i in range(count):
            pos = i - step
            frame.append(colors[(pos // period) % len(colors)] if pos % period < block else OFF)
        yield frame
        step += 1


def candy_cane(colors: Sequence[RGB], count: int, block: int) -> Frames:
    """Stripes of ``block`` bulbs per color, scrolling one bulb per step."""
    step = 0
    while True:
        yield [colors[((i - step) // block) % len(colors)] for i in range(count)]
        step += 1


def color_wipe(colors: Sequence[RGB], count: int, block: int) -> Frames:
    """Fill the run ``block`` bulbs per step with each color in turn, over the previous one.
    A single color wipes on, then off."""
    palette = list(colors) if len(colors) > 1 else [colors[0], OFF]
    frame = [palette[-1]] * count
    while True:
        for color in palette:
            for start in range(0, count, block):
                frame[start:start + block] = [color] * len(frame[start:start + block])
                yield list(frame)


def twinkle(
    colors: Sequence[RGB], count: int, block: int, rng: random.Random | None = None
) -> Frames:
    """The first color as a background; bulbs flash to one of the other colors (white if
    there is only one) and fade back over a few steps. ``block`` bulbs flash together."""
    rng = rng or random.Random()
    base = colors[0]
    sparkles = list(colors[1:]) or [(255, 255, 255)]
    groups = (count + block - 1) // block
    level = [0.0] * groups
    sparkle = [sparkles[0]] * groups
    chance = 0.06  # per group per step
    while True:
        for g in range(groups):
            if level[g] > 0:
                level[g] = max(0.0, level[g] - 0.25)
            elif rng.random() < chance:
                level[g] = 1.0
                sparkle[g] = rng.choice(sparkles)
        frame = []
        for i in range(count):
            g = i // block
            mix = level[g]
            frame.append(
                clamp_rgb([round(b + (s - b) * mix) for b, s in zip(base, sparkle[g], strict=True)])
            )
        yield frame


EFFECTS: dict[str, Callable[..., Frames]] = {
    CHASE: chase,
    TWINKLE: twinkle,
    COLOR_WIPE: color_wipe,
    CANDY_CANE: candy_cane,
}


MAX_PREVIEW_STEPS = 600


def preview_steps(name: str, count: int, colors: int, block: int) -> int:
    """How many steps to show before the picture repeats, so a preview loops smoothly."""
    if name == CHASE:
        steps = block * 3 * colors
    elif name == CANDY_CANE:
        steps = block * colors
    elif name == COLOR_WIPE:
        steps = -(-count // block) * max(2, colors)
    else:  # twinkle never repeats
        steps = 200
    return min(steps, MAX_PREVIEW_STEPS)


def make_effect(
    name: str,
    count: int,
    colors: Sequence[RGB] | None = None,
    block: int | None = None,
    reverse: bool = False,
) -> Frames:
    """Frames for an effect by name, with its default colors and block when not given."""
    if name not in EFFECTS:
        raise ValueError(f"unknown effect {name!r}; choose from {', '.join(EFFECTS)}")
    if count < 1:
        raise ValueError("an effect needs at least one bulb")
    palette = [clamp_rgb(c) for c in (colors or DEFAULT_COLORS[name])]
    frames = EFFECTS[name](palette, count, max(1, block or DEFAULT_BLOCK[name]))
    if reverse:
        return (frame[::-1] for frame in frames)
    return frames
