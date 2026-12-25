from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import LotusAbgelehnt, LotusAboNoetig, LotusAnmeldungAbgelaufen, LotusFehler, LotusFrost, LotusKeinRecht, LotusNichtGefunden, LotusPlanGrenze, LotusZuOft
from .const import BASIS_URL, DOMAIN, EINSTELLUNG_FAM, ERWARTUNG_S, HERSTELLER, VERSION
from .coordinator import LotusKoordinator


def nachlegen(eintrag: Any, hinzufuegen: Callable[[list[Entity]], None], finden: Callable[[LotusKoordinator], Iterable[Entity]]) -> None:
    koordinator = eintrag.runtime_data
    bekannt: set[str] = set()

    @callback
    def pruefen() -> None:
        neu: list[Entity] = []
        for e_ in finden(koordinator):
            if e_.unique_id and e_.unique_id not in bekannt:
                bekannt.add(e_.unique_id)
                neu.append(e_)
        if neu:
            hinzufuegen(neu)

    pruefen()
    eintrag.async_on_unload(koordinator.async_add_listener(pruefen))


def registriert(hass: HomeAssistant, plattformen: Iterable[str], unique_id: str) -> bool:
    register = er.async_get(hass)
    return any(register.async_get_entity_id(p_, DOMAIN, unique_id) for p_ in plattformen)


ENTFALLEN_ARTEN: tuple[tuple[str, str], ...] = (("switch", "schalter"), ("fan", "schalter"), ("light", "schalter"), ("binary_sensor", "stand"))


def entfallene_entfernen(hass: HomeAssistant, daten: dict[str, Any]) -> list[str]:
    register = er.async_get(hass)
    weg: list[str] = []
    for g_, d_ in daten.items():
        titel = d_.get("entfallen") if isinstance(d_, dict) else None
        for t_ in titel if isinstance(titel, list) else []:
            for plattform, vorsatz in ENTFALLEN_ARTEN:
                if alt := register.async_get_entity_id(plattform, DOMAIN, f"{g_}_{vorsatz}_{t_}"):
                    register.async_remove(alt)
                    weg.append(alt)
    return weg


def vom_nutzer_angefasst(eintrag: er.RegistryEntry) -> bool:
    return (eintrag.disabled_by is er.RegistryEntryDisabler.USER or eintrag.hidden_by is er.RegistryEntryHider.USER or bool(eintrag.name)
            or bool(eintrag.area_id) or bool(eintrag.labels) or any(isinstance(a_, str) for a_ in eintrag.aliases))


def stand_ersetzen(hass: HomeAssistant, plattform: str, unique_id: str) -> None:
    register = er.async_get(hass)
    if alt := register.async_get_entity_id(plattform, DOMAIN, unique_id):
        register.async_remove(alt)


class LotusEntitaet(CoordinatorEntity[LotusKoordinator]):

    _attr_has_entity_name = True
    _erwartung: dict[str, tuple[Any, float, int]] = {}
    _erwartung_zuletzt: dict[str, int] = {}
    _erwartung_nr = 0

    def __init__(self, koordinator: LotusKoordinator, geraet: str, schluessel: str) -> None:
        super().__init__(koordinator)
        self.geraet = geraet
        self._attr_unique_id = f"{geraet}_{schluessel}"
        anlage, _, spa = geraet.partition("/")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, geraet)},
            name=str(self.daten.get("name") or "Spa"),
            manufacturer=HERSTELLER,
            model=str(self.daten.get("modell") or "Spa"),
            via_device_id=koordinator.box_geraete.get(str((self.daten.get("box") or {}).get("id") or "")),
            configuration_url=f"{BASIS_URL}/a/{anlage}/{spa}/",
            sw_version=VERSION,
        )
        self._erwartung = {}
        self._erwartung_zuletzt = {}
        self._erwartung_nr = 0

    def erwartet(self, feld: str, gemeldet: Any) -> Any:
        if feld not in self._erwartung:
            return gemeldet
        wert, bis, _nr = self._erwartung[feld]
        if time.monotonic() > bis or _gleich(wert, gemeldet):
            self._erwartung = {k_: v_ for k_, v_ in self._erwartung.items() if k_ != feld}
            return gemeldet
        return wert

    def _erwartung_setzen(self, felder: dict[str, Any]) -> tuple[int, dict[str, tuple[Any, float, int]]]:
        self._erwartung_nr += 1
        nr, bis = self._erwartung_nr, time.monotonic() + ERWARTUNG_S
        vorher = {k_: self._erwartung[k_] for k_ in felder if k_ in self._erwartung}
        self._erwartung = {**self._erwartung, **{k_: (v_, bis, nr) for k_, v_ in felder.items()}}
        self._erwartung_zuletzt = {**self._erwartung_zuletzt, **dict.fromkeys(felder, nr)}
        self.async_write_ha_state()
        return nr, vorher

    def _erwartung_zuruecknehmen(self, nr: int, vorher: dict[str, tuple[Any, float, int]]) -> None:
        eigen = {k_ for k_, n_ in self._erwartung_zuletzt.items() if n_ == nr}
        self._erwartung = {**{k_: v_ for k_, v_ in self._erwartung.items() if k_ not in eigen}, **{k_: v_ for k_, v_ in vorher.items() if k_ in eigen}}
        self._erwartung_zuletzt = {**{k_: n_ for k_, n_ in self._erwartung_zuletzt.items() if k_ not in eigen}, **{k_: v_[2] for k_, v_ in vorher.items() if k_ in eigen}}
        self.async_write_ha_state()

    def zustand(self, titel: str) -> dict[str, Any]:
        return next((z_ for z_ in (self.daten.get("zustaende") or []) if isinstance(z_, dict) and z_.get("titel") == titel), {})

    def aufgabe(self, schluessel: str) -> dict[str, Any]:
        return next((a_ for a_ in ((self.daten.get("wartung") or {}).get("aufgaben") or []) if isinstance(a_, dict) and a_.get("schluessel") == schluessel), {})

    @property
    def daten(self) -> dict[str, Any]:
        return (self.coordinator.data or {}).get(self.geraet) or {}

    @property
    def available(self) -> bool:
        return super().available and bool(self.daten) and bool(self.daten.get("verbunden"))

    async def befehl(self, was: str, erwartung: dict[str, Any] | None = None, **werte: Any) -> None:
        nr, vorher = self._erwartung_setzen(erwartung) if erwartung else (0, {})
        try:
            await self._befehl(was, **werte)
        except Exception:
            if nr:
                self._erwartung_zuruecknehmen(nr, vorher)
            raise
        await self.coordinator.nach_befehl()

    async def _befehl(self, was: str, **werte: Any) -> None:
        await befehl_senden(self.hass, self.coordinator, self.geraet, was, **werte)


async def befehl_senden(hass: HomeAssistant, koordinator: LotusKoordinator, geraet: str, was: str, **werte: Any) -> None:
    try:
        antwort = await koordinator.api.befehl(geraet, was, **werte)
    except LotusAnmeldungAbgelaufen as err:
        koordinator.config_entry.async_start_reauth(hass)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="anmeldung_abgelaufen") from err
    except LotusAboNoetig as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="abo_noetig") from err
    except LotusKeinRecht as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="kein_recht") from err
    except LotusNichtGefunden as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="nicht_gefunden") from err
    except LotusPlanGrenze as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="plan_grenze") from err
    except LotusZuOft as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="zu_oft_warten",
                                 translation_placeholders={"sekunden": str(max(1, round(err.warten_s)))}) from err
    except LotusFrost as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="abgelehnt",
                                     translation_placeholders={"grund": err.text or "-"}) from err
    except LotusFehler as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="abgelehnt",
                                 translation_placeholders={"grund": err.text or "-"}) from err
    if antwort.get("ok") is False:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="abgelehnt",
                                 translation_placeholders={"grund": str(antwort.get("fehler") or "-")})


async def senden(entitaet: LotusEntitaet, was: str, erwartung: dict[str, Any] | None = None, **werte: Any) -> None:
    try:
        await entitaet.befehl(was, erwartung=erwartung, **werte)
    except ServiceValidationError:
        raise
    except HomeAssistantError as err:
        if err.translation_key != "abgelehnt" or not isinstance(err.__cause__, LotusAbgelehnt):
            raise
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="abgelehnt",
                                     translation_placeholders=err.translation_placeholders) from err


def einstellungen(daten: dict[str, Any], art: str) -> list[dict[str, Any]]:
    return [e_ for e_ in (daten.get("einstellungen") or [])
            if isinstance(e_, dict) and e_.get("art") == art and e_.get("id") and e_.get("fam") in EINSTELLUNG_FAM[art]]


class LotusEinstellung(LotusEntitaet):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, koordinator: LotusKoordinator, geraet: str, kennung: str) -> None:
        super().__init__(koordinator, geraet, f"einstellung_{kennung}")
        self.kennung = kennung
        b = self.beschreibung
        self._attr_translation_key = str(b.get("fam") or "")
        self._attr_translation_placeholders = {str(k_): str(v_) for k_, v_ in (b.get("platz") or {}).items()}
        self._attr_entity_registry_enabled_default = not b.get("aus")

    @property
    def beschreibung(self) -> dict[str, Any]:
        return next((e_ for e_ in (self.daten.get("einstellungen") or []) if isinstance(e_, dict) and e_.get("id") == self.kennung), {})

    @property
    def available(self) -> bool:
        return super().available and bool(self.beschreibung)

    @property
    def wert(self) -> Any:
        return self.erwartet("wert", self.beschreibung.get("wert"))

    async def setzen(self, wert: Any) -> None:
        await senden(self, "einstellung", erwartung={"wert": wert}, id=self.kennung, wert=wert)


def _gleich(erwartet: Any, gemeldet: Any) -> bool:
    if isinstance(erwartet, str) or isinstance(gemeldet, str):
        return str(erwartet).upper() == str(gemeldet).upper()
    if isinstance(erwartet, (int, float)) and isinstance(gemeldet, (int, float)) and not isinstance(erwartet, bool) and not isinstance(gemeldet, bool):
        return abs(float(erwartet) - float(gemeldet)) < 1e-9
    return erwartet == gemeldet


class LotusBoxEntitaet(LotusEntitaet):

    def __init__(self, koordinator: LotusKoordinator, geraet: str, schluessel: str) -> None:
        super().__init__(koordinator, geraet, f"box_{schluessel}")
        box = self.daten.get("box") or {}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"box_{box.get('id')}")})

    @property
    def box(self) -> dict[str, Any]:
        return self.daten.get("box") or {}

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and bool(self.box)
