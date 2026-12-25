"""Parts of the run: the pieces of the house, its strings, the user's own groups, and groups
of groups.

A part is named by a reference: ``piece:<id>``, ``string:<id>`` or ``group:<id>``. Bulbs are
numbered from 1.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Any

import voluptuous as vol

LABELS = {
    "straight": "Straight run",
    "peak": "Peak",
    "slope_up": "Slope up",
    "slope_down": "Slope down",
    "up": "Straight up",
    "down": "Straight down",
}

MAX_BULBS = 2000  # of all joined strings together

GROUP_SCHEMA = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Optional("bulbs", default=list): [vol.All(int, vol.Range(min=1, max=MAX_BULBS))],
        vol.Optional("parts", default=list): vol.All([str], vol.Length(max=100)),
    }
)


def _no_circles(groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    inside = {f"group:{g['id']}": g["parts"] for g in groups}
    if len(inside) != len(groups):
        raise vol.Invalid("two groups have the same id")

    def reaches(start: str, ref: str, seen: set[str]) -> bool:
        for part in inside.get(ref, ()):
            if part == start:
                return True
            if part not in seen:
                seen.add(part)
                if reaches(start, part, seen):
                    return True
        return False

    for group in groups:
        if reaches(ref := f"group:{group['id']}", ref, set()):
            raise vol.Invalid(f"{group['name']} would contain itself")
    return groups


GROUPS_SCHEMA = vol.All([GROUP_SCHEMA], vol.Length(max=100), _no_circles)


def strings_of(house: dict[str, Any], lights: int) -> dict[str, tuple[str, list[int]]]:
    """The strings, when there are several. The first can do without a mark of its own."""
    strings: list[tuple[str, str, list[int]]] = [("start", "", [])]
    bulb = 1
    for piece in house["pieces"]:
        if piece["type"] == "string":
            strings.append((piece["id"], piece.get("name", ""), []))
        after = bulb + piece["bulbs"]
        strings[-1][2].extend(b for b in range(bulb, after) if b <= lights)
        bulb = after
    lit = [string for string in strings if string[2]]
    if len(lit) < 2:
        return {}
    return {
        f"string:{ref}": (name or f"String {number}", bulbs)
        for number, (ref, name, bulbs) in enumerate(lit, start=1)
    }


def parts_of(
    house: dict[str, Any], groups: Sequence[dict[str, Any]], lights: int
) -> dict[str, tuple[str, list[int]]]:
    """{reference: (name, bulbs)} for every piece and string with bulbs and every group."""
    found: dict[str, tuple[str, list[int]]] = {}
    lit = [p for p in house["pieces"] if p["bulbs"]]
    totals = Counter(p["type"] for p in lit)
    numbers: Counter[str] = Counter()
    first = 1
    for piece in lit:
        numbers[piece["type"]] += 1
        name = piece.get("name") or LABELS[piece["type"]]
        if not piece.get("name") and totals[piece["type"]] > 1:
            name = f"{name} {numbers[piece['type']]}"
        after = first + piece["bulbs"]
        found[f"piece:{piece['id']}"] = (name, [b for b in range(first, after) if b <= lights])
        first = after
    found |= strings_of(house, lights)
    by_ref = {f"group:{g['id']}": g for g in groups}

    def collect(ref: str, seen: frozenset[str]) -> set[int]:
        if ref in found:
            return set(found[ref][1])
        if ref in seen or (group := by_ref.get(ref)) is None:
            return set()  # deleted since
        bulbs = {b for b in group["bulbs"] if b <= lights}
        return bulbs.union(*(collect(part, seen | {ref}) for part in group["parts"]))

    mine = {ref: (g["name"], sorted(collect(ref, frozenset()))) for ref, g in by_ref.items()}
    return found | mine
