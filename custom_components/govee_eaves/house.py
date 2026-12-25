"""The shape of the house: which pieces the light run is made of, in order from bulb 1."""

from __future__ import annotations

from collections.abc import Callable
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
_SPOT = vol.All(vol.Coerce(float), vol.Range(min=-1000, max=1000))
# Where a piece starts when it doesn't go on from the piece before it, in bulb spacings.
SPOT_SCHEMA = vol.Schema(
    {
        vol.Required("right"): _SPOT,
        vol.Required("up"): _SPOT,
        vol.Required("back"): _SPOT,
        # 0 goes right along the front, 90 goes back along the right side.
        vol.Optional("heading", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=360)),
        # The house is on the right-hand side of the string instead of the left.
        vol.Optional("to_left", default=False): cv.boolean,
    }
)

PIECE_SCHEMA = vol.Schema(
    {
        vol.Required("type"): vol.In(PIECES),
        vol.Optional("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("name", default=""): vol.All(str, vol.Strip, vol.Length(max=60)),
        vol.Optional("bulbs", default=0): vol.All(int, vol.Range(min=0, max=1000)),
        vol.Optional("angle", default=35): vol.All(vol.Coerce(float), vol.Range(min=5, max=75)),
        vol.Optional("length", default=4): vol.All(vol.Coerce(float), vol.Range(min=1, max=250)),
        vol.Optional("at"): SPOT_SCHEMA,
        vol.Optional("dark"): cv.boolean,  # part of the house without lights, `length` long
        # A corner in 3D: degrees around the outside of the house, or less than 0 for an
        # inside corner.
        vol.Optional("bend"): vol.All(int, vol.Range(min=-170, max=170)),
        # From before 0.5.7: where another string starts, counted in bulb spacings from the first bulb.
        vol.Optional("right"): _PLACE,
        vol.Optional("up"): _PLACE,
        vol.Optional("back"): _PLACE,
        vol.Optional("side"): vol.In(SIDES),
        vol.Optional("to_left"): cv.boolean,  # as seen when facing that side
    }
)
HOUSE_SCHEMA = vol.Schema(
    {
        vol.Required("pieces"): vol.All([PIECE_SCHEMA], vol.Length(min=1, max=200)),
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

    def joined_to(self, entry_id: str) -> str | None:
        """The lights whose house this string is part of."""
        for main, data in self._data.items():
            if entry_id in data.get("joined", []):
                return main
        return None

    async def async_join(
        self, main: str, lights: int, other: str, title: str, other_lights: int
    ) -> None:
        """Put another string after the ``lights`` bulbs there are, above the house until the
        user moves it."""
        house = self.house(main, lights)
        left = lights - sum(piece["bulbs"] for piece in house["pieces"])
        pieces = list(house["pieces"])
        if left > 0:  # its bulbs have to come after all of ours
            pieces.append(PIECE_SCHEMA({"id": f"rest-{other}", "type": "straight", "bulbs": left}))
        added = [{**p, "id": f"{other}-{p['id']}"} for p in self.house(other, other_lights)["pieces"]]
        spot = added[0].get("at") or {"right": 0, "back": 0, "up": 0}
        added[0] = {**added[0], "at": SPOT_SCHEMA({**spot, "up": spot["up"] + 12})}
        mark = PIECE_SCHEMA({"id": f"joined-{other}", "type": "string", "name": title[:60]})
        self._data.setdefault(main, {}).update(
            house={**house, "pieces": [*pieces, mark, *added]},
            joined=[*self.get(main, "joined", []), other],
            layers=[],
        )
        await self._store.async_save(self._data)

    async def async_unjoin(
        self, main: str, lights: int, other: str, count_of: Callable[[str], int]
    ) -> None:
        """Take a string out again, with its pieces. Bulbs after it move up."""
        joined = self.get(main, "joined", [])
        before = joined[: joined.index(other)]
        first = lights + sum(count_of(entry_id) for entry_id in before) + 1
        after = first + count_of(other)
        data, pieces, bulb = self._data[main], [], 1
        for piece in data.get("house", {}).get("pieces", []):
            end = bulb + piece["bulbs"]
            kept = piece["bulbs"] - max(0, min(end, after) - max(bulb, first))
            bulb = end
            if piece.get("id") != f"joined-{other}" and (kept or not piece["bulbs"]):
                pieces.append({**piece, "bulbs": kept})
        if pieces:
            data["house"] = {**data["house"], "pieces": pieces}
        else:
            data.pop("house", None)
        data["groups"] = [
            {
                **group,
                "bulbs": [
                    b if b < first else b - (after - first)
                    for b in group["bulbs"]
                    if not first <= b < after
                ],
            }
            for group in data.get("groups", [])
        ]
        data["joined"] = [entry_id for entry_id in joined if entry_id != other]
        data["layers"] = []
        await self._store.async_save(self._data)

    @callback
    def set_soon(self, entry_id: str, key: str, value: Any) -> None:
        """For what changes often: written to disk a little later."""
        self._data.setdefault(entry_id, {})[key] = value
        self._store.async_delay_save(lambda: self._data, 5)

    def get(self, entry_id: str, key: str, default: Any = None) -> Any:
        return self._data.get(entry_id, {}).get(key, default)

    def links(self, entry_id: str) -> dict[str, bool]:
        """What is shared with Home Assistant's own calendars."""
        return {"show": False, "events": False, **self.get(entry_id, "links", {})}

    def favorites(self, entry_id: str) -> list[str]:
        return self._data.get(entry_id, {}).get("favorites", [])

    async def async_save(self, entry_id: str, key: str, value: Any) -> None:
        self._data.setdefault(entry_id, {})[key] = value
        await self._store.async_save(self._data)

    async def async_remove(self, entry_id: str) -> None:
        if self._data.pop(entry_id, None) is not None:
            await self._store.async_save(self._data)
