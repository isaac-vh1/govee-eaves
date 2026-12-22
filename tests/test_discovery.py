"""Finding lights without an IP address, and following them to a new one."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.govee_eaves import async_update_address, discovery
from custom_components.govee_eaves.const import DOMAIN
from custom_components.govee_eaves.discovery import FoundLight

from .test_main_light import setup

REAL_SCAN = discovery.async_scan  # before the network fixture replaces it
EAVES = FoundLight("AA:BB", "192.0.2.10", "H705E")
LAMP = FoundLight("CC:DD", "192.0.2.11", "H6076")


async def start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_pick_found_lights(hass: HomeAssistant, controller, network) -> None:
    network += [LAMP, EAVES]
    flow = await start(hass)
    assert flow["step_id"] == "pick"
    defaults = flow["data_schema"]({})
    assert defaults["govee_id"] == "AA:BB", "the eave lights are preselected, not the lamp"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], defaults)
    assert flow["step_id"] == "counts"
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], flow["data_schema"]({})
    )
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    data = flow["data"]
    assert (data["host"], data["model"], data["segments"]) == ("192.0.2.10", "H705E", 18)
    assert flow["result"].unique_id == "AA:BB"
    await hass.async_block_till_done()

    # Lights that are already set up aren't offered again.
    network.remove(LAMP)
    assert (await start(hass))["step_id"] == "manual"


async def test_can_still_type_an_address(hass: HomeAssistant, network) -> None:
    network.append(EAVES)
    flow = await start(hass)
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"govee_id": "manual", "name": "x"}
    )
    assert flow["step_id"] == "manual"


async def test_uses_builtin_integration_instead_of_scanning(
    hass: HomeAssistant, network
) -> None:
    network.append(LAMP)
    entry = MockConfigEntry(domain="govee_light_local")
    entry.add_to_hass(hass)
    assert await discovery.async_find_lights(hass) == [], "installed but not running: no scan"
    entry.runtime_data = SimpleNamespace(
        devices=[SimpleNamespace(fingerprint="AA:BB", ip="192.0.2.10", sku="H705E"), object()]
    )
    assert await discovery.async_find_lights(hass) == [EAVES]


async def test_address_change(hass: HomeAssistant, controller, network) -> None:
    network.append(FoundLight("AA:BB", "127.0.0.1", "H705E"))
    entry = await setup(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    device = entry.runtime_data
    assert entry.data["govee_id"] == "AA:BB", "set up by address: the ID is filled in"

    network[:] = [LAMP]
    await async_update_address(hass, entry, device)
    assert device.host == "127.0.0.1", "not found: keep the address"

    network[:] = [FoundLight("AA:BB", "127.0.0.2", "H705E")]
    await async_update_address(hass, entry, device)
    await hass.async_block_till_done()
    assert (device.host, entry.data["host"]) == ("127.0.0.2", "127.0.0.2")
    assert entry.runtime_data is device, "no reload, so animations keep running"


async def test_scan(hass: HomeAssistant, monkeypatch, socket_enabled) -> None:
    class Light(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport

        def datagram_received(self, data, addr):
            assert json.loads(data)["msg"]["cmd"] == "scan"
            self.transport.sendto(b"noise", addr)
            reply = {"msg": {"cmd": "scan", "data": {"device": "AA:BB", "sku": "H705E"}}}
            self.transport.sendto(json.dumps(reply).encode(), addr)

    transport, _ = await hass.loop.create_datagram_endpoint(Light, local_addr=("127.0.0.1", 0))
    monkeypatch.setattr(discovery, "SCAN_ADDRESS", "127.0.0.1")
    monkeypatch.setattr(discovery, "SCAN_PORT", transport.get_extra_info("sockname")[1])
    monkeypatch.setattr(discovery, "REPLY_PORT", 0)
    monkeypatch.setattr(discovery, "SCAN_TIME", 0.15)
    assert await REAL_SCAN(hass) == [FoundLight("AA:BB", "127.0.0.1", "H705E")]
    # Port taken by another program: no lights, no error.
    monkeypatch.setattr(discovery, "REPLY_PORT", transport.get_extra_info("sockname")[1])
    transport.close()
    await asyncio.sleep(0)
    busy, _ = await hass.loop.create_datagram_endpoint(
        asyncio.DatagramProtocol, local_addr=("0.0.0.0", discovery.REPLY_PORT)
    )
    assert await REAL_SCAN(hass) == []
    busy.close()
