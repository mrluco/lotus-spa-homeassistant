from __future__ import annotations

from typing import Any


def farblicht(daten: dict[str, Any]) -> dict[str, Any]:
    fl = daten.get("farblicht")
    return fl if isinstance(fl, dict) else {}


def zonen_normal(fl: dict[str, Any]) -> list[dict[str, Any]]:
    return [z_ for z_ in (fl.get("zonen") or []) if isinstance(z_, dict) and z_.get("normal") and z_.get("zone")]


def farbe_naechste(fl: dict[str, Any], rgb: tuple[int, int, int]) -> int:
    farben = [f_ for f_ in (fl.get("farben") or []) if isinstance(f_, dict) and isinstance(f_.get("rgb"), list) and len(f_["rgb"]) == 3]
    if not farben:
        return 0
    r, g, b = (int(x_) for x_ in rgb)
    beste = min(farben, key=lambda f_: (int(f_["rgb"][0]) - r) ** 2 + (int(f_["rgb"][1]) - g) ** 2 + (int(f_["rgb"][2]) - b) ** 2)
    return int(beste.get("nr") or 0)


def farbe_genau(fl: dict[str, Any], rgb: tuple[int, int, int]) -> int | None:
    return next((int(f_.get("nr") or 0) for f_ in (fl.get("farben") or [])
                 if isinstance(f_, dict) and isinstance(f_.get("rgb"), list) and tuple(int(x_) for x_ in f_["rgb"]) == tuple(int(x_) for x_ in rgb)), None)


def zuend_stufe(fl: dict[str, Any], zone: dict[str, Any]) -> int:
    stufen = [int(s_) for s_ in (fl.get("stufen") or []) if isinstance(s_, int)]
    zuletzt = zone.get("hell_zuletzt")
    if isinstance(zuletzt, int) and zuletzt in stufen:
        return zuletzt
    return max(stufen) if stufen else 100


def zonen_sonder(fl: dict[str, Any]) -> list[dict[str, Any]]:
    return [z_ for z_ in (fl.get("zonen") or []) if isinstance(z_, dict) and not z_.get("normal") and z_.get("zone") and z_.get("funktion")]


def helligkeit_stufe(fl: dict[str, Any], brightness: int) -> int:
    stufen = [int(s_) for s_ in (fl.get("stufen") or []) if isinstance(s_, int)]
    prozent = max(1, min(100, round(brightness * 100 / 255)))
    return min(stufen, key=lambda s_: abs(s_ - prozent)) if stufen else prozent


def programm_nr(fl: dict[str, Any], name: str) -> int | None:
    return next((int(p_["nr"]) for p_ in (fl.get("programme") or []) if isinstance(p_, dict) and str(p_.get("name")) == name), None)


def musik(daten: dict[str, Any]) -> dict[str, Any]:
    m = daten.get("musik")
    return m if isinstance(m, dict) else {}


def wiim(daten: dict[str, Any]) -> dict[str, Any]:
    w = daten.get("wiim")
    return w if isinstance(w, dict) else {}
