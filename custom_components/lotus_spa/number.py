from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusEinstellung, LotusEntitaet, einstellungen, nachlegen, senden

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)


def finden(koordinator: LotusKoordinator) -> list[NumberEntity]:
    neu: list[NumberEntity] = []
    for g_, daten in (koordinator.data or {}).items():
        if isinstance(daten.get("volumen"), dict):
            neu.append(LotusGrundlage(koordinator, g_, "volumen", UnitOfVolume.LITERS, 1.0, 100000.0, 1.0))
        if isinstance(daten.get("strompreis"), dict):
            neu.append(LotusGrundlage(koordinator, g_, "strompreis", "ct/kWh", 0.0, 1000.0, 0.1))
        if isinstance(daten.get("urlaub"), dict):
            neu.append(LotusUrlaubsziel(koordinator, g_))
        if isinstance(daten.get("absenkung"), dict):
            neu.append(LotusAbsenkung(koordinator, g_))
        if isinstance(daten.get("badewarm"), dict):
            neu.append(LotusBadewarm(koordinator, g_))
        if (daten.get("schwimmen") or {}).get("darf"):
            neu.append(LotusSchwimmzeit(koordinator, g_))
        neu += [LotusEinstellungZahl(koordinator, g_, str(e_["id"])) for e_ in einstellungen(daten, "zahl")]
    return neu


class LotusEinstellungZahl(LotusEinstellung, NumberEntity):
    _attr_mode = NumberMode.SLIDER

    @property
    def native_min_value(self) -> float:
        return float(self.beschreibung.get("min") if isinstance(self.beschreibung.get("min"), (int, float)) else 0)

    @property
    def native_max_value(self) -> float:
        return float(self.beschreibung.get("max") if isinstance(self.beschreibung.get("max"), (int, float)) else 100)

    @property
    def native_step(self) -> float:
        return float(self.beschreibung.get("schritt") or 1)

    @property
    def native_value(self) -> float | None:
        wert = self.wert
        return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        await self.setzen(int(round(float(value))))


class LotusGrundlage(LotusEntitaet, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, koordinator: LotusKoordinator, geraet: str, was: str, einheit: str, kleinst: float, groesst: float, schritt: float) -> None:
        super().__init__(koordinator, geraet, f"grundlage_{was}")
        self.was = was
        self._attr_translation_key = was
        self._attr_native_unit_of_measurement = einheit
        self._attr_native_min_value = kleinst
        self._attr_native_max_value = groesst
        self._attr_native_step = schritt

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get(self.was), dict)

    @property
    def _gemeldeter_wert(self) -> float | None:
        wert = (self.daten.get(self.was) or {}).get("wert")
        return float(wert) if isinstance(wert, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        return self.erwartet("wert", self._gemeldeter_wert)

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        wert: float | int = int(round(value)) if self.was == "volumen" else round(float(value), 1)
        await senden(self, self.was, erwartung={"wert": float(wert)}, wert=wert)


class LotusUrlaubsziel(LotusEntitaet, NumberEntity):
    _attr_translation_key = "urlaub_ziel"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "urlaub_ziel")

    @property
    def urlaub(self) -> dict:
        return self.daten.get("urlaub") or {}

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get("urlaub"), dict)

    @property
    def native_min_value(self) -> float:
        return float(self.urlaub.get("unten") or 10.0)

    @property
    def native_max_value(self) -> float:
        return float(self.urlaub.get("oben") or 40.0)

    @property
    def _gemeldeter_wert(self) -> float | None:
        wert = self.urlaub.get("ziel")
        return float(wert) if isinstance(wert, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        return self.erwartet("wert", self._gemeldeter_wert)

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        await senden(self, "urlaub", erwartung={"wert": float(value)}, wahl=f"{float(value):.1f}")


class LotusBadewarm(LotusEntitaet, NumberEntity):
    _attr_translation_key = "badewarm"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "badewarm")

    @property
    def badewarm(self) -> dict:
        return self.daten.get("badewarm") or {}

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get("badewarm"), dict)

    @property
    def native_min_value(self) -> float:
        return float(self.badewarm.get("unten") or 15.0)

    @property
    def native_max_value(self) -> float:
        return float(self.badewarm.get("oben") or 40.0)

    @property
    def _gemeldeter_wert(self) -> float | None:
        wert = self.badewarm.get("wert")
        return float(wert) if isinstance(wert, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        return self.erwartet("wert", self._gemeldeter_wert)

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        await senden(self, "badewarm", erwartung={"wert": round(float(value) * 2) / 2}, wert=round(float(value) * 2) / 2)


class LotusSchwimmzeit(LotusEntitaet, NumberEntity):
    _attr_translation_key = "schwimmzeit"
    _attr_native_unit_of_measurement = "min"
    _attr_native_min_value = 1.0
    _attr_native_max_value = 60.0
    _attr_native_step = 1.0
    _attr_mode = NumberMode.BOX

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "schwimmzeit")

    @property
    def available(self) -> bool:
        return super().available and bool((self.daten.get("schwimmen") or {}).get("darf"))

    @property
    def _gemeldeter_wert(self) -> float | None:
        wert = (self.daten.get("schwimmen") or {}).get("minuten")
        return float(wert) if isinstance(wert, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        return self.erwartet("wert", self._gemeldeter_wert)

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        await senden(self, "schwimm_wahl", erwartung={"wert": float(int(round(float(value))))}, minuten=int(round(float(value))))


class LotusAbsenkung(LotusEntitaet, NumberEntity):
    _attr_translation_key = "absenkung"
    _attr_native_unit_of_measurement = "K"
    _attr_native_min_value = 0.0
    _attr_native_max_value = 30.0
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "absenkung_grad")

    @property
    def available(self) -> bool:
        return super().available and isinstance((self.daten.get("absenkung") or {}).get("grad"), (int, float))

    @property
    def _gemeldeter_wert(self) -> float | None:
        wert = (self.daten.get("absenkung") or {}).get("grad")
        return float(wert) if isinstance(wert, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        return self.erwartet("wert", self._gemeldeter_wert)

    async def async_set_native_value(self, value: float) -> None:
        if self.native_value is not None and abs(float(value) - self.native_value) < 1e-9:
            return
        await senden(self, "absenkung", erwartung={"wert": float(value)}, wahl=f"{float(value):.1f}")

