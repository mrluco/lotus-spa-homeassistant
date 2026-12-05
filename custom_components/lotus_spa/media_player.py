from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl

from homeassistant.components.media_player import MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState, MediaType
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
                                | MediaPlayerEntityFeature.SELECT_SOURCE)

    def __init__(self, koordinator: LotusKoordinator, geraet: str) -> None:
        super().__init__(koordinator, geraet, "musik")
        self._bild_merk: tuple[str, bytes | None, str | None] | None = None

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
        return self._wiim_da and self._m.get("quelle") == LINE

    @property
    def available(self) -> bool:
        return super().available and bool(self._m)

    @property
    def state(self) -> MediaPlayerState | None:
        an = self._m.get("an")
        if an is False:
            return MediaPlayerState.OFF
        if an is None:
            return None
        if self._quelle_wiim:
            status = str(self._wiim_stand.get("status") or "")
            return MediaPlayerState.PLAYING if status == "play" else (MediaPlayerState.PAUSED if status == "pause" else MediaPlayerState.ON)
        if self._m.get("quelle") == BLUETOOTH and self._m.get("bt_verbunden"):
            return MediaPlayerState.PLAYING if self._m.get("wiedergabe") == 0 else MediaPlayerState.PAUSED
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        laut, oben = self._m.get("lautstaerke"), int(self._m.get("laut_max") or 24)
        return max(0.0, min(1.0, int(laut) / oben)) if isinstance(laut, int) and oben > 0 else None

    @property
    def is_volume_muted(self) -> bool | None:
        stumm = self._m.get("stumm")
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

    @property
    def source_list(self) -> list[str]:
        return [n_ for n_, _ in self._quellen()] + [str(p_["name"]) for p_ in self._sender()]

    @property
    def source(self) -> str | None:
        if self._m.get("an") is not True:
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

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"lautstaerke": self._m.get("lautstaerke"), "lautstaerke_max": self._m.get("laut_max"),
                "wiim": str(self._w.get("name") or "") if self._wiim_da else None,
                "wiim_stand": str((self._w.get("stand") or {}).get("fehler") or (self._w.get("stand") or {}).get("status") or "") if self._wiim_da else None}

    async def async_turn_on(self) -> None:
        await self.befehl("musik", art="an", wert=1)

    async def async_turn_off(self) -> None:
        await self.befehl("musik", art="an", wert=0)

    async def async_set_volume_level(self, volume: float) -> None:
        oben = int(self._m.get("laut_max") or 24)
        await self.befehl("musik", art="lautstaerke", wert=max(0, min(oben, round(volume * oben))))

    async def async_volume_up(self) -> None:
        await self.befehl("musik", art="lauter", wert=0)

    async def async_volume_down(self) -> None:
        await self.befehl("musik", art="leiser", wert=0)

    async def async_mute_volume(self, mute: bool) -> None:
        await self.befehl("musik", art="stumm", wert=1 if mute else 0)

    async def async_media_play(self) -> None:
        if self._quelle_wiim:
            await self.befehl("wiim", art="play", wert=0)
        else:
            await self.befehl("musik", art="play", wert=0)

    async def async_media_pause(self) -> None:
        if self._quelle_wiim:
            await self.befehl("wiim", art="aus", wert=0)
        else:
            await self.befehl("musik", art="play", wert=0)

    async def async_media_next_track(self) -> None:
        await self.befehl("wiim" if self._quelle_wiim else "musik", art="vor", wert=0)

    async def async_media_previous_track(self) -> None:
        await self.befehl("wiim" if self._quelle_wiim else "musik", art="zurueck", wert=0)

    async def async_select_source(self, source: str) -> None:
        wert = next((w_ for n_, w_ in self._quellen() if n_ == source), None)
        if wert is not None:
            await self.befehl("musik", art="quelle", wert=wert)
            return
        nummer = next((int(p_["nummer"]) for p_ in self._sender() if str(p_["name"]) == source), None)
        if nummer is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unbekannte_stufe", translation_placeholders={"stufe": source})
        await self.befehl("wiim", art="preset", wert=nummer)
