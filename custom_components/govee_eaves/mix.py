"""Several looks at once on different bulbs. Pure Python, no Home Assistant imports.

A mix is a list of layers, painted in order: ``{"bulbs": [1, 2], "look": {...}}``. A look is
``{"type": "off"}``, ``{"type": "color", "rgb": [r, g, b]}`` or
``{"type": "effect", "effect": "<name of an animation>"}``. Bulbs without a layer are off.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from . import effects
from .protocol import RGB, clamp_rgb

Layer = dict[str, Any]
OFF: RGB = (0, 0, 0)
KEYS = {label: key for key, label in effects.LABELS.items()}


def layer(bulbs: Iterable[int], look: dict[str, Any]) -> Layer:
    """With only what matters about the look. Raises ValueError for an unknown animation."""
    kind = look["type"]
    if kind == "color":
        kept: dict[str, Any] = {"type": kind, "rgb": list(clamp_rgb(look["rgb"]))}
    elif kind == "effect":
        if look["effect"] not in KEYS:
            raise ValueError(f"{look['effect']!r} can't be shown on part of the lights")
        kept = {"type": kind, "effect": look["effect"]}
    else:
        kept = {"type": "off"}
    return {"bulbs": list(bulbs), "look": kept}


def tidy(layers: Sequence[Layer], count: int) -> list[Layer]:
    """Without bulbs that don't exist and without layers that are completely painted over."""
    covered: set[int] = set()
    kept = []
    for item in reversed(layers):
        bulbs = [b for b in item["bulbs"] if 1 <= b <= count]
        visible = [b for b in bulbs if b not in covered]
        if not visible:
            continue
        # An animation keeps its full length, so it runs on behind what covers it.
        moving = item["look"]["type"] == "effect"
        kept.append({"bulbs": bulbs if moving else visible, "look": item["look"]})
        covered.update(bulbs)
    return kept[::-1]


def moves(layers: Sequence[Layer]) -> bool:
    return any(item["look"]["type"] == "effect" for item in layers)


def frames(layers: Sequence[Layer], count: int) -> effects.Frames:
    """Endless frames of the whole run."""
    running = [
        effects.make_effect(KEYS[item["look"]["effect"]], len(item["bulbs"]))
        if item["look"]["type"] == "effect"
        else None
        for item in layers
    ]
    while True:
        frame = [OFF] * count
        for item, steps in zip(layers, running, strict=True):
            bulbs = item["bulbs"]
            if steps:
                colors: Sequence[RGB] = next(steps)
            else:
                colors = [tuple(item["look"].get("rgb", OFF))] * len(bulbs)
            for bulb, color in zip(bulbs, colors, strict=True):
                frame[bulb - 1] = color
        yield frame


def as_segments(frame: Sequence[RGB], segments: int) -> dict[int, RGB] | None:
    """Colors per segment if no segment needs more than one, else None. The lights keep
    segment colors by themselves, so that is the better way when it's possible."""
    colors: dict[int, RGB] = {}
    for i, color in enumerate(frame):
        if colors.setdefault(i * segments // len(frame) + 1, color) != color:
            return None
    return colors if len(colors) == segments else None
