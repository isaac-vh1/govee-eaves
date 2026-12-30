"""Several looks at once on different bulbs. Pure Python, no Home Assistant imports.

A mix is a list of layers, painted in order: ``{"bulbs": [1, 2], "look": {...}}``. A look is
``{"type": "off"}``, ``{"type": "color", "rgb": [r, g, b]}`` or
``{"type": "effect", "effect": "<name of an animation>"}``. One of the user's own effects also
carries what it is, under ``own``. Bulbs without a layer are off.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import effects, own
from .protocol import RGB, clamp_rgb

Layer = dict[str, Any]
OFF: RGB = (0, 0, 0)
KEYS = {label: key for key, label in effects.LABELS.items()}


def layer(
    bulbs: Iterable[int], look: dict[str, Any], mine: Mapping[str, own.Effect] | None = None
) -> Layer:
    """With only what matters about the look. Raises ValueError for an unknown animation."""
    kind = look["type"]
    if kind == "color":
        kept: dict[str, Any] = {"type": kind, "rgb": list(clamp_rgb(look["rgb"]))}
    elif kind == "effect":
        kept = {"type": kind, "effect": look["effect"]}
        if design := (mine or {}).get(look["effect"]):
            kept["own"] = design
        elif look["effect"] not in KEYS:
            raise ValueError(f"{look['effect']!r} can't be shown on part of the lights")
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


def _moves(look: dict[str, Any]) -> bool:
    return look["type"] == "effect" and ("own" not in look or own.moves(look["own"]))


def moves(layers: Sequence[Layer]) -> bool:
    return any(_moves(item["look"]) for item in layers)


def interval(layers: Sequence[Layer]) -> float:
    """Seconds per frame: own effects are drawn more often, so they move smoothly."""
    mine = any("own" in item["look"] and _moves(item["look"]) for item in layers)
    return own.INTERVAL if mine else effects.DEFAULT_INTERVAL


def _colors(item: Layer, every: int, seconds: float, total: int) -> Callable[[int], Sequence[RGB]]:
    """What a layer shows at each frame, asked for in order."""
    look, count = item["look"], len(item["bulbs"])
    if look["type"] != "effect":
        plain: list[RGB] = [tuple(look.get("rgb", OFF))] * count  # type: ignore[list-item]
        return lambda _step: plain
    if "own" in look and look["own"]["kind"] == own.TIMELINE:
        # It says what each bulb of the house does. On a part, those bulbs do just that.
        whole = own.drawing(look["own"], total)

        def pick(step: int) -> Sequence[RGB]:
            frame = whole(step * seconds)
            return [frame[bulb - 1] for bulb in item["bulbs"]]

        return pick
    if "own" in look:
        draw = own.drawing(look["own"], count)
        return lambda step: draw(step * seconds)
    steps = effects.make_effect(KEYS[look["effect"]], count)
    shown: Sequence[RGB] = []

    def advance(step: int) -> Sequence[RGB]:
        nonlocal shown
        if step % every == 0:
            shown = next(steps)
        return shown

    return advance


def frames(
    layers: Sequence[Layer], count: int, seconds: float | None = None
) -> effects.Frames:
    """Endless frames of the whole run, one per ``seconds``."""
    seconds = seconds or interval(layers)
    every = max(1, round(effects.DEFAULT_INTERVAL / seconds))
    running = [_colors(item, every, seconds, count) for item in layers]
    step = 0
    while True:
        frame = [OFF] * count
        for item, colors in zip(layers, running, strict=True):
            for bulb, color in zip(item["bulbs"], colors(step), strict=True):
                frame[bulb - 1] = color
        yield frame
        step += 1


def as_segments(frame: Sequence[RGB], segments: int) -> dict[int, RGB] | None:
    """Colors per segment if no segment needs more than one, else None. The lights keep
    segment colors by themselves, so that is the better way when it's possible."""
    colors: dict[int, RGB] = {}
    for i, color in enumerate(frame):
        if colors.setdefault(i * segments // len(frame) + 1, color) != color:
            return None
    return colors if len(colors) == segments else None
