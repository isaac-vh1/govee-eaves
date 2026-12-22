"""One light for the whole run, and optionally one per segment."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GoveeEavesConfigEntry, effects, entry_option
from .const import CONF_FOLLOW, CONF_SEGMENT_ENTITIES, DOMAIN
from .device import GoveeEavesDevice
from .protocol import RGB, scale

OFF: RGB = (0, 0, 0)
ANIMATION_INTERVAL = 0.2  # seconds per step when started from the effect list


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoveeEavesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device = entry.runtime_data
    async_add_entities([EavesLight(entry, device)])
    if not entry_option(entry, CONF_SEGMENT_ENTITIES, False):
        return
    async_add_entities(
        SegmentLight(entry, device, seg) for seg in range(1, device.segment_count + 1)
    )


def split_color(rgb: RGB) -> tuple[RGB, int]:
    """A sent color back into (full-brightness color, brightness)."""
    peak = max(rgb)
    if peak == 0:
        return (255, 255, 255), 0
    return tuple(round(c * 255 / peak) for c in rgb), peak  # type: ignore[return-value]


class EavesLight(LightEntity, RestoreEntity):
    """The whole run as one light, with the animations and Govee's scenes as effects."""

    _attr_has_entity_name = True
    _attr_name = None  # named after the device
    _attr_should_poll = False
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, entry: GoveeEavesConfigEntry, device: GoveeEavesDevice) -> None:
        self._device = device
        self._attr_unique_id = f"{entry.entry_id}_main"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._followed = bool(entry_option(entry, CONF_FOLLOW))
        self._attr_assumed_state = not self._followed

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if not self._followed and (last := await self.async_get_last_state()) is not None:
            self._device.power = last.state == STATE_ON
            if rgb := last.attributes.get(ATTR_RGB_COLOR):
                self._device.rgb = tuple(rgb)  # type: ignore[assignment]
            if (bri := last.attributes.get(ATTR_BRIGHTNESS)) is not None:
                self._device.brightness = int(bri)
        self.async_on_remove(self._device.async_add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        return self._device.power

    @property
    def rgb_color(self) -> RGB:
        return self._device.rgb

    @property
    def brightness(self) -> int:
        return self._device.brightness

    @property
    def effect_list(self) -> list[str] | None:
        """Animations need a bulb count. Scenes appear once their list is downloaded."""
        animations = effects.LABELS.values() if self._device.light_count else ()
        names = [*animations, *self._device.scenes]
        return [EFFECT_OFF, *names] if names else None

    @property
    def supported_features(self) -> LightEntityFeature:
        return LightEntityFeature.EFFECT if self.effect_list else LightEntityFeature(0)

    @property
    def effect(self) -> str | None:
        if not self.effect_list:
            return None
        return self._device.scene or effects.LABELS.get(self._device.effect or "", EFFECT_OFF)

    async def async_turn_on(self, **kwargs: Any) -> None:
        name = kwargs.get(ATTR_EFFECT)
        if ATTR_RGB_COLOR in kwargs:
            await self._device.async_set_solid(kwargs[ATTR_RGB_COLOR])
        elif name == EFFECT_OFF:
            await self._device.async_set_solid(self._device.rgb)
        elif name in self._device.scenes:
            await self._device.async_play_scene(name)
        elif name is not None:
            key = next((k for k, label in effects.LABELS.items() if label == name), None)
            if key is None:
                raise ServiceValidationError(f"These lights have no effect called {name!r}")
            frames = effects.make_effect(key, self._device.check_stream())
            await self._device.async_start_effect(key, frames, ANIMATION_INTERVAL)
        elif not self.is_on or not kwargs:
            await self._device.async_turn_on()
        if ATTR_BRIGHTNESS in kwargs:
            await self._device.async_set_brightness(kwargs[ATTR_BRIGHTNESS])

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._device.async_turn_off()


class SegmentLight(LightEntity, RestoreEntity):
    """A segment of the run. State is what Home Assistant last sent: the controller can't
    report segment colors over LAN, and the Govee app or a scene can change them unseen."""

    _attr_has_entity_name = True
    _attr_assumed_state = True
    _attr_should_poll = False
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, entry: GoveeEavesConfigEntry, device: GoveeEavesDevice, seg: int) -> None:
        self._device = device
        self._seg = seg
        self._attr_unique_id = f"{entry.entry_id}_segment_{seg}"
        self._attr_translation_key = "segment"
        self._attr_translation_placeholders = {"number": str(seg)}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._attr_extra_state_attributes = {"segment": seg}
        self._rgb: RGB = (255, 255, 255)
        self._brightness = 255
        self._on = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._on = last.state == STATE_ON
            if rgb := last.attributes.get(ATTR_RGB_COLOR):
                self._rgb = tuple(rgb)  # type: ignore[assignment]
            if (bri := last.attributes.get(ATTR_BRIGHTNESS)) is not None:
                self._brightness = int(bri)
        self.async_on_remove(self._device.async_add_listener(self._device_changed))

    @callback
    def _device_changed(self) -> None:
        sent = self._device.segment_colors.get(self._seg)
        if sent is None:
            return  # unknown (never set, or a stream is showing): keep what we had
        if sent == self._sent_color():
            return
        if sent == OFF:
            self._on = False
        else:
            self._rgb, self._brightness = split_color(sent)
            self._on = True
        self.async_write_ha_state()

    def _sent_color(self) -> RGB:
        return scale(self._rgb, self._brightness) if self._on else OFF

    @property
    def is_on(self) -> bool:
        return self._on

    @property
    def rgb_color(self) -> RGB:
        return self._rgb

    @property
    def brightness(self) -> int:
        return self._brightness

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_RGB_COLOR in kwargs:
            self._rgb = tuple(kwargs[ATTR_RGB_COLOR])  # type: ignore[assignment]
        if ATTR_BRIGHTNESS in kwargs:
            self._brightness = kwargs[ATTR_BRIGHTNESS]
        if self._brightness == 0:
            self._brightness = 255
        self._on = True
        self.async_write_ha_state()
        await self._device.async_set_segments({self._seg: self._sent_color()})

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._on = False
        self.async_write_ha_state()
        await self._device.async_set_segments({self._seg: OFF}, turn_on=False)
