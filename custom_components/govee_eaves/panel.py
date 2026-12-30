"""The Eave lights page in the sidebar, the dashboard card, and the data they use."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType, UnknownHandler
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.loader import IntegrationNotFound, async_get_integration
from homeassistant.requirements import RequirementsNotFound
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import effects, own, scene_view, sports
from .const import CONF_LIGHTS, DOMAIN
from .device import GoveeEavesDevice
from .groups import GROUPS_SCHEMA, MAX_BULBS
from .house import HOUSE_SCHEMA, UNLIT, Houses
from .schedule import LOOK_SCHEMA, RULES_SCHEMA, Calendar, Slot

# Tabs of effects that are left out until someone brings them back.
HIDDEN_TABS = ["animations", "scenes:Zootopia 2", "scenes:Texas A&M"]
PANEL_URL = "govee-eaves"
STATIC_URL = "/govee_eaves_static"
HOUSES: HassKey[Houses] = HassKey(f"{DOMAIN}_houses")
CALENDARS: HassKey[dict[str, Calendar]] = HassKey(f"{DOMAIN}_calendars")


def signal(entry_id: str) -> str:
    """Sent with "state" or "frame" when what the lights show has changed."""
    return f"{DOMAIN}_{entry_id}"


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Once per start: serve the files and answer the page's requests."""
    houses = hass.data[HOUSES] = Houses(hass)
    await houses.async_load()
    hass.data[CALENDARS] = {}
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), True)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    # The version in the address makes browsers fetch the new file after an update.
    url = f"{STATIC_URL}/govee-eaves.js?v={integration.version}"
    frontend.add_extra_js_url(hass, url)  # makes the card available on every dashboard
    # Home Assistant's page can come from the browser's cache once after an update and load
    # the old file too. A name per version keeps that from taking the new page's place.
    element = f"govee-eaves-panel-{re.sub(r'[^a-z0-9]+', '-', str(integration.version).lower())}"
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=element,
        module_url=url,
        sidebar_title="Eave lights",
        sidebar_icon="mdi:home-lightbulb",
        require_admin=False,
    )
    for command in (
        ws_list,
        ws_subscribe,
        ws_preview,
        ws_save_house,
        ws_save_favorites,
        ws_calendar,
        ws_save_rules,
        ws_save_groups,
        ws_paint,
        ws_save_effect,
        ws_delete_effect,
        ws_save_collections,
        ws_save_joined,
        ws_save_links,
        ws_import_calendar,
        ws_find_team,
        ws_team,
        ws_save_tabs,
        ws_teams,
        ws_save_swatches,
        ws_save_hidden_parts,
    ):
        websocket_api.async_register_command(hass, command)


def _different_ids(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len({item["id"] for item in items}) != len(items):
        raise vol.Invalid("two groups have the same id")
    return items


# Effects put together under a name, shown as a tab on the page and the card.
COLLECTIONS_SCHEMA = vol.All(
    [
        vol.Schema(
            {
                vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
                vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=40)),
                vol.Optional("effects", default=list): vol.All(
                    [vol.All(str, vol.Length(min=1, max=100))], vol.Length(max=200)
                ),
                vol.Optional("card", default=True): bool,
            }
        )
    ],
    vol.Length(max=50),
    _different_ids,
)


def _lists(houses: Houses, entry_id: str) -> dict[str, Any]:
    """What a change to an own effect can also have changed."""
    return {
        "favorites": houses.favorites(entry_id),
        "collections": houses.get(entry_id, "collections", []),
    }


async def _replace_in_collections(
    houses: Houses, entry_id: str, old: str, new: str | None
) -> None:
    collections = houses.get(entry_id, "collections", [])
    if not any(old in item["effects"] for item in collections):
        return
    changed = [
        {**item, "effects": [e for n in item["effects"] if (e := new if n == old else n)]}
        for item in collections
    ]
    await houses.async_save(entry_id, "collections", changed)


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
        devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        result.append(
            {
                "entry_id": entry.entry_id,
                "name": entry.title,
                "device_id": devices[0].id if devices else None,
                "entity_id": er.async_get(hass).async_get_entity_id(
                    LIGHT_DOMAIN, DOMAIN, f"{entry.entry_id}_main"
                ),
                "lights": device.light_count,
                "animations": device.animations,
                # Browsers can run the previous version's card once after an update, so
                # only add to this answer.
                "scenes": list(device.scenes),
                "scene_categories": [scene.category for scene in device.scenes.values()],
                "house": houses.house(entry.entry_id, device.light_count),
                "favorites": houses.favorites(entry.entry_id),
                "groups": houses.get(entry.entry_id, "groups", []),
                "own": list(device.own.values()),
                "collections": houses.get(entry.entry_id, "collections", []),
                "links": houses.links(entry.entry_id),
                "swatches": houses.get(entry.entry_id, "swatches"),
                "hidden_parts": houses.get(entry.entry_id, "hidden_parts", []),
                "hidden_tabs": houses.get(entry.entry_id, "hidden_tabs", HIDDEN_TABS),
                "own_lights": device.lights,
                "joined": houses.get(entry.entry_id, "joined", []),
                "joined_to": houses.joined_to(entry.entry_id),
            }
        )
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {vol.Required("type"): "govee_eaves/subscribe", vol.Required("entry_id"): str}
)
@callback
def ws_subscribe(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Send what every bulb shows, now and on every change or animation step."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "These lights are gone")
        return
    # Open pages reconnect while Home Assistant is still starting. Then it begins once the
    # lights are set up.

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
                "mixed": device.mixed,
            },
        )

    @callback
    def send_state(kind: str = "state") -> None:
        if kind == "state":  # frames of a joined string come with the main ones
            send()

    listening = [async_dispatcher_connect(hass, signal(msg["entry_id"]), send)]
    for other in hass.data[HOUSES].get(msg["entry_id"], "joined", []):
        listening.append(async_dispatcher_connect(hass, signal(other), send_state))

    @callback
    def stop() -> None:
        for remove in listening:
            remove()

    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/preview",
        vol.Required("entry_id"): str,
        vol.Optional("effect", default=""): str,
        # An own effect that isn't saved yet.
        vol.Optional("design"): own.EFFECT_SCHEMA,
        # For an animation on part of the run.
        vol.Optional("count"): vol.All(int, vol.Range(min=1, max=MAX_BULBS)),
    }
)
@websocket_api.async_response
async def ws_preview(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The frames of an animation, or a scene as far as it can be drawn, without touching
    the lights."""
    if (device := _device(hass, connection, msg)) is None:
        return
    if (count := msg.get("count") or device.light_count) < 1:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_SUPPORTED, "No bulb count set")
        return
    if design := msg.get("design") or device.own.get(msg["effect"]):
        if design["kind"] == own.TIMELINE:  # the page draws it, at any time and any length
            connection.send_result(msg["id"], {"timeline": design})
            return
        interval, shown = await hass.async_add_executor_job(own.preview, design, count)
        connection.send_result(
            msg["id"], {"interval": interval, "frames": [_hex(frame) for frame in shown]}
        )
        return
    if scene := device.scenes.get(msg["effect"]):
        drawn = await hass.async_add_executor_job(scene_view.scene_frames, scene, count)
        connection.send_result(
            msg["id"],
            {
                "interval": scene_view.INTERVAL,
                "frames": drawn and [_hex(frame) for frame in drawn],
                "approximate": True,
            },
        )
        return
    key = next((k for k, label in effects.LABELS.items() if label == msg["effect"]), None)
    if key is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown effect")
        return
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
        if piece["type"] in UNLIT or piece.get("dark"):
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


def _look_colors(device: GoveeEavesDevice, look: dict[str, Any]) -> list[str | None]:
    """A few colors to recognize a look by."""
    if parts := look.get("parts"):
        main = _look_colors(device, {**look, "parts": None})
        extra = [c for part in parts for c in _look_colors(device, part)[:2]]
        return list(dict.fromkeys(main[: 4 - min(2, len(extra))] + extra))[:4]
    if look["type"] == "off":
        return []
    if look["type"] == "color":
        return _hex([look["rgb"]])
    if scene := device.scenes.get(look["effect"]):
        return _hex(scene_view.scene_colors(scene))
    if design := device.own.get(look["effect"]):
        return _hex(own.colors(design))
    key = next((k for k, label in effects.LABELS.items() if label == look["effect"]), None)
    return _hex(effects.DEFAULT_COLORS[key]) if key else []


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/calendar",
        vol.Required("entry_id"): str,
        vol.Required("start"): vol.All(str, vol.Coerce(date.fromisoformat)),
        vol.Optional("days", default=42): vol.All(int, vol.Range(min=1, max=62)),
    }
)
@callback
def ws_calendar(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The rules, and what they come down to on each day."""
    if (device := _device(hass, connection, msg)) is None:
        return
    calendar = hass.data[CALENDARS][msg["entry_id"]]

    def describe(slot: Slot | None) -> dict[str, Any] | None:
        return slot and {
            "id": slot.rule["id"],
            "name": slot.rule["name"],
            "look": slot.rule["look"],
            "colors": _look_colors(device, slot.rule["look"]),
            "day": slot.day.isoformat(),
            "start": slot.start.isoformat(),
            "end": slot.end.isoformat(),
        }

    first = msg["start"]
    now, following = calendar.now_and_next()
    connection.send_result(
        msg["id"],
        {
            "today": dt_util.now().date().isoformat(),
            "rules": [
                {**rule, "colors": _look_colors(device, rule["look"])} for rule in calendar.rules
            ],
            "slots": [
                describe(slot)
                for slot in calendar.plan(first, first + timedelta(days=msg["days"] - 1))
            ],
            "now": describe(now),
            "next": describe(following),
            "games": calendar.next_games(),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_rules",
        vol.Required("entry_id"): str,
        vol.Required("rules"): RULES_SCHEMA,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_rules(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if _device(hass, connection, msg) is None:
        return
    registry = er.async_get(hass)
    for rule in msg["rules"]:
        entity = rule["event"] and registry.async_get(rule["event"]["calendar"])
        if entity and entity.platform == DOMAIN:  # it would follow itself
            connection.send_error(
                msg["id"], websocket_api.ERR_NOT_ALLOWED, "Pick a calendar other than the light schedule"
            )
            return
    await hass.data[CALENDARS][msg["entry_id"]].async_save(msg["rules"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_groups",
        vol.Required("entry_id"): str,
        vol.Required("groups"): GROUPS_SCHEMA,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_groups(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "groups", msg["groups"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/paint",
        vol.Required("entry_id"): str,
        vol.Required("bulbs"): vol.All(
            [vol.All(int, vol.Range(min=1, max=MAX_BULBS))], vol.Length(min=1, max=MAX_BULBS)
        ),
        vol.Required("look"): LOOK_SCHEMA,
    }
)
@websocket_api.async_response
async def ws_paint(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Change some bulbs and leave the rest as it is."""
    if (device := _device(hass, connection, msg)) is None:
        return
    entity_id = er.async_get(hass).async_get_entity_id(
        LIGHT_DOMAIN, DOMAIN, f"{msg['entry_id']}_main"
    )
    if not connection.user.permissions.check_entity(entity_id or "", POLICY_CONTROL):
        raise Unauthorized
    try:
        await device.async_paint(msg["bulbs"], msg["look"])
    except (HomeAssistantError, ValueError) as err:
        connection.send_error(msg["id"], websocket_api.ERR_HOME_ASSISTANT_ERROR, str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_effect",
        vol.Required("entry_id"): str,
        vol.Required("effect"): own.EFFECT_SCHEMA,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_effect(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Add an own effect or change one, wherever it is used."""
    if (device := _device(hass, connection, msg)) is None:
        return
    entry_id, effect = msg["entry_id"], msg["effect"]
    mine = list(device.own.values())
    old = next((e for e in mine if e["id"] == effect["id"]), None)
    taken = {"off", *effects.EFFECTS, *effects.LABELS.values(), *device.scenes}
    taken.update(e["name"] for e in mine if e is not old)
    if effect["name"].lower() in {name.lower() for name in taken}:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, f"{effect['name']} is already taken"
        )
        return
    if old is None and len(mine) >= 100:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "That's too many")
        return
    houses = hass.data[HOUSES]
    mine = [effect if e is old else e for e in mine] if old else [*mine, effect]
    await houses.async_save(entry_id, "effects", mine)
    try:
        await device.async_set_own(mine, changed=effect)
    except HomeAssistantError:
        pass  # it is saved; the lights just couldn't be reached
    if old and old["name"] != effect["name"]:
        names = [effect["name"] if n == old["name"] else n for n in houses.favorites(entry_id)]
        await houses.async_save(entry_id, "favorites", names)
        await _replace_in_collections(houses, entry_id, old["name"], effect["name"])
        await hass.data[CALENDARS][entry_id].async_rename_effect(old["name"], effect["name"])
    connection.send_result(msg["id"], _lists(houses, entry_id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/delete_effect",
        vol.Required("entry_id"): str,
        vol.Required("effect_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_effect(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if (device := _device(hass, connection, msg)) is None:
        return
    entry_id, houses = msg["entry_id"], hass.data[HOUSES]
    gone = next((e for e in device.own.values() if e["id"] == msg["effect_id"]), None)
    if gone is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown effect")
        return
    if used := hass.data[CALENDARS][entry_id].uses(gone["name"]):
        connection.send_error(
            msg["id"],
            websocket_api.ERR_NOT_ALLOWED,
            f"The calendar still uses it: {', '.join(dict.fromkeys(used))}",
        )
        return
    mine = [e for e in device.own.values() if e is not gone]
    await houses.async_save(entry_id, "effects", mine)
    names = [n for n in houses.favorites(entry_id) if n != gone["name"]]
    await houses.async_save(entry_id, "favorites", names)
    await _replace_in_collections(houses, entry_id, gone["name"], None)
    await device.async_set_own(mine)
    connection.send_result(msg["id"], _lists(houses, entry_id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_collections",
        vol.Required("entry_id"): str,
        vol.Required("collections"): COLLECTIONS_SCHEMA,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_collections(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "collections", msg["collections"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_joined",
        vol.Required("entry_id"): str,
        vol.Required("other"): str,
        vol.Required("join"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_joined(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Add a string with its own controller to a house, or take it out again."""
    houses, entry_id, other_id = hass.data[HOUSES], msg["entry_id"], msg["other"]
    if (device := _device(hass, connection, msg)) is None:
        return
    if (other := _device(hass, connection, {**msg, "entry_id": other_id})) is None:
        return
    joined = houses.get(entry_id, "joined", [])
    if msg["join"] == (other_id in joined):
        connection.send_result(msg["id"])
        return
    problem = None
    if msg["join"]:
        if other_id == entry_id or houses.get(other_id, "joined") or houses.joined_to(entry_id):
            problem = "These lights already have others joined to them"
        elif houses.joined_to(other_id):
            problem = "These lights are already joined to others"
        elif not device.lights or not other.lights:
            problem = "Set the number of bulbs of both first"
    if problem:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_ALLOWED, problem)
        return
    try:
        await device.async_stop_all()
    except HomeAssistantError:
        pass  # not reachable right now, which doesn't matter for this
    if msg["join"]:
        title = hass.config_entries.async_get_entry(other_id).title
        await houses.async_join(entry_id, device.light_count, other_id, title, other.lights)
    else:
        await houses.async_unjoin(entry_id, device.lights, other_id, _count_of(hass))
    for changed in (entry_id, other_id):
        await hass.data[CALENDARS][changed].async_links_changed()
        async_dispatcher_send(hass, signal(changed), "state")
    connection.send_result(msg["id"])


def _count_of(hass: HomeAssistant):
    def count(entry_id: str) -> int:
        entry = hass.config_entries.async_get_entry(entry_id)
        return int(entry.options.get(CONF_LIGHTS, entry.data.get(CONF_LIGHTS, 0))) if entry else 0

    return count


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_links",
        vol.Required("entry_id"): str,
        vol.Required("show"): bool,
        vol.Required("events"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_links(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Whether Home Assistant's Calendar shows the schedule, and whether events there count."""
    if _device(hass, connection, msg) is None:
        return
    houses, entry_id = hass.data[HOUSES], msg["entry_id"]
    before = houses.links(entry_id)
    await houses.async_save(entry_id, "links", {"show": msg["show"], "events": msg["events"]})
    if before["events"] != msg["events"]:
        await hass.data[CALENDARS][entry_id].async_links_changed()
    if before["show"] != msg["show"]:
        await hass.config_entries.async_reload(entry_id)  # adds or removes the calendar
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_tabs",
        vol.Required("entry_id"): str,
        vol.Required("hidden"): vol.All([vol.All(str, vol.Length(max=100))], vol.Length(max=100)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_tabs(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Which tabs of effects aren't shown."""
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "hidden_tabs", msg["hidden"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/teams",
        vol.Optional("league"): vol.Match(rf"^{sports.LEAGUE_PATTERN}\Z"),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_teams(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The leagues, or the teams in one."""
    if "league" not in msg:
        connection.send_result(msg["id"], [[key, name] for key, (name, _) in sports.LEAGUES.items()])
        return
    if teams := await sports.async_teams(hass, msg["league"]):
        connection.send_result(msg["id"], teams)
    else:
        connection.send_error(
            msg["id"], websocket_api.ERR_HOME_ASSISTANT_ERROR, "The teams couldn't be loaded. Try again later."
        )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_swatches",
        vol.Required("entry_id"): str,
        vol.Required("colors"): vol.All(
            [vol.All(str, vol.Match(r"^[0-9a-f]{6}\Z"))], vol.Length(max=36), vol.Unique()
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_swatches(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The colors next to the wheel."""
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "swatches", msg["colors"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/save_hidden_parts",
        vol.Required("entry_id"): str,
        vol.Required("hidden"): vol.All([vol.All(str, vol.Length(max=80))], vol.Length(max=300)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_hidden_parts(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Which pieces and groups aren't offered under "What to change"."""
    if _device(hass, connection, msg) is None:
        return
    await hass.data[HOUSES].async_save(msg["entry_id"], "hidden_parts", msg["hidden"])
    connection.send_result(msg["id"])


IMPORT_PROBLEMS = {
    "already_configured": "A calendar with this name or link has been added already",
    "forbidden": "The link was refused. Check that the calendar is shared, or use its secret link",
    "cannot_connect": "Nothing was found at this link. Check that it is complete",
    "timeout_connect": "The link didn't answer in time. Try again later",
    "invalid_ics_file": "This link doesn't lead to a calendar in iCal format",
}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/import_calendar",
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Required("url"): vol.All(str, vol.Strip, vol.Length(min=1, max=2000)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_import_calendar(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Add a calendar by its link, with Home Assistant's own Remote Calendar."""

    def fail(text: str) -> None:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, text)

    kind, separator, rest = msg["url"].partition("://")
    if not separator or kind.lower() not in ("webcal", "webcals", "http", "https"):
        fail("The link has to start with https:// or webcal://")
        return
    url = f"{'http' if kind.lower() == 'http' else 'https'}://{rest}"
    flows = hass.config_entries.flow
    try:
        result = await flows.async_init(
            "remote_calendar",
            context={"source": SOURCE_USER},
            data={"calendar_name": msg["name"], "url": url, "verify_ssl": True},
        )
    except (UnknownHandler, IntegrationNotFound, RequirementsNotFound):
        fail("This Home Assistant can't follow links to calendars. Update it first")
        return
    if result["type"] is FlowResultType.FORM:
        flows.async_abort(result["flow_id"])
        if result["step_id"] == "auth":
            fail(
                "This calendar needs a user name and password. Add it under Settings → Devices & "
                "services with Remote Calendar"
            )
            return
    if result["type"] is not FlowResultType.CREATE_ENTRY:
        reason = result.get("reason") or (result.get("errors") or {}).get("base")
        fail(IMPORT_PROBLEMS.get(reason, "The calendar couldn't be added"))
        return
    entities = er.async_entries_for_config_entry(er.async_get(hass), result["result"].entry_id)
    if not entities:
        fail("The calendar was added, but isn't ready yet. Try again in a few minutes")
        return
    connection.send_result(msg["id"], {"calendar": entities[0].entity_id, "name": msg["name"]})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/find_team",
        vol.Required("text"): vol.All(str, vol.Strip, vol.Length(min=3, max=60)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_find_team(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Teams and leagues of any kind with these words in their name."""
    if (found := await sports.async_find(hass, msg["text"])) is None:
        connection.send_error(
            msg["id"], websocket_api.ERR_UNKNOWN_ERROR, "ESPN can't be searched right now. Try again later"
        )
        return
    connection.send_result(msg["id"], found)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "govee_eaves/team",
        vol.Required("league"): vol.Match(rf"^{sports.LEAGUE_PATTERN}\Z"),
        vol.Required("team"): vol.Match(rf"^{sports.TEAM_PATTERN}\Z"),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_team(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """One team with its colors, if its games can be followed."""
    if (team := await sports.async_team(hass, msg["league"], msg["team"])) is None:
        connection.send_error(
            msg["id"], websocket_api.ERR_UNKNOWN_ERROR, "This team couldn't be loaded. Try again later"
        )
        return
    if not await sports.async_has_schedule(hass, msg["league"], msg["team"]):
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "ESPN gives no game schedule for this team, so it can't be followed"
        )
        return
    connection.send_result(msg["id"], team)
