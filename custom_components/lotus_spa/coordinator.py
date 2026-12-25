from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LotusAboNoetig, LotusAnmeldungAbgelaufen, LotusApi, LotusFehler, LotusZuOft
from .const import (
    ABFRAGE,
    ABFRAGE_OHNE_ABO,
    ABO_FUNKTIONEN,
    ABO_URL,
    DOMAIN,
    HINWEIS_ABLAUF,
    HINWEIS_ABO,
    HINWEIS_ABO_FUNKTIONEN,
    HINWEIS_FUNKTIONEN,
    HINWEIS_ZAHLUNG,
    NACHLESEN_S,
)

_LOGGER = logging.getLogger(__name__)

type LotusConfigEntry = ConfigEntry[LotusKoordinator]


class LotusKoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):

    config_entry: LotusConfigEntry

    def __init__(self, hass: HomeAssistant, eintrag: LotusConfigEntry, api: LotusApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=eintrag, name=DOMAIN, update_interval=ABFRAGE)
        self.api = api
        self.abo_noetig = False
        self.konto: dict[str, Any] | None = None
        self.konto_ohne_abo = False
        self.box_geraete: dict[str, str] = {}
        self.pause_minuten: dict[str, int] = {}
        self.geraete_liste: list[str] | None = None
        self.tot_seit: dict[str, float] = {}
        self._nachlesen_lauf: asyncio.Task[None] | None = None
        self._nachlesen_nochmal = False

    async def nach_befehl(self) -> None:
        await self.async_request_refresh()
        if self._nachlesen_lauf is not None and not self._nachlesen_lauf.done():
            self._nachlesen_nochmal = True
            return
        self._nachlesen_nochmal = False
        self._nachlesen_lauf = self.config_entry.async_create_background_task(self.hass, self._nachlesen(), f"{DOMAIN}_nachlesen")

    async def _nachlesen(self) -> None:
        while True:
            for warten in NACHLESEN_S:
                await asyncio.sleep(warten)
                await self.async_refresh()
            if not self._nachlesen_nochmal:
                return
            self._nachlesen_nochmal = False

    @property
    def _hinweis_id(self) -> str:
        return f"{HINWEIS_ABO}_{self.config_entry.entry_id}"

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            stand = await self.api.stand()
        except LotusAnmeldungAbgelaufen as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="anmeldung_abgelaufen") from err
        except LotusAboNoetig as err:
            self.konto_ohne_abo = err.konto is not None
            if err.konto is not None:
                self.konto = err.konto
            self._abo_fehlt(err)
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="abo_noetig") from err
        except LotusZuOft as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="zu_oft", retry_after=err.warten_s) from err
        except LotusFehler as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="nicht_erreichbar") from err
        self._abo_wieder_da()
        self.konto_ohne_abo = False
        self.konto = stand.get("konto") if isinstance(stand.get("konto"), dict) else None
        self._konto_hinweise()
        liste = stand.get("geraete_liste")
        self.geraete_liste = [str(g_) for g_ in liste] if isinstance(liste, list) else None
        geraete = stand.get("geraete")
        return {str(k): v for k, v in geraete.items() if isinstance(v, dict)} if isinstance(geraete, dict) else {}

    def _abo_fehlt(self, err: LotusAboNoetig) -> None:
        if not self.abo_noetig:
            _LOGGER.info("Lotus Spa: ohne gültiges Abo keine Werte und keine Befehle")
        self.abo_noetig = True
        self.update_interval = ABFRAGE_OHNE_ABO
        namen = ABO_FUNKTIONEN.get(self.hass.config.language[:2], ABO_FUNKTIONEN["de"])
        fehlt = [namen[x_] for x_ in err.fehlt if x_ in namen] if err.zugang == "abo_noetig" else []
        if err.zugang != "abo_noetig":
            schluessel, platzhalter = "kein_recht", None
        elif fehlt:
            schluessel, platzhalter = HINWEIS_ABO_FUNKTIONEN, {"funktionen": ", ".join(fehlt)}
        else:
            schluessel, platzhalter = HINWEIS_ABO, None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._hinweis_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR,
            learn_more_url=err.abo_url,
            translation_key=schluessel,
            translation_placeholders=platzhalter,
        )
        ir.async_delete_issue(self.hass, DOMAIN, f"{HINWEIS_FUNKTIONEN}_{self.config_entry.entry_id}")

    def _abo_wieder_da(self) -> None:
        if self.abo_noetig:
            _LOGGER.info("Lotus Spa: Abo gilt wieder")
        self.abo_noetig = False
        self.update_interval = ABFRAGE
        ir.async_delete_issue(self.hass, DOMAIN, self._hinweis_id)
        ir.async_delete_issue(self.hass, DOMAIN, f"{HINWEIS_FUNKTIONEN}_{self.config_entry.entry_id}")

    def _konto_hinweise(self) -> None:
        hinweis = (self.konto or {}).get("hinweis")
        for art in (HINWEIS_ABLAUF, HINWEIS_ZAHLUNG):
            kennung = f"{art}_{self.config_entry.entry_id}"
            if hinweis == art:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    kennung,
                    is_fixable=False,
                    is_persistent=False,
                    severity=ir.IssueSeverity.WARNING,
                    learn_more_url=ABO_URL,
                    translation_key=art,
                    translation_placeholders={"bis": str((self.konto or {}).get("bis") or "-")},
                )
            else:
                ir.async_delete_issue(self.hass, DOMAIN, kennung)
