"""The calendar: rules in order of priority, and the changes made to certain days.

A rule with hours switches the lights on (or off) between them. A rule without hours only
changes the look while another rule has the lights on, such as a Christmas theme for all of
December. Where rules overlap the first one in the list wins, and changes to certain
days come before every rule.
"""

from __future__ import annotations

import asyncio
import copy
import heapq
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.const import EVENT_CORE_CONFIG_UPDATE, STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from . import mix, sports
from .device import GoveeEavesDevice
from .house import Houses

_LOGGER = logging.getLogger(__name__)

RETRY = timedelta(minutes=1)
READ_EVERY = timedelta(minutes=15)
READ_AHEAD = timedelta(days=100)
DAY = timedelta(days=1)


# --- what a saved rule looks like ---------------------------------------------------------


def _matching(pattern: str, message: str) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise vol.Invalid(message)
        return value

    return check


def _month_day(value: Any) -> str:
    try:
        date.fromisoformat(f"2024-{value}")  # a leap year, so 02-29 is allowed
    except ValueError as err:
        raise vol.Invalid("expected a month and day like 12-01") from err
    return _matching(r"\d\d-\d\d", "expected a month and day like 12-01")(value)


def _date(value: Any) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as err:
        raise vol.Invalid("expected a date like 2026-12-24") from err


def _complete_look(look: dict[str, Any]) -> dict[str, Any]:
    if look["type"] == "effect" and not look["effect"]:
        raise vol.Invalid("pick an effect")
    return look


# Something else on part of the house.
PART_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required("part"): vol.All(str, vol.Length(max=80)),
            vol.Required("type"): vol.In(("color", "effect", "off")),
            vol.Optional("rgb", default=[255, 170, 80]): vol.All(
                [vol.All(int, vol.Range(min=0, max=255))], vol.Length(min=3, max=3)
            ),
            vol.Optional("effect", default=""): vol.All(str, vol.Length(max=100)),
        }
    ),
    _complete_look,
)


MOMENT_SCHEMA = vol.Schema(
    {
        vol.Required("type"): vol.In(("time", "sunset", "sunrise")),
        vol.Optional("time", default="00:00"): _matching(
            r"([01]\d|2[0-3]):[0-5]\d", "expected a time like 23:00"
        ),
        # Minutes after sunset or sunrise; negative is before.
        vol.Optional("offset", default=0): vol.All(int, vol.Range(min=-240, max=240)),
    }
)
LOOK_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required("type"): vol.In(("color", "effect", "off")),
            vol.Optional("rgb", default=[255, 170, 80]): vol.All(
                [vol.All(int, vol.Range(min=0, max=255))], vol.Length(min=3, max=3)
            ),
            vol.Optional("effect", default=""): vol.All(str, vol.Length(max=100)),
            vol.Optional("brightness", default=100): vol.All(int, vol.Range(min=1, max=100)),
            vol.Optional("parts"): vol.All([PART_SCHEMA], vol.Length(max=20)),
        }
    ),
    _complete_look,
)


def _dates_in_order(rule: dict[str, Any]) -> dict[str, Any]:
    if rule["until"] and (not rule["date"] or rule["until"] < rule["date"]):
        raise vol.Invalid("the last day is before the first")
    return rule


def _hours_for_events(rule: dict[str, Any]) -> dict[str, Any]:
    if rule["event"] and rule["date"]:
        raise vol.Invalid("a change to certain days can't follow a calendar")
    if rule["event"] and rule["event"]["when"] in ("event", "span") and not rule["hours"]:
        raise vol.Invalid("set the hours for all-day events")
    if rule["game"] and rule["game"]["when"] == "span" and not rule["hours"]:
        raise vol.Invalid("set the hours to compare with the game")
    if rule["event"] and (when := rule["event"]["when"]) in ("before", "after"):
        if not rule["event"][when]:
            raise vol.Invalid(f"set the minutes {when} the event")
    if rule["game"] and (rule["date"] or rule["event"]):
        raise vol.Invalid("a rule for a team can't also follow days or a calendar")
    return rule


# For "span", one stretch around a game or an event. It starts at the rule's hours or "before"
# minutes ahead, whichever is first or last, and stops in the same way with "after".
WHICHEVER = {
    vol.Optional("begin", default="first"): vol.In(("first", "last")),
    vol.Optional("finish", default="last"): vol.In(("first", "last")),
}

# Events in one of Home Assistant's calendars decide when, instead of days and season.
EVENT_SCHEMA = vol.Schema(
    {
        vol.Required("calendar"): _matching(r"calendar\.[a-z0-9_]+", "expected a calendar"),
        # What the title has to contain. Empty is any event.
        vol.Optional("text", default=""): vol.All(str, vol.Strip, vol.Length(max=100)),
        # "event": as long as it lasts, with the rule's hours for all-day events.
        # "day": on its days, with the rule's hours or as a theme.
        # "before" and "after": only that many minutes up to its start, or from its end.
        vol.Optional("when", default="event"): vol.In(
            ("event", "day", "before", "after", "span")
        ),
        # Minutes to start before the event and to go on after it.
        vol.Optional("before", default=0): vol.All(int, vol.Range(min=0, max=720)),
        vol.Optional("after", default=0): vol.All(int, vol.Range(min=0, max=720)),
        **WHICHEVER,
    }
)

# The games of a team decide when.
GAME_SCHEMA = vol.Schema(
    {
        vol.Required("league"): _matching(sports.LEAGUE_PATTERN, "expected a league"),
        vol.Required("team"): _matching(sports.TEAM_PATTERN, "expected a team"),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=80)),
        # "day": on days with a game, with the rule's hours or as a theme.
        # "before" and "win": for "minutes" up to the start, or after winning.
        vol.Required("when"): vol.In(("day", "before", "during", "win", "span")),
        vol.Optional("minutes", default=60): vol.All(int, vol.Range(min=1, max=720)),
        vol.Optional("before", default=60): vol.All(int, vol.Range(min=0, max=720)),
        vol.Optional("after", default=0): vol.All(int, vol.Range(min=0, max=720)),
        **WHICHEVER,
    }
)

RULE_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required("id"): vol.All(str, vol.Length(min=1, max=64)),
            vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
            vol.Optional("enabled", default=True): bool,
            # A change to one day, or to every day up to "until". Days and season don't apply then.
            vol.Optional("date", default=None): vol.Any(None, _date),
            vol.Optional("until", default=None): vol.Any(None, _date),
            vol.Optional("days", default=lambda: list(range(7))): vol.All(  # Monday is 0
                [vol.All(int, vol.Range(min=0, max=6))], vol.Length(min=1, max=7)
            ),
            # Every year between these dates, both included. It may run over New Year.
            vol.Optional("season", default=None): vol.Any(
                None, {vol.Required("from"): _month_day, vol.Required("to"): _month_day}
            ),
            vol.Optional("hours", default=None): vol.Any(
                None, {vol.Required("start"): MOMENT_SCHEMA, vol.Required("end"): MOMENT_SCHEMA}
            ),
            vol.Optional("event", default=None): vol.Any(None, EVENT_SCHEMA),
            vol.Optional("game", default=None): vol.Any(None, GAME_SCHEMA),
            vol.Required("look"): LOOK_SCHEMA,
        }
    ),
    _dates_in_order,
    _hours_for_events,
)


def _different_ids(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len({rule["id"] for rule in rules}) != len(rules):
        raise vol.Invalid("two rules have the same id")
    return rules


RULES_SCHEMA = vol.All([RULE_SCHEMA], vol.Length(max=300), _different_ids)


# --- working out what shows when ------------------------------------------------------------


@dataclass
class Slot:
    """A stretch of time in which one rule decides."""

    start: datetime
    end: datetime
    day: date  # the day it belongs to, also after midnight
    rule: dict[str, Any]

    @property
    def key(self) -> str:
        """Changes when the lights have to change."""
        return json.dumps([self.rule["id"], self.day.isoformat(), self.rule["look"]])


def _looks(look: dict[str, Any]) -> list[dict[str, Any]]:
    return [look, *look.get("parts", [])]


def is_off(look: dict[str, Any]) -> bool:
    return look["type"] == "off" and not look.get("parts")


Moment = Callable[[dict[str, Any], date], datetime | None]


def last_day(rule: dict[str, Any]) -> str:
    """Of a change to certain days. Changes saved by 0.5.2 have no "until"."""
    return rule.get("until") or rule["date"]


def applies(rule: dict[str, Any], day: date) -> bool:
    if rule["date"]:
        return rule["date"] <= day.isoformat() <= last_day(rule)
    if day.weekday() not in rule["days"]:
        return False
    if not (season := rule["season"]):
        return True
    first, last, today = season["from"], season["to"], f"{day:%m-%d}"
    if first <= last:
        return first <= today <= last
    return today >= first or today <= last


# The events that rules follow: [[start, end]] per event_key. All-day ones are dates, with the
# day after the last one as the end.
Events = dict[str, list[list[str]]]


def event_key(rule: dict[str, Any]) -> str:
    return json.dumps([rule["event"]["calendar"], rule["event"]["text"].casefold()])


def _stretch(
    rule: dict[str, Any], start: datetime, end: datetime, moment: Moment
) -> tuple[datetime, datetime, date] | None:
    """One stretch around a game or event and the rule's hours on that evening."""
    follow = rule["event"] or rule["game"]
    # Something in the first hours after midnight belongs to the evening before.
    day = (dt_util.as_local(start) - timedelta(hours=4)).date()
    begins = [start - timedelta(minutes=follow["before"])]
    ends = [end + timedelta(minutes=follow["after"])]
    if hours := _window(rule, day, moment):
        begins.append(hours[0])
        ends.append(hours[1])
    begin = (min if follow["begin"] == "first" else max)(begins)
    finish = (max if follow["finish"] == "last" else min)(ends)
    return (dt_util.as_utc(begin), dt_util.as_utc(finish), day) if finish > begin else None


def _happens(
    rule: dict[str, Any], events: Events, moment: Moment
) -> tuple[list, set[date]]:
    """When a rule's events begin and end, and the days on which it uses its own hours."""
    timed, days = [], set()
    when = rule["event"]["when"]
    before, after = (timedelta(minutes=rule["event"][key]) for key in ("before", "after"))
    for first, last in events.get(event_key(rule), []):
        if len(first) == 10:
            if when in ("before", "after"):
                continue  # it has no times
            start, end = date.fromisoformat(first), date.fromisoformat(last)
        else:
            begin, finish = datetime.fromisoformat(first), datetime.fromisoformat(last)
            start = dt_util.as_local(begin).date()
            if when == "span":
                if stretch := _stretch(rule, begin, finish, moment):
                    timed.append(stretch)
                continue
            if when != "day":
                if when == "before":
                    begin, finish = begin - before, begin
                elif when == "after":
                    begin, finish = finish, finish + after
                    start = dt_util.as_local(begin).date()
                else:
                    begin, finish = begin - before, finish + after
                if finish > begin:
                    timed.append((dt_util.as_utc(begin), dt_util.as_utc(finish), start))
                continue
            # Ending at midnight doesn't count for the next day.
            end = dt_util.as_local(finish - timedelta(seconds=1)).date() + DAY
        count = max(1, min(366, (end - start).days))
        days.update(start + n * DAY for n in range(count))
    return timed, days


def team_key(rule: dict[str, Any]) -> str:
    return f"{rule['game']['league']}/{rule['game']['team']}"


Games = dict[str, list[sports.Game]]


def _plays(rule: dict[str, Any], games: Games, moment: Moment) -> tuple[list, set[date]]:
    """The same for a rule that follows a team."""
    timed, days = [], set()
    when, extra = rule["game"]["when"], timedelta(minutes=rule["game"]["minutes"])
    for game in games.get(team_key(rule), []):
        if (start := sports.begins(game)) is None:
            day = date.fromisoformat(game["start"])
        else:
            day = dt_util.as_local(start).date()
        if when == "day" or (when == "span" and start is None):
            days.add(day)  # with only the hours while the time isn't known
        elif start is not None:
            end = datetime.fromisoformat(game["end"])
            if when == "span":
                if stretch := _stretch(rule, start, end, moment):
                    timed.append(stretch)
            elif when == "before":
                timed.append((start - extra, start, day))
            elif when == "during":
                timed.append((start, end, day))
            elif game["won"]:
                timed.append((end, end + extra, day))
    return timed, days


def _window(rule: dict[str, Any], day: date, moment: Moment) -> tuple[datetime, datetime] | None:
    if (start := moment(rule["hours"]["start"], day)) is None:
        return None
    for later in range(3):  # an end before the start is on the next day
        end = moment(rule["hours"]["end"], day + later * DAY)
        if end is not None and end > start:
            return start, end
    return None


def plan(
    rules: list[dict[str, Any]],
    first: date,
    last: date,
    moment: Moment,
    events: Events | None = None,
    games: Games | None = None,
) -> list[Slot]:
    """What the calendar shows for windows that start on these days, in order of time."""
    ranked = sorted((r for r in rules if r["enabled"]), key=lambda r: r["date"] is None)
    themes: dict[date, tuple[int, dict[str, Any]]] = {}
    windows = []
    event_days = {}
    for rank, rule in enumerate(ranked):
        if rule.get("event"):
            timed, event_days[rank] = _happens(rule, events or {}, moment)
        elif rule.get("game"):
            timed, event_days[rank] = _plays(rule, games or {}, moment)
        else:
            continue
        for start, end, day in timed:
            # Also one that began earlier and is still going on.
            if day <= last and dt_util.as_local(end).date() >= first:
                windows.append((start, end, rank, day))
    for offset in range((last - first).days + 1):
        day = first + offset * DAY
        for rank, rule in enumerate(ranked):
            if day not in event_days[rank] if rank in event_days else not applies(rule, day):
                continue
            if rule["hours"] is None:
                themes.setdefault(day, (rank, rule))
            elif window := _window(rule, day, moment):
                windows.append((*window, rank, day))
    windows.sort()
    times = sorted({t for window in windows for t in window[:2]})
    slots: list[Slot] = []
    active: list[tuple[int, int, datetime, date]] = []  # first the rule that wins
    waiting = iter(windows)
    upcoming = next(waiting, None)
    for start, end in zip(times, times[1:], strict=False):
        while upcoming and upcoming[0] <= start:
            _, window_end, rank, day = upcoming
            heapq.heappush(active, (rank, -day.toordinal(), window_end, day))
            upcoming = next(waiting, None)
        while active and active[0][2] <= start:
            heapq.heappop(active)
        if not active:
            continue
        rank, _, _, day = active[0]
        rule = ranked[rank]
        if not is_off(rule["look"]) and day in themes and themes[day][0] < rank:
            rule = themes[day][1]
        if slots and slots[-1].end == start and (slots[-1].rule, slots[-1].day) == (rule, day):
            slots[-1].end = end
        else:
            slots.append(Slot(start, end, day, rule))
    return slots


def local_moment(hass: HomeAssistant) -> Moment:
    """Clock times and sun times for this home, as UTC so they compare correctly."""
    zone = dt_util.get_default_time_zone()
    sun: dict[tuple[str, date], datetime | None] = {}

    def moment(value: dict[str, Any], day: date) -> datetime | None:
        if value["type"] == "time":
            clock = time.fromisoformat(value["time"])
            return dt_util.as_utc(datetime.combine(day, clock, tzinfo=zone))
        key = (value["type"], day)
        if key not in sun:
            sun[key] = get_astral_event_date(hass, *key)
        if (event := sun[key]) is None:
            return None  # the sun doesn't set or rise that day
        return event.replace(second=0, microsecond=0) + timedelta(minutes=value["offset"])

    return moment


# --- running it -----------------------------------------------------------------------------


def changed_signal(entry_id: str) -> str:
    """Sent when what is scheduled may have changed."""
    return f"govee_eaves_calendar_{entry_id}"


class Calendar:
    """Changes the lights when the calendar does, and leaves them alone in between. So a
    color picked by hand, or set by an automation, stays until the next calendar change."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, device: GoveeEavesDevice, houses: Houses
    ) -> None:
        self.hass = hass
        self._entry_id = entry_id
        self._device = device
        self._houses = houses
        self._timer: CALLBACK_TYPE | None = None
        self._stop_listening: CALLBACK_TYPE | None = None
        self._stopped = False
        self._complained: str | None = None
        self._stop_following: list[CALLBACK_TYPE] = []
        self._games = sports.GameWatch(
            hass, self._teams, lambda: self.games, self._async_save_games
        )

    @property
    def rules(self) -> list[dict[str, Any]]:
        return self._houses.get(self._entry_id, "rules", [])

    @property
    def _event_rules(self) -> list[dict[str, Any]]:
        if not self._houses.links(self._entry_id)["events"]:
            return []
        return [rule for rule in self.rules if rule.get("event")]

    @property
    def games(self) -> Games:
        return self._houses.get(self._entry_id, "games", {})

    def next_games(self) -> dict[str, dict[str, str | None]]:
        """The first game that isn't over, for each team."""
        now, today = dt_util.utcnow(), dt_util.now().date().isoformat()
        result = {}
        for key, games in self.games.items():
            for game in games:
                start = sports.begins(game)
                if game["done"] or (game["start"] < today if start is None else game["end"] < now.isoformat()):
                    continue
                day = game["start"] if start is None else dt_util.as_local(start).date().isoformat()
                result[key] = {"title": game["title"], "day": day, "start": start and start.isoformat()}
                break
        return result

    def _teams(self) -> set[str]:
        if self._houses.joined_to(self._entry_id):
            return set()
        return {team_key(rule) for rule in self.rules if rule.get("game") and rule["enabled"]}

    async def _async_save_games(self, games: Games) -> None:
        await self._houses.async_save(self._entry_id, "games", games)
        await self.async_refresh()

    @callback
    def _follow_calendars(self) -> None:
        """Look at the calendars again when one changes, and regularly for events further away."""
        for stop in self._stop_following:
            stop()
        self._stop_following = []
        if self._stopped or not (calendars := {r["event"]["calendar"] for r in self._event_rules}):
            return

        async def look(_changed: Any) -> None:
            if await self._async_read_events():
                await self.async_refresh()

        self._stop_following = [
            async_track_state_change_event(self.hass, calendars, look),
            async_track_time_interval(self.hass, look, READ_EVERY),
        ]

    async def _async_read_events(self) -> bool:
        """Get the events the rules follow. What was found before stays in use while a calendar
        can't be read, for example during a restart. True when something changed."""
        before: Events = self._houses.get(self._entry_id, "events", {})
        rules = self._event_rules
        found: dict[str, list[dict[str, Any]] | None] = {}
        now = dt_util.now()
        for calendar in {rule["event"]["calendar"] for rule in rules}:
            state = self.hass.states.get(calendar)
            found[calendar] = None
            if state is None or state.state == STATE_UNAVAILABLE:
                continue
            try:
                async with asyncio.timeout(20):
                    answer = await self.hass.services.async_call(
                        "calendar",
                        "get_events",
                        {
                            "entity_id": calendar,
                            "start_date_time": (now - 3 * DAY).isoformat(),
                            "end_date_time": (now + READ_AHEAD).isoformat(),
                        },
                        blocking=True,
                        return_response=True,
                    )
                found[calendar] = answer[calendar]["events"]
            except (HomeAssistantError, TimeoutError, KeyError, vol.Invalid) as err:
                _LOGGER.debug("Could not read %s: %s", calendar, err)
        events: Events = {}
        for rule in rules:
            key, text = event_key(rule), rule["event"]["text"].casefold()
            if (listed := found[rule["event"]["calendar"]]) is None:
                events[key] = before.get(key, [])
            else:
                events[key] = sorted(
                    [e["start"], e["end"]] for e in listed if text in e.get("summary", "").casefold()
                )
        if events == before:
            return False
        await self._houses.async_save(self._entry_id, "events", events)
        return True

    async def async_links_changed(self) -> None:
        self._follow_calendars()
        await self._async_read_events()
        await self._games.async_look()
        await self.async_refresh()

    async def async_start(self) -> None:
        async def moved(_event: Event) -> None:  # another time zone or location
            await self.async_refresh()

        self._stop_listening = self.hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, moved)
        self._follow_calendars()
        await self._async_read_events()
        await self.async_refresh(starting=True)
        # Later, so a slow answer doesn't hold up the lights.
        self.hass.async_create_background_task(self._games.async_look(), "govee_eaves games")

    @callback
    def async_stop(self) -> None:
        self._stopped = True
        self._games.async_stop()
        self._cancel_timer()
        if self._stop_listening:
            self._stop_listening()
            self._stop_listening = None
        self._follow_calendars()

    def _cancel_timer(self) -> None:
        if self._timer:
            self._timer()
            self._timer = None

    async def async_save(self, rules: list[dict[str, Any]]) -> None:
        """Save, dropping single-day changes that are over, and use them right away."""
        oldest = (dt_util.now().date() - 3 * DAY).isoformat()
        kept = [r for r in rules if not r["date"] or last_day(r) >= oldest]
        await self._houses.async_save(self._entry_id, "rules", kept)
        await self.async_links_changed()

    def uses(self, effect: str) -> list[str]:
        """Names of the rules that show an effect."""
        return [
            rule["name"]
            for rule in self.rules
            if any(look["effect"] == effect for look in _looks(rule["look"]))
        ]

    async def async_rename_effect(self, old: str, new: str) -> None:
        """Keep the rules working. The lights don't change because of it."""
        if not self.uses(old):
            return
        done = self._houses.get(self._entry_id, "calendar_done")
        current, _ = self.now_and_next()
        up_to_date = current is not None and current.key == done
        rules = copy.deepcopy(self.rules)
        for rule in rules:
            for look in _looks(rule["look"]):
                if look["effect"] == old:
                    look["effect"] = new
        await self._houses.async_save(self._entry_id, "rules", rules)
        current, _ = self.now_and_next()
        if up_to_date and current:
            await self._houses.async_save(self._entry_id, "calendar_done", current.key)
        await self.async_refresh()

    def plan(self, first: date, last: date) -> list[Slot]:
        if self._houses.joined_to(self._entry_id):
            return []  # the calendar of the whole house decides
        rules = self.rules
        if not self._houses.links(self._entry_id)["events"]:
            rules = [rule for rule in rules if not rule.get("event")]
        events = self._houses.get(self._entry_id, "events", {})
        return plan(rules, first, last, local_moment(self.hass), events, self.games)

    def now_and_next(self) -> tuple[Slot | None, Slot | None]:
        now, today = dt_util.utcnow(), dt_util.now().date()
        slots = [s for s in self.plan(today - 2 * DAY, today + 8 * DAY) if s.end > now]
        current = slots.pop(0) if slots and slots[0].start <= now else None
        return current, slots[0] if slots else None

    async def async_refresh(self, _now: datetime | None = None, *, starting: bool = False) -> None:
        if self._stopped:
            return
        self._cancel_timer()
        async_dispatcher_send(self.hass, changed_signal(self._entry_id))
        if self._houses.joined_to(self._entry_id):
            return  # the calendar of the whole house decides
        current, following = self.now_and_next()
        # Look again at least once a day.
        wake = min(
            [dt_util.utcnow() + DAY]
            + ([current.end] if current else [])
            + ([following.start] if following else [])
        )
        key = current.key if current else None
        done = self._houses.get(self._entry_id, "calendar_done")
        look = current.rule["look"] if current else None
        # Animations are sent from here, so one that was still playing has to be started again.
        resume = (
            starting
            and key == done
            and look is not None
            and look["type"] == "effect"
            and look["effect"] in self._device.animations
            and self._device.effect_before_restart == look["effect"]
            and not self._device.layers  # already done
        )
        if key != done or resume:
            try:
                await self._async_show(look)
            except (HomeAssistantError, ValueError) as err:
                if self._complained != key:
                    self._complained = key
                    name = current.rule["name"] if current else "off"
                    _LOGGER.warning("The calendar could not show %s, retrying: %s", name, err)
                wake = min(wake, dt_util.utcnow() + RETRY)
            else:
                self._complained = None
                await self._houses.async_save(self._entry_id, "calendar_done", key)
        if not self._stopped:
            self._cancel_timer()  # a save may have come in meanwhile
            self._timer = async_track_point_in_utc_time(self.hass, self.async_refresh, wake)

    async def _async_show(self, look: dict[str, Any] | None) -> None:
        if look is None or is_off(look):
            await self._device.async_turn_off()
            return
        if look.get("parts") and look["effect"] not in self._device.scenes:
            count = self._device.light_count
            known = self._houses.parts(self._entry_id, count)
            layers = [mix.layer(range(1, count + 1), look, self._device.own)]
            for part in look["parts"]:
                if part["part"] in known:  # it may have been removed since
                    layers.append(mix.layer(known[part["part"]][1], part, self._device.own))
            if look["type"] == "color":
                self._device.rgb = tuple(look["rgb"])
            await self._device.async_show_layers(layers)
        elif look["type"] == "color":
            await self._device.async_set_solid(look["rgb"])
        else:
            await self._device.async_play(look["effect"])
        await self._device.async_set_brightness(round(look["brightness"] * 255 / 100))
