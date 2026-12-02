"""HTTP-Server mit JSON-API und eingebetteter Weboberfläche."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .cloud import CloudError
from .config import BOOL_FORMATS
from .icons import ICONS, MANIFEST
from .page import PAGE


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class WebUI:
    def __init__(self, bridge, cfg):
        self.bridge = bridge
        self.cfg = cfg
        self.httpd = None
        self.port = None

    def start(self, port=None):
        w = self.cfg.get("web")
        port = int(w["port"] if port is None else port)
        httpd = _Server((w.get("bind") or "0.0.0.0", port), _make_handler(self))
        old, self.httpd, self.port = self.httpd, httpd, httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, name=f"http-{self.port}", daemon=True).start()
        if old:
            def later():
                time.sleep(1.5)
                old.shutdown()
                old.server_close()
            threading.Thread(target=later, daemon=True).start()
        return self.port

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()


def _settings_view(cfg):
    d = {"hmip": cfg.get("hmip"), "mqtt": cfg.get("mqtt"), "web": cfg.get("web")}
    d["mqtt"]["has_password"] = bool(d["mqtt"].pop("password", ""))
    for k in ("auth_token", "lookup_url"):
        d["hmip"].pop(k, None)
    d["bool_formats"] = list(BOOL_FORMATS)
    return d


def _validate_settings(body, cur):
    """Prüft die Eingaben und liefert (neue Konfiguration, Fehlerliste)."""
    errs = []
    new = json.loads(json.dumps(cur))
    hm = body.get("hmip", {})
    mq = body.get("mqtt", {})
    wb = body.get("web", {})

    def port(v, name):
        try:
            p = int(v)
            if 1 <= p <= 65535:
                return p
        except (TypeError, ValueError):
            pass
        errs.append(f"{name}: Port muss zwischen 1 und 65535 liegen")
        return None

    h = new["hmip"]
    try:
        fs = int(hm.get("full_sync_min", h["full_sync_min"]))
        if fs != 0 and not 30 <= fs <= 1440:
            raise ValueError
        h["full_sync_min"] = fs
    except (TypeError, ValueError):
        errs.append("Kompletter Abgleich: 0 (aus) oder 30 bis 1440 Minuten")
    h["weather"] = bool(hm.get("weather", h["weather"]))
    h["raw_values"] = bool(hm.get("raw_values", h["raw_values"]))

    m = new["mqtt"]
    m["host"] = str(mq.get("host", m["host"])).strip()
    p = port(mq.get("port", m["port"]), "MQTT")
    if p:
        m["port"] = p
    m["user"] = str(mq.get("user", m["user"]))
    if mq.get("password_changed"):
        m["password"] = str(mq.get("password", ""))
    m["tls"] = bool(mq.get("tls", m["tls"]))
    cid = str(mq.get("client_id", m["client_id"])).strip()
    if not cid or len(cid) > 64:
        errs.append("Client-ID darf nicht leer und höchstens 64 Zeichen lang sein")
    m["client_id"] = cid
    bt = str(mq.get("base_topic", m["base_topic"])).strip().strip("/")
    if "#" in bt or "+" in bt:
        errs.append("Basis-Topic darf kein # oder + enthalten (leer = ohne Basis-Topic)")
    m["base_topic"] = bt
    m["room_in_topic"] = bool(mq.get("room_in_topic", m["room_in_topic"]))
    m["retain"] = bool(mq.get("retain", m["retain"]))
    m["json_topic"] = bool(mq.get("json_topic", m["json_topic"]))
    bf = mq.get("bool_format", m["bool_format"])
    if bf not in BOOL_FORMATS:
        errs.append("Unbekanntes Format für Ja/Nein-Werte")
    m["bool_format"] = bf
    try:
        rp = int(mq.get("republish_s", m["republish_s"]))
        if rp != 0 and not 10 <= rp <= 86400:
            raise ValueError
        m["republish_s"] = rp
    except (TypeError, ValueError):
        errs.append("Wiederholt senden: 0 (aus) oder 10 bis 86400 Sekunden")

    wp = port(wb.get("port", new["web"]["port"]), "Webseite")
    if wp:
        new["web"]["port"] = wp
    return new, errs


def _make_handler(ui):
    bridge, cfg = ui.bridge, ui.cfg

    class H(BaseHTTPRequestHandler):
        server_version = "HmIPMQTTBridge"

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False))

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                raise ValueError("Anfrage zu groß")
            raw = self.rfile.read(n) if n else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("Ungültige Anfrage")
            return data

        def do_GET(self):
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                return self._send(200, PAGE.replace("__VERSION__", bridge.version), "text/html; charset=utf-8")
            if path == "/api/data":
                return self._json(bridge.snapshot())
            if path == "/api/settings":
                return self._json(_settings_view(cfg))
            if path in ICONS:
                return self._send(200, ICONS[path], "image/png", "public, max-age=86400")
            if path == "/manifest.webmanifest":
                return self._send(200, MANIFEST, "application/manifest+json; charset=utf-8", "public, max-age=3600")
            self._send(404, "Nicht gefunden", "text/plain; charset=utf-8")

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._body()
            except ValueError as e:
                return self._json({"ok": False, "error": str(e)}, 400)
            try:
                if path == "/api/settings":
                    return self._save_settings(body)
                if path == "/api/pair":
                    bridge.start_pairing(str(body.get("sgtin", "")), str(body.get("pin", "")))
                    return self._json({"ok": True})
                if path == "/api/pair_cancel":
                    bridge.cancel_pairing()
                    return self._json({"ok": True})
                if path == "/api/logout":
                    bridge.logout()
                    return self._json({"ok": True})
                if path == "/api/sync":
                    bridge.cloud.request_sync()
                    return self._json({"ok": True})
                if path == "/api/device":
                    off = body.get("off_values") or []
                    if not isinstance(off, list) or not all(isinstance(k, str) and 0 < len(k) <= 80 for k in off):
                        raise ValueError("Ungültige Werteauswahl")
                    bridge.set_device(str(body.get("id", "")), body.get("name"), str(body.get("topic", "")),
                                      body.get("enabled", True) is not False, bool(body.get("no_base")), off,
                                      cn if isinstance(cn := body.get("channel_names"), dict) else None)
                    return self._json({"ok": True})
                if path == "/api/republish":
                    with bridge.lock:
                        bridge._publish_all(force=True)
                    if not bridge.mqtt.connected:
                        return self._json({"ok": False, "error": "Nicht mit dem MQTT-Broker verbunden"})
                    return self._json({"ok": True})
            except CloudError as e:
                return self._json({"ok": False, "error": str(e)}, 400)
            except (ValueError, TypeError) as e:
                return self._json({"ok": False, "error": str(e) or "Ungültige Eingabe"}, 400)
            self._send(404, "Nicht gefunden", "text/plain; charset=utf-8")

        def _save_settings(self, body):
            cur = {"hmip": cfg.get("hmip"), "mqtt": cfg.get("mqtt"), "web": cfg.get("web")}
            new, errs = _validate_settings(body, cur)
            if errs:
                return self._json({"ok": False, "error": " · ".join(errs)}, 400)
            port_changed = new["web"]["port"] != ui.port
            if port_changed:
                try:   # erst neuen Port öffnen, dann speichern – sonst sperrt man sich aus
                    ui.start(new["web"]["port"])
                except OSError as e:
                    return self._json({"ok": False, "error": f"Port {new['web']['port']} ist nicht frei ({e.strerror or e})"}, 400)
            h_old, m_old = cur["hmip"], cur["mqtt"]
            h_new, m_new = new["hmip"], new["mqtt"]
            topics_moved = (m_old["base_topic"] != m_new["base_topic"]
                            or m_old["room_in_topic"] != m_new["room_in_topic"])
            if topics_moved:
                bridge.clear_all_topics()
            with cfg.lock:
                cfg.data["hmip"] = h_new
                cfg.data["mqtt"] = m_new
                cfg.data["web"] = new["web"]
                cfg.save()
            bridge.cloud.full_sync_min = h_new["full_sync_min"]
            if (h_old["weather"], h_old["raw_values"]) != (h_new["weather"], h_new["raw_values"]) or topics_moved:
                bridge.rebuild()
            if m_old != m_new:
                bridge.apply_mqtt()
            bridge.log("Einstellungen gespeichert")
            return self._json({"ok": True, "port": new["web"]["port"], "port_changed": port_changed})

    return H
