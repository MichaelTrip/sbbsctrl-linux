"""Log lines of the BBS from the systemd journal."""
import dataclasses
import datetime
import json
import os
import shlex
import subprocess
import threading
from collections import deque

from .config import decode

# Must match deploy/sudoers-sbbsctrl literally.
COMMAND = ["sudo", "-n", "/usr/bin/journalctl", "-u", "sbbs", "-o", "json", "-n", "1000", "-f", "--no-pager"]
SOURCES = ("term", "evnt", "mail", "ftp", "web", "srvc")
LEVELS = ["emerg", "alert", "crit", "error", "warning", "notice", "info", "debug"]


@dataclasses.dataclass
class LogLine:
    when: datetime.datetime
    level: int
    source: str       # one of SOURCES, or "" for systemd and general lines
    text: str


def parse(raw):
    """One JSON line from journalctl to a LogLine; None if it is unusable."""
    try:
        record = json.loads(raw)
        when = datetime.datetime.fromtimestamp(int(record["__REALTIME_TIMESTAMP"]) / 1e6)
        message = record.get("MESSAGE") or ""
        if isinstance(message, list):      # not valid UTF-8: journalctl gives separate bytes
            message = decode(bytes(message))
        level = int(record.get("PRIORITY", 6))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    source, _, rest = message.partition(" ")
    if record.get("SYSLOG_IDENTIFIER") == "synchronet" and source in SOURCES:
        return LogLine(when, level, source, rest.strip())
    return LogLine(when, level, "", message.strip())


class Journal:
    """Reads `journalctl -f` in a separate thread and remembers the last lines."""

    def __init__(self, size=5000, command=None):
        override = os.environ.get("SBBSCTRL_JOURNAL")
        self.command = command or (shlex.split(override) if override else COMMAND)
        self.lines = deque(maxlen=size)
        self.count = 0         # total received; tells the screen whether anything is new
        self.error = ""
        self.lock = threading.Lock()
        self._stop = threading.Event()
        self._process = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def add(self, line):
        with self.lock:
            self.lines.append(line)
            self.count += 1

    def snapshot(self):
        with self.lock:
            return list(self.lines)

    def _run(self):
        while not self._stop.is_set():
            try:
                self._process = subprocess.Popen(
                    self.command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, start_new_session=True)
            except OSError as e:
                self.error = f"cannot start journalctl: {e.strerror}"
            else:
                with self.lock:            # after a restart the same lines come back
                    self.lines.clear()
                for raw in self._process.stdout:
                    line = parse(raw)
                    if line:
                        self.error = ""
                        self.add(line)
                problem = self._process.stderr.read().decode("utf-8", "replace").strip()
                self._process.wait()
                self.error = problem.splitlines()[-1] if problem else "journalctl has stopped"
            self._stop.wait(5)

    def close(self):
        """Closes the reading end; journalctl runs as root and stops by itself because of that."""
        self._stop.set()
        if self._process and self._process.poll() is None:
            try:
                self._process.terminate()
            except PermissionError:
                pass
