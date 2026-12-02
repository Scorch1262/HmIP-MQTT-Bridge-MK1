# HmIP-MQTT-Bridge-MK1

Holt die Sensordaten eines **Homematic-IP-Systems mit Access Point** (HmIP-HAP2, HmIP-HAP, HmIP-HAP-B1) aus der Homematic-IP-Cloud. Das Programm zeigt sie auf einer Webseite im Netzwerk an und sendet **jeden Wert als eigenes MQTT-Topic** an einen Broker.

- Temperatur, Luftfeuchte, Ventilöffnung, Fensterzustand, Bewegung, Helligkeit, Rauch- und Wasseralarm, Leistung/Energie, Wetterstation, Batterie- und Funkstatus u. v. m.
- Räume und Namen kommen direkt aus der Homematic-IP-App
- Änderungen kommen **sofort** an (Ereignis-Verbindung), es wird nicht ständig abgefragt
- Weboberfläche im Stil der übrigen Dashboards, auch fürs Handy
- Eine einzige exe, keine Installation, nur Python-Standardbibliothek

![Übersicht der HmIP-MQTT-Bridge mit Geräten nach Räumen](docs/uebersicht.png)

> Der Access Point hat **keine lokale Schnittstelle**. Alle Daten laufen über die Homematic-IP-Cloud, die Bridge braucht also Internet. Die Schnittstelle ist inoffiziell (dieselbe, die Home Assistant und ioBroker nutzen). eQ-3 kann sie jederzeit ändern.

---

## Schnellstart

1. ZIP entpacken und `HmIP-MQTT-Bridge-MK1.exe` starten. Beim ersten Start entsteht daneben eine `config.json`.
2. Im Browser `http://<IP-des-Rechners>:8099/` öffnen. Die Adresse steht auch im Konsolenfenster.
3. **Einstellungen → MQTT-Broker**: Adresse, Port und ggf. Benutzer/Passwort eintragen und **Speichern**.
4. **Verbindung**: die **Access-Point-ID (SGTIN)** eintragen. Sie steht auf der Rückseite des Access Points, z. B. `3014-F711-A000-xxxx-xxxx-xxxx`. Ist in der App eine System-PIN gesetzt, trägst du sie ebenfalls ein.
5. **Anmelden** drücken und dann innerhalb von 3 Minuten die **Systemtaste am Access Point** kurz drücken.
6. Fertig. Die Bridge lädt alle Geräte, zeigt sie nach Räumen sortiert an und sendet die Werte per MQTT.

In der Homematic-IP-App erscheint die Bridge danach als **HmIP-MQTT-Bridge** unter den Zugriffsberechtigungen. Dort lässt sie sich jederzeit wieder entfernen.

## Als Web-App auf iPad und iPhone

In Safari die Webseite der Bridge öffnen, dann **Teilen → Zum Home-Bildschirm**. Die Bridge erscheint dort mit eigenem Symbol und dem Namen **HmIP-Bridge**. Sie startet danach im Vollbild ohne Adressleiste, wie eine App. Auch Android/Chrome („App installieren“) nutzen Symbol und Namen.

Hattest du die Seite schon vor Version 1.5.0 abgelegt, zeigt iOS noch das alte Bildschirmfoto als Symbol. Den Eintrag löschen und neu hinzufügen.

## MQTT-Topics

Standard (Basis-Topic `homematic`, Raum im Topic an):

```
homematic/<raum>/<gerät>/<wert>        z. B. homematic/wohnzimmer/wandthermostat/temperatur → 21.6
homematic/<raum>/<gerät>/verfuegbar    online / offline
homematic/<raum>/<gerät>/name          Name aus der App
homematic/<raum>/<gerät>/raum          Raum aus der App
homematic/<raum>/<gerät>/json          {"name":…,"raum":…,"temperatur":21.6,…}
homematic/wetter/<wert>                Wetter am Standort (aus der Cloud)
homematic/status                       online / offline (Last Will)
homematic/bridge/cloud                 verbunden / getrennt
homematic/bridge/access_point          online / offline (Access Point ↔ Cloud)
homematic/bridge/version               Programmversion
```

### Topics ohne Basis-Topic

- **Für alle Geräte:** Unter *Einstellungen → Topics* das Feld **Basis-Topic leer lassen**. Dann heißen die Topics z. B. `wohnzimmer/wandthermostat/temperatur`. Die Status-Topics der Bridge landen in diesem Fall unter `hmip-bridge/…` (`hmip-bridge/status`, `hmip-bridge/bridge/cloud`, …).
- **Für einzelne Geräte:** Unter *Geräte* den Haken **Ohne Basis-Topic** setzen und ein eigenes Topic eintragen, z. B. `strom/pc`. Die Werte gehen dann an `strom/pc/leistung`, `strom/pc/energie` usw., alle anderen Geräte bleiben unter dem Basis-Topic.

![Gerät mit eigenem Topic ohne Basis-Topic](docs/geraete.png)

### Kanalnamen – z. B. Ventile eines Fußbodenheizungsaktors

Geräte mit mehreren gleichartigen Kanälen haben unter *Geräte* einen Bereich **Kanalnamen**. Dazu gehören z. B. die Fußbodenheizungsaktoren HmIP-FAL230-C6/C10, HmIP-FAL24-C6/C10 und HmIP-FALMOT-C12. Dort lässt sich jeder Heizkreis einzeln benennen.

- Benannte Kanäle bekommen ein eigenes Unter-Topic, z. B. `homematic/hauswirtschaft/fussbodenheizung/bad/ventil`.
- Ein leeres Feld übernimmt den Kanalnamen aus der Homematic-IP-App.
- Kanäle ohne jeden Namen behalten ihre Nummer: `ventil_6`.
- Die Übersicht zeigt den Kanalnamen groß und die Wertart klein darunter.
- Abgewählte Werte bleiben beim Umbenennen eines Kanals abgewählt.

Für den FALMOT-C12 werden je Heizkreis zusätzlich Ventilstatus, Taupunkt- und Feuchtebegrenzer-Alarm, Frostschutz und Notbetrieb übertragen.

### Welche Werte gesendet werden

Unter *Geräte* zeigt jedes Gerät unter **Werte per MQTT senden** alle seine Werte mit dem aktuellen Inhalt. Nimm den Haken weg, wenn ein Wert nicht übertragen werden soll. Die Schnellwahl bietet **Alle**, **Keine** und **Ohne Gerätestatus**. Letzteres sendet nur die eigentlichen Messwerte, ohne Funkstärke, Duty Cycle, Batterie- und Erreichbarkeitsstatus.

- Ein abgewählter Wert wird im Broker gelöscht und taucht auch im JSON-Topic des Geräts nicht mehr auf.
- In der **Übersicht** taucht er nicht mehr auf, ebenso wie Geräte, bei denen „Per MQTT senden“ ausgeschaltet ist. Die Kennzahlen oben zählen nur die angezeigten Geräte und Werte.
- In der Werte-Tabelle bleibt er mit dem Hinweis „nicht gesendet“ stehen. Unter *Geräte* lässt er sich jederzeit wieder einschalten.
- Neue Werte, die ein Gerät später liefert, werden automatisch gesendet.
- `verfuegbar`, `name` und `raum` werden immer gesendet, solange das Gerät per MQTT eingeschaltet ist.

Umlaute werden umgeschrieben (`Büro` → `buero`). Unter **Geräte** kannst du jedem Gerät einen eigenen Namen oder ein komplett eigenes Topic geben oder es vom Senden ausnehmen. Alle Topics werden standardmäßig mit *retain* gesendet. Wird ein Gerät umbenannt, entfernt oder abgeschaltet, löscht die Bridge seine alten Topics.

### Werte (Auswahl)

| Topic | Bedeutung | Einheit |
|---|---|---|
| `temperatur` | Raum-/Sensortemperatur | °C |
| `ventiltemperatur` | Temperatur am Heizkörperthermostat | °C |
| `solltemperatur` | Solltemperatur | °C |
| `luftfeuchte` / `abs_feuchte` | relative / absolute Feuchte | % / g/m³ |
| `ventil` | Ventilöffnung | % |
| `fenster` | offen / gekippt / geschlossen | |
| `bewegung`, `anwesenheit` | Bewegungs-/Präsenzmelder | ja/nein |
| `helligkeit` | Helligkeit | lx |
| `rauchalarm` | kein Alarm / Rauchalarm / … | |
| `feuchte_erkannt`, `wasser_erkannt` | Wassermelder | ja/nein |
| `eingeschaltet`, `leistung`, `energie` | Schalt-/Messsteckdosen | – / W / kWh |
| `wind`, `regen`, `regen_heute`, `sonne` | Wettersensor | km/h / – / mm / – |
| `co2` | CO₂-Sensor | ppm |
| `batterie_schwach`, `nicht_erreichbar` | Gerätestatus | ja/nein |
| `rssi_geraet`, `rssi_ap` | Funkstärke | dBm |
| `duty_cycle`, `carrier_sense` | Funkauslastung (Access Point) | % |

Ein Feld, das in mehreren Kanälen eines Geräts vorkommt (z. B. Mehrfach-Schaltaktoren), bekommt die Kanalnummer angehängt: `eingeschaltet_1`, `eingeschaltet_2`.
Mit **Einstellungen → Auch unbekannte Rohwerte** werden zusätzlich alle übrigen Felder der Cloud gesendet, z. B. `temperature_offset`.
Ja/Nein-Werte können als `true/false`, `1/0`, `ON/OFF` oder `an/aus` gesendet werden.

## Schutz vor der Cloud-Sperre

eQ-3 sperrt IP-Adressen, die zu viele Anfragen stellen (HTTP 429, mindestens 15 Minuten). Deshalb arbeitet die Bridge sparsam:

- Den kompletten Zustand holt sie nur beim Start, nach einem Verbindungsabbruch und zusätzlich alle 6 Stunden (einstellbar). Alle Änderungen kommen über die Ereignis-Verbindung.
- Zwischen zwei Anfragen liegt mindestens 1 Sekunde. Neue Verbindungsversuche warten immer länger (8 s bis 10 min).
- Bei einer Sperre pausiert sie automatisch 15 Minuten und zeigt die Restzeit an.
- Lehnt die Cloud den Zugangsschlüssel ab (Bridge in der App entfernt), hört die Bridge sofort auf und bittet um eine neue Anmeldung.
- „Jetzt komplett abgleichen“ geht höchstens einmal pro Minute.

Die Bridge **liest nur**. Sie schaltet und stellt nichts am System, auch nicht per MQTT.

## Konfiguration (`config.json`)

Alles lässt sich über die Webseite einstellen. Die Datei liegt neben der exe:

| Bereich | Schlüssel | Bedeutung |
|---|---|---|
| `web` | `port`, `bind` | Port der Webseite (Standard 8099) |
| `hmip` | `sgtin`, `auth_token`, `client_id` | werden bei der Anmeldung automatisch gesetzt |
| | `full_sync_min` | kompletter Abgleich alle x Minuten (0 = nur bei Start/Neuverbindung, sonst 30–1440) |
| | `weather` | Wetterdaten der Cloud senden |
| | `raw_values` | unbekannte Felder mitsenden |
| | `lookup_url` | nur für den Simulator ändern |
| `mqtt` | `host`, `port`, `user`, `password`, `tls`, `client_id` | Broker |
| | `base_topic` (darf leer sein), `room_in_topic`, `retain`, `json_topic`, `bool_format`, `republish_s` | Topic-Aufbau und Sendeverhalten |
| `devices` | `<Geräte-ID>`: `name`, `topic`, `enabled`, `no_base`, `off_values` | eigene Namen/Topics je Gerät, `no_base: true` = ohne Basis-Topic, `off_values` = Liste der Werte, die nicht gesendet werden (z. B. `["rssi_geraet", "rssi_ap"]`), `channel_names` = Kanalnamen, z. B. `{"1": "Bad", "2": "Küche"}` |

Eine andere Konfigurationsdatei lässt sich als Parameter übergeben: `HmIP-MQTT-Bridge-MK1.exe D:\pfad\config.json`.

> `config.json` enthält den Zugangsschlüssel zur Cloud. Die Datei also nicht weitergeben.

## Ohne Access Point ausprobieren – Simulator

Im Ordner `tools` liegt ein Simulator der Homematic-IP-Cloud mit Beispielgeräten, die regelmäßig ihre Werte ändern:

```
python tools/hmip_cloud_simulator.py 8443
```

In `config.json` dann `"lookup_url": "http://localhost:8443/getHost"` eintragen, die Bridge starten und unter **Verbindung** mit der ID `3014-F711-A000-0000-0000-C0DE` anmelden. Die „Systemtaste“ gilt nach 5 Sekunden als gedrückt.

## Unter Linux / auf dem Raspberry Pi

Python 3.8 oder neuer genügt, weitere Pakete braucht es nicht:

```
python3 app.py
```

## Selbst bauen

Der GitHub-Actions-Workflow `.github/workflows/build-exe.yml` läuft bei jedem Push. Er führt die Tests aus, baut mit PyInstaller die exe und packt sie mit README, Beispielkonfiguration und Simulator in eine ZIP. Ist die Versionsnummer (`APP_VERSION` in `app.py`) neu, legt er zusätzlich ein Release an.

Tests lokal: `python -m unittest discover -s tests -v`

## Fehlersuche

| Meldung | Ursache / Lösung |
|---|---|
| *Access Point … ist der Cloud nicht bekannt* | SGTIN falsch abgetippt? Steht auf der Rückseite, 24 Zeichen aus 0–9 und A–F. |
| *Anfrage abgelehnt – System-PIN* | In der App ist eine System-PIN gesetzt. Trage sie im Feld PIN ein. |
| *Systemtaste wurde nicht … gedrückt* | Taste innerhalb von 3 Minuten nach „Anmelden“ kurz drücken. |
| *Cloud lehnt den Zugangsschlüssel ab* | Die Bridge wurde in der App entfernt. Melde sie unter „Verbindung“ neu an. |
| *Cloud-Sperre (HTTP 429)* | Zu viele Anfragen von dieser IP, auch von anderen Programmen. Die Bridge wartet automatisch. |
| *Access Point nicht mit der Cloud verbunden* | Strom und Netzwerkkabel des Access Points prüfen. |
