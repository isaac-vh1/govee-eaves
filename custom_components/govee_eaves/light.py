"""One light entity per segment, so segments can go on dashboards, in groups and in scenes."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GoveeEavesConfigEntry, entry_option
from .const import CONF_SEGMENT_ENTITIES, DOMAIN
from .device import GoveeEavesDevice
from .protocol import RGB, scale

OFF: RGB = (0, 0, 0)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoveeEavesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if not entry_option(entry, CONF_SEGMENT_ENTITIES, True):
        return
    device = entry.runtime_data
    async_add_entities(
        SegmentLight(entry, device, seg) for seg in range(1, device.segment_count + 1)
    )


def split_color(rgb: RGB) -> tuple[RGB, int]:
    """A sent color back into (full-brightness color, brightness)."""
    peak = max(rgb)
    if peak == 0:
        return (255, 255, 255), 0
    return tuple(round(c * 255 / peak) for c in rgb), peak  # type: ignore[return-value]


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
