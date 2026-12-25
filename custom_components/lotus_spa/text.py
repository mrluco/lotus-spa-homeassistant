from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import FARBMUSTER, RAUTE
from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusEinstellung, einstellungen, nachlegen

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)


def finden(koordinator: LotusKoordinator) -> list[TextEntity]:
    return [LotusEinstellungText(koordinator, g_, str(e_["id"])) for g_, daten in (koordinator.data or {}).items() for e_ in einstellungen(daten, "text")]


class LotusEinstellungText(LotusEinstellung, TextEntity):
    _attr_native_min = 0
    _attr_native_max = 7

    @property
    def pattern(self) -> str:
        return str(self.beschreibung.get("muster") or FARBMUSTER)

    @property
    def native_value(self) -> str:
        return str(self.wert or "")

    async def async_set_value(self, value: str) -> None:
        text = RAUTE + value.strip().lower().lstrip(RAUTE)
        if text != RAUTE and text != self.native_value:
            await self.setzen(text)
