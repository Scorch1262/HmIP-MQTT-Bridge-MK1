"""Schlanker WebSocket-Client (RFC 6455) nur mit der Python-Standardbibliothek.

Für den Ereignis-Kanal der Homematic-IP-Cloud: wss:// mit eigenen Kopfzeilen
(AUTHTOKEN, CLIENTAUTH, ACCESSPOINT-ID), Text- und Binär-Frames,
Fragmentierung, Ping/Pong, Close.
"""
import base64
import os
import socket
import ssl
import struct
import threading
import time
from urllib.parse import urlparse

OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


class WebSocketError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class WebSocketClient:
    def __init__(self, url, headers=None, timeout=20.0):
        self.url = url
        self.headers = dict(headers or {})
        self.timeout = timeout
        self.sock = None
        self.last_rx = 0.0
        self._send_lock = threading.Lock()
        self._buf = b""

    # ------------------------------------------------------------ Verbindung
    def connect(self):
        u = urlparse(self.url)
        if u.scheme not in ("ws", "wss"):
            raise WebSocketError("WebSocket-Adresse muss mit ws:// oder wss:// beginnen")
        host = u.hostname
        if not host:
            raise WebSocketError("Keine Host-Adresse angegeben")
        port = u.port or (443 if u.scheme == "wss" else 80)
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        try:
            sock = socket.create_connection((host, port), timeout=self.timeout)
        except socket.gaierror:
            raise WebSocketError(f"Host {host} nicht gefunden – Internetverbindung prüfen")
        except OSError as e:
            raise WebSocketError(f"Keine Verbindung zu {host}:{port} ({_os_text(e)})")
        try:
            if u.scheme == "wss":
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)
            key = base64.b64encode(os.urandom(16)).decode()
            hosthdr = f"[{host}]" if ":" in host else host
            lines = [
                f"GET {path} HTTP/1.1",
                f"Host: {hosthdr}:{port}",
                "Upgrade: websocket",
                "Connection: Upgrade",
                f"Sec-WebSocket-Key: {key}",
                "Sec-WebSocket-Version: 13",
            ]
            lines += [f"{k}: {v}" for k, v in self.headers.items() if v is not None]
            sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = sock.recv(4096)
                if not chunk:
                    raise WebSocketError("Gegenstelle hat den Handshake abgebrochen")
                head += chunk
                if len(head) > 65536:
                    raise WebSocketError("Ungültige Antwort beim Handshake")
        except ssl.SSLError as e:
            sock.close()
            raise WebSocketError(f"TLS-Fehler ({e.reason or e})")
        except OSError as e:
            sock.close()
            if isinstance(e, WebSocketError):
                raise
            raise WebSocketError(f"Handshake fehlgeschlagen ({_os_text(e)})")
        except WebSocketError:
            sock.close()
            raise
        header, rest = head.split(b"\r\n\r\n", 1)
        status = header.split(b"\r\n", 1)[0].decode(errors="replace").strip()
        parts = status.split(" ")
        code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        if code != 101:
            sock.close()
            raise WebSocketError(f"Kein WebSocket-Endpunkt (Antwort: {status})", status=code)
        self.sock = sock
        self._buf = rest
        self.last_rx = time.time()

    def close(self):
        s, self.sock = self.sock, None
        if s:
            try:
                self._send_frame(OP_CLOSE, struct.pack("!H", 1000), sock=s)
            except Exception:
                pass
            try:
                s.close()
            except Exception:
                pass

    # ------------------------------------------------------------ Senden
    def send_text(self, text):
        self._send_frame(OP_TEXT, text.encode("utf-8"))

    def ping(self):
        self._send_frame(OP_PING, b"hmb")

    def _send_frame(self, opcode, payload, sock=None):
        sock = sock or self.sock
        if sock is None:
            raise WebSocketError("Nicht verbunden")
        n = len(payload)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack("!H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack("!Q", n)
        mask = os.urandom(4)
        with self._send_lock:
            sock.sendall(hdr + mask + _mask(payload, mask))

    # ------------------------------------------------------------ Empfangen
    def _read_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise WebSocketError("Verbindung von der Gegenstelle getrennt")
            self._buf += chunk
            self.last_rx = time.time()
        data, self._buf = self._buf[:n], self._buf[n:]
        return data

    def recv_message(self):
        """Liefert die nächste Nachricht (Text oder Binär) als str.
        socket.timeout wird durchgereicht – unvollständige Frames bleiben im Puffer."""
        parts = []
        while True:
            # Kopf erst prüfen, wenn er vollständig da ist (Timeout-sicher)
            b1, b2 = self._peek_header()
            op = b1 & 0x0F
            n = b2 & 0x7F
            hl = 2 + (2 if n == 126 else 8 if n == 127 else 0) + (4 if b2 & 0x80 else 0)
            self._fill(hl)
            if n == 126:
                n = struct.unpack("!H", self._buf[2:4])[0]
            elif n == 127:
                n = struct.unpack("!Q", self._buf[2:10])[0]
            self._fill(hl + n)
            frame, self._buf = self._buf[:hl + n], self._buf[hl + n:]
            payload = frame[hl:]
            if b2 & 0x80:
                payload = _mask(payload, frame[hl - 4:hl])
            fin = b1 & 0x80
            if op == OP_PING:
                self._send_frame(OP_PONG, payload)
                continue
            if op == OP_PONG:
                continue
            if op == OP_CLOSE:
                code = struct.unpack("!H", payload[:2])[0] if len(payload) >= 2 else None
                raise WebSocketError(f"Gegenstelle hat die Verbindung geschlossen (Code {code})")
            if op in (OP_TEXT, OP_BIN):
                parts = [payload]
            elif op == OP_CONT:
                parts.append(payload)
            if fin:
                return b"".join(parts).decode("utf-8", errors="replace")

    def _peek_header(self):
        self._fill(2)
        return self._buf[0], self._buf[1]

    def _fill(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WebSocketError("Verbindung von der Gegenstelle getrennt")
            self._buf += chunk
            self.last_rx = time.time()

    def settimeout(self, t):
        if self.sock:
            self.sock.settimeout(t)


def _mask(payload, mask):
    if not payload:
        return b""
    full = (mask * (len(payload) // 4 + 1))[: len(payload)]
    return (int.from_bytes(payload, "big") ^ int.from_bytes(full, "big")).to_bytes(len(payload), "big")


def _os_text(e):
    if isinstance(e, ConnectionRefusedError):
        return "Verbindung abgelehnt"
    if isinstance(e, socket.timeout):
        return "Zeitüberschreitung"
    return getattr(e, "strerror", None) or str(e)
