"""The user's own effects: drawing them, saving them, and using them everywhere."""

from __future__ import annotations

import asyncio

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from custom_components.govee_eaves import mix, own
from custom_components.govee_eaves.const import DOMAIN
from custom_components.govee_eaves.panel import CALENDARS

from .test_groups import paint
from .test_main_light import MAIN, setup, turn
from .test_panel import ask

R, G, B, W, OFF = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (0, 0, 0)


def make(kind="scroll", colors=(R, G), name="Mine", **more):
    return own.EFFECT_SCHEMA(
        {"id": "e1", "name": name, "kind": kind, "colors": [list(c) for c in colors], **more}
    )


def test_pattern_and_directions() -> None:
    still = own.drawing(make("still", width=2, gap=1), 7)
    assert still(0) == still(5) == [R, R, OFF, G, G, OFF, R]
    one = {"width": 1, "gap": 3, "speed": 2}  # one bulb per second
    for direction, frames in {
        "forward": [[R, OFF, OFF], [OFF, R, OFF], [OFF, OFF, R]],
        "back": [[OFF, OFF, R], [OFF, R, OFF], [R, OFF, OFF]],
    }.items():
        draw = own.drawing(make(colors=[R], direction=direction, **one), 3)
        assert [draw(t) for t in (0, 1, 2)] == frames, direction
    out = own.drawing(make(colors=[R], direction="out", **one), 6)
    assert [out(0), out(2)] == [[OFF, OFF, R, R, OFF, OFF], [R, OFF, OFF, OFF, OFF, R]]
    inward = own.drawing(make(colors=[R], direction="in", **one), 6)
    assert inward(0) == out(2)
    bounce = own.drawing(make(direction="bounce", width=1, speed=2), 3)
    assert [bounce(t) for t in range(5)] == [
        [R, OFF, OFF], [OFF, R, OFF], [OFF, OFF, G], [OFF, G, OFF], [R, OFF, OFF],
    ]


def test_other_movements() -> None:
    wipe = own.drawing(make("wipe", speed=2), 4)  # two bulbs per second
    assert [wipe(0), wipe(1), wipe(2)] == [[R, G, G, G], [R, R, R, G], [G, R, R, R]]
    fade = own.drawing(make("fade", speed=8), 2)  # one color per second
    assert [fade(0), fade(1)] == [[R, R], [G, G]]
    assert fade(0.5)[0] == pytest.approx((128, 128, 0), abs=1)
    breathe = own.drawing(make("breathe", colors=[R], speed=8), 1)
    assert breathe(0) == [R]
    assert breathe(0.5)[0][0] < 40
    soft = own.drawing(make("still", width=2, soft=True), 4)
    assert soft(0) == [R, (128, 128, 0), G, (128, 128, 0)]
    comet = own.drawing(make("still", colors=[R], width=3, gap=3, soft=True), 4)(0)
    assert [c[0] for c in comet] == [85, 170, 255, 0]
    twinkle = own.drawing(make("twinkle", colors=[B, W]), 60)
    assert len({tuple(twinkle(t)) for t in (0, 0.5, 1)}) == 3
    sparkle = own.drawing(make("still", colors=[R], sparkle=100), 60)(1)
    assert 5 < sum(c != R for c in sparkle) < 50


@pytest.mark.parametrize("kind", own.KINDS)
@pytest.mark.parametrize("direction", own.DIRECTIONS)
@pytest.mark.parametrize("count", [1, 2, 72, 255])
def test_every_choice_gives_valid_frames(kind, direction, count) -> None:
    for more in ({}, {"soft": True, "gap": 60, "width": 60, "sparkle": 50}):
        for speed in (1, 10):
            interval, frames = own.preview(
                make(kind, direction=direction, speed=speed, **more), count
            )
            assert 0.05 <= interval <= 1
            assert 1 <= len(frames) <= own.MAX_PREVIEW
            for frame in frames[:: max(1, len(frames) // 8)]:
                assert len(frame) == count
                assert all(0 <= v <= 255 and type(v) is int for c in frame for v in c)


def test_a_preview_repeats_smoothly() -> None:
    effect = make(width=3, speed=7)
    interval, frames = own.preview(effect, 20)
    assert own.drawing(effect, 20)(interval * len(frames)) == frames[0]


def test_next_to_a_built_in_animation() -> None:
    """Each keeps its own speed."""
    layers = [
        mix.layer([1, 2, 3], {"type": "effect", "effect": "Chase"}),
        mix.layer([4, 5, 6], {"type": "effect", "effect": "Mine"},
                  {"Mine": make(colors=[B], width=1, gap=2, speed=8)}),
    ]
    assert mix.interval(layers) == 0.1
    steps = mix.frames(layers, 6)
    frames = [next(steps) for _ in range(4)]
    assert [f[:3].index(R) for f in frames] == [0, 0, 1, 1]
    assert [f[3:].index(B) for f in frames] == [0, 1, 2, 0]


async def save(client, entry, effect):
    return await ask(client, "save_effect", entry_id=entry.entry_id, effect=effect)


async def test_use_everywhere(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client, device = await hass_ws_client(hass), entry.runtime_data
    effect = make("still", width=1)
    assert (await save(client, entry, effect))["success"]
    (light,) = (await ask(client, "list"))["result"]
    assert light["own"] == [effect]
    assert "Mine" in light["animations"]
    assert "Mine" in hass.states.get(MAIN).attributes["effect_list"]

    await turn(hass, "turn_on", effect="Mine")
    assert device.bulb_colors() == [R, G] * 3
    assert hass.states.get(MAIN).attributes["effect"] == "Mine"

    # A change shows right away, and the name changes everywhere.
    rule = {"id": "r", "name": "Night", "look": {"type": "effect", "effect": "Mine"}}
    rules = await ask(client, "save_rules", entry_id=entry.entry_id, rules=[rule])
    assert rules["success"], rules
    await ask(client, "save_favorites", entry_id=entry.entry_id, favorites=["Mine", "Chase"])
    changed = {**effect, "name": "Ours", "colors": [list(B)]}
    answer = await save(client, entry, changed)
    assert answer["result"] == {"favorites": ["Ours", "Chase"], "collections": []}
    assert device.bulb_colors() == [B] * 6
    assert hass.states.get(MAIN).attributes["effect"] == "Ours"
    calendar = hass.data[CALENDARS][entry.entry_id]
    assert calendar.uses("Ours") == ["Night"]

    # Still there after a restart, on part of the lights and by name in an automation.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    device = entry.runtime_data
    assert device.bulb_colors() == [B] * 6
    lights = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id
    await turn(hass, "turn_on", rgb_color=[255, 0, 0])
    data = {"device_id": lights, "lights": "1-2", "effect": "ours"}
    await hass.services.async_call(DOMAIN, "set_lights", data, blocking=True)
    assert device.bulb_colors() == [B, B, R, R, R, R]
    with pytest.raises(ServiceValidationError, match="Ours"):
        await hass.services.async_call(
            DOMAIN, "set_lights", {**data, "effect": "nope"}, blocking=True
        )

    # Not deleted while the calendar needs it.
    delete = {"entry_id": entry.entry_id, "effect_id": "e1"}
    assert "Night" in (await ask(client, "delete_effect", **delete))["error"]["message"]
    await ask(client, "save_rules", entry_id=entry.entry_id, rules=[])
    assert (await ask(client, "delete_effect", **delete))["result"]["favorites"] == ["Chase"]
    assert "Ours" not in device.animations


async def test_names_and_preview(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    for name in ("Chase", "chase", "Rainbow", "Off"):
        assert "taken" in (await save(client, entry, make(name=name)))["error"]["message"]
    await save(client, entry, make())
    assert not (await save(client, entry, {**make(), "id": "e2"}))["success"]
    design = make("still", width=1)
    answer = await ask(client, "preview", entry_id=entry.entry_id, design=design, count=2)
    assert answer["result"] == {"interval": 1.0, "frames": [["ff0000", "00ff00"]]}
    saved = await ask(client, "preview", entry_id=entry.entry_id, effect="Mine")
    assert len(saved["result"]["frames"]) > 5


async def test_a_moving_effect_streams(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client, device = await hass_ws_client(hass), entry.runtime_data
    await save(client, entry, make(width=1, speed=10))
    await turn(hass, "turn_on", effect="Mine")
    assert hass.states.get(MAIN).attributes["effect"] == "Mine"
    controller.clear()
    await asyncio.sleep(0.55)
    assert 3 <= len(controller.razer_packets()) <= 8
    await paint(client, entry, [1], {"type": "off"})
    assert device.mixed
    assert hass.states.get(MAIN).attributes["effect"] == "off"


async def test_effect_groups(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    await save(client, entry, make())

    async def store(*groups):
        return await ask(
            client, "save_collections", entry_id=entry.entry_id, collections=list(groups)
        )

    async def listed():
        return (await ask(client, "list"))["result"][0]["collections"]

    game = {"id": "g", "name": "Game day", "effects": ["Mine", "Chase"]}
    assert (await store(game))["success"]
    assert await listed() == [{**game, "card": True}]
    assert not (await store(game, game))["success"]
    answer = await save(client, entry, make(name="Ours"))
    assert answer["result"]["collections"][0]["effects"] == ["Ours", "Chase"]
    await ask(client, "delete_effect", entry_id=entry.entry_id, effect_id="e1")
    assert (await listed())[0]["effects"] == ["Chase"]


# --- timed ones ------------------------------------------------------------------------------


def paint_step(seconds, *layers, fade=0):
    """One step: (bulbs, color or basic effect or None for off) for each layer."""
    looks = [
        {"type": "off"} if look is None
        else {"type": "pattern", "design": look} if isinstance(look, dict)
        else {"type": "color", "rgb": list(look)}
        for _, look in layers
    ]
    return {
        "seconds": seconds, "fade": fade,
        "layers": [
            {"bulbs": list(bulbs), "look": look}
            for (bulbs, _), look in zip(layers, looks, strict=True)
        ],
    }


def timed(*steps, end="repeat", name="Show"):
    return own.EFFECT_SCHEMA(
        {"id": "t1", "name": name, "kind": "timeline", "end": end, "steps": list(steps)}
    )


def test_each_bulb_changes_exactly_on_time():
    effect = timed(
        paint_step(0.3, ([1], R)),
        paint_step(1.2, ([1], G), ([3], B)),
        paint_step(0.5, ([2], W)),
    )
    draw = own.drawing(effect, 3)
    assert draw(0) == draw(0.299) == [R, OFF, OFF]
    assert draw(0.3) == draw(1.499) == [G, OFF, B]
    assert draw(1.5) == draw(1.999) == [OFF, W, OFF]
    assert draw(2.0) == draw(200.0) == [R, OFF, OFF], "and again"
    # Frame by frame, as it is sent: 3, 12 and 5 frames of a tenth of a second.
    steps = mix.frames([mix.layer([1, 2, 3], {"type": "effect", "effect": "Show"}, {"Show": effect})], 3)
    shown = [tuple(next(steps)) for _ in range(20)]
    assert [shown.count(tuple(draw(t))) for t in (0, 0.3, 1.5)] == [3, 12, 5]


def test_what_happens_after_the_last_step():
    steps = [paint_step(1, ([1], R)), paint_step(1, ([1], G))]
    assert own.drawing(timed(*steps), 1)(2.5) == [R]
    assert own.drawing(timed(*steps, end="hold"), 1)(99) == [G]
    assert own.drawing(timed(*steps, end="off"), 1)(1.9) == [G]
    assert own.drawing(timed(*steps, end="off"), 1)(2) == [OFF]


def test_steps_can_fade_in():
    steps = [paint_step(1, ([1], R), fade=0.5), paint_step(1, ([1], G), fade=1)]
    assert own.drawing(timed(*steps), 1)(1.5) == [(128, 128, 0)]
    # The first comes from the last one when it repeats, and otherwise from dark.
    assert own.drawing(timed(*steps), 1)(2.25) == own.drawing(timed(*steps), 1)(0.25)
    assert own.drawing(timed(*steps), 1)(0.25)[0][1] > 100
    assert own.drawing(timed(*steps, end="hold"), 1)(0.25) == [(128, 0, 0)]
    assert timed(paint_step(0.5, fade=3))["steps"][0]["fade"] == 0.5, "not longer than the step"


def test_patterns_in_steps():
    stripes = make(width=1, speed=2)  # one bulb per second
    same = ([1, 2], stripes)
    draw = own.drawing(timed(paint_step(1, same), paint_step(1, same, ([3], W)), end="hold"), 3)
    assert [draw(0), draw(1)] == [[R, G, OFF], [G, R, W]], "it runs on into the next step"
    other = own.drawing(timed(paint_step(1, ([1], R)), paint_step(1, same), end="hold"), 2)
    assert other(1) == [R, G], "and starts at its beginning otherwise"
    # Painted over in order.
    assert own.drawing(timed(paint_step(1, same, ([2], None))), 2)(0) == [R, OFF]


def test_timed_on_a_part_keeps_the_bulb_numbers():
    effect = timed(paint_step(1, ([1], R), ([5], G)), paint_step(1, ([5], B)))
    layers = [mix.layer([4, 5], {"type": "effect", "effect": "Show"}, {"Show": effect})]
    assert next(mix.frames(layers, 6)) == [OFF, OFF, OFF, OFF, G, OFF]
    # At the pace of lights that only take four pictures a second it keeps its time.
    steps = mix.frames(layers, 6, 0.25)
    assert [next(steps)[4] for _ in range(9)] == [G] * 4 + [B] * 4 + [G]


def test_timed_limits():
    for wrong in (
        timed_raw(steps=[]),
        timed_raw(steps=[paint_step(0)]),
        timed_raw(steps=[paint_step(1, ([0], R))]),
        timed_raw(steps=[paint_step(1, ([1], timed(paint_step(1))))]),
        timed_raw(end="explode"),
    ):
        with pytest.raises(vol.Invalid):
            own.EFFECT_SCHEMA(wrong)
    assert not own.moves(timed(paint_step(1, ([1], R))))
    assert own.moves(timed(paint_step(1, ([1], R)), end="off"))
    assert own.colors(timed(paint_step(1, ([1], R), ([2], None)), paint_step(1, ([1], B)))) == [R, B]


def timed_raw(**more):
    return {"id": "t", "name": "T", "kind": "timeline", "steps": [paint_step(1, ([1], R))], **more}


async def test_save_and_play_a_timed_one(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass, lights=6)
    client = await hass_ws_client(hass)
    effect = timed(paint_step(0.2, (range(1, 7), R)), paint_step(0.2, ([1, 2], G)), end="hold")
    assert (await save(client, entry, effect))["success"]
    shown = await ask(client, "preview", entry_id=entry.entry_id, effect="Show")
    assert shown["result"]["timeline"] == effect
    await turn(hass, "turn_on", effect="Show")
    await asyncio.sleep(0.8)
    assert entry.runtime_data.frame == [G, G, OFF, OFF, OFF, OFF]
    assert hass.states.get(MAIN).attributes["effect"] == "Show"
    await turn(hass, "turn_off")
