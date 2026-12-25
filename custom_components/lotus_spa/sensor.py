from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ABO_ARTEN, ALT_FILTERUNG, C8Z_WAHL, C8Z_ZUSTAENDE, DOMAIN, EMPFANG, HINWEIS_ARTEN, KEINE_MELDUNG, LESEN_TEXT, SOLAR_MODI, WETTER_QUELLE, WP_MODI
from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusBoxEntitaet, LotusEntitaet, nachlegen, registriert
from .farblicht import farblicht, zonen_sonder
from .schalter import c8z, c8z_aktiv, c8z_optionen, c8z_wahl

PARALLEL_UPDATES = 0
TEXT_MAX = 255


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)
    if eintrag.runtime_data.konto is not None:
        abo_bis_folgen(hass, eintrag, eintrag.runtime_data, hinzufuegen)


def finden(koordinator: LotusKoordinator) -> list[SensorEntity]:
    hass = koordinator.hass
    register = er.async_get(hass)
    neu: list[SensorEntity] = []
    for g_, daten in (koordinator.data or {}).items():
        if alt := register.async_get_entity_id("sensor", DOMAIN, f"{g_}_{ALT_FILTERUNG}"):
            register.async_remove(alt)
        neu.append(LotusTemperatur(koordinator, g_, "wassertemperatur", "ist"))
        neu.append(LotusTemperatur(koordinator, g_, "solltemperatur", "soll"))
        neu.append(LotusMeldungText(koordinator, g_))
        neu += [LotusText(koordinator, g_, z_["titel"]) for z_ in (daten.get("zustaende") or [])
                if isinstance(z_, dict) and z_.get("titel") in LESEN_TEXT]
        if daten.get("heizmodus") and not daten["heizmodus"].get("darf") and not registriert(hass, ("select",), f"{g_}_heizmodus"):
            neu.append(LotusHeizmodusStand(koordinator, g_))
        if daten.get("waermepumpe") and not daten["waermepumpe"].get("darf") and not registriert(hass, ("select",), f"{g_}_waermepumpe_modus"):
            neu.append(LotusWaermepumpeStand(koordinator, g_))
        if c8z(daten).get("zustand"):
            neu.append(LotusC8zZustand(koordinator, g_))
        neu += [LotusC8zStand(koordinator, g_, was) for was in C8Z_WAHL
                if c8z_optionen(daten, was, C8Z_WAHL[was]) and not c8z_wahl(daten, was).get("darf") and not registriert(hass, ("select",), f"{g_}_c8z_{was}")]
        if isinstance(c8z(daten).get("werte"), dict):
            neu += [LotusC8zWert(koordinator, g_, *art_) for art_ in C8Z_WERTE]
        neu.append(LotusSollGrund(koordinator, g_))
        neu.append(LotusFilterblock(koordinator, g_))
        if daten.get("solar") and not daten["solar"].get("darf") and not registriert(hass, ("select",), f"{g_}_solar_betriebsart"):
            neu.append(LotusSolarStand(koordinator, g_))
        neu += [LotusWartungTermin(koordinator, g_, str(a_["schluessel"]), str(a_.get("titel") or ""))
                for a_ in ((daten.get("wartung") or {}).get("aufgaben") or []) if isinstance(a_, dict) and a_.get("schluessel")]
        if daten.get("pflegelauf"):
            neu.append(LotusEnde(koordinator, g_, "pflegelauf"))
        neu.append(LotusAussen(koordinator, g_))
        if isinstance(daten.get("warm_um"), dict):
            neu.append(LotusWarmUm(koordinator, g_))
        if "energie" in daten and daten.get("energie") is not None:
            neu += [LotusEnergie(koordinator, g_), LotusLeistung(koordinator, g_), LotusKostenHeute(koordinator, g_)]
            neu += [LotusEnergieWert(koordinator, g_, *art_) for art_ in ENERGIE_WERTE]
        neu += box_sensoren(koordinator, g_)
        if daten.get("wartungspause"):
            neu.append(LotusEnde(koordinator, g_, "wartungspause"))
        if daten.get("badezeiten") or daten.get("naechste_badezeit"):
            neu += [LotusBadezeitPunkt(koordinator, g_, feld) for feld in ("beginn", "ende")]
        if isinstance(daten.get("hinweise"), list):
            neu.append(LotusHinweise(koordinator, g_))
        if isinstance(daten.get("einmal_baden"), dict):
            neu.append(LotusEinmalBaden(koordinator, g_))
        neu += [LotusSonderzone(koordinator, g_, str(z_["zone"])) for z_ in zonen_sonder(farblicht(daten))]
    if koordinator.konto is not None:
        neu.append(LotusKontoAbo(koordinator))
    return neu


def box_sensoren(koordinator: LotusKoordinator, g_: str) -> list[SensorEntity]:
    box = (koordinator.data.get(g_) or {}).get("box") or {}
    if not box.get("id"):
        return []
    neu: list[SensorEntity] = [LotusEmpfang(koordinator, g_)]
    if box.get("rssi") is not None:
        neu.append(LotusSignal(koordinator, g_))
    if box.get("ssid"):
        neu.append(LotusNetz(koordinator, g_))
    if box.get("seit"):
        neu.append(LotusBoxStart(koordinator, g_))
    return neu


def abo_bis_folgen(hass: HomeAssistant, eintrag: LotusConfigEntry, koordinator: LotusKoordinator, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    register = er.async_get(hass)
    kennung = f"konto_{eintrag.entry_id}_abo_bis"
    stand = {"da": False}

    @callback
    def pruefen() -> None:
        hat_ende = bool((koordinator.konto or {}).get("bis"))
        if hat_ende and not stand["da"]:
            stand["da"] = True
            hinzufuegen([LotusKontoBis(koordinator)])
        elif not hat_ende:
            stand["da"] = False
            if alt := register.async_get_entity_id("sensor", DOMAIN, kennung):
                register.async_remove(alt)

    pruefen()
    eintrag.async_on_unload(koordinator.async_add_listener(pruefen))


class LotusHinweise(LotusEntitaet, SensorEntity):
    _attr_translation_key = "hinweise"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "hinweise")

    @property
    def _liste(self) -> list[dict[str, str]]:
        return [{"art": str(h_.get("art") or ""), "text": str(h_.get("text") or "")} for h_ in (self.daten.get("hinweise") or [])
                if isinstance(h_, dict) and h_.get("art") in HINWEIS_ARTEN and h_.get("text")]

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and isinstance(self.daten.get("hinweise"), list)

    @property
    def native_value(self) -> int:
        return len(self._liste)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"hinweise": self._liste}


class LotusEinmalBaden(LotusEntitaet, SensorEntity):
    _attr_translation_key = "einmal_baden"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "einmal_baden")

    @property
    def _liste(self) -> list[dict[str, Any]]:
        return [{k_: b_.get(k_) for k_ in ("tag", "von", "bis", "temp")} for b_ in ((self.daten.get("einmal_baden") or {}).get("liste") or []) if isinstance(b_, dict)]

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get("einmal_baden"), dict)

    @property
    def native_value(self) -> int:
        return len(self._liste)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"eintraege": self._liste}


class LotusSonderzone(LotusEntitaet, SensorEntity):
    _attr_translation_key = "farblicht_sonderzone"

    def __init__(self, koordinator: LotusKoordinator, geraet: str, zone: str) -> None:
        super().__init__(koordinator, geraet, f"farblicht_sonderzone_{zone}")
        self.zone = zone
        self._attr_translation_placeholders = {"zone": str(self._zone.get("name") or f"Zone {zone}")}

    @property
    def _zone(self) -> dict[str, Any]:
        return next((z_ for z_ in zonen_sonder(farblicht(self.daten)) if str(z_.get("zone")) == self.zone), {})

    @property
    def available(self) -> bool:
        return super().available and bool(self._zone)

    @property
    def native_value(self) -> str | None:
        return str(self._zone.get("funktion") or "") or None


class LotusTemperatur(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, koordinator: LotusKoordinator, geraet: str, schluessel: str, feld: str) -> None:
        super().__init__(koordinator, geraet, schluessel)
        self.feld = feld
        self._attr_translation_key = schluessel

    @property
    def native_value(self) -> float | None:
        try:
            wert = self.daten.get(self.feld)
            return None if wert is None else float(wert)
        except (TypeError, ValueError):
            return None


class LotusMeldungText(LotusEntitaet, SensorEntity):
    _attr_translation_key = "meldungstext"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "meldungstext")

    @property
    def native_value(self) -> str:
        return (" · ".join(str(m_) for m_ in (self.daten.get("meldungen") or [])) or KEINE_MELDUNG)[:TEXT_MAX]


class LotusText(LotusEntitaet, SensorEntity):

    def __init__(self, koordinator: LotusKoordinator, geraet: str, titel: str) -> None:
        schluessel = LESEN_TEXT[titel]
        super().__init__(koordinator, geraet, f"text_{schluessel}")
        self.titel = titel
        self._attr_translation_key = schluessel

    @property
    def available(self) -> bool:
        return super().available and bool(self.zustand(self.titel))

    @property
    def native_value(self) -> str:
        return str(self.zustand(self.titel).get("text") or "-")[:TEXT_MAX]


class LotusHeizmodusStand(LotusEntitaet, SensorEntity):
    _attr_translation_key = "heizmodus"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "heizmodus_stand")

    @property
    def native_value(self) -> str | None:
        hm = self.daten.get("heizmodus") or {}
        aktiv = str(hm.get("aktiv") or "")
        return next((str(m_.get("text") or m_.get("wert")) for m_ in (hm.get("modi") or []) if str(m_.get("wert")) == aktiv), aktiv or None)


class LotusSollGrund(LotusEntitaet, SensorEntity):
    _attr_translation_key = "soll_grund"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "soll_grund")

    @property
    def native_value(self) -> str:
        return str(self.daten.get("soll_grund") or "-")[:TEXT_MAX]


class LotusFilterblock(LotusEntitaet, SensorEntity):
    _attr_translation_key = "filterblock"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "filterblock")

    @property
    def native_value(self) -> str:
        return str(self.daten.get("filter_aktiv") or "-")

    @property
    def extra_state_attributes(self) -> dict[str, list[str] | str]:
        attribute: dict[str, list[str] | str] = {"bloecke": [str(b_) for b_ in (self.daten.get("filter_bloecke") or [])]}
        grund = (self.daten.get("filterzeiten") or {}).get("grund")
        if grund:
            attribute["hinweis"] = str(grund)
        return attribute


class LotusWaermepumpeStand(LotusEntitaet, SensorEntity):
    _attr_translation_key = "waermepumpe_modus"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(WP_MODI)

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "waermepumpe_modus_stand")

    @property
    def native_value(self) -> str | None:
        aktiv = str((self.daten.get("waermepumpe") or {}).get("aktiv") or "").lower()
        return aktiv if aktiv in WP_MODI else None


class LotusC8zZustand(LotusEntitaet, SensorEntity):
    _attr_translation_key = "c8z_zustand"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(C8Z_ZUSTAENDE)

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "c8z_zustand")

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> str | None:
        zustand = str(c8z(self.daten).get("zustand") or "")
        return zustand if zustand in C8Z_ZUSTAENDE else None


class LotusC8zStand(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, koordinator: LotusKoordinator, geraet: str, was: str) -> None:
        super().__init__(koordinator, geraet, f"c8z_{was}_stand")
        self.was = was
        self._attr_translation_key = f"c8z_{was}"
        self._attr_options = list(C8Z_WAHL[was])

    @property
    def available(self) -> bool:
        return super().available and bool(c8z_optionen(self.daten, self.was, C8Z_WAHL[self.was]))

    @property
    def native_value(self) -> str | None:
        return c8z_aktiv(self.daten, self.was, C8Z_WAHL[self.was])


C8Z_WERTE: tuple[tuple[str, SensorDeviceClass | None, str | None, SensorStateClass | None], ...] = (
    ("einlass", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS, SensorStateClass.MEASUREMENT),
    ("auslass", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS, SensorStateClass.MEASUREMENT),
    ("spreizung", None, UnitOfTemperature.KELVIN, SensorStateClass.MEASUREMENT),
    ("luft", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS, SensorStateClass.MEASUREMENT),
    ("luefter", None, None, SensorStateClass.MEASUREMENT),
    ("verdichter_hz", SensorDeviceClass.FREQUENCY, UnitOfFrequency.HERTZ, SensorStateClass.MEASUREMENT),
    ("abtauungen_heute", None, None, SensorStateClass.TOTAL_INCREASING),
    ("letzte_meldung", None, None, None),
)


class LotusC8zWert(LotusEntitaet, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, koordinator: LotusKoordinator, geraet: str, was: str, klasse: SensorDeviceClass | None, einheit: str | None,
                 zustandsart: SensorStateClass | None) -> None:
        super().__init__(koordinator, geraet, f"c8z_{was}")
        self.was = was
        self._attr_translation_key = f"c8z_{was}"
        self._attr_device_class = klasse
        self._attr_native_unit_of_measurement = einheit
        self._attr_state_class = zustandsart

    @property
    def _werte(self) -> dict:
        werte = c8z(self.daten).get("werte")
        return werte if isinstance(werte, dict) else {}

    @property
    def available(self) -> bool:
        return super().available and bool(self._werte)

    @property
    def native_value(self) -> float | int | str | None:
        wert = self._werte.get(self.was)
        if self.was == "letzte_meldung":
            return str(wert)[:TEXT_MAX] if wert else KEINE_MELDUNG
        if isinstance(wert, bool) or not isinstance(wert, (int, float)):
            return None
        return int(wert) if self.was in ("abtauungen_heute", "verdichter_hz") else float(wert)


class LotusSolarStand(LotusEntitaet, SensorEntity):
    _attr_translation_key = "solar_betriebsart"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(SOLAR_MODI)

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "solar_betriebsart_stand")

    @property
    def native_value(self) -> str | None:
        modus = str((self.daten.get("solar") or {}).get("modus") or "")
        return modus if modus in SOLAR_MODI else None


class LotusBadezeitPunkt(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, koordinator: LotusKoordinator, geraet: str, feld: str) -> None:
        super().__init__(koordinator, geraet, f"badezeit_{feld}")
        self.feld = feld
        self._attr_translation_key = f"badezeit_{feld}"

    @property
    def native_value(self) -> datetime | None:
        wert = (self.daten.get("naechste_badezeit") or {}).get(self.feld)
        return dt_util.parse_datetime(str(wert)) if wert else None

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        grund = (self.daten.get("naechste_badezeit") or {}).get("grund")
        return {"hinweis": str(grund)} if grund else None


class LotusWartungTermin(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE
    _attr_translation_key = "wartung"

    def __init__(self, koordinator: LotusKoordinator, geraet: str, schluessel: str, titel: str) -> None:
        super().__init__(koordinator, geraet, f"wartung_{schluessel.replace(':', '_')}")
        self.schluessel = schluessel
        self._attr_translation_placeholders = {"titel": titel}

    @property
    def available(self) -> bool:
        return super().available and bool(self.aufgabe(self.schluessel))

    @property
    def native_value(self) -> date | None:
        wert = self.aufgabe(self.schluessel).get("faellig_am")
        try:
            return date.fromisoformat(str(wert)) if wert else None
        except ValueError:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, int | str | bool | None]:
        a_ = self.aufgabe(self.schluessel)
        return {"tage_uebrig": a_.get("tage_uebrig"), "text": str(a_.get("text") or ""), "vorwarnung": bool(a_.get("vorwarnung")),
                "ruht": bool(a_.get("ruht")), "grund": str(a_.get("grund") or ""), "hinweis": str(a_.get("hinweis") or "")}


class LotusEnde(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, koordinator: LotusKoordinator, geraet: str, was: str) -> None:
        super().__init__(koordinator, geraet, f"{was}_ende")
        self.was = was
        self._attr_translation_key = f"{was}_ende"

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get(self.was), dict)

    @property
    def native_value(self) -> datetime | None:
        wert = (self.daten.get(self.was) or {}).get("bis")
        return dt_util.parse_datetime(str(wert)) if wert else None


class LotusAussen(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_translation_key = "aussen"
    _attr_attribution = WETTER_QUELLE

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "aussen")

    @property
    def native_value(self) -> float | None:
        wert = self.daten.get("aussen")
        return float(wert) if isinstance(wert, (int, float)) else None


class LotusWarmUm(LotusEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "warm_um"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "warm_um")

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.daten.get("warm_um"), dict)

    @property
    def native_value(self) -> datetime | None:
        wert = (self.daten.get("warm_um") or {}).get("zeit")
        return dt_util.parse_datetime(str(wert)) if wert else None

    @property
    def extra_state_attributes(self) -> dict[str, str | bool]:
        stand = self.daten.get("warm_um") or {}
        return {"text": str(stand.get("text") or ""), "lang": bool(stand.get("lang"))}


class LotusEnergieBasis(LotusEntitaet, SensorEntity):

    @property
    def energie(self) -> dict:
        return self.daten.get("energie") or {}

    @property
    def available(self) -> bool:
        return super().available and bool(self.energie)


class LotusEnergie(LotusEnergieBasis):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2
    _attr_translation_key = "energie"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "energie")

    @property
    def native_value(self) -> float | None:
        wert = self.energie.get("kwh")
        return float(wert) if isinstance(wert, (int, float)) else None


class LotusLeistung(LotusEnergieBasis):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_translation_key = "leistung"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "leistung")

    @property
    def native_value(self) -> float | None:
        wert = self.energie.get("w")
        return float(wert) if isinstance(wert, (int, float)) else None


class LotusKostenHeute(LotusEnergieBasis):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_suggested_display_precision = 2
    _attr_translation_key = "kosten_heute"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "kosten_heute")

    @property
    def native_value(self) -> float | None:
        wert = self.energie.get("kosten_heute")
        return float(wert) if isinstance(wert, (int, float)) else None


ENERGIE_WERTE: tuple[tuple[str, SensorDeviceClass | None, SensorStateClass, str, int], ...] = (
    ("kwh_heute", SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING, UnitOfEnergy.KILO_WATT_HOUR, 2),
    ("sonne_heute", SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING, UnitOfEnergy.KILO_WATT_HOUR, 2),
    ("netz_heute", SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING, UnitOfEnergy.KILO_WATT_HOUR, 2),
    ("sonnenanteil_heute", None, SensorStateClass.MEASUREMENT, PERCENTAGE, 0),
    ("kosten_jahr", SensorDeviceClass.MONETARY, SensorStateClass.TOTAL, "EUR", 2),
    ("sonne_jahr", SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING, UnitOfEnergy.KILO_WATT_HOUR, 2),
)


class LotusEnergieWert(LotusEnergieBasis):
    _unrecorded_attributes = frozenset({"tage"})

    def __init__(self, koordinator: LotusKoordinator, geraet: str, schluessel: str, klasse: SensorDeviceClass | None, art: SensorStateClass,
                 einheit: str, stellen: int) -> None:
        super().__init__(koordinator, geraet, schluessel)
        self.schluessel = schluessel
        self._attr_translation_key = schluessel
        self._attr_device_class = klasse
        self._attr_state_class = art
        self._attr_native_unit_of_measurement = einheit
        self._attr_suggested_display_precision = stellen

    @property
    def available(self) -> bool:
        return super().available and isinstance(self.energie.get(self.schluessel), (int, float))

    @property
    def extra_state_attributes(self) -> dict[str, list[dict]] | None:
        tage = self.energie.get("tage")
        return {"tage": [t_ for t_ in tage if isinstance(t_, dict)]} if self.schluessel == "kwh_heute" and isinstance(tage, list) else None

    @property
    def native_value(self) -> float | None:
        wert = self.energie.get(self.schluessel)
        return float(wert) if isinstance(wert, (int, float)) else None


class LotusEmpfang(LotusBoxEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = list(EMPFANG.values())
    _attr_translation_key = "empfang"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "empfang")

    @property
    def native_value(self) -> str | None:
        return EMPFANG.get(str(self.box.get("empfang") or ""))


class LotusSignal(LotusBoxEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "signal"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "signal")

    @property
    def native_value(self) -> int | None:
        wert = self.box.get("rssi")
        return int(wert) if isinstance(wert, (int, float)) else None


class LotusNetz(LotusBoxEntitaet, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "netz"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "netz")

    @property
    def native_value(self) -> str | None:
        return str(self.box.get("ssid") or "") or None


class LotusBoxStart(LotusBoxEntitaet, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "box_start"

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "start")

    @property
    def native_value(self) -> datetime | None:
        wert = self.box.get("seit")
        return dt_util.parse_datetime(str(wert)) if wert else None


class LotusKontoEntitaet(CoordinatorEntity[LotusKoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, koordinator: LotusKoordinator, schluessel: str) -> None:
        super().__init__(koordinator)
        eintrag = koordinator.config_entry.entry_id
        self._attr_unique_id = f"konto_{eintrag}_{schluessel}"
        self._attr_translation_key = schluessel
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"konto_{eintrag}")})

    @property
    def konto(self) -> dict:
        return self.coordinator.konto or {}

    @property
    def available(self) -> bool:
        return bool(self.konto) and (super().available or self.coordinator.konto_ohne_abo)


class LotusKontoAbo(LotusKontoEntitaet):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(ABO_ARTEN)

    def __init__(self, koordinator: LotusKoordinator) -> None:
        super().__init__(koordinator, "abo")

    @property
    def native_value(self) -> str | None:
        art = str(self.konto.get("art") or "")
        return art if art in ABO_ARTEN else None


class LotusKontoBis(LotusKontoEntitaet):
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, koordinator: LotusKoordinator) -> None:
        super().__init__(koordinator, "abo_bis")

    @property
    def native_value(self) -> date | None:
        wert = self.konto.get("bis")
        try:
            return date.fromisoformat(str(wert)) if wert else None
        except ValueError:
            return None
