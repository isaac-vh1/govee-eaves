"""The user's own effects. A basic one is a pattern of colors, a movement and optional
sparkles. A timed one ("timeline") is a list of steps, each with its own length and its own
colors and patterns on any bulbs.

An effect is drawn from the time alone, so it looks the same at every frame rate and several
can run next to each other at their own speeds.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable
from typing import Any

import voluptuous as vol

from .groups import MAX_BULBS
from .protocol import RGB

Effect = dict[str, Any]
Draw = Callable[[float], list[RGB]]

OFF: RGB = (0, 0, 0)
INTERVAL = 0.1  # seconds per frame
KINDS = ("still", "scroll", "wipe", "twinkle", "fade", "breathe")
DIRECTIONS = ("forward", "back", "out", "in", "bounce")
# Bulbs per second for speeds 1 to 10.
RATES = (0.5, 1, 1.5, 2.5, 4, 5, 7, 10, 14, 20)
SPARKLE_TIME = 0.6  # seconds one sparkle lasts
MAX_PREVIEW = 600  # frames

TIMELINE = "timeline"
ENDS = ("repeat", "hold", "off")  # after the last step: start again, keep it, or go dark

BASIC_SCHEMA = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Required("kind"): vol.In(KINDS),
        vol.Required("colors"): vol.All(
            [vol.All([vol.All(int, vol.Range(min=0, max=255))], vol.Length(min=3, max=3))],
            vol.Length(min=1, max=12),
        ),
        vol.Optional("width", default=3): vol.All(int, vol.Range(min=1, max=60)),
        vol.Optional("gap", default=0): vol.All(int, vol.Range(min=0, max=60)),
        vol.Optional("speed", default=5): vol.All(int, vol.Range(min=1, max=10)),
        vol.Optional("direction", default="forward"): vol.In(DIRECTIONS),
        vol.Optional("soft", default=False): bool,
        vol.Optional("sparkle", default=0): vol.All(int, vol.Range(min=0, max=100)),
    }
)


def _tenths(value: float) -> float:
    return round(value, 1)


def _fades_in_time(step: dict[str, Any]) -> dict[str, Any]:
    return {**step, "fade": min(step["fade"], step["seconds"])}


_RGB = vol.All([vol.All(int, vol.Range(min=0, max=255))], vol.Length(min=3, max=3))
_STEP_LOOK = vol.Any(
    vol.Schema({vol.Required("type"): "off"}),
    vol.Schema({vol.Required("type"): "color", vol.Required("rgb"): _RGB}),
    # A copy of a basic effect, so changing or deleting that one later changes nothing here.
    vol.Schema({vol.Required("type"): "pattern", vol.Required("design"): BASIC_SCHEMA}),
)
TIMELINE_SCHEMA = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Required("kind"): TIMELINE,
        vol.Optional("end", default="repeat"): vol.In(ENDS),
        vol.Required("steps"): vol.All(
            [
                vol.All(
                    {
                        vol.Required("seconds"): vol.All(
                            vol.Coerce(float), vol.Range(min=0.1, max=3600), _tenths
                        ),
                        # Seconds to go over from the step before, at the start of this one.
                        vol.Optional("fade", default=0.0): vol.All(
                            vol.Coerce(float), vol.Range(min=0, max=3600), _tenths
                        ),
                        # Painted in order. Bulbs without a layer are off.
                        vol.Required("layers"): vol.All(
                            [
                                {
                                    vol.Required("bulbs"): vol.All(
                                        [vol.All(int, vol.Range(min=1, max=MAX_BULBS))],
                                        vol.Length(min=1, max=MAX_BULBS),
                                    ),
                                    vol.Required("look"): _STEP_LOOK,
                                }
                            ],
                            vol.Length(max=MAX_BULBS),
                        ),
                    },
                    _fades_in_time,
                )
            ],
            vol.Length(min=1, max=200),
        ),
    }
)


def EFFECT_SCHEMA(value: Any) -> Effect:  # noqa: N802 - used like the schemas above
    """Checks an own effect of either sort."""
    timed = isinstance(value, dict) and value.get("kind") == TIMELINE
    return (TIMELINE_SCHEMA if timed else BASIC_SCHEMA)(value)


def _blend(a: RGB, b: RGB, share: float) -> RGB:
    return tuple(round(x + (y - x) * share) for x, y in zip(a, b, strict=True))  # type: ignore[return-value]


def _chance(bulb: int, turn: int) -> float:
    """0 to 1, random-looking but always the same for a bulb and turn."""
    n = (bulb * 374761393 + turn * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 0x1000000


def colors(effect: Effect) -> list[RGB]:
    """A few of its colors, for a small sample."""
    if effect["kind"] != TIMELINE:
        return effect["colors"][:4]
    found: dict[RGB, None] = {}
    for step in effect["steps"]:
        for item in step["layers"]:
            look = item["look"]
            shown = look["design"]["colors"] if look["type"] == "pattern" else [look.get("rgb", OFF)]
            found.update(dict.fromkeys(tuple(c) for c in shown if any(c)))
    return list(found)[:4]


def moves(effect: Effect) -> bool:
    if effect["kind"] == TIMELINE:
        steps = effect["steps"]
        return len(steps) > 1 or effect["end"] == "off" or steps[0]["fade"] > 0 or any(
            item["look"]["type"] == "pattern" and moves(item["look"]["design"])
            for item in steps[0]["layers"]
        )
    if effect["kind"] == "twinkle":
        return True
    if effect["sparkle"]:
        return True
    return effect["kind"] != "still"


def _loop(effect: Effect, count: int) -> float:
    """Seconds until the movement repeats."""
    rate, colors = RATES[effect["speed"] - 1], len(effect["colors"])
    kind = effect["kind"]
    if kind == "scroll":
        if effect["direction"] == "bounce":
            return max(1, 2 * (count - effect["width"])) / rate
        return colors * (effect["width"] + effect["gap"]) / rate
    if kind == "wipe":
        return max(2, colors) * _length(effect, count) / (2 * rate)
    if kind == "fade":
        return max(2, colors) * 10 / rate
    if kind == "breathe":
        return 10 / rate
    return 10.0  # still or twinkle


def _length(effect: Effect, count: int) -> int:
    """How many steps the pattern has to go: half when it goes from or to the middle."""
    return -(-count // 2) if effect["direction"] in ("out", "in") else count


def _place(effect: Effect, bulb: int, count: int) -> int:
    """Where a bulb is on the way the pattern goes."""
    direction = effect["direction"]
    if direction == "back":
        return count - 1 - bulb
    if direction in ("out", "in"):
        from_end = min(bulb, count - 1 - bulb)
        return from_end if direction == "in" else _length(effect, count) - 1 - from_end
    return bulb


def _pattern(effect: Effect, colors: list[RGB], at: float) -> RGB:
    """The color at a place in the endlessly repeating pattern."""
    width, gap = effect["width"], effect["gap"]
    if effect["soft"] and not gap:
        x = at / width
        first = math.floor(x)
        return _blend(
            colors[first % len(colors)], colors[(first + 1) % len(colors)], x - first
        )
    block, inside = divmod(at, width + gap)
    if inside >= width:
        return OFF
    color = colors[int(block) % len(colors)]
    # A bright head with a fading tail behind it.
    return _blend(OFF, color, min(1.0, (inside + 1) / width)) if effect["soft"] else color


def _scroll(effect: Effect, colors: list[RGB], count: int) -> Draw:
    rate = RATES[effect["speed"] - 1]
    places = [_place(effect, bulb, count) for bulb in range(count)]
    bounce = effect["direction"] == "bounce"
    room = max(0, count - effect["width"])

    def draw(time: float) -> list[RGB]:
        moved = time * rate
        if bounce:
            # One block going from end to end, changing color at every turn.
            turn, along = divmod(moved, room or 1)
            at = along if turn % 2 == 0 else room - along
            at = at if effect["soft"] else math.floor(at + 1e-6)
            color = colors[int(turn) % len(colors)]
            frame = []
            for bulb in range(count):
                inside = bulb - at
                lit = 0 <= inside < effect["width"] and (room or turn >= 0)
                if lit and effect["soft"]:
                    ahead = inside if turn % 2 == 0 else effect["width"] - 1 - inside
                    share = min(1.0, max(0.0, (ahead + 1) / effect["width"]))
                    frame.append(_blend(OFF, color, share))
                else:
                    frame.append(color if lit else OFF)
            return frame
        if not effect["soft"]:
            moved = math.floor(moved + 1e-6)
        return [_pattern(effect, colors, place - moved) for place in places]

    return draw


def _wipe(effect: Effect, colors: list[RGB], count: int) -> Draw:
    palette = colors if len(colors) > 1 else [*colors, OFF]
    rate, length = 2 * RATES[effect["speed"] - 1], _length(effect, count)
    places = [_place(effect, bulb, count) for bulb in range(count)]

    def draw(time: float) -> list[RGB]:
        step = math.floor(time * rate + 1e-6)
        now, filled = palette[step // length % len(palette)], step % length
        before = palette[(step // length - 1) % len(palette)]
        return [now if place <= filled else before for place in places]

    return draw


def _twinkle(effect: Effect, colors: list[RGB], count: int) -> Draw:
    base, flashes = colors[0], colors[1:] or [(255, 255, 255)]
    period = 6 / RATES[effect["speed"] - 1]

    def draw(time: float) -> list[RGB]:
        frame = []
        for bulb in range(count):
            turn, inside = divmod(time / period + _chance(bulb, 9973), 1.0)
            dice = _chance(bulb, int(turn))
            if dice > 0.45:
                frame.append(base)
                continue
            flash = flashes[int(dice / 0.45 * len(flashes)) % len(flashes)]
            frame.append(_blend(base, flash, math.sin(math.pi * inside)))
        return frame

    return draw


def _fade(effect: Effect, colors: list[RGB], count: int) -> Draw:
    palette = colors if len(colors) > 1 else [*colors, OFF]
    rate = RATES[effect["speed"] - 1] / 10

    def draw(time: float) -> list[RGB]:
        first = math.floor(time * rate)
        share = time * rate - first
        now, following = palette[first % len(palette)], palette[(first + 1) % len(palette)]
        return [_blend(now, following, (1 - math.cos(math.pi * share)) / 2)] * count

    return draw


def _breathe(effect: Effect, colors: list[RGB], count: int) -> Draw:
    still = [_pattern(effect, colors, bulb) for bulb in range(count)]
    rate = RATES[effect["speed"] - 1] / 10

    def draw(time: float) -> list[RGB]:
        level = 0.55 + 0.45 * math.cos(2 * math.pi * time * rate)
        return [_blend(OFF, color, level) for color in still]

    return draw


def _timeline(effect: Effect, count: int) -> Draw:
    """Times are whole milliseconds, so a step begins exactly when it should."""
    steps, starts = effect["steps"], [0]
    for step in steps:
        starts.append(starts[-1] + round(step["seconds"] * 1000))
    total, repeat = starts[-1], effect["end"] == "repeat"
    pictures: list[list[tuple[dict[str, Any], Draw, int]]] = []
    for i, step in enumerate(steps):
        before = pictures[-1] if pictures else []
        picture = []
        for item in step["layers"]:
            look, bulbs = item["look"], len(item["bulbs"])
            if look["type"] == "pattern":
                paint = drawing(look["design"], bulbs)
            else:
                plain = [tuple(look.get("rgb", OFF))] * bulbs
                paint = lambda _time, plain=plain: plain  # noqa: E731
            # The same pattern on the same bulbs as in the step before runs on.
            begun = next((start for old, _, start in before if old == item), starts[i])
            picture.append((item, paint, begun))
        pictures.append(picture)

    def picture_at(step: int, now: int) -> list[RGB]:
        frame = [OFF] * count
        for item, paint, begun in pictures[step]:
            for bulb, color in zip(item["bulbs"], paint((now - begun) / 1000), strict=True):
                if bulb <= count:
                    frame[bulb - 1] = color
        return frame

    def draw(time: float) -> list[RGB]:
        now = round(time * 1000)
        if repeat:
            now %= total
        elif now >= total and effect["end"] == "off":
            return [OFF] * count
        step = min(bisect_right(starts, now), len(steps)) - 1
        frame, inside = picture_at(step, now), now - starts[step]
        fade = round(steps[step]["fade"] * 1000)
        if inside >= fade:
            return frame
        if step:
            old = picture_at(step - 1, now)
        else:
            old = picture_at(len(steps) - 1, total + inside) if repeat else [OFF] * count
        return [_blend(a, b, inside / fade) for a, b in zip(old, frame, strict=True)]

    return draw


def drawing(effect: Effect, count: int) -> Draw:
    """A function that gives the colors of ``count`` bulbs at a time in seconds."""
    if effect["kind"] == TIMELINE:
        return _timeline(effect, count)
    colors: list[RGB] = [tuple(color) for color in effect["colors"]]  # type: ignore[misc]
    kind = effect["kind"]
    if kind == "still":
        pattern = [_pattern(effect, colors, bulb) for bulb in range(count)]

        def draw(_time: float) -> list[RGB]:
            return list(pattern)
    else:
        make = {
            "scroll": _scroll, "wipe": _wipe, "twinkle": _twinkle, "fade": _fade,
            "breathe": _breathe,
        }[kind]
        draw = make(effect, colors, count)
    if kind == "twinkle" or not effect["sparkle"]:
        return draw
    share = effect["sparkle"] / 250

    def sparkling(time: float) -> list[RGB]:
        frame = draw(time)
        for bulb in range(count):
            turn, inside = divmod(time / SPARKLE_TIME + _chance(bulb, 7919), 1.0)
            if _chance(bulb + 977, int(turn)) < share:
                frame[bulb] = _blend((255, 255, 255), frame[bulb], inside)
        return frame

    return sparkling


def preview(effect: Effect, count: int) -> tuple[float, list[list[RGB]]]:
    """(seconds per frame, frames) that can be repeated smoothly."""
    draw = drawing(effect, count)
    if not moves(effect):
        return 1.0, [draw(0)]
    loop = _loop(effect, count)
    if effect["sparkle"]:
        loop *= max(1, round(10 / loop))
    steps = min(MAX_PREVIEW, max(1, round(loop / INTERVAL)))
    # A long loop is cut off rather than slowed down.
    interval = loop / steps if loop <= MAX_PREVIEW * INTERVAL else INTERVAL
    return interval, [draw(step * interval) for step in range(steps)]
