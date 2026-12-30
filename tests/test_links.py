"""The light schedule in Home Assistant's Calendar, and rules that follow calendar events."""

from __future__ import annotations

from datetime import timedelta

import ical.calendar_stream  # noqa: F401 - can't be loaded once a test stops the clock
import pytest
import voluptuous as vol
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.govee_eaves import device
from custom_components.govee_eaves.panel import CALENDARS, HOUSES
from custom_components.govee_eaves.schedule import event_key, plan

from .test_main_light import MAIN, setup
from .test_panel import ask
from .test_schedule import DAY, NIGHTLY, SUNSET, at, moment, rule

RED = (255, 0, 0)
OURS = "calendar.front_eaves_light_schedule"
EVENING = (SUNSET, at("23:00"))


def follow(text="seahawks", **more):
    return {"calendar": "calendar.family", "text": text, **more}


def slots(rules, *events, days=1):
    found = {event_key(r): list(events) for r in rules if r["event"]}
    last = DAY + timedelta(days=days - 1)
    return [
        (s.rule["name"], f"{s.start:%d %H:%M}", f"{s.end:%d %H:%M}")
        for s in plan(rules, DAY, last, moment, found)
    ]


@pytest.fixture(autouse=True)
async def noon(freezer, hass: HomeAssistant, monkeypatch) -> None:
    monkeypatch.setattr(device, "SEND_GAP", 0)  # the clock stands still in these tests
    freezer.move_to("2026-12-10 12:00:00+00:00")  # before a login is made
    await hass.config.async_set_time_zone("UTC")


def test_during_an_event() -> None:
    game = rule("Game", RED, EVENING, event=follow(before=30, after=60))
    evening = ["2026-12-10T18:00:00+00:00", "2026-12-10T21:00:00+00:00"]
    assert slots([game, NIGHTLY], evening) == [
        ("Every night", "10 17:00", "10 17:30"),
        ("Game", "10 17:30", "10 22:00"),
        ("Every night", "10 22:00", "10 23:00"),
    ]
    assert slots([NIGHTLY, game], evening) == [("Every night", "10 17:00", "10 23:00")]
    # All day has no hours of its own, so the rule's are used. The last day isn't included.
    assert slots([game], ["2026-12-10", "2026-12-12"], days=4) == [
        ("Game", "10 17:00", "10 23:00"), ("Game", "11 17:00", "11 23:00"),
    ]
    # One that began days ago is still on.
    long = ["2026-12-05T12:00:00+00:00", "2026-12-10T12:00:00+00:00"]
    assert slots([game], long) == [("Game", "05 11:30", "10 13:00")]


def test_on_the_days_of_an_event() -> None:
    theme = rule("Birthday", "Party", event=follow(when="day"))
    until_midnight = ["2026-12-10T19:00:00+00:00", "2026-12-11T00:00:00+00:00"]
    assert slots([theme, NIGHTLY], until_midnight, days=2) == [
        ("Birthday", "10 17:00", "10 23:00"), ("Every night", "11 17:00", "11 23:00"),
    ]
    assert slots([theme], until_midnight) == []


def test_only_before_or_after_an_event() -> None:
    event = ["2026-12-10T18:00:00+00:00", "2026-12-10T21:00:00+00:00"]
    before = rule("Before", RED, event=follow(when="before", before=45))
    after = rule("After", RED, event=follow(when="after", after=90))
    assert slots([before, after], event) == [
        ("Before", "10 17:15", "10 18:00"), ("After", "10 21:00", "10 22:30"),
    ]
    assert slots([before, after], ["2026-12-10", "2026-12-11"]) == [], "all day has no times"
    # After one that ends the next day, it belongs to that day.
    late = ["2026-12-10T22:00:00+00:00", "2026-12-11T01:00:00+00:00"]
    assert slots([after], late, days=2) == [("After", "11 01:00", "11 02:30")]
    with pytest.raises(vol.Invalid, match="minutes before"):
        rule("Before", RED, event=follow(when="before", after=10))


def test_from_before_to_after_an_event() -> None:
    whole = rule("Whole", RED, EVENING, event=follow(when="span", before=60, after=30))
    early = ["2026-12-10T14:00:00+00:00", "2026-12-10T15:00:00+00:00"]
    late = ["2026-12-10T22:00:00+00:00", "2026-12-11T00:00:00+00:00"]
    assert slots([whole], early) == [("Whole", "10 13:00", "10 23:00")]
    assert slots([whole], late) == [("Whole", "10 17:00", "11 00:30")]
    assert slots([whole], ["2026-12-10", "2026-12-11"]) == [("Whole", "10 17:00", "10 23:00")]


def test_event_rules_are_checked() -> None:
    with pytest.raises(vol.Invalid, match="all-day"):
        rule("Game", RED, event=follow())
    with pytest.raises(vol.Invalid, match="follow a calendar"):
        rule("Game", RED, EVENING, event=follow(), date="2026-12-10")
    with pytest.raises(vol.Invalid):
        rule("Game", RED, EVENING, event={"calendar": "light.family"})


async def links(client, entry, show=False, events=False):
    answer = await ask(client, "save_links", entry_id=entry.entry_id, show=show, events=events)
    assert answer["success"], answer


async def test_events_control_the_lights(
    hass: HomeAssistant, controller, hass_ws_client, freezer
) -> None:
    events, asked = [], []

    async def get_events(call):
        asked.append(call)
        return {"calendar.family": {"events": events}}

    hass.services.async_register(
        "calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY
    )
    hass.states.async_set("calendar.family", "off")
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    game = rule("Game", RED, EVENING, event=follow())

    async def save(*rules):
        return await ask(client, "save_rules", entry_id=entry.entry_id, rules=list(rules))

    assert (await save(game))["success"]
    assert not asked, "turned off"
    await links(client, entry, events=True)
    assert len(asked) == 1
    calendar = hass.data[CALENDARS][entry.entry_id]
    assert calendar.now_and_next() == (None, None)

    # An event is added, then begins.
    events += [
        {"summary": "SEAHAWKS vs Rams", "start": "2026-12-10T13:00:00+00:00", "end": "2026-12-10T16:00:00+00:00"},
        {"summary": "Dentist", "start": "2026-12-10T12:00:00+00:00", "end": "2026-12-10T12:30:00+00:00"},
    ]
    hass.states.async_set("calendar.family", "off", {"message": "SEAHAWKS vs Rams"})
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).state == "off"
    freezer.move_to("2026-12-10 13:00:01+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(MAIN).state == "on"
    assert entry.runtime_data.rgb == RED
    # Only times are kept, no titles.
    stored = hass.data[HOUSES].get(entry.entry_id, "events")
    assert "Rams" not in str(stored) and "Dentist" not in str(stored)

    # The calendar going away, also over a reload, changes nothing.
    hass.states.async_set("calendar.family", "unavailable")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    calendar = hass.data[CALENDARS][entry.entry_id]
    assert calendar.now_and_next()[0].rule["name"] == "Game"
    # Turning it off ends it, and the rule is kept.
    await links(client, entry)
    await hass.async_block_till_done()
    assert calendar.now_and_next() == (None, None) and calendar.rules
    assert hass.states.get(MAIN).state == "off"
    await links(client, entry)


async def test_schedule_in_the_calendar(
    hass: HomeAssistant, controller, hass_ws_client, freezer
) -> None:
    # The test server, unlike the real one, takes no new addresses once it runs.
    assert await async_setup_component(hass, "calendar", {})
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    evening = rule("Evening", RED, (at("18:00"), at("23:00")))
    await ask(client, "save_rules", entry_id=entry.entry_id, rules=[evening])
    assert hass.states.get(OURS) is None
    await links(client, entry, show=True)
    await hass.async_block_till_done()
    state = hass.states.get(OURS)
    assert state.state == "off" and state.attributes["message"] == "Evening"

    async def listed(start, end):
        answer = await hass.services.async_call(
            "calendar", "get_events",
            {"entity_id": OURS, "start_date_time": start, "end_date_time": end},
            blocking=True, return_response=True,
        )
        return answer[OURS]["events"]

    found = await listed("2026-12-10 20:00:00", "2026-12-12 12:00:00")
    assert [e["start"] for e in found] == [f"2026-12-{d}T18:00:00+00:00" for d in (10, 11)]
    assert (found[0]["summary"], found[0]["description"]) == ("Evening", "One color, 100%")
    freezer.move_to("2026-12-10 18:00:01+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(OURS).state == "on"

    # It can't follow itself.
    loop = rule("Loop", RED, EVENING, event={"calendar": OURS})
    answer = await ask(client, "save_rules", entry_id=entry.entry_id, rules=[loop])
    assert "other than" in answer["error"]["message"]
    await links(client, entry)
    await hass.async_block_till_done()
    assert hass.states.get(OURS) is None
    assert er.async_get(hass).async_get(OURS) is None


FAMILY = """BEGIN:VCALENDAR
PRODID:-//Test//EN
VERSION:2.0
BEGIN:VEVENT
UID:1
DTSTAMP:20261201T000000Z
DTSTART:20261210T180000Z
DTEND:20261210T200000Z
SUMMARY:Family dinner
END:VEVENT
END:VCALENDAR
"""


async def test_import_a_calendar_by_its_link(
    hass: HomeAssistant, controller, hass_ws_client, freezer
) -> None:
    pages = {
        "/family.ics": web.Response(text=FAMILY.replace("\n", "\r\n")),
        "/page": web.Response(text="<html>Sign in</html>"),
        "/private": web.Response(status=403),
    }
    app = web.Application()
    app.router.add_get("/{name:.*}", lambda request: _answer(pages, request))
    server = TestServer(app)
    await server.start_server()
    entry = await setup(hass)
    assert await async_setup_component(hass, "calendar", {})  # before the test's web server starts
    client = await hass_ws_client(hass)

    async def bring(name, url):
        return await ask(client, "import_calendar", name=name, url=url)

    try:
        for path, problem in (
            ("/page", "iCal format"), ("/private", "refused"), ("/gone", "Nothing was found"),
        ):
            answer = await bring("Family", str(server.make_url(path)))
            assert problem in answer["error"]["message"], answer
        assert "start with" in (await bring("Family", "calendar.google.com"))["error"]["message"]
        assert not hass.config_entries.flow.async_progress(), "nothing is left half done"

        link = str(server.make_url("/family.ics"))
        answer = await bring("Family", link)
        assert answer["success"], answer
        assert answer["result"] == {"calendar": "calendar.family", "name": "Family"}
        assert "already" in (await bring("Again", link))["error"]["message"]

        # Its events work in a rule.
        await links(client, entry, events=True)
        during = rule("Dinner", RED, EVENING, event=follow("dinner"))
        saved = await ask(client, "save_rules", entry_id=entry.entry_id, rules=[during])
        assert saved["success"], saved
        await hass.async_block_till_done()
        slots = hass.data[CALENDARS][entry.entry_id].plan(DAY, DAY)
        assert [f"{s.start:%H:%M}-{s.end:%H:%M}" for s in slots] == ["18:00-20:00"]
    finally:
        await server.close()


async def _answer(pages, request):
    found = pages.get(request.path)
    if found is None:
        return web.Response(status=404)
    return web.Response(status=found.status, text=found.text)
