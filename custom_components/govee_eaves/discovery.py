"""Find Govee lights without typing an IP address.

Govee controllers answer a network scan on UDP port 4002, and only one program can use that
port. Home Assistant's built-in "Govee lights local" integration has it when installed, so
its device list is used. Without that integration, this scans the network for a few seconds.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
from dataclasses import dataclass

from homeassistant.core import HomeAssistant

from .const import BUILTIN_DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_ADDRESS = "239.255.255.250"
SCAN_PORT = 4001
REPLY_PORT = 4002
SCAN_TIME = 3.0
SCAN_MESSAGE = json.dumps(
    {"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}, separators=(",", ":")
).encode()


@dataclass(frozen=True)
class FoundLight:
    device_id: str  # Govee's own ID for the controller; stays the same when the IP changes
    ip: str
    sku: str


def builtin_lights(hass: HomeAssistant) -> list[FoundLight]:
    """Lights the built-in integration knows about (none if it isn't running)."""
    found = []
    for entry in hass.config_entries.async_entries(BUILTIN_DOMAIN):
        # Another integration's internals: if they ever change, act as if nothing was found.
        for device in getattr(getattr(entry, "runtime_data", None), "devices", None) or []:
            try:
                found.append(FoundLight(device.fingerprint, device.ip, device.sku))
            except AttributeError:
                _LOGGER.debug("Unexpected built-in Govee device: %r", device)
    return found


class _Replies(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.found: dict[str, FoundLight] = {}

    def datagram_received(self, data: bytes, addr: tuple) -> None:
        try:
            msg = json.loads(data)["msg"]
            if msg["cmd"] != "scan":
                return
            # The address it came from, not the one it claims.
            light = FoundLight(str(msg["data"]["device"]), addr[0], str(msg["data"]["sku"]))
        except (ValueError, KeyError, TypeError):
            return  # something else on the network
        self.found[light.device_id] = light


async def async_scan(hass: HomeAssistant) -> list[FoundLight]:
    """Ask the network. Finds nothing if another program is using the reply port."""
    try:
        transport, replies = await hass.loop.create_datagram_endpoint(
            _Replies, local_addr=("0.0.0.0", REPLY_PORT), family=socket.AF_INET
        )
    except OSError as err:
        _LOGGER.debug("Can't scan for Govee lights: %s", err)
        return []
    try:
        for _ in range(3):  # controllers miss packets
            transport.sendto(SCAN_MESSAGE, (SCAN_ADDRESS, SCAN_PORT))
            await asyncio.sleep(SCAN_TIME / 3)
    finally:
        transport.close()
    return list(replies.found.values())


async def async_find_lights(hass: HomeAssistant) -> list[FoundLight]:
    # Never scan while the built-in integration is installed: holding the port, even
    # briefly, could stop it from starting.
    if hass.config_entries.async_entries(BUILTIN_DOMAIN, include_disabled=False):
        return builtin_lights(hass)
    return await async_scan(hass)
