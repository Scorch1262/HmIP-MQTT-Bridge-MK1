"""Simulator der Homematic-IP-Cloud – zum Ausprobieren und Testen ohne echten Access Point.

Start:   python tools/hmip_cloud_simulator.py [port]          (Standard 8443)

Dann in config.json der Bridge eintragen:
    "hmip": { "lookup_url": "http://localhost:8443/getHost", ... }
und auf der Webseite unter „Verbindung“ mit der Access-Point-ID
    3014-F711-A000-0000-0000-C0DE
anmelden. Die „Systemtaste“ gilt nach 5 Sekunden automatisch als gedrückt.

Bietet Lookup, Anmeldung, getCurrentState und den Ereignis-WebSocket mit
Beispielgeräten (Thermostate, Fensterkontakte, Bewegungs-, Rauch- und
Wassermelder, Messsteckdose, Außensensor, Fußbodenheizungsaktor) und ändert regelmäßig Messwerte.
"""
import base64
import copy
import hashlib
import json
import math
import random
import socket
import struct
import sys
import threading
import time
import uuid

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
SGTIN = "3014F711A00000000000C0DE"


def _base(lowbat=False, unreach=False, rssi=-60, mains=False, chtype="DEVICE_BASE", **extra):
    ch = {"functionalChannelType": chtype, "index": 0, "groupIndex": 0, "label": "", "deviceId": "",
          "unreach": unreach, "lowBat": None if mains else lowbat, "rssiDeviceValue": rssi, "rssiPeerValue": rssi - 3,
          "dutyCycle": False, "configPending": False, "groups": []}
    ch.update(extra)
    return ch


def _dev(did, label, dtype, model, ch0, *chs, fw="1.4.8", permanent=False):
    fc = {"0": ch0}
    for i, c in enumerate(chs, start=1):
        c = dict(c)
        c.setdefault("index", i)
        c.setdefault("groupIndex", i)
        c.setdefault("label", "")
        c.setdefault("groups", [])
        fc[str(i)] = c
    for c in fc.values():
        c["deviceId"] = did
    return {"id": did, "homeId": "home-sim", "label": label, "type": dtype, "modelType": model, "modelId": 0,
            "oem": "eQ-3", "firmwareVersion": fw, "permanentlyReachable": permanent, "updateState": "UP_TO_DATE",
            "connectionType": "HMIP_RF", "lastStatusUpdate": int(time.time() * 1000) - random.randint(5, 900) * 1000,
            "serializedGlobalTradeItemNumber": did, "functionalChannels": fc}


def make_state():
    d = {}
    d[SGTIN] = _dev(SGTIN, "", "HOME_CONTROL_ACCESS_POINT", "HmIP-HAP2",
                    _base(mains=True, chtype="ACCESS_CONTROLLER_CHANNEL", dutyCycleLevel=3.5, carrierSense=2.1,
                          signalBrightness=1.0, accessPointPriority=1), fw="2.4.4", permanent=True)
    d["3014F711A0000EBD8999A001"] = _dev(
        "3014F711A0000EBD8999A001", "Heizkörper Fenster", "HEATING_THERMOSTAT_EVO", "HmIP-eTRV-E",
        _base(rssi=-61, chtype="DEVICE_OPERATIONLOCK", operationLockActive=False),
        {"functionalChannelType": "HEATING_THERMOSTAT_CHANNEL", "valveActualTemperature": 21.3,
         "setPointTemperature": 21.0, "valvePosition": 0.24, "valveState": "ADAPTION_DONE", "temperatureOffset": 0.0})
    d["3014F711A0000EBD8999A002"] = _dev(
        "3014F711A0000EBD8999A002", "Wandthermostat", "WALL_MOUNTED_THERMOSTAT_PRO", "HmIP-WTH-2",
        _base(rssi=-55, chtype="DEVICE_OPERATIONLOCK", operationLockActive=False),
        {"functionalChannelType": "WALL_MOUNTED_THERMOSTAT_PRO_CHANNEL", "actualTemperature": 21.6, "humidity": 48,
         "vaporAmount": 9.1, "setPointTemperature": 21.0, "display": "ACTUAL"})
    d["3014F711A0000EBD8999A003"] = _dev(
        "3014F711A0000EBD8999A003", "Wandthermostat", "WALL_MOUNTED_THERMOSTAT_PRO", "HmIP-WTH-2",
        _base(rssi=-71, chtype="DEVICE_OPERATIONLOCK", operationLockActive=False),
        {"functionalChannelType": "WALL_MOUNTED_THERMOSTAT_PRO_CHANNEL", "actualTemperature": 18.2, "humidity": 55,
         "vaporAmount": 8.6, "setPointTemperature": 17.0, "display": "ACTUAL"})
    d["3014F711A0000EBD8999A004"] = _dev(
        "3014F711A0000EBD8999A004", "Fenster", "SHUTTER_CONTACT_OPTICAL_PLUS", "HmIP-SWDO-PL",
        _base(rssi=-66, chtype="DEVICE_SABOTAGE", sabotage=False),
        {"functionalChannelType": "SHUTTER_CONTACT_CHANNEL", "windowState": "TILTED", "eventDelay": 0})
    d["3014F711A0000EBD8999A005"] = _dev(
        "3014F711A0000EBD8999A005", "Außensensor", "TEMPERATURE_HUMIDITY_SENSOR_OUTDOOR", "HmIP-STHO",
        _base(rssi=-78),
        {"functionalChannelType": "CLIMATE_SENSOR_CHANNEL", "actualTemperature": 6.4, "humidity": 81, "vaporAmount": 5.9})
    d["3014F711A0000EBD8999A006"] = _dev(
        "3014F711A0000EBD8999A006", "Bewegungsmelder", "MOTION_DETECTOR_INDOOR", "HmIP-SMI",
        _base(rssi=-58, chtype="DEVICE_SABOTAGE", sabotage=False),
        {"functionalChannelType": "MOTION_DETECTION_CHANNEL", "motionDetected": False, "illumination": 12.4,
         "currentIllumination": 13.1, "motionDetectionSendInterval": "SECONDS_240", "numberOfBrightnessMeasurements": 7})
    d["3014F711A0000EBD8999A007"] = _dev(
        "3014F711A0000EBD8999A007", "Rauchmelder", "SMOKE_DETECTOR", "HmIP-SWSD",
        _base(rssi=-69),
        {"functionalChannelType": "SMOKE_DETECTOR_CHANNEL", "smokeDetectorAlarmType": "IDLE_OFF", "chamberDegraded": False})
    d["3014F711A0000EBD8999A008"] = _dev(
        "3014F711A0000EBD8999A008", "Steckdose PC", "PLUGABLE_SWITCH_MEASURING", "HmIP-PSM-2",
        _base(rssi=-49, mains=True, chtype="DEVICE_BASE", deviceOverheated=False, deviceOverloaded=False),
        {"functionalChannelType": "SWITCH_MEASURING_CHANNEL", "on": True, "currentPowerConsumption": 84.2,
         "energyCounter": 123.456, "profileMode": "AUTOMATIC"}, permanent=True)
    d["3014F711A0000EBD8999A009"] = _dev(
        "3014F711A0000EBD8999A009", "Wassermelder", "WATER_SENSOR", "HmIP-SWD",
        _base(rssi=-74, lowbat=True),
        {"functionalChannelType": "WATER_SENSOR_CHANNEL", "moistureDetected": False, "waterlevelDetected": False})
    d["3014F711A0000EBD8999A010"] = _dev(
        "3014F711A0000EBD8999A010", "Fenster", "SHUTTER_CONTACT", "HmIP-SWDO",
        _base(rssi=-88, unreach=True),
        {"functionalChannelType": "SHUTTER_CONTACT_CHANNEL", "windowState": "CLOSED", "eventDelay": 0})
    fal = [{"functionalChannelType": "FLOOR_TERMINAL_BLOCK_CHANNEL", "valvePosition": vp, "label": lb}
           for vp, lb in ((0.35, "Bad"), (0.0, "Küche"), (0.6, ""), (0.15, ""), (1.0, ""), (0.0, ""))]
    d["3014F711A0000EBD8999A011"] = _dev(
        "3014F711A0000EBD8999A011", "Fußbodenheizung", "FLOOR_TERMINAL_BLOCK_6", "HmIP-FAL230-C6",
        _base(rssi=-52, mains=True, chtype="DEVICE_GLOBAL_PUMP_CONTROL", globalPumpControl=True,
              heatingValveType="NORMALLY_CLOSE", frostProtectionTemperature=8.0),
        *fal, permanent=True)

    rooms = {
        "Wohnzimmer": ["3014F711A0000EBD8999A001", "3014F711A0000EBD8999A002"],
        "Schlafzimmer": ["3014F711A0000EBD8999A003", "3014F711A0000EBD8999A004"],
        "Balkon": ["3014F711A0000EBD8999A005"],
        "Flur": ["3014F711A0000EBD8999A006", "3014F711A0000EBD8999A007"],
        "Büro": ["3014F711A0000EBD8999A008"],
        "Bad": ["3014F711A0000EBD8999A009"],
        "Küche": ["3014F711A0000EBD8999A010"],
        "Hauswirtschaft": ["3014F711A0000EBD8999A011"],
    }
    groups = {}
    for i, (name, devs) in enumerate(rooms.items()):
        gid = f"group-meta-{i}"
        groups[gid] = {"id": gid, "homeId": "home-sim", "type": "META", "label": name, "metaGroupId": None,
                       "channels": [{"deviceId": x, "channelIndex": 1} for x in devs], "groups": []}
    groups["group-heat-0"] = {"id": "group-heat-0", "type": "HEATING", "label": "Wohnzimmer", "actualTemperature": 21.6,
                              "humidity": 48, "windowState": "CLOSED",
                              "channels": [{"deviceId": "3014F711A0000EBD8999A001", "channelIndex": 1}]}
    home = {"id": "home-sim", "connected": True, "currentAPVersion": "2.4.4", "availableAPVersion": "2.4.4",
            "updateState": "UP_TO_DATE", "dutyCycle": 3.5, "carrierSense": 2.1, "apExchangeState": "NONE",
            "location": {"city": "Musterstadt", "latitude": "51.0", "longitude": "10.0"},
            "weather": {"temperature": 7.2, "humidity": 79, "windSpeed": 11.3, "windDirection": 230,
                        "minTemperature": 3.1, "maxTemperature": 8.4, "vaporAmount": 6.1,
                        "weatherCondition": "LIGHT_CLOUDY", "weatherDayTime": "DAY"}}
    return {"home": home, "devices": d, "groups": groups, "clients": {}}


def client_auth(sg):
    return hashlib.sha512((sg + "jiLpVitHvWnIGD1yo7MA").encode()).hexdigest().upper()


class Sim:
    def __init__(self, ack_delay=5.0, pin=""):
        self.state = make_state()
        self.lock = threading.Lock()
        self.ack_delay = ack_delay
        self.pin = pin
        self.requests = {}        # deviceId -> Zeitpunkt der Anfrage
        self.tokens = {"DEMO-TOKEN"}
        self.clients = []
        self.throttle_next = False
        self.calls = []           # (pfad) aller REST-Aufrufe
        self.port = None

    def broadcast(self, events):
        msg = json.dumps({"events": {str(i): e for i, e in enumerate(events)}, "accessPointId": SGTIN})
        for c in list(self.clients):
            c.send(msg.encode(), op=0x2 if random.random() < 0.5 else 0x1)

    def device_changed(self, did):
        return {"pushEventType": "DEVICE_CHANGED", "device": copy.deepcopy(self.state["devices"][did])}

    def set(self, did, ch, field, value):
        with self.lock:
            dev = self.state["devices"][did]
            dev["functionalChannels"][str(ch)][field] = value
            dev["lastStatusUpdate"] = int(time.time() * 1000)
            ev = self.device_changed(did)
        self.broadcast([ev])

    def ticker(self):
        t0 = time.time()
        while True:
            time.sleep(3)
            t = time.time() - t0
            self.set("3014F711A0000EBD8999A002", 1, "actualTemperature", round(21.6 + 0.4 * math.sin(t / 50), 1))
            self.set("3014F711A0000EBD8999A005", 1, "actualTemperature", round(6.4 + 1.2 * math.sin(t / 70), 1))
            self.set("3014F711A0000EBD8999A008", 1, "currentPowerConsumption", round(84 + random.uniform(-9, 9), 1))
            if random.random() < 0.2:
                with self.lock:
                    cur = self.state["devices"]["3014F711A0000EBD8999A006"]["functionalChannels"]["1"]["motionDetected"]
                self.set("3014F711A0000EBD8999A006", 1, "motionDetected", not cur)
            if random.random() < 0.15:
                self.set("3014F711A0000EBD8999A011", random.randint(1, 6), "valvePosition",
                         round(random.choice([0, 0.1, 0.25, 0.4, 0.6, 0.8, 1.0]), 2))
            if random.random() < 0.1:
                self.set("3014F711A0000EBD8999A004", 1, "windowState", random.choice(["OPEN", "CLOSED", "TILTED"]))


class Conn:
    def __init__(self, sim, sock):
        self.sim, self.sock = sim, sock
        self.wlock = threading.Lock()

    def send(self, data, op=0x1):
        n = len(data)
        hdr = bytes([0x80 | op]) + (bytes([n]) if n < 126 else (b"\x7e" + struct.pack("!H", n) if n < 65536 else b"\x7f" + struct.pack("!Q", n)))
        try:
            with self.wlock:
                self.sock.sendall(hdr + data)
        except OSError:
            pass

    def recv_exact(self, n):
        b = b""
        while len(b) < n:
            c = self.sock.recv(n - len(b))
            if not c:
                raise ConnectionError
            b += c
        return b

    def respond(self, status, obj=None, reason="OK"):
        body = b"" if obj is None else json.dumps(obj).encode()
        head = f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        self.sock.sendall(head.encode() + body)

    def run(self):
        try:
            req = b""
            while b"\r\n\r\n" not in req:
                c = self.sock.recv(4096)
                if not c:
                    return
                req += c
            head, body = req.split(b"\r\n\r\n", 1)
            lines = head.decode(errors="replace").split("\r\n")
            method, path = lines[0].split(" ")[:2]
            hdr = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    hdr[k.strip().lower()] = v.strip()
            n = int(hdr.get("content-length") or 0)
            while len(body) < n:
                body += self.recv_exact(n - len(body))
            if hdr.get("upgrade", "").lower() == "websocket":
                return self.websocket(hdr)
            self.http(method, path, hdr, body)
        except (ConnectionError, OSError, ValueError):
            pass
        finally:
            if self not in self.sim.clients:
                try:
                    self.sock.close()
                except OSError:
                    pass

    # ------------------------------------------------------------ REST
    def http(self, method, path, hdr, body):
        s = self.sim
        s.calls.append(path)
        if path == "/sim/press":
            for k in s.requests:
                s.requests[k] = 0
            return self.respond(200, {})
        if path == "/sim/throttle":
            s.throttle_next = True
            return self.respond(200, {})
        if s.throttle_next:
            s.throttle_next = False
            return self.respond(429, {"errorCode": "TOO_MANY_REQUESTS"}, "Too Many Requests")
        try:
            js = json.loads(body.decode() or "{}")
        except ValueError:
            return self.respond(400, {"errorCode": "INVALID_JSON"}, "Bad Request")
        if path == "/getHost":
            if js.get("id") != SGTIN:
                return self.respond(400, {"errorCode": "INVALID_ACCESS_POINT_ID"}, "Bad Request")
            return self.respond(200, {"urlREST": f"http://127.0.0.1:{s.port}", "urlWebSocket": f"ws://127.0.0.1:{s.port}/ws",
                                      "apiVersion": "12"})
        if hdr.get("clientauth") != client_auth(SGTIN) or hdr.get("accesspoint-id") != SGTIN:
            return self.respond(403, {"errorCode": "INVALID_CLIENTAUTH"}, "Forbidden")
        if path == "/hmip/auth/connectionRequest":
            if s.pin and hdr.get("pin") != s.pin:
                return self.respond(403, {"errorCode": "INVALID_AUTHORIZATION_PIN"}, "Forbidden")
            s.requests[js.get("deviceId")] = time.time()
            return self.respond(200, None)
        if path == "/hmip/auth/isRequestAcknowledged":
            t = s.requests.get(js.get("deviceId"))
            if t is not None and time.time() - t >= s.ack_delay:
                return self.respond(200, None)
            return self.respond(400, {"errorCode": "INVALID_NUMBER_PARAMETER_VALUE"}, "Bad Request")
        if path == "/hmip/auth/requestAuthToken":
            if js.get("deviceId") not in s.requests:
                return self.respond(403, {"errorCode": "UNKNOWN_DEVICE"}, "Forbidden")
            tok = uuid.uuid4().hex.upper() + uuid.uuid4().hex.upper()
            s.tokens.add(tok)
            return self.respond(200, {"authToken": tok})
        if path == "/hmip/auth/confirmAuthToken":
            if js.get("authToken") not in s.tokens:
                return self.respond(403, {"errorCode": "INVALID_AUTH_TOKEN"}, "Forbidden")
            return self.respond(200, {"clientId": str(uuid.uuid4())})
        if path == "/hmip/home/getCurrentState":
            if hdr.get("authtoken") not in s.tokens:
                return self.respond(403, {"errorCode": "INVALID_AUTH_TOKEN"}, "Forbidden")
            with s.lock:
                st = copy.deepcopy(s.state)
            return self.respond(200, st)
        return self.respond(404, {"errorCode": "NOT_FOUND"}, "Not Found")

    # ------------------------------------------------------------ WebSocket
    def websocket(self, hdr):
        s = self.sim
        if s.throttle_next:
            s.throttle_next = False
            return self.respond(429, None, "Too Many Requests")
        if hdr.get("authtoken") not in s.tokens or hdr.get("clientauth") != client_auth(SGTIN):
            return self.respond(403, None, "Forbidden")
        key = hdr.get("sec-websocket-key", "")
        acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        self.sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Accept: {acc}\r\n\r\n").encode())
        s.clients.append(self)
        try:
            while True:
                b1, b2 = self.recv_exact(2)
                op, n = b1 & 0x0F, b2 & 0x7F
                if n == 126:
                    n = struct.unpack("!H", self.recv_exact(2))[0]
                elif n == 127:
                    n = struct.unpack("!Q", self.recv_exact(8))[0]
                mask = self.recv_exact(4) if b2 & 0x80 else b"\0\0\0\0"
                p = bytes(x ^ mask[i % 4] for i, x in enumerate(self.recv_exact(n)))
                if op == 8:
                    return
                if op == 9:
                    self.send(p, op=0xA)
        except (ConnectionError, OSError):
            pass
        finally:
            if self in s.clients:
                s.clients.remove(self)
            try:
                self.sock.close()
            except OSError:
                pass

    def kill(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
            self.sock.close()
        except OSError:
            pass


def start(port=8443, host="0.0.0.0", ticker=True, ack_delay=5.0, pin=""):
    """Startet den Simulator im Hintergrund. Rückgabe: (Sim, tatsächlicher Port)."""
    sim = Sim(ack_delay=ack_delay, pin=pin)
    if ticker:
        threading.Thread(target=sim.ticker, daemon=True).start()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(16)
    sim.port = srv.getsockname()[1]

    def accept():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=Conn(sim, c).run, daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    sim.server = srv
    return sim, sim.port


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8443
    start(port)
    print(f"Homematic-IP-Cloud-Simulator läuft auf Port {port}  (Strg+C beendet)")
    print(f'  In config.json:  "lookup_url": "http://localhost:{port}/getHost"')
    print("  Access-Point-ID: 3014-F711-A000-0000-0000-C0DE  (Systemtaste gilt nach 5 s als gedrückt)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
