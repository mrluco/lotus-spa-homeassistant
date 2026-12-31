from __future__ import annotations

import copy

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import DOMAIN

from .conftest import GERAET, stand_beispiel
from .test_init import BEFEHL, STAND, _einrichten, _naechster_abruf

FREI_DE = {"meldungen": ["Bitte den Filter reinigen."], "zustand": "läuft bis 12:00 Uhr", "hinweis": "Die Wärmepumpe taut kurz ab und heizt danach weiter."}
FREI_EN = {"meldungen": ["Please clean the filter."], "zustand": "running until 12:00", "hinweis": "The heat pump is defrosting briefly and will then continue heating."}


def _stand(frei: dict) -> dict:
    stand = stand_beispiel()
    g = stand["geraete"][GERAET]
    g["meldungen"] = list(frei["meldungen"])
    g["zustaende"] = [dict(z_, text=frei["zustand"]) if z_["titel"] == "Solarenergie" else z_ for z_ in g["zustaende"]]
    g["hinweise"] = [{"art": "hinweis", "text": frei["hinweis"]}]
    return stand


def _kennungen(hass: HomeAssistant, eintrag: MockConfigEntry) -> dict[str, str]:
    return {e_.unique_id: e_.entity_id for e_ in er.async_entries_for_config_entry(er.async_get(hass), eintrag.entry_id)}


@pytest.mark.parametrize("frei", [FREI_DE, FREI_EN], ids=["deutsch", "englisch"])
async def test_freie_texte_wie_geliefert(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, frei: dict) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, _stand(frei))
    register = er.async_get(hass)
    assert hass.states.get(register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_meldungstext")).state == frei["meldungen"][0]
    assert hass.states.get(register.async_get_entity_id("binary_sensor", DOMAIN, f"{GERAET}_meldung")).attributes["meldungen"] == frei["meldungen"]
    hinweise = register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_hinweise")
    assert hinweise is not None and hass.states.get(hinweise).attributes["hinweise"] == [{"art": "hinweis", "text": frei["hinweis"]}]
    texte = [e_ for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id) if e_.unique_id.startswith(f"{GERAET}_text_")]
    assert texte
    for e_ in texte:
        if e_.disabled_by is not None:
            register.async_update_entity(e_.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert frei["zustand"] in [hass.states.get(e_.entity_id).state for e_ in texte if hass.states.get(e_.entity_id) is not None]


@pytest.mark.parametrize("frei", [FREI_DE, FREI_EN], ids=["deutsch", "englisch"])
async def test_kennungen_und_wahlwerte_bleiben(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, frei: dict) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel())
    vorher = _kennungen(hass, eintrag)
    heizmodus = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{GERAET}_heizmodus")
    wahl = hass.states.get(heizmodus).attributes["options"]
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=_stand(frei))
    await _naechster_abruf(hass)
    assert vorher.items() <= _kennungen(hass, eintrag).items()
    assert hass.states.get(heizmodus).attributes["options"] == wahl == ["Standard", "Energiesparen"]
    assert hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GERAET}_meldungstext")).state == frei["meldungen"][0]


@pytest.mark.parametrize(("sprache", "satz"), [("de", "Musik ist aus. Erst einschalten."), ("en", "Music is off. Switch it on first.")], ids=["deutsch", "englisch"])
async def test_grund_eines_abgelehnten_befehls(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, sprache: str, satz: str) -> None:
    hass.config.language = sprache
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel())
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=copy.deepcopy(stand_beispiel()))
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": satz, "grund": True})
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("select", "select_option", {"entity_id": er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{GERAET}_heizmodus"), "option": "Energiesparen"}, blocking=True)
    assert satz in str(fehler.value)
    assert aioclient_mock.mock_calls[-1][3].get("Accept-Language") == sprache
