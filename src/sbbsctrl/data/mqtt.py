"""Live server status through MQTT (see mqtt.c in Synchronet 3.21e)."""
import dataclasses
import os
import re
import threading
from collections import deque

from .ini import parse_datetime, parse_int

SERVERS = [("term", "Terminal"), ("mail", "Mail"), ("ftp", "FTP"), ("web", "Web"), ("srvc", "Services")]
_SERVER = "sbbs/+/host/+/server/+"
TOPICS = [_SERVER] + [f"{_SERVER}/{t}" for t in
                      ("client", "client/list", "served", "error_count", "highwater", "version")]
TOPICS += ["sbbs/+/action/login_fail/+", "sbbs/+/action/error/+"]


@dataclasses.dataclass
class Client:
    since: object
    protocol: str
    usernum: int
    user: str
    addr: str
    host: str
    port: int
    server: str = ""


@dataclasses.dataclass
class Server:
    state: str = ""
    clients: int = 0
    max_clients: int = 0
    served: int = 0
    errors: int = 0
    highwater: int = 0
    version: str = ""
    client_list: list = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True)
class LoginFail:
    when: object
    protocol: str
    user: str
    addr: str
    host: str


def parse_client(line, server=""):
    f = line.split("\t")
    if len(f) < 7:
        return None
    return Client(parse_datetime(f[0]), f[1], parse_int(f[2]), f[3], f[4], f[5], parse_int(f[6]), server)


class MqttState:
    """Turns messages into state; contains no network code itself."""

    def __init__(self):
        self.lock = threading.Lock()
        self.connected = False
        self.error = ""
        self.servers = {key: Server() for key, _ in SERVERS}
        self.login_fails = deque(maxlen=500)
        self.last_error = ""

    def handle(self, topic, payload):
        text = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload
        parts = topic.split("/")
        with self.lock:
            if len(parts) >= 6 and parts[2] == "host" and parts[4] == "server":
                server = self.servers.get(parts[5])
                if server is not None:
                    self._server(server, parts[5], "/".join(parts[6:]), text)
            elif len(parts) == 5 and parts[2:4] == ["action", "login_fail"]:
                f = text.split("\t")
                if len(f) >= 3:
                    fail = LoginFail(parse_datetime(f[0]), parts[4], f[1], f[2], f[3] if len(f) > 3 else "")
                    if fail not in self.login_fails:   # retained messages arrive again
                        self.login_fails.append(fail)
            elif len(parts) == 5 and parts[2:4] == ["action", "error"]:
                self.last_error = text.replace("\t", " ")

    @staticmethod
    def _server(server, key, item, text):
        if item == "":
            server.state = text.split("\t")[0]
            if server.state in ("stopped", "DISCONNECTED"):
                server.clients, server.client_list = 0, []
        elif item == "client":
            for part in text.split("\t"):
                number, _, kind = part.partition(" ")
                if kind == "total":
                    server.clients = parse_int(number)
                elif kind == "max":
                    server.max_clients = parse_int(number)
        elif item == "client/list":
            clients = (parse_client(line, key) for line in text.split("\n"))
            server.client_list = [c for c in clients if c]
        elif item == "served":
            server.served = parse_int(text)
        elif item == "error_count":
            server.errors = parse_int(text)
        elif item == "highwater":
            server.highwater = parse_int(text)
        elif item == "version":
            m = re.search(r"\d+\.\d+[a-z]?", text)      # "Synchronet Mail Server 3.21e  Compiled ..."
            server.version = m.group() if m else text


class MqttClient(MqttState):
    """Connection to the broker; keeps retrying in the background."""

    def __init__(self, cfg):
        super().__init__()
        self._client = None
        if not cfg.mqtt_enabled:
            self.error = "MQTT is disabled in main.ini"
            return
        try:
            import paho.mqtt.client as paho
        except ImportError:
            self.error = "python3-paho-mqtt is missing"
            return
        self.error = "connecting..."
        c = self._client = paho.Client(paho.CallbackAPIVersion.VERSION2,
                                       client_id=f"sbbsctrl-{os.getpid()}")
        if cfg.mqtt_user:
            c.username_pw_set(cfg.mqtt_user, cfg.mqtt_password)
        c.on_connect = self._on_connect
        c.on_connect_fail = self._on_connect_fail
        c.on_disconnect = self._on_disconnect
        c.on_message = lambda _c, _u, msg: self.handle(msg.topic, msg.payload)
        c.reconnect_delay_set(1, 15)
        c.connect_async(cfg.mqtt_host, cfg.mqtt_port, keepalive=30)
        c.loop_start()

    def _on_connect(self, client, _userdata, _flags, reason, _properties):
        self.connected = not reason.is_failure
        self.error = str(reason) if reason.is_failure else ""
        if self.connected:
            client.subscribe([(t, 1) for t in TOPICS])

    def _on_connect_fail(self, _client, _userdata):
        self.connected, self.error = False, "broker unreachable"

    def _on_disconnect(self, _client, _userdata, _flags, reason, _properties):
        self.connected = False
        if not self.error:
            self.error = f"lost connection to broker ({reason})"

    def close(self):
        if self._client:
            self._client.disconnect()
            self._client.loop_stop()
