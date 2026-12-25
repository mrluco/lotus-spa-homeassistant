from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import DOMAIN

from .conftest import GERAET, mit_plan, stand_beispiel
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

DIENSTE = ("badezeit_anlegen", "badezeit_entfernen", "einmal_baden", "einmal_baden_entfernen", "intensivfilterung_starten", "intensivfilterung_beenden", "schwimmprogramm")


def _geraet(hass: HomeAssistant, eintrag: MockConfigEntry) -> str:
    return dr.async_get(hass).async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).id


async def test_dienste_angemeldet_ohne_eintrag(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    assert all(hass.services.has_service(DOMAIN, d_) for d_ in DIENSTE)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "intensivfilterung_beenden", {"device_id": "gibt-es-nicht"}, blocking=True)
    assert fehler.value.translation_key == "geraet_unbekannt"


async def test_badezeit_und_einmal_baden(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan())
    g = _geraet(hass, eintrag)
    await hass.services.async_call(DOMAIN, "badezeit_anlegen", {"device_id": g, "tage": "alle", "beginn": "06:00", "ende": "07:30"}, blocking=True)
    await hass.services.async_call(DOMAIN, "badezeit_anlegen", {"device_id": g, "tage": "alle", "beginn": "21:00:00", "ende": "00:00:00"}, blocking=True)
    await hass.services.async_call(DOMAIN, "badezeit_entfernen", {"device_id": g, "tage": "alle", "nummer": 1}, blocking=True)
    await hass.services.async_call(DOMAIN, "einmal_baden", {"device_id": g, "tag": "2026-12-26", "beginn": "18:00", "ende": "20:00"}, blocking=True)
    await hass.services.async_call(DOMAIN, "einmal_baden", {"device_id": g, "tag": "2026-12-27", "beginn": "18:00", "ende": "20:00", "temperatur": 37.3}, blocking=True)
    await hass.services.async_call(DOMAIN, "einmal_baden_entfernen", {"device_id": g, "tag": "2026-12-26", "beginn": "18:00"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "badezeit_neu", "gruppe": 0, "von": "06:00", "bis": "07:30"},
        {"geraet": GERAET, "was": "badezeit_neu", "gruppe": 0, "von": "21:00", "bis": "24:00"},
        {"geraet": GERAET, "was": "badezeit_weg", "gruppe": 0, "nr": 0},
        {"geraet": GERAET, "was": "einmal_baden", "tag": "2026-12-26", "von": "18:00", "bis": "20:00"},
        {"geraet": GERAET, "was": "einmal_baden", "tag": "2026-12-27", "von": "18:00", "bis": "20:00", "temp": 37.5},
        {"geraet": GERAET, "was": "einmal_baden", "entfernen": "2026-12-26T18:00"},
    ]
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "badezeit_anlegen", {"device_id": g, "tage": "werktags", "beginn": "06:00", "ende": "07:30"}, blocking=True)
    assert fehler.value.translation_key == "tage_unbekannt" and fehler.value.translation_placeholders == {"tage": "alle"}
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "badezeit_entfernen", {"device_id": g, "tage": "alle", "nummer": 0}, blocking=True)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "badezeit_anlegen", {"device_id": g, "tage": "feiertags", "beginn": "06:00", "ende": "07:30"}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 6


async def test_intensivfilterung_nie_stillschweigend_sofort(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    g = _geraet(hass, eintrag)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "intensivfilterung_starten", {"device_id": g, "stunden": 8, "tage": 2}, blocking=True)
    assert fehler.value.translation_key == "beginn_oder_sofort" and not _befehle(aioclient_mock)
    await hass.services.async_call(DOMAIN, "intensivfilterung_starten", {"device_id": g, "stunden": 8, "tage": 2, "beginn": "23:00"}, blocking=True)
    await hass.services.async_call(DOMAIN, "intensivfilterung_starten", {"device_id": g, "sofort": True}, blocking=True)
    await hass.services.async_call(DOMAIN, "intensivfilterung_beenden", {"device_id": g}, blocking=True)
    await hass.services.async_call(DOMAIN, "intensivfilterung_beenden", {"device_id": g, "sofort": True}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "intensiv", "stunden": 8, "tage": 2, "beginn": "23:00"},
        {"geraet": GERAET, "was": "intensiv", "stunden": 12, "tage": 3, "sofort": True},
        {"geraet": GERAET, "was": "intensiv", "beenden": True},
        {"geraet": GERAET, "was": "intensiv", "beenden": True, "sofort": True},
    ]
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "intensivfilterung_starten", {"device_id": g, "stunden": 30, "beginn": "23:00"}, blocking=True)


async def test_schwimmprogramm(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    g = _geraet(hass, eintrag)
    await hass.services.async_call(DOMAIN, "schwimmprogramm", {"device_id": g, "abschnitte": [{"staerke": 40, "anteil": 30}, {"staerke": 0, "anteil": 10}, {"staerke": 70, "anteil": 60}]},
                                   blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "schwimmprogramm", "paare": [[40, 30], [0, 10], [70, 60]]}]
    for falsch in ([], [{"staerke": 120, "anteil": 10}], [{"staerke": 40}], [{"staerke": 40, "anteil": 1}] * 14):
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, "schwimmprogramm", {"device_id": g, "abschnitte": falsch}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 1


async def test_dienst_abgelehnt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=mit_plan())
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Höchstens 6 Badezeiten je Tag."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    g = _geraet(hass, eintrag)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "badezeit_anlegen", {"device_id": g, "tage": "alle", "beginn": "06:00", "ende": "07:30"}, blocking=True)
    assert fehler.value.translation_key == "abgelehnt" and fehler.value.translation_placeholders == {"grund": "Höchstens 6 Badezeiten je Tag."}
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=mit_plan())
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."})
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call(DOMAIN, "einmal_baden", {"device_id": g, "tag": "2026-12-26", "beginn": "18:00", "ende": "20:00"}, blocking=True)
    assert fehler.value.translation_key == "kein_recht"
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "intensivfilterung_beenden", {"device_id": g}, blocking=True)
    assert fehler.value.translation_key == "nicht_geladen"


def _bloecke(*zeiten: tuple[str, str]) -> dict:
    return {"art": "gleich", "gruppen": [{"nr": 0, "name": "alle", "bloecke": [{"von": v_, "bis": b_} for v_, b_ in zeiten]}], "darf": True}


def _filter(*zeiten: tuple[str, str]) -> dict:
    return {"bloecke": [{"id": f"balboa:{n_ + 1}", "von": v_, "bis": b_, "tage": ""} for n_, (v_, b_) in enumerate(zeiten)], "darf": True, "grund": None}


async def _neu(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stand: dict) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand)
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await _naechster_abruf(hass)


async def test_bloecke_ohne_neuladen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00"))))
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn") is None and hass.states.get("time.mein_spa_filterzeit_2_beginn") is None
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("06:00", "07:30"), ("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00"), ("20:00", "22:00"))))
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_beginn").state == "06:00:00" and hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn").state == "18:00:00"
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_ende").state == "21:00:00" and hass.states.get("time.mein_spa_filterzeit_2_ende").state == "22:00:00"
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_badezeit_mo_so_2_beginn", "time": "17:00"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "badezeit", "gruppe": 0, "nr": 1, "von": "17:00"}]
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00"))))
    register = er.async_get(hass)
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn") is None and hass.states.get("time.mein_spa_badezeit_mo_so_2_ende") is None
    assert hass.states.get("time.mein_spa_filterzeit_2_beginn") is None and register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_von") is None
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_beginn").state == "18:00:00" and hass.states.get("time.mein_spa_filterzeit_1_beginn").state == "08:00:00"
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00"), ("22:00", "23:00")), filterzeiten=_filter(("08:00", "12:00"))))
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn").state == "22:00:00"


async def test_bloecke_bleiben_wenn_unsicher_oder_angefasst(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    voll = dict(badezeiten=_bloecke(("06:00", "07:30"), ("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00"), ("20:00", "22:00")))
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(**voll))
    register = er.async_get(hass)
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00")), verbunden=False))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_badezeit_alle_2_von") and register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_bis")
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=None, filterzeiten=None))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_badezeit_alle_2_von") and register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_bis")
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn").state == STATE_UNAVAILABLE
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00")), filterzeiten={"bloecke": [], "darf": True, "grund": None}))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_bis") and not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_badezeit_alle_2_von")
    await _neu(hass, aioclient_mock, mit_plan(**voll))
    register.async_update_entity("time.mein_spa_badezeit_mo_so_2_beginn", name="Abendbad Beginn")
    await _neu(hass, aioclient_mock, mit_plan(badezeiten=_bloecke(("18:00", "21:00")), filterzeiten=_filter(("08:00", "12:00"))))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_badezeit_alle_2_von") and not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_badezeit_alle_2_bis")
    assert hass.states.get("time.mein_spa_badezeit_mo_so_2_beginn").state == STATE_UNAVAILABLE and not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_von")
