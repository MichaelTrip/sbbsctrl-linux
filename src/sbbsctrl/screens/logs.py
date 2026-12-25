"""F4: live log with filters."""
from ..data.journal import LEVELS, SOURCES
from ..ui import ESC
from .base import Screen

NAMES = {"term": "Terminal", "evnt": "Events", "mail": "Mail", "ftp": "FTP", "web": "Web", "srvc": "Services"}


def level_attr(t, level):
    return t.bad if level <= 3 else t.warn if level == 4 else t.bright if level == 5 else t.normal


def draw_lines(canvas, lines, error="", offset=0):
    t = canvas.theme
    if not lines:
        canvas.put(0, 1, error or "No log lines yet.", t.bad if error else t.dim)
    for y, line in enumerate(lines[:canvas.h]):
        text = line.text[offset:]
        canvas.put(y, 0, f"{line.when:%H:%M:%S} {line.source or '-':4} {text}", level_attr(t, line.level), canvas.w)


class Logs(Screen):
    title = "Logs"
    keys = "S:server L:level /:search Space:freeze Arrows:scroll Esc:clear"

    def __init__(self, app):
        super().__init__(app)
        self.source = None
        self.level = 7
        self.search = ""
        self.frozen = None        # fixed copy of the lines while the view is frozen
        self.back = 0             # number of lines above the end
        self.offset = 0
        self.height = 1

    def _lines(self):
        lines = self.app.journal.snapshot() if self.frozen is None else self.frozen
        needle = self.search.lower()
        return [x for x in lines if x.level <= self.level
                and (self.source is None or x.source == self.source)
                and (not needle or needle in x.text.lower())]

    def draw(self, canvas):
        t = canvas.theme
        parts = [NAMES.get(self.source, "All servers"), f"up to {LEVELS[self.level]}"]
        if self.search:
            parts.append(f'search "{self.search}"')
        state = "FROZEN" if self.frozen is not None else "live"
        box = canvas.box(0, 0, canvas.h, canvas.w, "Logs: " + ", ".join(parts), right=state)
        self.height = max(1, box.h - 1)
        lines = self._lines()
        self.back = max(0, min(self.back, len(lines) - self.height))
        end = len(lines) - self.back
        box_lines = lines[max(0, end - self.height):end]
        draw_lines(_shrink(box), box_lines, self.app.journal.error, self.offset)
        box.put(box.h - 1, 1, self.app.journal.error if self.app.journal.error and lines else self.keys, t.title)

    def _freeze(self):
        if self.frozen is None:
            self.frozen = self.app.journal.snapshot()

    def _live(self):
        self.frozen, self.back = None, 0

    def key(self, key):
        import curses
        steps = {curses.KEY_UP: 1, curses.KEY_DOWN: -1, curses.KEY_PPAGE: self.height,
                 curses.KEY_NPAGE: -self.height, curses.KEY_HOME: 10 ** 9, curses.KEY_END: -10 ** 9}
        if key in steps:
            if steps[key] < 0 and self.back + steps[key] <= 0:
                self._live()
            else:
                self._freeze()
                self.back += steps[key]
        elif key == curses.KEY_RIGHT:
            self.offset += 20
        elif key == curses.KEY_LEFT:
            self.offset = max(0, self.offset - 20)
        elif key == " ":
            self._live() if self.frozen is not None else self._freeze()
        elif key in ("s", "S"):
            order = [None, *SOURCES]
            self.source = order[(order.index(self.source) + 1) % len(order)]
        elif key in ("l", "L"):
            order = [7, 6, 5, 4, 3]
            self.level = order[(order.index(self.level) + 1) % len(order)]
        elif key == "/":
            text = self.app.input("Search the log", "Only lines containing:", self.search)
            if text is not None:
                self.search = text
        elif key == ESC:
            self.source, self.level, self.search, self.offset = None, 7, "", 0
            self._live()
        else:
            return False
        return True


def _shrink(box):
    from ..ui import Canvas
    return Canvas(box.win, box.theme, box.y, box.x, max(0, box.h - 1), box.w)
