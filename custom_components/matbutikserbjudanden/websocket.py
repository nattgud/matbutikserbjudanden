"""Panelens anslutning till integrationen."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import matchning
from .const import DOMAIN
from .coordinator import SIGNAL_UPPDATERAD, Erbjudanden


@callback
def async_registrera(hass: HomeAssistant) -> None:
    for kommando in (ws_prenumerera, ws_erbjudanden, ws_hamta, ws_varor, ws_valj):
        websocket_api.async_register_command(hass, kommando)


def _koordinator(hass: HomeAssistant) -> Erbjudanden | None:
    poster = hass.config_entries.async_loaded_entries(DOMAIN)
    return poster[0].runtime_data if poster else None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/prenumerera"})
@callback
def ws_prenumerera(hass, connection, msg) -> None:
    """Skickar matchningar och status nu och vid varje ändring."""

    @callback
    def skicka() -> None:
        if (k := _koordinator(hass)) and k.data:
            connection.send_message(websocket_api.event_message(msg["id"], k.data))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPPDATERAD, skicka)
    connection.send_result(msg["id"])
    skicka()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/erbjudanden"})
@callback
def ws_erbjudanden(hass, connection, msg) -> None:
    k = _koordinator(hass)
    connection.send_result(msg["id"], {"erbjudanden": k.alla() if k else [],
                                       "stamregler": matchning.STAMREGLER})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/hamta"})
@callback
def ws_hamta(hass, connection, msg) -> None:
    if k := _koordinator(hass):
        k.async_borja_hamta()
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/varor", vol.Required("rad"): str})
@websocket_api.async_response
async def ws_varor(hass, connection, msg) -> None:
    """Alla varor som går att välja för en rad."""
    k = _koordinator(hass)
    connection.send_result(msg["id"], await k.async_varor(msg["rad"]) if k else [])


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/valj", vol.Required("rad"): str,
    vol.Required("vara"): vol.Any(None, vol.Schema(
        {vol.Required(f): vol.Any(str, None) for f in ("butik", "namn", "marke", "storlek")}))})
@websocket_api.async_response
async def ws_valj(hass, connection, msg) -> None:
    """Väljer vilken vara som gäller för en rad, eller tar bort valet."""
    if k := _koordinator(hass):
        await k.async_valj(msg["rad"], msg["vara"])
    connection.send_result(msg["id"])
