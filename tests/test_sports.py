"""Rules that follow a team, with made-up answers in the shape of ESPN's."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.govee_eaves import device, sports
from custom_components.govee_eaves.panel import CALENDARS, HOUSES
from custom_components.govee_eaves.schedule import plan

from .test_main_light import MAIN, setup
from .test_panel import ask
from .test_schedule import DAY, NIGHTLY, SUNSET, at, moment, rule

BLUE, GREEN, RED = (0, 0, 255), (0, 255, 0), (255, 0, 0)
NFL = "football/nfl"
KEY = f"{NFL}/26"
SCHEDULE = f"{sports.URL}/{NFL}/teams/26/schedule"
GAME = f"{sports.URL}/{NFL}/scoreboard/77"


def follow(when, **more):
    return {"league": NFL, "team": "26", "name": "Seattle Seahawks", "when": when, **more}


def event(state="pre", won=None, start="2026-12-10T18:00Z", name="STATUS_X", **more):
    done = state == "post"
    sides = [{"id": i, "team": {"id": i}, "winner": w} for i, w in (("26", won), ("14", done and not won))]
    status = {"type": {"name": name, "state": state, "completed": done}}
    return {"id": "77", "date": start, "shortName": "LAR @ SEA", "timeValid": True,
            "competitions": [{"status": status, "competitors": sides}], **more}


def game(start="2026-12-10T18:00:00+00:00", end="2026-12-10T21:00:00+00:00", done=False, won=False):
    return {"id": "77", "title": "", "start": start, "end": end, "done": done, "won": won}


def slots(rules, *games):
    return [
        (s.rule["name"], f"{s.start:%d %H:%M}", f"{s.end:%d %H:%M}")
        for s in plan(rules, DAY, DAY, moment, None, {KEY: list(games)})
    ]


@pytest.fixture(autouse=True)
async def noon(freezer, hass: HomeAssistant, monkeypatch) -> None:
    monkeypatch.setattr(device, "SEND_GAP", 0)  # the clock stands still in these tests
    freezer.move_to("2026-12-10 12:00:00+00:00")
    await hass.config.async_set_time_zone("UTC")


def test_rules_around_a_game() -> None:
    rules = [
        rule("Win", GREEN, game=follow("win", minutes=90)),
        rule("During", BLUE, game=follow("during")),
        rule("Before", RED, game=follow("before", minutes=30)),
        NIGHTLY,
    ]
    before = [("Every night", "10 17:00", "10 17:30"), ("Before", "10 17:30", "10 18:00"),
              ("During", "10 18:00", "10 21:00")]
    assert slots(rules, game()) == [*before, ("Every night", "10 21:00", "10 23:00")]
    assert slots(rules, game(done=True)) == [*before, ("Every night", "10 21:00", "10 23:00")], "lost"
    assert slots(rules, game(done=True, won=True)) == [
        *before, ("Win", "10 21:00", "10 22:30"), ("Every night", "10 22:30", "10 23:00"),
    ]
    # Only the day is known yet.
    assert slots(rules, game("2026-12-10", "2026-12-10")) == [("Every night", "10 17:00", "10 23:00")]


def test_days_with_a_game() -> None:
    theme = rule("Theme", BLUE, game=follow("day"))
    hours = rule("Hours", BLUE, (at("06:00"), at("23:30")), game=follow("day"))
    for played in (game(), game("2026-12-10", "2026-12-10")):
        assert slots([theme, NIGHTLY], played) == [("Theme", "10 17:00", "10 23:00")]
        assert slots([hours], played) == [("Hours", "10 06:00", "10 23:30")]
    assert slots([theme, hours, NIGHTLY]) == [("Every night", "10 17:00", "10 23:00")]


def test_whichever_comes_first_or_last() -> None:
    # Sunset (17:00) or 60 min before the game, until 23:00 or the end of the game.
    whole = rule("Whole", RED, (SUNSET, at("23:00")), game=follow("span"))

    def shown(start, end, *rules, days=2):
        games = {KEY: [{"id": "1", "title": "", "start": start, "end": end, "done": False, "won": False}]}
        last = DAY + timedelta(days=days - 1)
        return [
            (s.rule["name"], f"{s.start:%d %H:%M}", f"{s.end:%d %H:%M}")
            for s in plan(list(rules or [whole]), DAY, last, moment, games=games)
        ]

    def utc(day, clock):
        return f"2026-12-{day}T{clock}:00+00:00"

    assert shown(utc(10, "19:00"), utc(10, "22:15")) == [("Whole", "10 17:00", "10 23:00")]
    assert shown(utc(10, "13:00"), utc(10, "16:15")) == [("Whole", "10 12:00", "10 23:00")]
    assert shown(utc(10, "21:30"), utc(11, "00:45")) == [("Whole", "10 17:00", "11 00:45")]
    # Shortly after midnight is still the evening before.
    assert shown(utc(11, "01:00"), utc(11, "04:15")) == [("Whole", "10 17:00", "11 04:15")]
    # The other way around at both ends, with time after the game.
    short = rule("Short", RED, (SUNSET, at("23:00")),
                 game=follow("span", begin="last", finish="first", before=30, after=20))
    assert shown(utc(10, "19:00"), utc(10, "22:15"), short) == [("Short", "10 18:30", "10 22:35")]
    assert shown(utc(10, "09:00"), utc(10, "12:15"), short) == [], "over before it could start"
    # Only the clock counts while the time isn't known.
    assert shown("2026-12-10", "2026-12-10") == [("Whole", "10 17:00", "10 23:00")]
    # A win on top of it.
    during = rule("During", GREEN, game=follow("during"))
    assert shown(utc(10, "19:00"), utc(10, "22:15"), during, whole) == [
        ("Whole", "10 17:00", "10 19:00"), ("During", "10 19:00", "10 22:15"),
        ("Whole", "10 22:15", "10 23:00"),
    ]
    with pytest.raises(vol.Invalid, match="hours"):
        rule("Whole", RED, game=follow("span"))


def test_game_rules_are_checked() -> None:
    for wrong in ({"date": "2026-12-10"}, {"event": {"calendar": "calendar.a", "when": "day"}}):
        with pytest.raises(vol.Invalid, match="team"):
            rule("Game", RED, game=follow("day"), **wrong)
    for wrong in ({"league": "chess/world"}, {"team": "../x"}, {"when": "score"}, {"minutes": 0}):
        with pytest.raises(vol.Invalid):
            rule("Game", RED, game={**follow("win"), **wrong})


def test_reading_answers() -> None:
    parsed = sports.parse_game(event("post", True), "26")
    assert (parsed["start"], parsed["done"], parsed["won"]) == ("2026-12-10T18:00:00+00:00", True, True)
    assert not sports.parse_game(event("post", False), "26")["won"]
    assert not sports.parse_game(event("in", True), "26")["won"], "not over yet"
    # A day without a time is midnight in New York.
    unknown = event(start="2027-01-10T05:00Z", timeValid=False)
    assert sports.parse_game(unknown, "26")["start"] == "2027-01-10"
    assert sports.parse_game(event(name="STATUS_POSTPONED"), "26") is None
    assert sports.parse_game(event("post", True), "99") is None, "another team's game"
    for broken in ({}, {**event(), "competitions": []}, {**event(), "date": "soon"}, None, "x"):
        assert sports.parse_game(broken, "26") is None


def test_when_a_game_ends() -> None:
    length = timedelta(hours=3)
    start = datetime(2026, 12, 10, 18, tzinfo=dt_util.UTC)

    def end(state, old, hours, watched=False):
        found = sports.parse_game(event(state, state == "post"), "26")
        return sports.settle(found, old, start + timedelta(hours=hours), length, watched)["end"][11:16]

    assert end("pre", None, -5) == "21:00"
    assert end("in", game(), 1) == "21:00"
    assert end("in", game(), 3) == "21:15", "it takes longer"
    assert end("post", game(), 2.5, watched=True) == "20:30", "when the result came in"
    assert end("post", game(), 10) == "21:00", "Home Assistant was off meanwhile"
    done = game(end="2026-12-10T20:30:00+00:00", done=True, won=True)
    assert end("post", done, 10) == "20:30", "stays as it was"


async def test_a_game_from_start_to_win(
    hass: HomeAssistant, controller, hass_ws_client, freezer, aioclient_mock
) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    calendar = hass.data[CALENDARS][entry.entry_id]

    def feed(schedule, single=None):
        aioclient_mock.clear_requests()
        aioclient_mock.get(SCHEDULE, json={"events": [schedule]})
        aioclient_mock.get(GAME, json=single or schedule)

    async def go(clock):
        freezer.move_to(f"2026-12-10 {clock}+00:00")
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        slot = calendar.now_and_next()[0]
        return slot and slot.rule["name"]

    evening = rule("Evening", RED, (at("17:00"), at("23:00")))
    rules = [
        rule("Win", GREEN, game=follow("win", minutes=30)),
        rule("During", BLUE, game=follow("during")),
        evening,
    ]
    feed(event())
    calls = aioclient_mock.call_count
    assert calls == 0, "no team, nothing asked"
    assert (await ask(client, "save_rules", entry_id=entry.entry_id, rules=rules))["success"]
    answer = (await ask(client, "calendar", entry_id=entry.entry_id, start="2026-12-07"))["result"]
    assert answer["games"][KEY] == {
        "title": "LAR @ SEA", "day": "2026-12-10", "start": "2026-12-10T18:00:00+00:00",
    }
    assert "During" in {s["name"] for s in answer["slots"]}

    assert await go("17:00:01") == "Evening"
    feed(event(), event("in"))  # the schedule lags behind
    assert await go("18:00:01") == "During"
    assert entry.runtime_data.rgb == BLUE
    aioclient_mock.clear_requests()  # no answers for a while
    aioclient_mock.get(SCHEDULE, status=500)
    aioclient_mock.get(GAME, status=500)
    assert await go("18:01:02") == "During"
    feed(event(), event("in"))
    assert await go("18:02:03") == "During"
    assert await go("21:14:00") == "During", "longer than usual"
    feed(event(), event("post", True))
    assert await go("21:15:01") == "Win"
    assert entry.runtime_data.rgb == GREEN
    assert await go("21:46:00") == "Evening"
    assert entry.runtime_data.rgb == RED
    stored = hass.data[HOUSES].get(entry.entry_id, "games")[KEY][0]
    assert stored["won"] and stored["end"].startswith("2026-12-10T21:15")

    # A reload without internet keeps what is known.
    aioclient_mock.clear_requests()
    aioclient_mock.get(SCHEDULE, status=500)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.data[HOUSES].get(entry.entry_id, "games")[KEY] == [stored]
    # Without a team there is nothing left to ask or keep.
    await hass.data[CALENDARS][entry.entry_id].async_save([evening])
    assert hass.data[HOUSES].get(entry.entry_id, "games") == {}


async def test_teams(hass: HomeAssistant, controller, hass_ws_client, aioclient_mock) -> None:
    await setup(hass)
    client = await hass_ws_client(hass)
    assert ["football/nfl", "NFL"] in (await ask(client, "teams"))["result"]
    url = f"{sports.URL}/{NFL}/teams"
    aioclient_mock.get(url, status=500)
    assert "loaded" in (await ask(client, "teams", league=NFL))["error"]["message"]
    aioclient_mock.clear_requests()
    teams = [
        {"team": {"id": "26", "displayName": "Seattle Seahawks", "shortDisplayName": "Seahawks",
                  "color": "002A5C", "alternateColor": "69be28"}},
        {"team": {"id": "22", "displayName": "Arizona Cardinals", "color": None}},
    ]
    aioclient_mock.get(url, json={"sports": [{"leagues": [{"teams": teams}]}]})
    assert (await ask(client, "teams", league=NFL))["result"] == [
        {"id": "22", "name": "Arizona Cardinals", "short": "Arizona Cardinals", "colors": []},
        {"id": "26", "name": "Seattle Seahawks", "short": "Seahawks", "colors": ["002a5c", "69be28"]},
    ]
    assert not (await ask(client, "teams", league="chess/world"))["success"]


async def test_find_any_team(hass: HomeAssistant, controller, hass_ws_client, aioclient_mock) -> None:
    await setup(hass)
    client = await hass_ws_client(hass)

    def item(kind, name, sport, league, uid="s:600~t:142", about="Eredivisie"):
        return {"type": kind, "displayName": name, "sport": sport, "defaultLeagueSlug": league,
                "uid": uid, "subtitle": about}

    aioclient_mock.get(sports.SEARCH_URL, status=403)
    assert "searched" in (await ask(client, "find_team", text="feyenoord"))["error"]["message"]
    aioclient_mock.clear_requests()
    listed = [
        item("team", "Feyenoord", "soccer", "ned.1"),
        item("team", "Seattle Seahawks", "football", "nfl", "s:20~l:28~t:26", "NFL"),
        item("team", "Leinster", "rugby", "270557"),  # has no schedules
        item("team", "Mumbai", "cricket", None),
        item("team", "Odd", "soccer", "../../x"),
        item("team", "No number", "soccer", "ned.1", "s:600"),
        item("league", "Dutch Eredivisie", "soccer", "ned.1", "s:600~l:725"),
    ]
    aioclient_mock.get(sports.SEARCH_URL, json={"results": [{"contents": listed}]})
    found = {
        "teams": [
            {"league": "soccer/ned.1", "id": "142", "name": "Feyenoord", "about": "Eredivisie"},
            {"league": NFL, "id": "26", "name": "Seattle Seahawks", "about": "NFL"},
        ],
        "leagues": [{"league": "soccer/ned.1", "name": "Dutch Eredivisie"}],
    }
    assert (await ask(client, "find_team", text="Feyenoord"))["result"] == found
    asked = aioclient_mock.call_count
    assert (await ask(client, "find_team", text=" feyenoord "))["result"] == found
    assert aioclient_mock.call_count == asked, "the same search isn't sent again"
    assert not (await ask(client, "find_team", text="ab"))["success"]

    url = f"{sports.URL}/soccer/ned.1/teams/142"
    team = {"id": "142", "displayName": "Feyenoord Rotterdam", "shortDisplayName": "Feyenoord", "color": "ef2f24"}
    aioclient_mock.get(url, json={"team": team})
    aioclient_mock.get(f"{url}/schedule", status=500)
    answer = await ask(client, "team", league="soccer/ned.1", team="142")
    assert "no game schedule" in answer["error"]["message"]
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={"team": team})
    aioclient_mock.get(f"{url}/schedule", json={"events": []})
    answer = await ask(client, "team", league="soccer/ned.1", team="142")
    assert answer["result"]["colors"] == ["ef2f24"]
    # Leagues that are no longer listed keep working, and others get a usual length.
    rule("Game", RED, game={**follow("win"), "league": "soccer/esp.1"})
    assert sports.usual_length("soccer/ned.1") == timedelta(minutes=120)
    with pytest.raises(vol.Invalid):
        rule("Game", RED, game={**follow("win"), "league": "soccer/../x"})


async def test_tabs_and_colors(hass: HomeAssistant, controller, hass_ws_client) -> None:
    entry = await setup(hass)
    client = await hass_ws_client(hass)
    (light,) = (await ask(client, "list"))["result"]
    assert "animations" in light["hidden_tabs"] and light["swatches"] is None
    assert (await ask(client, "save_tabs", entry_id=entry.entry_id, hidden=["scenes:Life"]))["success"]
    assert (await ask(client, "save_swatches", entry_id=entry.entry_id, colors=["ff0000"]))["success"]
    for wrong in (["red"], ["ff0000", "ff0000"], ["ff0000;x"]):
        assert not (await ask(client, "save_swatches", entry_id=entry.entry_id, colors=wrong))["success"]
    assert (await ask(client, "save_hidden_parts", entry_id=entry.entry_id, hidden=["piece:a"]))["success"]
    (light,) = (await ask(client, "list"))["result"]
    assert (light["hidden_tabs"], light["swatches"]) == (["scenes:Life"], ["ff0000"])
    assert light["hidden_parts"] == ["piece:a"]
