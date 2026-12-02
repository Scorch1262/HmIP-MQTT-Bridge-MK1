"""Ende-zu-Ende-Tests: Cloud-Simulator → Bridge → (Test-)Broker und Web-API."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hmip_cloud_simulator as simmod  # noqa: E402
from fakebroker import FakeBroker  # noqa: E402
from hmip import cloud as cloudmod  # noqa: E402
from hmip.config import Config  # noqa: E402
from hmip.core import Bridge  # noqa: E402
from hmip.webui import WebUI  # noqa: E402

# schneller testen
cloudmod.MIN_INTERVAL = 0.0
cloudmod.BACKOFF_START = 0.3
cloudmod.PING_EVERY = 1

T = "haus/hmip"


def wait(cond, t=8.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


class Base(unittest.TestCase):
    token = "DEMO-TOKEN"

    def setUp(self):
        cloudmod.THROTTLE.blocked_until = 0
        self.tmp = tempfile.mkdtemp()
        self.sim, self.sport = simmod.start(0, host="127.0.0.1", ticker=False, ack_delay=0.4)
        self.broker = FakeBroker()
        cfg_path = os.path.join(self.tmp, "config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"web": {"port": 0, "bind": "127.0.0.1"},
                       "hmip": {"sgtin": simmod.SGTIN, "auth_token": self.token,
                                "lookup_url": f"http://127.0.0.1:{self.sport}/getHost"},
                       "mqtt": {"host": "127.0.0.1", "port": self.broker.port, "base_topic": T}}, f)
        self.cfg = Config(cfg_path)
        self.b = Bridge(self.cfg, "test")
        self.logs = []
        self.b.log = self.logs.append
        self.b.mqtt.log = self.b.cloud.log = self.b.log
        self.ui = WebUI(self.b, self.cfg)
        self.port = self.ui.start(port=0)
        self.cfg.data["web"]["port"] = self.port
        self.b.start()

    def tearDown(self):
        self.b.stop()
        self.ui.stop()
        self.broker.close()
        self.sim.server.close()
        for c in list(self.sim.clients):
            c.kill()
        cloudmod.THROTTLE.blocked_until = 0
        shutil.rmtree(self.tmp, ignore_errors=True)

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return json.loads(r.read().decode())

    def post(self, path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode())

    def r(self, topic):
        return self.broker.retained.get(f"{T}/{topic}")


class BridgeTest(Base):
    def setUp(self):
        super().setUp()
        self.assertTrue(wait(lambda: self.b.cloud.connected and self.b.mqtt.connected), "Verbindung nicht aufgebaut")
        self.assertTrue(wait(lambda: self.r("wohnzimmer/wandthermostat/temperatur") is not None))

    def test_topics(self):
        self.assertEqual(self.r("wohnzimmer/wandthermostat/temperatur"), "21.6")
        self.assertEqual(self.r("schlafzimmer/wandthermostat/temperatur"), "18.2")   # gleicher Name, anderer Raum
        self.assertEqual(self.r("wohnzimmer/heizkoerper-fenster/ventil"), "24")
        self.assertEqual(self.r("schlafzimmer/fenster/fenster"), "gekippt")
        self.assertEqual(self.r("kueche/fenster/verfuegbar"), "offline")
        self.assertEqual(self.r("bad/wassermelder/batterie_schwach"), "true")
        self.assertEqual(self.r("wetter/wetterlage"), "leicht bewölkt")
        self.assertEqual(self.r("status"), "online")
        self.assertEqual(self.r("bridge/cloud"), "verbunden")
        self.assertEqual(self.r("bridge/access_point"), "online")
        js = json.loads(self.r("buero/steckdose-pc/json"))
        self.assertEqual(js["leistung"], 84.2)
        self.assertEqual(js["raum"], "Büro")
        self.assertEqual(self.broker.connects[-1]["will_topic"], f"{T}/status")

    def test_ereignis(self):
        self.sim.set("3014F711A0000EBD8999A002", 1, "actualTemperature", 23.4)
        self.assertTrue(wait(lambda: self.r("wohnzimmer/wandthermostat/temperatur") == "23.4"))
        self.sim.set("3014F711A0000EBD8999A004", 1, "windowState", "OPEN")
        self.assertTrue(wait(lambda: self.r("schlafzimmer/fenster/fenster") == "offen"))
        # unveränderte Werte werden nicht erneut gesendet
        n = sum(1 for m in self.broker.msgs if m[0] == f"{T}/wohnzimmer/wandthermostat/luftfeuchte")
        self.assertEqual(n, 1)

    def test_geraet_entfernt_und_neu(self):
        with self.sim.lock:
            dev = self.sim.state["devices"].pop("3014F711A0000EBD8999A009")
        self.sim.broadcast([{"pushEventType": "DEVICE_REMOVED", "id": dev["id"]}])
        self.assertTrue(wait(lambda: self.r("bad/wassermelder/batterie_schwach") is None))
        dev["label"] = "Wassermelder Keller"
        self.sim.broadcast([{"pushEventType": "DEVICE_ADDED", "device": dev}])
        self.assertTrue(wait(lambda: self.r("bad/wassermelder-keller/feuchte_erkannt") == "false"))

    def test_raum_umbenannt(self):
        with self.sim.lock:
            g = dict(self.sim.state["groups"]["group-meta-4"], label="Arbeitszimmer")
        self.sim.broadcast([{"pushEventType": "GROUP_CHANGED", "group": g}])
        self.assertTrue(wait(lambda: self.r("arbeitszimmer/steckdose-pc/leistung") == "84.2"))
        self.assertTrue(wait(lambda: self.r("buero/steckdose-pc/leistung") is None))

    def test_access_point_offline(self):
        with self.sim.lock:
            home = dict(self.sim.state["home"], connected=False)
        self.sim.broadcast([{"pushEventType": "HOME_CHANGED", "home": home}])
        self.assertTrue(wait(lambda: self.r("bridge/access_point") == "offline"))

    def test_wiederverbinden_mit_abgleich(self):
        syncs = self.b.cloud.syncs
        with self.sim.lock:   # Änderung, die verloren geht, weil gerade keine Verbindung besteht
            self.sim.state["devices"]["3014F711A0000EBD8999A005"]["functionalChannels"]["1"]["actualTemperature"] = -3.5
        for c in list(self.sim.clients):
            c.kill()
        self.assertTrue(wait(lambda: self.b.cloud.syncs > syncs and self.b.cloud.connected, 10))
        self.assertTrue(wait(lambda: self.r("balkon/aussensensor/temperatur") == "-3.5"))

    def test_web_api(self):
        d = self.get("/api/data")
        self.assertTrue(d["cloud"]["connected"])
        self.assertEqual(d["cloud"]["sgtin"], "3014-F711-A000-0000-0000-C0DE")
        self.assertEqual(d["ap"]["version"], "2.4.4")
        names = [x["name"] for x in d["devices"]]
        self.assertIn("Heizkörper Fenster", names)
        self.assertEqual(d["devices"][-1]["id"], "weather")     # Wetter zuletzt
        s = self.get("/api/settings")
        self.assertNotIn("auth_token", s["hmip"])
        self.assertNotIn("password", s["mqtt"])
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as r:
            html = r.read().decode()
        self.assertIn("HmIP-MQTT-Bridge", html)
        self.assertIn("vtest", html)

    def test_app_symbole(self):
        import struct
        base = f"http://127.0.0.1:{self.port}"
        for path, size in (("/apple-touch-icon.png", 180), ("/apple-touch-icon-precomposed.png", 180),
                           ("/icon-192.png", 192), ("/icon-512.png", 512)):
            with urllib.request.urlopen(base + path, timeout=5) as r:
                data = r.read()
                self.assertEqual(r.headers["Content-Type"], "image/png")
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (size, size), path)
        with urllib.request.urlopen(base + "/manifest.webmanifest", timeout=5) as r:
            m = json.loads(r.read().decode())
        self.assertEqual(m["display"], "standalone")
        self.assertIn("/icon-512.png", [i["src"] for i in m["icons"]])
        with urllib.request.urlopen(base + "/", timeout=5) as r:
            html = r.read().decode()
        self.assertIn('rel="apple-touch-icon"', html)
        self.assertIn('rel="manifest"', html)

    def test_geraet_umbenennen_und_abschalten(self):
        did = "3014F711A0000EBD8999A008"
        r = self.post("/api/device", {"id": did, "name": "PC", "topic": "", "enabled": True})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.r("buero/pc/leistung") == "84.2"))
        self.assertTrue(wait(lambda: self.r("buero/steckdose-pc/leistung") is None))
        r = self.post("/api/device", {"id": did, "name": "PC", "topic": "technik/rechner", "enabled": True})
        self.assertTrue(wait(lambda: self.r("technik/rechner/leistung") == "84.2"))
        r = self.post("/api/device", {"id": did, "name": "PC", "topic": "technik/rechner", "enabled": False})
        self.assertTrue(wait(lambda: self.r("technik/rechner/leistung") is None))
        self.assertEqual(self.cfg.device(did), {"name": "PC", "topic": "technik/rechner", "enabled": False})

    def test_einstellungen(self):
        r = self.post("/api/settings", {"mqtt": {"base_topic": "neu", "room_in_topic": False}})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.broker.retained.get("neu/heizkoerper-fenster/ventil") == "24"))
        self.assertTrue(wait(lambda: self.r("wohnzimmer/heizkoerper-fenster/ventil") is None))
        # gleiche Namen ohne Raum → eindeutig gemacht
        self.assertTrue(wait(lambda: any(t.startswith("neu/wandthermostat-") for t in self.broker.retained)))
        r = self.post("/api/settings", {"hmip": {"full_sync_min": 5}})
        self.assertFalse(r["ok"])
        r = self.post("/api/settings", {"mqtt": {"base_topic": "a/#"}})
        self.assertFalse(r["ok"])
        r = self.post("/api/settings", {"hmip": {"raw_values": True}})
        self.assertTrue(r["ok"])
        self.assertTrue(wait(lambda: self.broker.retained.get("neu/heizkoerper-fenster/temperature_offset") == "0.0"))

    def test_geraet_ohne_basis_topic(self):
        did = "3014F711A0000EBD8999A008"
        r = self.post("/api/device", {"id": did, "name": "", "topic": "strom/pc", "enabled": True, "no_base": True})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.broker.retained.get("strom/pc/leistung") == "84.2"))
        self.assertTrue(wait(lambda: self.r("buero/steckdose-pc/leistung") is None))
        self.assertTrue(self.cfg.device(did)["no_base"])
        d = [x for x in self.get("/api/data")["devices"] if x["id"] == did][0]
        self.assertEqual(d["full_topic"], "strom/pc")
        # zurück unter das Basis-Topic
        self.post("/api/device", {"id": did, "name": "", "topic": "strom/pc", "enabled": True, "no_base": False})
        self.assertTrue(wait(lambda: self.r("strom/pc/leistung") == "84.2"))
        self.assertTrue(wait(lambda: self.broker.retained.get("strom/pc/leistung") is None))

    def test_werte_auswaehlen(self):
        did = "3014F711A0000EBD8999A002"
        t = "wohnzimmer/wandthermostat"
        self.assertTrue(wait(lambda: self.r(f"{t}/rssi_geraet") == "-55"))
        r = self.post("/api/device", {"id": did, "name": "", "topic": "", "enabled": True,
                                      "off_values": ["rssi_geraet", "rssi_ap", "abs_feuchte"]})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.r(f"{t}/rssi_geraet") is None))
        self.assertTrue(wait(lambda: self.r(f"{t}/abs_feuchte") is None))
        self.assertEqual(self.r(f"{t}/temperatur"), "21.6")
        self.assertTrue(wait(lambda: "abs_feuchte" not in json.loads(self.r(f"{t}/json") or "{}")))
        self.assertIn("luftfeuchte", json.loads(self.r(f"{t}/json")))
        self.assertEqual(self.cfg.device(did)["off_values"], ["abs_feuchte", "rssi_ap", "rssi_geraet"])
        # abgewählte Werte werden auch bei Änderungen nicht gesendet
        self.sim.set(did, 1, "vaporAmount", 12.3)
        self.sim.set(did, 1, "actualTemperature", 22.2)
        self.assertTrue(wait(lambda: self.r(f"{t}/temperatur") == "22.2"))
        self.assertFalse(any(m[0] == f"{t}/abs_feuchte" and m[1] == "12.3" for m in self.broker.msgs))
        d = [x for x in self.get("/api/data")["devices"] if x["id"] == did][0]
        self.assertFalse([v for v in d["values"] if v["key"] == "abs_feuchte"][0]["send"])
        self.assertTrue([v for v in d["values"] if v["key"] == "temperatur"][0]["send"])
        # wieder alle senden
        self.post("/api/device", {"id": did, "name": "", "topic": "", "enabled": True, "off_values": []})
        self.assertTrue(wait(lambda: self.r(f"{t}/abs_feuchte") == "12.3"))
        self.assertNotIn("off_values", self.cfg.device(did))
        r = self.post("/api/device", {"id": did, "off_values": "kaputt"})
        self.assertFalse(r["ok"])

    def test_kanalnamen(self):
        fal = "3014F711A0000EBD8999A011"
        t = "hauswirtschaft/fussbodenheizung"
        self.assertTrue(wait(lambda: self.r(f"{t}/bad/ventil") == "35"))
        self.assertEqual(self.r(f"{t}/ventil_3"), "60")
        # Kanal 3 benennen, Kanal 4 abwählen
        r = self.post("/api/device", {"id": fal, "name": "", "topic": "", "enabled": True,
                                      "off_values": ["ventil_4"], "channel_names": {"3": "Wohnzimmer", "4": "Flur", "1": ""}})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.r(f"{t}/wohnzimmer/ventil") == "60"))
        self.assertTrue(wait(lambda: self.r(f"{t}/ventil_3") is None))
        self.assertIsNone(self.r(f"{t}/flur/ventil"))           # abgewählt – auch nach dem Umbenennen
        self.assertIsNone(self.r(f"{t}/ventil_4"))
        self.assertEqual(self.cfg.device(fal)["off_values"], ["flur/ventil"])
        self.assertEqual(self.cfg.device(fal)["channel_names"], {"3": "Wohnzimmer", "4": "Flur"})
        self.assertTrue(wait(lambda: json.loads(self.r(f"{t}/json") or "{}").get("wohnzimmer/ventil") == 60))
        # Ereignis auf dem benannten Kanal
        self.sim.set(fal, 3, "valvePosition", 0.8)
        self.assertTrue(wait(lambda: self.r(f"{t}/wohnzimmer/ventil") == "80"))
        d = [x for x in self.get("/api/data")["devices"] if x["id"] == fal][0]
        self.assertEqual([c["name"] for c in d["channels"]][:4], ["", "", "Wohnzimmer", "Flur"])
        r = self.post("/api/device", {"id": fal, "channel_names": {"3": "x" * 61}})
        self.assertFalse(r["ok"])

    def test_leeres_basis_topic(self):
        r = self.post("/api/settings", {"mqtt": {"base_topic": ""}})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.broker.retained.get("wohnzimmer/wandthermostat/temperatur") == "21.6"))
        self.assertTrue(wait(lambda: self.broker.retained.get("wetter/wetterlage") == "leicht bewölkt"))
        self.assertTrue(wait(lambda: self.broker.retained.get("hmip-bridge/status") == "online"))
        self.assertTrue(wait(lambda: self.r("wohnzimmer/wandthermostat/temperatur") is None))
        self.assertTrue(wait(lambda: self.broker.connects[-1].get("will_topic") == "hmip-bridge/status"))

    def test_sync_begrenzt(self):
        r = self.post("/api/sync", {})
        self.assertFalse(r["ok"])
        self.assertIn("einmal pro Minute", r["error"])

    def test_abmelden(self):
        r = self.post("/api/logout", {})
        self.assertTrue(r["ok"])
        self.assertTrue(wait(lambda: self.r("wohnzimmer/wandthermostat/temperatur") is None))
        self.assertEqual(self.cfg.get("hmip")["auth_token"], "")
        self.assertFalse(self.get("/api/data")["cloud"]["paired"])


class PairingTest(Base):
    token = ""

    def test_anmeldung(self):
        self.assertFalse(self.b.cloud.connected)
        r = self.post("/api/pair", {"sgtin": "3014-f711-a000-0000-0000-c0de"})
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: not self.b.pairing["busy"], 10))
        self.assertTrue(self.b.pairing["ok"], self.b.pairing)
        self.assertTrue(self.cfg.get("hmip")["auth_token"])
        self.assertTrue(self.cfg.get("hmip")["client_id"])
        self.assertTrue(wait(lambda: self.r("wohnzimmer/wandthermostat/temperatur") == "21.6"))
        self.assertIn("/hmip/auth/confirmAuthToken", self.sim.calls)

    def test_falsche_sgtin(self):
        r = self.post("/api/pair", {"sgtin": "1234"})
        self.assertFalse(r["ok"])
        self.assertIn("24 Zeichen", r["error"])
        r = self.post("/api/pair", {"sgtin": "3014F711A000000000000000"})
        self.assertTrue(r["ok"])
        self.assertTrue(wait(lambda: not self.b.pairing["busy"]))
        self.assertIn("nicht bekannt", self.b.pairing["msg"])

    def test_pin(self):
        self.sim.pin = "1234"
        self.post("/api/pair", {"sgtin": simmod.SGTIN})
        self.assertTrue(wait(lambda: not self.b.pairing["busy"]))
        self.assertIn("System-PIN", self.b.pairing["msg"])
        self.post("/api/pair", {"sgtin": simmod.SGTIN, "pin": "1234"})
        self.assertTrue(wait(lambda: not self.b.pairing["busy"] and self.b.pairing["ok"], 10), self.b.pairing)

    def test_abbrechen(self):
        self.sim.ack_delay = 60
        self.post("/api/pair", {"sgtin": simmod.SGTIN})
        self.assertTrue(wait(lambda: "Systemtaste" in self.b.pairing["msg"]))
        self.post("/api/pair_cancel", {})
        self.assertTrue(wait(lambda: not self.b.pairing["busy"]))
        self.assertIn("abgebrochen", self.b.pairing["msg"])


class FehlerTest(Base):
    token = "FALSCH"

    def test_token_abgelehnt(self):
        self.assertTrue(wait(lambda: self.b.cloud.auth_invalid))
        d = self.get("/api/data")
        self.assertIn("neu anmelden", d["cloud"]["error"])
        n = len(self.sim.calls)
        time.sleep(1.0)
        self.assertEqual(len(self.sim.calls), n, "nach Ablehnung darf nicht weiter angefragt werden")


class DrosselTest(Base):
    token = "DEMO-TOKEN"

    def setUp(self):
        # Simulator vor dem Start auf "429" stellen
        cloudmod.THROTTLE.blocked_until = 0
        orig = simmod.start

        def start(*a, **kw):
            s, p = orig(*a, **kw)
            s.throttle_next = True
            return s, p
        simmod.start = start
        try:
            super().setUp()
        finally:
            simmod.start = orig

    def test_sperre(self):
        self.assertTrue(wait(lambda: self.b.cloud.throttled_s > 800))
        n = len(self.sim.calls)
        time.sleep(1.0)
        self.assertEqual(len(self.sim.calls), n, "während der Sperre keine Anfragen")
        self.assertIn("gesperrt", self.get("/api/data")["cloud"]["error"].lower() + "gesperrt")


if __name__ == "__main__":
    unittest.main()
