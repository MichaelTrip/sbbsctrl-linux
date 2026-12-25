"""Reading (and writing one section of) Synchronet's .ini files.

The standard configparser trips over duplicate sections, keys without a
section and text after a section heading; Synchronet allows all of those.
"""
import datetime
import re

_SECTION = re.compile(r"^\s*\[([^\]]*)\]")


class Ini:
    """Sections and keys are case-insensitive; the first value counts."""

    def __init__(self, text=""):
        self.names = []       # section names as they appear in the file
        self._data = {"": {}}
        current = self._data[""]
        for line in text.splitlines():
            m = _SECTION.match(line)
            if m:
                name = m.group(1).strip()
                if name.lower() in self._data:
                    current = {}      # duplicate section: Synchronet reads the first
                else:
                    current = self._data[name.lower()] = {}
                    self.names.append(name)
                continue
            s = line.strip()
            if not s or s[0] == ";" or "=" not in s:
                continue
            key, value = s.split("=", 1)
            current.setdefault(key.strip().lower(), value.strip())

    @classmethod
    def load(cls, path):
        """Reads a file; if it is missing or unreadable, the result is empty."""
        try:
            with open(path, "rb") as f:
                return cls(f.read().decode("utf-8", "replace"))
        except OSError:
            return cls()

    def has(self, section):
        return section.lower() in self._data

    def section(self, name=""):
        return self._data.get(name.lower(), {})

    def get(self, section, key, default=""):
        value = self.section(section).get(key.lower(), "")
        return value if value != "" else default

    def getint(self, section, key, default=0):
        return parse_int(self.get(section, key), default)

    def getbool(self, section, key, default=False):
        value = self.get(section, key).lower()
        if not value:
            return default
        return value in ("true", "yes", "on") or parse_int(value, 0) != 0


def parse_int(value, default=0):
    try:
        return int(value, 0)
    except ValueError:
        try:
            return int(value)      # for example "007"
        except ValueError:
            return default


def parse_bytes(value, default=0):
    """Number optionally followed by K/M/G/T, like iniGetBytes()."""
    m = re.match(r"\s*([\d.]+)\s*([KMGTP]?)", value or "", re.I)
    if not m:
        return default
    try:
        number = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
    except ValueError:
        return default
    return int(number * 1024 ** " KMGTP".index(m.group(2).upper() or " "))


_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def parse_datetime(value):
    """'Dec 25 2026 15:13:09', 'Dec 25 2026' or ISO-like; otherwise None."""
    value = (value or "").strip()
    m = re.match(r"([A-Za-z]{3})[a-z]*\s+(\d+),?\s+(\d{4})(?:\s+(\d+):(\d+)(?::(\d+))?)?", value)
    try:
        if m and m.group(1).lower() in _MONTHS:
            return datetime.datetime(
                int(m.group(3)), _MONTHS.index(m.group(1).lower()) + 1, int(m.group(2)),
                int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0))
        m = re.match(r"(\d{4})-?(\d\d)-?(\d\d)(?:T?(\d\d):?(\d\d):?(\d\d))?", value)
        if m:
            return datetime.datetime(*(int(g or 0) for g in m.groups()))
    except ValueError:
        pass
    return None


def replace_section(text, name, values):
    """Returns the text with section `name` replaced (or appended at the end)."""
    kept, skipping = [], False
    for line in text.splitlines(keepends=True):
        m = _SECTION.match(line)
        if m:
            skipping = m.group(1).strip().lower() == name.lower()
        if not skipping:
            kept.append(line)
    body = "".join(kept).rstrip("\r\n")
    block = "".join(f"{k}={v}\n" for k, v in values.items())
    return f"{body}\n\n[{name}]\n{block}" if body else f"[{name}]\n{block}"
