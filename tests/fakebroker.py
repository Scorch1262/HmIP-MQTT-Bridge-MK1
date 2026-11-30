"""Winziger MQTT-Broker-Ersatz für Tests: nimmt Verbindungen an und merkt sich
alle PUBLISH-Pakete (Topic, Payload, Retain) in Reihenfolge."""
import socket
import struct
import threading


class FakeBroker:
    def __init__(self, require_user=None, require_pw=None):
        self.msgs = []
        self.retained = {}
        self.connects = []
        self.require = (require_user, require_pw)
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.port = self.srv.getsockname()[1]
        self.clients = []
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.srv.close()
        for c in self.clients:
            try:
                c.close()
            except OSError:
                pass

    def kick(self):
        for c in self.clients:
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass
        self.clients = []

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.clients.append(c)
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    @staticmethod
    def _read(c, n):
        b = b""
        while len(b) < n:
            x = c.recv(n - len(b))
            if not x:
                raise ConnectionError
            b += x
        return b

    def _client(self, c):
        try:
            while True:
                h = self._read(c, 1)[0]
                mult, ln = 1, 0
                while True:
                    d = self._read(c, 1)[0]
                    ln += (d & 127) * mult
                    mult *= 128
                    if not d & 128:
                        break
                body = self._read(c, ln) if ln else b""
                t = h >> 4
                if t == 1:  # CONNECT
                    info = self._parse_connect(body)
                    self.connects.append(info)
                    ok = True
                    if self.require[0] is not None:
                        ok = info.get("user") == self.require[0] and info.get("password") == self.require[1]
                    c.sendall(b"\x20\x02\x00" + (b"\x00" if ok else b"\x04"))
                    if not ok:
                        c.close()
                        return
                elif t == 3:  # PUBLISH
                    tl = struct.unpack("!H", body[:2])[0]
                    topic = body[2:2 + tl].decode()
                    pos = 2 + tl
                    if (h >> 1) & 3:
                        pos += 2
                    payload = body[pos:].decode("utf-8", errors="replace")
                    retain = bool(h & 1)
                    self.msgs.append((topic, payload, retain))
                    if retain:
                        if payload == "":
                            self.retained.pop(topic, None)
                        else:
                            self.retained[topic] = payload
                elif t == 12:  # PINGREQ
                    c.sendall(b"\xd0\x00")
                elif t == 14:
                    return
        except (ConnectionError, OSError):
            pass

    @staticmethod
    def _parse_connect(b):
        def s(pos):
            n = struct.unpack("!H", b[pos:pos + 2])[0]
            return b[pos + 2:pos + 2 + n].decode(), pos + 2 + n
        _, pos = s(0)
        flags = b[pos + 1]
        pos += 4
        info = {}
        info["client_id"], pos = s(pos)
        if flags & 0x04:
            info["will_topic"], pos = s(pos)
            info["will_msg"], pos = s(pos)
            info["will_retain"] = bool(flags & 0x20)
        if flags & 0x80:
            info["user"], pos = s(pos)
        if flags & 0x40:
            info["password"], pos = s(pos)
        return info
