"""Govee Eave Lights: per-segment and per-light control of Govee permanent lights over LAN."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.components.light import ATTR_BRIGHTNESS as LIGHT_BRIGHTNESS
from homeassistant.components.light import ATTR_RGB_COLOR, EFFECT_OFF
from homeassistant.const import CONF_HOST, STATE_OFF, STATE_ON, Platform
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    ServiceCall,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import color as color_util

from . import discovery, effects, protocol, scenes
from .const import (
    ADDRESS_CHECK,
    ATTR_BLOCK,
    ATTR_BRIGHTNESS,
    ATTR_COLORS,
    ATTR_DEVICE_ID,
    ATTR_EFFECT,
    ATTR_GROUP,
    ATTR_HOLD,
    ATTR_LIGHTS,
    ATTR_REVERSE,
    ATTR_RGB,
    ATTR_SEGMENTS,
    ATTR_SPEED,
    ATTR_TURN_ON,
    CONF_BULB_MODE,
    CONF_FOLLOW,
    CONF_GOVEE_ID,
    CONF_HIDE_FOLLOWED,
    CONF_LIGHTS,
    CONF_MODEL,
    CONF_REPEAT,
    CONF_SEGMENT_ENTITIES,
    CONF_SEGMENTS,
    DEFAULT_REPEAT,
    DOMAIN,
    FOLLOW_SETTLE_MATTER,
    MANUFACTURER,
    MATTER_DOMAIN,
    MODELS,
    SERVICE_IDENTIFY_LIGHTS,
    SERVICE_IDENTIFY_SEGMENTS,
    SERVICE_SET_LIGHTS,
    SERVICE_SET_PATTERN,
    SERVICE_SET_SEGMENTS,
    SERVICE_STREAM_EFFECT,
    SERVICE_STREAM_LIGHTS,
    SERVICE_STREAM_PATTERN,
    SERVICE_STREAM_STOP,
    default_bulb_mode,
)
from .device import GoveeEavesDevice
from .panel import CALENDARS, HOUSES, async_setup_panel, signal
from .schedule import Calendar

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.LIGHT]


def _platforms(hass: HomeAssistant, entry: ConfigEntry) -> list[Platform]:
    """The calendar is only there when it is turned on, since it adds a page to the sidebar."""
    shown = hass.data[HOUSES].links(entry.entry_id)["show"]
    return [*PLATFORMS, Platform.CALENDAR] if shown else PLATFORMS

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type GoveeEavesConfigEntry = ConfigEntry[GoveeEavesDevice]


# --- config entry -----------------------------------------------------------------------


def entry_option(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Options override what was entered at setup."""
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: GoveeEavesConfigEntry) -> bool:
    model = entry_option(entry, CONF_MODEL, "")
    device = GoveeEavesDevice(
        hass,
        host=entry.data[CONF_HOST],
        segments=int(entry_option(entry, CONF_SEGMENTS)),
        lights=int(entry_option(entry, CONF_LIGHTS, 0)),
        repeat=int(entry_option(entry, CONF_REPEAT, DEFAULT_REPEAT)),
        bulb_mode=entry_option(entry, CONF_BULB_MODE, default_bulb_mode(model)),
    )
    device.entry_id = entry.entry_id
    await device.async_set_own(hass.data[HOUSES].get(entry.entry_id, "effects", []))

    def joined() -> list[tuple[int, GoveeEavesDevice | None]]:
        found = []
        for other_id in hass.data[HOUSES].get(entry.entry_id, "joined", []):
            if other := hass.config_entries.async_get_entry(other_id):
                running = other.state is ConfigEntryState.LOADED
                count = int(entry_option(other, CONF_LIGHTS, 0))
                found.append((count, other.runtime_data if running else None))
        return found

    device.joined = joined
    await device.async_start()
    entry.runtime_data = device
    # The device exists even without segment entities, so services can target it.
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer=MANUFACTURER,
        model=MODELS.get(model, {}).get("label", model),
        model_id=model if model in MODELS and model != "OTHER" else None,
        name=entry.title,
    )
    _remove_stale_segments(hass, entry, device.segment_count)
    await _follow_light(hass, entry, device)
    # The list belongs to one model, so there is none for "other" lights.
    sku = model if model in MODELS and model != "OTHER" else None
    scenes_outdated = False
    if sku:
        saved, scenes_outdated = await scenes.async_saved_scenes(hass, sku)
        device.set_scenes(saved)
    settings = _settings(entry)

    async def reload_if_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
        # A new address is already in use by then; reloading would stop an animation.
        if _settings(entry) != settings:
            await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(reload_if_changed))
    device.platforms = _platforms(hass, entry)
    if Platform.CALENDAR not in device.platforms:
        registry = er.async_get(hass)
        unique_id = f"{entry.entry_id}_schedule"
        if old := registry.async_get_entity_id(Platform.CALENDAR, DOMAIN, unique_id):
            registry.async_remove(old)
    await hass.config_entries.async_forward_entry_setups(entry, device.platforms)

    async def check(_now: datetime | None = None) -> None:
        nonlocal scenes_outdated
        await async_update_address(hass, entry, device)
        if sku and scenes_outdated:  # tried again next time if it fails
            reserved = {EFFECT_OFF, *effects.LABELS.values(), *device.own}
            if new := await scenes.async_download_scenes(hass, sku, reserved):
                scenes_outdated = False
                device.set_scenes(new)

    entry.async_create_background_task(hass, check(), "govee_eaves address and scene check")
    # Tell open pages what the lights show, starting now in case this is a reload.
    device.async_add_listener(
        lambda: async_dispatcher_send(hass, signal(entry.entry_id), "state")
    )
    device.on_frame = lambda: async_dispatcher_send(hass, signal(entry.entry_id), "frame")
    hass.loop.call_soon(async_dispatcher_send, hass, signal(entry.entry_id), "state")
    entry.async_on_unload(
        async_track_time_interval(
            hass, check, timedelta(seconds=ADDRESS_CHECK), cancel_on_shutdown=True
        )
    )
    houses = hass.data[HOUSES]
    # Mixes and animations are sent from here, so the lights lost them during a restart.
    layers = houses.get(entry.entry_id, "layers", [])
    if layers and device.power and device.on_before_restart:
        try:
            await device.async_show_layers(layers)
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.warning("Could not show the last look again: %s", err)
    followed = entry_option(entry, CONF_FOLLOW)
    state = hass.states.get(followed) if followed else None
    unknown = followed and (state is None or state.state not in (STATE_ON, STATE_OFF))
    if layers and unknown and device.on_before_restart:
        device.layers_to_restore = layers
    elif layers and not device.layers:
        houses.set_soon(entry.entry_id, "layers", [])  # or they'd return some other time
    device.on_layers = lambda shown: houses.set_soon(entry.entry_id, "layers", shown)
    calendar = Calendar(hass, entry.entry_id, device, houses)
    hass.data[CALENDARS][entry.entry_id] = calendar
    entry.async_on_unload(calendar.async_stop)
    await calendar.async_start()

    @callback
    def tell_main() -> None:
        """Once this is loaded: a house it is joined to may be showing something already."""
        main = hass.config_entries.async_get_entry(houses.joined_to(entry.entry_id) or "")
        if main and main.state is ConfigEntryState.LOADED:
            main.async_create_background_task(
                hass, main.runtime_data.async_member_ready(), "govee_eaves joined string"
            )

    hass.loop.call_soon(tell_main)
    return True


def _settings(entry: ConfigEntry) -> dict[str, Any]:
    """Everything that needs a reload when it changes."""
    data = {k: v for k, v in entry.data.items() if k not in (CONF_HOST, CONF_GOVEE_ID)}
    return {"title": entry.title, "data": data, "options": dict(entry.options)}


async def async_update_address(
    hass: HomeAssistant, entry: ConfigEntry, device: GoveeEavesDevice
) -> None:
    """Follow the controller to a new IP address. Lights that were set up by address get
    their Govee ID filled in the first time they're seen there."""
    found = await discovery.async_find_lights(hass)
    host, govee_id = entry.data[CONF_HOST], entry.data.get(CONF_GOVEE_ID)
    if govee_id:
        match = next((light for light in found if light.device_id == govee_id), None)
    else:
        match = next((light for light in found if light.ip == host), None)
    if match is None or (match.ip == host and govee_id):
        return
    if match.ip != host:
        _LOGGER.info("%s moved from %s to %s", entry.title, host, match.ip)
    device.host = match.ip
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_HOST: match.ip, CONF_GOVEE_ID: match.device_id}
    )


async def _follow_light(
    hass: HomeAssistant, entry: GoveeEavesConfigEntry, device: GoveeEavesDevice
) -> None:
    """Keep the main light in step with another integration's light for the same controller
    (Matter or "Govee lights local"), which knows the real on/off, brightness and color."""
    if not (followed := entry_option(entry, CONF_FOLLOW)):
        return
    registered = er.async_get(hass).async_get(followed)
    if registered and registered.platform == MATTER_DOMAIN:
        device.follow_settle = FOLLOW_SETTLE_MATTER
    set_hidden(hass, followed, entry_option(entry, CONF_HIDE_FOLLOWED, False))

    async def apply(new: State | None, old: State | None) -> None:
        if new is None or new.state not in (STATE_ON, STATE_OFF):
            return  # unavailable: keep what we had
        rgb = new.attributes.get(ATTR_RGB_COLOR)
        if old is not None and rgb == old.attributes.get(ATTR_RGB_COLOR):
            rgb = None
        await device.async_reported(
            new.state == STATE_ON, new.attributes.get(LIGHT_BRIGHTNESS), rgb
        )

    async def changed(event: Event[EventStateChangedData]) -> None:
        await apply(event.data["new_state"], event.data["old_state"])

    await apply(hass.states.get(followed), None)
    entry.async_on_unload(async_track_state_change_event(hass, [followed], changed))


def set_hidden(hass: HomeAssistant, entity_id: str, hidden: bool) -> None:
    """Hide or show the followed light. One the user hid themselves is left alone."""
    registry = er.async_get(hass)
    if (followed := registry.async_get(entity_id)) is None:
        return
    if hidden and followed.hidden_by is None:
        registry.async_update_entity(entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)
    elif not hidden and followed.hidden_by is er.RegistryEntryHider.INTEGRATION:
        registry.async_update_entity(entity_id, hidden_by=None)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if HOUSES in hass.data:
        houses = hass.data[HOUSES]
        if main := houses.joined_to(entry.entry_id):

            def count_of(entry_id: str) -> int:
                other = entry if entry_id == entry.entry_id else None
                other = other or hass.config_entries.async_get_entry(entry_id)
                return int(entry_option(other, CONF_LIGHTS, 0)) if other else 0

            await houses.async_unjoin(main, count_of(main), entry.entry_id, count_of)
        await houses.async_remove(entry.entry_id)
    if followed := entry_option(entry, CONF_FOLLOW):
        set_hidden(hass, followed, False)


def _remove_stale_segments(hass: HomeAssistant, entry: ConfigEntry, count: int) -> None:
    """Drop segment entities past the segment count, or all of them when switched off."""
    keep = count if entry_option(entry, CONF_SEGMENT_ENTITIES, False) else 0
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_segment_"
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.unique_id.startswith(prefix):
            try:
                seg = int(ent.unique_id[len(prefix):])
            except ValueError:
                continue
            if seg > keep:
                registry.async_remove(ent.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: GoveeEavesConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, entry.runtime_data.platforms)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


# --- service field validators ---------------------------------------------------------------


# Names that mean something brighter on lights than in web (CSS) colors: CSS "green" is
# a dark (0, 128, 0). Everything else falls back to Home Assistant's CSS color names.
LIGHT_COLORS: dict[str, protocol.RGB] = {
    "green": (0, 255, 0),
    "warmwhite": (255, 170, 80),
    "coolwhite": (200, 220, 255),
    "amber": (255, 140, 0),
    "off": (0, 0, 0),
}


def color(value: Any) -> protocol.RGB:
    """[255, 0, 0], "#ff0000" or a color name such as "red" or "warm white"."""
    if isinstance(value, str):
        text = value.strip()
        if (named := LIGHT_COLORS.get(text.lower().replace(" ", ""))) is not None:
            return named
        if text.startswith("#") and len(text) == 7:
            try:
                return protocol.clamp_rgb(bytes.fromhex(text[1:]))
            except ValueError as err:
                raise vol.Invalid(f"{value!r} is not a hex color") from err
        try:
            return protocol.clamp_rgb(color_util.color_name_to_rgb(text.replace(" ", "")))
        except ValueError as err:
            raise vol.Invalid(f"{value!r} is not a color name, #rrggbb or [r, g, b]") from err
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return protocol.clamp_rgb([int(c) for c in value])
        except (TypeError, ValueError) as err:
            raise vol.Invalid(f"{value!r} is not an [r, g, b] color") from err
    raise vol.Invalid(f"{value!r} is not a color name, #rrggbb or [r, g, b]")


def segment_list(value: Any) -> list[int]:
    """[1, 2, 3], 4, "1-5, 8" or "all"."""
    items = value if isinstance(value, list) else [value]
    result: set[int] = set()
    for item in items:
        if isinstance(item, int):
            result.add(item)
            continue
        for part in str(item).replace(";", ",").split(","):
            part = part.strip().lower()
            if not part:
                continue
            if part == "all":
                return []  # empty means every segment
            try:
                if "-" in part:
                    start, end = (int(p) for p in part.split("-", 1))
                    if end < start:
                        start, end = end, start
                    result.update(range(start, end + 1))
                else:
                    result.add(int(part))
            except ValueError as err:
                raise vol.Invalid(f"{part!r} is not a segment number or range like 1-5") from err
    if any(s < 1 for s in result):
        raise vol.Invalid("segments are numbered from 1")
    return sorted(result)


BASE = {vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string])}
BRIGHTNESS = vol.All(vol.Coerce(int), vol.Range(min=0, max=255))


def color_list(value: Any) -> Any:
    """A list of colors, also when typed as text: "red, green" or one color per line."""
    if isinstance(value, str):
        parts = (part.strip().removeprefix("- ").strip() for part in re.split(r"[,\n]", value))
        return [part for part in parts if part]
    return cv.ensure_list(value)


COLORS = vol.All(color_list, vol.Length(min=1), [color])

SET_SEGMENTS_SCHEMA = vol.Schema(
    {
        **BASE,
        vol.Required(ATTR_SEGMENTS): segment_list,
        vol.Required(ATTR_RGB): color,
        vol.Optional(ATTR_BRIGHTNESS, default=255): BRIGHTNESS,
        vol.Optional(ATTR_TURN_ON, default=True): cv.boolean,
    }
)
SET_PATTERN_SCHEMA = vol.Schema(
    {
        **BASE,
        vol.Required(ATTR_COLORS): COLORS,
        vol.Optional(ATTR_BLOCK, default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=56)),
        vol.Optional(ATTR_SEGMENTS, default=[]): segment_list,
        vol.Optional(ATTR_BRIGHTNESS, default=255): BRIGHTNESS,
        vol.Optional(ATTR_TURN_ON, default=True): cv.boolean,
    }
)
STREAM_LIGHTS_SCHEMA = vol.Schema(
    {
        **BASE,
        vol.Required(ATTR_COLORS): COLORS,
        vol.Optional(ATTR_BRIGHTNESS, default=255): BRIGHTNESS,
        vol.Optional(ATTR_HOLD, default=True): cv.boolean,
    }
)
STREAM_PATTERN_SCHEMA = STREAM_LIGHTS_SCHEMA.extend(
    {vol.Optional(ATTR_BLOCK, default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=255))}
)
STREAM_EFFECT_SCHEMA = vol.Schema(
    {
        **BASE,
        vol.Required(ATTR_EFFECT): vol.In(list(effects.EFFECTS)),
        vol.Optional(ATTR_COLORS): COLORS,
        vol.Optional(ATTR_SPEED, default=5): vol.All(
            vol.Coerce(float), vol.Range(min=0.2, max=25)
        ),
        vol.Optional(ATTR_BLOCK): vol.All(vol.Coerce(int), vol.Range(min=1, max=255)),
        vol.Optional(ATTR_BRIGHTNESS, default=255): BRIGHTNESS,
        vol.Optional(ATTR_REVERSE, default=False): cv.boolean,
    }
)
DEVICE_ONLY_SCHEMA = vol.Schema(BASE)
SET_LIGHTS_SCHEMA = vol.All(
    vol.Schema(
        {
            **BASE,
            vol.Optional(ATTR_GROUP): cv.string,
            vol.Optional(ATTR_LIGHTS): segment_list,
            vol.Exclusive(ATTR_RGB, "look"): color,
            vol.Exclusive(ATTR_EFFECT, "look"): cv.string,
            vol.Optional(ATTR_BRIGHTNESS, default=255): BRIGHTNESS,
        }
    ),
    cv.has_at_least_one_key(ATTR_GROUP, ATTR_LIGHTS),
    cv.has_at_least_one_key(ATTR_RGB, ATTR_EFFECT),
)

RED, BLUE, WHITE = (255, 0, 0), (0, 0, 255), (255, 255, 255)
AMBER, DIM = (255, 140, 0), (40, 40, 40)


# --- services -------------------------------------------------------------------------------


def _devices(hass: HomeAssistant, call: ServiceCall) -> list[GoveeEavesDevice]:
    registry = dr.async_get(hass)
    devices: list[GoveeEavesDevice] = []
    for device_id in call.data[ATTR_DEVICE_ID]:
        entry_device = registry.async_get(device_id)
        if entry_device is None:
            raise ServiceValidationError(f"Unknown device {device_id}")
        for entry_id in entry_device.config_entries:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry and entry.domain == DOMAIN and hasattr(entry, "runtime_data"):
                devices.append(entry.runtime_data)
                break
        else:
            raise ServiceValidationError(
                f"{entry_device.name_by_user or entry_device.name} "
                "is not a Govee Eave Lights device"
            )
    return devices


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_setup_panel(hass)

    async def set_segments(call: ServiceCall) -> None:
        rgb = protocol.scale(call.data[ATTR_RGB], call.data[ATTR_BRIGHTNESS])
        for dev in _devices(hass, call):
            segs = call.data[ATTR_SEGMENTS] or list(range(1, dev.segment_count + 1))
            await dev.async_set_segments(
                {s: rgb for s in segs}, turn_on=call.data[ATTR_TURN_ON], wait=True
            )

    async def set_pattern(call: ServiceCall) -> None:
        colors = [protocol.scale(c, call.data[ATTR_BRIGHTNESS]) for c in call.data[ATTR_COLORS]]
        for dev in _devices(hass, call):
            segs = call.data[ATTR_SEGMENTS] or list(range(1, dev.segment_count + 1))
            dev.check_segments(segs)
            painted = protocol.expand_pattern(colors, len(segs), call.data[ATTR_BLOCK])
            await dev.async_set_segments(
                dict(zip(segs, painted, strict=True)), turn_on=call.data[ATTR_TURN_ON], wait=True
            )

    async def identify_segments(call: ServiceCall) -> None:
        """Segment 1 red, the last segment blue, white and amber between: count the bands."""
        for dev in _devices(hass, call):
            n = dev.segment_count
            colors = {s: (WHITE if s % 2 else AMBER) for s in range(1, n + 1)}
            colors[1] = RED
            if n > 1:
                colors[n] = BLUE
            await dev.async_set_segments(colors, wait=True)

    async def stream_lights(call: ServiceCall) -> None:
        colors = [protocol.scale(c, call.data[ATTR_BRIGHTNESS]) for c in call.data[ATTR_COLORS]]
        for dev in _devices(hass, call):
            count = dev.check_stream()
            frame = (colors + [(0, 0, 0)] * count)[:count]  # pad with off, or cut to the run
            await dev.async_stream(frame, hold=call.data[ATTR_HOLD])

    async def stream_pattern(call: ServiceCall) -> None:
        colors = [protocol.scale(c, call.data[ATTR_BRIGHTNESS]) for c in call.data[ATTR_COLORS]]
        for dev in _devices(hass, call):
            count = dev.check_stream()
            frame = protocol.expand_pattern(colors, count, call.data[ATTR_BLOCK])
            await dev.async_stream(frame, hold=call.data[ATTR_HOLD])

    async def identify_lights(call: ServiceCall) -> None:
        """Light 1 red, the last light blue, dim white between. If red and blue are each a
        single bulb at the very ends, the light count is right and streaming works."""
        for dev in _devices(hass, call):
            count = dev.check_stream()
            frame = [DIM] * count
            frame[0] = RED
            if count > 1:
                frame[-1] = BLUE
            await dev.async_stream(frame, hold=True)

    async def stream_effect(call: ServiceCall) -> None:
        """Start an animation. It runs in the background until Stop streaming, a segment
        change, or another streaming action."""
        name = call.data[ATTR_EFFECT]
        colors = call.data.get(ATTR_COLORS) or effects.DEFAULT_COLORS[name]
        colors = [protocol.scale(c, call.data[ATTR_BRIGHTNESS]) for c in colors]
        for dev in _devices(hass, call):
            frames = effects.make_effect(
                name,
                dev.check_stream(),
                colors,
                call.data.get(ATTR_BLOCK),
                call.data[ATTR_REVERSE],
            )
            await dev.async_start_effect(name, frames, 1 / call.data[ATTR_SPEED])

    async def stream_stop(call: ServiceCall) -> None:
        for dev in _devices(hass, call):
            await dev.async_stop_showing()

    async def set_lights(call: ServiceCall) -> None:
        """A color or animation on a piece of the house, a group, or bulbs by number."""
        for dev in _devices(hass, call):
            count = dev.check_stream()
            bulbs = set(call.data.get(ATTR_LIGHTS) or ())
            if ATTR_LIGHTS in call.data and not bulbs:  # "all"
                bulbs = set(range(1, count + 1))
            if name := call.data.get(ATTR_GROUP):
                parts = hass.data[HOUSES].parts(dev.entry_id, count).values()
                found = [b for label, b in parts if label.lower() == name.strip().lower()]
                if not found:
                    names = ", ".join(label for label, _ in parts)
                    raise ServiceValidationError(f"There is no group {name!r}; there are: {names}")
                bulbs.update(*found)
            if wrong := [b for b in bulbs if b > count]:
                raise ServiceValidationError(
                    f"Light {min(wrong)} doesn't exist: these lights are set up with {count}"
                )
            if effect := call.data.get(ATTR_EFFECT):
                names = {name.lower(): name for name in dev.animations}
                name = effects.LABELS.get(effect) or names.get(effect.strip().lower())
                if name is None:
                    raise ServiceValidationError(
                        f"There is no animation {effect!r}; there are: {', '.join(names.values())}"
                    )
                look = {"type": "effect", "effect": name}
            else:
                rgb = protocol.scale(call.data[ATTR_RGB], call.data[ATTR_BRIGHTNESS])
                look = {"type": "color", "rgb": rgb}
            await dev.async_paint(sorted(bulbs), look)

    for name, handler, schema in (
        (SERVICE_SET_SEGMENTS, set_segments, SET_SEGMENTS_SCHEMA),
        (SERVICE_SET_PATTERN, set_pattern, SET_PATTERN_SCHEMA),
        (SERVICE_IDENTIFY_SEGMENTS, identify_segments, DEVICE_ONLY_SCHEMA),
        (SERVICE_STREAM_LIGHTS, stream_lights, STREAM_LIGHTS_SCHEMA),
        (SERVICE_STREAM_PATTERN, stream_pattern, STREAM_PATTERN_SCHEMA),
        (SERVICE_IDENTIFY_LIGHTS, identify_lights, DEVICE_ONLY_SCHEMA),
        (SERVICE_STREAM_EFFECT, stream_effect, STREAM_EFFECT_SCHEMA),
        (SERVICE_STREAM_STOP, stream_stop, DEVICE_ONLY_SCHEMA),
        (SERVICE_SET_LIGHTS, set_lights, SET_LIGHTS_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, _wrap(handler), schema=schema)
    return True


def _wrap(handler):
    """Turn validation problems from the device into errors shown in the UI."""

    async def run(call: ServiceCall) -> None:
        try:
            await handler(call)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    return run
