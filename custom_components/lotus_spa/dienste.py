from __future__ import annotations

from datetime import date, time
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .api import LotusAbgelehnt
from .const import DOMAIN
from .coordinator import LotusKoordinator
from .entity import befehl_senden

GERAET = "device_id"
TAGE = ("alle", "werktags", "wochenende", "mo", "di", "mi", "do", "fr", "sa", "so")
MITTERNACHT = "24:00"

BADEZEIT_ANLEGEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("tage"): vol.In(TAGE), vol.Required("beginn"): cv.time, vol.Required("ende"): cv.time})
BADEZEIT_ENTFERNEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("tage"): vol.In(TAGE), vol.Required("nummer"): vol.All(vol.Coerce(int), vol.Range(min=1, max=6))})
FILTERZEIT_ANLEGEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("beginn"): cv.time, vol.Required("ende"): cv.time})
FILTERZEIT_ENTFERNEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("nummer"): vol.All(vol.Coerce(int), vol.Range(min=1, max=8))})
EINMAL_BADEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("tag"): cv.date, vol.Required("beginn"): cv.time, vol.Required("ende"): cv.time,
                           vol.Optional("temperatur"): vol.All(vol.Coerce(float), vol.Range(min=10, max=42))})
EINMAL_BADEN_ENTFERNEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Required("tag"): cv.date, vol.Required("beginn"): cv.time})
INTENSIV_STARTEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Optional("stunden", default=12): vol.All(vol.Coerce(int), vol.Range(min=2, max=24)),
                               vol.Optional("tage", default=3): vol.All(vol.Coerce(int), vol.Range(min=1, max=7)), vol.Optional("beginn"): cv.time,
                               vol.Optional("sofort", default=False): cv.boolean})
INTENSIV_BEENDEN = vol.Schema({vol.Required(GERAET): cv.string, vol.Optional("sofort", default=False): cv.boolean})
SCHWIMMPROGRAMM = vol.Schema({vol.Required(GERAET): cv.string,
                              vol.Required("abschnitte"): vol.All(cv.ensure_list, vol.Length(min=1, max=13), [vol.Schema({
                                  vol.Required("staerke"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
                                  vol.Required("anteil"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100))})])})


def uhr(wert: time, ende: bool = False) -> str:
    text = f"{wert.hour:02d}:{wert.minute:02d}"
    return MITTERNACHT if ende and text == "00:00" else text


def ziel(hass: HomeAssistant, aufruf: ServiceCall) -> tuple[LotusKoordinator, str]:
    geraet = dr.async_get(hass).async_get(str(aufruf.data[GERAET]))
    kennung = next((k_ for d_, k_ in (geraet.identifiers if geraet else ()) if d_ == DOMAIN and not k_.startswith(("box_", "konto_"))), None)
    if kennung is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="geraet_unbekannt")
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED and kennung in (eintrag.runtime_data.data or {}):
            return eintrag.runtime_data, kennung
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nicht_geladen")


def gruppe(koordinator: LotusKoordinator, kennung: str, tage: str) -> int:
    gruppen = ((koordinator.data or {}).get(kennung) or {}).get("badezeiten") or {}
    namen = [str(g_.get("name")) for g_ in (gruppen.get("gruppen") or []) if isinstance(g_, dict)]
    if tage not in namen:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="tage_unbekannt", translation_placeholders={"tage": ", ".join(namen) or "-"})
    return next(int(g_["nr"]) for g_ in gruppen["gruppen"] if isinstance(g_, dict) and g_.get("name") == tage)


def filterplan(koordinator: LotusKoordinator, kennung: str) -> list[dict[str, Any]]:
    fz = ((koordinator.data or {}).get(kennung) or {}).get("filterzeiten") or {}
    if not fz.get("anlegen"):
        if fz.get("grund"):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="abgelehnt", translation_placeholders={"grund": str(fz["grund"])})
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="filterzeit_nur_app")
    return [b_ for b_ in (fz.get("bloecke") or []) if isinstance(b_, dict)]


async def senden(hass: HomeAssistant, koordinator: LotusKoordinator, kennung: str, was: str, **werte: Any) -> None:
    try:
        await befehl_senden(hass, koordinator, kennung, was, **werte)
    except ServiceValidationError:
        raise
    except HomeAssistantError as err:
        if err.translation_key != "abgelehnt" or not isinstance(err.__cause__, LotusAbgelehnt):
            raise
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="abgelehnt", translation_placeholders=err.translation_placeholders) from err
    await koordinator.nach_befehl()


def dienste_anmelden(hass: HomeAssistant) -> None:

    async def badezeit_anlegen(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        await senden(hass, koordinator, kennung, "badezeit_neu", gruppe=gruppe(koordinator, kennung, aufruf.data["tage"]),
                     von=uhr(aufruf.data["beginn"]), bis=uhr(aufruf.data["ende"], True))

    async def badezeit_entfernen(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        await senden(hass, koordinator, kennung, "badezeit_weg", gruppe=gruppe(koordinator, kennung, aufruf.data["tage"]), nr=int(aufruf.data["nummer"]) - 1)

    async def filterzeit_anlegen(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        filterplan(koordinator, kennung)
        await senden(hass, koordinator, kennung, "filterzeit_neu", von=uhr(aufruf.data["beginn"]), bis=uhr(aufruf.data["ende"], True))

    async def filterzeit_entfernen(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        bloecke = filterplan(koordinator, kennung)
        nummer = int(aufruf.data["nummer"])
        if nummer > len(bloecke) or not bloecke[nummer - 1].get("id"):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="filterzeit_unbekannt", translation_placeholders={"anzahl": str(len(bloecke))})
        await senden(hass, koordinator, kennung, "filterzeit_weg", id=str(bloecke[nummer - 1]["id"]))

    async def einmal_baden(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        tag: date = aufruf.data["tag"]
        werte: dict[str, Any] = {"tag": tag.isoformat(), "von": uhr(aufruf.data["beginn"]), "bis": uhr(aufruf.data["ende"], True)}
        if "temperatur" in aufruf.data:
            werte["temp"] = round(float(aufruf.data["temperatur"]) * 2) / 2
        await senden(hass, koordinator, kennung, "einmal_baden", **werte)

    async def einmal_baden_entfernen(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        tag: date = aufruf.data["tag"]
        await senden(hass, koordinator, kennung, "einmal_baden", entfernen=f"{tag.isoformat()}T{uhr(aufruf.data['beginn'])}")

    async def intensiv_starten(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        if "beginn" not in aufruf.data and not aufruf.data["sofort"]:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="beginn_oder_sofort")
        werte: dict[str, Any] = {"stunden": int(aufruf.data["stunden"]), "tage": int(aufruf.data["tage"])}
        if "beginn" in aufruf.data:
            werte["beginn"] = uhr(aufruf.data["beginn"])
        else:
            werte["sofort"] = True
        await senden(hass, koordinator, kennung, "intensiv", **werte)

    async def intensiv_beenden(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        await senden(hass, koordinator, kennung, "intensiv", beenden=True, **({"sofort": True} if aufruf.data["sofort"] else {}))

    async def schwimmprogramm(aufruf: ServiceCall) -> None:
        koordinator, kennung = ziel(hass, aufruf)
        await senden(hass, koordinator, kennung, "schwimmprogramm", paare=[[int(a_["staerke"]), int(a_["anteil"])] for a_ in aufruf.data["abschnitte"]])

    for name, funktion, schema in (("badezeit_anlegen", badezeit_anlegen, BADEZEIT_ANLEGEN), ("badezeit_entfernen", badezeit_entfernen, BADEZEIT_ENTFERNEN),
                                   ("filterzeit_anlegen", filterzeit_anlegen, FILTERZEIT_ANLEGEN), ("filterzeit_entfernen", filterzeit_entfernen, FILTERZEIT_ENTFERNEN),
                                   ("einmal_baden", einmal_baden, EINMAL_BADEN), ("einmal_baden_entfernen", einmal_baden_entfernen, EINMAL_BADEN_ENTFERNEN),
                                   ("intensivfilterung_starten", intensiv_starten, INTENSIV_STARTEN), ("intensivfilterung_beenden", intensiv_beenden, INTENSIV_BEENDEN),
                                   ("schwimmprogramm", schwimmprogramm, SCHWIMMPROGRAMM)):
        hass.services.async_register(DOMAIN, name, funktion, schema=schema)
