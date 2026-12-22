"""Govee's own scenes: the downloaded list and playing them."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.govee_eaves import protocol, scenes

from .test_main_light import MAIN, RED, builtin, setup, turn

SCENES = ["Chase (2)", "Milky Way", "Rainbow", "Sunrise", "Sunrise (2)"]


def test_scene_frames() -> None:
    assert [f.hex() for f in protocol.scene_frames(22)] == ["330504160000" + "00" * 13 + "24"]
    # 14 bytes fill one frame, which is numbered ff as the last one.
    one, start = protocol.scene_frames(0x2BD3, bytes(range(1, 15)))
    assert one[:5].hex() == "a3ff010102"
    assert start[:5].hex() == "330504d32b"
    first, last, _ = protocol.scene_frames(1, bytes(range(1, 16)))
    assert (first[:5].hex(), last[:3].hex()) == ("a300010202", "a3ff0f")
    for frame in protocol.scene_frames(1, bytes(200)):
        assert len(frame) == 20
        assert protocol.xor_checksum(frame) == 0


def test_unexpected_list_format() -> None:
    with pytest.raises(ValueError, match="format"):
        scenes.parse_library({"data": None})


async def test_scenes_play_and_clear(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    assert hass.states.get(MAIN).attributes["effect_list"][5:] == SCENES
    await turn(hass, "turn_on", effect="Sunrise")
    assert hass.states.get(MAIN).attributes["effect"] == "Sunrise"
    assert len(controller.commands("ptReal")) == 1, "all of a scene's frames go together"
    assert controller.segment_frames() == protocol.scene_frames(11219, bytes(range(40)))

    await turn(hass, "turn_on", brightness=100)
    assert hass.states.get(MAIN).attributes["effect"] == "Sunrise", "dimming keeps the scene"
    await turn(hass, "turn_off")
    await turn(hass, "turn_on")
    assert hass.states.get(MAIN).attributes["effect"] == "Sunrise", "the lights resume it"

    await turn(hass, "turn_on", effect="Twinkle")
    assert hass.states.get(MAIN).attributes["effect"] == "Twinkle"
    await turn(hass, "turn_on", effect="Rainbow")
    assert not entry.runtime_data.streaming, "the animation stops first"
    assert hass.states.get(MAIN).attributes["effect"] == "Rainbow"
    await turn(hass, "turn_on", rgb_color=list(RED))
    assert hass.states.get(MAIN).attributes["effect"] == "off"


async def test_unknown_effect(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    with pytest.raises(ServiceValidationError, match="Nope"):
        await turn(hass, "turn_on", effect="Nope")
    with pytest.raises(HomeAssistantError, match="Nope"):
        await entry.runtime_data.async_play_scene("Nope")


async def test_new_color_elsewhere_ends_the_scene(hass: HomeAssistant, controller) -> None:
    other = builtin(hass)
    hass.states.async_set(other, "on", {"rgb_color": (1, 2, 3)})
    entry = await setup(hass, follow_entity=other)
    await turn(hass, "turn_on", effect="Rainbow")
    entry.runtime_data._last_command -= 60
    hass.states.async_set(other, "on", {"rgb_color": RED})
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).attributes["effect"] == "off"


async def test_list_is_downloaded_once(hass: HomeAssistant, controller, library) -> None:
    entry = await setup(hass)
    assert library.call_count == 1
    assert library.mock_calls[0][1].query == {"sku": "H705E"}, "only the model is sent"
    library.clear_requests()  # offline from here
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert library.call_count == 0
    assert hass.states.get(MAIN).attributes["effect_list"][5:] == SCENES


async def test_list_saved_without_categories_is_replaced(
    hass: HomeAssistant, controller, library, hass_storage
) -> None:
    hass_storage["govee_eaves.scenes.h705e"] = {
        "version": 1, "key": "govee_eaves.scenes.h705e",
        "data": {"fetched": 9e9, "scenes": {"Rainbow": [22, ""]}},
    }
    saved, outdated = await scenes.async_saved_scenes(hass, "H705E")
    assert (saved, outdated) == ({"Rainbow": scenes.Scene(22, b"")}, True)
    entry = await setup(hass)
    assert entry.runtime_data.scenes["Rainbow"].category == "Life"
