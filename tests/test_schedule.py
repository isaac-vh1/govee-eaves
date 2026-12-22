"""The calendar: which rule wins when, and when the lights are changed."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.govee_eaves import device
from custom_components.govee_eaves.panel import CALENDARS
from custom_components.govee_eaves.schedule import RULE_SCHEMA, RULES_SCHEMA, local_moment, plan

from .test_main_light import setup, turn
from .test_panel import ask

UTC = dt_util.UTC
SUNSET = {"type": "sunset"}


def at(clock):
    return {"type": "time", "time": clock}


def rule(name, look="off", hours=None, **more):
    if isinstance(look, str):
        look = {"type": "off"} if look == "off" else {"type": "effect", "effect": look}
    elif isinstance(look, tuple):
        look = {"type": "color", "rgb": list(look)}
    if hours:
        hours = {"start": hours[0], "end": hours[1]}
    return RULE_SCHEMA({"id": name, "name": name, "look": look, "hours": hours, **more})


def moment(value, day):
    """The sun sets at 17:00 and rises at 08:00."""
    clock = {"sunset": time(17), "sunrise": time(8)}.get(value["type"])
    start = datetime.combine(day, clock or time.fromisoformat(value["time"]), tzinfo=UTC)
    return start + timedelta(minutes=value["offset"])


def shown(rules, first, last=None):
    """[(name, "day hour:minute", "day hour:minute")]"""
    return [
        (s.rule["name"], f"{s.start:%d %H:%M}", f"{s.end:%d %H:%M}")
        for s in plan(rules, first, last or first, moment)
    ]


NIGHTLY = rule("Every night", (255, 170, 80), (SUNSET, at("23:00")))
DAY = date(2026, 12, 10)  # a Thursday


def test_theme_follows_the_hours_of_other_rules() -> None:
    christmas = rule("Christmas", "Candy", season={"from": "12-01", "to": "01-06"})
    rules = [christmas, NIGHTLY]
    assert shown(rules, DAY) == [("Christmas", "10 17:00", "10 23:00")]
    assert shown(rules, date(2027, 1, 6))[0][0] == "Christmas", "runs over New Year"
    assert shown(rules, date(2027, 1, 7))[0][0] == "Every night"
    assert shown([christmas], DAY) == [], "a theme alone doesn't switch the lights on"
    assert shown([NIGHTLY, christmas], DAY)[0][0] == "Every night", "the first rule wins"


def test_higher_priority_takes_over_and_gives_back() -> None:
    game = rule("Team", (0, 34, 68), (at("18:00"), at("21:00")), days=[3])
    christmas = rule("Christmas", "Candy")
    assert shown([game, christmas, NIGHTLY], DAY) == [
        ("Christmas", "10 17:00", "10 18:00"),
        ("Team", "10 18:00", "10 21:00"),
        ("Christmas", "10 21:00", "10 23:00"),
    ]
    assert len(shown([game, christmas, NIGHTLY], DAY + timedelta(days=1))) == 1


def test_one_day_changes_come_first() -> None:
    dark = rule("Dark", "off", date="2026-12-10")
    late = rule("Party", "Party", (at("20:00"), at("02:00")), date="2026-12-11")
    slots = shown([NIGHTLY, dark, late], DAY, DAY + timedelta(days=2))
    assert slots == [
        ("Dark", "10 17:00", "10 23:00"),
        ("Every night", "11 17:00", "11 20:00"),
        ("Party", "11 20:00", "12 02:00"),
        ("Every night", "12 17:00", "12 23:00"),
    ]


def test_a_change_can_cover_several_days() -> None:
    away = rule("Away", "off", date="2026-12-11", until="2026-12-12")
    slots = shown([NIGHTLY, away], DAY, DAY + timedelta(days=3))
    assert [s[0] for s in slots] == ["Every night", "Away", "Away", "Every night"]
    before = {k: v for k, v in away.items() if k != "until"}  # as saved by 0.5.2
    assert [s[0] for s in shown([NIGHTLY, before], DAY, DAY + timedelta(days=3))].count("Away") == 1


def test_after_midnight_belongs_to_the_evening_before() -> None:
    late = rule("Late", (1, 2, 3), (SUNSET, at("01:00")), days=[3])
    theme = rule("Theme", "Candy", date="2026-12-10")
    assert shown([late, theme], DAY, DAY + timedelta(days=1)) == [("Theme", "10 17:00", "11 01:00")]
    dawn = rule("Dawn", (1, 2, 3), (SUNSET, {"type": "sunrise", "offset": -30}))
    assert shown([dawn], DAY) == [("Dawn", "10 17:00", "11 07:30")]


def test_off_rule_and_disabled_rule() -> None:
    quiet = rule("Quiet", "off", (at("19:00"), at("20:00")))
    theme = rule("Theme", "Candy")
    assert [s[0] for s in shown([theme, quiet, NIGHTLY], DAY)] == ["Theme", "Quiet", "Theme"]
    assert shown([{**NIGHTLY, "enabled": False}], DAY) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"look": {"type": "effect"}},
        {"season": {"from": "13-01", "to": "01-01"}},
        {"date": "soon"},
        {"date": "2026-12-11", "until": "2026-12-10"},
        {"until": "2026-12-10"},
        {"days": []},
        {"hours": {"start": {"type": "time", "time": "25:00"}, "end": SUNSET}},
    ],
)
def test_bad_rules(bad) -> None:
    with pytest.raises(vol.Invalid):
        RULE_SCHEMA({"id": "a", "name": "a", "look": {"type": "off"}, **bad})
    with pytest.raises(vol.Invalid):
        RULES_SCHEMA([NIGHTLY, NIGHTLY])


async def go(hass, freezer, clock):
    freezer.move_to(clock)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.fixture
async def evening(hass: HomeAssistant, controller, freezer, monkeypatch):
    monkeypatch.setattr(device, "SEND_GAP", 0)  # the clock stands still in these tests
    freezer.move_to("2026-12-10 12:00:00+00:00")
    await hass.config.async_set_time_zone("UTC")
    entry = await setup(hass)
    return entry, hass.data[CALENDARS][entry.entry_id]


def state(hass):
    found = hass.states.get("light.front_eaves")
    return found.state, found.attributes.get("rgb_color"), found.attributes.get("effect")


async def test_lights_follow_the_calendar(hass: HomeAssistant, evening, controller, freezer) -> None:
    _, calendar = evening
    look = {"type": "color", "rgb": [255, 0, 0], "brightness": 40}
    early = rule("Red", look, (at("18:00"), at("20:00")))
    later = rule("Later", "Rainbow", (at("20:00"), at("23:00")))
    await calendar.async_save([early, later])
    assert controller.messages == [], "nothing is scheduled yet"

    await go(hass, freezer, "2026-12-10 18:00:01+00:00")
    assert state(hass)[:2] == ("on", (255, 0, 0))
    assert controller.commands("brightness")[-1] == {"value": 40}

    # By hand: stays until the calendar changes.
    await turn(hass, "turn_on", rgb_color=[0, 0, 255])
    await go(hass, freezer, "2026-12-10 19:30:00+00:00")
    await calendar.async_refresh()
    await calendar.async_save([{**early, "name": "Renamed"}, later])
    assert state(hass)[1] == (0, 0, 255)
    await go(hass, freezer, "2026-12-10 20:00:01+00:00")
    assert state(hass)[2] == "Rainbow"
    await go(hass, freezer, "2026-12-10 23:00:01+00:00")
    assert state(hass)[0] == "off"

    # On by hand outside the calendar: left alone.
    await turn(hass, "turn_on")
    await calendar.async_refresh()
    assert state(hass)[0] == "on"
    await go(hass, freezer, "2026-12-11 18:00:01+00:00")
    assert state(hass)[1] == (255, 0, 0)
    await calendar.async_save([])
    assert state(hass)[0] == "off", "the rule that had them on is gone"


async def test_restart(hass: HomeAssistant, evening, controller, freezer) -> None:
    entry, calendar = evening
    await calendar.async_save([rule("Candy", "Candy cane scroll", (at("18:00"), at("23:00")))])
    await go(hass, freezer, "2026-12-10 18:00:01+00:00")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass)[2] == "Candy cane scroll", "still playing after a restart"

    await turn(hass, "turn_on", rgb_color=[0, 0, 255])
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass)[1] == (0, 0, 255), "a color picked by hand is kept"

    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to("2026-12-11 03:00:00+00:00")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass)[0] == "off", "the end was missed while it wasn't running"


async def test_missing_effect_is_tried_again(hass, evening, controller, freezer, caplog) -> None:
    _, calendar = evening
    freezer.move_to("2026-12-10 18:30:00+00:00")
    await calendar.async_save([rule("New", "Not yet", (at("18:00"), at("23:00")))])
    await go(hass, freezer, "2026-12-10 18:32:00+00:00")
    assert caplog.text.count("could not show New") == 1
    lights = calendar._device
    lights.set_scenes({**lights.scenes, "Not yet": lights.scenes["Rainbow"]})
    await go(hass, freezer, "2026-12-10 18:34:00+00:00")
    assert state(hass)[2] == "Not yet"


async def test_page_requests(
    hass: HomeAssistant, evening, hass_ws_client, hass_read_only_access_token
) -> None:
    entry, _ = evening
    client = await hass_ws_client(hass)
    rules = [rule("Night", (255, 0, 0), (at("18:00"), at("23:00")))]
    old = rule("Old", date="2026-11-01", until="2026-11-05")
    query = {"entry_id": entry.entry_id, "start": "2026-12-01", "days": 31}
    assert (await ask(client, "save_rules", entry_id=entry.entry_id, rules=[*rules, old]))["success"]
    result = (await ask(client, "calendar", **query))["result"]
    assert [r["name"] for r in result["rules"]] == ["Night"], "the old change is dropped"
    assert len(result["slots"]) == 31
    assert result["slots"][0]["colors"] == ["ff0000"]
    assert (result["today"], result["now"]) == ("2026-12-10", None)
    assert result["next"]["start"] == "2026-12-10T18:00:00+00:00"
    bad = await ask(client, "save_rules", entry_id=entry.entry_id, rules=[{"id": "x"}])
    assert not bad["success"]
    assert not (await ask(client, "calendar", **{**query, "start": "x"}))["success"]

    reader = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await ask(reader, "calendar", **query))["success"]
    answer = await ask(reader, "save_rules", entry_id=entry.entry_id, rules=[])
    assert answer["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    ("zone", "place", "day", "sunset", "sunrise"),
    [
        ("America/Los_Angeles", (47.6, -122.3), date(2026, 12, 21), "16:1", "07:5"),
        ("America/Los_Angeles", (47.6, -122.3), date(2026, 6, 21), "21:1", "05:1"),
        ("Pacific/Auckland", (-36.8, 174.8), date(2026, 12, 21), "20:3", "05:5"),
        ("Europe/Amsterdam", (52.4, 4.9), date(2026, 12, 21), "16:2", "08:4"),
    ],
)
async def test_sun_times_are_on_the_right_day(
    hass: HomeAssistant, zone, place, day, sunset, sunrise
) -> None:
    await hass.config.async_update(time_zone=zone, latitude=place[0], longitude=place[1])
    at_home = local_moment(hass)
    for kind, expected in (("sunset", sunset), ("sunrise", sunrise)):
        event = dt_util.as_local(at_home({"type": kind, "offset": 0}, day))
        assert (event.date(), f"{event:%H:%M}"[:4]) == (day, expected), kind
