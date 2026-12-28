from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir

from .api import LotusApi
from .aufraeumen import hinweis_pflegen
from .const import DOMAIN, HERSTELLER, HINWEIS_ABLAUF, HINWEIS_ABO, HINWEIS_AUFRAEUMEN, HINWEIS_FUNKTIONEN, HINWEIS_ZAHLUNG, KONTO_URL, VERSION
from .coordinator import LotusConfigEntry, LotusKoordinator
from .dienste import dienste_anmelden
from .entity import entfallene_entfernen
from .oauth import lotus_oauth_anmelden

PLATTFORMEN: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.FAN,
    Platform.LIGHT,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
    Platform.TIME,
]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    dienste_anmelden(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry) -> bool:
    implementierungen = await config_entry_oauth2_flow.async_get_implementations(hass, DOMAIN)
    if DOMAIN not in implementierungen:
        lotus_oauth_anmelden(hass)
    umsetzung = await config_entry_oauth2_flow.async_get_config_entry_implementation(hass, eintrag)
    sitzung = config_entry_oauth2_flow.OAuth2Session(hass, eintrag, umsetzung)
    koordinator = LotusKoordinator(hass, eintrag, LotusApi(sitzung, VERSION, str(hass.config.language or "")))
    ir.async_delete_issue(hass, DOMAIN, f"{HINWEIS_FUNKTIONEN}_{eintrag.entry_id}")
    await koordinator.async_config_entry_first_refresh()
    eintrag.runtime_data = koordinator
    geraete = dr.async_get(hass)
    if koordinator.konto is not None:
        geraete.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, f"konto_{eintrag.entry_id}")}, name="Lotus Konto",
                                    manufacturer=HERSTELLER, model="Konto", entry_type=dr.DeviceEntryType.SERVICE, configuration_url=KONTO_URL)
    @callback
    def box_folgen() -> None:
        for g_, daten in (koordinator.data or {}).items():
            box = daten.get("box") or {}
            kennung = str(box.get("id") or "")
            if kennung and kennung not in koordinator.box_geraete:
                koordinator.box_geraete[kennung] = geraete.async_get_or_create(
                    config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, f"box_{kennung}")}, name="Lotus Box",
                    manufacturer=HERSTELLER, model="Lotus Box", sw_version=box.get("firmware") or None).id
            ziel = koordinator.box_geraete.get(kennung) if kennung else None
            spa = geraete.async_get_device_by_identifier((DOMAIN, g_), eintrag.entry_id)
            if spa is not None and spa.via_device_id != ziel:
                geraete.async_update_device(spa.id, via_device_id=ziel)

    box_folgen()
    eintrag.async_on_unload(koordinator.async_add_listener(box_folgen))

    @callback
    def entfallene_folgen() -> None:
        entfallene_entfernen(hass, koordinator.data or {})

    entfallene_folgen()
    eintrag.async_on_unload(koordinator.async_add_listener(entfallene_folgen))
    await hass.config_entries.async_forward_entry_setups(eintrag, PLATTFORMEN)

    @callback
    def aufraeumen_folgen() -> None:
        hinweis_pflegen(hass, eintrag, koordinator)

    aufraeumen_folgen()
    eintrag.async_on_unload(koordinator.async_add_listener(aufraeumen_folgen))
    return True


async def async_remove_config_entry_device(hass: HomeAssistant, eintrag: LotusConfigEntry, geraet: dr.DeviceEntry) -> bool:
    kennungen = {k_ for d_, k_ in geraet.identifiers if d_ == DOMAIN}
    daten = getattr(getattr(eintrag, "runtime_data", None), "data", None) or {}
    boxen = {f"box_{(d_.get('box') or {}).get('id')}" for d_ in daten.values() if isinstance(d_, dict) and (d_.get("box") or {}).get("id")}
    return not (kennungen & (set(daten) | boxen | {f"konto_{eintrag.entry_id}"}))


async def async_unload_entry(hass: HomeAssistant, eintrag: LotusConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(eintrag, PLATTFORMEN)


async def async_remove_entry(hass: HomeAssistant, eintrag: LotusConfigEntry) -> None:
    for art in (HINWEIS_ABO, HINWEIS_ABLAUF, HINWEIS_ZAHLUNG, HINWEIS_FUNKTIONEN, HINWEIS_AUFRAEUMEN):
        ir.async_delete_issue(hass, DOMAIN, f"{art}_{eintrag.entry_id}")
