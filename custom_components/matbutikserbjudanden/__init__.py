"""Veckans erbjudanden från matbutiker, sökbara och matchade mot inköpslistan."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import markning, websocket
from .const import CONF_LISTA, DOMAIN
from .coordinator import Erbjudanden, ErbjudandenEntry, lager, vallager
from .matchning import SORTERING
from .priser import forradslager, prislager

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATTFORMAR = [Platform.BUTTON, Platform.SENSOR]
PANEL_FIL = f"/{DOMAIN}_filer/panel.js"

SOK_SCHEMA = vol.Schema({
    vol.Optional("text", default=""): cv.string,
    vol.Optional("butik"): cv.string,
    vol.Optional("max_pris"): vol.Coerce(float),
    vol.Optional("medlem", default=True): cv.boolean,
    vol.Optional("sortera", default="jfr"): vol.In(list(SORTERING)),
    vol.Optional("max_antal", default=50): vol.All(vol.Coerce(int), vol.Range(min=1)),
})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registrerar det som bara får registreras en gång."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(PANEL_FIL, str(Path(__file__).parent / "frontend" / "panel.js"), False)])
    websocket.async_registrera(hass)

    async def _sok(anrop: ServiceCall) -> dict:
        poster = hass.config_entries.async_loaded_entries(DOMAIN)
        if not poster:
            raise ServiceValidationError("Matbutikserbjudanden är inte igång")
        villkor = dict(anrop.data)
        max_antal = villkor.pop("max_antal")
        traffar = poster[0].runtime_data.sok(**villkor)
        return {"antal": len(traffar), "erbjudanden": traffar[:max_antal]}

    hass.services.async_register(
        DOMAIN, "sok", _sok, schema=SOK_SCHEMA, supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ErbjudandenEntry) -> bool:
    entry.runtime_data = koordinator = Erbjudanden(hass, entry)
    await koordinator.async_starta()
    await hass.config_entries.async_forward_entry_setups(entry, PLATTFORMAR)

    version = (await async_get_integration(hass, DOMAIN)).version
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=DOMAIN,
        webcomponent_name="matbutikserbjudanden-panel",
        module_url=f"{PANEL_FIL}?v={version}",
        sidebar_title="Erbjudanden",
        sidebar_icon="mdi:tag-search",
        require_admin=False,
    )
    entry.async_on_unload(lambda: frontend.async_remove_panel(hass, DOMAIN))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ErbjudandenEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATTFORMAR)


async def async_remove_entry(hass: HomeAssistant, entry: ErbjudandenEntry) -> None:
    await markning.async_skriv(hass, entry.options[CONF_LISTA], None)
    await lager(hass).async_remove()
    await prislager(hass).async_remove()
    await forradslager(hass).async_remove()
    await vallager(hass).async_remove()
