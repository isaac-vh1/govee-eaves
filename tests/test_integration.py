"""End-to-end tests inside a real Home Assistant instance."""

from __future__ import annotations

import asyncio

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_eaves import COLORS, device, protocol
from custom_components.govee_eaves.const import (
    CONF_LIGHTS,
    CONF_MODEL,
    CONF_REPEAT,
    CONF_SEGMENT_ENTITIES,
    CONF_SEGMENTS,
    DOMAIN,
)

RED, GREEN = (255, 0, 0), (0, 255, 0)


def mask(frame: bytes) -> set[int]:
    bits = int.from_bytes(frame[12:19], "little")
    return {i + 1 for i in range(56) if bits >> i & 1}


async def setup(hass: HomeAssistant, segments=27, lights=0, entities=True) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Front eaves",
        unique_id="127.0.0.1",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_MODEL: "H705F",
            CONF_SEGMENTS: segments,
            CONF_LIGHTS: lights,
            CONF_SEGMENT_ENTITIES: entities,
        },
        options={CONF_REPEAT: 1},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def device_id(hass: HomeAssistant, entry) -> str:
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id


async def settle() -> None:
    await asyncio.sleep(0.4)  # past the batching delay and send gaps


# --- setup screens ----------------------------------------------------------------------------


async def test_config_flow(hass: HomeAssistant, controller) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "not a host!", CONF_NAME: "Eaves", CONF_MODEL: "H705F"}
    )
    assert result["errors"] == {CONF_HOST: "invalid_host"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.50", CONF_NAME: "Eaves", CONF_MODEL: "H705F"}
    )
    assert result["step_id"] == "counts"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SEGMENTS: 27.0, CONF_LIGHTS: 109.0, CONF_SEGMENT_ENTITIES: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Eaves"
    assert result["data"][CONF_SEGMENTS] == 27
    assert result["data"][CONF_LIGHTS] == 109
    await hass.async_block_till_done()

    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    again = await hass.config_entries.flow.async_configure(
        again["flow_id"], {CONF_HOST: "192.168.1.50", CONF_NAME: "x", CONF_MODEL: "H705F"}
    )
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "already_configured"


async def test_options_shrink_segments(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    registry = er.async_get(hass)
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 28  # and the main light

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SEGMENTS: 10, CONF_LIGHTS: 0, CONF_SEGMENT_ENTITIES: True, CONF_REPEAT: 1},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 11
    assert entry.runtime_data.segment_count == 10


# --- segments -----------------------------------------------------------------------------------


async def test_entities_and_device(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    assert hass.states.get("light.front_eaves_segment_1") is not None
    assert hass.states.get("light.front_eaves_segment_27") is not None
    assert hass.states.get("light.front_eaves_segment_28") is None
    assert device_id(hass, entry)


async def test_no_entities_still_has_device(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, entities=False)
    assert hass.states.get("light.front_eaves_segment_1") is None
    await hass.services.async_call(
        DOMAIN, "set_segments",
        {"device_id": device_id(hass, entry), "segments": "1-3", "rgb_color": "red"},
        blocking=True,
    )
    await settle()
    assert [mask(f) for f in controller.segment_frames()] == [{1, 2, 3}]


async def test_set_segments_service(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "set_segments",
        {"device_id": device_id(hass, entry), "segments": "1-3, 27", "rgb_color": [255, 0, 0]},
        blocking=True,
    )
    await settle()
    assert controller.commands("turn") == [{"value": 1}]
    frames = controller.segment_frames()
    assert len(frames) == 1
    assert mask(frames[0]) == {1, 2, 3, 27}
    assert frames[0][4:7] == bytes(RED)
    state = hass.states.get("light.front_eaves_segment_2")
    assert state.state == "on"
    assert tuple(state.attributes["rgb_color"]) == RED
    assert hass.states.get("light.front_eaves_segment_4").state == "off"


async def test_segment_entities_are_batched(hass: HomeAssistant, controller) -> None:
    await setup(hass)
    await hass.services.async_call(
        "light", "turn_on",
        {
            "entity_id": [f"light.front_eaves_segment_{n}" for n in (1, 2, 5)],
            "rgb_color": list(GREEN),
        },
        blocking=True,
    )
    await settle()
    frames = controller.segment_frames()
    assert len(frames) == 1, "three segments, one color: one frame"
    assert mask(frames[0]) == {1, 2, 5}
    assert frames[0][4:7] == bytes(GREEN)


async def test_segment_brightness_and_off(hass: HomeAssistant, controller) -> None:
    await setup(hass)
    await hass.services.async_call(
        "light", "turn_on",
        {"entity_id": "light.front_eaves_segment_4", "rgb_color": [200, 100, 0], "brightness": 128},
        blocking=True,
    )
    await settle()
    assert controller.segment_frames()[-1][4:7] == bytes([100, 50, 0])
    controller.clear()
    await hass.services.async_call(
        "light", "turn_off", {"entity_id": "light.front_eaves_segment_4"}, blocking=True
    )
    await settle()
    assert controller.commands("turn") == []  # turning one segment off never powers on the run
    assert controller.segment_frames()[-1][4:7] == bytes(3)
    assert hass.states.get("light.front_eaves_segment_4").state == "off"


async def test_pattern_service(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "set_pattern",
        {"device_id": device_id(hass, entry), "colors": ["red", "#00ff00"]},
        blocking=True,
    )
    await settle()
    frames = {bytes(f[4:7]): mask(f) for f in controller.segment_frames()}
    assert frames[bytes(RED)] == set(range(1, 28, 2))
    assert frames[bytes(GREEN)] == set(range(2, 28, 2))
    assert hass.states.get("light.front_eaves_segment_2").attributes["rgb_color"] == GREEN


async def test_pattern_blocks_on_some_segments(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "set_pattern",
        {"device_id": device_id(hass, entry), "colors": ["red", "green"], "block": 2,
         "segments": "5-10"},
        blocking=True,
    )
    await settle()
    frames = {bytes(f[4:7]): mask(f) for f in controller.segment_frames()}
    assert frames[bytes(RED)] == {5, 6, 9, 10}
    assert frames[bytes(GREEN)] == {7, 8}


async def test_identify_segments(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "identify_segments", {"device_id": device_id(hass, entry)}, blocking=True
    )
    await settle()
    frames = {bytes(f[4:7]): mask(f) for f in controller.segment_frames()}
    assert frames[bytes(RED)] == {1}
    assert frames[bytes((0, 0, 255))] == {27}
    assert sum(len(m) for m in frames.values()) == 27


async def test_segment_out_of_range(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    with pytest.raises(HomeAssistantError, match="Segment 30 doesn't exist"):
        await hass.services.async_call(
            DOMAIN, "set_segments",
            {"device_id": device_id(hass, entry), "segments": [30], "rgb_color": "red"},
            blocking=True,
        )


# --- streaming ----------------------------------------------------------------------------------


async def test_stream_needs_light_count(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=0)
    with pytest.raises(HomeAssistantError, match="number of lights"):
        await hass.services.async_call(
            DOMAIN, "identify_lights", {"device_id": device_id(hass, entry)}, blocking=True
        )


async def test_stream_and_stop(hass: HomeAssistant, controller) -> None:
    from custom_components.govee_eaves import protocol

    entry = await setup(hass, lights=5)
    dev = device_id(hass, entry)
    await hass.services.async_call(
        DOMAIN, "stream_lights",
        {"device_id": dev, "colors": ["red", "blue"], "hold": False},
        blocking=True,
    )
    packets = controller.razer_packets()
    assert packets[:3] == [protocol.RAZER_ON] * 3
    assert packets[3] == protocol.razer_frame([RED, (0, 0, 255), (0, 0, 0), (0, 0, 0), (0, 0, 0)])
    assert entry.runtime_data.streaming

    controller.clear()
    await hass.services.async_call(DOMAIN, "stream_stop", {"device_id": dev}, blocking=True)
    assert controller.razer_packets() == [protocol.RAZER_OFF] * 5
    assert not entry.runtime_data.streaming


async def test_stream_pattern_and_hold(hass: HomeAssistant, controller, monkeypatch) -> None:
    from custom_components.govee_eaves import device as device_mod
    from custom_components.govee_eaves import protocol

    monkeypatch.setattr(device_mod, "STREAM_KEEPALIVE", 0.1)
    entry = await setup(hass, lights=4)
    dev = device_id(hass, entry)
    await hass.services.async_call(
        DOMAIN, "stream_pattern",
        {"device_id": dev, "colors": ["red", "green"], "hold": True},
        blocking=True,
    )
    frame = protocol.razer_frame([RED, GREEN, RED, GREEN])
    await asyncio.sleep(0.35)
    assert controller.razer_packets().count(frame) >= 3, "held frame is resent"

    # Setting a segment leaves streaming first.
    await hass.services.async_call(
        DOMAIN, "set_segments", {"device_id": dev, "segments": "1", "rgb_color": "red"},
        blocking=True,
    )
    assert not entry.runtime_data.streaming
    assert protocol.RAZER_OFF in controller.razer_packets()
    controller.clear()
    await asyncio.sleep(0.3)
    assert controller.razer_packets() == [], "keep-alive stopped"


async def test_identify_lights(hass: HomeAssistant, controller) -> None:
    from custom_components.govee_eaves import protocol

    entry = await setup(hass, lights=3)
    await hass.services.async_call(
        DOMAIN, "identify_lights", {"device_id": device_id(hass, entry)}, blocking=True
    )
    assert protocol.razer_frame([RED, (40, 40, 40), (0, 0, 255)]) in controller.razer_packets()
    await hass.services.async_call(
        DOMAIN, "stream_stop", {"device_id": device_id(hass, entry)}, blocking=True
    )


async def test_unload(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "typed", [["red", "green"], "red, green", "- red\n- green", ["#ff0000", [0, 255, 0]]]
)
def test_ways_to_give_colors(typed) -> None:
    assert COLORS(typed) == [(255, 0, 0), (0, 255, 0)]


@pytest.mark.parametrize("typed", ["", [], "red, nonsense"])
def test_bad_color_lists(typed) -> None:
    with pytest.raises(vol.Invalid):
        COLORS(typed)


async def test_every_start_enters_streaming_mode(hass: HomeAssistant, controller, monkeypatch) -> None:
    """The controller leaves that mode by itself, or when another app takes over, and then
    ignores frames until it is told to enter it again."""
    monkeypatch.setattr(device, "STREAM_EXPIRES", 0.3)
    entry = await setup(hass, lights=4)
    lights = entry.runtime_data
    await lights.async_set_solid(GREEN)
    for hold in (True, True, False):
        controller.clear()
        await lights.async_stream([RED, GREEN, RED, GREEN], hold=hold)
        await asyncio.sleep(0.05)
        packets = controller.razer_packets()
        assert protocol.RAZER_ON in packets
        assert packets[-1] == protocol.razer_frame([RED, GREEN, RED, GREEN])
    assert lights.bulb_colors()[0] == RED
    await asyncio.sleep(0.4)
    assert not lights.streaming, "without hold the lights go back by themselves"
    assert lights.bulb_colors() == [GREEN] * 4, "to what they showed before"
    await lights.async_stream([RED] * 4, hold=True)
    await lights.async_stream_stop()
    assert lights.bulb_colors() == [GREEN] * 4
