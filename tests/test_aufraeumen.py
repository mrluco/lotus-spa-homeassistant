from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.lotus_spa import aufraeumen
from custom_components.lotus_spa.const import DOMAIN
from custom_components.lotus_spa.repairs import AufraeumenFlow, async_create_fix_flow

from .conftest import GERAET, stand_beispiel
from .test_init import BEFEHL, STAND, _einrichten, _naechster_abruf

ALT = "musterspa/alt"
ALT2 = "musterspa/alt2"


def _stand(**aenderung) -> dict:
    stand = stand_beispiel(**aenderung)
    stand["geraete_liste"] = [GERAET]
    return stand


def _reste(hass: HomeAssistant, eintrag: MockConfigEntry) -> dict[str, str]:
    register, geraete = er.async_get(hass), dr.async_get(hass)
    spa = geraete.async_get_device_by_identifier((DOMAIN, GERAET), eintrag.entry_id)
    alt = geraete.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, ALT)}, name="Altes Spa")
    alt2 = geraete.async_get_or_create(config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, ALT2)}, name="Zweites altes Spa")
    ids = {
        "tot": register.async_get_or_create("sensor", DOMAIN, f"{GERAET}_bereit_in", config_entry=eintrag, device_id=spa.id).entity_id,
        "umbenannt": register.async_get_or_create("sensor", DOMAIN, f"{GERAET}_filter_resttage", config_entry=eintrag, device_id=spa.id).entity_id,
        "abgeschaltet": register.async_get_or_create("switch", DOMAIN, f"{GERAET}_schalter_Gegenstromanlage", config_entry=eintrag, device_id=spa.id).entity_id,
        "knopf1": register.async_get_or_create("button", DOMAIN, f"{ALT}_wartung_filter_erledigt", config_entry=eintrag, device_id=alt.id).entity_id,
        "knopf2": register.async_get_or_create("button", DOMAIN, f"{ALT}_wartung_wasser_erledigt", config_entry=eintrag, device_id=alt.id).entity_id,
        "alt2": register.async_get_or_create("button", DOMAIN, f"{ALT2}_wartung_filter_erledigt", config_entry=eintrag, device_id=alt2.id).entity_id,
    }
    register.async_update_entity(ids["umbenannt"], name="Mein Filterzähler")
    register.async_update_entity(ids["abgeschaltet"], disabled_by=er.RegistryEntryDisabler.USER)
    register.async_update_entity(ids["alt2"], labels={"garten"})
    return {**ids, "geraet_alt": alt.id, "geraet_alt2": alt2.id, "geraet_spa": spa.id}


async def _neu(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stand: dict | None = None, status: int = 200) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=status, json=stand or {"ok": False})
    aioclient_mock.post(BEFEHL, json={"ok": True})
    await _naechster_abruf(hass)


def _hinweis(hass: HomeAssistant, eintrag: MockConfigEntry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"aufraeumen_{eintrag.entry_id}")


async def test_hinweis_und_behebung(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, monkeypatch: pytest.MonkeyPatch) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, _stand())
    assert _hinweis(hass, eintrag) is None
    reste = _reste(hass, eintrag)
    register, geraete = er.async_get(hass), dr.async_get(hass)
    lebend = {e_.entity_id for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id)} - set(reste.values())
    await _neu(hass, aioclient_mock, _stand())
    assert _hinweis(hass, eintrag) is None
    monkeypatch.setattr(aufraeumen, "ALTER_S", 0.0)
    await _neu(hass, aioclient_mock, _stand())
    hinweis = _hinweis(hass, eintrag)
    assert hinweis is not None and hinweis.is_fixable and hinweis.translation_key == "aufraeumen" and hinweis.translation_placeholders == {"anzahl": "3", "geraete": "1"}
    assert hinweis.data == {"entry_id": eintrag.entry_id}
    assert all(register.async_get(reste[k_]) is not None for k_ in ("tot", "knopf1", "knopf2", "umbenannt", "abgeschaltet", "alt2"))
    ablauf = await async_create_fix_flow(hass, hinweis.issue_id, hinweis.data)
    assert isinstance(ablauf, AufraeumenFlow)
    ablauf.hass, ablauf.data, ablauf.issue_id = hass, hinweis.data, hinweis.issue_id
    formular = await ablauf.async_step_init()
    assert formular["type"] == "form" and formular["step_id"] == "confirm" and formular["description_placeholders"]["anzahl"] == "3"
    assert reste["tot"] in formular["description_placeholders"]["liste"] and "Altes Spa" in formular["description_placeholders"]["liste"]
    assert all(register.async_get(reste[k_]) is not None for k_ in ("tot", "knopf1", "knopf2"))
    fertig = await ablauf.async_step_confirm({})
    await hass.async_block_till_done()
    assert fertig["type"] == "create_entry"
    assert all(register.async_get(reste[k_]) is None for k_ in ("tot", "knopf1", "knopf2")) and geraete.async_get(reste["geraet_alt"]) is None
    assert all(register.async_get(reste[k_]) is not None for k_ in ("umbenannt", "abgeschaltet", "alt2")) and geraete.async_get(reste["geraet_alt2"]) is not None
    assert geraete.async_get(reste["geraet_spa"]) is not None
    assert {e_.entity_id for e_ in er.async_entries_for_config_entry(register, eintrag.entry_id)} == lebend | {reste["umbenannt"], reste["abgeschaltet"], reste["alt2"]}
    assert _hinweis(hass, eintrag) is None
    await _neu(hass, aioclient_mock, _stand())
    assert _hinweis(hass, eintrag) is None


async def test_nie_bei_nicht_erreichbar(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(aufraeumen, "ALTER_S", 0.0)
    await _einrichten(hass, eintrag, aioclient_mock, _stand())
    reste = _reste(hass, eintrag)
    register = er.async_get(hass)
    koordinator = eintrag.runtime_data
    await _neu(hass, aioclient_mock, _stand(verbunden=False))
    assert [e_.entity_id for e_ in aufraeumen.kandidaten(hass, eintrag, koordinator)[0]] == [reste["knopf1"], reste["knopf2"]]
    await _neu(hass, aioclient_mock, status=500)
    assert aufraeumen.kandidaten(hass, eintrag, koordinator) == ([], []) and aufraeumen.entfernen(hass, eintrag, koordinator) == (0, 0)
    assert all(register.async_get(reste[k_]) is not None for k_ in ("tot", "knopf1", "knopf2"))
    ohne_liste = stand_beispiel()
    await _neu(hass, aioclient_mock, ohne_liste)
    tot, verwaist = aufraeumen.kandidaten(hass, eintrag, koordinator)
    assert [e_.entity_id for e_ in tot] == [reste["tot"]] and verwaist == []
    leer = _stand()
    leer["geraete"] = {}
    await _neu(hass, aioclient_mock, leer)
    assert aufraeumen.kandidaten(hass, eintrag, koordinator) == ([], [])
    fehlt = _stand()
    fehlt["geraete_liste"] = [GERAET, ALT]
    await _neu(hass, aioclient_mock, fehlt)
    tot, verwaist = aufraeumen.kandidaten(hass, eintrag, koordinator)
    assert [e_.entity_id for e_ in tot] == [reste["tot"]] and verwaist == []
    aioclient_mock.clear_requests()
    aioclient_mock.get(STAND, status=402, json={"ok": False, "zugang": "abo_noetig", "text": "Home Assistant gehört zum Abo.", "abo_url": "https://app.lotusswimspa.de/abo"})
    await _naechster_abruf(hass)
    assert aufraeumen.kandidaten(hass, eintrag, koordinator) == ([], []) and _hinweis(hass, eintrag) is None


async def test_erst_nach_einer_stunde(hass: HomeAssistant, eintrag: MockConfigEntry, aioclient_mock: AiohttpClientMocker) -> None:
    await _einrichten(hass, eintrag, aioclient_mock, _stand())
    reste = _reste(hass, eintrag)
    koordinator = eintrag.runtime_data
    await _neu(hass, aioclient_mock, _stand())
    assert len(aufraeumen.kandidaten(hass, eintrag, koordinator)[0]) == 3 and aufraeumen.reife(hass, eintrag, koordinator) == ([], []) and _hinweis(hass, eintrag) is None
    assert len(koordinator.tot_seit) == 4
    koordinator.tot_seit = {k_: v_ - aufraeumen.ALTER_S - 1 for k_, v_ in koordinator.tot_seit.items()}
    await _neu(hass, aioclient_mock, _stand(verbunden=False))
    assert _hinweis(hass, eintrag).translation_placeholders == {"anzahl": "2", "geraete": "1"}
    await _neu(hass, aioclient_mock, _stand())
    assert _hinweis(hass, eintrag).translation_placeholders == {"anzahl": "2", "geraete": "1"}
    koordinator.tot_seit = {k_: v_ - aufraeumen.ALTER_S - 1 for k_, v_ in koordinator.tot_seit.items()}
    await _neu(hass, aioclient_mock, _stand())
    assert _hinweis(hass, eintrag).translation_placeholders == {"anzahl": "3", "geraete": "1"}
    ablauf = AufraeumenFlow()
    ablauf.hass, ablauf.data = hass, {"entry_id": "gibt-es-nicht"}
    assert (await ablauf.async_step_init())["reason"] == "nicht_geladen"
    assert er.async_get(hass).async_get(reste["tot"]) is not None
