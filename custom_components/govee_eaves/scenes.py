"""Govee app scenes: the list for a model, downloaded once and then kept on disk.

Govee serves each model's scene list from a public address, without an account or key. Only
the model number is sent. Playing a scene is local, like everything else here.
"""

from __future__ import annotations

import base64
import logging
import time
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

LIBRARY_URL = "https://app2.govee.com/appsku/v1/light-effect-libraries"
HEADERS = {"AppVersion": "5.6.01"}
MAX_AGE = 30 * 24 * 3600  # look for new seasonal scenes about once a month


@dataclass(frozen=True)
class Scene:
    code: int
    param: bytes
    category: str = ""


def parse_library(payload: Any, reserved: Collection[str] = ()) -> dict[str, Scene]:
    """Govee's scene list -> {name: Scene}, in the app's order. Broken entries are skipped.
    Repeated names, and ``reserved`` ones, get a number."""
    scenes: dict[str, Scene] = {}
    try:
        items = [
            (" ".join(str(cat.get("categoryName") or "").split()), item)
            for cat in payload["data"]["categories"]
            for item in cat["scenes"]
        ]
        for category, item in items:
            base = " ".join(str(item["sceneName"]).split())  # some use odd spaces
            variants = item.get("lightEffects") or []
            for effect in variants:
                try:
                    code = int(effect["sceneCode"])
                    param = base64.b64decode(effect.get("scenceParam") or "", validate=True)
                except (KeyError, TypeError, ValueError):
                    continue
                if not 0 < code <= 0xFFFF:
                    continue
                variant = " ".join(str(effect.get("scenceName") or "").split())
                name = f"{base} {variant}" if variant and len(variants) > 1 else base
                unique, n = name, 2
                while unique in scenes or unique in reserved:
                    unique, n = f"{name} ({n})", n + 1
                scenes[unique] = Scene(code, param, category)
    except (KeyError, TypeError, AttributeError) as err:
        raise ValueError("unexpected scene list format") from err
    return scenes


def _store(hass: HomeAssistant, sku: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.scenes.{sku.lower()}")


async def async_saved_scenes(hass: HomeAssistant, sku: str) -> tuple[dict[str, Scene], bool]:
    """(scenes saved on disk, whether it's time to download the list again)."""
    if not (saved := await _store(hass, sku).async_load()):
        return {}, True
    scenes = {
        name: Scene(code, base64.b64decode(param), *category)
        for name, (code, param, *category) in saved["scenes"].items()
    }
    # Lists saved before 0.5.2 have no categories.
    outdated = not any(scene.category for scene in scenes.values())
    return scenes, outdated or time.time() - saved["fetched"] > MAX_AGE


async def async_download_scenes(
    hass: HomeAssistant, sku: str, reserved: Collection[str] = ()
) -> dict[str, Scene]:
    """Download and save the list. Empty when that fails: scenes are an extra, so a missing
    internet connection must not break the lights."""
    try:
        async with async_get_clientsession(hass).get(
            LIBRARY_URL, params={"sku": sku}, headers=HEADERS, timeout=ClientTimeout(total=15)
        ) as response:
            response.raise_for_status()
            scenes = parse_library(await response.json(content_type=None), reserved)
    except (ClientError, TimeoutError, ValueError) as err:
        _LOGGER.info("Could not download Govee's scene list for %s: %s", sku, err)
        return {}
    if scenes:
        await _store(hass, sku).async_save(
            {
                "fetched": time.time(),
                "scenes": {
                    name: [scene.code, base64.b64encode(scene.param).decode(), scene.category]
                    for name, scene in scenes.items()
                },
            }
        )
    return scenes
