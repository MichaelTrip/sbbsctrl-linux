"""data/hack.log: suspicious attempts, two lines per entry."""
import dataclasses
import re

from .config import tail

_HEAD = re.compile(r"^SUSPECTED (.+?) (?:HACK )?ATTEMPT(?: for user '(.*)')? on (\w{3} \w{3} +\d+ \d{4} [\d:]+)")
_HEAD2 = re.compile(r"^Using port (\d+) at (.*?) \[(.*?)\]")


@dataclasses.dataclass
class HackEntry:
    when: str
    kind: str
    user: str
    host: str = ""
    addr: str = ""
    details: str = ""


def read_hacklog(cfg, size=65536):
    """Newest entry first."""
    result = []
    for line in tail(cfg.logs / "hack.log", size):
        m = _HEAD.match(line)
        if m:
            result.append(HackEntry(m.group(3), m.group(1), m.group(2) or ""))
            continue
        if not result or not line.strip():
            continue
        m = _HEAD2.match(line)
        if m:
            result[-1].host, result[-1].addr = m.group(2), m.group(3)
        else:
            result[-1].details = (result[-1].details + " " + line.strip()).strip()
    return result[::-1]
