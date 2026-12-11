from __future__ import annotations

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa.const import API_URL

from .conftest import GERAET, stand_beispiel
from .test_init import BEFEHL, STAND, _befehle, _einrichten, _naechster_abruf

BILD = f"{API_URL}/bild"
V1, V2 = "0123456789ab", "ba9876543210"

FARBEN = [{"nr": 0, "name": "Weiß", "rgb": [248, 252, 248]}, {"nr": 1, "name": "Rot", "rgb": [255, 0, 0]}, {"nr": 2, "name": "Pink", "rgb": [255, 0, 255]},
          {"nr": 3, "name": "Blau", "rgb": [0, 0, 255]}, {"nr": 4, "name": "Grün", "rgb": [0, 255, 0]}, {"nr": 5, "name": "Gelb", "rgb": [255, 255, 0]},
          {"nr": 6, "name": "Türkis", "rgb": [0, 255, 255]}, {"nr": 7, "name": "Orange", "rgb": [255, 128, 0]}]
PROGRAMME = [{"nr": 0, "name": "Farbrad"}, {"nr": 1, "name": "Party"}, {"nr": 3, "name": "Lounge"}]
STUFEN = [100, 87, 74, 61, 48, 35, 22, 9]


def farblicht(**aenderung):
    fl = {"an": True, "funktionen_da": True, "stoerung": False, "farben": FARBEN, "programme": PROGRAMME, "stufen": STUFEN, "darf": True,
          "zonen": [{"zone": "A", "name": "Zone A", "normal": False, "modus": 0, "farbe": None, "programm": None, "helligkeit": 0, "rgb": [0, 0, 0], "aus": True, "text": "Aus"},
                    {"zone": "B", "name": "Becken", "normal": True, "modus": 4, "farbe": 3, "programm": None, "helligkeit": 74, "rgb": [0, 0, 255], "aus": False, "text": "Blau"},
                    {"zone": "C", "name": "Zone C", "normal": True, "modus": 0, "farbe": None, "programm": None, "helligkeit": 0, "rgb": [0, 0, 0], "aus": True, "text": "Aus"}]}
    fl.update(aenderung)
    return fl


def musik(**aenderung):
    m = {"an": True, "quelle": 0, "quelle_text": "Line (Aux)", "quellen": [{"wert": 1, "name": "Bluetooth"}, {"wert": 0, "name": "Line (Aux)"}], "lautstaerke": 12, "laut_max": 24,
         "stumm": False, "wiedergabe": 0, "titel": "", "kuenstler": "", "bt_verbunden": False, "frisch": True, "darf": True}
    m.update(aenderung)
    return m


def wiim(**aenderung):
    w = {"da": True, "name": "WiiM Pro", "letzter": "Jazz24", "darf": True,
         "stand": {"status": "play", "titel": "Radio Paradise", "kuenstler": "Main Mix", "bild": f"api/wiim/bild?t=aktuell&v={V1}"},
         "presets": [{"nummer": 1, "name": "Radio Paradise"}, {"nummer": 2, "name": "Jazz24"}, {"nummer": 3, "name": "Abendplaylist"}]}
    w.update(aenderung)
    return w


async def test_farblicht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=farblicht()))
    b = hass.states.get("light.mein_spa_farblicht_becken")
    assert b.state == STATE_ON and b.attributes["rgb_color"] == (0, 0, 255) and b.attributes["brightness"] == 189 and b.attributes["effect"] is None
    assert b.attributes["effect_list"] == ["Farbrad", "Party", "Lounge"] and b.attributes["text"] == "Blau"
    assert hass.states.get("light.mein_spa_farblicht_zone_c").state == STATE_OFF
    assert hass.states.get("light.mein_spa_farblicht_zone_a") is None, "Sonderzone (Wassertemperatur) bekommt kein Licht"
    assert hass.states.get("switch.mein_spa_farblicht_alle_zonen").state == STATE_ON
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "rgb_color": [250, 10, 20]}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "brightness": 128}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "effect": "Lounge"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_zone_c"}, blocking=True)
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.mein_spa_farblicht_becken"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.mein_spa_farblicht_alle_zonen"}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.mein_spa_farblicht_alle_zonen"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "farblicht", "art": "farbe", "zone": "B", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "helligkeit", "zone": "B", "wert": 48},
        {"geraet": GERAET, "was": "farblicht", "art": "programm", "zone": "B", "wert": 3},
        {"geraet": GERAET, "was": "farblicht", "art": "zone_an", "zone": "C", "wert": 1},
        {"geraet": GERAET, "was": "farblicht", "art": "zone_aus", "zone": "B", "wert": 0},
        {"geraet": GERAET, "was": "farblicht", "art": "alle", "zone": "", "wert": 0},
        {"geraet": GERAET, "was": "farblicht", "art": "alle", "zone": "", "wert": 1},
    ]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.mein_spa_farblicht_becken", "effect": "Disco"}, blocking=True)


async def test_farblicht_liest_noch(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    fl = farblicht(funktionen_da=False, an=None, zonen=[])
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=fl))
    assert not [s_ for s_ in hass.states.async_all() if s_.entity_id.startswith("light.mein_spa_farblicht")], "ohne Zonenfunktionen (33) noch keine Lichter"
    assert hass.states.get("switch.mein_spa_farblicht_alle_zonen") is None
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(farblicht=farblicht())); aioclient_mock.post(BEFEHL, json={"ok": True})
    from .test_init import _naechster_abruf
    await _naechster_abruf(hass)
    assert hass.states.get("light.mein_spa_farblicht_becken").state == STATE_ON, "die Lichter kommen nach, sobald die Zonen gelesen sind"
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(farblicht=farblicht(funktionen_da=False)))
    await _naechster_abruf(hass)
    assert hass.states.get("light.mein_spa_farblicht_becken").state == STATE_UNAVAILABLE


async def test_ohne_farblicht_und_musik(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock)
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.startswith(("light.mein_spa_farblicht", "media_player.", "switch.mein_spa_farblicht")) for e_ in alle), alle


async def test_ohne_recht(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(farblicht=farblicht(darf=False), musik=musik(darf=False), wiim=wiim()))
    alle = {s_.entity_id for s_ in hass.states.async_all()}
    assert not any(e_.startswith(("light.mein_spa_farblicht", "media_player.", "switch.mein_spa_farblicht")) for e_ in alle), alle


async def test_musik_line(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, monkeypatch: pytest.MonkeyPatch) -> None:
    uhr = {"jetzt": 1000.0}
    monkeypatch.setattr("custom_components.lotus_spa.entity.time.monotonic", lambda: uhr["jetzt"])
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.state == "on" and m.attributes["volume_level"] == 0.5 and m.attributes["is_volume_muted"] is False
    assert m.attributes["source_list"] == ["Bluetooth", "Line (Aux)"] and m.attributes["source"] == "Line (Aux)" and "media_title" not in m.attributes
    await hass.services.async_call("media_player", "volume_set", {"entity_id": "media_player.mein_spa_musik", "volume_level": 0.75}, blocking=True)
    await hass.services.async_call("media_player", "volume_up", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "volume_mute", {"entity_id": "media_player.mein_spa_musik", "is_volume_muted": True}, blocking=True)
    await hass.services.async_call("media_player", "select_source", {"entity_id": "media_player.mein_spa_musik", "source": "Bluetooth"}, blocking=True)
    await hass.services.async_call("media_player", "media_play", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "media_next_track", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "turn_off", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "musik", "art": "lautstaerke", "wert": 18},
        {"geraet": GERAET, "was": "musik", "art": "lauter", "wert": 0},
        {"geraet": GERAET, "was": "musik", "art": "stumm", "wert": 1},
        {"geraet": GERAET, "was": "musik", "art": "quelle", "wert": 1},
        {"geraet": GERAET, "was": "musik", "art": "play", "wert": 0},
        {"geraet": GERAET, "was": "musik", "art": "vor", "wert": 0},
        {"geraet": GERAET, "was": "musik", "art": "an", "wert": 0},
    ]
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(an=False)))
    from .test_init import _naechster_abruf
    await _naechster_abruf(hass)
    assert hass.states.get("media_player.mein_spa_musik").state == "off"
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(quelle=1, bt_verbunden=True, titel="Blue Moon", kuenstler="Probe", wiedergabe=1)))
    await _naechster_abruf(hass)
    assert hass.states.get("media_player.mein_spa_musik").state == "playing", \
        "-kp0j96 Nachtrag 3 ⑥: die Erwartungen je Feld bleiben 15 s — „Play“ von eben gilt noch, auch nach „Aus“ (vorher ersetzte „Aus“ alles)"
    uhr["jetzt"] += 16
    await _naechster_abruf(hass)
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.state == "paused" and m.attributes["media_title"] == "Blue Moon" and m.attributes["media_artist"] == "Probe" and m.attributes["source"] == "Bluetooth"


async def test_musik_mit_wiim(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim()))
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.state == "playing" and m.attributes["source_list"] == ["Bluetooth", "WiiM", "Radio Paradise", "Jazz24", "Abendplaylist"]
    assert m.attributes["source"] == "Jazz24" and m.attributes["media_title"] == "Radio Paradise" and m.attributes["media_artist"] == "Main Mix"
    assert m.attributes["entity_picture"].startswith("/api/media_player_proxy/media_player.mein_spa_musik?"), m.attributes.get("entity_picture")
    assert m.attributes["wiim"] == "WiiM Pro"
    await hass.services.async_call("media_player", "select_source", {"entity_id": "media_player.mein_spa_musik", "source": "Abendplaylist"}, blocking=True)
    await hass.services.async_call("media_player", "media_pause", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "media_play", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "media_previous_track", {"entity_id": "media_player.mein_spa_musik"}, blocking=True)
    await hass.services.async_call("media_player", "select_source", {"entity_id": "media_player.mein_spa_musik", "source": "WiiM"}, blocking=True)
    assert _befehle(aioclient_mock) == [
        {"geraet": GERAET, "was": "wiim", "art": "preset", "wert": 3},
        {"geraet": GERAET, "was": "wiim", "art": "aus", "wert": 0},
        {"geraet": GERAET, "was": "wiim", "art": "play", "wert": 0},
        {"geraet": GERAET, "was": "wiim", "art": "zurueck", "wert": 0},
        {"geraet": GERAET, "was": "musik", "art": "quelle", "wert": 0},
    ]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("media_player", "select_source", {"entity_id": "media_player.mein_spa_musik", "source": "Nirgends"}, blocking=True)
    aioclient_mock.clear_requests(); aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(), wiim=wiim(stand={"fehler": "Der WiiM antwortet gerade nicht."})))
    from .test_init import _naechster_abruf
    await _naechster_abruf(hass)
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.state == "on" and "media_title" not in m.attributes and m.attributes["wiim_stand"] == "Der WiiM antwortet gerade nicht." and m.attributes["source"] == "WiiM"


def _bildabrufe(aioclient_mock: AiohttpClientMocker) -> list[dict[str, str]]:
    return [dict(c_[1].query) for c_ in aioclient_mock.mock_calls if c_[0] == "GET" and str(c_[1]).startswith(BILD)]


def _bilder(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(BILD, params={"geraet": GERAET, "t": "aktuell", "v": V1}, content=b"\x89PNG-eins", headers={"Content-Type": "image/png"})
    aioclient_mock.get(BILD, params={"geraet": GERAET, "t": "aktuell", "v": V2}, content=b"\xff\xd8-zwei", headers={"Content-Type": "image/jpeg"})


async def test_musik_bild_ueber_unseren_server(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, hass_client) -> None:
    _bilder(aioclient_mock)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim()))
    m = hass.states.get("media_player.mein_spa_musik")
    bild1 = m.attributes["entity_picture"]
    assert bild1.startswith("/api/media_player_proxy/media_player.mein_spa_musik?") and "entity_picture_local" not in m.attributes
    assert not any("http" in str(w_) for w_ in m.attributes.values())
    client = await hass_client()
    for _ in range(2):
        antwort = await client.get(bild1)
        assert antwort.status == 200 and await antwort.read() == b"\x89PNG-eins" and antwort.content_type == "image/png"
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "t": "aktuell", "v": V1}]
    aioclient_mock.clear_requests(); _bilder(aioclient_mock)
    aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(), wiim=wiim(stand={"status": "play", "titel": "Jazz24 live", "kuenstler": "", "bild": f"api/wiim/bild?t=aktuell&v={V2}"})))
    await _naechster_abruf(hass)
    bild2 = hass.states.get("media_player.mein_spa_musik").attributes["entity_picture"]
    assert bild2 != bild1
    antwort = await client.get(bild2)
    assert antwort.status == 200 and await antwort.read() == b"\xff\xd8-zwei"
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "t": "aktuell", "v": V2}]


@pytest.mark.parametrize("stand_wiim", [
    {"darf": False},
    {"stand": {"status": "play", "titel": "Radio Paradise", "kuenstler": "Main Mix", "bild": "https://cdn-profiles.tunein.com/s1234/images/logoq.png"}},
    {"stand": {"status": "play", "titel": "Radio Paradise", "kuenstler": "Main Mix", "bild": "api/wiim/bild?t=aktuell&v=0123&x=https://evil.example"}},
    {"stand": {"status": "play", "titel": "Radio Paradise", "kuenstler": "Main Mix"}},
])
async def test_musik_ohne_bild(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, stand_wiim: dict) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim(**stand_wiim)))
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.state == "playing" and "entity_picture" not in m.attributes
    assert not any(("tunein" in str(w_) or "evil" in str(w_) or "http" in str(w_)) for w_ in m.attributes.values())
    assert _bildabrufe(aioclient_mock) == []


async def test_musik_bild_abgelehnt(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, hass_client) -> None:
    aioclient_mock.get(BILD, params={"geraet": GERAET, "t": "aktuell", "v": V1}, status=403, json={"ok": False, "fehler": "Dafür fehlt dir die Berechtigung."})
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim()))
    bild1 = hass.states.get("media_player.mein_spa_musik").attributes["entity_picture"]
    client = await hass_client()
    for _ in range(3):
        antwort = await client.get(bild1)
        assert antwort.status != 200
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "t": "aktuell", "v": V1}]


SENDER_MIT_LOGO = [{"nummer": 1, "name": "Radio Paradise", "bild": f"api/wiim/bild?f=1&v={V1}"}, {"nummer": 2, "name": "Jazz24", "bild": f"api/wiim/bild?f=2&v={V2}"},
                   {"nummer": 3, "name": "Abendplaylist"}]
PROXY = "/api/media_player_proxy/media_player.mein_spa_musik/browse_media/channel/"


def _logos(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(BILD, params={"geraet": GERAET, "f": "1", "v": V1}, content=b"\x89PNG-logo-eins", headers={"Content-Type": "image/png"})
    aioclient_mock.get(BILD, params={"geraet": GERAET, "f": "2", "v": V2}, content=b"\xff\xd8-logo-zwei", headers={"Content-Type": "image/jpeg"})
    aioclient_mock.get(BILD, params={"geraet": GERAET, "f": "1", "v": V2}, content=b"\x89PNG-logo-neu", headers={"Content-Type": "image/png"})


async def _browse(hass: HomeAssistant, hass_ws_client) -> dict:
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "media_player/browse_media", "entity_id": "media_player.mein_spa_musik"})
    return await ws.receive_json()


async def test_medienbrowser_senderlogos(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, hass_client, hass_ws_client) -> None:
    _bilder(aioclient_mock); _logos(aioclient_mock)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim(presets=SENDER_MIT_LOGO)))
    m = hass.states.get("media_player.mein_spa_musik")
    fav = m.attributes["favoriten"]
    assert [f_["name"] for f_ in fav] == ["Radio Paradise", "Jazz24", "Abendplaylist"] and fav[2]["bild"] is None
    assert fav[0]["bild"].startswith(PROXY + "1?") and f"media_image_id={V1}" in fav[0]["bild"] and fav[1]["bild"].startswith(PROXY + "2?")
    assert not any(("http" in str(w_) or "tunein" in str(w_)) for w_ in m.attributes.values())
    assert m.attributes["source_list"] == ["Bluetooth", "WiiM", "Radio Paradise", "Jazz24", "Abendplaylist"]
    antwort = await _browse(hass, hass_ws_client)
    assert antwort["success"], antwort
    wurzel = antwort["result"]
    assert wurzel["title"] == "WiiM Pro" and wurzel["media_content_type"] == "favoriten" and wurzel["can_expand"] and not wurzel["can_play"] and wurzel["media_class"] == "directory" and wurzel["children_media_class"] == "directory"
    kinder = wurzel["children"]
    assert [k_["title"] for k_ in kinder] == ["Radio Paradise", "Jazz24", "Abendplaylist"]
    assert all(k_["can_play"] and not k_["can_expand"] and k_["media_content_type"] == "channel" and k_["media_class"] == "channel" for k_ in kinder)
    assert [k_["media_content_id"] for k_ in kinder] == ["1", "2", "3"]
    assert kinder[0]["thumbnail"] == fav[0]["bild"] and kinder[1]["thumbnail"] == fav[1]["bild"] and kinder[2]["thumbnail"] is None
    client = await hass_client()
    for _ in range(2):
        a1 = await client.get(kinder[0]["thumbnail"])
        assert a1.status == 200 and await a1.read() == b"\x89PNG-logo-eins" and a1.content_type == "image/png"
    a2 = await client.get(kinder[1]["thumbnail"])
    assert a2.status == 200 and await a2.read() == b"\xff\xd8-logo-zwei" and a2.content_type == "image/jpeg"
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "f": "1", "v": V1}, {"geraet": GERAET, "f": "2", "v": V2}]
    a3 = await client.get(PROXY + "3")
    assert a3.status == 404
    a4 = await client.get(PROXY + f"1?media_image_id={V2}")
    assert a4.status == 404
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "f": "1", "v": V1}, {"geraet": GERAET, "f": "2", "v": V2}]
    await hass.services.async_call("media_player", "play_media", {"entity_id": "media_player.mein_spa_musik", "media_content_type": "channel", "media_content_id": "2"}, blocking=True)
    assert _befehle(aioclient_mock)[-1] == {"geraet": GERAET, "was": "wiim", "art": "preset", "wert": 2}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("media_player", "play_media", {"entity_id": "media_player.mein_spa_musik", "media_content_type": "channel", "media_content_id": "9"}, blocking=True)
    assert len(_befehle(aioclient_mock)) == 1
    aioclient_mock.clear_requests(); _bilder(aioclient_mock); _logos(aioclient_mock)
    neu = [dict(SENDER_MIT_LOGO[0], bild=f"api/wiim/bild?f=1&v={V2}")] + SENDER_MIT_LOGO[1:]
    aioclient_mock.get(STAND, json=stand_beispiel(musik=musik(), wiim=wiim(presets=neu)))
    await _naechster_abruf(hass)
    fav2 = hass.states.get("media_player.mein_spa_musik").attributes["favoriten"]
    assert fav2[0]["bild"] != fav[0]["bild"] and f"media_image_id={V2}" in fav2[0]["bild"] and fav2[1]["bild"] == fav[1]["bild"]
    alt = await client.get(fav[0]["bild"])
    assert alt.status == 404
    frisch = await client.get(fav2[0]["bild"])
    assert frisch.status == 200 and await frisch.read() == b"\x89PNG-logo-neu"
    assert _bildabrufe(aioclient_mock) == [{"geraet": GERAET, "f": "1", "v": V2}]


@pytest.mark.parametrize("stand_wiim", [
    {"darf": False, "presets": SENDER_MIT_LOGO},
    {"presets": [{"nummer": 1, "name": "Radio Paradise", "bild": "https://cdn-profiles.tunein.com/s1234/images/logoq.png"}]},
    {"presets": [{"nummer": 1, "name": "Radio Paradise", "bild": f"api/wiim/bild?f=2&v={V1}"}]},
    {"presets": [{"nummer": 1, "name": "Radio Paradise", "bild": f"api/wiim/bild?f=1&v={V1}&x=https://evil.example"}]},
    {"presets": [{"nummer": 1, "name": "Radio Paradise", "bild": f"api/wiim/bild?t=aktuell&v={V1}"}]},
])
async def test_medienbrowser_ohne_logo(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, hass_client, hass_ws_client, stand_wiim: dict) -> None:
    _logos(aioclient_mock)
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik(), wiim=wiim(**stand_wiim)))
    m = hass.states.get("media_player.mein_spa_musik")
    fav = m.attributes["favoriten"]
    assert [f_["name"] for f_ in fav] == [p_["name"] for p_ in stand_wiim["presets"]] and all(f_["bild"] is None for f_ in fav)
    assert not any(("http" in str(w_) or "tunein" in str(w_) or "evil" in str(w_)) for w_ in m.attributes.values())
    antwort = await _browse(hass, hass_ws_client)
    assert antwort["success"] and all(k_["thumbnail"] is None for k_ in antwort["result"]["children"])
    client = await hass_client()
    assert (await client.get(PROXY + f"1?media_image_id={V1}")).status == 404
    assert _bildabrufe(aioclient_mock) == []
    assert m.attributes["source_list"] == ["Bluetooth", "WiiM"] + [p_["name"] for p_ in stand_wiim["presets"]]


async def test_medienbrowser_ohne_wiim(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, hass_ws_client) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, stand_beispiel(musik=musik()))
    m = hass.states.get("media_player.mein_spa_musik")
    assert m.attributes["favoriten"] is None and m.attributes["source_list"] == ["Bluetooth", "Line (Aux)"]
    antwort = await _browse(hass, hass_ws_client)
    assert not antwort["success"]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("media_player", "play_media", {"entity_id": "media_player.mein_spa_musik", "media_content_type": "channel", "media_content_id": "1"}, blocking=True)
    assert _befehle(aioclient_mock) == []
