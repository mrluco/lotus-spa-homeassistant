from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from yarl import URL

from custom_components.lotus_spa.const import API_URL, DOMAIN, HINWEIS_ABO
from custom_components.lotus_spa.diagnostics import async_get_config_entry_diagnostics

from .conftest import GERAET, mit_plan, ohne_recht, stand_beispiel

GRUND = {
    "climate.mein_spa", "select.mein_spa_pflegelauf", "binary_sensor.mein_spa_filterung", "binary_sensor.mein_spa_verbindung",
    "switch.mein_spa_badeerkennung_pumpe_1", "switch.mein_spa_badeerkennung_pumpe_2", "binary_sensor.mein_spa_heizung",
    "binary_sensor.mein_spa_meldung", "binary_sensor.mein_spa_umwalzpumpe", "binary_sensor.mein_spa_ozon", "binary_sensor.mein_spa_abdeckung",
    "sensor.mein_spa_wassertemperatur", "sensor.mein_spa_solltemperatur", "sensor.mein_spa_meldungstext", "sensor.mein_spa_solarenergie",
    "sensor.mein_spa_grund_der_solltemperatur", "sensor.mein_spa_filterblock", "select.mein_spa_pflegelauf_dauer", "sensor.mein_spa_pflegelauf_endet",
    "sensor.mein_spa_aussentemperatur",
}
STAND = f"{API_URL}/stand"
BEFEHL = f"{API_URL}/befehl"


async def _einrichten(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, stand: dict | None = None) -> None:
    aioclient_mock.get(STAND, json=stand or stand_beispiel())
    aioclient_mock.post(BEFEHL, json={"ok": True})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()


def _befehle(aioclient_mock: AiohttpClientMocker) -> list[dict]:
    return [c_[2] for c_ in aioclient_mock.mock_calls if c_[0] == "POST" and str(c_[1]) == BEFEHL]


async def _naechster_abruf(hass: HomeAssistant, minuten: int = 2) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minuten))
    await hass.async_block_till_done()


async def test_kuehlen_ist_nie_heizen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(ist=29.5, soll=21.5, heizt=False, kuehlt=True))
    klima = hass.states.get("climate.mein_spa")
    assert klima.state == "heat" and klima.attributes["hvac_action"] == "cooling" and klima.attributes["temperature"] == 21.5
    assert hass.states.get("binary_sensor.mein_spa_heizung").state == STATE_OFF


async def test_ohne_kuehlen_wie_bisher(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(heizt=False))
    assert hass.states.get("climate.mein_spa").attributes["hvac_action"] == "idle"
    assert hass.states.get("binary_sensor.mein_spa_heizung").state == STATE_OFF


async def test_entitaeten(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    assert eintrag.state is ConfigEntryState.LOADED
    klima = hass.states.get("climate.mein_spa")
    assert klima.state == "heat" and klima.attributes["current_temperature"] == 37.5 and klima.attributes["temperature"] == 38.0
    assert klima.attributes["hvac_action"] == "heating" and klima.attributes["min_temp"] == 10.0 and klima.attributes["max_temp"] == 40.0
    assert hass.states.get("fan.mein_spa_pumpe_1").state == STATE_OFF
    assert hass.states.get("fan.mein_spa_pumpe_1").attributes["preset_modes"] == ["Stufe 1", "Stufe 2"]
    assert hass.states.get("switch.mein_spa_pumpe_2").state == STATE_ON
    assert hass.states.get("light.mein_spa_licht").state == STATE_OFF
    assert hass.states.get("select.mein_spa_heizmodus").state == "Standard"
    assert hass.states.get("select.mein_spa_pflegelauf").state == "aus"
    assert hass.states.get("binary_sensor.mein_spa_filterung").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_verbindung").state == STATE_ON
    assert hass.states.get("switch.mein_spa_badeerkennung_pumpe_1").state == STATE_ON
    assert hass.states.get("switch.mein_spa_badeerkennung_pumpe_2").state == STATE_OFF
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert alle == GRUND | {"fan.mein_spa_pumpe_1", "switch.mein_spa_pumpe_2", "light.mein_spa_licht", "select.mein_spa_heizmodus"}
    assert _befehle(aioclient_mock) == [] and all(c_[0] == "GET" for c_ in aioclient_mock.mock_calls)


async def test_befehle(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 37.3}, blocking=True)
    await hass.services.async_call("fan", "set_preset_mode", {"entity_id": "fan.mein_spa_pumpe_1", "preset_mode": "Stufe 2"}, blocking=True)
    await hass.services.async_call("fan", "turn_on", {"entity_id": "fan.mein_spa_pumpe_1"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_pumpe_2"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_licht"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_heizmodus", "option": "Energiesparen"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf", "option": "chlor"}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_badeerkennung_pumpe_2"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_badeerkennung_pumpe_1"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "soll", "wert": 37.5},
        {"geraet": GERAET, "was": "schalten", "titel": "Pumpe 1", "modus": "HI"},
        {"geraet": GERAET, "was": "schalten", "titel": "Pumpe 1", "modus": "LO"},
        {"geraet": GERAET, "was": "schalten", "titel": "Pumpe 2", "modus": "OFF"},
        {"geraet": GERAET, "was": "schalten", "titel": "Licht", "modus": "ON"},
        {"geraet": GERAET, "was": "heizmodus", "wahl": "sparen"},
        {"geraet": GERAET, "was": "pflegelauf", "zweck": "chlor"},
        {"geraet": GERAET, "was": "badeerkennung", "geraete": ["Pumpe 1", "Pumpe 2"]},
        {"geraet": GERAET, "was": "badeerkennung", "geraete": []},
    ]


async def test_pflegelauf_beenden(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = stand_beispiel(pflegelauf={"laeuft": True, "zweck": "ph_plus", "rest_min": 12, "zwecke": [{"wert": "ph_plus", "text": "pH plus"}]})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    zustand = hass.states.get("select.mein_spa_pflegelauf")
    assert zustand.state == "ph_plus" and zustand.attributes["restminuten"] == 12
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf", "option": "aus"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "pflegelauf", "beenden": True}]


async def test_pflegelauf_chlorfrei_swt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = stand_beispiel(pflegelauf={"laeuft": False, "zweck": "", "rest_min": 0, "zwecke": [
        {"wert": "ph_plus", "text": "pH plus"}, {"wert": "ph_minus", "text": "pH minus"}, {"wert": "swt", "text": "SWT"}, {"wert": "oxidizer", "text": "Oxidizer"},
        {"wert": "sonst", "text": "Sonstiges"}]})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    assert hass.states.get("select.mein_spa_pflegelauf").attributes["options"] == ["aus", "ph_plus", "ph_minus", "swt", "oxidizer", "sonst"]
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf", "option": "swt"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "pflegelauf", "zweck": "swt"}]
    wurzel = Path(__file__).parent.parent / "custom_components" / "lotus_spa" / "translations"
    for sprache, chlor in (("de", "Chlor"), ("en", "Chlorine")):
        st_ = json.loads((wurzel / f"{sprache}.json").read_text(encoding="utf-8"))["entity"]["select"]["pflegelauf"]["state"]
        assert set(st_) == {"aus", "ph_plus", "ph_minus", "chlor", "swt", "oxidizer", "sonst"} and st_["chlor"] == chlor and st_["swt"] == "SWT"
        assert "/" not in st_["chlor"]


async def test_ohne_recht_temperatur_nur_anzeigen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(darf_temperatur=False, heizmodus=None))
    assert hass.states.get("climate.mein_spa").attributes["supported_features"] == 0
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 36}, blocking=True)
    assert _befehle(aioclient_mock) == []


async def test_ohne_schaltrecht_keine_schalter(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(schalter=[], heizmodus=None, pflegelauf=None, badeerkennung=None))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert "climate.mein_spa" in alle and "binary_sensor.mein_spa_verbindung" in alle and "sensor.mein_spa_wassertemperatur" in alle
    assert not any(e_.split(".")[0] in ("fan", "switch", "light", "select") for e_ in alle), alle


async def test_lesewerte(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    wasser = hass.states.get("sensor.mein_spa_wassertemperatur")
    assert wasser.state == "37.5" and wasser.attributes["state_class"] == "measurement" and wasser.attributes["unit_of_measurement"] == "°C"
    assert hass.states.get("sensor.mein_spa_solltemperatur").state == "38.0"
    assert hass.states.get("binary_sensor.mein_spa_heizung").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_umwalzpumpe").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_ozon").state == STATE_OFF
    assert hass.states.get("binary_sensor.mein_spa_abdeckung").attributes["text"] == "zu"
    assert hass.states.get("sensor.mein_spa_solarenergie").state == "gehalten auf 38,0 · ab 15:00 mit Sonne"
    assert hass.states.get("binary_sensor.mein_spa_filterung").attributes["text"] == "läuft bis 11:00"
    assert hass.states.get("binary_sensor.mein_spa_meldung").state == STATE_OFF
    assert hass.states.get("sensor.mein_spa_meldungstext").state == "Keine Meldung"


async def test_meldung_mit_kundentext(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(meldungen=["Bitte den Filter reinigen."]))
    meldung = hass.states.get("binary_sensor.mein_spa_meldung")
    assert meldung.state == STATE_ON and meldung.attributes["meldungen"] == ["Bitte den Filter reinigen."]
    assert hass.states.get("sensor.mein_spa_meldungstext").state == "Bitte den Filter reinigen."


async def test_ohne_schaltrecht_nur_anzeige(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, ohne_recht(stand_beispiel()))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert alle == GRUND | {
        "binary_sensor.mein_spa_pumpe_1", "binary_sensor.mein_spa_pumpe_2", "binary_sensor.mein_spa_licht", "sensor.mein_spa_heizmodus",
    }
    assert not any(e_.split(".")[0] in ("fan", "light") for e_ in alle)
    assert not any(e_.startswith("switch.") and "badeerkennung" not in e_ for e_ in alle)
    assert hass.states.get("binary_sensor.mein_spa_pumpe_2").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_pumpe_1").state == STATE_OFF
    assert hass.states.get("sensor.mein_spa_heizmodus").state == "Standard"
    assert hass.states.get("climate.mein_spa").attributes["supported_features"] == 0
    for dienst, daten in (("fan", {"entity_id": "fan.mein_spa_pumpe_1"}), ("light", {"entity_id": "light.mein_spa_licht"}),
                          ("switch", {"entity_id": "switch.mein_spa_pumpe_2"})):
        await hass.services.async_call(dienst, "turn_on", daten, blocking=True)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 36}, blocking=True)
    assert _befehle(aioclient_mock) == []


async def test_stufe_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = ohne_recht(stand_beispiel())
    stand["geraete"][GERAET]["schalter"][0]["aktiv"] = "HI"
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    pumpe = hass.states.get("binary_sensor.mein_spa_pumpe_1")
    assert pumpe.state == STATE_ON and pumpe.attributes["stufe"] == "Stufe 2"


async def test_keine_elektrik(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = stand_beispiel()
    stand["geraete"][GERAET]["zustaende"] += [{"titel": "Leistung", "name": "Leistung", "text": "3,2 kW", "an": True},
                                               {"titel": "Nennstrom", "name": "Nennstrom", "text": "16 A", "an": True}]
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert alle == GRUND | {"fan.mein_spa_pumpe_1", "switch.mein_spa_pumpe_2", "light.mein_spa_licht", "select.mein_spa_heizmodus"}


async def test_geraeteinfo(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    from homeassistant.helpers import device_registry as dr

    from custom_components.lotus_spa.const import VERSION

    await _einrichten(hass, eintrag, aioclient_mock)
    geraet = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    assert geraet.name == "Mein Spa" and geraet.manufacturer == "Lotus" and geraet.model == "Whirlpool" and geraet.sw_version == VERSION and VERSION == "0.7.0"
    assert geraet.configuration_url == "https://app.lotusswimspa.de/a/musterspa/spa1/"


async def test_badeerkennung_name(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    assert hass.states.get("switch.mein_spa_badeerkennung_pumpe_1").attributes["friendly_name"] == "Mein Spa Badeerkennung Pumpe 1"
    assert hass.states.get("binary_sensor.mein_spa_verbindung").attributes["friendly_name"] == "Mein Spa Verbindung"


async def test_befehl_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel())
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_licht"}, blocking=True)
    assert fehler.value.translation_key == "kein_recht"
    assert hass.states.get("light.mein_spa_licht").state == STATE_OFF and not hass.config_entries.flow.async_progress()


async def test_befehl_zu_oft(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel())
    aioclient_mock.post(BEFEHL, status=429, headers={"Retry-After": "30"}, json={"ok": False, "fehler": "Zu viele Befehle in kurzer Zeit."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_pumpe_2"}, blocking=True)
    assert fehler.value.translation_key == "zu_oft_warten"


async def test_abo_endet_und_kommt_wieder(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(konto={"art": "abo", "bis": "2026-11-03", "hinweis": None}))
    assert hass.states.get("sensor.lotus_konto_abo").state == "abo"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo.", "abo_url": "https://app.lotusswimspa.de/abo",
                                                "konto": {"art": "ohne_abo", "bis": "2026-11-03"}})
    await _naechster_abruf(hass)
    assert hass.states.get("climate.mein_spa").state == STATE_UNAVAILABLE
    assert hass.states.get("switch.mein_spa_pumpe_2").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.mein_spa_wassertemperatur").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.lotus_konto_abo").state == "ohne_abo"
    assert hass.states.get("sensor.lotus_konto_abo_gultig_bis").state == "2026-11-03"
    hinweis = ir.async_get(hass).async_get_issue(DOMAIN, f"{HINWEIS_ABO}_{eintrag.entry_id}")
    assert hinweis is not None and hinweis.learn_more_url == "https://app.lotusswimspa.de/abo" and hinweis.severity == ir.IssueSeverity.ERROR
    assert not hass.config_entries.flow.async_progress()
    assert eintrag.runtime_data.update_interval == timedelta(minutes=5)
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(konto={"art": "abo", "bis": "2027-11-03", "hinweis": None}))
    await _naechster_abruf(hass, 16)
    assert hass.states.get("climate.mein_spa").state == "heat"
    assert hass.states.get("sensor.lotus_konto_abo").state == "abo"
    assert hass.states.get("sensor.lotus_konto_abo_gultig_bis").state == "2027-11-03"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"{HINWEIS_ABO}_{eintrag.entry_id}") is None
    assert eintrag.runtime_data.update_interval == timedelta(seconds=60)


async def test_abo_endet_alte_plattform(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(konto={"art": "abo", "bis": "2026-11-03", "hinweis": None}))
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo."})
    await _naechster_abruf(hass)
    assert hass.states.get("climate.mein_spa").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.lotus_konto_abo").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.lotus_konto_abo_gultig_bis").state == STATE_UNAVAILABLE
    assert eintrag.runtime_data.konto_ohne_abo is False
    assert _befehle(aioclient_mock) == []


async def test_anmeldung_ungueltig(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=401, json={"ok": False, "fehler": "token"})
    await _naechster_abruf(hass)
    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1 and flows[0]["context"]["source"] == "reauth"
    assert hass.states.get("climate.mein_spa").state == STATE_UNAVAILABLE


async def test_spa_getrennt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(verbunden=False))
    assert hass.states.get("climate.mein_spa").state == STATE_UNAVAILABLE
    assert hass.states.get("binary_sensor.mein_spa_verbindung").state == STATE_OFF


async def test_erster_abruf_ohne_abo(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo."})
    await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    assert eintrag.state is ConfigEntryState.SETUP_RETRY
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"{HINWEIS_ABO}_{eintrag.entry_id}") is not None
    assert _befehle(aioclient_mock) == []


async def test_diagnose_ohne_schluessel_und_namen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, eintrag))
    assert "zugriff-1" not in text and "erneuern-1" not in text and "Mein Spa" not in text and GERAET not in text
    assert "37.5" in text


async def test_plan_lesen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan())
    assert hass.states.get("sensor.mein_spa_grund_der_solltemperatur").state == "Badezeit — gehalten auf 38,0 °C."
    block = hass.states.get("sensor.mein_spa_filterblock")
    assert block.state == "08:00–12:00" and block.attributes["bloecke"] == ["08:00–12:00", "20:00–22:00"]
    assert hass.states.get("sensor.mein_spa_nachste_badezeit_beginn").state == "2026-10-30T17:00:00+00:00"
    assert hass.states.get("sensor.mein_spa_nachste_badezeit_ende").state == "2026-10-30T20:00:00+00:00"
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_beginn").state == "18:00:00"
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_ende").state == "21:00:00"
    assert hass.states.get("select.mein_spa_solar_betriebsart").state == "aus"
    assert hass.states.get("select.mein_spa_solar_betriebsart").attributes["options"] == ["aus", "zeitplan", "temperatur"]
    assert _befehle(aioclient_mock) == []


async def test_badezeit_im_urlaub(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(naechste_badezeit={"beginn": None, "ende": None, "grund": "keine, Urlaub"}))
    for feld in ("beginn", "ende"):
        zustand = hass.states.get(f"sensor.mein_spa_nachste_badezeit_{feld}")
        assert zustand.state == "unknown" and zustand.attributes["hinweis"] == "keine, Urlaub"
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_beginn").state == "18:00:00"
    assert _befehle(aioclient_mock) == []


async def test_badezeit_ohne_urlaub_ohne_hinweis(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan())
    zustand = hass.states.get("sensor.mein_spa_nachste_badezeit_beginn")
    assert zustand.state == "2026-10-30T17:00:00+00:00" and "hinweis" not in zustand.attributes


async def test_badezeit_aendern(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan())
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_badezeit_mo_so_1_beginn", "time": "17:30"}, blocking=True)
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_badezeit_mo_so_1_ende", "time": "00:00"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "badezeit", "gruppe": 0, "nr": 0, "von": "17:30"},
                                        {"geraet": GERAET, "was": "badezeit", "gruppe": 0, "nr": 0, "bis": "24:00"}]


async def test_badezeiten_werktag_und_wochenende(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    gruppen = [{"nr": 0, "name": "werktags", "bloecke": [{"von": "18:00", "bis": "21:00"}]},
               {"nr": 1, "name": "wochenende", "bloecke": [{"von": "10:00", "bis": "12:00"}, {"von": "16:00", "bis": "24:00"}]}]
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(badezeiten={"art": "werktag", "gruppen": gruppen, "darf": True}))
    zeiten = {s_.entity_id for s_ in hass.states.async_all("time")}
    assert zeiten == {"time.mein_spa_badezeit_mo_fr_1_beginn", "time.mein_spa_badezeit_mo_fr_1_ende", "time.mein_spa_badezeit_sa_so_1_beginn",
                      "time.mein_spa_badezeit_sa_so_1_ende", "time.mein_spa_badezeit_sa_so_2_beginn", "time.mein_spa_badezeit_sa_so_2_ende"}
    assert hass.states.get("time.mein_spa_badezeit_sa_so_2_ende").state == "00:00:00"
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_badezeit_sa_so_2_beginn", "time": "15:00"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "badezeit", "gruppe": 1, "nr": 1, "von": "15:00"}]


async def test_badezeiten_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(badezeiten=None, solar=None))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.startswith("time.") for e_ in alle) and "select.mein_spa_solar_betriebsart" not in alle
    assert hass.states.get("sensor.mein_spa_nachste_badezeit_beginn").state == "2026-10-30T17:00:00+00:00"
    assert _befehle(aioclient_mock) == []


async def test_solar_betriebsart(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan())
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_solar_betriebsart", "option": "aus"}, blocking=True)
    assert _befehle(aioclient_mock) == []
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_solar_betriebsart", "option": "beobachten"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_solar_betriebsart", "option": "temperatur"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "solar_modus", "modus": "temperatur"}]


WP_STAND = {"aktiv": "HEAT_SAVER", "darf": True,
            "modi": [{"wert": "HEAT_SAVER", "text": "Eco Heat"}, {"wert": "HEAT_W_BOOST", "text": "Smart Heat"}, {"wert": "INTERNAL_HEAT", "text": "Elektro"}]}


async def test_waermepumpe_modus(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(waermepumpe=dict(WP_STAND)))
    stand = hass.states.get("select.mein_spa_warmepumpe")
    assert stand.state == "heat_saver" and stand.attributes["options"] == ["heat_saver", "heat_w_boost", "internal_heat"]
    assert "sensor.mein_spa_warmepumpe" not in {s_.entity_id for s_ in hass.states.async_all()}
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_warmepumpe", "option": "heat_saver"}, blocking=True)
    assert _befehle(aioclient_mock) == []
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_warmepumpe", "option": "chill"}, blocking=True)
    assert _befehle(aioclient_mock) == []
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_warmepumpe", "option": "internal_heat"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "waermepumpe_modus", "wahl": "INTERNAL_HEAT"}]


async def test_waermepumpe_nur_anzeige_und_ohne(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(waermepumpe={**WP_STAND, "aktiv": "INTERNAL_HEAT", "darf": False}))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert "select.mein_spa_warmepumpe" not in alle
    assert hass.states.get("sensor.mein_spa_warmepumpe").state == "internal_heat"


async def test_ohne_waermepumpe_keine_auswahl(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel())
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any("warmepumpe" in e_ for e_ in alle)
    assert hass.states.get("select.mein_spa_heizmodus").state == "Standard"


SCHWIMMEN = {"an": False, "pause": False, "programm": "manuell", "minuten": 20, "stufe": 3, "stufen": [1, 2, 3, 4], "belastung": "2", "rest_s": None,
             "programme": [{"wert": "manuell", "text": "Manuell"}, {"wert": "0", "text": "Basis"}], "hoechststufe": 3, "darf": True,
             "belastungen": [{"wert": "1", "text": "Leicht"}, {"wert": "2", "text": "Schwer"}]}


async def test_schwimmen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(schwimmen=dict(SCHWIMMEN)))
    assert hass.states.get("switch.mein_spa_schwimmen").state == "off"
    assert hass.states.get("switch.mein_spa_schwimmen").attributes["hoechststufe"] == 3
    assert hass.states.get("select.mein_spa_schwimmprogramm").state == "Manuell"
    assert hass.states.get("select.mein_spa_schwimmstufe").attributes["options"] == ["1", "2", "3", "4"]
    assert hass.states.get("select.mein_spa_belastung_beim_schwimmen").state == "Schwer"
    assert float(hass.states.get("number.mein_spa_schwimmzeit").state) == 20.0
    assert hass.states.get("number.mein_spa_schwimmzeit").attributes["max"] == 60 and hass.states.get("number.mein_spa_schwimmzeit").attributes["min"] == 1
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_schwimmstufe", "option": "3"}, blocking=True)
    assert _befehle(aioclient_mock) == []
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_schwimmstufe", "option": "2"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_schwimmprogramm", "option": "Basis"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_belastung_beim_schwimmen", "option": "Leicht"}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_schwimmzeit", "value": 30}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_schwimmen"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_schwimmen"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "schwimm_wahl", "stufe": 2}, {"geraet": GERAET, "was": "schwimm_wahl", "programm": "0"},
        {"geraet": GERAET, "was": "schwimm_wahl", "belastung": "1"}, {"geraet": GERAET, "was": "schwimm_wahl", "minuten": 30},
        {"geraet": GERAET, "was": "schwimmen", "an": True}, {"geraet": GERAET, "was": "schwimmen", "an": False}]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_schwimmstufe", "option": "6"}, blocking=True)


async def test_ohne_schwimmen_keine_entitaet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(schwimmen={**SCHWIMMEN, "darf": False}))
    assert not any("schwimm" in s_.entity_id for s_ in hass.states.async_all())


async def test_solar_nur_anzeige(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    solar = {"modus": "temperatur", "modi": [{"wert": "temperatur", "text": "Solar führt"}], "darf": False}
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(solar=solar))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert "select.mein_spa_solar_betriebsart" not in alle
    assert hass.states.get("sensor.mein_spa_solar_betriebsart").state == "temperatur"


async def test_plan_grenze(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=mit_plan())
    aioclient_mock.post(BEFEHL, status=429, headers={"Retry-After": "3600"}, json={"ok": False, "fehler": "Heute schon viermal.", "grenze": "tag"})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_badezeit_mo_so_1_beginn", "time": "17:00"}, blocking=True)
    assert fehler.value.translation_key == "plan_grenze"
    assert hass.states.get("time.mein_spa_badezeit_mo_so_1_beginn").state == "18:00:00"


async def test_filterzeit_aendern(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    bloecke = [{"id": "wc:1:0:0:6", "von": "08:00", "bis": "12:00", "tage": ""}, {"id": "wc:1:1:0:6", "von": "20:00", "bis": "24:00", "tage": ""}]
    filterzeiten = {"bloecke": bloecke, "darf": True, "grund": None}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(filterzeiten=filterzeiten))
    assert hass.states.get("time.mein_spa_filterzeit_1_beginn").state == "08:00:00"
    assert hass.states.get("time.mein_spa_filterzeit_2_ende").state == "00:00:00"
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_filterzeit_1_ende", "time": "13:00"}, blocking=True)
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_filterzeit_2_ende", "time": "00:00"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "filterzeit", "id": "wc:1:0:0:6", "bis": "13:00"},
                                        {"geraet": GERAET, "was": "filterzeit", "id": "wc:1:1:0:6", "bis": "24:00"}]


async def test_filterzeiten_solar_fuehrt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    grund = "Solar führt — Lotus legt die Filterzeiten."
    filterzeiten = {"bloecke": [{"id": "wc:1:0:0:6", "von": "08:00", "bis": "12:00", "tage": ""}], "darf": False, "grund": grund}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(filterzeiten=filterzeiten))
    assert hass.states.get("time.mein_spa_filterzeit_1_beginn").state == "08:00:00"
    assert hass.states.get("sensor.mein_spa_filterblock").attributes["hinweis"] == "Solar führt — Lotus legt die Filterzeiten."
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_filterzeit_1_beginn", "time": "09:00"}, blocking=True)
    assert fehler.value.translation_placeholders == {"grund": grund}
    assert _befehle(aioclient_mock) == []


async def test_wartung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    wartung = {"darf": True, "aufgaben": [
        {"schluessel": "filter_reinigen", "titel": "Filter reinigen", "text": "heute", "faellig": True, "vorwarnung": True, "faellig_am": "2026-10-30",
         "tage_uebrig": 0, "erledigen": True},
        {"schluessel": "pack:Filter", "titel": "Filter (Steuerung)", "text": "noch nicht gelesen", "faellig": False, "vorwarnung": False, "faellig_am": None,
         "tage_uebrig": None, "erledigen": False, "hinweis": "Die Erinnerungen deiner Steuerung erscheinen hier, sobald du eine zurücksetzt."},
        {"schluessel": "pack:Spa", "titel": "Spa (Steuerung)", "text": "noch nicht gelesen", "faellig": False, "vorwarnung": False, "faellig_am": None,
         "tage_uebrig": None, "erledigen": False},
        {"schluessel": "pack:ChangeWater", "titel": "Wasser wechseln", "text": "in 90 Tagen", "faellig": False, "vorwarnung": False, "faellig_am": "2027-01-28",
         "tage_uebrig": 90, "erledigen": True, "ruht": True, "grund": "chlorfreie Pflege — Erinnerung der Steuerung ausgeblendet"},
    ]}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(wartung=wartung))
    termin = hass.states.get("sensor.mein_spa_filter_reinigen")
    assert termin.state == "2026-10-30" and termin.attributes["tage_uebrig"] == 0 and termin.attributes["text"] == "heute"
    assert termin.attributes["ruht"] is False and termin.attributes["grund"] == ""
    ruhend = hass.states.get("sensor.mein_spa_wasser_wechseln")
    assert ruhend.state == "2027-01-28" and ruhend.attributes["ruht"] is True and ruhend.attributes["tage_uebrig"] == 90
    assert ruhend.attributes["grund"].startswith("chlorfreie Pflege")
    assert hass.states.get("binary_sensor.mein_spa_wasser_wechseln_fallig").state == STATE_OFF
    leer = hass.states.get("sensor.mein_spa_filter_steuerung")
    assert leer.state == STATE_UNKNOWN and leer.attributes["hinweis"].startswith("Die Erinnerungen deiner Steuerung")
    assert hass.states.get("sensor.mein_spa_spa_steuerung").state == STATE_UNKNOWN
    assert termin.attributes["hinweis"] == ""
    assert hass.states.get("binary_sensor.mein_spa_filter_reinigen_fallig").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_filter_steuerung_fallig").state == STATE_OFF
    assert hass.states.get("button.mein_spa_filter_steuerung_erledigt").state == STATE_UNAVAILABLE
    await hass.services.async_call("button", "press", {"entity_id": "button.mein_spa_filter_reinigen_erledigt"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "wartung_erledigt", "aufgabe": "filter_reinigen"}]


async def test_wartung_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.startswith("button.") for e_ in alle) and _befehle(aioclient_mock) == []


async def test_schalter_zeigt_sofort(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                     monkeypatch: pytest.MonkeyPatch) -> None:
    uhr = {"jetzt": 1000.0}
    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    await _einrichten(hass, eintrag, aioclient_mock)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_licht"}, blocking=True)
    await hass.services.async_call("fan", "set_preset_mode", {"entity_id": "fan.mein_spa_pumpe_1", "preset_mode": "Stufe 1"}, blocking=True)
    assert hass.states.get("light.mein_spa_licht").state == STATE_ON
    assert hass.states.get("fan.mein_spa_pumpe_1").state == STATE_ON and hass.states.get("fan.mein_spa_pumpe_1").attributes["preset_mode"] == "Stufe 1"
    uhr["jetzt"] += 10
    await eintrag.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("light.mein_spa_licht").state == STATE_ON and hass.states.get("fan.mein_spa_pumpe_1").state == STATE_ON
    uhr["jetzt"] += 6
    await _naechster_abruf(hass)
    assert hass.states.get("light.mein_spa_licht").state == STATE_OFF
    assert hass.states.get("fan.mein_spa_pumpe_1").state == STATE_OFF


async def test_schnelle_befehle_flattern_nicht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", (0.0, 0.0, 0.0))
    await _einrichten(hass, eintrag, aioclient_mock)
    zustaende: list[str] = []
    hass.bus.async_listen("state_changed", lambda ev_: zustaende.append(ev_.data["new_state"].state)
                          if ev_.data["entity_id"] == "fan.mein_spa_pumpe_1" else None)
    for stufe in ("Stufe 1", "Stufe 2"):
        await hass.services.async_call("fan", "set_preset_mode", {"entity_id": "fan.mein_spa_pumpe_1", "preset_mode": stufe}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    await hass.services.async_call("fan", "turn_off", {"entity_id": "fan.mein_spa_pumpe_1"}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert zustaende and zustaende[-1] == STATE_OFF and STATE_OFF not in zustaende[:-1]


async def test_abgelehnter_schaltbefehl_faellt_zurueck(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel())
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Nicht möglich."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_licht"}, blocking=True)
    assert hass.states.get("light.mein_spa_licht").state == STATE_OFF


async def test_pumpe_stufen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    pumpe = hass.states.get("fan.mein_spa_pumpe_1")
    assert pumpe.attributes["percentage_step"] == 50 and pumpe.attributes["percentage"] == 0
    for prozent in (50, 100, 0):
        await hass.services.async_call("fan", "set_percentage", {"entity_id": "fan.mein_spa_pumpe_1", "percentage": prozent}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "schalten", "titel": "Pumpe 1", "modus": "LO"},
                                        {"geraet": GERAET, "was": "schalten", "titel": "Pumpe 1", "modus": "HI"},
                                        {"geraet": GERAET, "was": "schalten", "titel": "Pumpe 1", "modus": "OFF"}]
    assert "fan.mein_spa_pumpe_2" not in {s_.entity_id for s_ in hass.states.async_all()}


async def test_symbole_einheitlich(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = stand_beispiel()
    stand["geraete"][GERAET]["schalter"].append({"titel": "Blower", "name": "Blower", "art": "geraet", "modi": [{"wert": "ON", "text": "Ein"}],
                                                 "aktiv": "OFF", "laeuft": False, "darf": True})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    register = er.async_get(hass)
    assert {e_: register.async_get(e_).translation_key for e_ in ("fan.mein_spa_pumpe_1", "switch.mein_spa_pumpe_2", "switch.mein_spa_blower",
                                                                    "light.mein_spa_licht")} == \
        {"fan.mein_spa_pumpe_1": "pumpe", "switch.mein_spa_pumpe_2": "pumpe", "switch.mein_spa_blower": "blower", "light.mein_spa_licht": "licht"}
    _jeder_zustand_ein_symbol(hass)


async def test_symbole_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, ohne_recht(stand_beispiel()))
    register = er.async_get(hass)
    assert register.async_get("binary_sensor.mein_spa_pumpe_1").translation_key == "pumpe"
    assert register.async_get("binary_sensor.mein_spa_licht").translation_key == "licht"
    _jeder_zustand_ein_symbol(hass)


def _jeder_zustand_ein_symbol(hass: HomeAssistant) -> None:
    symbole = json.loads((Path(__file__).parent.parent / "custom_components" / "lotus_spa" / "icons.json").read_text(encoding="utf-8"))["entity"]
    for eintrag_ in er.async_get(hass).entities.values():
        bereich = eintrag_.entity_id.split(".")[0]
        if bereich not in ("fan", "switch", "light", "binary_sensor") or eintrag_.platform != DOMAIN:
            continue
        symbol = symbole.get(bereich, {}).get(eintrag_.translation_key or "", {})
        zustand = symbol.get("state") or {}
        assert symbol.get("default") and zustand.get("on") and zustand.get("off"), eintrag_.entity_id
        assert zustand["on"] != zustand["off"] or eintrag_.translation_key in ("blower", "wasserfall"), eintrag_.entity_id


async def test_filterung_eine_entitaet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    alt = register.async_get_or_create("sensor", DOMAIN, f"{GERAET}_text_filterung", config_entry=eintrag, suggested_object_id="mein_spa_filterung_alt")
    await _einrichten(hass, eintrag, aioclient_mock)
    assert register.async_get(alt.entity_id) is None
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_filter") == "binary_sensor.mein_spa_filterung"
    assert not [e_ for e_ in register.entities.values() if e_.platform == DOMAIN and e_.unique_id.endswith("_text_filterung")]


async def test_reihenfolge_schaltbares_zuerst(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(wartung={"darf": True, "aufgaben": [
        {"schluessel": "filter_reinigen", "titel": "Filter reinigen", "text": "heute", "faellig": True, "vorwarnung": True, "faellig_am": "2026-10-30",
         "tage_uebrig": 0, "erledigen": True}]}))
    register = er.async_get(hass)
    kategorie = {e_.entity_id: e_.entity_category for e_ in register.entities.values() if e_.platform == DOMAIN}
    steuern = {e_ for e_, k_ in kategorie.items() if k_ is None and e_.split(".")[0] in ("climate", "fan", "switch", "light", "select")}
    assert steuern == {"climate.mein_spa", "fan.mein_spa_pumpe_1", "switch.mein_spa_pumpe_2", "light.mein_spa_licht", "select.mein_spa_solar_betriebsart"}
    assert kategorie["select.mein_spa_pflegelauf"] == EntityCategory.CONFIG and kategorie["button.mein_spa_filter_reinigen_erledigt"] == EntityCategory.CONFIG
    assert kategorie["binary_sensor.mein_spa_verbindung"] == EntityCategory.DIAGNOSTIC
    assert kategorie["sensor.mein_spa_meldungstext"] is None and hass.states.get("sensor.mein_spa_meldungstext").state == "Keine Meldung"


async def test_pflegelauf_dauer_und_ende(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    stand = stand_beispiel()
    stand["geraete"][GERAET]["pflegelauf"].update({"laeuft": True, "zweck": "chlor", "rest_min": 12, "bis": "2026-10-30T15:20:00+01:00"})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    dauer = hass.states.get("select.mein_spa_pflegelauf_dauer")
    assert dauer.state == "20" and dauer.attributes["options"] == ["10", "20", "30", "45", "60"]
    assert hass.states.get("sensor.mein_spa_pflegelauf_endet").state == "2026-10-30T14:20:00+00:00"
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf_dauer", "option": "20"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf_dauer", "option": "45"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_pflegelauf_dauer", "option": "25"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "pflegelauf_dauer", "minuten": 45}]


async def test_wartungspause(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    pause = {"laeuft": True, "minuten": 30, "bis": "2026-10-30T15:00:00+01:00"}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(wartungspause=pause))
    assert hass.states.get("switch.mein_spa_wartungspause").state == STATE_ON
    assert hass.states.get("sensor.mein_spa_wartungspause_endet").state == "2026-10-30T14:00:00+00:00"
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "wartungspause", "an": False}, {"geraet": GERAET, "was": "wartungspause", "an": True}]


async def test_wartungspause_frost(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel(wartungspause={"laeuft": False, "minuten": 30, "bis": None}))
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Frostgefahr: die Pause startet nicht.", "frost": True})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    assert fehler.value.translation_placeholders == {"grund": "Frostgefahr: die Pause startet nicht."}
    assert hass.states.get("switch.mein_spa_wartungspause").state == STATE_OFF


async def test_wartungspause_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert "switch.mein_spa_wartungspause" not in alle and "sensor.mein_spa_wartungspause_endet" not in alle


async def test_konto_und_hinweise(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(konto={"art": "abo", "bis": "2026-11-05", "hinweis": "abo_ablauf"}))
    assert hass.states.get("sensor.lotus_konto_abo").state == "abo"
    assert hass.states.get("sensor.lotus_konto_abo").attributes["options"] == ["abo", "abo_unbefristet", "ohne_abo"]
    assert hass.states.get("sensor.lotus_konto_abo_gultig_bis").state == "2026-11-05"
    geraet = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, f"konto_{eintrag.entry_id}"), eintrag.entry_id)
    adresse = URL(geraet.configuration_url)
    assert geraet.entry_type is dr.DeviceEntryType.SERVICE and adresse.path == "/konto" and adresse.fragment == "kontoabo"
    hinweise = ir.async_get(hass)
    assert hinweise.async_get_issue(DOMAIN, f"abo_ablauf_{eintrag.entry_id}") is not None
    assert hinweise.async_get_issue(DOMAIN, f"zahlung_{eintrag.entry_id}") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(konto={"art": "abo", "bis": "2027-10-30", "hinweis": None}))
    await _naechster_abruf(hass)
    assert hinweise.async_get_issue(DOMAIN, f"abo_ablauf_{eintrag.entry_id}") is None
    assert hass.states.get("sensor.lotus_konto_abo").state == "abo"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(konto={"art": "abo", "bis": "2026-11-01", "hinweis": "zahlung"}))
    await _naechster_abruf(hass)
    assert hinweise.async_get_issue(DOMAIN, f"zahlung_{eintrag.entry_id}") is not None
    assert _befehle(aioclient_mock) == []


async def test_ohne_konto_kein_kontogeraet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, f"konto_{eintrag.entry_id}"), eintrag.entry_id) is None
    assert hass.states.get("sensor.lotus_konto_abo") is None


async def test_box(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    box = {"id": "a1b2c3d4e5f6a7b8", "verbunden": True, "empfang": "gut", "rssi": -67, "ssid": "Musternetz", "firmware": None, "seit": None}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(box=box))
    register = dr.async_get(hass)
    box_geraet = register.async_get_device_by_identifier((DOMAIN, "box_a1b2c3d4e5f6a7b8"), eintrag.entry_id)
    spa = register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    assert box_geraet is not None and box_geraet.sw_version is None and spa.via_device_id == box_geraet.id
    assert hass.states.get("binary_sensor.lotus_box_verbindung").state == STATE_ON
    assert hass.states.get("sensor.lotus_box_wlan_empfang").state == "gut"
    assert hass.states.get("sensor.lotus_box_wlan").state == "Musternetz"
    signal = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GERAET}_box_signal")
    assert signal is not None and er.async_get(hass).async_get(signal).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GERAET}_box_start") is None


async def test_box_spaeter_zugeordnet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    register = er.async_get(hass)
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_box_verbindung") is None
    box = {"id": "a1b2c3d4e5f6a7b8", "verbunden": True, "empfang": "gut", "rssi": -67, "ssid": "Musternetz", "firmware": None, "seit": None}
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(box=box))
    await _naechster_abruf(hass)
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_box_verbindung") is not None, "neu zugeordnete Box ohne Neueinrichtung"
    assert hass.states.get("binary_sensor.lotus_box_verbindung").state == STATE_ON
    vorher = sorted(e_.unique_id for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id))
    await _naechster_abruf(hass)
    assert sorted(e_.unique_id for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id)) == vorher and len(vorher) == len(set(vorher)), "⚠ nichts doppelt"


async def test_ohne_box_keine_box(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any("lotus_box" in e_ for e_ in alle)
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).via_device_id is None


async def test_box_kommt_ohne_neuladen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    register = dr.async_get(hass)
    assert register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).via_device_id is None
    box = {"id": "c1d2e3f4a5b6c7d8", "verbunden": True, "empfang": "gut", "rssi": -60, "ssid": "Musternetz", "firmware": "2.0.17", "seit": None}
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(box=box))
    await _naechster_abruf(hass)
    box_geraet = register.async_get_device_by_identifier((DOMAIN, "box_c1d2e3f4a5b6c7d8"), eintrag.entry_id)
    spa = register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    assert box_geraet is not None and box_geraet.sw_version == "2.0.17" and spa.via_device_id == box_geraet.id
    assert hass.states.get("binary_sensor.lotus_box_verbindung").state == STATE_ON
    assert hass.states.get("sensor.lotus_box_wlan_empfang").state == "gut"
    assert hass.states.get("sensor.lotus_box_wlan").state == "Musternetz"
    anzahl = len(dr.async_entries_for_config_entry(register, eintrag.entry_id))
    await _naechster_abruf(hass)
    assert len(dr.async_entries_for_config_entry(register, eintrag.entry_id)) == anzahl
    assert len([e_ for e_ in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id) if "box_verbindung" in e_.unique_id]) == 1
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel())
    await _naechster_abruf(hass)
    assert register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).via_device_id is None


async def test_box_ohne_veraltetes_via_device(
    hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, caplog: pytest.LogCaptureFixture
) -> None:
    box = {"id": "a1b2c3d4e5f6a7b8", "verbunden": True, "empfang": "gut", "rssi": -67, "ssid": "Musternetz", "firmware": None, "seit": None}
    register = dr.async_get(hass)
    alt_box = register.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, "box_a1b2c3d4e5f6a7b8")}, name="Lotus Box")
    alt_spa = register.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, GERAET)}, name="Mein Spa", via_device_id=alt_box.id)
    vorher = len(dr.async_entries_for_config_entry(register, eintrag.entry_id))
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(box=box))
    box_geraet = register.async_get_device_by_identifier((DOMAIN, "box_a1b2c3d4e5f6a7b8"), eintrag.entry_id)
    spa = register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    assert box_geraet.id == alt_box.id and spa.id == alt_spa.id and spa.via_device_id == box_geraet.id
    assert len(dr.async_entries_for_config_entry(register, eintrag.entry_id)) == vorher == 2
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert len(dr.async_entries_for_config_entry(register, eintrag.entry_id)) == vorher == 2
    assert register.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).via_device_id == box_geraet.id
    assert "via_device" not in caplog.text.replace("test_box_ohne_veraltetes_via_device", "")


async def test_kosten_id_bleibt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    for schluessel_, alt_ in (("kosten_heute", "mein_spa_kosten_heute"), ("kosten_jahr", "mein_spa_kosten_dieses_jahr")):
        register.async_get_or_create("sensor", DOMAIN, f"{GERAET}_{schluessel_}", suggested_object_id=alt_, config_entry=eintrag)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(energie={"kwh": 1.0, "w": 100, "kosten_heute": 1.84, "geschaetzt": True}))
    zustand = hass.states.get("sensor.mein_spa_kosten_heute")
    assert zustand is not None and zustand.state == "1.84" and zustand.attributes["friendly_name"] == "Mein Spa Kosten heute (geschätzt)"
    assert hass.states.get("sensor.mein_spa_kosten_heute_geschatzt") is None
    assert register.async_get("sensor.mein_spa_kosten_dieses_jahr") is not None


async def test_energie_und_aussen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    energie = {"kwh": 123.456, "w": 2800, "kosten_heute": 1.84, "geschaetzt": True}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(energie=energie, warm_um={"zeit": "2026-10-30T18:40:00+01:00"}))
    zaehler = hass.states.get("sensor.mein_spa_energie_geschatzt")
    assert zaehler.state == "123.456" and zaehler.attributes["state_class"] == "total_increasing" and zaehler.attributes["unit_of_measurement"] == "kWh"
    assert hass.states.get("sensor.mein_spa_leistung_geschatzt").state == "2800.0"
    assert hass.states.get("sensor.mein_spa_kosten_heute_geschatzt").state == "1.84"
    assert hass.states.get("sensor.mein_spa_aussentemperatur").attributes["attribution"] == "Deutscher Wetterdienst"
    warm = hass.states.get("sensor.mein_spa_warm_etwa_geschatzt")
    assert warm.state == "2026-10-30T17:40:00+00:00" and warm.attributes["lang"] is False
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(energie={}, warm_um={"zeit": None, "text": None, "lang": False}))
    await _naechster_abruf(hass)
    assert hass.states.get("sensor.mein_spa_energie_geschatzt").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.mein_spa_warm_etwa_geschatzt").state == STATE_UNKNOWN
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(warm_um={"zeit": None, "text": "länger als eine Woche", "lang": True}))
    await _naechster_abruf(hass)
    warm = hass.states.get("sensor.mein_spa_warm_etwa_geschatzt")
    assert warm.state == STATE_UNKNOWN and warm.attributes["lang"] is True and warm.attributes["text"] == "länger als eine Woche"


async def test_ohne_recht_keine_energie(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.endswith(("_energie_geschatzt", "_leistung_geschatzt", "_kosten_heute_geschatzt", "_warm_um", "_warm_etwa_geschatzt")) for e_ in alle)
    assert not any(e_.startswith("number.") for e_ in alle)


async def test_grundlagen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(volumen={"wert": 1480}, strompreis={"wert": 32.5}))
    assert hass.states.get("number.mein_spa_beckeninhalt").state == "1480.0"
    assert hass.states.get("number.mein_spa_strompreis").state == "32.5"
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_beckeninhalt", "value": 1480}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_beckeninhalt", "value": 1600}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_strompreis", "value": 29.9}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "volumen", "wert": 1600}, {"geraet": GERAET, "was": "strompreis", "wert": 29.9}]


async def test_grundlagen_abgelehnt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel(volumen={"wert": 1480}))
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Spa: Beckeninhalt 200 bis 30.000 Liter."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_beckeninhalt", "value": 50}, blocking=True)
    assert fehler.value.translation_placeholders == {"grund": "Spa: Beckeninhalt 200 bis 30.000 Liter."}


async def test_heizmodus_als_preset(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    thermostat = hass.states.get("climate.mein_spa")
    assert thermostat.attributes["supported_features"] == 17 and thermostat.attributes["preset_modes"] == ["Standard", "Energiesparen"]
    assert thermostat.attributes["preset_mode"] == "Standard"
    assert _befehle(aioclient_mock) == []
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": "climate.mein_spa", "preset_mode": "Energiesparen"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "heizmodus", "wahl": "sparen"}]


async def test_heizmodus_ohne_recht_kein_preset(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    beispiel = stand_beispiel()
    beispiel["geraete"][GERAET]["heizmodus"]["darf"] = False
    await _einrichten(hass, eintrag, aioclient_mock, beispiel)
    thermostat = hass.states.get("climate.mein_spa")
    assert thermostat.attributes["supported_features"] == 1 and "preset_modes" not in thermostat.attributes


BETRIEBSART = {"aktiv": "STANDARD", "darf": True,
               "modi": [{"wert": "AWAY", "text": "Abwesend"}, {"wert": "STANDARD", "text": "Standard"}, {"wert": "SAVINGS", "text": "Energiesparen"}]}


async def test_betriebsart_als_preset(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(heizmodus=None, betriebsart=BETRIEBSART))
    thermostat = hass.states.get("climate.mein_spa")
    assert thermostat.attributes["supported_features"] == 17
    assert thermostat.attributes["preset_modes"] == ["Abwesend", "Standard", "Energiesparen"] and thermostat.attributes["preset_mode"] == "Standard"
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert alle == GRUND | {"fan.mein_spa_pumpe_1", "switch.mein_spa_pumpe_2", "light.mein_spa_licht"}
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": "climate.mein_spa", "preset_mode": "Abwesend"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "betriebsart", "wahl": "AWAY"}]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("climate", "set_preset_mode", {"entity_id": "climate.mein_spa", "preset_mode": "Urlaub"}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 1


async def test_betriebsart_ohne_recht_kein_preset(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(heizmodus=None, betriebsart=dict(BETRIEBSART, darf=False)))
    thermostat = hass.states.get("climate.mein_spa")
    assert thermostat.attributes["supported_features"] == 1 and "preset_modes" not in thermostat.attributes


async def test_boost_sonne_schalter(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(boost_sonne={"an": False}))
    assert hass.states.get("switch.mein_spa_boost_mit_sonne").state == STATE_OFF
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_boost_mit_sonne"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_boost_mit_sonne"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "boost_sonne", "wahl": "an"}, {"geraet": GERAET, "was": "boost_sonne", "wahl": "aus"}]


async def test_boost_sonne_ohne_zeile_keine_entitaet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(boost_sonne=None))
    assert hass.states.get("switch.mein_spa_boost_mit_sonne") is None


async def test_boost_sonne_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel(boost_sonne={"an": False}))
    aioclient_mock.post(BEFEHL, status=403, json={"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_boost_mit_sonne"}, blocking=True)
    assert hass.states.get("switch.mein_spa_boost_mit_sonne").state == STATE_OFF


async def test_heizmodus_vor_betriebsart(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(betriebsart=BETRIEBSART))
    thermostat = hass.states.get("climate.mein_spa")
    assert thermostat.attributes["preset_modes"] == ["Standard", "Energiesparen"] and thermostat.attributes["preset_mode"] == "Standard"
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": "climate.mein_spa", "preset_mode": "Energiesparen"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "heizmodus", "wahl": "sparen"}]


async def test_urlaub_absenkung_abendlicht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    alt = er.async_get(hass).async_get_or_create("binary_sensor", DOMAIN, f"{GERAET}_urlaubsmodus", config_entry=eintrag)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(
        urlaub={"an": False, "ziel": 30.0, "unten": 10.0, "oben": 40.0}, absenkung={"modus": "an", "grad": 2.0}, abendlicht={"an": True}))
    assert er.async_get(hass).async_get(alt.entity_id) is None
    assert hass.states.get("switch.mein_spa_urlaubsmodus").state == STATE_OFF
    assert hass.states.get("switch.mein_spa_abendlicht").state == STATE_ON
    ziel = hass.states.get("number.mein_spa_urlaubstemperatur")
    assert ziel.state == "30.0" and ziel.attributes["min"] == 10.0 and ziel.attributes["max"] == 40.0
    assert hass.states.get("select.mein_spa_absenkung").state == "an" and hass.states.get("number.mein_spa_absenkung").state == "2.0"
    assert _befehle(aioclient_mock) == []
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_urlaubsmodus"}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_urlaubstemperatur", "value": 28}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_urlaubstemperatur", "value": 30}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_absenkung", "option": "auto"}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_absenkung", "value": 3.5}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_abendlicht"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "urlaub", "wahl": "an"}, {"geraet": GERAET, "was": "urlaub", "wahl": "28.0"},
        {"geraet": GERAET, "was": "urlaub", "wahl": "30.0"},
        {"geraet": GERAET, "was": "absenkung", "wahl": "auto"}, {"geraet": GERAET, "was": "absenkung", "wahl": "3.5"},
        {"geraet": GERAET, "was": "abendlicht", "wahl": "aus"}]


async def test_badewarm_regler(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(badewarm={"wert": 38.0, "unten": 15.0, "oben": 40.0}))
    badewarm = hass.states.get("number.mein_spa_badewarm")
    assert badewarm.state == "38.0" and badewarm.attributes["min"] == 15.0 and badewarm.attributes["max"] == 40.0 and badewarm.attributes["step"] == 0.5
    assert hass.states.get("climate.mein_spa").attributes["temperature"] == 38.0
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_badewarm", "value": 38}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_badewarm", "value": 37.5}, blocking=True)
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "badewarm", "wert": 37.5}, {"geraet": GERAET, "was": "soll", "wert": 39.0}]


async def test_badewarm_nur_wenn_lotus_regelt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    assert hass.states.get("number.mein_spa_badewarm") is None
    assert not any(e_.endswith("_badewarm") for e_ in (s_.entity_id for s_ in hass.states.async_all()))
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "soll", "wert": 39.0}]


async def test_absenkung_im_urlaub_ohne_zahl(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(
        urlaub={"an": True, "ziel": 25.0, "unten": 10.0, "oben": 40.0}, absenkung={"modus": None, "grad": None}))
    assert hass.states.get("number.mein_spa_absenkung").state == STATE_UNAVAILABLE
    assert hass.states.get("select.mein_spa_absenkung").state == STATE_UNAVAILABLE
    assert hass.states.get("switch.mein_spa_urlaubsmodus").state == STATE_ON
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_urlaubstemperatur", "value": 45}, blocking=True)
    assert _befehle(aioclient_mock) == []


async def test_ohne_kachel_keine_einstellung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.endswith(("_urlaubsmodus", "_abendlicht", "_urlaubstemperatur")) or e_ in ("select.mein_spa_absenkung", "number.mein_spa_absenkung")
                   for e_ in alle)



def _lotus_hinweise(hass: HomeAssistant) -> list[str]:
    return sorted(k_[1] for k_ in ir.async_get(hass).issues if k_[0] == DOMAIN)


async def test_abo_hinweis_mit_funktionen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    alt = f"abo_funktionen_{eintrag.entry_id}"
    ir.async_create_issue(hass, DOMAIN, alt, is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key="abo_noetig")
    assert ir.async_get(hass).async_get_issue(DOMAIN, alt) is not None
    await _einrichten(hass, eintrag, aioclient_mock)
    assert ir.async_get(hass).async_get_issue(DOMAIN, alt) is None and _lotus_hinweise(hass) == []
    kennung = f"{HINWEIS_ABO}_{eintrag.entry_id}"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo.",
                                                "fehlt": ["urlaub", "absenkung", "warm_um", "unbekannt"]})
    await _naechster_abruf(hass)
    assert _lotus_hinweise(hass) == [kennung]
    hinweis = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
    assert hinweis.severity == ir.IssueSeverity.ERROR and hinweis.translation_key == "abo_noetig_funktionen" and URL(hinweis.learn_more_url).path == "/abo"
    assert hinweis.translation_placeholders == {"funktionen": "Urlaubsmodus, Absenkung, Warm etwa"} and not hinweis.is_fixable
    assert _befehle(aioclient_mock) == []
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo."})
    await _naechster_abruf(hass, 16)
    hinweis = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
    assert _lotus_hinweise(hass) == [kennung] and hinweis.translation_key == "abo_noetig" and not hinweis.translation_placeholders
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel())
    await _naechster_abruf(hass, 16)
    assert _lotus_hinweise(hass) == []


async def test_kein_recht_hinweis_unveraendert(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "kein_recht", "text": "Nicht freigeschaltet.", "fehlt": ["urlaub"]})
    await _naechster_abruf(hass)
    kennung = f"{HINWEIS_ABO}_{eintrag.entry_id}"
    hinweis = ir.async_get(hass).async_get_issue(DOMAIN, kennung)
    assert _lotus_hinweise(hass) == [kennung] and hinweis.translation_key == "kein_recht" and not hinweis.translation_placeholders
    assert hass.states.get("climate.mein_spa").state == STATE_UNAVAILABLE


def _abrufe(aioclient_mock: AiohttpClientMocker) -> int:
    return sum(1 for c_ in aioclient_mock.mock_calls if c_[0] == "GET" and str(c_[1]) == STAND)


async def test_nachlesen_nach_befehl(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                     monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", (0.0, 0.0, 0.0))
    await _einrichten(hass, eintrag, aioclient_mock)
    vorher = _abrufe(aioclient_mock)
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await hass.services.async_call("fan", "turn_on", {"entity_id": "fan.mein_spa_pumpe_1"}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _abrufe(aioclient_mock) - vorher == 4


async def test_abgelehnt_kein_nachlesen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", (0.0, 0.0, 0.0))
    aioclient_mock.get(STAND, json=stand_beispiel())
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Nicht möglich."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    vorher = _abrufe(aioclient_mock)
    zustand = hass.states.get("fan.mein_spa_pumpe_1").state
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("fan", "turn_on", {"entity_id": "fan.mein_spa_pumpe_1"}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _abrufe(aioclient_mock) == vorher and hass.states.get("fan.mein_spa_pumpe_1").state == zustand



async def test_fassung_im_kopf(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    from custom_components.lotus_spa.const import VERSION
    await _einrichten(hass, eintrag, aioclient_mock)
    abrufe = [c_ for c_ in aioclient_mock.mock_calls if c_[0] == "GET" and str(c_[1]) == STAND]
    assert abrufe and all((c_[3] or {}).get("X-Lotus-Integration") == VERSION for c_ in abrufe)


async def test_filterzeit_kennung_bleibt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    alt = register.async_get_or_create("time", DOMAIN, f"{GERAET}_filterzeit_wc_1_0_0_6_von", config_entry=eintrag,
                                       suggested_object_id="mein_spa_filterzeit_1_beginn")
    verwaist = register.async_get_or_create("time", DOMAIN, f"{GERAET}_filterzeit_wc_2_0_0_6_bis", config_entry=eintrag,
                                            suggested_object_id="mein_spa_filterzeit_1_ende")
    filterzeiten = {"bloecke": [{"id": "wc:1:0:0:6", "von": "08:00", "bis": "12:00", "tage": ""}], "darf": True, "grund": None}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(filterzeiten=filterzeiten))
    assert register.async_get(alt.entity_id).unique_id == f"{GERAET}_filterzeit_0_von"
    assert register.async_get(verwaist.entity_id).unique_id == f"{GERAET}_filterzeit_0_bis"
    assert hass.states.get(alt.entity_id).state == "08:00:00" and hass.states.get(verwaist.entity_id).state == "12:00:00"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(filterzeiten={**filterzeiten, "bloecke": [{"id": "wc:2:0:0:6", "von": "09:00", "bis": "12:00", "tage": ""}]}))
    await _naechster_abruf(hass)
    assert hass.states.get(alt.entity_id).state == "09:00:00"


async def test_ohne_termin_unbekannt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    wartung = {"darf": True, "aufgaben": [{"schluessel": "pack:Filter", "titel": "Filter (Steuerung)", "text": "noch nicht gelesen", "faellig": False,
                                           "vorwarnung": False, "faellig_am": None, "tage_uebrig": None, "erledigen": False}]}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(wartung=wartung, pflegelauf=None))
    termin = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GERAET}_wartung_pack_Filter")
    assert termin is not None and hass.states.get(termin).state == STATE_UNKNOWN


async def test_ohne_wert_unbekannt_getrennt_nicht_verfuegbar(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    wartung = {"darf": True, "aufgaben": [{"schluessel": "oxidizer", "titel": "Oxidizer", "text": "noch nicht vermerkt", "faellig": False,
                                           "vorwarnung": False, "faellig_am": None, "tage_uebrig": None, "erledigen": True}]}
    stand = stand_beispiel(wartung=wartung, wartungspause={"laeuft": False, "minuten": 30, "bis": None}, warm_um={"zeit": None, "text": None, "lang": False})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    register = er.async_get(hass)
    namen = [register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_{k_}") for k_ in ("wartung_oxidizer", "wartungspause_ende", "pflegelauf_ende", "warm_um")]
    assert all(namen) and [hass.states.get(n_).state for n_ in namen] == [STATE_UNKNOWN] * 4
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(**{**{k_: stand["geraete"][GERAET][k_] for k_ in ("wartung", "wartungspause", "warm_um")}, "verbunden": False}))
    await _naechster_abruf(hass)
    assert [hass.states.get(n_).state for n_ in namen] == [STATE_UNAVAILABLE] * 4


async def test_warm_etwa_behaelt_entity_id(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    alt = er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"{GERAET}_warm_um", suggested_object_id="mein_spa_warm_um", config_entry=eintrag)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(warm_um={"zeit": "2026-10-30T18:40:00+01:00", "text": "heute gegen 18:40 Uhr", "lang": False}))
    assert alt.entity_id == "sensor.mein_spa_warm_um" and hass.states.get("sensor.mein_spa_warm_um").state == "2026-10-30T17:40:00+00:00"
    assert hass.states.get("sensor.mein_spa_warm_um").attributes["text"] == "heute gegen 18:40 Uhr"



async def test_abo_unbefristet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(konto={"art": "abo", "bis": "2026-12-10", "hinweis": None, "unbefristet": False}))
    register = er.async_get(hass)
    bis_id = register.async_get_entity_id("sensor", DOMAIN, f"konto_{eintrag.entry_id}_abo_bis")
    assert bis_id is not None and hass.states.get(bis_id).state == "2026-12-10"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(konto={"art": "abo_unbefristet", "bis": None, "hinweis": None, "unbefristet": True}))
    await _naechster_abruf(hass)
    assert hass.states.get("sensor.lotus_konto_abo").state == "abo_unbefristet"
    assert register.async_get_entity_id("sensor", DOMAIN, f"konto_{eintrag.entry_id}_abo_bis") is None and hass.states.get(bis_id) is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"abo_ablauf_{eintrag.entry_id}") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(konto={"art": "abo", "bis": "2027-01-31", "hinweis": None, "unbefristet": False}))
    await _naechster_abruf(hass)
    neu_id = register.async_get_entity_id("sensor", DOMAIN, f"konto_{eintrag.entry_id}_abo_bis")
    assert neu_id is not None and hass.states.get(neu_id).state == "2027-01-31"
    assert _befehle(aioclient_mock) == []


async def test_energie_sonne_netz(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    energie = {"kwh": 200.0, "w": 0, "kosten_heute": 0.9, "geschaetzt": True, "kwh_heute": 4.0, "sonne_heute": 1.0, "netz_heute": 3.0,
               "sonnenanteil_heute": 25.0, "kosten_jahr": 36.12, "sonne_jahr": 80.0}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(energie=energie))
    assert hass.states.get("sensor.mein_spa_sonne_heute_geschatzt").state == "1.0"
    assert hass.states.get("sensor.mein_spa_netz_heute_geschatzt").state == "3.0"
    assert hass.states.get("sensor.mein_spa_sonnenanteil_heute").state == "25.0"
    kosten = hass.states.get("sensor.mein_spa_kosten_dieses_jahr_geschatzt")
    assert kosten.state == "36.12" and kosten.attributes["state_class"] == "total" and kosten.attributes["unit_of_measurement"] == "EUR"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(energie={**energie, "kwh_heute": 0.0, "sonne_heute": 0.0, "netz_heute": 0.0, "sonnenanteil_heute": None}))
    await _naechster_abruf(hass)
    assert hass.states.get("sensor.mein_spa_sonnenanteil_heute").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.mein_spa_sonne_heute_geschatzt").state == "0.0"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(energie={}))
    await _naechster_abruf(hass)
    assert hass.states.get("sensor.mein_spa_kosten_dieses_jahr_geschatzt").state == STATE_UNAVAILABLE


async def test_energie_tage(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    tage = [{"datum": f"2026-10-{17 + i_:02d}", "kwh": 0.0 if i_ == 3 else 6.5, "sonne": 0.0 if i_ == 3 else 4.0, "netz": 0.0 if i_ == 3 else 2.5,
             "kosten": 0.0 if i_ == 3 else 0.87} for i_ in range(14)]
    energie = {"kwh": 200.0, "w": 0, "kosten_heute": 0.9, "geschaetzt": True, "kwh_heute": 6.5, "sonne_heute": 4.0, "netz_heute": 2.5,
               "sonnenanteil_heute": 61.5, "kosten_jahr": 36.12, "sonne_jahr": 80.0, "tage": tage}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(energie=energie))
    heute = hass.states.get("sensor.mein_spa_energie_heute_geschatzt")
    assert heute.attributes["tage"] == tage and len(heute.attributes["tage"]) == 14 and heute.attributes["tage"][3]["kwh"] == 0.0
    assert "tage" not in hass.states.get("sensor.mein_spa_sonne_heute_geschatzt").attributes
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(energie=None))
    await _naechster_abruf(hass)
    assert hass.states.get("sensor.mein_spa_energie_heute_geschatzt").state == STATE_UNAVAILABLE


async def test_zu_oft_nennt_wartezeit(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel())
    aioclient_mock.post(BEFEHL, status=429, json={"ok": False, "fehler": "Zu viele Befehle in kurzer Zeit."}, headers={"Retry-After": "40"})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_licht"}, blocking=True)
    assert fehler.value.translation_key == "zu_oft_warten" and fehler.value.translation_placeholders == {"sekunden": "40"}
    assert hass.states.get("light.mein_spa_licht").state == STATE_OFF


async def test_pack_erinnerung_knopf_erst_nach_dem_lesen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    ungelesen = {"schluessel": "pack:Filter", "titel": "Filter mit Schlauch spülen", "text": "noch nicht gelesen", "faellig": False, "vorwarnung": False,
                 "faellig_am": None, "tage_uebrig": None, "erledigen": False}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(wartung={"darf": True, "aufgaben": [ungelesen]}, pflegelauf=None))
    register = er.async_get(hass)
    knopf = register.async_get_entity_id("button", DOMAIN, f"{GERAET}_wartung_pack_Filter_erledigt")
    assert knopf is not None and hass.states.get(knopf).state == STATE_UNAVAILABLE
    await hass.services.async_call("button", "press", {"entity_id": knopf}, blocking=True)
    assert _befehle(aioclient_mock) == []
    gelesen = {**ungelesen, "text": "in 25 Tagen", "faellig_am": "2026-11-24", "tage_uebrig": 25, "erledigen": True}
    neu_aufgabe = {**gelesen, "schluessel": "eigen:abdeckung", "titel": "Abdeckung pflegen"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(wartung={"darf": True, "aufgaben": [gelesen, neu_aufgabe]}, pflegelauf=None))
    await _naechster_abruf(hass)
    assert hass.states.get(knopf).state != STATE_UNAVAILABLE and _befehle(aioclient_mock) == []
    assert register.async_get_entity_id("button", DOMAIN, f"{GERAET}_wartung_eigen_abdeckung_erledigt") is not None
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await hass.services.async_call("button", "press", {"entity_id": knopf}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "wartung_erledigt", "aufgabe": "pack:Filter"}]
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(wartung={"darf": True, "aufgaben": [ungelesen]}, pflegelauf=None))
    await _naechster_abruf(hass, 16)
    assert hass.states.get(knopf).state == STATE_UNAVAILABLE


C8Z_FIRMA = {
    "zustand": "heizt",
    "modus": {"aktiv": "heizen", "modi": [{"wert": "aus", "text": "Aus"}, {"wert": "heizen", "text": "Heizen"}, {"wert": "kuehlen", "text": "Kühlen"},
                                          {"wert": "beide", "text": "Beides"}], "darf": True},
    "heizstab": {"aktiv": "auto", "modi": [{"wert": "aus", "text": "Aus"}, {"wert": "auto", "text": "Auto"}, {"wert": "immer", "text": "Freigegeben"}],
                 "darf": True},
    "drehzahl": {"aktiv": "smart", "modi": [{"wert": "smart", "text": "Auto"}, {"wert": "niedrig", "text": "Niedrig"}, {"wert": "hoch", "text": "Hoch"}],
                 "darf": True},
    "werte": {"einlass": 30.1, "auslass": 33.4, "spreizung": 3.3, "luft": 6.5, "luefter": 41, "verdichter_hz": 48, "abtauungen_heute": 2,
              "letzte_meldung": "Code 76 „Not Running“ — die Clim8Zone meldet An, der Verdichter steht aber (27.11. 09:30 Uhr)"},
}
C8Z_WERTE_IDS = ("sensor.mein_spa_warmepumpe_wasser_rein", "sensor.mein_spa_warmepumpe_wasser_raus", "sensor.mein_spa_warmepumpe_unterschied",
                 "sensor.mein_spa_luft_an_der_warmepumpe", "sensor.mein_spa_warmepumpe_lufter", "sensor.mein_spa_warmepumpe_verdichter",
                 "sensor.mein_spa_warmepumpe_abtauungen_heute", "sensor.mein_spa_warmepumpe_letzte_meldung")


async def test_c8z_firma(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(clim8zone=json.loads(json.dumps(C8Z_FIRMA))))
    assert hass.states.get("sensor.mein_spa_warmepumpe").state == "heizt"
    assert hass.states.get("sensor.mein_spa_warmepumpe").attributes["options"] == ["heizt", "taut_ab", "pause", "stoerung", "aus", "bereit"]
    modus = hass.states.get("select.mein_spa_modus_warmepumpe")
    assert modus.state == "heizen" and modus.attributes["options"] == ["aus", "heizen", "kuehlen", "beide"]
    assert hass.states.get("select.mein_spa_heizstab").state == "auto"
    assert hass.states.get("select.mein_spa_drehzahl_warmepumpe").attributes["options"] == ["smart", "niedrig", "hoch"]
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not {"sensor.mein_spa_modus_warmepumpe", "sensor.mein_spa_heizstab", "sensor.mein_spa_drehzahl_warmepumpe"} & alle, "⚠ kein Stand neben der Wahl"
    assert float(hass.states.get("sensor.mein_spa_warmepumpe_wasser_rein").state) == 30.1
    assert hass.states.get("sensor.mein_spa_warmepumpe_wasser_rein").attributes["unit_of_measurement"] == "°C"
    assert int(hass.states.get("sensor.mein_spa_warmepumpe_verdichter").state) == 48
    assert hass.states.get("sensor.mein_spa_warmepumpe_verdichter").attributes["unit_of_measurement"] == "Hz"
    assert hass.states.get("sensor.mein_spa_warmepumpe_unterschied").attributes["unit_of_measurement"] == "K"
    assert hass.states.get("sensor.mein_spa_warmepumpe_letzte_meldung").state.startswith("Code 76")
    register = er.async_get(hass)
    assert all(register.async_get(e_).entity_category == EntityCategory.DIAGNOSTIC for e_ in C8Z_WERTE_IDS)
    assert register.async_get("select.mein_spa_heizstab").entity_category == EntityCategory.CONFIG
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_modus_warmepumpe", "option": "heizen"}, blocking=True)
    assert _befehle(aioclient_mock) == [], "⚠ NEGATIV: dieselbe Stellung sendet nichts"
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_modus_warmepumpe", "option": "aus"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_heizstab", "option": "immer"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_drehzahl_warmepumpe", "option": "hoch"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "c8z_modus", "wahl": "aus"}, {"geraet": GERAET, "was": "c8z_heizstab", "wahl": "immer"},
                                        {"geraet": GERAET, "was": "c8z_drehzahl", "wahl": "hoch"}]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_drehzahl_warmepumpe", "option": "turbo"}, blocking=True)


async def test_c8z_kunde(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    c8z = {"zustand": "pause", "modus": {**C8Z_FIRMA["modus"], "darf": False}, "heizstab": {**C8Z_FIRMA["heizstab"], "darf": False},
           "drehzahl": None, "werte": None}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(clim8zone=c8z))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert hass.states.get("sensor.mein_spa_warmepumpe").state == "pause"
    assert not any(e_.startswith("select.") and ("warmepumpe" in e_ or "heizstab" in e_) for e_ in alle), "⚠ ohne darf kein select"
    assert hass.states.get("sensor.mein_spa_modus_warmepumpe").state == "heizen"
    assert hass.states.get("sensor.mein_spa_heizstab").state == "auto"
    assert not set(C8Z_WERTE_IDS) & alle, "⚠ Privatkunde bekommt keine Messwerte"
    assert not any("drehzahl" in e_ for e_ in alle)


async def test_c8z_kunde_mit_abo_messwerte(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    werte = {**C8Z_FIRMA["werte"], "letzte_meldung": "Wärmepumpe macht eine Pause (27.11. um 09:30 Uhr)"}
    c8z = {"zustand": "heizt", "modus": {**C8Z_FIRMA["modus"], "darf": False}, "heizstab": {**C8Z_FIRMA["heizstab"], "darf": False},
           "drehzahl": {**C8Z_FIRMA["drehzahl"], "darf": True}, "werte": werte}
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(clim8zone=json.loads(json.dumps(c8z))))
    assert float(hass.states.get("sensor.mein_spa_warmepumpe_wasser_raus").state) == 33.4
    assert hass.states.get("sensor.mein_spa_warmepumpe_letzte_meldung").state == "Wärmepumpe macht eine Pause (27.11. um 09:30 Uhr)"
    assert "Code" not in hass.states.get("sensor.mein_spa_warmepumpe_letzte_meldung").state
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(clim8zone={**c8z, "werte": dict.fromkeys(werte)}))
    await _naechster_abruf(hass)
    assert all(hass.states.get(e_).state == STATE_UNKNOWN for e_ in C8Z_WERTE_IDS if not e_.endswith("letzte_meldung")), "ohne Wert Unbekannt"
    assert hass.states.get("sensor.mein_spa_warmepumpe_letzte_meldung").state == "Keine Meldung"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(clim8zone={**c8z, "werte": None}))
    await _naechster_abruf(hass, 4)
    assert all(hass.states.get(e_).state == STATE_UNAVAILABLE for e_ in C8Z_WERTE_IDS), "⚠ NEGATIV ohne Recht Nicht verfügbar"


async def test_ohne_c8z_nichts_neues(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(waermepumpe=dict(WP_STAND)))
    eintraege = er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)
    assert not any("c8z" in e_.unique_id for e_ in eintraege)
    assert hass.states.get("select.mein_spa_warmepumpe").state == "heat_saver", "Gecko-Wärmepumpe unverändert"


async def test_nachlegen_ohne_neueinrichtung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(schwimmen={**SCHWIMMEN, "darf": False}))
    assert not any("schwimm" in s_.entity_id for s_ in hass.states.async_all())
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(schwimmen=dict(SCHWIMMEN), clim8zone=json.loads(json.dumps(C8Z_FIRMA))))
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await _naechster_abruf(hass)
    assert hass.states.get("switch.mein_spa_schwimmen").state == "off"
    assert hass.states.get("select.mein_spa_schwimmprogramm").state == "Manuell"
    assert float(hass.states.get("number.mein_spa_schwimmzeit").state) == 20.0
    assert hass.states.get("select.mein_spa_heizstab").state == "auto"
    assert hass.states.get("sensor.mein_spa_warmepumpe").state == "heizt"
    vorher = sorted(e_.unique_id for e_ in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id))
    assert len(vorher) == len(set(vorher))
    await _naechster_abruf(hass)
    assert sorted(e_.unique_id for e_ in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)) == vorher, "⚠ nichts doppelt"


async def test_stand_wird_zum_schalter(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, ohne_recht(stand_beispiel()))
    assert hass.states.get("binary_sensor.mein_spa_pumpe_2").state == STATE_ON
    assert hass.states.get("switch.mein_spa_pumpe_2") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel())
    await _naechster_abruf(hass)
    assert hass.states.get("switch.mein_spa_pumpe_2").state == STATE_ON
    assert hass.states.get("fan.mein_spa_pumpe_1") is not None and hass.states.get("light.mein_spa_licht") is not None
    register = er.async_get(hass)
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_stand_Pumpe 2") is None
    assert hass.states.get("select.mein_spa_heizmodus").state == "Standard"
    assert register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_heizmodus_stand") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=ohne_recht(stand_beispiel()))
    await _naechster_abruf(hass)
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_stand_Pumpe 2") is None
    assert register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_heizmodus_stand") is None
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_stand_Pumpe 2") is None
    assert register.async_get_entity_id("switch", DOMAIN, f"{GERAET}_schalter_Pumpe 2") is not None


async def test_entfallen_aus_dem_register(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    alt_schalter = register.async_get_or_create("switch", DOMAIN, f"{GERAET}_schalter_Pumpe 3", config_entry=eintrag, suggested_object_id="mein_spa_pumpe_3")
    alt_stand = register.async_get_or_create("binary_sensor", DOMAIN, f"{GERAET}_stand_Pumpe 3", config_entry=eintrag, suggested_object_id="mein_spa_pumpe_3_stand")
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(entfallen=["Pumpe 3"]))
    assert register.async_get(alt_schalter.entity_id) is None and register.async_get(alt_stand.entity_id) is None
    assert hass.states.get("switch.mein_spa_pumpe_2").state == STATE_ON and hass.states.get("fan.mein_spa_pumpe_1") is not None


async def test_entfallen_leer_nimmt_nichts(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    fremd = register.async_get_or_create("switch", DOMAIN, f"{GERAET}_schalter_Pumpe 3", config_entry=eintrag, suggested_object_id="mein_spa_pumpe_3")
    await _einrichten(hass, eintrag, aioclient_mock)
    assert register.async_get(fremd.entity_id) is not None
    assert {e_.entity_id for e_ in register.entities.values() if e_.platform == DOMAIN} >= GRUND


async def test_geraet_von_hand_entfernen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    from custom_components.lotus_spa import async_remove_config_entry_device
    await _einrichten(hass, eintrag, aioclient_mock)
    geraete = dr.async_get(hass)
    spa = geraete.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    verwaist = geraete.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, "musterspa/alt")}, name="Altes Spa")
    assert spa is not None and not await async_remove_config_entry_device(hass, eintrag, spa)
    assert await async_remove_config_entry_device(hass, eintrag, verwaist)


def _kommazahlen_null(wert):
    if isinstance(wert, float):
        return None
    if isinstance(wert, dict):
        return {k_: _kommazahlen_null(v_) for k_, v_ in wert.items()}
    if isinstance(wert, list):
        return [_kommazahlen_null(v_) for v_ in wert]
    return wert


async def test_null_statt_nicht_endlich(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                       caplog: pytest.LogCaptureFixture) -> None:
    voll = mit_plan(schwimmen=dict(SCHWIMMEN), clim8zone=json.loads(json.dumps(C8Z_FIRMA)))
    await _einrichten(hass, eintrag, aioclient_mock, _kommazahlen_null(voll))
    assert eintrag.state is ConfigEntryState.LOADED
    fehler = [r_.getMessage() for r_ in caplog.records if r_.levelname in ("ERROR", "CRITICAL")]
    assert fehler == []
    assert hass.states.get("sensor.mein_spa_wassertemperatur").state == STATE_UNKNOWN
    assert hass.states.get("climate.mein_spa").attributes["min_temp"] == 10.0 and hass.states.get("climate.mein_spa").attributes["max_temp"] == 40.0
    await _naechster_abruf(hass)
    assert [r_.getMessage() for r_ in caplog.records if r_.levelname in ("ERROR", "CRITICAL")] == []
