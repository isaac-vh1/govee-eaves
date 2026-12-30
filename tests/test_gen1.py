"""First-generation Permanent Outdoor Lights (H705A/B/C): segments as on the second
generation, single bulbs as sketches instead of a stream."""

from __future__ import annotations

import asyncio
import base64

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_eaves import protocol
from custom_components.govee_eaves.const import (
    BULB_MODE_SKETCH,
    BULB_MODE_STREAM,
    CONF_BULB_MODE,
    CONF_LIGHTS,
    CONF_MODEL,
    CONF_REPEAT,
    CONF_SEGMENT_ENTITIES,
    CONF_SEGMENTS,
    DOMAIN,
)
from custom_components.govee_eaves.discovery import FoundLight

RED, BLUE, DIM = (255, 0, 0), (0, 0, 255), (40, 40, 40)


async def setup(
    hass: HomeAssistant, model="H705C", segments=27, lights=3, options=None
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Back eaves",
        unique_id="127.0.0.1",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_MODEL: model,
            CONF_SEGMENTS: segments,
            CONF_LIGHTS: lights,
            CONF_SEGMENT_ENTITIES: False,
        },
        options={CONF_REPEAT: 1, **(options or {})},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def device_id(hass: HomeAssistant, entry) -> str:
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id


async def settle() -> None:
    await asyncio.sleep(0.4)


def sketches(controller) -> list[list[bytes]]:
    """The ptReal messages that hold a sketch, each as its list of frames."""
    found = []
    for data in controller.commands("ptReal"):
        frames = [base64.b64decode(c) for c in data["command"]]
        if frames[-1] == protocol.ble_frame(protocol.SKETCH_END):
            found.append(frames)
    return found


async def test_first_generation_uses_sketches(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    assert entry.runtime_data.bulb_mode == BULB_MODE_SKETCH
    device = dr.async_get(hass).async_get(device_id(hass, entry))
    assert device.model == "Permanent Outdoor Lights (1st gen), 150 ft"
    assert device.model_id == "H705C"


async def test_second_generation_still_streams(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, model="H705E", segments=18)
    assert entry.runtime_data.bulb_mode == BULB_MODE_STREAM


async def test_identify_lights_sends_a_sketch(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "identify_lights", {"device_id": device_id(hass, entry)}, blocking=True
    )
    assert controller.razer_packets() == [], "no stream on first-generation lights"
    assert sketches(controller) == [protocol.sketch_frames([RED, DIM, BLUE], 100)]
    assert entry.runtime_data.streaming


async def test_sketch_uses_the_brightness(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    entry.runtime_data.brightness = 128
    await hass.services.async_call(
        DOMAIN, "stream_lights",
        {"device_id": device_id(hass, entry), "colors": ["red", "blue", "red"]},
        blocking=True,
    )
    assert sketches(controller) == [protocol.sketch_frames([RED, BLUE, RED], 50)]


async def test_sketch_is_not_resent(hass: HomeAssistant, controller, monkeypatch) -> None:
    from custom_components.govee_eaves import device as device_mod

    monkeypatch.setattr(device_mod, "STREAM_KEEPALIVE", 0.1)
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "stream_pattern",
        {"device_id": device_id(hass, entry), "colors": ["red", "blue"], "hold": True},
        blocking=True,
    )
    controller.clear()
    await asyncio.sleep(0.35)
    assert controller.messages == [], "a sketch stays without a keep-alive"


async def test_stop_shows_the_segments_again(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, segments=3)
    dev = device_id(hass, entry)
    await hass.services.async_call(
        DOMAIN, "set_segments", {"device_id": dev, "segments": "1-3", "rgb_color": "red"},
        blocking=True,
    )
    await hass.services.async_call(DOMAIN, "identify_lights", {"device_id": dev}, blocking=True)
    controller.clear()

    await hass.services.async_call(DOMAIN, "stream_stop", {"device_id": dev}, blocking=True)
    assert not entry.runtime_data.streaming
    assert controller.razer_packets() == [], "nothing to leave: no stream exit command"
    assert controller.segment_frames() == protocol.segment_color_frames(dict.fromkeys([1, 2, 3], RED))
    assert entry.runtime_data.segment_colors == dict.fromkeys([1, 2, 3], RED)


async def test_new_segments_end_a_sketch_without_the_old_ones(
    hass: HomeAssistant, controller
) -> None:
    entry = await setup(hass, segments=3)
    dev = device_id(hass, entry)
    await hass.services.async_call(
        DOMAIN, "set_segments", {"device_id": dev, "segments": "1-3", "rgb_color": "red"},
        blocking=True,
    )
    await hass.services.async_call(DOMAIN, "identify_lights", {"device_id": dev}, blocking=True)
    controller.clear()

    await hass.services.async_call(
        DOMAIN, "set_segments", {"device_id": dev, "segments": "2", "rgb_color": "blue"},
        blocking=True,
    )
    assert controller.segment_frames() == [protocol.segment_color_frame([2], BLUE)]
    assert not entry.runtime_data.streaming


async def test_segments_are_the_same_as_on_the_second_generation(
    hass: HomeAssistant, controller
) -> None:
    entry = await setup(hass)
    await hass.services.async_call(
        DOMAIN, "set_segments",
        {"device_id": device_id(hass, entry), "segments": "17-27", "rgb_color": "blue"},
        blocking=True,
    )
    assert controller.segment_frames() == [protocol.segment_color_frame(range(17, 28), BLUE)]


async def test_animation_steps_are_sketches(hass: HomeAssistant, controller, monkeypatch) -> None:
    from custom_components.govee_eaves import device as device_mod

    monkeypatch.setattr(device_mod, "SKETCH_MIN_INTERVAL", 0.05)
    entry = await setup(hass, lights=6)
    await entry.runtime_data.async_start_effect(
        "test", iter([[RED] * 6, [BLUE] * 6] * 50), 0.01
    )
    await asyncio.sleep(0.3)
    assert len(sketches(controller)) >= 3
    assert controller.razer_packets() == []
    await entry.runtime_data.async_stream_stop()


async def test_option_switches_back_to_streaming(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, options={CONF_BULB_MODE: BULB_MODE_STREAM})
    await hass.services.async_call(
        DOMAIN, "identify_lights", {"device_id": device_id(hass, entry)}, blocking=True
    )
    assert protocol.razer_frame([RED, DIM, BLUE]) in controller.razer_packets()
    assert sketches(controller) == []


async def test_found_first_generation_lights_get_their_numbers(
    hass: HomeAssistant, controller, network
) -> None:
    network.append(FoundLight("EE:FF", "192.0.2.20", "H705A"))
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert flow["step_id"] == "pick"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], flow["data_schema"]({}))
    assert flow["step_id"] == "counts"
    defaults = flow["data_schema"]({})
    assert (defaults[CONF_SEGMENTS], defaults[CONF_LIGHTS]) == (18, 72)
    assert defaults[CONF_BULB_MODE] == BULB_MODE_SKETCH
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], defaults)
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert flow["data"][CONF_MODEL] == "H705A"
    await hass.async_block_till_done()


async def test_picking_a_few_bulbs_sends_two_upload_frames(hass: HomeAssistant, controller) -> None:
    """A few picked bulbs would fit in one upload frame; they still go out as two with data
    in both, the layout that Identify lights uses and that worked on a real set."""
    entry = await setup(hass, lights=72, segments=18)
    entry.runtime_data.power = True
    await entry.runtime_data.async_paint([5, 6, 7], {"type": "color", "rgb": [0, 255, 0]})
    (sent,) = sketches(controller)
    assert [frame[:2].hex() for frame in sent] == ["a300", "a3ff", "3305"]
    assert sent[0][2:5] == bytes([0x01, 0x02, 0x03])
    assert any(sent[1][2:19]), "the second frame is not empty"


async def test_a_sketch_that_stays_the_same_is_not_sent_all_the_time(
    hass: HomeAssistant, controller, monkeypatch
) -> None:
    from custom_components.govee_eaves import device as device_mod

    monkeypatch.setattr(device_mod, "SKETCH_MIN_INTERVAL", 0.05)
    entry = await setup(hass, lights=6)
    await entry.runtime_data.async_start_effect(
        "test", iter([[RED] * 6] * 10 + [[BLUE] * 6] * 100), 0.05
    )
    controller.clear()
    await asyncio.sleep(1.0)
    red, blue = (protocol.sketch_frames([color] * 6, 100) for color in (RED, BLUE))
    assert [sketches(controller).count(sketch) for sketch in (red, blue)] == [2, 2]
    await entry.runtime_data.async_stream_stop()
