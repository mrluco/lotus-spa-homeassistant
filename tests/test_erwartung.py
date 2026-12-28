from __future__ import annotations

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .conftest import GERAET, stand_beispiel
from .test_farblicht_musik import musik, wiim
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

MUSIK = "media_player.mein_spa_musik"


def _abrufe(aioclient_mock: AiohttpClientMocker) -> int:
    return sum(1 for c_ in aioclient_mock.mock_calls if c_[0] == "GET" and str(c_[1]) == STAND)


async def _frisch(hass: HomeAssistant, eintrag: MockConfigEntry) -> None:
    await eintrag.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_musik_aus_sofort_plattform_gewinnt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    uhr = {"jetzt": 1000.0}
    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", ())
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    assert hass.states.get(MUSIK).state == STATE_ON
    await hass.services.async_call("media_player", "turn_off", {"entity_id": MUSIK}, blocking=True)
    assert hass.states.get(MUSIK).state == STATE_OFF, "sofort nach dem angenommenen Befehl Aus — ohne einen Abruf"
    assert _befehle(aioclient_mock) == [{"geraet": GERAET, "was": "musik", "art": "an", "wert": 0}]
    uhr["jetzt"] += 5
    await _frisch(hass, eintrag)
    assert hass.states.get(MUSIK).state == STATE_OFF, "ein Abruf binnen 15 s, der noch den alten Stand meldet, flackert nicht"
    uhr["jetzt"] += 11
    await _frisch(hass, eintrag)
    assert hass.states.get(MUSIK).state == STATE_ON, "nach 15 s gilt allein die Plattform, auch wenn sie widerspricht"
    await hass.services.async_call("media_player", "turn_off", {"entity_id": MUSIK}, blocking=True)
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(an=False))); aioclient_mock.post(BEFEHL, json={"ok": True})
    await _frisch(hass, eintrag)
    assert hass.states.get(MUSIK).state == STATE_OFF
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(an=True))); aioclient_mock.post(BEFEHL, json={"ok": True})
    uhr["jetzt"] += 1
    await _frisch(hass, eintrag)
    assert hass.states.get(MUSIK).state == STATE_ON, "einmal bestätigt, ist die Erwartung weg — am Bedienfeld wieder eingeschaltet zählt sofort"


async def test_abgelehnter_befehl_ohne_erwartung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik()))
    for status, antwort in ((409, {"ok": False, "fehler": "Frostschutz läuft."}), (403, {"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."}),
                            (429, {"ok": False, "fehler": "Zu viele Befehle in kurzer Zeit."}), (503, {"ok": False, "fehler": "Die Anlage ist gerade nicht erreichbar."})):
        aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik()))
        aioclient_mock.post(BEFEHL, status=status, json=antwort, headers={"Retry-After": "30"} if status == 429 else None)
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call("media_player", "turn_off", {"entity_id": MUSIK}, blocking=True)
        assert hass.states.get(MUSIK).state == STATE_ON, f"abgelehnt ({status}) → keine Erwartung, Anzeige bleibt beim gemeldeten Stand"
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
        assert hass.states.get("climate.mein_spa").attributes["temperature"] == 38.0


async def test_regler_schaltet_musik_nie_ein(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(an=False, lautstaerke=12)))
    assert hass.states.get(MUSIK).state == STATE_OFF
    await hass.services.async_call("media_player", "volume_set", {"entity_id": MUSIK, "volume_level": 0.75}, blocking=True)
    await hass.services.async_call("media_player", "volume_up", {"entity_id": MUSIK}, blocking=True)
    await hass.services.async_call("media_player", "volume_mute", {"entity_id": MUSIK, "is_volume_muted": True}, blocking=True)
    m = hass.states.get(MUSIK)
    assert m.state == STATE_OFF and "volume_level" not in m.attributes and "is_volume_muted" not in m.attributes, \
        "-kp0j96 36: Lautstärke, lauter und Stumm schalten nie ein — auch nicht über die Erwartung"
    await hass.services.async_call("media_player", "media_play", {"entity_id": MUSIK}, blocking=True)
    assert hass.states.get(MUSIK).state != STATE_OFF, "Play darf einschalten (-kp0j96 36: nur Favorit, Play, Quelle)"


async def test_musik_play_pause_lautstaerke_quelle(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(quelle=1, bt_verbunden=True, wiedergabe=1), wiim=wiim()))
    assert hass.states.get(MUSIK).state == "paused"
    await hass.services.async_call("media_player", "media_play", {"entity_id": MUSIK}, blocking=True)
    assert hass.states.get(MUSIK).state == "playing"
    await hass.services.async_call("media_player", "media_pause", {"entity_id": MUSIK}, blocking=True)
    assert hass.states.get(MUSIK).state == "paused"
    await hass.services.async_call("media_player", "volume_set", {"entity_id": MUSIK, "volume_level": 0.75}, blocking=True)
    assert hass.states.get(MUSIK).attributes["volume_level"] == 0.75
    await hass.services.async_call("media_player", "volume_mute", {"entity_id": MUSIK, "is_volume_muted": True}, blocking=True)
    assert hass.states.get(MUSIK).attributes["is_volume_muted"] is True
    await hass.services.async_call("media_player", "select_source", {"entity_id": MUSIK, "source": "WiiM"}, blocking=True)
    assert hass.states.get(MUSIK).state == "playing", "Quelle WiiM erwartet — der WiiM meldet play"
    await hass.services.async_call("media_player", "media_pause", {"entity_id": MUSIK}, blocking=True)
    assert hass.states.get(MUSIK).state == STATE_OFF, "WiiM Pause = Musikanlage aus (-kp0j89 Nachtrag 12)"
    assert [b_["art"] for b_ in _befehle(aioclient_mock)] == ["play", "play", "lautstaerke", "stumm", "quelle", "aus"]


async def test_thermostat_auswahl_zahl_sofort(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    uhr = {"jetzt": 1000.0}
    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", ())
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(schwimmen={"darf": True, "an": False, "minuten": 20, "stufen": [1, 2, 3], "stufe": 1,
                                                                                 "programme": [{"wert": "0", "text": "Basis"}], "programm": "0"}))
    await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.mein_spa", "temperature": 39}, blocking=True)
    assert hass.states.get("climate.mein_spa").attributes["temperature"] == 39.0
    await hass.services.async_call("select", "select_option", {"entity_id": "select.mein_spa_heizmodus", "option": "Energiesparen"}, blocking=True)
    assert hass.states.get("select.mein_spa_heizmodus").state == "Energiesparen"
    await hass.services.async_call("number", "set_value", {"entity_id": "number.mein_spa_schwimmzeit", "value": 30}, blocking=True)
    assert float(hass.states.get("number.mein_spa_schwimmzeit").state) == 30.0
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_schwimmen"}, blocking=True)
    assert hass.states.get("switch.mein_spa_schwimmen").state == STATE_ON
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_badeerkennung_pumpe_2"}, blocking=True)
    assert hass.states.get("switch.mein_spa_badeerkennung_pumpe_2").state == STATE_ON
    uhr["jetzt"] += 16
    await _frisch(hass, eintrag)
    assert hass.states.get("climate.mein_spa").attributes["temperature"] == 38.0 and hass.states.get("select.mein_spa_heizmodus").state == "Standard"
    assert float(hass.states.get("number.mein_spa_schwimmzeit").state) == 20.0 and hass.states.get("switch.mein_spa_schwimmen").state == STATE_OFF
    assert hass.states.get("switch.mein_spa_badeerkennung_pumpe_2").state == STATE_OFF


async def test_befehlsfolge_verschiebt_den_abruf_nicht_ewig(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", (0.0, 0.0, 0.0))
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    vorher = _abrufe(aioclient_mock)
    for _ in range(5):
        await hass.services.async_call("media_player", "turn_off", {"entity_id": MUSIK}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    danach = _abrufe(aioclient_mock) - vorher
    assert 3 <= danach <= 1 + 2 * 3 + 1, f"fünf Befehle in Folge: ein Nachlesen läuft durch (2/3/5 s) und genau eine Runde folgt — nicht fünf, nicht keine ({danach} Abrufe)"
    assert eintrag.runtime_data._nachlesen_lauf is not None and eintrag.runtime_data._nachlesen_lauf.done()
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(an=False))); aioclient_mock.post(BEFEHL, json={"ok": True})
    await _naechster_abruf(hass)
    assert hass.states.get(MUSIK).state == STATE_OFF


async def test_erwartung_je_feld_zusammengefuehrt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    uhr = {"jetzt": 1000.0}
    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.NACHLESEN_S", ())
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(lautstaerke=12, stumm=False)))
    await hass.services.async_call("media_player", "volume_set", {"entity_id": MUSIK, "volume_level": 0.75}, blocking=True)
    uhr["jetzt"] += 2
    await hass.services.async_call("media_player", "volume_mute", {"entity_id": MUSIK, "is_volume_muted": True}, blocking=True)
    await _frisch(hass, eintrag)
    m = hass.states.get(MUSIK)
    assert m.attributes["volume_level"] == 0.75 and m.attributes["is_volume_muted"] is True, \
        "-kp0j96 Nachtrag 3 ⑥: Lautstärke, dann Stumm binnen 15 s — beide Erwartungen bleiben, die Plattform meldet noch den alten Stand"
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(lautstaerke=12, stumm=False)))
    aioclient_mock.post(BEFEHL, status=409, json={"ok": False, "fehler": "Frostschutz läuft."})
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("media_player", "volume_set", {"entity_id": MUSIK, "volume_level": 0.25}, blocking=True)
    m = hass.states.get(MUSIK)
    assert m.attributes["volume_level"] == 0.75 and m.attributes["is_volume_muted"] is True, \
        "⚠ NEGATIV: ein abgelehnter Befehl nimmt nur seine eigenen Felder zurück — die angenommene Lautstärke davor gilt wieder, Stumm bleibt"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("media_player", "volume_mute", {"entity_id": MUSIK, "is_volume_muted": False}, blocking=True)
    m = hass.states.get(MUSIK)
    assert m.attributes["volume_level"] == 0.75 and m.attributes["is_volume_muted"] is True
    uhr["jetzt"] += 14
    await _frisch(hass, eintrag)
    m = hass.states.get(MUSIK)
    assert m.attributes["volume_level"] == 0.5 and m.attributes["is_volume_muted"] is True, \
        "jede Erwartung läuft 15 s ab ihrem eigenen Befehl: Lautstärke (t = 0) ist vorbei, Stumm (t = 2) gilt noch"
    uhr["jetzt"] += 2
    await _frisch(hass, eintrag)
    assert hass.states.get(MUSIK).attributes["is_volume_muted"] is False, "danach gilt allein die Plattform"


async def test_ohne_zeitgeber_nachlesen_raeumt_ab(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import inspect
    from types import SimpleNamespace

    from custom_components.lotus_spa import const, entity

    assert sum(const.NACHLESEN_S) > const.ERWARTUNG_S, "-kp0j96 Nachtrag 3 ⑧: der letzte Abruf der Nachlesen-Runde liegt nach ERWARTUNG_S"
    assert "async_call_later" not in inspect.getsource(entity), "⚠ NEGATIV -kp0j24: kein eigener Zeitgeber in der Integration"
    uhr = {"jetzt": 1000.0}
    echt = asyncio.sleep
    verlauf: list[tuple[float, str]] = []

    async def schlafen(sekunden: float) -> None:
        verlauf.append((uhr["jetzt"], hass.states.get(MUSIK).state))
        uhr["jetzt"] += sekunden
        await echt(0)

    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    monkeypatch.setattr("custom_components.lotus_spa.coordinator.asyncio", SimpleNamespace(sleep=schlafen))
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    vorher = _abrufe(aioclient_mock)
    await hass.services.async_call("media_player", "turn_off", {"entity_id": MUSIK}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _abrufe(aioclient_mock) - vorher == 1 + len(const.NACHLESEN_S), "ein Abruf sofort, dann die Runde 2/3/5/6 s"
    zeiten = [1000.0 + sum(const.NACHLESEN_S[:n_]) for n_ in range(len(const.NACHLESEN_S))]
    assert [t_ for t_, _ in verlauf] == zeiten and verlauf[0] == (1000.0, STATE_OFF), f"Aus steht sofort, vor dem ersten Warten der Runde ({verlauf})"
    assert all(s_ == STATE_OFF for t_, s_ in verlauf if t_ < 1000.0 + const.ERWARTUNG_S) and zeiten[-1] < 1000.0 + const.ERWARTUNG_S, \
        f"die Plattform meldet weiter An: bis 15 s hält die Erwartung jeden Abruf aus ({verlauf})"
    assert uhr["jetzt"] == 1000.0 + sum(const.NACHLESEN_S) >= 1000.0 + const.ERWARTUNG_S
    assert hass.states.get(MUSIK).state == STATE_ON, "erst der Abruf nach 15 s nimmt die Erwartung zurück"
