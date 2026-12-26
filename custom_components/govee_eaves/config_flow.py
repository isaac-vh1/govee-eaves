"""Setup and options screens."""

from __future__ import annotations

import ipaddress
import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from . import discovery, set_hidden
from .const import (
    BULB_MODES,
    BUILTIN_DOMAIN,
    CONF_BULB_MODE,
    CONF_FOLLOW,
    CONF_GOVEE_ID,
    CONF_HIDE_FOLLOWED,
    CONF_LIGHTS,
    CONF_MODEL,
    CONF_REPEAT,
    CONF_SEGMENT_ENTITIES,
    CONF_SEGMENTS,
    DEFAULT_MODEL,
    DEFAULT_REPEAT,
    DOMAIN,
    MATTER_DOMAIN,
    MODELS,
    default_bulb_mode,
)
from .protocol import MAX_SEGMENTS, MAX_STREAM_LIGHTS

MANUAL = "manual"
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.?)+$")


def valid_host(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return bool(HOSTNAME.match(host))
    return True


def _number(lo: int, hi: int) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=lo, max=hi, step=1, mode=selector.NumberSelectorMode.BOX)
    )


def only_builtin_light(hass: HomeAssistant) -> str | None:
    """The built-in integration's light, when there is exactly one to choose from."""
    lights = [
        ent.entity_id
        for ent in er.async_get(hass).entities.values()
        if ent.platform == BUILTIN_DOMAIN and ent.domain == "light"
    ]
    return lights[0] if len(lights) == 1 else None


def counts_schema(
    segments: int,
    lights: int,
    entities: bool,
    follow: str | None,
    hide: bool,
    repeat: int | None,
    bulb_mode: str,
) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required(CONF_SEGMENTS, default=segments): _number(1, MAX_SEGMENTS),
        vol.Required(CONF_LIGHTS, default=lights): _number(0, MAX_STREAM_LIGHTS),
        vol.Optional(
            CONF_FOLLOW, description={"suggested_value": follow}
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter=[
                    {"domain": "light", "integration": MATTER_DOMAIN},
                    {"domain": "light", "integration": BUILTIN_DOMAIN},
                ]
            )
        ),
        vol.Required(CONF_HIDE_FOLLOWED, default=hide): selector.BooleanSelector(),
        vol.Required(CONF_SEGMENT_ENTITIES, default=entities): selector.BooleanSelector(),
        vol.Required(CONF_BULB_MODE, default=bulb_mode): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(BULB_MODES),
                translation_key=CONF_BULB_MODE,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
    }
    if repeat is not None:
        fields[vol.Required(CONF_REPEAT, default=repeat)] = _number(1, 5)
    return vol.Schema(fields)


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    """Whole numbers as ints, and an emptied "follow" field as None so it stays empty."""
    return {CONF_FOLLOW: None} | {k: int(v) if isinstance(v, float) else v for k, v in data.items()}


class GoveeEavesConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._found: dict[str, discovery.FoundLight] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entries = self._async_current_entries()
        known = {e.data.get(CONF_GOVEE_ID) for e in entries} | {e.data[CONF_HOST] for e in entries}
        self._found = {
            light.device_id: light
            for light in await discovery.async_find_lights(self.hass)
            if light.device_id not in known and light.ip not in known
        }
        return await (self.async_step_pick() if self._found else self.async_step_manual())

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose from the lights that were found."""
        if user_input is not None:
            if user_input[CONF_GOVEE_ID] == MANUAL:
                return await self.async_step_manual()
            light = self._found[user_input[CONF_GOVEE_ID]]
            await self.async_set_unique_id(light.device_id)
            self._abort_if_unique_id_configured()
            self._data = {
                CONF_NAME: user_input[CONF_NAME],
                CONF_GOVEE_ID: light.device_id,
                CONF_HOST: light.ip,
                CONF_MODEL: light.sku if light.sku in MODELS else "OTHER",
            }
            return await self.async_step_counts()

        # Supported models first, so the preselected one is most likely the eave lights.
        lights = sorted(self._found.values(), key=lambda li: (li.sku not in MODELS, li.sku, li.ip))
        options = [
            selector.SelectOptionDict(value=li.device_id, label=f"{li.sku} ({li.ip})")
            for li in lights
        ]
        options.append(selector.SelectOptionDict(value=MANUAL, label="Enter an IP address"))
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_GOVEE_ID, default=lights[0].device_id
                    ): selector.SelectSelector(selector.SelectSelectorConfig(options=options)),
                    vol.Required(CONF_NAME, default="Eave lights"): str,
                }
            ),
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if not valid_host(host):
                errors[CONF_HOST] = "invalid_host"
            else:
                await self.async_set_unique_id(host.lower())
                self._abort_if_unique_id_configured()
                self._async_abort_entries_match({CONF_HOST: host})
                self._data = {**user_input, CONF_HOST: host}
                return await self.async_step_counts()

        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_NAME, default="Eave lights"): str,
                    vol.Required(CONF_MODEL, default=DEFAULT_MODEL): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value=k, label=f"{k}: {v['label']}"
                                                          if k != "OTHER" else v["label"])
                                for k, v in MODELS.items()
                            ],
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_counts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            data = {**self._data, **_clean(user_input)}
            return self.async_create_entry(title=data.pop(CONF_NAME), data=data)

        model = MODELS[self._data[CONF_MODEL]]
        return self.async_show_form(
            step_id="counts",
            data_schema=counts_schema(
                model["segments"],
                model["lights"],
                False,
                only_builtin_light(self.hass),
                True,
                None,
                default_bulb_mode(self._data[CONF_MODEL]),
            ),
            description_placeholders={"model": model["label"]},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GoveeEavesOptionsFlow()


class GoveeEavesOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            data = _clean(user_input)
            old = current.get(CONF_FOLLOW)
            if old and old != data[CONF_FOLLOW]:
                set_hidden(self.hass, old, False)
            return self.async_create_entry(data=data)

        return self.async_show_form(
            step_id="init",
            data_schema=counts_schema(
                int(current[CONF_SEGMENTS]),
                int(current.get(CONF_LIGHTS, 0)),
                bool(current.get(CONF_SEGMENT_ENTITIES, False)),
                current.get(CONF_FOLLOW, only_builtin_light(self.hass)),
                bool(current.get(CONF_HIDE_FOLLOWED, True)),
                int(current.get(CONF_REPEAT, DEFAULT_REPEAT)),
                current.get(CONF_BULB_MODE, default_bulb_mode(current.get(CONF_MODEL))),
            ),
        )
