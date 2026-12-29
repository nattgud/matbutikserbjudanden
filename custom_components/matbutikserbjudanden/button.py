"""Knapp för att hämta erbjudandena direkt."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ErbjudandenEntry
from .entity import ErbjudandenEntitet


async def async_setup_entry(hass: HomeAssistant, entry: ErbjudandenEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([HamtaKnapp(entry.runtime_data, "hamta_nu")])


class HamtaKnapp(ErbjudandenEntitet, ButtonEntity):
    async def async_press(self) -> None:
        self.coordinator.async_borja_hamta()
