"""Games of sports teams, for rules that follow a team.

They come from ESPN's public address, without an account or key. Only the league and the
team's number are sent, and only while a rule follows a team. Looking for a team also sends the
words typed. It isn't an official service, so anything unexpected in an answer is skipped and
what was known before stays in use.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import ClientError, ClientTimeout
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL = "https://site.api.espn.com/apis/site/v2/sports"
SEARCH_URL = "https://site.web.api.espn.com/apis/search/v2"
TEAMS: HassKey[dict[str, list[dict[str, Any]]]] = HassKey(f"{DOMAIN}_teams")
FOUND: HassKey[dict[str, dict[str, Any]]] = HassKey(f"{DOMAIN}_found_teams")

# How long a game usually takes, in minutes. Only used until the real end is known. Rugby and
# cricket are left out, as there are no schedules per team for them.
SPORTS = {
    "football": 195, "basketball": 135, "baseball": 180, "hockey": 165, "soccer": 120,
    "australian-football": 165, "lacrosse": 135, "volleyball": 135,
}
LEAGUE_PATTERN = rf"({'|'.join(SPORTS)})/[a-z0-9_-]+(\.[a-z0-9_-]+)*"
TEAM_PATTERN = r"\d{1,12}"
# Listed without a search.
LEAGUES: dict[str, tuple[str, int]] = {
    "football/nfl": ("NFL", 195),
    "football/college-football": ("College football", 210),
    "basketball/nba": ("NBA", 150),
    "basketball/wnba": ("WNBA", 135),
    "basketball/mens-college-basketball": ("College basketball, men", 135),
    "basketball/womens-college-basketball": ("College basketball, women", 135),
    "baseball/mlb": ("MLB", 180),
    "hockey/nhl": ("NHL", 165),
    "soccer/usa.1": ("MLS", 120),
    "soccer/usa.nwsl": ("NWSL", 120),
    "soccer/eng.1": ("Premier League", 120),
    "soccer/ita.1": ("Serie A", 120),
    "soccer/uefa.champions": ("Champions League", 120),
}

KEEP = timedelta(days=3)
AHEAD = timedelta(days=100)
READ_EVERY = timedelta(hours=6)
READ_SOON = timedelta(minutes=30)  # shortly before a game, as it can be moved
RETRY = timedelta(minutes=5)
LIVE = timedelta(minutes=1)
LONGEST = timedelta(hours=12)  # nothing is still being played after this

# {"id", "title", "start", "end", "done", "won"}. The start is a date while the time isn't
# known. The end is a guess until the game is done.
Game = dict[str, Any]


def parse_game(event: dict[str, Any], team: str) -> dict[str, Any] | None:
    """One game from an answer, or None when it can't be used or won't be played."""
    try:
        played = event["competitions"][0]
        status = (played.get("status") or event["status"])["type"]
        sides = {str(side["team"]["id"]): side for side in played["competitors"]}
        begin = datetime.fromisoformat(event["date"])
        if team not in sides or begin.tzinfo is None:
            return None
        done = bool(status.get("completed"))
        off = any(word in status["name"] for word in ("POSTPONED", "CANCELED", "CANCELLED"))
        if off or (status["state"] == "post" and not done):
            return None
        known = event.get("timeValid", played.get("timeValid", True)) or status["state"] != "pre"
        if known:
            start = dt_util.as_utc(begin).isoformat()
        else:  # midnight in New York stands for a day without a time
            start = begin.astimezone(ZoneInfo("America/New_York")).date().isoformat()
        return {
            "id": str(event["id"]),
            "title": str(event.get("shortName") or event.get("name") or "")[:80],
            "start": start,
            "live": status["state"] == "in",
            "done": done,
            "won": done and sides[team].get("winner") is True,
        }
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None


def begins(game: Game) -> datetime | None:
    """None while only the day is known."""
    return datetime.fromisoformat(game["start"]) if len(game["start"]) > 10 else None


def settle(
    found: dict[str, Any], old: Game | None, now: datetime, length: timedelta, watched: bool
) -> Game:
    """Work out the end, which isn't in the answers. While a game is watched it is when the
    result came in."""
    game = {key: found[key] for key in ("id", "title", "start", "done", "won")}
    if (start := begins(game)) is None:
        return {**game, "end": game["start"]}
    end = start + length
    if old and old["start"] == game["start"]:
        end = datetime.fromisoformat(old["end"])
    if game["done"]:
        if not (old and old["done"]):
            end = now if watched else min(now, start + length)
    elif found["live"] and now < start + LONGEST and end - now < timedelta(minutes=5):
        end = now + timedelta(minutes=15)  # it takes longer
    return {**game, "end": max(end, start + timedelta(minutes=1)).isoformat()}


def due(game: Game, now: datetime) -> bool:
    """Being played, as far as we know."""
    start = begins(game)
    return start is not None and not game["done"] and start <= now < start + LONGEST


def usual_length(league: str) -> timedelta:
    known = LEAGUES.get(league)
    return timedelta(minutes=known[1] if known else SPORTS[league.partition("/")[0]])


async def _async_get(hass: HomeAssistant, path: str, **params: str) -> dict[str, Any] | None:
    try:
        async with async_get_clientsession(hass).get(
            path if path.startswith("https:") else f"{URL}/{path}", params=params, timeout=ClientTimeout(total=20)
        ) as response:
            response.raise_for_status()
            answer = await response.json(content_type=None)
    except (ClientError, TimeoutError, ValueError) as err:
        _LOGGER.debug("Could not read %s: %s", path, err)
        return None
    return answer if isinstance(answer, dict) else None


def _team(team: dict[str, Any]) -> dict[str, Any]:
    colors = [team.get("color"), team.get("alternateColor")]
    return {
        "id": str(team["id"]),
        "name": str(team["displayName"]),
        "short": str(team.get("shortDisplayName") or team["displayName"]),
        "colors": [c.lower() for c in colors if isinstance(c, str) and len(c) == 6],
    }


async def async_find(hass: HomeAssistant, text: str) -> dict[str, Any] | None:
    """Teams and leagues of any kind by name, or None when they can't be read."""
    text = " ".join(text.split()).casefold()
    known = hass.data.setdefault(FOUND, {})
    if text in known:
        return known[text]
    answers = await asyncio.gather(
        *(_async_get(hass, SEARCH_URL, query=text, limit="30", type=kind) for kind in ("team", "league"))
    )
    if None in answers:
        return None
    found: dict[str, Any] = {"teams": [], "leagues": []}
    for kind, answer in zip(("team", "league"), answers, strict=True):
        for group in answer.get("results") or []:
            for item in group.get("contents") or []:
                league = f"{item.get('sport')}/{item.get('defaultLeagueSlug')}"
                name = item.get("displayName")
                if item.get("type") != kind or not name or not re.fullmatch(LEAGUE_PATTERN, league):
                    continue
                if kind == "league":
                    found["leagues"].append({"league": league, "name": str(name)})
                    continue
                team = str(item.get("uid")).rpartition("~t:")[2]
                if re.fullmatch(TEAM_PATTERN, team):
                    about = LEAGUES[league][0] if league in LEAGUES else item.get("subtitle") or ""
                    found["teams"].append(
                        {"league": league, "id": team, "name": str(name), "about": str(about)}
                    )
    if len(known) >= 200:
        known.clear()
    known[text] = found
    return found


async def async_team(hass: HomeAssistant, league: str, team: str) -> dict[str, Any] | None:
    """One team with its colors, or None when it can't be read."""
    answer = await _async_get(hass, f"{league}/teams/{team}")
    try:
        return _team(answer["team"]) if answer else None
    except (KeyError, TypeError):
        return None


async def async_has_schedule(hass: HomeAssistant, league: str, team: str) -> bool:
    return await _async_schedule(hass, f"{league}/{team}") is not None


async def async_teams(hass: HomeAssistant, league: str) -> list[dict[str, Any]]:
    """[{"id", "name", "short", "colors"}] by name. Empty when it can't be read."""
    known = hass.data.setdefault(TEAMS, {})
    if league in known:
        return known[league]
    answer = await _async_get(hass, f"{league}/teams", limit="1000")
    teams = []
    try:
        for item in answer["sports"][0]["leagues"][0]["teams"] if answer else []:
            teams.append(_team(item["team"]))
    except (KeyError, IndexError, TypeError):
        _LOGGER.debug("Unexpected list of teams for %s", league)
    teams.sort(key=lambda team: team["name"].casefold())
    if teams:
        known[league] = teams
    return teams


async def _async_schedule(hass: HomeAssistant, key: str) -> list[dict[str, Any]] | None:
    league, _, team = key.rpartition("/")
    path = f"{league}/teams/{team}/schedule"
    # Soccer has its results and what is still to come in two lists.
    wanted = [{}, {"fixture": "true"}] if league.startswith("soccer/") else [{}]
    answers = [await _async_get(hass, path, **params) for params in wanted]
    if any(answer is None or not isinstance(answer.get("events"), list) for answer in answers):
        return None
    return [g for answer in answers for e in answer["events"] if (g := parse_game(e, team))]


class GameWatch:
    """Keeps the games of the teams that are followed: a few times a day, and every minute
    while one is being played."""

    def __init__(
        self,
        hass: HomeAssistant,
        teams: Callable[[], set[str]],
        load: Callable[[], dict[str, list[Game]]],
        save: Callable[[dict[str, list[Game]]], Awaitable[None]],
    ) -> None:
        self.hass = hass
        self._teams = teams
        self._load = load
        self._save = save
        self._timer: CALLBACK_TYPE | None = None
        self._stopped = False
        self._lock = asyncio.Lock()
        self._read_at: dict[str, datetime] = {}  # when to read a team's schedule again
        self._watched: dict[str, datetime] = {}  # games seen while they weren't over

    @callback
    def async_stop(self) -> None:
        self._stopped = True
        self._cancel()

    def _cancel(self) -> None:
        if self._timer:
            self._timer()
            self._timer = None

    async def async_look(self, _now: datetime | None = None) -> None:
        async with self._lock:
            before = self._load()
            games = {}
            for key in sorted(self._teams()):
                games[key] = await self._async_team(key, before.get(key, []))
            if self._stopped:
                return
            if games != before:
                await self._save(games)
            self._cancel()
            if games:
                self._timer = async_track_point_in_utc_time(
                    self.hass, self.async_look, self._next(games)
                )

    async def _async_team(self, key: str, old: list[Game]) -> list[Game]:
        league, _, team = key.rpartition("/")
        length = usual_length(league)
        now = dt_util.utcnow()
        known = {game["id"]: game for game in old}
        found: dict[str, dict[str, Any]] = {}
        whole = now >= self._read_at.get(key, now)
        if whole:
            listed = await _async_schedule(self.hass, key)
            self._read_at[key] = now + (RETRY if listed is None else READ_EVERY)
            whole = listed is not None
            found = {game["id"]: game for game in listed or []}
        # The schedule can lag behind, so a game being played is asked for by itself.
        for game in [*found.values(), *(g for g in old if g["id"] not in found)]:
            if due(game, now):
                event = await _async_get(self.hass, f"{league}/scoreboard/{game['id']}")
                if event and (latest := parse_game(event, team)):
                    found[game["id"]] = latest
        result = {}
        for game_id, game in found.items():
            seen = self._watched.get(game_id)
            watched = seen is not None and now - seen < timedelta(minutes=10)
            settled = settle(game, known.get(game_id), now, length, watched)
            if settled["done"]:
                if self._watched.pop(game_id, None):  # look once more, in case it is corrected
                    self._read_at[key] = min(self._read_at[key], now + RETRY)
            elif due(settled, now):
                self._watched[game_id] = now
            result[game_id] = settled
        for game in old:
            # Schedules drop past games when a new part of the season begins.
            if game["id"] not in result and (not whole or game["done"] or due(game, now)):
                result[game["id"]] = game
        first, last = (now - KEEP).isoformat(), (now + AHEAD).isoformat()
        return sorted(
            (g for g in result.values() if first <= g["start"] <= last),
            key=lambda g: (g["start"], g["id"]),
        )

    def _next(self, games: dict[str, list[Game]]) -> datetime:
        now = dt_util.utcnow()
        times = [now + READ_EVERY]
        for key, listed in games.items():
            for game in listed:
                if due(game, now):
                    times.append(now + LIVE)
                elif (start := begins(game)) and now < start:
                    times.append(start)
                    if start - now < 6 * READ_SOON:
                        soon = now + READ_SOON
                        self._read_at[key] = min(self._read_at[key], soon)
            times.append(max(self._read_at[key], now + LIVE))
        return min(times)
