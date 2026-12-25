from __future__ import annotations

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import DOMAIN

from .conftest import GERAET, stand_beispiel
from .test_einstellungen import einstellungen
from .test_farblicht_musik import farblicht, musik
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

CODE21 = "Einstellungen zurückgesetzt (Code 21)"
MUSIK_AUS = "Musik ist aus. Erst einschalten."


async def test_meldung_bei_code_21(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(meldungen=[CODE21], hinweise=[{"art": "bedienfeld", "text": CODE21}], einstellungen=[]))
    assert hass.states.get("binary_sensor.mein_spa_meldung").state == STATE_ON
    assert hass.states.get("binary_sensor.mein_spa_meldung").attributes["meldungen"] == [CODE21]
    assert hass.states.get("sensor.mein_spa_meldungstext").state == CODE21
    assert hass.states.get("sensor.mein_spa_hinweise").state == "1"
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(meldungen=[], hinweise=[{"art": "erinnerung", "text": "Erinnerung: Filter reinigen"}, {"art": "hinweis", "text": "Wartung steht an"}], einstellungen=[]))
    await _naechster_abruf(hass)
    assert hass.states.get("binary_sensor.mein_spa_meldung").state == STATE_OFF
    assert hass.states.get("sensor.mein_spa_meldungstext").state != CODE21
    assert hass.states.get("sensor.mein_spa_hinweise").state == "2"


async def test_musik_aus_meldet_den_grund(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(an=False), einstellungen=einstellungen()))
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(an=False), einstellungen=einstellungen()))
    aioclient_mock.post(BEFEHL, status=400, json={"ok": False, "fehler": MUSIK_AUS, "aus": True})
    vorher = hass.states.get("media_player.mein_spa_musik")
    for dienst, daten in (("volume_set", {"volume_level": 0.75}), ("volume_up", {}), ("volume_down", {}), ("volume_mute", {"is_volume_muted": True})):
        with pytest.raises(HomeAssistantError) as fehler:
            await hass.services.async_call("media_player", dienst, {"entity_id": "media_player.mein_spa_musik", **daten}, blocking=True)
        assert MUSIK_AUS in str(fehler.value) or fehler.value.translation_placeholders == {"grund": MUSIK_AUS}
    with pytest.raises(HomeAssistantError) as fehler:
        await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_bass", "value": 9}, blocking=True)
    assert fehler.value.translation_placeholders == {"grund": MUSIK_AUS}
    nachher = hass.states.get("media_player.mein_spa_musik")
    assert nachher.state == vorher.state and nachher.attributes.get("volume_level") == vorher.attributes.get("volume_level")
    assert hass.states.get("number.mein_spa_bass").state == "5.0"
    assert len(_befehle(aioclient_mock)) == 5


async def test_musik_an_unveraendert(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), einstellungen=einstellungen()))
    await hass.services.async_call("media_player", "volume_set", {"entity_id": "media_player.mein_spa_musik", "volume_level": 0.75}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_bass", "value": 9}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "musik", "art": "lautstaerke", "wert": 18}, {"geraet": GERAET, "was": "einstellung", "id": "klang_bass", "wert": 9}]


async def test_schalter_farblicht_name_und_kennung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=farblicht()))
    register = er.async_get(hass)
    assert register.async_get_entity_id("switch", DOMAIN, f"{GERAET}_farblicht_alle") == "switch.mein_spa_farblicht"
    assert hass.states.get("switch.mein_spa_farblicht").attributes["friendly_name"] == "Mein Spa Farblicht"


async def test_schalter_farblicht_alte_kennung_bleibt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    register = er.async_get(hass)
    register.async_get_or_create("switch", DOMAIN, f"{GERAET}_farblicht_alle", config_entry=eintrag, suggested_object_id="mein_spa_farblicht_alle_zonen")
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=farblicht()))
    assert register.async_get_entity_id("switch", DOMAIN, f"{GERAET}_farblicht_alle") == "switch.mein_spa_farblicht_alle_zonen"
    assert hass.states.get("switch.mein_spa_farblicht_alle_zonen").state == STATE_ON and hass.states.get("switch.mein_spa_farblicht") is None
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_farblicht_alle_zonen"}, blocking=True)
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "farblicht", "art": "alle", "zone": "", "wert": 0}]


async def test_zone_einschalten_ohne_widerspruch(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=farblicht()))
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c"}, blocking=True)
    c = hass.states.get("light.mein_spa_farblicht_zone_c")
    assert c.state == STATE_ON and c.attributes.get("rgb_color") is None and c.attributes.get("brightness") is None
    assert c.attributes["text"] == "" and c.attributes["stufe_prozent"] is None and c.attributes.get("effect") is None
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.mein_spa_farblicht_becken"}, blocking=True)
    b = hass.states.get("light.mein_spa_farblicht_becken")
    assert b.state == STATE_OFF and b.attributes["text"] == ""
    fl = farblicht()
    fl["zonen"][2].update(aus=False, helligkeit=100, rgb=[248, 252, 248], farbe=0, modus=4, text="Weiß, 100 %")
    fl["zonen"][1].update(aus=True, helligkeit=0, rgb=[0, 0, 0], text="Aus")
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=stand_beispiel(farblicht=fl))
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await _naechster_abruf(hass)
    c = hass.states.get("light.mein_spa_farblicht_zone_c")
    assert c.state == STATE_ON and c.attributes["rgb_color"] == (248, 252, 248) and c.attributes["brightness"] == 255 and c.attributes["text"] == "Weiß, 100 %"
    assert hass.states.get("light.mein_spa_farblicht_becken").state == STATE_OFF and hass.states.get("light.mein_spa_farblicht_becken").attributes["text"] == "Aus"


BOX = {"id": "0123456789abcdef", "verbunden": True, "empfang": "gut", "rssi": -67, "ssid": "Musternetz", "firmware": None, "seit": None}


async def test_kundenkonto_ohne_signal(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, monkeypatch: pytest.MonkeyPatch) -> None:
    from custom_components.lotus_spa import aufraeumen

    stand = stand_beispiel(box=dict(BOX))
    stand["geraete_liste"] = [GERAET]
    await _einrichten(hass, eintrag, aioclient_mock, stand)
    register = er.async_get(hass)
    signal = register.async_get_entity_id("sensor", DOMAIN, f"{GERAET}_box_signal")
    assert signal and register.async_get(signal).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    register.async_update_entity(signal, disabled_by=None)
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(signal).state == "-67"
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    ohne = stand_beispiel(box={**BOX, "rssi": None})
    ohne["geraete_liste"] = [GERAET]
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, json=ohne)
    aioclient_mock.post(BEFEHL, json={"ok": True})
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(signal) is None or hass.states.get(signal).attributes.get("restored")
    assert hass.states.get("sensor.lotus_box_wlan_empfang").state == "gut"
    assert hass.states.get("sensor.lotus_box_wlan").state == "Musternetz"
    assert hass.states.get("binary_sensor.lotus_box_verbindung").state == STATE_ON
    monkeypatch.setattr(aufraeumen, "ALTER_S", 0.0)
    tot, verwaist = aufraeumen.kandidaten(hass, eintrag, eintrag.runtime_data)
    assert [e_.entity_id for e_ in tot] == [signal] and verwaist == []


async def test_kundenkonto_signal_nie_angelegt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(box={**BOX, "rssi": None}))
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GERAET}_box_signal") is None
    assert hass.states.get("sensor.lotus_box_wlan_empfang").state == "gut"
