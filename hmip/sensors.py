"""Übersetzt den Zustand aus der Homematic-IP-Cloud in Messwerte.

Jedes Gerät hat "functionalChannels" (Kanal 0 = Gerätestatus wie Batterie,
Funkstärke, Erreichbarkeit; ab Kanal 1 die eigentlichen Sensoren/Aktoren).
Bekannte Felder bekommen einen deutschen Namen, eine Einheit und ein
kurzes MQTT-Topic. Unbekannte Felder können optional roh gesendet werden.
"""
import math
import re

_UML = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "ae", "Ö": "oe", "Ü": "ue", "ß": "ss"})

WINDOW = {"OPEN": "offen", "CLOSED": "geschlossen", "TILTED": "gekippt"}
SMOKE = {"IDLE_OFF": "kein Alarm", "PRIMARY_ALARM": "Rauchalarm", "INTRUSION_ALARM": "Einbruchalarm",
         "SECONDARY_ALARM": "Alarm (anderer Melder)"}
DOOR = {"CLOSED": "geschlossen", "OPEN": "offen", "VENTILATION_POSITION": "Lüftungsstellung",
        "POSITION_UNKNOWN": "unbekannt"}
VALVE = {"ADAPTION_DONE": "bereit", "ADAPTION_IN_PROGRESS": "Adaption läuft", "ADJUSTMENT_TOO_BIG": "Stellweg zu groß",
         "ADJUSTMENT_TOO_SMALL": "Stellweg zu klein", "ERROR_POSITION": "Fehler Ventilposition",
         "RUN_TO_START": "fährt an", "STATE_NOT_AVAILABLE": "nicht verfügbar", "TOO_TIGHT": "Ventil zu fest",
         "WAIT_FOR_ADAPTION": "wartet auf Adaption"}
LOCK = {"LOCKED": "verriegelt", "UNLOCKED": "entriegelt", "OPEN": "geöffnet", "NONE": "–"}
WEATHER = {
    "CLEAR": "klar", "LIGHT_CLOUDY": "leicht bewölkt", "CLOUDY": "bewölkt", "CLOUDY_WITH_RAIN": "bewölkt mit Regen",
    "CLOUDY_WITH_SNOW_RAIN": "bewölkt mit Schneeregen", "HEAVILY_CLOUDY": "stark bewölkt",
    "HEAVILY_CLOUDY_WITH_RAIN": "stark bewölkt mit Regen", "HEAVILY_CLOUDY_WITH_STRONG_RAIN": "starker Regen",
    "HEAVILY_CLOUDY_WITH_SNOW": "Schnee", "HEAVILY_CLOUDY_WITH_SNOW_RAIN": "Schneeregen",
    "HEAVILY_CLOUDY_WITH_THUNDER": "Gewitter", "HEAVILY_CLOUDY_WITH_RAIN_AND_THUNDER": "Gewitter mit Regen",
    "FOGGY": "Nebel", "STRONG_WIND": "starker Wind", "UNKNOWN": "unbekannt",
}

# Feld → (Topic-Schlüssel, Bezeichnung, Einheit, Art, Nachkommastellen, Faktor/Übersetzung)
FIELDS = {
    # Klima
    "actualTemperature": ("temperatur", "Temperatur", "°C", "num", 1, None),
    "valveActualTemperature": ("ventiltemperatur", "Temperatur am Ventil", "°C", "num", 1, None),
    "setPointTemperature": ("solltemperatur", "Solltemperatur", "°C", "num", 1, None),
    "humidity": ("luftfeuchte", "Luftfeuchte", "%", "num", 0, None),
    "vaporAmount": ("abs_feuchte", "Absolute Feuchte", "g/m³", "num", 1, None),
    "carbonDioxideConcentration": ("co2", "CO₂", "ppm", "num", 0, None),
    "co2Concentration": ("co2", "CO₂", "ppm", "num", 0, None),
    "temperatureExternalOne": ("temperatur_extern_1", "Temperatur extern 1", "°C", "num", 1, None),
    "temperatureExternalTwo": ("temperatur_extern_2", "Temperatur extern 2", "°C", "num", 1, None),
    "temperatureExternalDelta": ("temperatur_differenz", "Temperaturdifferenz", "K", "num", 1, None),
    "soilMoisture": ("bodenfeuchte", "Bodenfeuchte", "%", "num", 0, None),
    "soilTemperature": ("bodentemperatur", "Bodentemperatur", "°C", "num", 1, None),
    # Heizung
    "valvePosition": ("ventil", "Ventilöffnung", "%", "num", 0, 100),
    "valveState": ("ventil_status", "Ventilstatus", "", "text", 0, VALVE),
    "dewPointAlarmActive": ("taupunktalarm", "Taupunktalarm", "", "bool", 0, None),
    "emergencyOperationActive": ("notbetrieb", "Notbetrieb", "", "bool", 0, None),
    "frostProtectionActive": ("frostschutz", "Frostschutz aktiv", "", "bool", 0, None),
    "humidityLimiterAlarm": ("feuchtealarm", "Feuchtebegrenzer Alarm", "", "bool", 0, None),
    "humidityLimiterPreAlarm": ("feuchte_voralarm", "Feuchtebegrenzer Voralarm", "", "bool", 0, None),
    # Fenster, Türen, Bewegung
    "windowState": ("fenster", "Fenster", "", "text", 0, WINDOW),
    "doorState": ("tor", "Tor", "", "text", 0, DOOR),
    "lockState": ("schloss", "Schloss", "", "text", 0, LOCK),
    "motionDetected": ("bewegung", "Bewegung", "", "bool", 0, None),
    "presenceDetected": ("anwesenheit", "Anwesenheit", "", "bool", 0, None),
    "accelerationSensorTriggered": ("erschuetterung", "Erschütterung", "", "bool", 0, None),
    "sabotage": ("sabotage", "Sabotage", "", "bool", 0, None),
    "absoluteAngle": ("winkel", "Winkel", "°", "num", 0, None),
    # Licht
    "illumination": ("helligkeit", "Helligkeit", "lx", "num", 1, None),
    "currentIllumination": ("helligkeit", "Helligkeit", "lx", "num", 1, None),
    "averageIllumination": ("helligkeit_mittel", "Helligkeit Mittel", "lx", "num", 1, None),
    "lowestIllumination": ("helligkeit_min", "Helligkeit min.", "lx", "num", 1, None),
    "highestIllumination": ("helligkeit_max", "Helligkeit max.", "lx", "num", 1, None),
    # Wasser, Rauch
    "moistureDetected": ("feuchte_erkannt", "Feuchte erkannt", "", "bool", 0, None),
    "waterlevelDetected": ("wasser_erkannt", "Wasser erkannt", "", "bool", 0, None),
    "smokeDetectorAlarmType": ("rauchalarm", "Rauchmelder", "", "text", 0, SMOKE),
    "chamberDegraded": ("rauchkammer_verschmutzt", "Rauchkammer verschmutzt", "", "bool", 0, None),
    # Wetterstation
    "windSpeed": ("wind", "Wind", "km/h", "num", 1, None),
    "raining": ("regen", "Regen", "", "bool", 0, None),
    "rainCounter": ("regen_menge", "Regenmenge", "mm", "num", 1, None),
    "todayRainCounter": ("regen_heute", "Regen heute", "mm", "num", 1, None),
    "yesterdayRainCounter": ("regen_gestern", "Regen gestern", "mm", "num", 1, None),
    "totalRainCounter": ("regen_gesamt", "Regen gesamt", "mm", "num", 1, None),
    "sunshine": ("sonne", "Sonne", "", "bool", 0, None),
    "todaySunshineDuration": ("sonne_heute", "Sonne heute", "min", "num", 0, None),
    "yesterdaySunshineDuration": ("sonne_gestern", "Sonne gestern", "min", "num", 0, None),
    "totalSunshineDuration": ("sonne_gesamt", "Sonne gesamt", "min", "num", 0, None),
    "storm": ("sturm", "Sturm", "", "bool", 0, None),
    # Schalten, Messen
    "on": ("eingeschaltet", "Eingeschaltet", "", "bool", 0, None),
    "currentPowerConsumption": ("leistung", "Leistung", "W", "num", 1, None),
    "energyCounter": ("energie", "Energie", "kWh", "num", 3, None),
    "supplyVoltage": ("spannung", "Spannung", "V", "num", 1, None),
    "dimLevel": ("dimmer", "Dimmer", "%", "num", 0, 100),
    "shutterLevel": ("rollladen", "Behang (geschlossen)", "%", "num", 0, 100),
    "slatsLevel": ("lamellen", "Lamellen", "%", "num", 0, 100),
    # Gerätestatus (Kanal 0)
    "lowBat": ("batterie_schwach", "Batterie schwach", "", "bool", 0, None),
    "unreach": ("nicht_erreichbar", "Nicht erreichbar", "", "bool", 0, None),
    "rssiDeviceValue": ("rssi_geraet", "Funk Gerät", "dBm", "num", 0, None),
    "rssiPeerValue": ("rssi_ap", "Funk Access Point", "dBm", "num", 0, None),
    "dutyCycle": ("duty_cycle_limit", "Duty-Cycle-Limit", "", "bool", 0, None),
    "dutyCycleLevel": ("duty_cycle", "Duty Cycle", "%", "num", 1, None),
    "carrierSense": ("carrier_sense", "Carrier Sense", "%", "num", 1, None),
    "configPending": ("konfig_ausstehend", "Konfiguration ausstehend", "", "bool", 0, None),
    "deviceOverheated": ("ueberhitzt", "Überhitzt", "", "bool", 0, None),
    "deviceOverloaded": ("ueberlastet", "Überlastet", "", "bool", 0, None),
    "deviceUndervoltage": ("unterspannung", "Unterspannung", "", "bool", 0, None),
    "operationLockActive": ("bediensperre", "Bediensperre", "", "bool", 0, None),
}

WEATHER_FIELDS = {
    "temperature": ("temperatur", "Temperatur", "°C", "num", 1, None),
    "minTemperature": ("temperatur_min", "Temperatur min.", "°C", "num", 1, None),
    "maxTemperature": ("temperatur_max", "Temperatur max.", "°C", "num", 1, None),
    "humidity": ("luftfeuchte", "Luftfeuchte", "%", "num", 0, None),
    "vaporAmount": ("abs_feuchte", "Absolute Feuchte", "g/m³", "num", 1, None),
    "windSpeed": ("wind", "Wind", "km/h", "num", 1, None),
    "windDirection": ("windrichtung", "Windrichtung", "°", "num", 0, None),
    "weatherCondition": ("wetterlage", "Wetterlage", "", "text", 0, WEATHER),
}

# Felder, die nie als Messwert taugen (auch nicht im Rohmodus)
IGNORE = {
    "index", "groupIndex", "label", "functionalChannelType", "deviceId", "channelRole", "groups",
    "supportedOptionalFeatures", "id", "homeId", "type", "channelActionsAvailable",
}

TYPE_NAMES = {
    "HEATING_THERMOSTAT": "Heizkörperthermostat", "HEATING_THERMOSTAT_COMPACT": "Heizkörperthermostat",
    "HEATING_THERMOSTAT_EVO": "Heizkörperthermostat", "HEATING_THERMOSTAT_THREE": "Heizkörperthermostat",
    "WALL_MOUNTED_THERMOSTAT_PRO": "Wandthermostat", "WALL_MOUNTED_THERMOSTAT_BASIC_HUMIDITY": "Wandthermostat",
    "BRAND_WALL_MOUNTED_THERMOSTAT": "Wandthermostat",
    "TEMPERATURE_HUMIDITY_SENSOR": "Temperatur-/Feuchtesensor", "TEMPERATURE_HUMIDITY_SENSOR_DISPLAY": "Temperatur-/Feuchtesensor",
    "TEMPERATURE_HUMIDITY_SENSOR_OUTDOOR": "Temperatur-/Feuchtesensor außen",
    "SHUTTER_CONTACT": "Fensterkontakt", "SHUTTER_CONTACT_INVISIBLE": "Fensterkontakt", "SHUTTER_CONTACT_MAGNETIC": "Fensterkontakt",
    "SHUTTER_CONTACT_OPTICAL_PLUS": "Fensterkontakt", "ROTARY_HANDLE_SENSOR": "Fenstergriffsensor",
    "MOTION_DETECTOR_INDOOR": "Bewegungsmelder", "MOTION_DETECTOR_OUTDOOR": "Bewegungsmelder außen",
    "MOTION_DETECTOR_PUSH_BUTTON": "Bewegungsmelder", "PRESENCE_DETECTOR_INDOOR": "Präsenzmelder",
    "SMOKE_DETECTOR": "Rauchmelder", "WATER_SENSOR": "Wassersensor",
    "PLUGABLE_SWITCH": "Schaltsteckdose", "PLUGABLE_SWITCH_MEASURING": "Schaltsteckdose mit Messung",
    "LIGHT_SENSOR": "Lichtsensor", "WEATHER_SENSOR": "Wettersensor", "WEATHER_SENSOR_PLUS": "Wettersensor",
    "WEATHER_SENSOR_PRO": "Wettersensor", "HOME_CONTROL_ACCESS_POINT": "Access Point",
    "ACCESS_POINT": "Access Point", "TORMATIC_MODULE": "Torantrieb", "TILT_VIBRATION_SENSOR": "Neigungssensor",
    "ACCELERATION_SENSOR": "Beschleunigungssensor", "ENERGY_SENSORS_INTERFACE": "Stromzähler-Sensor",
    "FLOOR_TERMINAL_BLOCK_6": "Fußbodenheizungsaktor", "FLOOR_TERMINAL_BLOCK_8": "Fußbodenheizungsaktor",
    "FLOOR_TERMINAL_BLOCK_10": "Fußbodenheizungsaktor", "FLOOR_TERMINAL_BLOCK_12": "Fußbodenheizungsaktor",
    "WIRED_FLOOR_TERMINAL_BLOCK_6": "Fußbodenheizungsaktor", "WIRED_FLOOR_TERMINAL_BLOCK_10": "Fußbodenheizungsaktor",
    "WIRED_FLOOR_TERMINAL_BLOCK_12": "Fußbodenheizungsaktor",
}


def slugify(text):
    s = (text or "").translate(_UML).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "geraet"


def topic_part(text):
    """Bereinigt einen vom Nutzer vergebenen Topic-Teil (keine Wildcards, kein führendes /)."""
    s = (text or "").strip().replace("#", "").replace("+", "")
    s = re.sub(r"/+", "/", s).strip("/")
    return s


def _camel_key(name):
    s = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()
    return re.sub(r"[^a-z0-9_]+", "_", s).strip("_") or "wert"


def _convert(raw, spec):
    _key, _label, _unit, kind, dec, extra = spec
    if raw is None:
        return None
    if kind == "bool":
        return bool(raw) if isinstance(raw, (bool, int)) else None
    if kind == "text":
        if isinstance(extra, dict):
            return extra.get(str(raw), str(raw))
        return str(raw)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    v = float(raw) * (extra if isinstance(extra, (int, float)) else 1)
    if math.isnan(v) or math.isinf(v):
        return None
    return int(round(v)) if dec <= 0 else round(v, dec)


def _raw_value(v):
    if isinstance(v, bool):
        return "bool", v
    if isinstance(v, (int, float)):
        return "num", v
    if isinstance(v, str):
        return "text", v
    return None, None


def rooms(groups):
    """deviceId → Raumname aus den META-Gruppen (Räume in der App)."""
    out = {}
    for g in (groups or {}).values():
        if not isinstance(g, dict) or g.get("type") != "META":
            continue
        for ch in g.get("channels") or []:
            did = ch.get("deviceId") if isinstance(ch, dict) else None
            if did and did not in out:
                out[did] = g.get("label") or ""
    return out


def _sorted_channels(channels):
    out = []
    for ch_key in sorted(channels, key=lambda k: int(k) if str(k).isdigit() else 0):
        ch = channels[ch_key]
        if isinstance(ch, dict):
            out.append((ch.get("index", int(ch_key) if str(ch_key).isdigit() else 0), ch))
    return out


def _values(channels, table, raw_mode, names=None, multi=False):
    """Liefert die Messwerte aller Kanäle.
    names: {kanalnummer: name} – benannte Kanäle bekommen <name>/<wert> als Schlüssel,
    sonst bekommen doppelte Schlüssel _<kanal>. multi=True (mehrkanaliges Gerät):
    unbenannte Kanäle ab 1 tragen immer _<kanal>, damit Topics eindeutig und stabil bleiben."""
    names = names or {}
    found = []
    for idx, ch in _sorted_channels(channels):
        seen_keys = set()
        for field, raw in ch.items():
            spec = table.get(field)
            if spec:
                if spec[0] in seen_keys:      # z. B. illumination + currentIllumination
                    continue
                val = _convert(raw, spec)
                if val is None:
                    continue
                seen_keys.add(spec[0])
                found.append({"key": spec[0], "label": spec[1], "unit": spec[2], "kind": spec[3],
                              "value": val, "field": field, "channel": idx})
            elif raw_mode and field not in IGNORE:
                kind, val = _raw_value(raw)
                if kind is None:
                    continue
                found.append({"key": _camel_key(field), "label": field, "unit": "", "kind": kind,
                              "value": val, "field": field, "channel": idx, "raw": True})
    for v in found:
        n = names.get(v["channel"])
        if n:
            v["channel_name"] = n
            v["base_label"] = v["label"]
            v["key"] = f"{slugify(n)}/{v['key']}"
            v["label"] = f"{n} · {v['label']}"
        elif multi and v["channel"] > 0:
            v["key"] = f"{v['key']}_{v['channel']}"
            v["channel_name"] = f"Kanal {v['channel']}"
            v["base_label"] = v["label"]
            v["label"] = f"Kanal {v['channel']} · {v['label']}"
            v["fixed"] = True
    counts = {}
    for v in found:
        counts[v["key"]] = counts.get(v["key"], 0) + 1
    for v in found:
        if counts[v["key"]] > 1 and not v.pop("fixed", False):
            v["key"] = f"{v['key']}_{v['channel']}"
        v.pop("fixed", None)
    return found


def channel_info(channels, own_names=None):
    """Kanäle mit Messwerten (ohne Kanal 0). Ein Gerät mit mindestens zwei solchen
    Kanälen (z. B. Fußbodenheizungsaktor) bekommt Kanalnamen: eigener Name aus der
    Bridge vor Name aus der App. Rückgabe: (Liste für die Oberfläche, {kanal: name})."""
    own = {}
    for k, v in (own_names or {}).items():
        if str(k).isdigit() and str(v).strip():
            own[int(k)] = str(v).strip()
    chans = []
    for idx, ch in _sorted_channels(channels):
        if idx == 0:
            continue
        if not any(f in FIELDS and ch.get(f) is not None for f in ch):
            continue
        chans.append({"index": idx, "type": ch.get("functionalChannelType") or "",
                      "app_label": (ch.get("label") or "").strip(), "name": own.get(idx, "")})
    names = {}
    if len(chans) >= 2 or own:
        for c in chans:
            n = c["name"] or (c["app_label"] if len(chans) >= 2 else "")
            if n:
                names[c["index"]] = n
    return (chans if len(chans) >= 2 else []), names


def analyse_device(dev, room="", raw_mode=False, own_names=None):
    channels = dev.get("functionalChannels") or {}
    chans, names = channel_info(channels, own_names)
    values = _values(channels, FIELDS, raw_mode, names, multi=bool(chans))
    base = channels.get("0") or channels.get(0) or {}
    unreach = base.get("unreach") if isinstance(base, dict) else None
    model = dev.get("modelType") or ""
    dtype = dev.get("type") or ""
    last = dev.get("lastStatusUpdate")
    return {
        "id": dev.get("id", ""),
        "name_auto": dev.get("label") or TYPE_NAMES.get(dtype) or model or dtype or dev.get("id", "Gerät"),
        "room": room or "",
        "model": model,
        "type": dtype,
        "type_name": TYPE_NAMES.get(dtype, ""),
        "firmware": dev.get("firmwareVersion") or "",
        "oem": dev.get("oem") or "",
        "available": unreach is not True,
        "permanent": bool(dev.get("permanentlyReachable")),
        "last_update": int(last / 1000) if isinstance(last, (int, float)) and last > 0 else None,
        "values": values,
        "channels": chans,
        "virtual": False,
    }


def analyse_weather(home):
    w = (home or {}).get("weather") or {}
    if not isinstance(w, dict) or not w:
        return None
    values = _values({"0": w}, WEATHER_FIELDS, False)
    if not values:
        return None
    city = ((home or {}).get("location") or {}).get("city") or ""
    return {
        "id": "weather", "name_auto": "Wetter", "room": "", "model": "Cloud-Wetterdaten",
        "type": "WEATHER", "type_name": city, "firmware": "", "oem": "eQ-3", "available": True,
        "permanent": True, "last_update": None, "values": values, "channels": [], "virtual": True,
    }


def analyse_state(state, raw_mode=False, weather=True, channel_names=None):
    """Gesamtzustand → Liste von Geräten mit Messwerten.
    channel_names: {geräte_id: {kanal: name}} aus der Konfiguration."""
    channel_names = channel_names or {}
    room_of = rooms(state.get("groups"))
    out = []
    for did, dev in (state.get("devices") or {}).items():
        if isinstance(dev, dict):
            dev.setdefault("id", did)
            out.append(analyse_device(dev, room_of.get(dev["id"], ""), raw_mode, channel_names.get(dev["id"])))
    if weather:
        w = analyse_weather(state.get("home"))
        if w:
            out.append(w)
    return out
