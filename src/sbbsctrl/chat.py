"""Chat between the sysop and a user, following umonitor/chat.c.

Both sides write to a 1000-byte ring file: the BBS to chat.dab, we to
lchat.dab. The reader replaces every character it has read with a zero.
"""
import curses
import os

from .data import nodes
from .ui import Canvas, KEY_BACK, KEY_ENTER, ESC, wrap

SIZE = 1000
WAITING, ACTIVE, ENDED = "waiting", "active", "ended"


class ChatSession:
    def __init__(self, cfg, number):
        self.cfg, self.number = cfg, number
        self.state = WAITING
        self.received = ""
        self.sent = ""
        directory = cfg.node_dir(number)
        flags = os.O_RDWR | os.O_CREAT
        self._in = os.open(directory / "chat.dab", flags, 0o600)
        self._out = os.open(directory / "lchat.dab", flags, 0o600)
        os.pwrite(self._in, bytes(SIZE), 0)
        os.pwrite(self._out, bytes(SIZE), 0)
        self._in_pos = self._out_pos = 0
        self._old_action = nodes.ACTION_MAIN

        def call(node):
            if not node.has_user:
                raise nodes.NodeError(f"there is no user on node {number}")
            if node.action != nodes.ACTION_PCHT:
                self._old_action = node.action
            node.misc |= nodes.LCHAT
        try:
            nodes.modify(cfg, number, call)
        except nodes.NodeError:
            self._close_files()
            raise

    def poll(self, node):
        """`node` is the most recently read state; reads new characters from the user."""
        if self.state == ENDED:
            return
        if node is None or not node.has_user:
            self.state = ENDED
            return
        if self.state == WAITING:
            if node.misc & nodes.LCHAT:
                return
            self.state = ACTIVE
        if node.action != nodes.ACTION_PCHT:
            self.state = ENDED
            return
        for _ in range(SIZE):
            if self._in_pos >= SIZE:
                self._in_pos = 0
            ch = os.pread(self._in, 1, self._in_pos)
            if ch in (b"", b"\0"):
                break
            os.pwrite(self._in, b"\0", self._in_pos)
            self._in_pos += 1
            self.received = _append(self.received, ch.decode("cp437"))
        os.utime(self._in)

    def send(self, char):
        if self.state != ACTIVE:
            return
        for byte in char.encode("cp437", "replace"):
            if self._out_pos >= SIZE:
                self._out_pos = 0
            os.pwrite(self._out, bytes([byte]), self._out_pos)
            self._out_pos += 1
        os.utime(self._out)
        self.sent = _append(self.sent, char)

    def _close_files(self):
        os.close(self._in)
        os.close(self._out)

    def close(self):
        """Ends the chat: the BBS stops once the action is no longer private chat."""
        self._close_files()

        def hang_up(node):
            node.misc &= ~nodes.LCHAT
            if node.action == nodes.ACTION_PCHT:
                node.action = self._old_action
        nodes.modify(self.cfg, self.number, hang_up)


def _append(text, char):
    if char in "\b\x7f":
        return text[:-1]
    if char == "\r":
        return text + "\n"
    return (text + char)[-8000:] if char.isprintable() else text


def _draw_text(canvas, text, attr):
    for i, line in enumerate(wrap(text + "_", max(1, canvas.w - 2))[-canvas.h:]):
        canvas.put(i, 1, line, attr)


def run(app, number):
    try:
        session = ChatSession(app.cfg, number)
    except (OSError, nodes.NodeError) as e:
        app.message("Chat", f"Cannot chat with node {number}: {e}", True)
        return
    try:
        while True:
            app.tick()
            nodelist = nodes.read_nodes(app.cfg)
            node = nodelist[number - 1] if number <= len(nodelist) else None
            if nodelist:                    # empty = file momentarily unreadable
                session.poll(node)
            if session.state == ENDED:
                break
            name = nodes.username(app.cfg, node.useron) if node else "?"
            t = app.theme
            rows, cols = app.stdscr.getmaxyx()
            screen = Canvas(app.stdscr, t)
            half = (rows - 1) // 2
            _draw_text(screen.box(0, 0, half, cols, f"{name} (node {number})"), session.received, t.good)
            _draw_text(screen.box(half, 0, rows - 1 - half, cols, app.cfg.operator), session.sent, t.bright)
            status = "waiting for the user to enter the chat..." if session.state == WAITING else "connected"
            screen.put(rows - 1, 0, f" Chat: {status}   Esc: hang up", t.bar, cols)
            app.stdscr.refresh()
            key = app.getkey(50)
            if key in (ESC, "\x03"):
                return
            if key in KEY_ENTER:
                session.send("\r")
            elif key in KEY_BACK or key == curses.KEY_DC:
                session.send("\b")
            elif isinstance(key, str) and key.isprintable():
                session.send(key)
    finally:
        try:
            session.close()
        except (OSError, nodes.NodeError) as e:
            app.message("Chat", f"The chat was not closed cleanly: {e}", True)
    app.message("Chat", f"The chat with node {number} has ended.")
