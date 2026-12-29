"""Gemensam bas för integrationens entiteter."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import Erbjudanden


class ErbjudandenEntitet(CoordinatorEntity[Erbjudanden]):
    _attr_has_entity_name = True

    def __init__(self, koordinator: Erbjudanden, nyckel: str) -> None:
        super().__init__(koordinator)
        self._attr_translation_key = nyckel
        self._attr_unique_id = f"{DOMAIN}_{nyckel}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)}, name="Matbutikserbjudanden",
            entry_type=DeviceEntryType.SERVICE)
