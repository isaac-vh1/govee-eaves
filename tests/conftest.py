"""Test fixtures: a fake Govee controller that records what Home Assistant sends."""

from __future__ import annotations

import asyncio
import base64
import json

import pytest

from custom_components.govee_eaves import discovery, protocol

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def network(monkeypatch):
    """What a network scan finds. Tests put FoundLights in here."""
    found: list[discovery.FoundLight] = []

    async def scan(hass):
        return list(found)

    monkeypatch.setattr(discovery, "async_scan", scan)
    return found


class FakeController(asyncio.DatagramProtocol):
    """Collects every packet sent to it, decoded."""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def datagram_received(self, data: bytes, addr) -> None:
        self.messages.append(json.loads(data)["msg"])

    def commands(self, cmd: str) -> list[dict]:
        return [m["data"] for m in self.messages if m["cmd"] == cmd]

    def segment_frames(self) -> list[bytes]:
        return [base64.b64decode(c) for d in self.commands("ptReal") for c in d["command"]]

    def razer_packets(self) -> list[bytes]:
        return [base64.b64decode(d["pt"]) for d in self.commands("razer")]

    def clear(self) -> None:
        self.messages.clear()


@pytest.fixture
async def controller(monkeypatch, socket_enabled):
    loop = asyncio.get_running_loop()
    transport, fake = await loop.create_datagram_endpoint(
        FakeController, local_addr=("127.0.0.1", 0)
    )
    monkeypatch.setattr(protocol, "COMMAND_PORT", transport.get_extra_info("sockname")[1])
    yield fake
    transport.close()
