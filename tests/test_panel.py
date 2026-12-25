"""The data behind the page: listing, live view, previews and saving."""

from __future__ import annotations

import asyncio

from homeassistant.core import HomeAssistant

from custom_components.govee_eaves.panel import PANEL_URL, STATIC_URL

from .test_main_light import RED, setup, turn


async def ask(client, type_, **data):
    await client.send_json_auto_id({"type": f"govee_eaves/{type_}", **data})
    return await client.receive_json()


async def test_page_and_file(hass: HomeAssistant, controller, hass_client) -> None:
    await setup(hass)
    assert PANEL_URL in hass.data["frontend_panels"]
    response = await (await hass_client()).get(f"{STATIC_URL}/govee-eaves.js")
    assert response.status == 200
    assert "govee-eaves-panel" in await response.text()


async def test_list_and_save(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    (light,) = (await ask(client, "list"))["result"]
    assert (light["entity_id"], light["lights"]) == ("light.front_eaves", 6)
    assert light["scenes"][:3] == ["Sunrise", "Milky Way", "Rainbow"], "in the app's order"
    assert light["scene_categories"][:3] == ["Natural", "Natural", "Life"]
    assert light["house"]["pieces"][0]["bulbs"] == 6, "one straight run to begin with"

    house = {"pieces": [{"type": "peak", "bulbs": 4, "angle": 40}, {"type": "corner", "bulbs": 9}]}
    assert (await ask(client, "save_house", entry_id=entry.entry_id, house=house))["success"]
    await ask(client, "save_favorites", entry_id=entry.entry_id, favorites=["Rainbow"])
    (light,) = (await ask(client, "list"))["result"]
    assert [(p["type"], p["bulbs"]) for p in light["house"]["pieces"]] == [("peak", 4), ("corner", 0)]
    assert light["favorites"] == ["Rainbow"]

    house["pieces"][0]["bulbs"] = 7
    answer = await ask(client, "save_house", entry_id=entry.entry_id, house=house)
    assert "more bulbs" in answer["error"]["message"]
    assert not (await ask(client, "subscribe", entry_id="nope"))["success"]


async def test_only_admins_change_the_house(
    hass: HomeAssistant, controller, hass_ws_client, hass_read_only_access_token
) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    house = {"pieces": [{"type": "straight", "bulbs": 1}]}
    answer = await ask(client, "save_house", entry_id=entry.entry_id, house=house)
    assert answer["error"]["code"] == "unauthorized"


async def test_preview_sends_nothing(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    result = (await ask(client, "preview", entry_id=entry.entry_id, effect="Candy cane scroll"))["result"]
    assert len(result["frames"]) == 6, "two stripes of three bulbs, then it repeats"
    assert result["frames"][0] == ["ff0000"] * 3 + ["ffffff"] * 3
    assert controller.messages == []


async def test_live_view(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    assert (await ask(client, "subscribe", entry_id=entry.entry_id))["success"]

    async def until(check):
        async with asyncio.timeout(3):
            while not check(event := (await client.receive_json())["event"]):
                pass
        return event

    await until(lambda e: e["bulbs"] == ["000000"] * 6)
    await turn(hass, "turn_on", rgb_color=list(RED), brightness=100)
    await until(lambda e: e["bulbs"] == ["ff0000"] * 6 and e["brightness"] == 100)
    await turn(hass, "turn_on", effect="Chase")
    await until(lambda e: e["bulbs"][0] == "ff0000" and e["bulbs"][1] == "000000")
    await until(lambda e: e["bulbs"][1] == "ff0000")  # the next step
    await turn(hass, "turn_on", effect="Rainbow")
    event = await until(lambda e: e["scene"] == "Rainbow")
    assert event["bulbs"] == [None] * 6

    # The same page keeps working when the options change.
    await turn(hass, "turn_off")
    await until(lambda e: e["bulbs"] == ["000000"] * 6)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "lights": 3})
    await until(lambda e: len(e["bulbs"]) == 3)


async def test_live_view_from_before_a_restart(
    hass: HomeAssistant, controller, hass_ws_client
) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await ask(client, "subscribe", entry_id=entry.entry_id))["success"]
    assert await hass.config_entries.async_setup(entry.entry_id)
    async with asyncio.timeout(3):
        assert len((await client.receive_json())["event"]["bulbs"]) == 6
