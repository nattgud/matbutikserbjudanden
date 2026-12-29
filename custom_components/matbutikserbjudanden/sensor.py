"""Sensorer för matchade och hämtade erbjudanden."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ErbjudandenEntry
from .entity import ErbjudandenEntitet

_VISA = ("namn", "marke", "storlek", "erbjudande", "jfr", "jfr_enhet", "butik", "medlem",
         "fran", "till")


async def async_setup_entry(hass: HomeAssistant, entry: ErbjudandenEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    k = entry.runtime_data
    async_add_entities([
        PaListan(k, "pa_listan"), AntalErbjudanden(k, "antal"), SenastHamtad(k, "senast_hamtad"),
        BilligasteButik(k, "billigaste_butik")])


class PaListan(ErbjudandenEntitet, SensorEntity):
    """Antal rader i inköpslistan som har ett erbjudande."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"rader"})  # för stort för historiken

    @property
    def native_value(self) -> int:
        return sum(1 for r in self.coordinator.data["rader"] if r["traffar"])

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "inkopslista": self.coordinator.data["lista"],
            "rader": [
                {"rad": r["rad"], "antal": len(r["traffar"]),
                 "basta": {f: r["traffar"][0][f] for f in _VISA}}
                for r in self.coordinator.data["rader"] if r["traffar"]],
        }


class BilligasteButik(ErbjudandenEntitet, SensorEntity):
    """Butiken där hela listan kostar minst, med billigaste vara per rad."""

    _unrecorded_attributes = frozenset({"rader", "butiker"})

    @property
    def native_value(self) -> str | None:
        butiker = self.coordinator.data["jamforelse"]["lista"]["butiker"]
        return butiker[0]["butik"] if len(butiker) > 1 else None

    @property
    def extra_state_attributes(self) -> dict:
        jamforelse = self.coordinator.data["jamforelse"]
        return {
            "butiker": jamforelse["lista"]["butiker"],
            "rader": [{"rad": r["rad"], "billigast": {f: r["butiker"][0][f] for f in _VISA}}
                      for r in jamforelse["rader"] if r["butiker"]],
        }


class AntalErbjudanden(ErbjudandenEntitet, SensorEntity):
    """Antal aktuella erbjudanden, med status per butik."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"butiker"})

    @property
    def native_value(self) -> int:
        return self.coordinator.data["antal"]

    @property
    def extra_state_attributes(self) -> dict:
        return {"butiker": self.coordinator.data["butiker"]}


class SenastHamtad(ErbjudandenEntitet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        senast = self.coordinator.data["senast"]
        return datetime.fromisoformat(senast) if senast else None
