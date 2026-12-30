"""The light schedule in Home Assistant's own Calendar, when that is turned on in House setup."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from . import GoveeEavesConfigEntry
from .const import DOMAIN
from .panel import CALENDARS
from .schedule import Calendar, Slot, changed_signal, is_off


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeEavesConfigEntry, async_add_entities
) -> None:
    async_add_entities([LightSchedule(entry)])


def _event(slot: Slot) -> CalendarEvent:
    look = slot.rule["look"]
    if is_off(look):
        shows = "Lights off"
    else:
        shows = {"off": "Off", "color": "One color"}.get(look["type"], look["effect"])
        if look["type"] != "off":
            shows += f", {look['brightness']}%"
        if look.get("parts"):
            shows += ", with something else on part of the house"
    return CalendarEvent(
        start=dt_util.as_local(slot.start),
        end=dt_util.as_local(slot.end),
        summary=slot.rule["name"],
        description=shows,
    )


class LightSchedule(CalendarEntity):
    """What the rules on the Calendar tab come down to. It is changed there, not here."""

    _attr_has_entity_name = True
    _attr_translation_key = "schedule"
    _attr_should_poll = False

    def __init__(self, entry: GoveeEavesConfigEntry) -> None:
        self._entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_schedule"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._event: CalendarEvent | None = None

    @property
    def _calendar(self) -> Calendar | None:
        return self.hass.data[CALENDARS].get(self._entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def changed() -> None:
            current, following = self._calendar.now_and_next()
            slot = current or following
            self._event = _event(slot) if slot else None
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(self.hass, changed_signal(self._entry_id), changed)
        )

    @property
    def event(self) -> CalendarEvent | None:
        return self._event

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        if (calendar := self._calendar) is None:
            return []
        # A window can begin the evening before.
        first = dt_util.as_local(start_date).date() - timedelta(days=2)
        slots = calendar.plan(first, dt_util.as_local(end_date).date())
        return [_event(s) for s in slots if s.end > start_date and s.start < end_date]
