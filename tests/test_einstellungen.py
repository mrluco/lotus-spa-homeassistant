from __future__ import annotations

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import DOMAIN, EINSTELLUNG_FAM, FARBMUSTER, RAUTE

from .conftest import GERAET, mit_plan, stand_beispiel
from .test_farblicht_musik import farblicht
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

FARBWAHL = ["zuletzt", "weiss", "rot", "pink", "blau", "hellblau", "gruen", "orange", "gelb", "programm_farbrad", "programm_party", "programm_lounge", "eigen"]
HELL = ["zuletzt", "10", "20", "30", "40", "50", "60", "70", "80", "90", "100"]


def e(kennung: str, art: str, fam: str, wert, platz: dict | None = None, aus: bool = False, **mehr) -> dict:
    return {"id": kennung, "art": art, "fam": fam, "platz": platz or {}, "wert": wert, "aus": aus, **mehr}


def einstellungen() -> list[dict]:
    zone = {"zone": "Becken"}
    return [
        e("abend_B", "schalter", "abend_zone", True, zone),
        e("abend_B_farbe", "wahl", "abend_zone_farbe", "zuletzt", zone, optionen=FARBWAHL),
        e("abend_B_eigen", "text", "abend_zone_eigen", "", zone, aus=True, muster=FARBMUSTER),
        e("abend_B_hell", "wahl", "abend_zone_hell", "40", zone, optionen=HELL),
        e("abend_ziel", "wahl", "abend_ziel", "licht", optionen=["licht", "farblicht", "beide"]),
        e("wecken_licht", "schalter", "wecken_licht", False),
        e("wecken_licht_tag", "wahl", "wecken_licht_tag", "aus", optionen=["aus", "wie_nachts", "eigen"]),
        e("wecken_licht_dunkel_B", "schalter", "wecken_licht_dunkel_zone", True, zone, aus=True),
        e("wecken_musik", "schalter", "wecken_musik", True, gilt="An · wenn es dunkel ist"),
        e("wecken_musik_dunkel_quelle", "wahl", "wecken_musik_dunkel_quelle", "2 · Jazz24", optionen=["zuletzt", "1 · Radio Paradise", "2 · Jazz24"]),
        e("wecken_musik_dunkel_laut", "wahl", "wecken_musik_dunkel_laut", "zuletzt", optionen=["zuletzt", *[str(n_) for n_ in range(5, 101, 5)]]),
        e("swim_farbe", "schalter", "swim_farbe", False),
        e("swim_B_1", "wahl", "swim_stufe", "blau", {"zone": "Becken", "stufe": "1"}, aus=True, optionen=FARBWAHL[1:9] + ["eigen"]),
        e("klang_balance", "zahl", "klang_balance", -2, min=-7, max=7, schritt=1),
        e("klang_bass", "zahl", "klang_bass", 5, min=0, max=25, schritt=1),
        e("klang_bild", "wahl", "klang_bild", "jazz", optionen=["eben", "rock", "musikhalle", "jazz", "pop", "live", "klassik", "vokal", "arena", "kino"]),
        e("klang_filter", "wahl", "klang_filter", None, optionen=["aus", "hochpass", "tiefpass"]),
        e("nachtruhe", "schalter", "nachtruhe", True),
        e("nachtruhe_von", "zeit", "nachtruhe_von", "22:00"),
        e("nachtruhe_bis", "zeit", "nachtruhe_bis", "07:00"),
        e("nachts_ganz_ruhig", "schalter", "nachts_ganz_ruhig", False),
        e("ruhe_baden", "wahl", "ruhe_baden", "aus", optionen=["aus", "pause", "heizstab"]),
        e("abdeckung", "wahl", "abdeckung", "zu", optionen=["zu", "offen"]),
        e("licht_abschaltung", "wahl", "licht_abschaltung", "0", optionen=["0", "15", "30", "45", "60", "90", "120", "180", "240"]),
        e("licht_bad", "schalter", "licht_bad", True),
        e("handpause", "knopf", "handpause", None),
        e("schwimmpause", "schalter", "schwimmpause", False),
        e("morgen_neu", "schalter", "noch_unbekannt", True),
        e("klang_neu", "drehrad", "klang_bass", 1),
    ]


async def test_einstellungen_anlegen_und_lesen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(einstellungen=einstellungen()))
    assert hass.states.get("switch.mein_spa_abendlicht_becken").state == STATE_ON
    assert hass.states.get("select.mein_spa_abendlicht_becken_farbe").state == "zuletzt"
    assert hass.states.get("select.mein_spa_abendlicht_becken_farbe").attributes["options"] == FARBWAHL
    assert hass.states.get("select.mein_spa_abendlicht_becken_helligkeit").state == "40"
    assert hass.states.get("select.mein_spa_abendlicht_schaltet").state == "licht"
    assert hass.states.get("switch.mein_spa_licht_beim_aufwecken_des_displays").state == STATE_OFF
    assert hass.states.get("switch.mein_spa_musik_beim_aufwecken_des_displays").state == STATE_ON
    assert hass.states.get("switch.mein_spa_musik_beim_aufwecken_des_displays").attributes.get("gilt") == "An · wenn es dunkel ist"
    assert "gilt" not in hass.states.get("switch.mein_spa_licht_beim_aufwecken_des_displays").attributes and "gilt" not in hass.states.get("switch.mein_spa_nachtruhe").attributes
    assert hass.states.get("select.mein_spa_musik_bei_dunkelheit_quelle").state == "2 · Jazz24"
    balance = hass.states.get("number.mein_spa_balance")
    assert balance.state == "-2.0" and balance.attributes["min"] == -7 and balance.attributes["max"] == 7 and balance.attributes["step"] == 1
    assert hass.states.get("number.mein_spa_bass").state == "5.0" and hass.states.get("number.mein_spa_bass").attributes["max"] == 25
    assert hass.states.get("select.mein_spa_klangbild").state == "jazz" and hass.states.get("select.mein_spa_klangfilter").state == "unknown"
    assert hass.states.get("switch.mein_spa_nachtruhe").state == STATE_ON and hass.states.get("switch.mein_spa_nachts_ganz_ruhig").state == STATE_OFF
    assert hass.states.get("time.mein_spa_nachtruhe_beginn").state == "22:00:00" and hass.states.get("time.mein_spa_nachtruhe_ende").state == "07:00:00"
    assert hass.states.get("select.mein_spa_abdeckung").state == "zu" and hass.states.get("select.mein_spa_selbstabschaltung_licht").state == "0"
    assert hass.states.get("button.mein_spa_zuruck_zur_automatik") is not None
    register = er.async_get(hass)
    for kennung, plattform in (("abend_B_eigen", "text"), ("wecken_licht_dunkel_B", "switch"), ("swim_B_1", "select")):
        eintrag_reg = register.async_get(register.async_get_entity_id(plattform, DOMAIN, f"{GERAET}_einstellung_{kennung}"))
        assert eintrag_reg.disabled_by is er.RegistryEntryDisabler.INTEGRATION and hass.states.get(eintrag_reg.entity_id) is None, kennung
    for kennung, plattform in (("abend_B", "switch"), ("klang_bass", "number"), ("nachtruhe_von", "time"), ("handpause", "button")):
        eintrag_reg = register.async_get(register.async_get_entity_id(plattform, DOMAIN, f"{GERAET}_einstellung_{kennung}"))
        assert eintrag_reg.disabled_by is None and eintrag_reg.entity_category == "config", kennung
    assert register.async_get_entity_id("switch", DOMAIN, f"{GERAET}_einstellung_morgen_neu") is None
    assert not [x_ for x_ in er.async_entries_for_config_entry(register, eintrag.entry_id) if x_.unique_id.endswith("klang_neu")]
    assert all(fam_ == fam_.lower() for familien in EINSTELLUNG_FAM.values() for fam_ in familien)


async def test_einstellungen_schreiben(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(einstellungen=einstellungen()))
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_abendlicht_becken"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_abendlicht_becken_farbe", "option": "programm_lounge"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_abendlicht_becken_helligkeit", "option": "zuletzt"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_musik_bei_dunkelheit_quelle", "option": "1 · Radio Paradise"}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_bass", "value": 9}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_balance", "value": -2}, blocking=True)
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_nachtruhe_beginn", "time": "23:15"}, blocking=True)
    await hass.services.async_call("time", "set_value", {"entity_id": "time.mein_spa_nachtruhe_ende", "time": "07:00"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_abdeckung", "option": "offen"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_abdeckung", "option": "offen"}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": "button.mein_spa_zuruck_zur_automatik"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "einstellung", "id": "abend_B", "wert": False},
        {"geraet": GERAET, "was": "einstellung", "id": "abend_B_farbe", "wert": "programm_lounge"},
        {"geraet": GERAET, "was": "einstellung", "id": "abend_B_hell", "wert": "zuletzt"},
        {"geraet": GERAET, "was": "einstellung", "id": "wecken_musik_dunkel_quelle", "wert": "1 · Radio Paradise"},
        {"geraet": GERAET, "was": "einstellung", "id": "klang_bass", "wert": 9},
        {"geraet": GERAET, "was": "einstellung", "id": "nachtruhe_von", "wert": "23:15"},
        {"geraet": GERAET, "was": "einstellung", "id": "abdeckung", "wert": "offen"},
        {"geraet": GERAET, "was": "einstellung", "id": "handpause", "wert": None},
    ]
    assert hass.states.get("switch.mein_spa_abendlicht_becken").state == STATE_OFF and hass.states.get("select.mein_spa_abdeckung").state == "offen"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_abdeckung", "option": "halb"}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 8


async def test_eigene_farbe_als_text(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(einstellungen=einstellungen()))
    register = er.async_get(hass)
    for kennung, plattform in (("abend_B_eigen", "text"), ("swim_B_1", "select")):
        register.async_update_entity(register.async_get_entity_id(plattform, DOMAIN, f"{GERAET}_einstellung_{kennung}"), disabled_by=None)
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    text = hass.states.get("text.mein_spa_abendlicht_becken_eigene_farbe")
    assert text.state == "" and text.attributes["pattern"] == FARBMUSTER
    await hass.services.async_call("text", "set_value", {"entity_id": "text.mein_spa_abendlicht_becken_eigene_farbe", "value": "0A141E"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "einstellung", "id": "abend_B_eigen", "wert": RAUTE + "0a141e"}]
    with pytest.raises((ServiceValidationError, ValueError)):
        await hass.services.async_call("text", "set_value", {"entity_id": "text.mein_spa_abendlicht_becken_eigene_farbe", "value": "blau"}, blocking=True)
    await hass.services.async_call("text", "set_value", {"entity_id": "text.mein_spa_abendlicht_becken_eigene_farbe", "value": ""}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 1
    assert hass.states.get("select.mein_spa_schwimmfarbe_becken_stufe_1").state == "blau"


async def test_einstellung_abgelehnt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(STAND, json=stand_beispiel(einstellungen=einstellungen()))
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": "Diesen Wert gibt es hier nicht."})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as fehler:
        await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_bass", "value": 20}, blocking=True)
    assert fehler.value.translation_key == "abgelehnt" and hass.states.get("number.mein_spa_bass").state == "5.0"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(einstellungen=einstellungen()))
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": "Diese Einstellung gibt es hier nicht."})
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_nachtruhe"}, blocking=True)
    assert fehler.value.translation_key == "kein_recht" and hass.states.get("switch.mein_spa_nachtruhe").state == STATE_ON


async def test_einstellung_faellt_weg_und_kommt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(einstellungen=[x_ for x_ in einstellungen() if x_["id"] != "schwimmpause"]))
    assert hass.states.get("switch.mein_spa_schwimmpause") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(einstellungen=einstellungen()))
    await _naechster_abruf(hass)
    assert hass.states.get("switch.mein_spa_schwimmpause").state == STATE_OFF
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(einstellungen=[x_ for x_ in einstellungen() if x_["id"] not in ("schwimmpause", "handpause")]))
    await _naechster_abruf(hass)
    assert hass.states.get("switch.mein_spa_schwimmpause").state == STATE_UNAVAILABLE and hass.states.get("button.mein_spa_zuruck_zur_automatik").state == STATE_UNAVAILABLE
    assert hass.states.get("switch.mein_spa_nachtruhe").state == STATE_ON


async def test_alter_server_ohne_einstellungen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, caplog: pytest.LogCaptureFixture) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, mit_plan(farblicht=farblicht(), wartungspause={"laeuft": False, "minuten": 30, "bis": None}))
    register = er.async_get(hass)
    eigene = [x_ for x_ in er.async_entries_for_config_entry(register, eintrag.entry_id)]
    assert not [x_ for x_ in eigene if "_einstellung_" in x_.unique_id or x_.domain == "text"]
    assert hass.states.get("sensor.mein_spa_hinweise") is None and hass.states.get("binary_sensor.mein_spa_intensivfilterung") is None
    assert hass.states.get("select.mein_spa_dauer_der_wartungspause") is None and hass.states.get("sensor.mein_spa_einmalige_badezeiten") is None
    assert hass.states.get("binary_sensor.mein_spa_farblicht_storung").state == STATE_OFF
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "rgb_color": [250, 10, 20]}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "wartungspause", "an": True},
                                        {"geraet": GERAET, "was": "farblicht", "art": "farbe", "zone": "C", "wert": 1}]
    assert not [r_ for r_ in caplog.records if r_.levelname in ("ERROR", "CRITICAL") or (r_.levelname == "WARNING" and "lotus_spa" in r_.name)]


async def test_freie_farbe_und_zuenden(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    fl = farblicht(frei=True)
    fl["zonen"][2]["hell_zuletzt"] = 61
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=fl))
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "rgb_color": [250, 10, 20]}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "rgb_color": [255, 0, 0]}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "brightness": 128}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "rgb_color": [1, 2, 3]}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "rgb_color": [0, 255, 0], "brightness": 255}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "brightness": 60}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "effect": "Party"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "B", "wert": [250, 10, 20]},
        {"geraet": GERAET, "was": "farblicht", "art": "farbe", "zone": "B", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "B", "wert": 48},
        {"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "C", "wert": [1, 2, 3]},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "C", "wert": 61},
        {"geraet": GERAET, "was": "farblicht", "art": "farbe", "zone": "C", "wert": 4},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "C", "wert": 100},
        {"geraet": GERAET, "was": "farblicht", "art": "zone_an", "zone": "C", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "C", "wert": 22},
        {"geraet": GERAET, "was": "farblicht", "art": "programm", "zone": "C", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "C", "wert": 61},
        {"geraet": GERAET, "was": "farblicht", "art": "zone_an", "zone": "C", "wert": 1},
    ]


async def test_freie_farbe_mit_helligkeit(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    fl = farblicht(frei=True, frei_hell=True)
    fl["zonen"][2]["hell_zuletzt"] = 61
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=fl))
    for zone, werte in (("becken", {"rgb_color": [200, 100, 50]}), ("becken", {"rgb_color": [200, 100, 50], "brightness": 128}),
                        ("becken", {"rgb_color": [255, 0, 0], "brightness": 128}), ("becken", {"brightness": 255}), ("becken", {"effect": "Party"})):
        await hass.services.async_call("light", "turn_on", {"entity_id": f"light.mein_spa_farblicht_{zone}", **werte}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "B", "wert": [200, 100, 50]},
        {"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "B", "wert": [200, 100, 50], "hell": 48},
        {"geraet": GERAET, "was": "farblicht", "art": "farbe", "zone": "B", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "B", "wert": 48},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "B", "wert": 100},
        {"geraet": GERAET, "was": "farblicht", "art": "programm", "zone": "B", "wert": 1},
    ]


async def test_freie_farbe_zuendet_mit_einem_befehl(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    fl = farblicht(frei=True, frei_hell=True)
    fl["zonen"][2]["hell_zuletzt"] = 61
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=fl))
    assert hass.states.get("light.mein_spa_farblicht_zone_c").state == STATE_OFF
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "rgb_color": [1, 2, 3]}, blocking=True)
    assert hass.states.get("light.mein_spa_farblicht_zone_c").state == STATE_ON
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c", "rgb_color": [1, 2, 3], "brightness": 60}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "C", "wert": [1, 2, 3]},
                                        {"geraet": GERAET, "was": "farblicht", "art": "farbe_rgb", "zone": "C", "wert": [1, 2, 3], "hell": 22}]


async def test_anzeigen(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    fl = farblicht(stoerung=True, frei=True)
    fl["zonen"][0]["funktion"] = "Wassertemperatur"
    hinweise = [{"art": "bedienfeld", "text": "Einstellungen zurückgesetzt (Code 21)"}, {"art": "erinnerung", "text": "Erinnerung: Filter reinigen"},
                {"art": "fremd", "text": "wird nicht gezeigt"}, {"art": "ruhe", "text": ""}]
    stand = stand_beispiel(farblicht=fl, hinweise=hinweise, intensiv={"laeuft": False, "wartet": True, "text": "beginnt um 23:00 Uhr", "stunden": 8, "tage": 2},
                           einmal_baden={"liste": [{"id": "2026-12-26T18:00", "tag": "2026-12-26", "von": "18:00", "bis": "20:00", "temp": 38.0}], "max": 6})
    stand["geraete"][GERAET]["zustaende"].append({"titel": "Frostrisiko", "name": "Frostrisiko", "text": "gering", "an": True})
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    assert hass.states.get("binary_sensor.mein_spa_farblicht_storung").state == STATE_ON
    h = hass.states.get("sensor.mein_spa_hinweise")
    assert h.state == "2" and h.attributes["hinweise"] == hinweise[:2]
    assert hass.states.get("binary_sensor.mein_spa_meldung").state == STATE_OFF
    i = hass.states.get("binary_sensor.mein_spa_intensivfilterung")
    assert i.state == STATE_OFF and i.attributes["vorgemerkt"] is True and i.attributes["text"] == "beginnt um 23:00 Uhr"
    b = hass.states.get("sensor.mein_spa_einmalige_badezeiten")
    assert b.state == "1" and b.attributes["eintraege"] == [{"tag": "2026-12-26", "von": "18:00", "bis": "20:00", "temp": 38.0}]
    assert hass.states.get("sensor.mein_spa_farblicht_zone_a_anzeige").state == "Wassertemperatur" and hass.states.get("light.mein_spa_farblicht_zone_a") is None
    assert hass.states.get("sensor.mein_spa_frostrisiko").state == "gering"


async def test_wartungspause_dauer(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(wartungspause={"laeuft": False, "minuten": 30, "wahl": [15, 30, 60, 120], "bis": None}))
    dauer = hass.states.get("select.mein_spa_dauer_der_wartungspause")
    assert dauer.state == "30" and dauer.attributes["options"] == ["15", "30", "60", "120"]
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_dauer_der_wartungspause", "option": "120"}, blocking=True)
    assert hass.states.get("select.mein_spa_dauer_der_wartungspause").state == "120"
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_wartungspause"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "wartungspause", "an": True}, {"geraet": GERAET, "was": "wartungspause", "an": True, "minuten": 120},
                                        {"geraet": GERAET, "was": "wartungspause", "an": False}]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_dauer_der_wartungspause", "option": "45"}, blocking=True)
