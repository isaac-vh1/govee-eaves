"""The shape of the house: which pieces the light run is made of, in order from bulb 1."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .groups import parts_of

PIECES = ("straight", "peak", "slope_up", "slope_down", "up", "down", "corner", "gap", "string")
UNLIT = ("corner", "gap", "string")
SIDES = ("front", "right", "back", "left")
_PLACE = vol.All(int, vol.Range(min=-250, max=250))

PIECE_SCHEMA = vol.Schema(
    {
        vol.Required("type"): vol.In(PIECES),
        vol.Optional("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("name", default=""): vol.All(str, vol.Strip, vol.Length(max=60)),
        vol.Optional("bulbs", default=0): vol.All(int, vol.Range(min=0, max=255)),
        vol.Optional("angle", default=35): vol.All(vol.Coerce(float), vol.Range(min=5, max=75)),
        vol.Optional("length", default=4): vol.All(vol.Coerce(float), vol.Range(min=1, max=60)),
        # A corner in 3D: degrees around the outside of the house, or less than 0 for an
        # inside corner.
        vol.Optional("bend"): vol.All(int, vol.Range(min=-170, max=170)),
        # Where another string starts, counted in bulb spacings from the first bulb.
        vol.Optional("right"): _PLACE,
        vol.Optional("up"): _PLACE,
        vol.Optional("back"): _PLACE,
        vol.Optional("side"): vol.In(SIDES),
        vol.Optional("to_left"): cv.boolean,  # as seen when facing that side
    }
)
HOUSE_SCHEMA = vol.Schema(
    {
        vol.Required("pieces"): vol.All([PIECE_SCHEMA], vol.Length(min=1, max=60)),
        # Bulb 1 is at the right-hand end, seen from the street.
        vol.Optional("from_right", default=False): cv.boolean,
        vol.Optional("view", default="flat"): vol.In(("flat", "3d")),
    }
)


class Houses:
    """What the page saves for each set of lights: the house, groups, favorites and calendar."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, dict[str, Any]]] = Store(hass, 1, f"{DOMAIN}.houses")
        self._data: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        self._data = await self._store.async_load() or {}

    def house(self, entry_id: str, lights: int) -> dict[str, Any]:
        """The saved house, or one straight run until there is one."""
        house = self._data.get(entry_id, {}).get("house") or {
            "pieces": [PIECE_SCHEMA({"type": "straight", "bulbs": lights})],
            "from_right": False,
        }
        # Houses saved before 0.5.4 have no ids.
        pieces = [{"id": f"p{i}", **piece} for i, piece in enumerate(house["pieces"])]
        return {**house, "pieces": pieces}

    def parts(self, entry_id: str, lights: int) -> dict[str, tuple[str, list[int]]]:
        """The pieces and groups the lights can be controlled by."""
        return parts_of(self.house(entry_id, lights), self.get(entry_id, "groups", []), lights)

    @callback
    def set_soon(self, entry_id: str, key: str, value: Any) -> None:
        """For what changes often: written to disk a little later."""
        self._data.setdefault(entry_id, {})[key] = value
        self._store.async_delay_save(lambda: self._data, 5)

    def get(self, entry_id: str, key: str, default: Any = None) -> Any:
        return self._data.get(entry_id, {}).get(key, default)

    def favorites(self, entry_id: str) -> list[str]:
        return self._data.get(entry_id, {}).get("favorites", [])

    async def async_save(self, entry_id: str, key: str, value: Any) -> None:
        self._data.setdefault(entry_id, {})[key] = value
        await self._store.async_save(self._data)

    async def async_remove(self, entry_id: str) -> None:
        if self._data.pop(entry_id, None) is not None:
            await self._store.async_save(self._data)
