"""Konfiguration als menschenlesbare JSON-Datei neben der exe."""
import copy
import json
import os
import sys
import threading

LOOKUP_URL = "https://lookup.homematic.com:48335/getHost"

DEFAULTS = {
    "web": {"port": 8099, "bind": "0.0.0.0"},
    "hmip": {
        "sgtin": "",             # Access-Point-ID (SGTIN) von der Geräterückseite
        "auth_token": "",        # wird bei der Anmeldung automatisch eingetragen
        "client_id": "",         # Client-ID, unter der die Bridge in der App erscheint
        "client_name": "HmIP-MQTT-Bridge",
        "lookup_url": LOOKUP_URL,
        "full_sync_min": 360,    # kompletten Zustand zusätzlich alle x Minuten abholen
        "weather": True,         # Wetterdaten der Cloud als eigenes "Gerät"
        "raw_values": False,     # auch unbekannte Kanalfelder anzeigen und senden
    },
    "mqtt": {
        "host": "",
        "port": 1883,
        "user": "",
        "password": "",
        "tls": False,
        "client_id": "hmip-mqtt-bridge",
        "base_topic": "homematic",
        "room_in_topic": True,
        "retain": True,
        "bool_format": "true/false",
        "json_topic": True,
        "republish_s": 300,
    },
    "devices": {},
}

BOOL_FORMATS = {
    "true/false": ("true", "false"),
    "1/0": ("1", "0"),
    "ON/OFF": ("ON", "OFF"),
    "an/aus": ("an", "aus"),
}


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


class Config:
    def __init__(self, path=None):
        self.path = path or os.path.join(base_dir(), "config.json")
        self.lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        self.load_error = ""
        self.load()

    def load(self):
        if not os.path.exists(self.path):
            self.save()
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self.data = _merge(copy.deepcopy(DEFAULTS), raw)
        except (OSError, ValueError) as e:
            self.load_error = f"config.json konnte nicht gelesen werden ({e}) – Standardwerte aktiv"

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)

    def get(self, section):
        with self.lock:
            return copy.deepcopy(self.data.get(section))

    def update(self, section, **kw):
        with self.lock:
            self.data[section].update(kw)
            self.save()

    def device(self, dev_id):
        with self.lock:
            return dict(self.data["devices"].get(dev_id) or {})

    def set_device(self, dev_id, **kw):
        with self.lock:
            d = self.data["devices"].setdefault(dev_id, {})
            for k, v in kw.items():
                if v is None:
                    d.pop(k, None)
                else:
                    d[k] = v
            if not d:
                self.data["devices"].pop(dev_id, None)
            self.save()
