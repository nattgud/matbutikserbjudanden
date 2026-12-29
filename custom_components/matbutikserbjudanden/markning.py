"""Skriver billigaste butiken i inköpslistans beskrivningar."""

from __future__ import annotations

import logging

from homeassistant.components.todo import TodoListEntityFeature
from homeassistant.const import ATTR_SUPPORTED_FEATURES, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from . import beskrivning

_LOGGER = logging.getLogger(__name__)


def har_beskrivningar(hass: HomeAssistant, lista: str) -> bool | None:
    """None om listan inte är tillgänglig just nu."""
    tillstand = hass.states.get(lista)
    if tillstand is None or tillstand.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    stod = tillstand.attributes.get(ATTR_SUPPORTED_FEATURES, 0)
    return bool(stod & TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM)


async def async_skriv(
    hass: HomeAssistant, lista: str, texter: dict[str, str | None] | None) -> str | None:
    """Uppdaterar raderna vars text har ändrats. Utan texter tas alla våra texter bort.

    Returnerar felet om listan inte tog emot någon av ändringarna.
    """
    if not har_beskrivningar(hass, lista):
        return None
    try:
        # Läses om här, så att en beskrivning som användaren nyss skrev inte skrivs över.
        svar = await hass.services.async_call(
            "todo", "get_items", {"status": ["needs_action", "completed"]},
            target={"entity_id": lista}, blocking=True, return_response=True)
    except Exception as fel:  # noqa: BLE001 - listan kan komma från vilken integration som helst
        return _feltext(fel)
    rader = svar.get(lista, {}).get("items", [])
    if texter is None:
        texter = {r.get("summary"): None for r in rader}
    skrivna, felet = 0, None
    for uid, ny in beskrivning.andringar(rader, texter):
        try:
            await hass.services.async_call(
                "todo", "update_item", {"item": uid, "description": ny},
                target={"entity_id": lista}, blocking=True)
            skrivna += 1
        except Exception as fel:  # noqa: BLE001 - raden kan ha tagits bort, fortsätt med nästa
            _LOGGER.debug("Kunde inte skriva beskrivning i %s: %s", lista, fel)
            felet = _feltext(fel)
    return None if skrivna else felet


def _feltext(fel: Exception) -> str:
    return (str(fel).splitlines() or [""])[0] or type(fel).__name__
