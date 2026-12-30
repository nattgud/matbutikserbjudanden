"""Inställningar: inköpslista, butiker och webbläsare för Coop."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from . import coop, markning
from .const import (
    BUTIKER,
    CONF_BESKRIVNINGAR,
    CONF_BUTIKER,
    CONF_LISTA,
    CONF_NOTIS,
    CONF_WEBBLASARE,
    DOMAIN,
)
from .coordinator import butiks_id

_ALLA = [SelectOptionDict(value=butiks_id(k, i), label=n) for n, k, i in BUTIKER]
_FORVALDA = [butiks_id(k, i) for _, k, i in BUTIKER if k != "coop"]

SCHEMA = vol.Schema({
    vol.Required(CONF_LISTA): EntitySelector(EntitySelectorConfig(domain="todo")),
    vol.Optional(CONF_BESKRIVNINGAR, default=True): BooleanSelector(),
    vol.Optional(CONF_NOTIS): DeviceSelector(DeviceSelectorConfig(
        integration="mobile_app", multiple=True)),
    vol.Required(CONF_BUTIKER, default=_FORVALDA): SelectSelector(SelectSelectorConfig(
        options=_ALLA, multiple=True, mode=SelectSelectorMode.LIST)),
    vol.Optional(CONF_WEBBLASARE): TextSelector(),
})


async def _kontrollera(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, str]:
    if not data[CONF_BUTIKER]:
        return {CONF_BUTIKER: "ingen_butik"}
    if any(b.startswith("coop:") for b in data[CONF_BUTIKER]):
        if not data.get(CONF_WEBBLASARE):
            return {CONF_WEBBLASARE: "webblasare_kravs"}
        try:
            await coop.testa(async_get_clientsession(hass), data[CONF_WEBBLASARE])
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, RuntimeError):
            return {CONF_WEBBLASARE: "webblasare_svarar_inte"}
    return {}


class Konfigurering(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return Alternativ()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fel: dict[str, str] = {}
        if user_input is not None and not (fel := await _kontrollera(self.hass, user_input)):
            return self.async_create_entry(
                title="Matbutikserbjudanden", data={}, options=user_input)
        return self.async_show_form(
            step_id="user", errors=fel,
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input))


class Alternativ(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fel: dict[str, str] = {}
        if user_input is not None and not (fel := await _kontrollera(self.hass, user_input)):
            if (gammal := self.config_entry.options[CONF_LISTA]) != user_input[CONF_LISTA]:
                await markning.async_skriv(self.hass, gammal, None)
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init", errors=fel,
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or self.config_entry.options))
