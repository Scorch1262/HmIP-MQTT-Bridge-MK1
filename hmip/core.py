"""Verbindet Homematic-IP-Cloud, Messwert-Auswertung und MQTT."""
import collections
import json
import threading
import time

from .cloud import CloudError, HmipCloud, format_sgtin, normalize_sgtin, pair
from .config import BOOL_FORMATS
from .mqtt import MqttClient
from .sensors import analyse_state, slugify, topic_part

HIST_STEP = 60        # höchstens ein Verlaufspunkt pro Minute
HIST_MAX = 24 * 60    # 24 Stunden


class Bridge:
    def __init__(self, cfg, version):
        self.cfg = cfg
        self.version = version
        self.started = time.time()
        self.logbuf = collections.deque(maxlen=300)
        self.lock = threading.RLock()
        self.state = {"devices": {}, "groups": {}, "home": {}}
        self.devices = {}            # dev_id -> Gerät mit Werten und Topics
        self.published = {}          # topic -> payload (zuletzt gesendet)
        self.dev_topics = {}         # dev_id -> set(topic)
        self.history = {}            # "dev_id/key" -> deque[(ts, wert)]
        self.pairing = {"busy": False, "msg": "", "ok": None, "ts": 0}
        self._pair_cancel = threading.Event()
        self.mqtt = MqttClient(log=self.log)
        self.mqtt.on_connect(self._on_mqtt_connect)
        self.cloud = HmipCloud(log=self.log, on_state=self._on_state, on_events=self._on_events)
        self.cloud.on_connected = self._on_cloud_connected
        self._stop = threading.Event()
        self._tick = threading.Thread(target=self._ticker, name="tick", daemon=True)

    # ------------------------------------------------------------ Lebenszyklus
    def start(self):
        if self.cfg.load_error:
            self.log(self.cfg.load_error)
        self.apply_cloud()
        self.apply_mqtt()
        self._tick.start()

    def stop(self):
        self._stop.set()
        self._pair_cancel.set()
        self.cloud.stop()
        self.mqtt.stop()

    def apply_cloud(self):
        h = self.cfg.get("hmip")
        self.cloud.configure(h["sgtin"], h["auth_token"], h["client_name"], h["lookup_url"], h["full_sync_min"])

    def apply_mqtt(self):
        m = self.cfg.get("mqtt")
        with self.lock:
            self.published.clear()
        self.mqtt.configure(dict(
            host=m["host"].strip(), port=m["port"], user=m["user"], password=m["password"],
            tls=m["tls"], client_id=m["client_id"] or "hmip-mqtt-bridge",
            will_topic=self.sys_base() + "/status" if m["host"].strip() else "",
        ))

    def log(self, text):
        line = time.strftime("%d.%m. %H:%M:%S ") + str(text)
        self.logbuf.append(line)
        print(line, flush=True)

    def base(self):
        """Basis-Topic der Geräte – darf leer sein (dann ohne Präfix)."""
        return topic_part(self.cfg.get("mqtt")["base_topic"])

    def sys_base(self):
        """Präfix für Status-/Bridge-Topics (bei leerem Basis-Topic "hmip-bridge")."""
        return self.base() or "hmip-bridge"

    # ------------------------------------------------------------ Daten aus der Cloud
    def _on_state(self, state):
        with self.lock:
            first = not self.state["devices"]
            self.state = {
                "devices": dict(state.get("devices") or {}),
                "groups": dict(state.get("groups") or {}),
                "home": dict(state.get("home") or {}),
            }
            self._rebuild()
            if first:
                n = sum(1 for d in self.devices.values() if not d["virtual"])
                self.log(f"Zustand geladen: {n} Geräte, {sum(len(d['values']) for d in self.devices.values())} Messwerte")

    def _on_events(self, events):
        changed = False
        with self.lock:
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                t = ev.get("pushEventType")
                if t in ("DEVICE_CHANGED", "DEVICE_ADDED") and isinstance(ev.get("device"), dict):
                    d = ev["device"]
                    if t == "DEVICE_ADDED" or d.get("id") not in self.state["devices"]:
                        self.log(f"Neues Gerät: {d.get('label') or d.get('id')}")
                    self.state["devices"][d.get("id")] = d
                    changed = True
                elif t == "DEVICE_REMOVED" and ev.get("id"):
                    old = self.state["devices"].pop(ev["id"], None)
                    if old:
                        self.log(f"Gerät entfernt: {old.get('label') or ev['id']}")
                    changed = True
                elif t in ("GROUP_CHANGED", "GROUP_ADDED") and isinstance(ev.get("group"), dict):
                    g = ev["group"]
                    if g.get("type") == "META":     # nur Räume sind für uns wichtig
                        changed = changed or self.state["groups"].get(g.get("id")) != g
                    self.state["groups"][g.get("id")] = g
                elif t == "GROUP_REMOVED" and ev.get("id"):
                    if (self.state["groups"].pop(ev["id"], None) or {}).get("type") == "META":
                        changed = True
                elif t == "HOME_CHANGED" and isinstance(ev.get("home"), dict):
                    self.state["home"] = ev["home"]
                    changed = True
            if changed:
                self._rebuild()

    def _rebuild(self, publish=True):
        h = self.cfg.get("hmip")
        names = {did: c["channel_names"] for did, c in (self.cfg.get("devices") or {}).items()
                 if isinstance(c, dict) and c.get("channel_names")}
        new = {d["id"]: d for d in analyse_state(self.state, h["raw_values"], h["weather"], names)}
        for did in [d for d in self.devices if d not in new]:
            self._clear_device_topics(did)
        self.devices = new
        self._assign_topics()
        self._record_history()
        if publish:
            self._publish_all()

    def _assign_topics(self):
        m = self.cfg.get("mqtt")
        used = set()
        order = sorted(self.devices, key=lambda d: (self.devices[d]["virtual"], self.devices[d]["room"].lower(),
                                                    self.devices[d]["name_auto"].lower(), d))
        for did in order:
            dev = self.devices[did]
            c = self.cfg.device(did)
            dev["name"] = c.get("name") or dev["name_auto"]
            dev["enabled"] = c.get("enabled", True)
            auto = slugify(dev["name"])
            if m.get("room_in_topic") and dev["room"]:
                auto = slugify(dev["room"]) + "/" + auto
            dev["topic_auto"] = auto
            t = topic_part(c.get("topic", "")) or auto
            dev["no_base"] = bool(c.get("no_base"))
            prefix = "" if (dev["no_base"] or not self.base()) else self.base() + "/"
            if prefix + t in used:
                t = f"{t}-{did[-4:].lower()}"
            used.add(prefix + t)
            dev["topic"] = t
            dev["full_topic"] = prefix + t
            off = set(c.get("off_values") or [])
            dev["off_values"] = sorted(off)
            for v in dev["values"]:
                v["topic"] = f"{dev['full_topic']}/{v['key']}"
                v["send"] = v["key"] not in off

    def _record_history(self):
        now = time.time()
        for did, dev in self.devices.items():
            for v in dev["values"]:
                if v["kind"] != "num" or v["value"] is None:
                    continue
                h = self.history.setdefault(f"{did}/{v['key']}", collections.deque(maxlen=HIST_MAX))
                if h and now - h[-1][0] < HIST_STEP:
                    h[-1] = (h[-1][0], v["value"])
                else:
                    h.append((now, v["value"]))

    # ------------------------------------------------------------ MQTT
    def _payload(self, v):
        val = v["value"]
        if val is None:
            return ""
        if isinstance(val, bool):
            on, off = BOOL_FORMATS.get(self.cfg.get("mqtt")["bool_format"], ("true", "false"))
            return on if val else off
        return str(val)

    def _pub(self, did, topic, payload, force=False):
        m = self.cfg.get("mqtt")
        if not force and self.published.get(topic) == payload:
            return
        if self.mqtt.publish(topic, payload, retain=m["retain"]):
            self.published[topic] = payload
            if did:
                self.dev_topics.setdefault(did, set()).add(topic)

    def _ap_online(self):
        c = self.state.get("home", {}).get("connected")
        return None if c is None else bool(c)

    def _publish_all(self, force=False):
        if not self.mqtt.connected:
            return
        m = self.cfg.get("mqtt")
        base = self.sys_base()
        self._pub(None, f"{base}/status", "online", force)
        self._pub(None, f"{base}/bridge/cloud", "verbunden" if self.cloud.connected else "getrennt", force)
        ap = self._ap_online()
        if ap is not None:
            self._pub(None, f"{base}/bridge/access_point", "online" if ap else "offline", force)
        self._pub(None, f"{base}/bridge/version", self.version, force)
        for did, dev in self.devices.items():
            if not dev.get("enabled", True):
                continue
            dt = dev["full_topic"]
            current = {v["topic"] for v in dev["values"] if v.get("send", True)} | \
                {f"{dt}/{x}" for x in ("verfuegbar", "name", "raum", "json")}
            for old in list(self.dev_topics.get(did, ())):   # alte Topics nach Umbenennung räumen
                if old not in current:
                    self.mqtt.publish(old, b"", retain=True)
                    self.dev_topics[did].discard(old)
                    self.published.pop(old, None)
            self._pub(did, f"{dt}/verfuegbar", "online" if dev["available"] else "offline", force)
            self._pub(did, f"{dt}/name", dev["name"], force)
            if dev["room"]:
                self._pub(did, f"{dt}/raum", dev["room"], force)
            js = {"name": dev["name"], "raum": dev["room"], "modell": dev["model"], "verfuegbar": dev["available"]}
            if dev["last_update"]:
                js["zuletzt"] = dev["last_update"]
            for v in dev["values"]:
                if not v.get("send", True):
                    continue
                self._pub(did, v["topic"], self._payload(v), force)
                js[v["key"]] = v["value"]
            if m["json_topic"]:
                self._pub(did, f"{dt}/json", json.dumps(js, ensure_ascii=False), force)

    def _clear_device_topics(self, did):
        for t in list(self.dev_topics.get(did, ())):
            self.mqtt.publish(t, b"", retain=True)
            self.published.pop(t, None)
        self.dev_topics.pop(did, None)

    def clear_all_topics(self):
        with self.lock:
            for did in list(self.dev_topics):
                self._clear_device_topics(did)

    def _on_cloud_connected(self):
        with self.lock:
            self._publish_all()

    def _on_mqtt_connect(self):
        with self.lock:
            self.published.clear()
            self._publish_all(force=True)

    def _ticker(self):
        last_full = time.time()
        last_cloud = None
        while not self._stop.wait(1):
            with self.lock:
                c = self.cloud.connected
                if c != last_cloud:
                    last_cloud = c
                    self._publish_all()
                rep = int(self.cfg.get("mqtt").get("republish_s") or 0)
                if rep > 0 and time.time() - last_full >= rep:
                    last_full = time.time()
                    self._publish_all(force=True)

    # ------------------------------------------------------------ Aktionen aus der Weboberfläche
    def set_device(self, did, name, topic, enabled, no_base=False, off_values=None, channel_names=None):
        with self.lock:
            dev = self.devices.get(did)
            if not dev:
                raise ValueError("Gerät nicht gefunden")
            name = (name or "").strip()
            topic = topic_part(topic)
            if len(topic) > 150:
                raise ValueError("Topic zu lang")
            if enabled is False and dev.get("enabled", True):
                self._clear_device_topics(did)
            auto_topic = slugify(name or dev["name_auto"])
            if self.cfg.get("mqtt").get("room_in_topic") and dev["room"]:
                auto_topic = slugify(dev["room"]) + "/" + auto_topic
            self.cfg.set_device(
                did,
                name=name if name and name != dev["name_auto"] else None,
                topic=topic if topic and topic != auto_topic else None,
                enabled=None if enabled is not False else False,
                no_base=True if no_base else None,
            )
            # Werteauswahl über (Kanal, Feld) merken – Schlüssel ändern sich beim Umbenennen von Kanälen
            off_in = set(off_values or [])
            pairs = {(v["channel"], v["field"]) for v in dev["values"] if v["key"] in off_in}
            unknown = off_in - {v["key"] for v in dev["values"]}
            if channel_names is not None:
                clean = {}
                for k, v in dict(channel_names).items():
                    v = str(v or "").strip()
                    if not str(k).isdigit():
                        raise ValueError("Ungültige Kanalnummer")
                    if len(v) > 60:
                        raise ValueError("Kanalname zu lang (höchstens 60 Zeichen)")
                    if v:
                        clean[str(int(k))] = v
                self.cfg.set_device(did, channel_names=clean or None)
            self._rebuild(publish=False)
            dev = self.devices.get(did, dev)
            off = unknown | {v["key"] for v in dev["values"] if (v["channel"], v["field"]) in pairs}
            self.cfg.set_device(did, off_values=sorted(off) if off else None)
            self._assign_topics()
            self._publish_all()

    def rebuild(self):
        with self.lock:
            self._rebuild()

    def start_pairing(self, sgtin, pin):
        sg = normalize_sgtin(sgtin)          # Fehler sofort melden
        with self.lock:
            if self.pairing["busy"]:
                raise CloudError("Es läuft bereits eine Anmeldung")
            self.pairing = {"busy": True, "msg": "Starte Anmeldung …", "ok": None, "ts": time.time()}
        self._pair_cancel.clear()
        h = self.cfg.get("hmip")

        def progress(txt):
            self.pairing = {"busy": True, "msg": txt, "ok": None, "ts": time.time()}

        def run():
            try:
                self.log(f"Anmeldung am Access Point {format_sgtin(sg)} gestartet")
                token, client_id = pair(sg, pin, h["client_name"], h["lookup_url"], progress, self._pair_cancel)
                self.cfg.update("hmip", sgtin=sg, auth_token=token, client_id=client_id)
                msg = "Erfolgreich angemeldet – die Bridge erscheint in der App unter den Zugriffsberechtigungen"
                self.pairing = {"busy": False, "msg": msg, "ok": True, "ts": time.time()}
                self.log("Anmeldung erfolgreich")
                with self.lock:
                    self.state = {"devices": {}, "groups": {}, "home": {}}
                    self._rebuild()
                self.apply_cloud()
            except (CloudError, ValueError) as e:
                txt = str(e)
                self.pairing = {"busy": False, "msg": txt, "ok": False, "ts": time.time()}
                self.log("Anmeldung fehlgeschlagen: " + txt)
        threading.Thread(target=run, name="pairing", daemon=True).start()

    def cancel_pairing(self):
        self._pair_cancel.set()

    def logout(self):
        self.cfg.update("hmip", auth_token="", client_id="")
        self.cloud.stop()
        with self.lock:
            for did in list(self.dev_topics):
                self._clear_device_topics(did)
            self.state = {"devices": {}, "groups": {}, "home": {}}
            self.devices = {}
            self.history.clear()
        self.apply_cloud()
        self.log("Vom Access Point abgemeldet (Zugangsschlüssel gelöscht)")

    # ------------------------------------------------------------ Status für die Weboberfläche
    def snapshot(self):
        h = self.cfg.get("hmip")
        cl = self.cloud
        with self.lock:
            devs = []
            for did, dev in sorted(self.devices.items(), key=lambda x: (x[1]["virtual"], not x[1]["room"], x[1]["room"].lower(),
                                                                         x[1].get("name", "").lower())):
                d = {k: dev.get(k) for k in ("id", "name", "name_auto", "room", "model", "type", "type_name", "firmware",
                                             "available", "permanent", "last_update", "topic", "topic_auto", "full_topic", "no_base", "off_values", "channels",
                                             "enabled", "virtual")}
                d["values"] = []
                for v in dev["values"]:
                    vv = dict(v)
                    vv["payload"] = self._payload(v)
                    hh = self.history.get(f"{did}/{v['key']}")
                    vv["hist"] = [p[1] for p in hh] if hh else []
                    d["values"].append(vv)
                devs.append(d)
            home = self.state.get("home") or {}
            m = self.cfg.get("mqtt")
        return {
            "version": self.version,
            "uptime": int(time.time() - self.started),
            "base_topic": self.base(),
            "sys_topic": self.sys_base(),
            "cloud": {
                "sgtin": format_sgtin(h["sgtin"]),
                "paired": bool(h["sgtin"] and h["auth_token"]),
                "client_id": h["client_id"],
                "client_name": h["client_name"],
                "connected": cl.connected,
                "have_state": cl.have_state,
                "auth_invalid": cl.auth_invalid,
                "error": cl.last_error,
                "events": cl.events,
                "syncs": cl.syncs,
                "last_event": int(cl.last_event) or None,
                "last_sync": int(cl.last_sync) or None,
                "since": int(cl.connected_since) or None,
                "throttled_s": cl.throttled_s,
                "rest_url": cl.rest_url,
                "full_sync_min": h["full_sync_min"],
            },
            "ap": {
                "connected": home.get("connected"),
                "version": home.get("currentAPVersion"),
                "available_version": home.get("availableAPVersion"),
                "update_state": home.get("updateState"),
                "duty_cycle": home.get("dutyCycle"),
                "carrier_sense": home.get("carrierSense"),
                "city": (home.get("location") or {}).get("city"),
            },
            "mqtt": {
                "host": m["host"], "port": m["port"],
                "connected": self.mqtt.connected,
                "error": self.mqtt.last_error,
                "sent": self.mqtt.sent,
            },
            "pairing": dict(self.pairing),
            "devices": devs,
            "log": list(self.logbuf)[-150:],
        }
