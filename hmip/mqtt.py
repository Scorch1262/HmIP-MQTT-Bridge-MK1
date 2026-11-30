"""Minimaler MQTT-3.1.1-Client (nur Standardbibliothek).

Kann: Verbinden mit Benutzer/Passwort, Last Will, Publish (QoS 0, retain),
Keepalive-Ping, automatisches Wiederverbinden. Mehr braucht die Bridge nicht.
"""
import socket
import ssl
import struct
import threading
import time

CONNACK_FEHLER = {
    1: "Protokollversion vom Broker abgelehnt",
    2: "Client-ID vom Broker abgelehnt",
    3: "Broker nicht verfügbar",
    4: "Benutzername oder Passwort falsch",
    5: "Nicht berechtigt",
}


def _str(s):
    b = s.encode("utf-8")
    return struct.pack("!H", len(b)) + b


def _remaining_len(n):
    out = b""
    while True:
        d = n % 128
        n //= 128
        if n:
            d |= 0x80
        out += bytes([d])
        if not n:
            return out


class MqttClient:
    def __init__(self, log=print):
        self.log = log
        self.cfg = {}
        self.sock = None
        self.connected = False
        self.last_error = ""
        self.sent = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._on_connect = []
        self._last_tx = 0.0

    # ------------------------------------------------------------ Steuerung
    def configure(self, cfg):
        """cfg: host, port, user, password, client_id, tls, keepalive, will_topic"""
        self.stop()
        self.cfg = dict(cfg)
        self._stop.clear()
        if not self.cfg.get("host"):
            self.last_error = "Kein Broker eingetragen"
            return
        self._thread = threading.Thread(target=self._run, name="mqtt", daemon=True)
        self._thread.start()

    def on_connect(self, fn):
        self._on_connect.append(fn)

    def stop(self):
        self._stop.set()
        self._disconnect(clean=True)
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=3)
        self._thread = None

    # ------------------------------------------------------------ Publish
    def publish(self, topic, payload, retain=True):
        if not self.connected or not topic:
            return False
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        flags = 0x30 | (0x01 if retain else 0)
        body = _str(topic) + payload
        pkt = bytes([flags]) + _remaining_len(len(body)) + body
        return self._send(pkt, count=True)

    # ------------------------------------------------------------ Intern
    def _send(self, pkt, count=False):
        with self._lock:
            s = self.sock
            if not s:
                return False
            try:
                s.sendall(pkt)
                self._last_tx = time.time()
                if count:
                    self.sent += 1
                return True
            except OSError as e:
                self.last_error = f"Senden fehlgeschlagen: {e}"
        self._disconnect()
        return False

    def _disconnect(self, clean=False):
        with self._lock:
            s, self.sock = self.sock, None
            was = self.connected
            self.connected = False
        if s:
            try:
                if clean and was:
                    wt = self.cfg.get("will_topic")
                    if wt:  # sauber abmelden: Status selbst auf offline setzen
                        body = _str(wt) + b"offline"
                        s.sendall(bytes([0x31]) + _remaining_len(len(body)) + body)
                    s.sendall(b"\xe0\x00")
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass

    def _connect_once(self):
        c = self.cfg
        host, port = c["host"], int(c.get("port") or 1883)
        keep = int(c.get("keepalive") or 30)
        try:
            s = socket.create_connection((host, port), timeout=8)
        except socket.gaierror:
            raise ConnectionError(f"Broker-Adresse {host} nicht gefunden")
        except ConnectionRefusedError:
            raise ConnectionError(f"Broker {host}:{port} lehnt die Verbindung ab")
        except socket.timeout:
            raise ConnectionError(f"Broker {host}:{port} antwortet nicht")
        except OSError as e:
            raise ConnectionError(f"Broker {host}:{port} nicht erreichbar ({e.strerror or e})")
        if c.get("tls"):
            ctx = ssl.create_default_context()
            if c.get("tls_insecure"):
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=host)
        flags = 0x02  # clean session
        payload = _str(c.get("client_id") or "hmip-mqtt-bridge")
        wt = c.get("will_topic")
        if wt:
            flags |= 0x04 | 0x20  # will flag, will retain, QoS 0
            payload += _str(wt) + struct.pack("!H", 7) + b"offline"
        if c.get("user"):
            flags |= 0x80
            payload += _str(c["user"])
            if c.get("password"):
                flags |= 0x40
                payload += _str(c["password"])
        var = _str("MQTT") + bytes([4, flags]) + struct.pack("!H", keep)
        body = var + payload
        s.sendall(bytes([0x10]) + _remaining_len(len(body)) + body)
        s.settimeout(8)
        resp = b""
        while len(resp) < 4:
            chunk = s.recv(4 - len(resp))
            if not chunk:
                s.close()
                raise ConnectionError("Broker hat die Verbindung sofort getrennt")
            resp += chunk
        if resp[0] != 0x20:
            s.close()
            raise ConnectionError("Unerwartete Antwort vom Broker")
        if resp[3] != 0:
            s.close()
            raise ConnectionError(CONNACK_FEHLER.get(resp[3], f"Broker-Fehler {resp[3]}"))
        s.settimeout(1.0)
        with self._lock:
            self.sock = s
            self.connected = True
            self._last_tx = time.time()
        self.last_error = ""

    def _run(self):
        delay = 2
        while not self._stop.is_set():
            try:
                self._connect_once()
                self.log(f"MQTT verbunden mit {self.cfg['host']}:{self.cfg.get('port') or 1883}")
                delay = 2
                for fn in list(self._on_connect):
                    try:
                        fn()
                    except Exception as e:  # pragma: no cover
                        self.log(f"MQTT on_connect Fehler: {e}")
                self._loop()
            except ConnectionError as e:
                if str(e) != self.last_error:
                    self.log(f"MQTT: {e}")
                self.last_error = str(e)
            except Exception as e:
                self.last_error = f"MQTT-Fehler: {e}"
                self.log(self.last_error)
            self._disconnect()
            if self._stop.wait(delay):
                break
            delay = min(delay * 2, 30)

    def _loop(self):
        keep = int(self.cfg.get("keepalive") or 30)
        while not self._stop.is_set():
            s = self.sock
            if not s:
                return
            try:
                data = s.recv(1024)
                if not data:
                    self.last_error = "Broker hat die Verbindung getrennt"
                    self.log("MQTT: " + self.last_error)
                    return
                # Eingehende Pakete (PINGRESP) werden nur verworfen.
            except socket.timeout:
                pass
            except OSError as e:
                self.last_error = f"Verbindung verloren ({e})"
                self.log("MQTT: " + self.last_error)
                return
            if time.time() - self._last_tx > keep * 0.6:
                if not self._send(b"\xc0\x00"):
                    return
