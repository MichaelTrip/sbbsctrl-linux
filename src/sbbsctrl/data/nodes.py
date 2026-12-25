"""Reading and changing ctrl/node.dab, following nodedefs.h and userdat.c (3.21e).

Writing uses the same locking as Synchronet: an OFD lock on exactly the 15
bytes of that one node, with read-modify-write while holding the lock.
"""
import dataclasses
import fcntl
import os
import struct
import time

from .ini import Ini

F_OFD_SETLK = getattr(fcntl, "F_OFD_SETLK", 37)     # missing from some Python builds
RECORD = struct.Struct("<BBBHHHHI")
assert RECORD.size == 15

(WFC, LOGON, NEWUSER, INUSE, QUIET, OFFLINE, NETTING,
 EVENT_WAITING, EVENT_RUNNING, EVENT_LIMBO, LOGOUT) = range(11)

ANON, LOCK, INTR, MSGW, POFF, AOFF, UDAT, RRUN = (1 << i for i in range(8))
EVENT, DOWN, RPCHT, NMSG, EXT, LCHAT, FCHAT = (1 << i for i in range(8, 15))

ACTION_XTRN, ACTION_PCHT, ACTION_CUSTOM = 8, 22, 25
ACTION_MAIN = 0

STATUS_TEXT = {
    WFC: "Waiting for connection", LOGON: "At login prompt", NEWUSER: "New user",
    INUSE: "In use", QUIET: "In use (quiet)", OFFLINE: "Offline", NETTING: "Networking",
    EVENT_WAITING: "Waiting for all nodes to be free", EVENT_RUNNING: "Running an event",
    EVENT_LIMBO: "Waiting for event on node {aux}", LOGOUT: "Logging out",
}
ACTION_TEXT = [
    "main menu", "reading messages", "reading mail", "sending mail", "reading text files",
    "reading sent mail", "posting a message", "auto-message", "external programs menu",
    "changing settings", "file menu", "downloading", "uploading", "bidirectional transfer",
    "listing files", "logging on", "chat with sysop", "multinode chat", "chat with the guru",
    "chat menu", "sysop activities", "QWK packet", "private chat", "paging node {aux}",
    "retrieving a file", "custom action",
]
CONNECTION_TEXT = {0: "local", 0xFFFF: "telnet", 0xFFFE: "rlogin", 0xFFFD: "ssh",
                   0xFFFC: "raw", 0xFFFB: "sftp"}
FLAG_TEXT = [(LOCK, "locked"), (INTR, "interrupt"), (DOWN, "going down"),
             (RRUN, "rerun after logoff"), (EVENT, "event after logoff"),
             (LCHAT, "sysop calling"), (POFF, "page off"), (AOFF, "alerts off"),
             (ANON, "anonymous"), (MSGW | NMSG, "message waiting")]


class NodeError(Exception):
    pass


@dataclasses.dataclass
class Node:
    number: int
    status: int = WFC
    errors: int = 0
    action: int = 0
    useron: int = 0
    connection: int = 0
    misc: int = 0
    aux: int = 0
    extaux: int = 0

    @classmethod
    def unpack(cls, number, data):
        return cls(number, *RECORD.unpack(data))

    def pack(self):
        return RECORD.pack(self.status, self.errors, self.action, self.useron,
                           self.connection, self.misc, self.aux, self.extaux)

    @property
    def online(self):
        return LOGON <= self.status <= QUIET

    @property
    def has_user(self):
        return self.status in (INUSE, QUIET) and self.useron > 0

    @property
    def status_text(self):
        text = STATUS_TEXT.get(self.status, f"Unknown status {self.status}")
        return text.format(aux=self.aux)

    @property
    def connection_text(self):
        return CONNECTION_TEXT.get(self.connection, f"{self.connection} bps")

    @property
    def flags_text(self):
        return ", ".join(text for bits, text in FLAG_TEXT if self.misc & bits)


def read_nodes(cfg):
    """All nodes; a missing or short file yields fewer nodes."""
    try:
        data = (cfg.ctrl / "node.dab").read_bytes()
    except OSError:
        return []
    count = min(len(cfg.node_dirs), len(data) // RECORD.size)
    return [Node.unpack(i + 1, data[i * RECORD.size:(i + 1) * RECORD.size]) for i in range(count)]


def _flock(kind, start):
    # struct flock on 64-bit Linux: type, whence, start, len, pid (0 for OFD)
    return struct.pack("hhqqi4x", kind, os.SEEK_SET, start, RECORD.size, 0)


def modify(cfg, number, change, attempts=50, delay=0.1):
    """Changes node `number` with change(node) while the record is locked."""
    offset = (number - 1) * RECORD.size
    try:
        fd = os.open(cfg.ctrl / "node.dab", os.O_RDWR)
    except OSError as e:
        raise NodeError(f"cannot open node.dab: {e.strerror}") from e
    try:
        for attempt in range(attempts):
            try:
                fcntl.fcntl(fd, F_OFD_SETLK, _flock(fcntl.F_WRLCK, offset))
                break
            except OSError:
                if attempt == attempts - 1:
                    raise NodeError(f"node {number} is locked by another program") from None
                time.sleep(delay)
        data = os.pread(fd, RECORD.size, offset)
        if len(data) != RECORD.size:
            raise NodeError(f"node {number} is not in node.dab")
        node = Node.unpack(number, data)
        change(node)
        os.pwrite(fd, node.pack(), offset)
        return node
    finally:
        os.close(fd)         # releases the OFD lock


def toggle(cfg, number, bit):
    def change(node):
        node.misc ^= bit
    return modify(cfg, number, change)


def toggle_down(cfg, number):
    """Like umonitor: an idle node goes offline, or back online, right away."""
    def change(node):
        if node.status == OFFLINE:
            node.status = WFC
            node.misc &= ~DOWN
        elif node.status == WFC:
            node.status = OFFLINE
        else:
            node.misc ^= DOWN
    return modify(cfg, number, change)


def clear_errors(cfg, number):
    def change(node):
        node.errors = 0
    return modify(cfg, number, change)


def username(cfg, number):
    """Alias from data/user/name.dat: 25 characters, padded with ETX, plus CRLF."""
    if number < 1:
        return ""
    try:
        with open(cfg.data / "user" / "name.dat", "rb") as f:
            f.seek((number - 1) * 27)
            raw = f.read(25)
    except OSError:
        return f"#{number}"
    name = raw.split(b"\x03")[0].decode("cp437").strip()
    return name or f"#{number}"


def activity(cfg, node):
    if node.misc & EXT:
        try:
            with open(cfg.ctrl / "node.exb", "rb") as f:
                f.seek((node.number - 1) * 128)
                text = f.read(128).split(b"\0")[0].decode("cp437").strip()
            if text:
                return text
        except OSError:
            pass
    if node.action == ACTION_XTRN and node.aux:
        code = Ini.load(cfg.node_dir(node.number) / "status.ini").get("", "xtrn")
        return f"running {code or 'program #' + str(node.aux)}"
    if node.action == ACTION_PCHT and not node.aux:
        return "chat with sysop"
    if node.action < len(ACTION_TEXT):
        return ACTION_TEXT[node.action].format(aux=node.aux)
    return f"action {node.action}"


def client_info(cfg, node):
    """Address, host and start time of the caller on this node."""
    ini = Ini.load(cfg.node_dir(node.number) / "client.ini")
    return {"addr": ini.get("", "addr"), "host": ini.get("", "host"),
            "prot": ini.get("", "prot"), "time": ini.getint("", "time")}


def describe(cfg, node):
    """One line, as on the node screen of sbbsctrl."""
    if node.has_user:
        text = f"{username(cfg, node.useron)}: {activity(cfg, node)}"
    else:
        text = node.status_text
    return text
