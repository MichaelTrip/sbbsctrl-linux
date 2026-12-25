"""Statistics from dsts.ini (today/total) and csts.tab (history)."""
import dataclasses
import datetime
import struct

from .ini import Ini, parse_bytes, parse_datetime

KEYS = [("logons", "Logons"), ("timeon", "Timeon"), ("uls", "Uploads"), ("ulb", "UploadB"),
        ("dls", "Dnloads"), ("dlb", "DnloadB"), ("posts", "Posts"), ("email", "Email"),
        ("fbacks", "Feedback"), ("nusers", "NewUsers")]
LABELS = {"logons": "Logins", "timeon": "Minutes online", "uls": "Uploads", "ulb": "Upload bytes",
          "dls": "Downloads", "dlb": "Download bytes", "posts": "Messages", "email": "E-mail",
          "fbacks": "Feedback", "nusers": "New users"}


@dataclasses.dataclass
class Totals:
    logons: int = 0
    timeon: int = 0
    uls: int = 0
    ulb: int = 0
    dls: int = 0
    dlb: int = 0
    posts: int = 0
    email: int = 0
    fbacks: int = 0
    nusers: int = 0


@dataclasses.dataclass
class Stats:
    date: object = None
    today: Totals = dataclasses.field(default_factory=Totals)
    total: Totals = dataclasses.field(default_factory=Totals)


def _totals(ini, section):
    return Totals(**{field: parse_bytes(ini.get(section, key)) for field, key in KEYS})


def read_stats(cfg):
    path = cfg.ctrl / "dsts.ini"
    if path.exists():
        ini = Ini.load(path)
        return Stats(parse_datetime(ini.get("", "Date")), _totals(ini, "Today"), _totals(ini, "Total"))
    # Fallback for files from before 3.20: 12 dwords, 1 word, 2 bytes of padding
    try:
        v = struct.unpack_from("<12IH", (cfg.ctrl / "dsts.dab").read_bytes())
    except (OSError, struct.error):
        return Stats()
    return Stats(datetime.datetime.fromtimestamp(v[0]),
                 Totals(v[2], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12]),
                 Totals(logons=v[1], timeon=v[3]))


def read_history(cfg, days=None):
    """List of (date, Totals), newest day first."""
    try:
        with open(cfg.ctrl / "csts.tab", encoding="ascii", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    if not lines:
        return []
    column = {name.lower(): i for i, name in enumerate(lines[0].split("\t")) if name}
    result = []
    for line in reversed(lines[1:]):
        f = line.split("\t")
        try:
            date = datetime.datetime.strptime(f[column["date"]], "%Y%m%d").date()
            values = {field: int(f[column[key.lower()]] or 0) for field, key in KEYS if key.lower() in column}
        except (ValueError, IndexError, KeyError):
            continue
        result.append((date, Totals(**values)))
        if days and len(result) >= days:
            break
    return result


def human_bytes(n):
    for unit in ("B", "K", "M", "G"):
        if n < 1024 or unit == "G":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
