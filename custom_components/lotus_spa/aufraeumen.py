from __future__ import annotations

import time

from homeassistant.const import ATTR_RESTORED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN, HINWEIS_AUFRAEUMEN
from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import vom_nutzer_angefasst

ALTER_S = 3600.0


def _kennung(geraet: dr.DeviceEntry | None) -> str | None:
    return next((k_ for d_, k_ in (geraet.identifiers if geraet else ()) if d_ == DOMAIN), None)


def _boxen(koordinator: LotusKoordinator) -> set[str]:
    return {f"box_{(d_.get('box') or {}).get('id')}" for d_ in (koordinator.data or {}).values() if isinstance(d_, dict) and (d_.get("box") or {}).get("id")}


def _alle_verbunden(koordinator: LotusKoordinator) -> bool:
    daten = koordinator.data or {}
    return bool(daten) and all(isinstance(d_, dict) and d_.get("verbunden") for d_ in daten.values())


def _geraet_weg(koordinator: LotusKoordinator, kennung: str) -> bool | None:
    daten = koordinator.data or {}
    if kennung.startswith("konto_"):
        return None
    if kennung.startswith("box_"):
        if kennung in _boxen(koordinator):
            return False
        return True if _alle_verbunden(koordinator) and koordinator.geraete_liste is not None and set(koordinator.geraete_liste) <= set(daten) else None
    if kennung in daten:
        return False
    if koordinator.geraete_liste is None or kennung in koordinator.geraete_liste:
        return None
    return True if set(koordinator.geraete_liste) <= set(daten) else None


def kandidaten(hass: HomeAssistant, eintrag: LotusConfigEntry, koordinator: LotusKoordinator) -> tuple[list[er.RegistryEntry], list[dr.DeviceEntry]]:
    if not koordinator.last_update_success or koordinator.abo_noetig:
        return [], []
    daten = koordinator.data or {}
    register, geraete = er.async_get(hass), dr.async_get(hass)
    tot: list[er.RegistryEntry] = []
    for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id):
        if e_.disabled_by is not None or vom_nutzer_angefasst(e_):
            continue
        zustand = hass.states.get(e_.entity_id)
        if zustand is not None and not zustand.attributes.get(ATTR_RESTORED):
            continue
        kennung = _kennung(geraete.async_get(e_.device_id) if e_.device_id else None)
        if kennung is None:
            continue
        weg = _geraet_weg(koordinator, kennung)
        if weg is None:
            continue
        if not weg and not kennung.startswith("box_") and not (daten.get(kennung) or {}).get("verbunden"):
            continue
        tot.append(e_)
    verwaist: list[dr.DeviceEntry] = []
    for g_ in dr.async_entries_for_config_entry(geraete, eintrag.entry_id):
        kennung = _kennung(g_)
        if kennung is None or g_.name_by_user or _geraet_weg(koordinator, kennung) is not True:
            continue
        if any(vom_nutzer_angefasst(e_) or e_.disabled_by is er.RegistryEntryDisabler.USER for e_ in er.async_entries_for_device(register, g_.id, include_disabled_entities=True)):
            continue
        verwaist.append(g_)
    return tot, verwaist


def reife(hass: HomeAssistant, eintrag: LotusConfigEntry, koordinator: LotusKoordinator) -> tuple[list[er.RegistryEntry], list[dr.DeviceEntry]]:
    tot, verwaist = kandidaten(hass, eintrag, koordinator)
    jetzt = time.monotonic()
    aktuell = {f"e_{e_.id}" for e_ in tot} | {f"g_{g_.id}" for g_ in verwaist}
    koordinator.tot_seit = {k_: koordinator.tot_seit.get(k_, jetzt) for k_ in aktuell}
    alt = {k_ for k_, seit in koordinator.tot_seit.items() if jetzt - seit >= ALTER_S}
    return [e_ for e_ in tot if f"e_{e_.id}" in alt], [g_ for g_ in verwaist if f"g_{g_.id}" in alt]


def hinweis_pflegen(hass: HomeAssistant, eintrag: LotusConfigEntry, koordinator: LotusKoordinator) -> None:
    tot, verwaist = reife(hass, eintrag, koordinator)
    kennung = f"{HINWEIS_AUFRAEUMEN}_{eintrag.entry_id}"
    if not tot and not verwaist:
        ir.async_delete_issue(hass, DOMAIN, kennung)
        return
    ir.async_create_issue(hass, DOMAIN, kennung, is_fixable=True, is_persistent=False, severity=ir.IssueSeverity.WARNING, translation_key=HINWEIS_AUFRAEUMEN,
                          translation_placeholders={"anzahl": str(len(tot)), "geraete": str(len(verwaist))}, data={"entry_id": eintrag.entry_id})


def entfernen(hass: HomeAssistant, eintrag: LotusConfigEntry, koordinator: LotusKoordinator) -> tuple[int, int]:
    tot, verwaist = reife(hass, eintrag, koordinator)
    register, geraete = er.async_get(hass), dr.async_get(hass)
    weg = {g_.id for g_ in verwaist}
    for e_ in tot:
        if e_.device_id not in weg and register.async_get(e_.entity_id) is not None:
            register.async_remove(e_.entity_id)
    for g_ in verwaist:
        geraete.async_remove_device(g_.id)
    ir.async_delete_issue(hass, DOMAIN, f"{HINWEIS_AUFRAEUMEN}_{eintrag.entry_id}")
    return len(tot), len(verwaist)
