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
    for kommando in (ws_prenumerera, ws_erbjudanden, ws_hamta):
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
