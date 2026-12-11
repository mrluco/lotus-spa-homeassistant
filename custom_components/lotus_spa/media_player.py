from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl

from homeassistant.components.media_player import (BrowseMedia, MediaClass, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState,
                                                   MediaType)
from homeassistant.components.media_player.errors import BrowseError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusEntitaet, nachlegen
from .farblicht import musik, wiim

PARALLEL_UPDATES = 1
BLUETOOTH = 1
LINE = 0
BILD_PFAD = "api/wiim/bild?"
BILD_KENNUNG = re.compile(r"[0-9a-f]{12}")
FAVORITEN = "favoriten"
LOGOS_MERKEN = 12


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)


def finden(koordinator: LotusKoordinator) -> list[MediaPlayerEntity]:
    return [LotusMusik(koordinator, g_) for g_, daten in (koordinator.data or {}).items() if musik(daten).get("darf")]


class LotusMusik(LotusEntitaet, MediaPlayerEntity):
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_translation_key = "musik"
    _attr_media_content_type = MediaType.MUSIC
    _attr_media_image_remotely_accessible = False
    _attr_supported_features = (MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF | MediaPlayerEntityFeature.VOLUME_SET
                                | MediaPlayerEntityFeature.VOLUME_STEP | MediaPlayerEntityFeature.VOLUME_MUTE | MediaPlayerEntityFeature.PLAY
                                | MediaPlayerEntityFeature.PAUSE | MediaPlayerEntityFeature.NEXT_TRACK | MediaPlayerEntityFeature.PREVIOUS_TRACK
                                | MediaPlayerEntityFeature.SELECT_SOURCE | MediaPlayerEntityFeature.BROWSE_MEDIA | MediaPlayerEntityFeature.PLAY_MEDIA)

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "musik")
        self._bild_merk: tuple[str, bytes | None, str | None] | None = None
        self._logo_merk: dict[tuple[int, str], tuple[bytes | None, str | None]] = {}

    @property
    def _m(self) -> dict[str, Any]:
        return musik(self.daten)

    @property
    def _w(self) -> dict[str, Any]:
        return wiim(self.daten)

    @property
    def _wiim_da(self) -> bool:
        return bool(self._w.get("da"))

    @property
    def _wiim_stand(self) -> dict[str, Any]:
        st = self._w.get("stand")
        return st if isinstance(st, dict) and not st.get("fehler") else {}

    @property
    def _quelle_wiim(self) -> bool:
        return self._wiim_da and self._quelle_erwartet == LINE

    @property
    def available(self) -> bool:
        return super().available and bool(self._m)

    @property
    def _an(self) -> bool | None:
        return self.erwartet("an", self._m.get("an"))

    @property
    def _quelle_erwartet(self) -> Any:
        return self.erwartet("quelle", self._m.get("quelle"))

    @property
    def state(self) -> MediaPlayerState | None:
        an = self._an
        if an is False:
            return MediaPlayerState.OFF
        if an is None:
            return None
        if self._quelle_wiim:
            status = str(self.erwartet("wiim_status", str(self._wiim_stand.get("status") or "")))
            return MediaPlayerState.PLAYING if status == "play" else (MediaPlayerState.PAUSED if status == "pause" else MediaPlayerState.ON)
        if self._quelle_erwartet == BLUETOOTH and self._m.get("bt_verbunden"):
            return MediaPlayerState.PLAYING if self.erwartet("wiedergabe", self._m.get("wiedergabe")) == 0 else MediaPlayerState.PAUSED
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        laut, oben = self.erwartet("lautstaerke", self._m.get("lautstaerke")), int(self._m.get("laut_max") or 24)
        return max(0.0, min(1.0, int(laut) / oben)) if isinstance(laut, int) and oben > 0 else None

    @property
    def is_volume_muted(self) -> bool | None:
        stumm = self.erwartet("stumm", self._m.get("stumm"))
        return bool(stumm) if stumm is not None else None

    def _quellen(self) -> list[tuple[str, int]]:
        aus: list[tuple[str, int]] = []
        for q_ in (self._m.get("quellen") or []):
            if not isinstance(q_, dict):
                continue
            name = "WiiM" if (q_.get("wert") == LINE and self._wiim_da) else str(q_.get("name") or q_.get("wert"))
            aus.append((name, int(q_.get("wert") or 0)))
        return aus

    def _sender(self) -> list[dict[str, Any]]:
        return [p_ for p_ in (self._w.get("presets") or []) if isinstance(p_, dict) and p_.get("name") and p_.get("nummer")] if self._wiim_da else []

    def _sender_logo(self, sender: dict[str, Any]) -> str | None:
        if not self._w.get("darf"):
            return None
        roh = str(sender.get("bild") or "")
        if not roh.startswith(BILD_PFAD):
            return None
        q = dict(parse_qsl(roh[len(BILD_PFAD):]))
        if set(q) != {"f", "v"} or q["f"] != str(sender["nummer"]) or not BILD_KENNUNG.fullmatch(q["v"]):
            return None
        return q["v"]

    def _sender_nummer(self, kennung: str) -> int | None:
        return next((int(p_["nummer"]) for p_ in self._sender() if str(p_["nummer"]) == str(kennung)), None)

    def _favoriten(self) -> list[dict[str, Any]]:
        aus = []
        for p_ in self._sender():
            v = self._sender_logo(p_)
            aus.append({"name": str(p_["name"]), "bild": self.get_browse_image_url(MediaType.CHANNEL, str(p_["nummer"]), v) if v else None})
        return aus

    @property
    def source_list(self) -> list[str]:
        return [n_ for n_, _ in self._quellen()] + [str(p_["name"]) for p_ in self._sender()]

    @property
    def source(self) -> str | None:
        if self._an is not True:
            return None
        if self._quelle_wiim and str(self._wiim_stand.get("status") or "") == "play":
            letzter = str(self._w.get("letzter") or "")
            if letzter and any(str(p_["name"]) == letzter for p_ in self._sender()):
                return letzter
        return next((n_ for n_, w_ in self._quellen() if w_ == self._m.get("quelle")), None)

    @property
    def media_title(self) -> str | None:
        st = self._wiim_stand if self._quelle_wiim else self._m
        return str(st.get("titel") or "") or None

    @property
    def media_artist(self) -> str | None:
        st = self._wiim_stand if self._quelle_wiim else self._m
        return str(st.get("kuenstler") or "") or None

    def _bild_auswahl(self) -> dict[str, str] | None:
        if not (self._quelle_wiim and self._w.get("darf")):
            return None
        roh = str(self._wiim_stand.get("bild") or "")
        if not roh.startswith(BILD_PFAD):
            return None
        q = dict(parse_qsl(roh[len(BILD_PFAD):]))
        if set(q) != {"t", "v"} or q["t"] != "aktuell" or not BILD_KENNUNG.fullmatch(q["v"]):
            return None
        return {"t": "aktuell", "v": q["v"]}

    @property
    def media_image_url(self) -> str | None:
        auswahl = self._bild_auswahl()
        return f"{BILD_PFAD}t=aktuell&v={auswahl['v']}" if auswahl else None

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        auswahl = self._bild_auswahl()
        if auswahl is None:
            return None, None
        if self._bild_merk is not None and self._bild_merk[0] == auswahl["v"]:
            return self._bild_merk[1], self._bild_merk[2]
        daten, typ = await self.coordinator.api.bild(self.geraet, **auswahl)
        self._bild_merk = (auswahl["v"], daten, typ)
        return daten, typ

    async def async_browse_media(self, media_content_type: MediaType | str | None = None, media_content_id: str | None = None) -> BrowseMedia:
        if not self._wiim_da:
            raise BrowseError("Kein WiiM")
        if media_content_type not in (None, "", FAVORITEN):
            raise BrowseError(f"Unbekannt: {media_content_type}/{media_content_id}")
        kinder = []
        for p_ in self._sender():
            v = self._sender_logo(p_)
            kinder.append(BrowseMedia(media_class=MediaClass.CHANNEL, media_content_type=MediaType.CHANNEL, media_content_id=str(p_["nummer"]), title=str(p_["name"]),
                                      can_play=True, can_expand=False, thumbnail=self.get_browse_image_url(MediaType.CHANNEL, str(p_["nummer"]), v) if v else None))
        return BrowseMedia(media_class=MediaClass.DIRECTORY, media_content_type=FAVORITEN, media_content_id="", title=str(self._w.get("name") or "WiiM"),
                           can_play=False, can_expand=True, children=kinder, children_media_class=MediaClass.DIRECTORY)

    async def async_get_browse_image(self, media_content_type: MediaType | str, media_content_id: str, media_image_id: str | None = None) -> tuple[bytes | None, str | None]:
        if media_content_type != MediaType.CHANNEL:
            return None, None
        sender = next((p_ for p_ in self._sender() if str(p_["nummer"]) == str(media_content_id)), None)
        v = self._sender_logo(sender) if sender else None
        if v is None or (media_image_id and media_image_id != v):
            return None, None
        schluessel = (int(sender["nummer"]), v)
        if schluessel not in self._logo_merk:
            if len(self._logo_merk) >= LOGOS_MERKEN:
                self._logo_merk.pop(next(iter(self._logo_merk)))
            self._logo_merk[schluessel] = await self.coordinator.api.bild(self.geraet, f=str(sender["nummer"]), v=v)
        return self._logo_merk[schluessel]

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        nummer = self._sender_nummer(media_id)
        if nummer is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unbekannte_stufe", translation_placeholders={"stufe": str(media_id)})
        await self.befehl("wiim", art="preset", wert=nummer)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"lautstaerke": self._m.get("lautstaerke"), "lautstaerke_max": self._m.get("laut_max"),
                "wiim": str(self._w.get("name") or "") if self._wiim_da else None,
                "wiim_stand": str((self._w.get("stand") or {}).get("fehler") or (self._w.get("stand") or {}).get("status") or "") if self._wiim_da else None,
                FAVORITEN: self._favoriten() if self._wiim_da else None}

    def _nur_wenn_an(self, **felder: Any) -> dict[str, Any] | None:
        return dict(felder) if self._m.get("an") is True else None

    async def async_turn_on(self) -> None:
        await self.befehl("musik", art="an", wert=1, erwartung={"an": True})

    async def async_turn_off(self) -> None:
        await self.befehl("musik", art="an", wert=0, erwartung={"an": False})

    async def async_set_volume_level(self, volume: float) -> None:
        oben = int(self._m.get("laut_max") or 24)
        wert = max(0, min(oben, round(volume * oben)))
        await self.befehl("musik", art="lautstaerke", wert=wert, erwartung=self._nur_wenn_an(lautstaerke=wert))

    async def async_volume_up(self) -> None:
        await self.befehl("musik", art="lauter", wert=0)

    async def async_volume_down(self) -> None:
        await self.befehl("musik", art="leiser", wert=0)

    async def async_mute_volume(self, mute: bool) -> None:
        await self.befehl("musik", art="stumm", wert=1 if mute else 0, erwartung=self._nur_wenn_an(stumm=bool(mute)))

    async def async_media_play(self) -> None:
        if self._quelle_wiim:
            await self.befehl("wiim", art="play", wert=0, erwartung={"an": True, "wiim_status": "play"})
        else:
            await self.befehl("musik", art="play", wert=0, erwartung={"an": True, "wiedergabe": 0})

    async def async_media_pause(self) -> None:
        if self._quelle_wiim:
            await self.befehl("wiim", art="aus", wert=0, erwartung={"an": False, "wiim_status": "pause"})
        else:
            await self.befehl("musik", art="play", wert=0, erwartung=self._nur_wenn_an(wiedergabe=1))

    async def async_media_next_track(self) -> None:
        await self.befehl("wiim" if self._quelle_wiim else "musik", art="vor", wert=0)

    async def async_media_previous_track(self) -> None:
        await self.befehl("wiim" if self._quelle_wiim else "musik", art="zurueck", wert=0)

    async def async_select_source(self, source: str) -> None:
        wert = next((w_ for n_, w_ in self._quellen() if n_ == source), None)
        if wert is not None:
            await self.befehl("musik", art="quelle", wert=wert, erwartung={"an": True, "quelle": wert})
            return
        nummer = next((int(p_["nummer"]) for p_ in self._sender() if str(p_["name"]) == source), None)
        if nummer is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unbekannte_stufe", translation_placeholders={"stufe": source})
        await self.befehl("wiim", art="preset", wert=nummer)
