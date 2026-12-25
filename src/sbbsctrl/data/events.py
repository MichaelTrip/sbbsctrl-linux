"""Timed events and QWK hubs: settings, last run and run now.

Synchronet 3.21 keeps the times in ctrl/time.ini. The old time.dab and
qnet.dab (one dword per event, in configuration order) only serve as a
fallback when there is no time.ini.
"""
import dataclasses
import datetime
import struct

from .control import touch
from .ini import Ini, parse_datetime

DISABLED = 1 << 3
DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


@dataclasses.dataclass
class Event:
    kind: str          # "event" or "hub"
    code: str
    schedule: str
    node: int
    enabled: bool
    last: object       # datetime or None (never)
    pending: bool      # .now file is waiting


def schedule_text(days, minutes, freq, mdays=0, months=0):
    if not days & 0x7F and mdays <= 1:
        return "on demand only"
    if freq:
        when = f"every {freq} min"
    else:
        when = f"at {minutes // 60:02d}:{minutes % 60:02d}"
    if mdays > 1:
        when += ", day " + ",".join(str(d) for d in range(1, 32) if mdays & (1 << d))
    elif days & 0x7F != 0x7F:
        names = [DAYS[i] for i in range(7) if days & (1 << i)]
        when += ", " + " ".join(names)
    if months and months & 0xFFF != 0xFFF:
        when += ", month " + ",".join(str(m + 1) for m in range(12) if months & (1 << m))
    return when


def _legacy_times(path):
    try:
        data = path.read_bytes()
    except OSError:
        return []
    return [datetime.datetime.fromtimestamp(t) if 0 < t < 0xFFFFFFFF else None
            for (t,) in struct.iter_unpack("<I", data[:len(data) // 4 * 4])]


def semaphore(cfg, kind, code):
    return cfg.data / "qnet" / f"{code}.now" if kind == "hub" else cfg.data / f"{code}.now"


def read_events(cfg):
    has_times = (cfg.ctrl / "time.ini").exists()
    times = Ini.load(cfg.ctrl / "time.ini")
    result = []
    for kind, filename, prefix, section, legacy in (
            ("event", "xtrn.ini", "event:", "Events", "time.dab"),
            ("hub", "msgs.ini", "qhub:", "QWK_NetworkHubs", "qnet.dab")):
        ini = Ini.load(cfg.ctrl / filename)
        old = [] if has_times else _legacy_times(cfg.ctrl / legacy)
        names = [n for n in ini.names if n.lower().startswith(prefix)]
        for i, name in enumerate(names):
            code = name[len(prefix):]
            if has_times:
                last = parse_datetime(times.get(section, code))
            else:
                last = old[i] if i < len(old) else None
            if kind == "hub":
                enabled = ini.getbool(name, "enabled", True)
            else:
                enabled = not ini.getint(name, "settings") & DISABLED
            result.append(Event(
                kind, code,
                schedule_text(ini.getint(name, "days"), ini.getint(name, "time"), ini.getint(name, "freq"),
                              ini.getint(name, "mdays"), ini.getint(name, "months")),
                ini.getint(name, "node_num"), enabled, last, semaphore(cfg, kind, code).exists()))
    return result


def run_now(cfg, event):
    touch(semaphore(cfg, event.kind, event.code))
