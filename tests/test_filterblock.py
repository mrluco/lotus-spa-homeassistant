from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import DOMAIN, VERSION

from .conftest import GERAET, mit_plan, stand_beispiel
from .test_farblicht_musik import musik
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

UM = "2026-12-27T14:00"


def _geraet(hass: HomeAssistant, eintrag: MockConfigEntry) -> str:
    return dr.async_get(hass).async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id).id


def _plan(*zeiten: tuple[str, str], vorgemerkt: tuple[int, ...] = (), anlegen: bool | None = True, darf: bool = True, grund: str | None = None) -> dict:
    bloecke = [{"id": f"wc:1:{n_}:0:6", "von": v_, "bis": b_, "tage": "", **({"vorgemerkt": True} if n_ in vorgemerkt else {})} for n_, (v_, b_) in enumerate(zeiten)]
    neu = {} if anlegen is None else {"anlegen": anlegen, "vorgemerkt": {"um": UM} if vorgemerkt else None}
    return {"bloecke": bloecke, "darf": darf, "grund": grund, **neu}


async def _neu(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stand: dict, status: int = 200, antwort: dict | None = None) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand)
    aioclient_mock.post(BEFEHL, status=status, json=antwort or {"ok": True})
    await _naechster_abruf(hass)


async def test_dienste_filterzeit_angemeldet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.has_service(DOMAIN, "filterzeit_anlegen") and hass.services.has_service(DOMAIN, "filterzeit_entfernen")
    assert VERSION == "0.6.0"


async def test_filterzeit_anlegen_und_entfernen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), ("20:00", "22:00"))))
    g = _geraet(hass, eintrag)
    await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "14:00", "ende": "15:30"}, blocking=True)
    await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "22:00:00", "ende": "00:00:00"}, blocking=True)
    await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, "nummer": 2}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "filterzeit_neu", "von": "14:00", "bis": "15:30"},
        {"geraet": GERAET, "was": "filterzeit_neu", "von": "22:00", "bis": "24:00"},
        {"geraet": GERAET, "was": "filterzeit_weg", "id": "wc:1:1:0:6"},
    ]
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, "nummer": 3}, blocking=True)
    assert fehler.value.translation_key == "filterzeit_unbekannt" and fehler.value.translation_placeholders == {"anzahl": "2"}
    for falsch in ({"nummer": 0}, {"nummer": 9}, {}):
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, **falsch}, blocking=True)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "14:00"}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 3, "⚠ NEGATIV: unbekannte Nummer und unvollständige Angaben senden nichts"


async def test_filterzeit_ohne_anlegen_kein_befehl(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), anlegen=None)))
    g = _geraet(hass, eintrag)
    for dienst, daten in (("filterzeit_anlegen", {"beginn": "14:00", "ende": "15:00"}), ("filterzeit_entfernen", {"nummer": 1})):
        with pytest.raises(ServiceValidationError) as fehler:
            await hass.services.async_call(DOMAIN, dienst, {"device_id": g, **daten}, blocking=True)
        assert fehler.value.translation_key == "filterzeit_nur_app", "alter Server oder Steuerung ohne Anlegen"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), anlegen=False, darf=False, grund="Solar führt — Lotus legt die Filterzeiten.")))
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "14:00", "ende": "15:00"}, blocking=True)
    assert fehler.value.translation_key == "abgelehnt" and fehler.value.translation_placeholders == {"grund": "Solar führt — Lotus legt die Filterzeiten."}
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=None))
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, "nummer": 1}, blocking=True)
    assert fehler.value.translation_key == "filterzeit_nur_app" and not _befehle(aioclient_mock), "⚠ NEGATIV: ohne `anlegen` nie ein Befehl"


async def test_filterzeit_vorgemerkt_als_attribut(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), ("14:00", "15:30"), vorgemerkt=(1,))))
    alt, neu = hass.states.get("time.mein_spa_filterzeit_1_beginn"), hass.states.get("time.mein_spa_filterzeit_2_beginn")
    assert alt.state == "08:00:00" and alt.attributes["vorgemerkt"] is False and "gilt_ab" not in alt.attributes
    assert neu.state == "14:00:00" and neu.attributes["vorgemerkt"] is True and neu.attributes["gilt_ab"] == UM
    assert hass.states.get("time.mein_spa_filterzeit_2_ende").attributes["vorgemerkt"] is True
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), ("14:00", "15:30"))))
    neu = hass.states.get("time.mein_spa_filterzeit_2_beginn")
    assert neu.attributes["vorgemerkt"] is False and "gilt_ab" not in neu.attributes, "nach dem Blockbeginn steht der Block ohne Vormerkung"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), anlegen=None)))
    assert "vorgemerkt" not in hass.states.get("time.mein_spa_filterzeit_1_beginn").attributes, "⚠ NEGATIV: alter Server, kein Attribut"
    alt_vm = _plan(("08:00", "12:00"), anlegen=None)
    alt_vm["bloecke"][0]["vorgemerkt"] = True
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=alt_vm))
    a = hass.states.get("time.mein_spa_filterzeit_1_beginn").attributes
    assert a["vorgemerkt"] is True and "gilt_ab" not in a, "eine vorgemerkte Zeitänderung ohne Termin im Stand"


async def test_filterblock_erscheint_und_verschwindet(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"))))
    register = er.async_get(hass)
    assert hass.states.get("time.mein_spa_filterzeit_1_beginn").state == "08:00:00" and hass.states.get("time.mein_spa_filterzeit_2_beginn") is None
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), ("14:00", "15:30"), vorgemerkt=(1,))))
    assert hass.states.get("time.mein_spa_filterzeit_2_beginn").state == "14:00:00", "der vorgemerkte Block erscheint ohne Neuladen"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan()))
    assert hass.states.get("time.mein_spa_filterzeit_1_beginn") is None and hass.states.get("time.mein_spa_filterzeit_2_ende") is None
    assert not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_0_von") and not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_bis"), \
        "leerer Plan mit `anlegen`: der letzte Block verschwindet aus dem Register"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("06:00", "07:00"), vorgemerkt=(0,))))
    erster = hass.states.get("time.mein_spa_filterzeit_1_beginn")
    assert erster.state == "06:00:00" and erster.attributes["vorgemerkt"] is True, "der erste Block auf einem leeren Plan erscheint ohne Neuladen"
    g = _geraet(hass, eintrag)
    await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, "nummer": 1}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "filterzeit_weg", "id": "wc:1:0:0:6"}], "ein vorgemerkter Block lässt sich über die Gegenaktion entfernen"


async def test_filterblock_alter_server_leere_liste_bleibt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), ("20:00", "22:00"), anlegen=None)))
    register = er.async_get(hass)
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(anlegen=None)))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_0_von") and register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_bis"), \
        "⚠ NEGATIV: ohne `anlegen` ist eine leere Liste kein Stand, nichts verschwindet"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(("08:00", "12:00"), anlegen=None)))
    assert hass.states.get("time.mein_spa_filterzeit_1_beginn").state == "08:00:00" and not register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_1_von"), \
        "⚠ NEGATIV: eine kürzere, nicht leere Liste räumt wie bisher ab"
    await _neu(hass, aioclient_mock, mit_plan(filterzeiten=_plan(anlegen=True), verbunden=False))
    assert register.async_get_entity_id("time", DOMAIN, f"{GERAET}_filterzeit_0_von"), "⚠ NEGATIV: getrennt verschwindet auch mit `anlegen` nichts"


async def test_ablehnung_409_mit_grund_zeigt_den_satz(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    satz = "Für die Filterzeiten ist schon eine Umstellung zum nächsten Blockbeginn vorgemerkt. Bitte danach noch einmal."
    aioclient_mock.get(STAND, json=mit_plan(filterzeiten=_plan(("08:00", "12:00")), musik=musik()))
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": satz, "grund": True})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    g = _geraet(hass, eintrag)
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call(DOMAIN, "filterzeit_entfernen", {"device_id": g, "nummer": 1}, blocking=True)
    assert fehler.value.translation_key == "abgelehnt" and fehler.value.translation_placeholders == {"grund": satz}
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_filterzeit_1_beginn", "time": "09:00"}, blocking=True)
    assert fehler.value.translation_key == "abgelehnt" and fehler.value.translation_placeholders == {"grund": satz}, "auch an einer Entität steht der Satz des Servers"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("media_player", "turn_off", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    assert hass.states.get("media_player.mein_spa_musik").state != "off", "⚠ NEGATIV: abgelehnt mit Grund setzt keine Erwartung"
    for antwort, schluessel in (({"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."}, "kein_recht"), ({"ok": False, "fehler": satz, "grund": False}, "kein_recht"),
                                ({"ok": False, "fehler": "", "grund": True}, "kein_recht"), ({"ok": False, "grund": True}, "kein_recht")):
        aioclient_mock.clear_requests()
        aioclient_mock.get(STAND, json=mit_plan(filterzeiten=_plan(("08:00", "12:00")), musik=musik()))
        aioclient_mock.post(BEFEHL, status=409, json=antwort)
        with pytest.raises(HomeAssistantError) as fehler:
            await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "14:00", "ende": "15:00"}, blocking=True)
        assert fehler.value.translation_key == schluessel, f"⚠ NEGATIV: 409 ohne Kennzeichen oder ohne Satz bleibt „nicht freigeschaltet“ ({antwort})"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=mit_plan(filterzeiten=_plan(("08:00", "12:00"))))
    aioclient_mock.post(BEFEHL, status=402, json={"ok": False, "fehler": "Abo nötig.", "grund": True})
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call(DOMAIN, "filterzeit_anlegen", {"device_id": g, "beginn": "14:00", "ende": "15:00"}, blocking=True)
    assert fehler.value.translation_key == "abo_noetig", "⚠ NEGATIV: fehlendes Abo behält seinen Satz"


async def test_kopf_sprache(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel())
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
    rufe = [c_ for c_ in aioclient_mock.mock_calls if str(c_[1]) in (STAND, BEFEHL)]
    assert len(rufe) >= 2 and any(c_[0] == "POST" for c_ in rufe)
    assert all((c_[3] or {}).get("Accept-Language") == "de" and (c_[3] or {}).get("X-Lotus-Integration") == VERSION for c_ in rufe), "Sprache und Fassung bei jedem Abruf und Befehl"


async def test_kopf_sprache_englisch(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    hass.config.language = "en"
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel())
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
    rufe = [c_ for c_ in aioclient_mock.mock_calls if str(c_[1]) in (STAND, BEFEHL)]
    assert rufe and all((c_[3] or {}).get("Accept-Language") == "en" and (c_[3] or {}).get("X-Lotus-Integration") == VERSION for c_ in rufe)


def test_api_ohne_sprache_ohne_kopf() -> None:
    from custom_components.lotus_spa.api import LotusApi

    assert LotusApi(None, "0.6.0")._kopf == {"X-Lotus-Integration": "0.6.0"} and LotusApi(None)._kopf == {}, "⚠ NEGATIV: ohne Sprache kein Kopf"
    assert LotusApi(None, "0.6.0", "en-GB")._kopf == {"X-Lotus-Integration": "0.6.0", "Accept-Language": "en-GB"}
