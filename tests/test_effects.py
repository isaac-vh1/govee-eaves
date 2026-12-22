"""Effect frames (pure Python) and the stream_effect service."""

from __future__ import annotations

import asyncio
import random
from itertools import islice

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.govee_eaves import effects, protocol
from custom_components.govee_eaves.const import DOMAIN

from .test_integration import device_id, setup

R, G, W, O = (255, 0, 0), (0, 255, 0), (255, 255, 255), (0, 0, 0)


def take(frames, n):
    return list(islice(frames, n))


def test_candy_cane_scrolls() -> None:
    first, second = take(effects.make_effect("candy_cane", 6, [R, W], block=2), 2)
    assert first == [R, R, W, W, R, R]
    assert second == [W, R, R, W, W, R]  # moved one bulb towards the end


def test_reverse() -> None:
    first, second = take(effects.make_effect("candy_cane", 6, [R, W], 2, reverse=True), 2)
    assert first == [R, R, W, W, R, R]
    assert second == [R, W, W, R, R, W]


def test_chase_groups_and_gaps() -> None:
    first, second = take(effects.make_effect("chase", 7, [R, G], block=1), 2)
    assert first == [R, O, O, G, O, O, R]
    assert second == [O, R, O, O, G, O, O]


def test_color_wipe_fills_then_next_color() -> None:
    frames = take(effects.make_effect("color_wipe", 3, [R, G]), 6)
    assert frames == [
        [R, G, G], [R, R, G], [R, R, R],
        [G, R, R], [G, G, R], [G, G, G],
    ]


def test_color_wipe_one_color_wipes_off() -> None:
    frames = take(effects.make_effect("color_wipe", 2, [R], block=2), 2)
    assert frames == [[R, R], [O, O]]


def test_twinkle_flashes_and_fades() -> None:
    base, spark = (10, 10, 10), (250, 250, 250)
    frames = take(effects.twinkle([base, spark], 50, 1, rng=random.Random(1)), 40)
    assert frames[0] != [base] * 50 or frames[1] != [base] * 50, "some bulb flashes"
    # A bulb that is fully lit fades back down step by step.
    step = next(i for i, f in enumerate(frames) if spark in f)
    bulb = frames[step].index(spark)
    levels = [frames[step + k][bulb][0] for k in range(5)]
    assert levels == sorted(levels, reverse=True)
    assert levels[-1] == base[0]
    for frame in frames:
        assert len(frame) == 50
        assert all(base[0] <= c[0] <= spark[0] for c in frame)


def test_defaults_and_errors() -> None:
    frame = next(effects.make_effect("candy_cane", 6))
    assert frame == [R, R, R, W, W, W]
    with pytest.raises(ValueError, match="unknown effect"):
        effects.make_effect("disco", 6)


# --- service --------------------------------------------------------------------------------


async def test_effect_service_runs_and_stops(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=6)
    dev = device_id(hass, entry)
    device = entry.runtime_data
    await hass.services.async_call(
        DOMAIN, "stream_effect",
        {"device_id": dev, "effect": "candy_cane", "colors": ["red", "white"], "block": 2,
         "speed": 20},
        blocking=True,
    )
    assert device.effect == "candy_cane"
    await asyncio.sleep(0.35)
    sent = controller.razer_packets()
    assert sent[:3] == [protocol.RAZER_ON] * 3
    expected = [protocol.razer_frame(f) for f in take(effects.make_effect("candy_cane", 6, [R, W], 2), 4)]
    assert sent[3:7] == expected, "one frame per step, in order"

    # A new effect replaces the old one. It asks for streaming mode again, in case the lights
    # left it.
    controller.clear()
    await hass.services.async_call(
        DOMAIN, "stream_effect", {"device_id": dev, "effect": "chase", "speed": 20}, blocking=True
    )
    assert device.effect == "chase"
    assert protocol.RAZER_ON in controller.razer_packets()
    assert protocol.RAZER_OFF not in controller.razer_packets()

    await hass.services.async_call(DOMAIN, "stream_stop", {"device_id": dev}, blocking=True)
    assert device.effect is None
    assert not device.streaming
    controller.clear()
    await asyncio.sleep(0.2)
    assert controller.razer_packets() == [], "no frames after stop"


async def test_segment_change_stops_effect(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=6)
    dev = device_id(hass, entry)
    await hass.services.async_call(
        DOMAIN, "stream_effect", {"device_id": dev, "effect": "twinkle", "speed": 20},
        blocking=True,
    )
    await hass.services.async_call(
        DOMAIN, "set_segments", {"device_id": dev, "segments": "1", "rgb_color": "red"},
        blocking=True,
    )
    assert entry.runtime_data.effect is None
    controller.clear()
    await asyncio.sleep(0.2)
    assert controller.razer_packets() == []


async def test_effect_on_unload(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=6)
    device = entry.runtime_data
    await hass.services.async_call(
        DOMAIN, "stream_effect",
        {"device_id": device_id(hass, entry), "effect": "color_wipe"}, blocking=True,
    )
    task = device._effect_task
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert device.effect is None
    assert task.done()


async def test_effect_needs_light_count(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=0)
    with pytest.raises(HomeAssistantError, match="number of lights"):
        await hass.services.async_call(
            DOMAIN, "stream_effect",
            {"device_id": device_id(hass, entry), "effect": "chase"}, blocking=True,
        )
