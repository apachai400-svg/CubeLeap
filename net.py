import os
NICK_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nickname.txt")
import socket
import threading
import json
import time
import random


BROKER_HOST = "broker.emqx.io"
BROKER_PORT = 1883
TOPIC_PREFIX = "3dgame/tomsk/lobby_v1"


def _enc_len(n):
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        if n > 0:
            b |= 0x80
        out.append(b)
        if n == 0:
            break
    return bytes(out)


def _enc_str(s):
    b = s.encode("utf-8")
    return len(b).to_bytes(2, "big") + b


def _mqtt_connect_pkt(client_id):
    var_hdr = b"\x00\x04MQTT\x04\x02\x00\x3c"
    payload = _enc_str(client_id)
    return b"\x10" + _enc_len(len(var_hdr) + len(payload)) + var_hdr + payload


def _mqtt_sub_pkt(pkt_id, topic):
    var_hdr = pkt_id.to_bytes(2, "big")
    payload = _enc_str(topic) + b"\x00"
    return b"\x82" + _enc_len(len(var_hdr) + len(payload)) + var_hdr + payload


def _mqtt_pub_pkt(topic, text):
    var_hdr = _enc_str(topic)
    payload = text.encode("utf-8")
    return b"\x30" + _enc_len(len(var_hdr) + len(payload)) + var_hdr + payload


class NetManager:
    def __init__(self):
        self.mode = None          # None | "host" | "client"
        self.running = False
        self.scanning = False
        self.sock = None
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()

        self.player_id = f"p_{random.randint(1000, 9999)}"
        self.nickname = open(NICK_FILE, "r", encoding="utf-8").read().strip()[:16] if os.path.exists(NICK_FILE) else f"Player_{random.randint(10, 99)}"
        if not os.path.exists(NICK_FILE):
            open(NICK_FILE, "w", encoding="utf-8").write(self.nickname)

        self.room_id = f"r_{random.randint(10000, 99999)}"
        self.room_name = f"Комната {self.nickname}"
        self.color = random.choice([
            (0, 235, 255),
            (255, 95, 110),
            (75, 240, 130),
            (255, 200, 50),
            (195, 110, 255),
            (255, 140, 40),
        ])

        self.peers = {}           # pid -> {"nick", "x", "y", "z", "yaw", "color", "t"}
        self.rooms = {}           # room_id -> {"id", "name", "players", "max_players", "t"}
        self.status = "Офлайн"

    def _open_mqtt(self, sub_topic):
        s = socket.create_connection((BROKER_HOST, BROKER_PORT), timeout=5.0)
        cid = f"3dg_{self.player_id}_{random.randint(100, 999)}"
        s.sendall(_mqtt_connect_pkt(cid))
        s.recv(4)  # CONNACK
        s.sendall(_mqtt_sub_pkt(1, sub_topic))
        s.recv(5)  # SUBACK
        s.settimeout(0.5)
        return s

    def _read_exact(self, s, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = s.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Closed")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_mqtt_msg(self, s):
        first = self._read_exact(s, 1)[0]
        mult = 1
        rem_len = 0
        while True:
            b = self._read_exact(s, 1)[0]
            rem_len += (b & 0x7F) * mult
            if (b & 0x80) == 0:
                break
            mult *= 128
        body = self._read_exact(s, rem_len) if rem_len > 0 else b""
        if (first & 0xF0) == 0x30 and len(body) >= 2:
            tlen = int.from_bytes(body[:2], "big")
            topic = body[2:2 + tlen].decode("utf-8", errors="ignore")
            payload = body[2 + tlen:].decode("utf-8", errors="ignore")
            return topic, payload
        return None, None

    def _pub(self, s, topic, obj):
        pkt = _mqtt_pub_pkt(topic, json.dumps(obj))
        with self.send_lock:
            s.sendall(pkt)

    def stop(self):
        self.running = False
        self.scanning = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None
        with self.lock:
            self.peers.clear()
        self.mode = None
        self.status = "Офлайн"

    def start_room_scan(self):
        if self.scanning:
            return
        self.scanning = True
        with self.lock:
            self.rooms.clear()
        threading.Thread(target=self._scan_loop, daemon=True).start()

    def stop_room_scan(self):
        self.scanning = False

    def _scan_loop(self):
        s = None
        while self.scanning:
            try:
                if s is None:
                    s = self._open_mqtt(f"{TOPIC_PREFIX}/rooms/+")
                topic, payload = self._recv_mqtt_msg(s)
                if topic and payload:
                    info = json.loads(payload)
                    rid = str(info.get("id", ""))
                    if rid:
                        with self.lock:
                            self.rooms[rid] = {
                                "id": rid,
                                "name": str(info.get("name", "Комната"))[:24],
                                "players": int(info.get("players", 1)),
                                "max_players": int(info.get("max_players", 8)),
                                "t": time.time(),
                            }
            except socket.timeout:
                pass
            except Exception:
                if s:
                    try:
                        s.close()
                    except Exception:
                        pass
                    s = None
                time.sleep(0.6)

            now = time.time()
            with self.lock:
                stale = [k for k, v in self.rooms.items() if now - v["t"] > 4.0]
                for k in stale:
                    del self.rooms[k]
        if s:
            try:
                s.close()
            except Exception:
                pass

    def get_rooms_snapshot(self):
        with self.lock:
            return list(self.rooms.values())

    def start_host(self):
        self.stop()
        self.mode = "host"
        self.running = True
        self.status = "Подключение к сети..."
        threading.Thread(target=self._session_loop, args=(True,), daemon=True).start()

    def join_room(self, room_id, _unused=None):
        self.stop()
        self.room_id = str(room_id)
        self.mode = "client"
        self.running = True
        self.status = "Вход в комнату..."
        threading.Thread(target=self._session_loop, args=(False,), daemon=True).start()

    def _session_loop(self, is_host):
        last_beacon = 0.0
        last_ping = 0.0
        while self.running:
            try:
                s = self._open_mqtt(f"{TOPIC_PREFIX}/play/{self.room_id}/+")
                self.sock = s
                while self.running:
                    now = time.time()
                    if is_host and now - last_beacon >= 1.2:
                        with self.lock:
                            cnt = len(self.peers) + 1
                        self._pub(s, f"{TOPIC_PREFIX}/rooms/{self.room_id}", {
                            "id": self.room_id,
                            "name": self.room_name,
                            "players": cnt,
                            "max_players": 8,
                        })
                        last_beacon = now
                    if now - last_ping >= 15.0:
                        with self.send_lock:
                            s.sendall(b"\xc0\x00")  # PINGREQ
                        last_ping = now

                    try:
                        topic, payload = self._recv_mqtt_msg(s)
                        if topic and payload:
                            msg = json.loads(payload)
                            pid = msg.get("id")
                            if pid and pid != self.player_id:
                                with self.lock:
                                    self.peers[pid] = {
                                        "nick": str(msg.get("nick", "Player"))[:16],
                                        "x": float(msg.get("x", 0.0)),
                                        "y": float(msg.get("y", 0.0)),
                                        "z": float(msg.get("z", 0.0)),
                                        "yaw": float(msg.get("yaw", 0.0)),
                                        "color": tuple(msg.get("color", (0, 235, 255))),
                                        "t": time.time(),
                                    }
                    except socket.timeout:
                        continue
            except Exception:
                self.sock = None
                if self.running:
                    self.status = "Переподключение..."
                    time.sleep(1.0)

    def send_state(self, player, yaw):
        if not self.running or not self.sock:
            return
        now = time.time()
        with self.lock:
            stale = [k for k, v in self.peers.items() if now - v["t"] > 4.5]
            for k in stale:
                del self.peers[k]
            cnt = len(self.peers) + 1

        self.status = f"Онлайн | Игроков: {cnt}/8"
        try:
            self._pub(self.sock, f"{TOPIC_PREFIX}/play/{self.room_id}/{self.player_id}", {
                "id": self.player_id,
                "nick": self.nickname,
                "x": round(player.x, 3),
                "y": round(player.y, 3),
                "z": round(player.z, 3),
                "yaw": round(yaw, 3),
                "color": list(self.color),
            })
        except Exception:
            pass

    def get_peers_snapshot(self):
        with self.lock:
            return list(self.peers.values())
