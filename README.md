<p align="center"><img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/logo.png" alt="Lotus" width="120"></p>

<h1 align="center">Lotus Spa für Home Assistant</h1>

<p align="center">Dein Spa aus der Lotus-App in Home Assistant, mit denselben Rechten wie in der App.</p>

<p align="center">
<a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Default-41BDF5.svg" alt="HACS Default"></a>
<a href="https://github.com/mrluco/lotus-spa-homeassistant/releases"><img src="https://img.shields.io/github/v/release/mrluco/lotus-spa-homeassistant" alt="Release"></a>
<a href="https://github.com/mrluco/lotus-spa-homeassistant/blob/main/LICENSE"><img src="https://img.shields.io/github/license/mrluco/lotus-spa-homeassistant" alt="Lizenz"></a>
</p>

<p align="center">
<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=mrluco&repository=lotus-spa-homeassistant&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open a repository inside the Home Assistant Community Store."></a>
<a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=lotus_spa"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Open your Home Assistant instance and start setting up a new integration."></a>
</p>

<p align="center"><b>Deutsch</b> · <a href="https://github.com/mrluco/lotus-spa-homeassistant/blob/main/README.en.md">English</a></p>

| | | | |
|:---:|:---:|:---:|:---:|
| <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/ha-geraet.png" width="200" alt="Gerät"> | <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/ha-steuerung.png" width="200" alt="Steuerung"> | <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/ha-wartung.png" width="200" alt="Wartung und Pläne"> | <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/ha-energie.png" width="200" alt="Energie und Konto"> |
| Gerät | Steuerung | Wartung und Pläne | Energie und Konto |

## Was du mit dem Abo bekommst

- **Bedienen:** Wunschtemperatur, Badewarm, Heizmodus, Pumpen, Blower und Licht, Urlaubsmodus, Absenkung und Abendlicht; Farblicht je Zone und die Musikanlage mit WiiM, wo dein Spa sie hat. Eine Pumpe mit zwei Stufen bietet „Niedrig“ und „Hoch“.
- **Sehen:** Wassertemperatur, Außentemperatur, Filterung, Meldungen mit dem Text aus der App, „Warm etwa (geschätzt)“ beim Aufheizen.
- **Planen:** Badezeiten, Filterzeiten und Solar-Betriebsart. Eine Änderung in Home Assistant ist dieselbe wie in der App.
- **Pflegen:** Pflegelauf mit Dauer, Wartungspause, Wartungsaufgaben mit Termin und Knopf „erledigt“.
- **Verbrauch:** Energie für das Energie-Dashboard, Leistung und geschätzte Kosten von heute. Beckeninhalt und Strompreis kannst du hier ändern.
- **Lotus Box und Konto:** Verbindung und WLAN-Empfang der Box, dein Abo und bis wann es gilt.

Schalten kannst du nur, was du auch in der App schalten darfst. Jeder Befehl steht im Protokoll deiner Anlage mit „Home Assistant“.

Ohne Abo zeigt Home Assistant deinen Spa als „nicht verfügbar“ und unter Einstellungen › Reparaturen einen Hinweis, was das Abo dazubringt. In der Lotus-App bedienst du deinen Spa weiter wie gewohnt.

<details>
<summary>Alle Entitäten im Einzelnen</summary>

| Entität | Was sie zeigt oder tut |
|---|---|
| Thermostat (heißt wie dein Spa) | Wassertemperatur, Wunschtemperatur, ob gerade geheizt wird; die Wunschtemperatur geht sofort an die Steuerung, wie das Wählrad der App |
| Badewarm | die Temperatur für die Badezeiten, solange Lotus die Temperatur regelt; dieselbe Zahl wie in der Inbetriebnahme der App |
| Pumpen und Blower | an und aus; eine Pumpe mit zwei Stufen bietet „Niedrig“ und „Hoch“ an (Einschalten = erste Stufe) |
| Licht | an und aus |
| Farblicht (Chromazon3) | je Zone ein Licht wie die Kachel der App: an und aus, eine der acht Farben, acht Helligkeitsstufen, die Programme Farbrad, Party und Lounge als Effekt; dazu der Schalter „Farblicht“ (Aus, oder An wie zuvor) |
| Musik | die Musikanlage deines Spas als Medienplayer: an und aus, Quelle Bluetooth oder WiiM (Line), Lautstärke 0–24 als Regler, Stumm, Play, Pause, Titel vor und zurück; mit WiiM Titel, Künstler und Cover, die Favoriten des WiiM als Quellen (Pause hält den WiiM an und schaltet die Musikanlage aus, wie in der App) |
| Heizmodus | die Modi deiner Steuerung, wie in der App; auch am Thermostat als Voreinstellung |
| Schwimmen, Schwimmprogramm, Schwimmstufe, Belastung, Schwimmzeit | die Gegenstromanlage starten und beenden und die Auswahl wie in der Schwimmkarte der App; eine in der App festgelegte Höchststufe gilt auch hier |
| Wärmepumpe | der Modus deiner Wärmepumpe wie in der App, zum Beispiel Eco Heat, Smart Heat oder Elektro; nur an Spas, an denen die App ihn schalten lässt; schaltest du den Modus mit einer eigenen Automation, lass in der App „Boost mit Sonne“ aus, sonst stellen zwei Automatiken am selben Modus |
| Wärmepumpe (Clim8Zone) | was die Wärmepumpe gerade tut (heizt, taut ab, macht Pause, Störung, aus, bereit); dazu „Modus Wärmepumpe“, „Heizstab“ und „Drehzahl Wärmepumpe“ wie die Kacheln der App: zum Wählen, wenn die App sie dich schalten lässt, sonst zum Ansehen; mit dem Abo dazu die Messwerte (Wasser rein und raus, Unterschied, Luft, Lüfter, Verdichter, Abtauungen heute, letzte Meldung) als Diagnose, genau wie die App sie dir zeigt |
| Pflegelauf | starten (pH plus, pH minus, Chlor/SWT, Sonstiges) und beenden; dazu „Pflegelauf Dauer“ für den nächsten Lauf und „Pflegelauf endet“ |
| Wartungspause | anhalten und wieder starten wie in der App, mit „Wartungspause endet“; bei Frostgefahr startet sie nicht, der Frostschutz hat Vorrang |
| Urlaubsmodus, Urlaubstemperatur | ein- und ausschalten und die Temperatur im Urlaub, wie die Kachel der App |
| Absenkung | Aus, An oder Automatisch und um wie viel Grad; im Urlaub gilt die Urlaubstemperatur |
| Abendlicht | Licht geht bei einem Bad nach Sonnenuntergang von selbst an, wenn dein Spa Licht hat |
| Badeerkennung | welche Geräte als „Baden“ zählen |
| Filterung | ob die Filterung gerade läuft, dazu der Satz aus der App |
| Verbindung | ob dein Spa mit Lotus verbunden ist |
| Wassertemperatur, Solltemperatur | als Sensoren, auch für Verlauf und Statistik |
| Heizung, Umwälzpumpe, Ozon, Feinspülung, Abdeckung, Sparmodus, Frostschutz, Urlaubsmodus | Zustand wie in der App, soweit deine Steuerung ihn meldet |
| Solarenergie, Absenkung | der Satz aus der App |
| Meldung, Meldungstext | ob dein Spa gerade etwas meldet, mit demselben Text wie in der App („Keine Meldung“, wenn alles in Ordnung ist) |
| Badezeiten | Beginn und Ende deiner Badezeiten, änderbar wie in der App |
| Nächste Badezeit | Beginn und Ende der laufenden oder nächsten Badezeit |
| Solar-Betriebsart | wie in der App, zum Beispiel „Solar führt“ |
| Grund der Solltemperatur | derselbe Satz wie in der App, zum Beispiel „Badezeit, gehalten auf 38,0 °C“ |
| Filterblock | der laufende Filterblock, dazu die Filterläufe von heute |
| Filterzeiten | Beginn und Ende je Filterlauf; eine Änderung übernimmt Lotus zum nächsten Beginn, nie sofort. Solange „Solar führt“, nur zum Ansehen |
| Wartung | je Aufgabe aus der App: nächster Termin, ob sie fällig ist, und ein Knopf „erledigt“; ruht eine Erinnerung deiner Steuerung (zum Beispiel bei chlorfreier Pflege), steht das mit dem Grund dabei; hat deine Steuerung ihre Erinnerungen noch nicht gemeldet, steht dort, was du tun kannst |
| Außentemperatur | der Wert aus der App (Deutscher Wetterdienst) |
| Warm etwa (geschätzt) | wann dein Wasser etwa warm ist, solange geheizt wird, dieselbe Zeit wie in der App; dauert es länger als eine Woche, steht das im Text |
| Energie, Leistung, Kosten heute | wie die Verbrauchsseite der App: Energie dieses Jahres für das Energie-Dashboard, Leistung jetzt, Kosten heute (geschätzt) |
| Beckeninhalt, Strompreis | ansehen und ändern wie in der App; eine Änderung gilt auch dort |
| Lotus Box | nur wenn dein Spa über eine Lotus Box verbunden ist: Verbindung und WLAN-Empfang, dazu WLAN-Name und Signal, soweit du sie in der App siehst |
| Energie, Sonne und Netz heute, Sonnenanteil, Kosten und Sonne dieses Jahr | wie die Verbrauchsseite der App, geschätzt |
| Farblicht: eigene Farbe, Störung, Anzeige | am Farbwähler jeden Ton wählen (eine der acht Farben bleibt die gespeicherte Farbe); „Farblicht Störung“ meldet einen Fehler am Lichtstrang; Zonen mit eigener Aufgabe (Status, Wassertemperatur) als Anzeige |
| Abendlicht je Zone | je Zone An oder Aus, Farbe, eigene Farbe und Helligkeit, dazu „Abendlicht schaltet“ (Licht, Farblicht oder beide); viele dieser Einstellungen sind zuerst ausgeblendet und lassen sich am Gerät einblenden |
| Licht und Musik beim Aufwecken des Displays | was dein Spa einschaltet, wenn das Display aufwacht: An oder Aus, tagsüber wie nachts oder anders, je Zone Farbe und Helligkeit, Quelle und Lautstärke |
| Farbe folgt der Schwimmstufe | An oder Aus, welche Zonen mitmachen, Farbe je Stufe und Helligkeit je Zone |
| Klang | Balance, Fader, Bass, Klangbild und Filter der Musikanlage |
| Nachtruhe, Nachts ganz ruhig, Ruhe beim Baden | wie in den Einstellungen der App; der Frostschutz hat immer Vorrang |
| Abdeckung | „Zu“ oder „Offen“ melden wie mit der Kachel der App |
| Hinweise | wie viele Hinweise die App gerade zeigt, mit Art und Text; dazu der Knopf „Meldung bestätigen“, wenn die App ihn anbietet |
| Einmalige Badezeiten, Intensivfilterung | Zustand als Sensor; eintragen, starten und beenden über die Aktionen „Einmal baden“, „Intensivfilterung starten“ und „Intensivfilterung beenden“ |
| Badezeit anlegen und entfernen | über die Aktionen „Badezeit anlegen“ und „Badezeit entfernen“; neue und entfernte Blöcke erscheinen ohne Neuladen |
| Filterzeit anlegen und entfernen | über die Aktionen „Filterzeit anlegen“ und „Filterzeit entfernen“; Lotus stellt zum nächsten Blockbeginn um, nichts spült sofort. Bis dahin trägt die Filterzeit das Attribut „Vorgemerkt“. Nur an Steuerungen an der Lotus-Box oder am lokalen Modul |
| Weiteres | Schwimmpause, eigenes Schwimmprogramm (Aktion), Dauer der Wartungspause, „Zurück zur Automatik“, Rückfall auf den Heizstab, Frostrisiko, Urlaub für alle Geräte, Selbstabschaltung Licht, Licht beim Baden, Lichtwächter, „WiiM erneut versuchen“ |
| Lotus Konto | dein Abo und bis wann es gilt (bei einem Abo ohne Ende entfällt das Datum) |

Badezeiten, Filterzeiten und Betriebsart ändert Home Assistant höchstens viermal am Tag, in der App jederzeit. Aufgaben anlegen oder löschen geht in der App. Was du in der App nur ansehen kannst, erscheint in Home Assistant als Anzeige.

</details>

## Voraussetzungen

- ein Lotus-Konto mit gültigem Abo
- Home Assistant 2026.10 oder neuer
- „My Home Assistant“ ist eingeschaltet (Standard). Die Anmeldung kehrt darüber zu deinem Home Assistant zurück.

## Installation

Mit den beiden Knöpfen oben:

1. Der erste Knopf öffnet das Repository in HACS. Auf „Herunterladen“ tippen, dann Home Assistant neu starten.
2. Der zweite Knopf startet die Einrichtung. Auf der Lotus-Seite anmelden wie in der App und auf „Verbinden“ tippen.

Ohne Knöpfe:

1. HACS öffnen › nach „Lotus Spa“ suchen.
2. „Lotus Spa“ herunterladen und Home Assistant neu starten.
3. Einstellungen › Geräte & Dienste › „Integration hinzufügen“ › „Lotus Spa“.
4. Die Lotus-Anmeldeseite öffnet sich. Melde dich an wie in der App und tippe auf „Verbinden“.
5. Jeder Spa deines Kontos erscheint als eigenes Gerät.

Die Knöpfe findest du auch in der Lotus-App unter Konto › Home Assistant.

## Abo

Home Assistant gehört zum Lotus-Abo. Endet das Abo, zeigt Home Assistant deinen Spa als „nicht verfügbar“, und deine Automationen schalten in dieser Zeit nichts. Kurz vor dem Ablauf und bei einer offenen Zahlung steht ein Hinweis unter Einstellungen › Reparaturen. Mit einem gültigen Abo geht es spätestens nach 5 Minuten weiter.

Trennen kannst du die Verbindung jederzeit in der Lotus-App unter Konto › Home Assistant. Eine Verbindung, die 90 Tage nicht genutzt wird, löst Lotus von selbst.

## Datenschutz

Home Assistant speichert kein Passwort, nur einen Schlüssel, den Lotus ausstellt und den du jederzeit widerrufen kannst. Übertragen werden nur die Werte und Befehle deiner eigenen Anlagen, auf Abruf deines Home Assistant: einmal pro Minute und kurz nach einem Befehl. Auch das Cover lädt dein Home Assistant über Lotus, nie direkt bei einem Radio- oder Musikdienst.

## Die Lotus-App

| | | |
|:---:|:---:|:---:|
| <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/bedienung.png" width="160" alt="Bedienung"> | <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/heizen.png" width="160" alt="Heizen"> | <img src="https://raw.githubusercontent.com/mrluco/lotus-spa-homeassistant/main/bilder/verbrauch.png" width="160" alt="Verbrauch"> |
| Bedienung | Heizen | Verbrauch |

Musteranlage, Werte simuliert. [Live-Demo ansehen](https://app.lotusswimspa.de/demo)

## Hilfe

Fehler in der Integration meldest du hier unter [Issues](https://github.com/mrluco/lotus-spa-homeassistant/issues). Fragen zu deinem Spa und deinem Abo beantwortet dein Lotus-Fachhändler.
