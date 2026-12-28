from datetime import timedelta
from typing import Final

from yarl import URL

DOMAIN: Final = "lotus_spa"

BASIS_URL: Final = "https://app.lotusswimspa.de"
AUTORISIEREN_URL: Final = f"{BASIS_URL}/oauth/autorisieren"
TOKEN_URL: Final = f"{BASIS_URL}/oauth/token"
API_URL: Final = f"{BASIS_URL}/api/ha/v1"
ABO_URL: Final = f"{BASIS_URL}/abo"
KOPF_FASSUNG: Final = "X-Lotus-Integration"
KOPF_SPRACHE: Final = "Accept-Language"
CLIENT_ID: Final = "lotus-spa-homeassistant"

ABFRAGE: Final = timedelta(seconds=60)
ABFRAGE_OHNE_ABO: Final = timedelta(minutes=5)
ERWARTUNG_S: Final = 15.0

HINWEIS_ABO: Final = "abo_noetig"

PFLEGELAUF_AUS: Final = "aus"

VERSION: Final = "0.6.0"
HERSTELLER: Final = "Lotus"

LESEN_AN_AUS: Final = {
    "Umwälzpumpe": "umwaelzpumpe",
    "Ozon": "ozon",
    "Feinspülung": "feinspuelung",
    "Abdeckung": "abdeckung",
    "Sparmodus der Steuerung": "sparmodus",
    "Frostschutz": "frostschutz",
    "Urlaubsmodus": "urlaubsmodus",
}
SOLAR_MODI: Final = ("aus", "beobachten", "zeitplan", "temperatur")
WP_MODI: Final = ("heat_saver", "heat_w_boost", "auto_saver", "auto_w_boost", "chill", "internal_heat")
C8Z_ZUSTAENDE: Final = ("heizt", "taut_ab", "pause", "stoerung", "aus", "bereit")
C8Z_WAHL: Final = {"modus": ("aus", "heizen", "kuehlen", "beide"), "heizstab": ("aus", "auto", "immer"), "drehzahl": ("smart", "niedrig", "hoch")}
C8Z_BEFEHL: Final = {"modus": "c8z_modus", "heizstab": "c8z_heizstab", "drehzahl": "c8z_drehzahl"}
TAGE_GRUPPEN: Final = {
    "de": {"alle": "Mo–So", "werktags": "Mo–Fr", "wochenende": "Sa–So", "mo": "Mo", "di": "Di", "mi": "Mi", "do": "Do", "fr": "Fr", "sa": "Sa", "so": "So"},
    "en": {"alle": "Mon–Sun", "werktags": "Mon–Fri", "wochenende": "Sat–Sun", "mo": "Mon", "di": "Tue", "mi": "Wed", "do": "Thu", "fr": "Fri", "sa": "Sat",
           "so": "Sun"},
}
KEINE_MELDUNG: Final = "Keine Meldung"
KONTO_URL: Final = str(URL(BASIS_URL).with_path("/konto").with_fragment("kontoabo"))
HINWEIS_ABLAUF: Final = "abo_ablauf"
HINWEIS_ZAHLUNG: Final = "zahlung"
HINWEIS_ABO_FUNKTIONEN: Final = "abo_noetig_funktionen"
HINWEIS_FUNKTIONEN: Final = "abo_funktionen"
NACHLESEN_S: Final = (2.0, 3.0, 5.0, 6.0)
ABO_FUNKTIONEN: Final = {
    "de": {"urlaub": "Urlaubsmodus", "absenkung": "Absenkung", "warm_um": "Warm etwa", "wartungspause": "Wartungspause", "badezeiten": "Badezeiten",
           "filterung": "Filterzeiten", "solar": "Heizen mit der Sonne", "verbrauch": "Energie und Kosten"},
    "en": {"urlaub": "vacation mode", "absenkung": "setback", "warm_um": "warm by about", "wartungspause": "maintenance pause", "badezeiten": "bathing times",
           "filterung": "filter times", "solar": "heating with the sun", "verbrauch": "energy and cost"},
}
ABO_ARTEN: Final = ("abo", "abo_unbefristet", "ohne_abo")
EMPFANG: Final = {"sehr gut": "sehr_gut", "gut": "gut", "schwach": "schwach", "sehr schwach": "sehr_schwach"}
WETTER_QUELLE: Final = "Deutscher Wetterdienst"
ALT_FILTERUNG: Final = "text_filterung"
LESEN_TEXT: Final = {
    "Solarenergie": "solarenergie",
    "Absenkung": "absenkung",
    "Frostrisiko": "frostrisiko",
    "Frostfühler": "frostfuehler",
}
EINSTELLUNG_FAM: Final = {
    "schalter": ("abend_zone", "wecken_licht", "wecken_licht_dunkel_zone", "wecken_licht_tag_zone", "wecken_musik", "swim_farbe", "swim_zone", "nachtruhe",
                 "nachts_ganz_ruhig", "licht_bad", "licht_waechter", "wp_rueckfall", "urlaub_alle", "schwimmpause"),
    "wahl": ("abend_zone_farbe", "abend_zone_hell", "abend_ziel", "wecken_licht_ziel", "wecken_licht_tag", "wecken_licht_dunkel_zone_farbe",
             "wecken_licht_dunkel_zone_hell", "wecken_licht_tag_zone_farbe", "wecken_licht_tag_zone_hell", "wecken_musik_tag", "wecken_musik_dunkel_quelle",
             "wecken_musik_dunkel_laut", "wecken_musik_dunkel_weg", "wecken_musik_tag_quelle", "wecken_musik_tag_laut", "wecken_musik_tag_weg", "swim_stufe",
             "swim_zone_hell", "klang_bild", "klang_filter", "ruhe_baden", "ruhe_baden_wann", "abdeckung", "licht_abschaltung"),
    "zahl": ("klang_balance", "klang_fader", "klang_bass"),
    "zeit": ("nachtruhe_von", "nachtruhe_bis"),
    "text": ("abend_zone_eigen", "wecken_licht_dunkel_zone_eigen", "wecken_licht_tag_zone_eigen", "swim_stufe_eigen"),
    "knopf": ("handpause", "wiim_erneut", "meldung_bestaetigen"),
}
HINWEIS_AUFRAEUMEN: Final = "aufraeumen"
RAUTE: Final = chr(35)
FARBMUSTER: Final = "^(" + RAUTE + "?[0-9A-Fa-f]{6})?$"
HINWEIS_ARTEN: Final = ("verbindung", "hinweis", "erinnerung", "bedienfeld", "stoerung", "ruhe", "start")
