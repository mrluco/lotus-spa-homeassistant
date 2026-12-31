from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusEinstellung, LotusEntitaet, einstellungen, nachlegen, stand_ersetzen
from .farblicht import farblicht, zonen_normal
from .schalter import AUS, art, darf, erste_stufe, ist_an, schalter_liste, symbol

PARALLEL_UPDATES = 1
QUELLE = {"urlaubsmodus": "urlaub", "abendlicht": "abendlicht", "boost_sonne": "boost_sonne"}


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)


def finden(koordinator: LotusKoordinator) -> list[SwitchEntity]:
    neu: list[SwitchEntity] = []
    for g_, daten in (koordinator.data or {}).items():
        for s_ in schalter_liste(daten):
            if art(s_) == "schalter" and darf(s_):
                stand_ersetzen(koordinator.hass, "binary_sensor", f"{g_}_stand_{s_['titel']}")
                neu.append(LotusSchalter(koordinator, g_, s_["titel"]))
        neu += [LotusBadeerkennung(koordinator, g_, str(b_)) for b_ in ((daten.get("badeerkennung") or {}).get("geraete") or [])]
        if daten.get("wartungspause"):
            neu.append(LotusWartungspause(koordinator, g_))
        neu += [LotusEinstellung(koordinator, g_, was) for was in ("urlaubsmodus", "abendlicht", "boost_sonne") if isinstance(daten.get(QUELLE[was]), dict)]
        if (daten.get("schwimmen") or {}).get("darf"):
            neu.append(LotusSchwimmen(koordinator, g_))
        if farblicht(daten).get("darf") and zonen_normal(farblicht(daten)):
            neu.append(LotusFarblichtAlle(koordinator, g_))
        neu += [LotusEinstellungSchalter(koordinator, g_, str(e_["id"])) for e_ in einstellungen(daten, "schalter")]
    return neu


class LotusEinstellungSchalter(LotusEinstellung, SwitchEntity):

    @property
    def is_on(self) -> bool:
        return bool(self.wert)

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        gilt = self.beschreibung.get("gilt")
        return {"gilt": str(gilt)} if gilt else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.setzen(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.setzen(False)


class LotusSchaltbar(LotusEntitaet):

    def __init__(self, koordinator: LotusKoordinator, geraet: str, titel: str) -> None:
        super().__init__(koordinator, geraet, f"schalter_{titel}")
        self.titel = titel
        self._attr_name = titel
        self._attr_translation_key = symbol(self._gemeldet)

    @property
    def _gemeldet(self) -> dict[str, Any]:
        return next((s_ for s_ in schalter_liste(self.daten) if s_.get("titel") == self.titel), {})

    @property
    def schalter(self) -> dict[str, Any]:
        gemeldet = self._gemeldet
        if not gemeldet:
            return gemeldet
        return {**gemeldet, "aktiv": self.erwartet("aktiv", str(gemeldet.get("aktiv") or AUS))}

    @property
    def available(self) -> bool:
        return super().available and bool(self._gemeldet)

    @property
    def is_on(self) -> bool:
        return ist_an(self.schalter)

    async def schalten(self, modus: str) -> None:
        await self.befehl("schalten", titel=self.titel, modus=modus, erwartung={"aktiv": modus})

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.schalten(erste_stufe(self.schalter))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.schalten(AUS)


class LotusSchalter(LotusSchaltbar, SwitchEntity):
    pass


class LotusBadeerkennung(LotusEntitaet, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "badeerkennung"

    def __init__(self, koordinator: LotusKoordinator, geraet: str, teil: str) -> None:
        super().__init__(koordinator, geraet, f"badeerkennung_{teil}")
        self.teil = teil
        self._attr_translation_placeholders = {"geraet": teil}

    @property
    def _auswahl(self) -> dict[str, Any]:
        return self.daten.get("badeerkennung") or {}

    @property
    def available(self) -> bool:
        return super().available and self.teil in (self._auswahl.get("geraete") or [])

    @property
    def is_on(self) -> bool:
        return bool(self.erwartet("an", self.teil in (self._auswahl.get("gewaehlt") or [])))

    async def async_turn_on(self, **kwargs: Any) -> None:
        gewaehlt = [str(x_) for x_ in (self._auswahl.get("gewaehlt") or []) if str(x_) != self.teil]
        await self.befehl("badeerkennung", geraete=[*gewaehlt, self.teil], erwartung={"an": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl("badeerkennung", geraete=[str(x_) for x_ in (self._auswahl.get("gewaehlt") or []) if str(x_) != self.teil], erwartung={"an": False})


class LotusWartungspause(LotusEntitaet, SwitchEntity):
    _attr_translation_key = "wartungspause"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "wartungspause")

    @property
    def available(self) -> bool:
        return super().available and bool(self.daten.get("wartungspause"))

    @property
    def is_on(self) -> bool:
        return bool(self.erwartet("an", bool((self.daten.get("wartungspause") or {}).get("laeuft"))))

    async def async_turn_on(self, **kwargs: Any) -> None:
        minuten = self.coordinator.pause_minuten.get(self.geraet)
        if minuten in ((self.daten.get("wartungspause") or {}).get("wahl") or []):
            await self.befehl("wartungspause", an=True, minuten=int(minuten), erwartung={"an": True})
            return
        await self.befehl("wartungspause", an=True, erwartung={"an": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl("wartungspause", an=False, erwartung={"an": False})


class LotusSchwimmen(LotusEntitaet, SwitchEntity):
    _attr_translation_key = "schwimmen"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "schwimmen")

    @property
    def _stand(self) -> dict[str, Any]:
        return self.daten.get("schwimmen") or {}

    @property
    def available(self) -> bool:
        return super().available and bool(self._stand.get("darf"))

    @property
    def is_on(self) -> bool:
        return bool(self.erwartet("an", bool(self._stand.get("an"))))

    @property
    def extra_state_attributes(self) -> dict[str, int]:
        attribute: dict[str, int] = {}
        if self._stand.get("an") and isinstance(self._stand.get("rest_s"), int):
            attribute["restsekunden"] = int(self._stand["rest_s"])
        if isinstance(self._stand.get("hoechststufe"), int):
            attribute["hoechststufe"] = int(self._stand["hoechststufe"])
        return attribute

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.befehl("schwimmen", an=True, erwartung={"an": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl("schwimmen", an=False, erwartung={"an": False})


class LotusEinstellung(LotusEntitaet, SwitchEntity):

    def __init__(self, koordinator: LotusKoordinator, geraet: str, was: str) -> None:
        super().__init__(koordinator, geraet, was)
        self.quelle = QUELLE[was]
        self._attr_translation_key = was

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get(self.quelle), dict)

    @property
    def is_on(self) -> bool:
        return bool(self.erwartet("an", bool((self.daten.get(self.quelle) or {}).get("an"))))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.befehl(self.quelle, wahl="an", erwartung={"an": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl(self.quelle, wahl="aus", erwartung={"an": False})


class LotusFarblichtAlle(LotusEntitaet, SwitchEntity):
    _attr_translation_key = "farblicht_alle"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "farblicht_alle")

    @property
    def available(self) -> bool:
        return super().available and bool(farblicht(self.daten).get("funktionen_da"))

    @property
    def is_on(self) -> bool | None:
        an = farblicht(self.daten).get("an")
        an = self.erwartet("an", bool(an) if an is not None else None)
        return bool(an) if an is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.befehl("farblicht", art="alle", zone="", wert=1, erwartung={"an": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl("farblicht", art="alle", zone="", wert=0, erwartung={"an": False})
