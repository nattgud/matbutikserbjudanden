"""Skriver billigaste butiken i inköpslistans beskrivningar."""

from __future__ import annotations

import logging

from homeassistant.components.todo import TodoListEntityFeature
from homeassistant.const import ATTR_SUPPORTED_FEATURES, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import beskrivning

_LOGGER = logging.getLogger(__name__)


def har_beskrivningar(hass: HomeAssistant, lista: str) -> bool | None:
    """None om listan inte är tillgänglig just nu."""
    tillstand = hass.states.get(lista)
    if tillstand is None or tillstand.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    stod = tillstand.attributes.get(ATTR_SUPPORTED_FEATURES, 0)
    return bool(stod & TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM)


async def async_skriv(hass: HomeAssistant, lista: str, texter: dict[str, str | None] | None) -> None:
    """Uppdaterar raderna vars text har ändrats. Utan texter tas alla våra texter bort."""
    if not har_beskrivningar(hass, lista):
        return
    try:
        # Läses om här, så att en beskrivning som användaren nyss skrev inte skrivs över.
        svar = await hass.services.async_call(
            "todo", "get_items", {"status": ["needs_action", "completed"]},
            target={"entity_id": lista}, blocking=True, return_response=True)
        rader = svar.get(lista, {}).get("items", [])
        if texter is None:
            texter = {r.get("summary"): None for r in rader}
        for uid, ny in beskrivning.andringar(rader, texter):
            await hass.services.async_call(
                "todo", "update_item", {"item": uid, "description": ny},
                target={"entity_id": lista}, blocking=True)
    except HomeAssistantError as fel:
        # Raden kan ha tagits bort under tiden. Nästa ändring i listan ger ett nytt försök.
        _LOGGER.debug("Kunde inte skriva beskrivningar i %s: %s", lista, fel)
