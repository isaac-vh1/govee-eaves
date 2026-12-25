"""Different looks on different bulbs, by number, piece of the house or group."""

from __future__ import annotations

import asyncio

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from custom_components.govee_eaves import mix, protocol
from custom_components.govee_eaves.const import DOMAIN
from custom_components.govee_eaves.groups import GROUPS_SCHEMA, parts_of
from custom_components.govee_eaves.panel import CALENDARS, HOUSES

from .test_main_light import builtin, setup, turn
from .test_panel import ask
from .test_schedule import NIGHTLY, rule, shown, DAY

R, G, B, OFF = (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)
HOUSE = {
    "pieces": [
        {"id": "a", "type": "straight", "bulbs": 2},
        {"id": "b", "type": "corner", "bulbs": 0},
        {"id": "c", "type": "peak", "bulbs": 3, "name": "Garage"},
        {"id": "d", "type": "straight", "bulbs": 1},
    ]
}


def color(rgb):
    return {"type": "color", "rgb": list(rgb)}


def test_pieces_and_nested_groups() -> None:
    groups = [
        {"id": "x", "name": "Ends", "bulbs": [1], "parts": ["piece:d"]},
        {"id": "y", "name": "Most", "bulbs": [99], "parts": ["group:x", "piece:c", "piece:gone"]},
    ]
    assert parts_of(HOUSE, groups, 6) == {
        "piece:a": ("Straight run 1", [1, 2]),
        "piece:c": ("Garage", [3, 4, 5]),
        "piece:d": ("Straight run 2", [6]),
        "group:x": ("Ends", [1, 6]),
        "group:y": ("Most", [1, 3, 4, 5, 6]),
    }


def test_a_group_cannot_contain_itself() -> None:
    a = {"id": "a", "name": "A", "parts": ["group:b"]}
    b = {"id": "b", "name": "B", "parts": ["group:a"]}
    with pytest.raises(vol.Invalid, match="contain itself"):
        GROUPS_SCHEMA([a, b])
    assert GROUPS_SCHEMA([a, {**b, "parts": []}])


def test_layers() -> None:
    layers = [mix.layer(range(1, 7), color(R)), mix.layer([2, 3], color(G)), mix.layer([9], color(B))]
    layers = mix.tidy(layers, 6)
    assert next(mix.frames(layers, 6)) == [R, G, G, R, R, R]
    assert [item["bulbs"] for item in layers] == [[1, 4, 5, 6], [2, 3]]
    layers = mix.tidy([*layers, mix.layer([1, 2, 3], {"type": "off"})], 6)
    assert len(layers) == 2, "what is painted over is dropped"
    candy = mix.layer([4, 5, 6], {"type": "effect", "effect": "Chase"})
    first, second = (f for _, f in zip(range(2), mix.frames([candy], 6)))
    assert (first, second) == ([OFF] * 3 + [R, OFF, OFF], [OFF] * 4 + [R, OFF])
    assert mix.as_segments([R, R, G, G], 2) == {1: R, 2: G}
    assert mix.as_segments([R, G, G, G], 2) is None


async def paint(client, entry, bulbs, look):
    return await ask(client, "paint", entry_id=entry.entry_id, bulbs=bulbs, look=look)


async def test_paint_some_bulbs(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client, device = await hass_ws_client(hass), entry.runtime_data
    await turn(hass, "turn_on", rgb_color=[255, 0, 0])
    controller.clear()
    assert (await paint(client, entry, [3, 4], color(G)))["success"]
    assert device.bulb_colors() == [R, R, G, G, R, R]
    assert (await paint(client, entry, [1], color(B)))["success"]
    await asyncio.sleep(0.05)
    assert controller.razer_packets()[-1] == protocol.razer_frame([B, R, G, G, R, R])
    assert device.mixed

    # An animation on some, the rest stays.
    chase = {"type": "effect", "effect": "Chase"}
    assert (await paint(client, entry, [4, 5, 6], chase))["success"]
    assert device.bulb_colors()[:3] == [B, R, G]
    await asyncio.sleep(0.5)
    assert device.bulb_colors()[:3] == [B, R, G]
    assert hass.states.get("light.front_eaves").attributes["effect"] == "off"
    assert not (await paint(client, entry, [1], {"type": "effect", "effect": "Rainbow"}))["success"]

    # Off and on again brings the mix back; a color for everything ends it.
    await turn(hass, "turn_off")
    assert not device.mixed
    await turn(hass, "turn_on")
    assert device.bulb_colors()[:3] == [B, R, G]
    await turn(hass, "turn_on", rgb_color=[0, 0, 255])
    assert (device.layers, device.bulb_colors()) == ([], [B] * 6)

    # From off, only the painted bulbs come on. A scene is replaced.
    await turn(hass, "turn_off")
    await paint(client, entry, [6], color(R))
    assert device.bulb_colors() == [OFF] * 5 + [R]
    await turn(hass, "turn_on", effect="Rainbow")
    assert device.layers == []
    await paint(client, entry, [1], color(R))
    assert device.bulb_colors() == [R] + [OFF] * 5


async def test_whole_segments_are_not_streamed(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass, lights=36)  # 18 segments of 2
    device = entry.runtime_data
    await device.async_set_solid(R)
    controller.clear()
    await device.async_paint([3, 4], color(G))
    assert controller.razer_packets() == []
    assert device.bulb_colors()[:6] == [R, R, G, G, R, R]
    assert device.mixed


async def test_mix_returns_after_restart_and_test_picture(hass: HomeAssistant, controller) -> None:
    entry = await setup(hass)
    await entry.runtime_data.async_set_solid(R)
    await entry.runtime_data.async_paint([1], color(G))
    lights = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id
    await hass.services.async_call(DOMAIN, "identify_lights", {"device_id": lights}, blocking=True)
    assert entry.runtime_data.bulb_colors()[5] == B
    await hass.services.async_call(DOMAIN, "stream_stop", {"device_id": lights}, blocking=True)
    assert entry.runtime_data.bulb_colors() == [G] + [R] * 5

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.bulb_colors() == [G] + [R] * 5
    await turn(hass, "turn_off")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert not entry.runtime_data.power


@pytest.mark.parametrize("comes_back", ["on", "off"])
async def test_mix_waits_for_the_followed_light(hass, controller, comes_back) -> None:
    other = builtin(hass)
    hass.states.async_set(other, "on", {"rgb_color": R, "brightness": 200})
    entry = await setup(hass, follow_entity=other)
    await entry.runtime_data.async_paint([1], color(G))

    hass.states.async_set(other, "unavailable")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    device = entry.runtime_data
    assert not device.layers
    hass.states.async_set(other, comes_back, {"rgb_color": R, "brightness": 200})
    await hass.async_block_till_done()
    saved = hass.data[HOUSES].get(entry.entry_id, "layers", [])
    if comes_back == "on":
        assert device.bulb_colors() == [G] + [R] * 5
        assert saved == device.layers
    else:
        assert (device.power, saved) == (False, []), "an old mix must not return later"


async def test_action_and_calendar(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client, device = await hass_ws_client(hass), entry.runtime_data
    house = {"pieces": [{k: v for k, v in p.items()} for p in HOUSE["pieces"]]}
    assert (await ask(client, "save_house", entry_id=entry.entry_id, house=house))["success"]
    ends = {"id": "x", "name": "Ends", "bulbs": [1], "parts": ["piece:d"]}
    assert (await ask(client, "save_groups", entry_id=entry.entry_id, groups=[ends]))["success"]
    assert (await ask(client, "list"))["result"][0]["groups"] == [ends]

    lights = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id

    async def act(**data):
        await hass.services.async_call(
            DOMAIN, "set_lights", {"device_id": lights, **data}, blocking=True
        )

    await turn(hass, "turn_on", rgb_color=[255, 0, 0])
    await act(group="garage", rgb_color="green")
    assert device.bulb_colors() == [R, R, G, G, G, R]
    await act(group="Ends", lights="2", rgb_color=[0, 0, 255])
    assert device.bulb_colors() == [B, B, G, G, G, B]
    await act(lights="all", rgb_color="red")
    assert not device.mixed
    for bad in ({"group": "Nope"}, {"lights": "9"}):
        with pytest.raises(ServiceValidationError):
            await act(**bad, rgb_color="red")
    with pytest.raises(vol.Invalid):
        await act(group="Ends")

    parts = [{"part": "group:x", **color(G)}, {"part": "group:gone", **color(B)}]
    calendar = hass.data[CALENDARS][entry.entry_id]
    await calendar._async_show({**color(R), "effect": "", "brightness": 100, "parts": parts})
    assert device.bulb_colors() == [G, R, R, R, R, G]
    await calendar._async_show({"type": "off", "effect": "", "brightness": 100, "parts": parts})
    assert device.bulb_colors() == [G, OFF, OFF, OFF, OFF, G]


def test_theme_over_a_partly_lit_rule() -> None:
    part = {"part": "piece:c", "type": "color"}
    dim = rule("Dim", {"type": "off", "parts": [part]}, (NIGHTLY["hours"]["start"], NIGHTLY["hours"]["end"]))
    assert shown([rule("Theme", "Candy"), dim], DAY)[0][0] == "Theme"


async def test_only_with_control(hass, controller, hass_ws_client, hass_read_only_access_token):
    entry = await setup(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await paint(client, entry, [1], color(R)))["error"]["code"] == "unauthorized"
    answer = await ask(client, "save_groups", entry_id=entry.entry_id, groups=[])
    assert answer["error"]["code"] == "unauthorized"


def test_strings() -> None:
    def pieces(*types):
        return {"pieces": [
            {"id": f"p{i}", "type": t, "bulbs": 0 if t in ("string", "corner") else 2, "name": n}
            for i, (t, n) in enumerate(types)
        ]}

    house = pieces(("straight", ""), ("corner", ""), ("peak", ""), ("string", "Garage"), ("up", ""))
    group = {"id": "g", "name": "Both", "bulbs": [], "parts": ["string:p3", "piece:p0"]}
    parts = parts_of(house, [group], 5)
    assert parts["string:start"] == ("String 1", [1, 2, 3, 4])
    assert parts["string:p3"] == ("Garage", [5])
    assert parts["group:g"] == ("Both", [1, 2, 5])
    # Only one with bulbs: nothing to choose between.
    alone = parts_of(pieces(("string", "Only"), ("straight", "")), [], 5)
    assert not any(ref.startswith("string:") for ref in alone)


async def test_save_a_3d_house(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    house = {"view": "3d", "pieces": [
        {"id": "a", "type": "straight", "bulbs": 2},
        {"id": "b", "type": "corner", "bend": -90},
        {"id": "c", "type": "string", "name": "Garage", "bulbs": 9, "right": 4, "up": -5,
         "back": -8, "side": "left", "to_left": True},
        {"id": "d", "type": "peak", "bulbs": 4},
    ]}
    assert (await ask(client, "save_house", entry_id=entry.entry_id, house=house))["success"]
    saved = (await ask(client, "list"))["result"][0]["house"]
    assert (saved["view"], saved["pieces"][1]["bend"]) == ("3d", -90)
    assert (saved["pieces"][2]["bulbs"], saved["pieces"][2]["back"]) == (0, -8)
    lights = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0].id
    data = {"device_id": lights, "group": "Garage", "rgb_color": "red"}
    await hass.services.async_call(DOMAIN, "set_lights", data, blocking=True)
    assert entry.runtime_data.bulb_colors() == [OFF, OFF, R, R, R, R]
    for wrong in ({"view": "4d"}, {"pieces": [{"type": "string", "right": 999}]}):
        answer = await ask(client, "save_house", entry_id=entry.entry_id, house={**house, **wrong})
        assert not answer["success"]


async def test_placed_and_unlit_pieces(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    spot = {"right": 2.5, "up": 6, "back": 0, "heading": 0, "to_left": False}
    house = {"pieces": [
        {"id": "a", "type": "peak", "bulbs": 4},
        {"id": "b", "type": "peak", "bulbs": 9, "dark": True, "length": 120, "at": spot},
        {"id": "c", "type": "peak", "bulbs": 2, "at": {**spot, "up": 12}},
    ]}
    answer = await ask(client, "save_house", entry_id=entry.entry_id, house=house)
    assert answer["success"], answer
    (light,) = (await ask(client, "list"))["result"]
    assert [p["bulbs"] for p in light["house"]["pieces"]] == [4, 0, 2]
    assert light["house"]["pieces"][1]["at"] == spot
    # A part without lights can't be controlled, and doesn't change the numbers.
    parts = parts_of(light["house"], [], 6)
    assert parts == {"piece:a": ("Peak 1", [1, 2, 3, 4]), "piece:c": ("Peak 2", [5, 6])}
