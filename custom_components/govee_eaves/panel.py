"""The Eave lights page in the sidebar, the dashboard card, and the data they use."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey

from . import effects
from .const import DOMAIN
from .house import HOUSE_SCHEMA, UNLIT, Houses

PANEL_URL = "govee-eaves"
STATIC_URL = "/govee_eaves_static"
HOUSES: HassKey[Houses] = HassKey(f"{DOMAIN}_houses")


def signal(entry_id: str) -> str:
    """Sent with "state" or "frame" when what the lights show has changed."""
    return f"{DOMAIN}_{entry_id}"


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Once per start: serve the files and answer the page's requests."""
    houses = hass.data[HOUSES] = Houses(hass)
    await houses.async_load()
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), True)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    # The version in the address makes browsers fetch the new file after an update.
    url = f"{STATIC_URL}/govee-eaves.js?v={integration.version}"
    frontend.add_extra_js_url(hass, url)  # makes the card available on every dashboard
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="govee-eaves-panel",
        module_url=url,
        sidebar_title="Eave lights",
        sidebar_icon="mdi:home-lightbulb",
        require_admin=False,
    )
    for command in (ws_list, ws_subscribe, ws_preview, ws_save_house, ws_save_favorites):
        websocket_api.async_register_command(hass, command)


def _hex(colors: list) -> list[str | None]:
    return [None if c is None else bytes(c).hex() for c in colors]


def _device(hass: HomeAssistant, connection, msg: dict[str, Any]):
    """The running device for a request, or None after answering with an error."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry and entry.domain == DOMAIN and entry.state is ConfigEntryState.LOADED:
        return entry.runtime_data
    connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "These lights aren't running")
    return None


@websocket_api.websocket_command({vol.Required("type"): "govee_eaves/list"})
@callback
def ws_list(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    houses = hass.data[HOUSES]
    result = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        device = entry.runtime_data
        registered = dr.async_get(hass).async_get_device({(DOMAIN, entry.entry_id)})
        result.append(
            {
                "entry_id": entry.entry_id,
                "name": entry.title,
                "device_id": registered.id if registered else None,
                "entity_id": er.async_get(hass).async_get_entity_id(
                    LIGHT_DOMAIN, DOMAIN, f"{entry.entry_id}_main"
                ),
                "lights": device.light_count,
                "animations": list(effects.LABELS.values()) if device.light_count else [],
                "scenes": list(device.scenes),
                "house": houses.house(entry.entry_id, device.light_count),
                "favorites": houses.favorites(entry.entry_id),
            }
        )
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {vol.Required("type"): "govee_eaves/subscribe", vol.Required("entry_id"): str}
)
@callback
def ws_subscribe(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Send what every bulb shows, now and on every change or animation step."""
    if _device(hass, connection, msg) is None:
        return

    @callback
    def send(_kind: str = "state") -> None:
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return  # reloading: the next setup sends again
        device = entry.runtime_data
        connection.send_event(
            msg["id"],
            {
                "bulbs": _hex(device.bulb_colors()),
                "brightness": device.brightness,
                "scene": device.scene if device.power else None,
            },
        )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, signal(msg["entry_id"]), send
    )
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/preview",
        vol.Required("entry_id"): str,
        vol.Required("effect"): vol.In(list(effects.LABELS.values())),
    }
)
@callback
def ws_preview(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The frames an animation would send, without touching the lights."""
    if (device := _device(hass, connection, msg)) is None:
        return
    if (count := device.light_count) < 1:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_SUPPORTED, "No bulb count set")
        return
    key = next(k for k, label in effects.LABELS.items() if label == msg["effect"])
    steps = effects.preview_steps(
        key, count, len(effects.DEFAULT_COLORS[key]), effects.DEFAULT_BLOCK[key]
    )
    frames = effects.make_effect(key, count)
    connection.send_result(
        msg["id"],
        {
            "interval": effects.DEFAULT_INTERVAL,
            "frames": [_hex(next(frames)) for _ in range(steps)],
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_house",
        vol.Required("entry_id"): str,
        vol.Required("house"): HOUSE_SCHEMA,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_house(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if (device := _device(hass, connection, msg)) is None:
        return
    house = msg["house"]
    for piece in house["pieces"]:
        if piece["type"] in UNLIT:
            piece["bulbs"] = 0
    if sum(piece["bulbs"] for piece in house["pieces"]) > device.light_count:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, "The house has more bulbs than the lights"
        )
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "house", house)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_favorites",
        vol.Required("entry_id"): str,
        vol.Required("favorites"): vol.All([str], vol.Length(max=100)),
    }
)
@websocket_api.async_response
async def ws_save_favorites(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "favorites", msg["favorites"])
    connection.send_result(msg["id"])
