"""Several controllers on one house, controlled as one string."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_eaves.const import DOMAIN
from custom_components.govee_eaves.panel import HOUSES

from .test_main_light import setup, turn
from .test_panel import ask

R, G, B, OFF = (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)


async def second(hass: HomeAssistant, lights=4) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Garage", unique_id="127.0.0.2",
        data={"host": "127.0.0.1", "model": "H705E", "segments": 2, "lights": lights},
        options={"repeat": 1},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def join(client, main, other, on=True):
    return await ask(client, "save_joined", entry_id=main.entry_id, other=other.entry_id, join=on)


@pytest.fixture
async def both(hass: HomeAssistant, controller, hass_ws_client):
    main, other = await setup(hass), await second(hass)
    client = await hass_ws_client(hass)
    assert (await join(client, main, other))["success"]
    yield client, main, other
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        await entry.runtime_data.async_stream_stop()


async def test_one_house(hass: HomeAssistant, both) -> None:
    client, main, other = both
    first, garage = (await ask(client, "list"))["result"]
    assert (first["lights"], first["own_lights"], first["joined"]) == (10, 6, [other.entry_id])
    assert (garage["lights"], garage["joined_to"]) == (4, main.entry_id)
    assert [(p["type"], p["bulbs"]) for p in first["house"]["pieces"]] == [
        ("straight", 6), ("string", 0), ("straight", 4),
    ]
    assert first["house"]["pieces"][2]["at"]["up"] == 12
    parts = hass.data[HOUSES].parts(main.entry_id, 10)
    assert parts[f"string:joined-{other.entry_id}"] == ("Garage", [7, 8, 9, 10])
    # No circles, nothing twice.
    assert not (await join(client, other, main))["success"]
    assert not (await join(client, main, main))["success"]


async def test_colors_reach_the_right_string(hass: HomeAssistant, both) -> None:
    client, main, other = both
    one, two = main.runtime_data, other.runtime_data
    await turn(hass, "turn_on", rgb_color=list(R))
    assert set(one.segment_colors.values()) == set(two.segment_colors.values()) == {R}
    assert one.bulb_colors() == [R] * 10
    look = {"type": "color", "rgb": list(G)}
    answer = await ask(client, "paint", entry_id=main.entry_id, bulbs=[6, 7], look=look)
    assert answer["success"], answer
    assert one.bulb_colors() == [R] * 5 + [G, G] + [R] * 3
    assert two.frame == [G, R, R, R]
    await turn(hass, "turn_off")
    assert not one.power and not two.power
    assert not one.streaming and not two.streaming
    await turn(hass, "turn_on")
    assert two.frame == [G, R, R, R]
    await turn(hass, "turn_on", brightness=100)
    assert two.brightness == 100


async def test_an_effect_runs_on(hass: HomeAssistant, both) -> None:
    client, main, other = both
    one, two = main.runtime_data, other.runtime_data
    await turn(hass, "turn_on", effect="Chase")
    async with asyncio.timeout(5):
        while not any(two.frame or []):
            await asyncio.sleep(0.02)
        while two.frame[0] != R:
            await asyncio.sleep(0.02)
    assert len(one.frame) == 6 and len(two.frame) == 4
    assert one.bulb_colors()[6:] == two.frame
    # Used on its own meanwhile, the second string is left alone.
    await two.async_set_solid(B)
    await asyncio.sleep(0.5)
    assert two.bulb_colors() == [B] * 4 and one.effect


async def test_a_restarted_string_joins_in(hass: HomeAssistant, both) -> None:
    client, main, other = both
    await turn(hass, "turn_on", effect="Chase")
    assert await hass.config_entries.async_reload(other.entry_id)
    await hass.async_block_till_done()
    async with asyncio.timeout(5):
        while not other.runtime_data.streaming:
            await asyncio.sleep(0.02)
    # And one that is gone doesn't stop the others.
    assert await hass.config_entries.async_unload(other.entry_id)
    await turn(hass, "turn_on", rgb_color=list(B))
    assert main.runtime_data.bulb_colors() == [B] * 6 + [None] * 4


async def test_taking_it_out(hass: HomeAssistant, both) -> None:
    client, main, other = both
    group = {"id": "g", "name": "Ends", "bulbs": [1, 6, 7, 10], "parts": []}
    await ask(client, "save_groups", entry_id=main.entry_id, groups=[group])
    assert (await join(client, main, other, on=False))["success"]
    first, garage = (await ask(client, "list"))["result"]
    assert first["lights"] == 6 and first["joined"] == [] and garage["joined_to"] is None
    assert [(p["type"], p["bulbs"]) for p in first["house"]["pieces"]] == [("straight", 6)]
    assert first["groups"][0]["bulbs"] == [1, 6]


async def test_removing_the_joined_entry(hass: HomeAssistant, both) -> None:
    client, main, other = both
    await hass.config_entries.async_remove(other.entry_id)
    (first,) = (await ask(client, "list"))["result"]
    assert first["lights"] == 6 and first["joined"] == []
    assert [p["bulbs"] for p in first["house"]["pieces"]] == [6]
