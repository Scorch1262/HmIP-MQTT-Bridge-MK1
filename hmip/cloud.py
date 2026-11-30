"""Verbindung zur Homematic-IP-Cloud, über die der Access Point (HmIP-HAP2,
HmIP-HAP, HmIP-HAP-B1) erreichbar ist.

Ablauf (wie bei der Open-Source-Bibliothek homematicip-rest-api):
  1. Lookup:    https://lookup.homematic.com:48335/getHost  → REST- und WebSocket-Adresse
  2. Zustand:   POST <REST>/hmip/home/getCurrentState       → alle Geräte, Gruppen, Wetter
  3. Ereignisse: WebSocket <WS> – die Cloud schickt jede Änderung sofort

Wichtig: eQ-3 sperrt IP-Adressen, die zu viele Anfragen stellen (HTTP 429,
mindestens 15 Minuten). Deshalb wird hier NICHT im Sekundentakt abgefragt,
sondern nur bei Start, nach Verbindungsabbrüchen und in großen Abständen.
"""
import hashlib
import json
import re
import socket
import ssl
import threading
import time
import uuid
import urllib.error
import urllib.request

from .wsclient import WebSocketClient, WebSocketError

API_VERSION_HEADER = "12"
THROTTLE_COOLDOWN = 900       # Sekunden Pause nach HTTP 429
MIN_INTERVAL = 1.0            # mindestens 1 s zwischen zwei REST-Anfragen
PING_EVERY = 30
DEAD_AFTER = 95               # keine Daten/Pongs mehr → Verbindung neu aufbauen
BACKOFF_START = 8
BACKOFF_MAX = 600


class CloudError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class AuthError(CloudError):
    pass


class ThrottleError(CloudError):
    pass


# ------------------------------------------------------------------ Hilfen
def normalize_sgtin(text):
    s = re.sub(r"[\s\-:]", "", str(text or "")).upper()
    if not re.fullmatch(r"[0-9A-F]{24}", s):
        raise ValueError("Die Access-Point-ID (SGTIN) hat 24 Zeichen aus 0–9 und A–F, "
                         "z. B. 3014-F711-A000-1234-5678-9ABC. Sie steht auf der Rückseite des Access Points.")
    return s


def format_sgtin(s):
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4)) if s else ""


def client_auth_token(sgtin):
    return hashlib.sha512((sgtin + "jiLpVitHvWnIGD1yo7MA").encode("utf-8")).hexdigest().upper()


def client_characteristics(sgtin, name):
    return {
        "clientCharacteristics": {
            "apiVersion": "10",
            "applicationIdentifier": name or "HmIP-MQTT-Bridge",
            "applicationVersion": "1.0",
            "deviceManufacturer": "none",
            "deviceType": "Computer",
            "language": "de_DE",
            "osType": "Windows",
            "osVersion": "10",
        },
        "id": sgtin,
    }


class _Throttle:
    """Gemeinsam für alle Anfragen dieses Programms – die Cloud sperrt pro IP."""

    def __init__(self):
        self.lock = threading.Lock()
        self.last = 0.0
        self.blocked_until = 0.0

    def remaining(self):
        return max(0.0, self.blocked_until - time.time())

    def block(self):
        self.blocked_until = time.time() + THROTTLE_COOLDOWN

    def wait_slot(self):
        with self.lock:
            d = self.last + MIN_INTERVAL - time.time()
            if d > 0:
                time.sleep(d)
            self.last = time.time()


THROTTLE = _Throttle()
_SSL = ssl.create_default_context()


def http_post(url, body, headers, timeout=20):
    """POST mit JSON. Rückgabe (Status, JSON oder None). Wirft nur bei
    Netzwerkfehlern (CloudError) und bei Drosselung (ThrottleError)."""
    rem = THROTTLE.remaining()
    if rem > 0:
        raise ThrottleError(f"Cloud-Sperre wegen zu vieler Anfragen – noch {int(rem // 60) + 1} min warten", 429)
    THROTTLE.wait_slot()
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers=dict(headers))
    try:
        ctx = _SSL if url.startswith("https") else None
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read() or b""
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, socket.gaierror):
            raise CloudError("Cloud-Adresse nicht auflösbar – besteht eine Internetverbindung?")
        if isinstance(reason, ssl.SSLError):
            raise CloudError(f"TLS-Fehler ({reason.reason or reason})")
        raise CloudError(f"Cloud nicht erreichbar ({getattr(reason, 'strerror', None) or reason})")
    except (socket.timeout, TimeoutError):
        raise CloudError("Cloud antwortet nicht (Zeitüberschreitung)")
    except OSError as e:
        raise CloudError(f"Netzwerkfehler ({e.strerror or e})")
    if status == 429:
        THROTTLE.block()
        raise ThrottleError("Die Homematic-IP-Cloud hat diese IP wegen zu vieler Anfragen gesperrt "
                            "(HTTP 429) – automatischer neuer Versuch in 15 Minuten", 429)
    js = None
    if raw:
        try:
            js = json.loads(raw.decode("utf-8"))
        except ValueError:
            js = None
    return status, js


def _err_text(status, js):
    code = js.get("errorCode") if isinstance(js, dict) else None
    return f"HTTP {status}" + (f" ({code})" if code else "")


def lookup(lookup_url, sgtin, client_name):
    status, js = http_post(lookup_url, client_characteristics(sgtin, client_name),
                           {"content-type": "application/json", "accept": "application/json"})
    if status != 200 or not isinstance(js, dict) or not js.get("urlREST"):
        if status in (400, 404):
            raise CloudError(f"Access Point {format_sgtin(sgtin)} ist der Cloud nicht bekannt – SGTIN prüfen "
                             f"({_err_text(status, js)})", status)
        raise CloudError(f"Lookup der Cloud-Adresse fehlgeschlagen ({_err_text(status, js)})", status)
    return js["urlREST"].rstrip("/"), js.get("urlWebSocket") or ""


# ------------------------------------------------------------------ Anmeldung
def pair(sgtin, pin, client_name, lookup_url, progress, cancel, timeout=180):
    """Meldet dieses Programm als neuen Client am Access Point an.
    progress(text) meldet den Fortschritt, cancel ist ein threading.Event.
    Rückgabe: (auth_token, client_id)."""
    sg = normalize_sgtin(sgtin)
    progress("Suche den Access Point in der Cloud …")
    rest, _ws = lookup(lookup_url, sg, client_name)
    hdr = {
        "content-type": "application/json",
        "accept": "application/json",
        "VERSION": API_VERSION_HEADER,
        "CLIENTAUTH": client_auth_token(sg),
        "ACCESSPOINT-ID": sg,
    }
    pin = str(pin or "").strip()
    if pin:
        hdr["PIN"] = pin
    device_id = str(uuid.uuid4())
    status, js = http_post(f"{rest}/hmip/auth/connectionRequest",
                           {"deviceId": device_id, "deviceName": client_name, "sgtin": sg}, hdr)
    if status != 200:
        code = js.get("errorCode", "") if isinstance(js, dict) else ""
        if status in (401, 403) or "PIN" in str(code).upper():
            raise CloudError("Anfrage abgelehnt – in der Homematic-IP-App ist vermutlich eine System-PIN "
                             f"gesetzt. Bitte die PIN mit eintragen. ({_err_text(status, js)})", status)
        raise CloudError(f"Anmeldeanfrage abgelehnt ({_err_text(status, js)})", status)
    progress("Jetzt die Systemtaste am Access Point kurz drücken …")
    end = time.time() + timeout
    while True:
        if cancel.is_set():
            raise CloudError("Anmeldung abgebrochen")
        status, js = http_post(f"{rest}/hmip/auth/isRequestAcknowledged",
                               {"deviceId": device_id, "accessPointId": sg}, hdr)
        if status == 200:
            break
        if time.time() > end:
            raise CloudError(f"Die Systemtaste wurde nicht innerhalb von {timeout // 60} Minuten gedrückt")
        if cancel.wait(3):
            raise CloudError("Anmeldung abgebrochen")
    progress("Taste erkannt – hole Zugangsschlüssel …")
    status, js = http_post(f"{rest}/hmip/auth/requestAuthToken", {"deviceId": device_id}, hdr)
    token = js.get("authToken") if isinstance(js, dict) else None
    if status != 200 or not token:
        raise CloudError(f"Zugangsschlüssel nicht erhalten ({_err_text(status, js)})", status)
    status, js = http_post(f"{rest}/hmip/auth/confirmAuthToken", {"deviceId": device_id, "authToken": token}, hdr)
    client_id = js.get("clientId") if isinstance(js, dict) else None
    if status != 200 or not client_id:
        raise CloudError(f"Zugangsschlüssel nicht bestätigt ({_err_text(status, js)})", status)
    return token, client_id


# ------------------------------------------------------------------ Dauerverbindung
class HmipCloud:
    def __init__(self, log, on_state, on_events):
        self.log = log
        self.on_state = on_state
        self.on_events = on_events
        self.sgtin = ""
        self.token = ""
        self.client_name = ""
        self.lookup_url = ""
        self.full_sync_min = 360
        self.rest_url = ""
        self.ws_url = ""
        self.connected = False       # Ereignis-WebSocket steht
        self.have_state = False
        self.auth_invalid = False
        self.last_error = ""
        self.events = 0
        self.syncs = 0
        self.last_event = 0.0
        self.last_sync = 0.0
        self.connected_since = 0.0
        self.on_connected = None     # optional: Rückruf nach Aufbau der Ereignis-Verbindung
        self._ws = None
        self._stop = threading.Event()
        self._sync_req = threading.Event()
        self._thread = None

    # ------------------------------------------------------------ Steuerung
    def configure(self, sgtin, token, client_name, lookup_url, full_sync_min):
        self.stop()
        self.sgtin = sgtin
        self.token = token
        self.client_name = client_name
        self.lookup_url = lookup_url
        self.full_sync_min = int(full_sync_min or 0)
        self.rest_url = self.ws_url = ""
        self.auth_invalid = False
        self.have_state = False
        self._stop.clear()
        if not sgtin or not token:
            self.last_error = "Noch nicht am Access Point angemeldet"
            return
        self.last_error = ""
        self._thread = threading.Thread(target=self._run, name="hmip", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        ws = self._ws
        if ws:
            ws.close()
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=5)
        self._thread = None
        self.connected = False

    def request_sync(self):
        """Kompletten Zustand neu abholen (höchstens einmal pro Minute)."""
        if time.time() - self.last_sync < 60:
            raise CloudError("Ein kompletter Abgleich ist höchstens einmal pro Minute möglich "
                             "(Schutz vor der Cloud-Sperre)")
        if not self.connected:
            raise CloudError("Nicht mit der Cloud verbunden")
        self._sync_req.set()

    @property
    def throttled_s(self):
        return int(THROTTLE.remaining())

    # ------------------------------------------------------------ intern
    def _headers(self):
        return {
            "content-type": "application/json",
            "accept": "application/json",
            "VERSION": API_VERSION_HEADER,
            "AUTHTOKEN": self.token,
            "CLIENTAUTH": client_auth_token(self.sgtin),
            "ACCESSPOINT-ID": self.sgtin,
        }

    def _fetch_state(self):
        status, js = http_post(f"{self.rest_url}/hmip/home/getCurrentState",
                               client_characteristics(self.sgtin, self.client_name), self._headers(), timeout=30)
        if status in (401, 403):
            raise AuthError("Die Cloud lehnt den Zugangsschlüssel ab – wurde die Bridge in der App entfernt? "
                            "Bitte unter „Verbindung“ neu anmelden.", status)
        if status != 200 or not isinstance(js, dict) or "devices" not in js:
            raise CloudError(f"Zustand konnte nicht geladen werden ({_err_text(status, js)})", status)
        self.last_sync = time.time()
        self.syncs += 1
        self.have_state = True
        self.on_state(js)

    def _run(self):
        backoff = BACKOFF_START
        fails = 0
        while not self._stop.is_set():
            rem = THROTTLE.remaining()
            if rem > 0:
                self.last_error = f"Cloud-Sperre wegen zu vieler Anfragen – nächster Versuch in {int(rem // 60) + 1} min"
                self._stop.wait(min(rem, 30))
                continue
            started = time.time()
            try:
                if not self.rest_url or fails >= 3:
                    self.rest_url, self.ws_url = lookup(self.lookup_url, self.sgtin, self.client_name)
                    fails = 0
                self._fetch_state()
                self._listen()
            except AuthError as e:
                self.auth_invalid = True
                self.last_error = str(e)
                self.log("Cloud: " + self.last_error)
                break
            except ThrottleError as e:
                self.last_error = str(e)
                self.log("Cloud: " + self.last_error)
                continue
            except (CloudError, WebSocketError, OSError, ValueError) as e:
                fails += 1
                msg = str(e) or e.__class__.__name__
                if msg != self.last_error:
                    self.log("Cloud: " + msg)
                self.last_error = msg
            finally:
                ws, self._ws = self._ws, None
                if ws:
                    ws.close()
                if self.connected:
                    self.log("Ereignis-Verbindung zur Cloud getrennt")
                self.connected = False
            if self._stop.is_set():
                break
            if time.time() - started > 60:
                backoff = BACKOFF_START
            self._stop.wait(backoff)
            backoff = min(backoff * 2, BACKOFF_MAX)

    def _listen(self):
        if not self.ws_url:
            raise CloudError("Cloud hat keine WebSocket-Adresse geliefert")
        ws = WebSocketClient(self.ws_url, headers={
            "AUTHTOKEN": self.token,
            "CLIENTAUTH": client_auth_token(self.sgtin),
            "ACCESSPOINT-ID": self.sgtin,
        }, timeout=30)
        try:
            ws.connect()
        except WebSocketError as e:
            if e.status == 429:
                THROTTLE.block()
                raise ThrottleError("WebSocket: Cloud-Sperre wegen zu vieler Anfragen (HTTP 429)", 429)
            if e.status in (401, 403):
                raise AuthError("Die Cloud lehnt den Zugangsschlüssel ab – bitte unter „Verbindung“ neu anmelden.",
                                e.status)
            raise
        self._ws = ws
        if self._stop.is_set():
            return
        ws.settimeout(1.0)
        self.connected = True
        self.connected_since = time.time()
        self.last_error = ""
        self.log("Mit der Homematic-IP-Cloud verbunden – Ereignisse werden empfangen")
        if self.on_connected:
            self.on_connected()
        last_ping = time.time()
        while not self._stop.is_set():
            try:
                msg = ws.recv_message()
                self._handle(msg)
            except socket.timeout:
                pass
            now = time.time()
            if now - last_ping >= PING_EVERY:
                ws.ping()
                last_ping = now
            if now - ws.last_rx > DEAD_AFTER:
                raise CloudError("Cloud antwortet nicht mehr auf Pings – baue Verbindung neu auf")
            due = self.full_sync_min > 0 and now - self.last_sync >= self.full_sync_min * 60
            if due or self._sync_req.is_set():
                self._sync_req.clear()
                self._fetch_state()
                self.log("Kompletter Abgleich mit der Cloud durchgeführt")

    def _handle(self, msg):
        try:
            js = json.loads(msg)
        except ValueError:
            return
        if not isinstance(js, dict):
            return
        ev = js.get("events")
        if isinstance(ev, dict) and ev:
            self.events += len(ev)
            self.last_event = time.time()
            self.on_events(list(ev.values()))
