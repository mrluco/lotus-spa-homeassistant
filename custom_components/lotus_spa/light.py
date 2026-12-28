from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import LotusConfigEntry, LotusKoordinator
from .entity import LotusEntitaet, nachlegen, stand_ersetzen
from .farblicht import (
    farbe_genau,
    farbe_naechste,
    farblicht,
    helligkeit_stufe,
    programm_nr,
    zonen_normal,
    zuend_stufe,
)
from .schalter import art, darf, schalter_liste
from .switch import LotusSchaltbar

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, eintrag: LotusConfigEntry, hinzufuegen: AddConfigEntryEntitiesCallback) -> None:
    nachlegen(eintrag, hinzufuegen, finden)


def finden(koordinator: LotusKoordinator) -> list[LightEntity]:
    neu: list[LightEntity] = []
    for g_, daten in (koordinator.data or {}).items():
        for s_ in schalter_liste(daten):
            if art(s_) == "licht" and darf(s_):
                stand_ersetzen(koordinator.hass, "binary_sensor", f"{g_}_stand_{s_['titel']}")
                neu.append(LotusLicht(koordinator, g_, s_["titel"]))
        fl = farblicht(daten)
        if fl.get("darf"):
            neu += [LotusFarblichtZone(koordinator, g_, str(z_["zone"])) for z_ in zonen_normal(fl)]
    return neu


class LotusLicht(LotusSchaltbar, LightEntity):
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}


class LotusFarblichtZone(LotusEntitaet, LightEntity):
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_translation_key = "farblicht"

    def __init__(self, koordinator: LotusKoordinator, geraet: str, zone: str) -> None:
        super().__init__(koordinator, geraet, f"farblicht_{zone}")
        self.zone = zone
        self._attr_translation_placeholders = {"zone": self._name_der_zone()}

    def _name_der_zone(self) -> str:
        return str(self._zone.get("name") or f"Zone {self.zone}")

    @property
    def _fl(self) -> dict[str, Any]:
        return farblicht(self.daten)

    @property
    def _zone(self) -> dict[str, Any]:
        return next((z_ for z_ in zonen_normal(self._fl) if str(z_.get("zone")) == self.zone), {})

    @property
    def available(self) -> bool:
        return super().available and bool(self._zone) and bool(self._fl.get("funktionen_da"))

    @property
    def is_on(self) -> bool:
        z = self._zone
        if not z:
            return False
        aus = bool(z.get("aus"))
        erwartet = bool(self.erwartet("aus", aus))
        if erwartet != aus:
            return not erwartet
        return not aus and int(z.get("helligkeit") or 0) > 0

    @property
    def _unbestaetigt(self) -> bool:
        z = self._zone
        gemeldet = bool(z) and not bool(z.get("aus")) and int(z.get("helligkeit") or 0) > 0
        return self.is_on != gemeldet

    @property
    def brightness(self) -> int | None:
        h = self._zone.get("helligkeit")
        return round(int(h) * 255 / 100) if h and not self._unbestaetigt else None

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        rgb = self._zone.get("rgb")
        return tuple(int(x_) for x_ in rgb) if isinstance(rgb, list) and len(rgb) == 3 and not self._unbestaetigt else None

    @property
    def effect_list(self) -> list[str]:
        return [str(p_.get("name")) for p_ in (self._fl.get("programme") or []) if isinstance(p_, dict)]

    @property
    def effect(self) -> str | None:
        p = None if self._unbestaetigt else self._zone.get("programm")
        return next((str(p_.get("name")) for p_ in (self._fl.get("programme") or []) if isinstance(p_, dict) and p_.get("nr") == p), None) if p is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        z = self._zone
        if self._unbestaetigt:
            return {"text": "", "stufe_prozent": None}
        return {"text": str(z.get("text") or ""), "stufe_prozent": z.get("helligkeit")}

    async def async_turn_on(self, **kwargs: Any) -> None:
        fl = self._fl
        zone = self._zone
        zuenden = bool(fl.get("frei")) and (bool(zone.get("aus")) or not int(zone.get("helligkeit") or 0))
        stufe = helligkeit_stufe(fl, int(kwargs[ATTR_BRIGHTNESS])) if ATTR_BRIGHTNESS in kwargs else None
        if ATTR_EFFECT in kwargs:
            nr = programm_nr(fl, str(kwargs[ATTR_EFFECT]))
            if nr is None:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unbekannte_stufe", translation_placeholders={"stufe": str(kwargs[ATTR_EFFECT])})
            await self.befehl("farblicht", art="programm", zone=self.zone, wert=nr)
            if zuenden:
                await self.befehl("farblicht", art="helligkeit", zone=self.zone, wert=stufe or zuend_stufe(fl, zone), erwartung={"aus": False})
            return
        if ATTR_RGB_COLOR in kwargs:
            rgb = tuple(int(x_) for x_ in kwargs[ATTR_RGB_COLOR])
            nr = farbe_genau(fl, rgb)
            if nr is None and fl.get("frei") and fl.get("frei_hell"):
                await self.befehl("farblicht", art="farbe_rgb", zone=self.zone, wert=list(rgb), erwartung={"aus": False} if zuenden else None,
                                  **({"hell": stufe} if stufe is not None else {}))
                return
            if nr is None and fl.get("frei"):
                await self.befehl("farblicht", art="farbe_rgb", zone=self.zone, wert=list(rgb))
            else:
                await self.befehl("farblicht", art="farbe", zone=self.zone, wert=nr if nr is not None else farbe_naechste(fl, rgb))
            if zuenden and stufe is None:
                stufe = zuend_stufe(fl, zone)
        elif stufe is None or zuenden:
            await self.befehl("farblicht", art="zone_an", zone=self.zone, wert=1, erwartung={"aus": False})
        if stufe is not None:
            await self.befehl("farblicht", art="helligkeit", zone=self.zone, wert=stufe, erwartung={"aus": False} if zuenden else None)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.befehl("farblicht", art="zone_aus", zone=self.zone, wert=0, erwartung={"aus": True})
