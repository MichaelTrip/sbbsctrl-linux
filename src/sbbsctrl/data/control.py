"""Control: semaphore files, the systemd service and messages."""
import dataclasses
import datetime
import os
import shlex
import subprocess
import threading
from pathlib import Path

# Services is called "srvc" in MQTT, but "services" in semaphore file names.
SEMAPHORE_NAME = {"srvc": "services"}
SERVICE_ACTIONS = ("start", "stop", "restart")


def touch(path):
    with open(path, "a"):
        pass
    os.utime(path)


def _semaphore(cfg, action, server):
    return cfg.ctrl / (f"{action}.{SEMAPHORE_NAME.get(server, server)}" if server else action)


def pause(cfg, server):
    touch(_semaphore(cfg, "pause", server))


def resume(cfg, server):
    _semaphore(cfg, "pause", server).unlink(missing_ok=True)


def is_paused(cfg, server):
    return _semaphore(cfg, "pause", server).exists() or _semaphore(cfg, "pause", None).exists()


def recycle(cfg, server=None):
    touch(_semaphore(cfg, "recycle", server))


def clear_failed_logins(cfg):
    """Handled by the terminal server; the list is shared by all servers."""
    touch(_semaphore(cfg, "clear", None))


def sysop_available(cfg):
    return (cfg.ctrl / "sysavail.chat").exists()


def set_sysop_available(cfg, available):
    path = cfg.ctrl / "sysavail.chat"
    if available:
        touch(path)
    else:
        path.unlink(missing_ok=True)


def _systemctl():
    return shlex.split(os.environ.get("SBBSCTRL_SYSTEMCTL", "/usr/bin/systemctl"))


def service_action(action):
    """start/stop/restart of the entire BBS; returns an error message or ""."""
    if action not in SERVICE_ACTIONS:
        raise ValueError(action)
    prefix = [] if "SBBSCTRL_SYSTEMCTL" in os.environ else ["sudo", "-n"]
    try:
        r = subprocess.run(prefix + _systemctl() + [action, "sbbs"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=240)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return "" if r.returncode == 0 else (r.stderr.strip() or f"systemctl returned code {r.returncode}")


@dataclasses.dataclass
class ServiceStatus:
    state: str = "?"            # active, inactive, failed, activating, ...
    since: object = None        # datetime at which the service became active

    @property
    def active(self):
        return self.state in ("active", "reloading")


def read_service():
    try:
        r = subprocess.run(_systemctl() + ["show", "sbbs", "--timestamp=unix",
                                           "-p", "ActiveState,ActiveEnterTimestamp"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ServiceStatus()
    values = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    stamp = values.get("ActiveEnterTimestamp", "").lstrip("@")
    since = datetime.datetime.fromtimestamp(int(stamp)) if stamp.isdigit() and int(stamp) else None
    return ServiceStatus(values.get("ActiveState", "?"), since)


class ServiceWatcher:
    """Queries the service status every few seconds, outside the screen thread."""

    def __init__(self, interval=3):
        self.status = read_service()
        self._interval = interval
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self._stop.wait(self._interval):
            self.status = read_service()

    def refresh(self):
        self.status = read_service()

    def close(self):
        self._stop.set()


def send_telegram(cfg, usernum, text, sender):
    """Message to a user; returns an error message or ""."""
    script = Path(os.environ.get("SBBSCTRL_JS", Path(__file__).resolve().parents[3] / "js")) / "telegram.js"
    try:
        r = subprocess.run([str(cfg.exec / "jsexec"), f"-c{cfg.ctrl}", "-n", str(script),
                            str(usernum), sender, text],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                           timeout=30, env={**os.environ, "SBBSCTRL": str(cfg.ctrl)})
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    if r.returncode == 0:
        return ""
    return (r.stderr.strip() or r.stdout.strip() or f"jsexec returned code {r.returncode}").splitlines()[-1]
