"""The few Synchronet settings the panel needs."""
import os
from pathlib import Path

from .ini import Ini


class Config:
    def __init__(self, ctrl):
        self.ctrl = Path(os.path.abspath(ctrl))
        ini = Ini.load(self.ctrl / "main.ini")
        self.loaded = bool(ini.names)
        self.name = ini.get("", "name", "Synchronet BBS")
        self.operator = ini.get("", "operator", "sysop")
        self.data = self._dir(ini.get("dir", "data", "../data/"))
        self.logs = self._dir(ini.get("dir", "logs", "../data/"))
        self.exec = self._dir(ini.get("dir", "exec", "../exec/"))
        node_dirs = sorted((int(k), v) for k, v in ini.section("node_dir").items() if k.isdigit())
        self.node_dirs = [self._dir(v) for _, v in node_dirs]
        self.text = self.ctrl.parent / "text"
        self.mqtt_enabled = ini.getbool("mqtt", "enabled")
        self.mqtt_host = ini.get("mqtt", "broker_addr", "127.0.0.1")
        self.mqtt_port = ini.getint("mqtt", "broker_port", 1883)
        self.mqtt_user = ini.get("mqtt", "username")
        self.mqtt_password = ini.get("mqtt", "password")

    def _dir(self, value):
        return Path(os.path.normpath(self.ctrl / value.replace("\\", "/")))

    def node_dir(self, number):
        return self.node_dirs[number - 1]


def find_file(path):
    """Finds a file regardless of upper or lower case (it may come from Windows)."""
    path = Path(path)
    if path.exists():
        return path
    try:
        for name in os.listdir(path.parent):
            if name.lower() == path.name.lower():
                return path.parent / name
    except OSError:
        pass
    return path


def tail(path, size=65536):
    """The last lines of a (possibly large) log file."""
    try:
        with open(path, "rb") as f:
            end = f.seek(0, os.SEEK_END)
            f.seek(max(0, end - size))
            data = f.read()
    except OSError:
        return []
    lines = decode(data).splitlines()
    return lines[1:] if end > size else lines


def decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp437")
