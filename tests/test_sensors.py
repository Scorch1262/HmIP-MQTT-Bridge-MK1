"""Tests der Werte-Abbildung (ohne Netzwerk)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import hmip_cloud_simulator as sim  # noqa: E402
from hmip.cloud import client_auth_token, format_sgtin, normalize_sgtin  # noqa: E402
from hmip.sensors import analyse_state, rooms, slugify  # noqa: E402


def by_name(devs, name, room=None):
    for d in devs:
        if d["name_auto"] == name and (room is None or d["room"] == room):
            return d
    raise KeyError(name)


def vals(d):
    return {v["key"]: v["value"] for v in d["values"]}


class SensorTest(unittest.TestCase):
    def setUp(self):
        self.state = sim.make_state()
        self.devs = analyse_state(self.state)

    def test_raeume(self):
        r = rooms(self.state["groups"])
        self.assertEqual(r["3014F711A0000EBD8999A005"], "Balkon")
        # HEATING-Gruppe darf nicht als Raum zählen
        self.assertEqual(len(set(r.values())), 8)

    def test_thermostat(self):
        v = vals(by_name(self.devs, "Heizkörper Fenster"))
        self.assertEqual(v["ventiltemperatur"], 21.3)
        self.assertEqual(v["solltemperatur"], 21.0)
        self.assertEqual(v["ventil"], 24)            # 0.24 → 24 %
        self.assertEqual(v["ventil_status"], "bereit")
        self.assertIs(v["batterie_schwach"], False)
        self.assertEqual(v["rssi_geraet"], -61)
        self.assertNotIn("temperature_offset", v)    # unbekannt → nur im Rohmodus

    def test_fenster_und_klima(self):
        v = vals(by_name(self.devs, "Fenster", "Schlafzimmer"))
        self.assertEqual(v["fenster"], "gekippt")
        v = vals(by_name(self.devs, "Wandthermostat", "Wohnzimmer"))
        self.assertEqual((v["temperatur"], v["luftfeuchte"], v["abs_feuchte"]), (21.6, 48, 9.1))

    def test_bewegung_helligkeit_nur_einmal(self):
        d = by_name(self.devs, "Bewegungsmelder")
        keys = [x["key"] for x in d["values"]]
        self.assertEqual(keys.count("helligkeit"), 1)
        self.assertIs(vals(d)["bewegung"], False)

    def test_steckdose_netzbetrieb(self):
        d = by_name(self.devs, "Steckdose PC")
        v = vals(d)
        self.assertNotIn("batterie_schwach", v)      # lowBat = None bei Netzgeräten
        self.assertEqual(v["leistung"], 84.2)
        self.assertEqual(v["energie"], 123.456)
        self.assertIs(v["eingeschaltet"], True)

    def test_unerreichbar_und_batterie(self):
        self.assertFalse(by_name(self.devs, "Fenster", "Küche")["available"])
        self.assertIs(vals(by_name(self.devs, "Wassermelder"))["batterie_schwach"], True)

    def test_wetter(self):
        w = [d for d in self.devs if d["virtual"]][0]
        v = vals(w)
        self.assertEqual(v["wetterlage"], "leicht bewölkt")
        self.assertEqual(v["temperatur"], 7.2)
        self.assertEqual(len([d for d in analyse_state(self.state, weather=False) if d["virtual"]]), 0)

    def test_doppelte_felder_bekommen_kanal(self):
        st = sim.make_state()
        dev = st["devices"]["3014F711A0000EBD8999A008"]
        dev["functionalChannels"]["2"] = dict(dev["functionalChannels"]["1"], index=2, on=False)
        v = vals(by_name(analyse_state(st), "Steckdose PC"))
        self.assertIs(v["eingeschaltet_1"], True)
        self.assertIs(v["eingeschaltet_2"], False)

    def test_fussbodenheizung_kanalnamen(self):
        fal = "3014F711A0000EBD8999A011"
        d = [x for x in self.devs if x["id"] == fal][0]
        v = vals(d)
        self.assertEqual(v["bad/ventil"], 35)          # Name aus der App
        self.assertEqual(v["ventil_3"], 60)            # ohne Namen
        self.assertEqual(len(d["channels"]), 6)
        d = [x for x in analyse_state(self.state, channel_names={fal: {"3": "Wohnzimmer", "1": "Gäste-WC", "x": "kaputt"}})
             if x["id"] == fal][0]
        v = vals(d)
        self.assertEqual(v["gaeste-wc/ventil"], 35)    # eigener Name schlägt App-Name
        self.assertEqual(v["wohnzimmer/ventil"], 60)
        self.assertNotIn("bad/ventil", v)
        lab = [x["label"] for x in d["values"] if x["key"] == "wohnzimmer/ventil"][0]
        self.assertEqual(lab, "Wohnzimmer · Ventilöffnung")
        # nur noch ein Kanal ohne Namen → behält trotzdem seine Nummer
        names = {str(i): f"Kreis {i}" for i in range(1, 6)}
        d = [x for x in analyse_state(self.state, channel_names={fal: names}) if x["id"] == fal][0]
        self.assertIn("ventil_6", vals(d))
        self.assertNotIn("ventil", vals(d))

    def test_einkanalig_ohne_kanalnamen(self):
        st = sim.make_state()
        st["devices"]["3014F711A0000EBD8999A002"]["functionalChannels"]["1"]["label"] = "Irgendwas"
        d = by_name(analyse_state(st), "Wandthermostat", "Wohnzimmer")
        self.assertIn("temperatur", vals(d))
        self.assertEqual(d["channels"], [])

    def test_rohmodus(self):
        v = vals(by_name(analyse_state(self.state, raw_mode=True), "Heizkörper Fenster"))
        self.assertEqual(v["temperature_offset"], 0.0)
        self.assertNotIn("functional_channel_type", v)

    def test_kaputte_daten(self):
        st = {"devices": {"x": {"functionalChannels": {"0": None, "1": {"actualTemperature": "abc", "humidity": float("nan")}}}},
              "groups": None, "home": None}
        d = analyse_state(st)
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["values"], [])

    def test_sgtin(self):
        self.assertEqual(normalize_sgtin("3014-f711-a000-0000-0000-c0de"), sim.SGTIN)
        self.assertEqual(format_sgtin(sim.SGTIN), "3014-F711-A000-0000-0000-C0DE")
        with self.assertRaises(ValueError):
            normalize_sgtin("3014-F711")
        self.assertEqual(client_auth_token(sim.SGTIN), sim.client_auth(sim.SGTIN))

    def test_slug(self):
        self.assertEqual(slugify("Büro / Küche"), "buero-kueche")
        self.assertEqual(slugify(""), "geraet")


if __name__ == "__main__":
    unittest.main()
