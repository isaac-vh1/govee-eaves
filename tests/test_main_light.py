"""The single light for the whole run, and following the built-in integration's light."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_eaves import device as device_mod
from custom_components.govee_eaves import protocol, scenes
from custom_components.govee_eaves.const import DOMAIN

from .test_integration import mask

MAIN = "light.front_eaves"
RED, BLUE = (255, 0, 0), (0, 0, 255)


async def setup(hass: HomeAssistant, lights=6, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Front eaves", unique_id="127.0.0.1",
        data={"host": "127.0.0.1", "model": "H705E", "segments": 18, "lights": lights},
        options={"repeat": 1, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def builtin(hass: HomeAssistant) -> str:
    return er.async_get(hass).async_get_or_create(
        "light", "govee_light_local", "AA:BB", suggested_object_id="h705e"
    ).entity_id


async def turn(hass, service, **data) -> None:
    await hass.services.async_call("light", service, {"entity_id": MAIN, **data}, blocking=True)


async def test_only_one_light_by_default(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    found = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert [e.entity_id for e in found] == [MAIN]


async def test_color_brightness_and_off(hass: HomeAssistant, controller) -> None:
    await setup(hass)
    await turn(hass, "turn_on", rgb_color=list(RED), brightness=128)
    frames = controller.segment_frames()
    assert len(frames) == 1
    assert mask(frames[0]) == set(range(1, 19))
    assert frames[0][4:7] == bytes(RED)
    assert controller.commands("brightness") == [{"value": 50}]
    state = hass.states.get(MAIN)
    assert (state.state, state.attributes["rgb_color"]) == ("on", RED)
    assert state.attributes["brightness"] == 128

    controller.clear()
    await turn(hass, "turn_off")
    assert controller.commands("turn") == [{"value": 0}]
    assert hass.states.get(MAIN).state == "off"

    controller.clear()
    await turn(hass, "turn_on")
    assert controller.commands("turn") == [{"value": 1}]
    assert controller.segment_frames() == [], "keeps the controller's last look"


async def test_animations_in_effect_list(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    names = hass.states.get(MAIN).attributes["effect_list"]
    assert names[:5] == ["off", "Candy cane scroll", "Chase", "Color wipe", "Twinkle"]
    await turn(hass, "turn_on", effect="Twinkle")
    assert hass.states.get(MAIN).attributes["effect"] == "Twinkle"
    await turn(hass, "turn_on", brightness=100)
    assert entry.runtime_data.effect == "twinkle", "dimming keeps the animation"
    await turn(hass, "turn_off")
    assert not entry.runtime_data.streaming
    assert protocol.RAZER_OFF in controller.razer_packets()
    assert controller.messages[-1] == {"cmd": "turn", "data": {"value": 0}}
    assert hass.states.get(MAIN).state == "off"


async def test_no_effects_without_bulb_count_or_scenes(
    hass: HomeAssistant, controller, library
) -> None:
    library.clear_requests()
    library.get(scenes.LIBRARY_URL, status=500)
    await setup(hass, lights=0)
    assert "effect_list" not in hass.states.get(MAIN).attributes


async def test_follows_builtin_light(hass: HomeAssistant, controller, monkeypatch) -> None:
    monkeypatch.setattr(device_mod, "FOLLOW_SETTLE", 0)
    other = builtin(hass)
    hass.states.async_set(other, "on", {"brightness": 200, "rgb_color": BLUE})
    entry = await setup(hass, follow_entity=other, segment_entities=True)
    state = hass.states.get(MAIN)
    assert (state.state, state.attributes["brightness"]) == ("on", 200)
    assert state.attributes["rgb_color"] == BLUE
    assert controller.messages == [], "following never sends anything"

    hass.states.async_set(other, "on", {"brightness": 200, "rgb_color": RED})
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).attributes["rgb_color"] == RED
    assert hass.states.get("light.front_eaves_segment_3").attributes["rgb_color"] == RED

    hass.states.async_set(other, "off")
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).state == "off"
    assert hass.states.get("light.front_eaves_segment_3").state == "off"

    hass.states.async_set(other, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).state == "off"

    hass.states.async_set(other, "on", {"brightness": 200, "rgb_color": RED})
    await hass.async_block_till_done()
    assert hass.states.get("light.front_eaves_segment_3").state == "on"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_switched_off_elsewhere_stops_animation(hass: HomeAssistant, controller) -> None:
    other = builtin(hass)
    hass.states.async_set(other, "on", {"brightness": 255})
    entry = await setup(hass, follow_entity=other)
    await turn(hass, "turn_on", effect="Chase")
    controller.clear()
    hass.states.async_set(other, "off")
    await hass.async_block_till_done()
    assert entry.runtime_data.effect is None
    assert controller.commands("turn") == [], "doesn't switch them back on"
    assert hass.states.get(MAIN).state == "off"


async def test_own_command_is_not_mistaken_for_a_change(hass: HomeAssistant, controller) -> None:
    other = builtin(hass)
    hass.states.async_set(other, "on", {"rgb_color": BLUE})
    entry = await setup(hass, follow_entity=other)
    await entry.runtime_data.async_set_segments({1: RED}, wait=True)
    hass.states.async_set(other, "on", {"rgb_color": (9, 9, 9)})
    await hass.async_block_till_done()
    assert entry.runtime_data.segment_colors[1] == RED


async def test_builtin_light_is_hidden_and_shown_again(hass: HomeAssistant, controller) -> None:
    other = builtin(hass)
    registry = er.async_get(hass)
    entry = await setup(hass, follow_entity=other, hide_followed=True)
    assert registry.async_get(other).hidden_by is er.RegistryEntryHider.INTEGRATION

    # Emptying the field stops following and shows it again.
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {"segments": 18, "lights": 6, "segment_entities": False, "hide_followed": True,
         "repeat": 1},
    )
    await hass.async_block_till_done()
    assert entry.options["follow_entity"] is None
    assert registry.async_get(other).hidden_by is None


async def test_removing_shows_builtin_light(hass: HomeAssistant, controller) -> None:
    other = builtin(hass)
    entry = await setup(hass, follow_entity=other, hide_followed=True)
    await hass.config_entries.async_remove(entry.entry_id)
    assert er.async_get(hass).async_get(other).hidden_by is None


async def test_setup_suggests_the_builtin_light(hass: HomeAssistant) -> None:
    other = builtin(hass)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: "192.0.2.5", CONF_NAME: "Eaves", "model": "H705E"}
    )
    suggested = {str(k): k.description for k in flow["data_schema"].schema}
    assert suggested["follow_entity"] == {"suggested_value": other}


async def test_follows_matter_light(hass: HomeAssistant, controller) -> None:
    other = er.async_get(hass).async_get_or_create(
        "light", "matter", "node-1", suggested_object_id="eaves_matter"
    ).entity_id
    hass.states.async_set(other, "on", {"brightness": 200, "rgb_color": BLUE})
    entry = await setup(hass, follow_entity=other, hide_followed=True)
    device = entry.runtime_data
    assert er.async_get(hass).async_get(other).hidden_by is er.RegistryEntryHider.INTEGRATION

    # Six seconds after our own command, a new color is somebody else's change.
    await device.async_set_segments({1: BLUE}, wait=True)
    device._last_command -= 6
    hass.states.async_set(other, "on", {"brightness": 90, "rgb_color": RED})
    await hass.async_block_till_done()
    state = hass.states.get(MAIN)
    assert (state.attributes["rgb_color"], state.attributes["brightness"]) == (RED, 90)


async def test_options_accept_matter_light(hass: HomeAssistant, controller) -> None:
    other = er.async_get(hass).async_get_or_create("light", "matter", "node-1").entity_id
    entry = await setup(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {"segments": 18, "lights": 6, "segment_entities": False, "follow_entity": other,
         "hide_followed": True, "repeat": 1},
    )
    await hass.async_block_till_done()
    assert entry.options["follow_entity"] == other
