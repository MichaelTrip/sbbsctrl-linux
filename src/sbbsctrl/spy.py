"""Spying on a node through ctrl/localspyN.sock."""
import codecs
import curses
import socket

from .data import nodes
from .data.ini import Ini
from .terminal import Terminal
from .ui import Canvas

_COLORS = {"black": 0, "red": 1, "green": 2, "brown": 3, "yellow": 3, "blue": 4,
           "magenta": 5, "cyan": 6, "white": 7}
# Special keys as an ANSI terminal sends them to the BBS
_KEYS = {curses.KEY_UP: b"\x1b[A", curses.KEY_DOWN: b"\x1b[B", curses.KEY_RIGHT: b"\x1b[C",
         curses.KEY_LEFT: b"\x1b[D", curses.KEY_HOME: b"\x1b[H", curses.KEY_END: b"\x1b[K",
         curses.KEY_PPAGE: b"\x1b[V", curses.KEY_NPAGE: b"\x1b[U", curses.KEY_IC: b"\x1b[@",
         curses.KEY_BACKSPACE: b"\b", curses.KEY_DC: b"\x7f", curses.KEY_ENTER: b"\r"}


def encode_key(key, encoding):
    if isinstance(key, int):
        return _KEYS.get(key, b"")
    return b"\r" if key == "\n" else key.encode(encoding, "ignore")


def _color(name, bold, default):
    if name.startswith("bright"):
        name, bold = name[6:], True
    return _COLORS.get(name, default), bold


class SpySession:
    """The connection and the emulated screen; can be tested without curses."""

    def __init__(self, cfg, number):
        self.cfg, self.number = cfg, number
        self.closed = ""
        self.encoding, self.petscii, self._mtime = "cp437", False, None
        self.terminal = Terminal()
        self._read_settings()
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(3)
        try:
            self.sock.connect(str(cfg.ctrl / f"localspy{number}.sock"))
        except OSError:
            self.sock.close()
            raise
        self.sock.setblocking(False)

    def _read_settings(self):
        """Terminal size and character set; these change with every new caller."""
        path = self.cfg.node_dir(self.number) / "terminal.ini"
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            mtime = 0
        if mtime == self._mtime:
            return
        self._mtime = mtime
        ini = Ini.load(path)
        encoding = "utf-8" if ini.get("", "chars").upper() == "UTF-8" else "cp437"
        self.petscii = ini.get("", "type").upper() == "PETSCII"
        if mtime == 0 or encoding != self.encoding or not hasattr(self, "_decoder"):
            self.encoding = encoding
            self._decoder = codecs.getincrementaldecoder(encoding)("replace")
        self.terminal.resize(max(20, min(ini.getint("", "cols", 80), 255)),
                             max(10, min(ini.getint("", "rows", 24), 100)))

    def poll(self):
        """Processes whatever is ready; True if the screen has changed."""
        self._read_settings()
        changed = False
        for _ in range(16):             # do not get stuck in a flood of output
            try:
                data = self.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError as e:
                self.closed = e.strerror or "connection lost"
                break
            if not data:
                self.closed = "the BBS closed the connection"
                break
            self.terminal.feed(self._decoder.decode(data))
            changed = True
        return changed

    def send(self, data):
        if data:
            try:
                self.sock.send(data)
            except OSError as e:
                self.closed = e.strerror or "connection lost"

    def close(self):
        self.sock.close()


def draw_screen(canvas, terminal):
    """Draws the BBS screen; if it does not fit, the view follows the cursor."""
    screen, t = terminal.screen, canvas.theme
    top = max(0, min(screen.cursor.y - canvas.h + 1, screen.lines - canvas.h))
    left = 0 if screen.cursor.x < canvas.w else screen.cursor.x - canvas.w + 1
    canvas.fill(t.pair(7, 0))
    for y in range(min(canvas.h, screen.lines)):
        row, run, run_attr, start = screen.buffer[top + y], "", None, 0
        for x in range(min(canvas.w, screen.columns - left)):
            ch = row[left + x]
            fg, bold = _color(ch.fg, ch.bold, 7)
            bg, _ = _color(ch.bg, False, 0)
            if ch.reverse:
                fg, bg = bg, fg
            attr = t.pair(fg, bg) | (curses.A_BOLD if bold else 0)
            if (top + y, left + x) == (screen.cursor.y, screen.cursor.x):
                attr |= curses.A_REVERSE
            if attr != run_attr:
                if run:
                    canvas.put(y, start, run, run_attr)
                run, run_attr, start = "", attr, x
            run += ch.data[:1] or " "
        if run:
            canvas.put(y, start, run, run_attr)


def run(app, number):
    """Full-screen spying until Ctrl-C or Esc; F2 toggles the keyboard."""
    try:
        session = SpySession(app.cfg, number)
    except OSError as e:
        app.message("Spy", f"Node {number}: cannot connect to the spy socket ({e.strerror}).", True)
        return
    typing = False
    try:
        while not session.closed:
            session.poll()
            app.tick()
            rows, cols = app.stdscr.getmaxyx()
            draw_screen(Canvas(app.stdscr, app.theme, 0, 0, rows - 1, cols), session.terminal)
            node = app.node(number)
            who = nodes.username(app.cfg, node.useron) if node and node.has_user else "no user"
            mode = "KEYBOARD TAKEN OVER  F2 release  Ctrl-C back" if typing else \
                "view only  F2 keyboard  Esc back"
            note = "  (PETSCII: not displayed correctly)" if session.petscii else ""
            Canvas(app.stdscr, app.theme).put(
                rows - 1, 0, f" Node {number}: {who}  {mode}{note}",
                app.theme.alert if typing else app.theme.bar, cols)
            app.stdscr.refresh()
            key = app.getkey(50)
            if key is None:
                continue
            if key == "\x03" or (key == "\x1b" and not typing):
                return
            if key == curses.KEY_F2:
                typing = not typing
            elif typing:
                session.send(encode_key(key, session.encoding))
    finally:
        session.close()
    app.message("Spy", f"Spying on node {number} has stopped: {session.closed}.")
