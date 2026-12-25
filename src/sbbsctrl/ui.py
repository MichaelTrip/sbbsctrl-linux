"""Theme, boxes, lists, menus and dialogs. Knows nothing about BBS data."""
import curses
import unicodedata

KEY_ENTER = (curses.KEY_ENTER, "\n", "\r")
KEY_BACK = (curses.KEY_BACKSPACE, "\b", "\x7f")
ESC = "\x1b"


def clean(text):
    """Makes text safe to display: log lines contain input from strangers."""
    if text.isascii() and text.isprintable():
        return text
    out = []
    for ch in text:
        if ch == "\t":
            out.append(" ")
        elif not ch.isprintable() or unicodedata.combining(ch):
            out.append("·")
        elif unicodedata.east_asian_width(ch) in "WF":
            out.append("?")          # would take two columns and shift the boxes
        else:
            out.append(ch)
    return "".join(out)


class Theme:
    """Color pairs on demand, so terminals with only 64 pairs suffice too."""

    def __init__(self):
        self._pairs = {}
        self.color = curses.has_colors()
        if self.color:
            curses.start_color()
        c = self.pair
        B, W, Y, C = curses.COLOR_BLUE, curses.COLOR_WHITE, curses.COLOR_YELLOW, curses.COLOR_CYAN
        K, G, R = curses.COLOR_BLACK, curses.COLOR_GREEN, curses.COLOR_RED
        bold, rev = curses.A_BOLD, 0 if self.color else curses.A_REVERSE
        self.normal = c(W, B)
        self.bright = c(W, B) | bold
        self.frame = c(C, B)
        self.title = c(Y, B) | bold
        self.dim = c(C, B)
        self.good = c(G, B) | bold
        self.warn = c(Y, B) | bold
        self.bad = c(R, B) | bold
        self.select = c(K, C) | rev
        self.bar = c(K, W) | rev
        self.bar_key = c(R, W) | rev
        self.bar_select = c(W, K) | bold
        self.dialog = c(K, W) | rev
        self.dialog_title = c(B, W) | rev
        self.dialog_select = c(Y, B) | bold
        self.dialog_field = c(W, B) | bold
        self.alert = c(W, R) | bold | rev

    def pair(self, fg, bg):
        if not self.color:
            return 0
        key = (fg, bg)
        if key not in self._pairs:
            number = len(self._pairs) + 1
            if number >= min(curses.COLOR_PAIRS, 256):
                return 0
            curses.init_pair(number, fg, bg)
            self._pairs[key] = number
        return curses.color_pair(self._pairs[key])


class Canvas:
    """A rectangle on the screen; anything outside it is clipped."""

    def __init__(self, win, theme, y=0, x=0, h=None, w=None):
        rows, cols = win.getmaxyx()
        self.win, self.theme = win, theme
        self.y, self.x = max(0, y), max(0, x)
        self.h = min(rows - self.y, rows if h is None else h)
        self.w = min(cols - self.x, cols if w is None else w)

    def put(self, y, x, text, attr=None, width=None):
        """Writes text; with `width` at exactly that width (clipped or padded)."""
        if not 0 <= y < self.h or x >= self.w:
            return
        text = clean(str(text))
        if x < 0:
            text, x = text[-x:], 0
        room = self.w - x if width is None else min(width, self.w - x)
        if room <= 0:
            return
        text = text[:room] if width is None else text[:room].ljust(room)
        try:
            self.win.addstr(self.y + y, self.x + x, text, self.theme.normal if attr is None else attr)
        except curses.error:
            pass        # curses always complains about the bottom right corner

    def fill(self, attr=None):
        for y in range(self.h):
            self.put(y, 0, "", attr, self.w)

    def box(self, y, x, h, w, title="", attr=None, title_attr=None, fill=None, right=""):
        """Double border; returns a Canvas for the inside."""
        t = self.theme
        attr = t.frame if attr is None else attr
        h, w = min(h, self.h - y), min(w, self.w - x)
        if h < 2 or w < 2:
            return Canvas(self.win, t, self.y + y, self.x + x, 0, 0)
        self.put(y, x, "╔" + "═" * (w - 2) + "╗", attr)
        for i in range(1, h - 1):
            self.put(y + i, x, "║", attr)
            self.put(y + i, x + w - 1, "║", attr)
        self.put(y + h - 1, x, "╚" + "═" * (w - 2) + "╝", attr)
        if title:
            self.put(y, x + 2, f" {title} "[:max(0, w - 4)], t.title if title_attr is None else title_attr)
        if right and len(title) + len(right) + 10 < w:
            self.put(y, x + w - len(right) - 4, f" {right} ", attr)
        inner = Canvas(self.win, t, self.y + y + 1, self.x + x + 1, h - 2, w - 2)
        inner.fill(t.normal if fill is None else fill)
        return inner


class ListView:
    """Scrollable list with one selected row."""

    def __init__(self):
        self.index = 0
        self.top = 0
        self.page = 1

    def clamp(self, count, height):
        self.page = max(1, height)
        self.index = max(0, min(self.index, count - 1))
        if self.index < self.top:
            self.top = self.index
        elif self.index >= self.top + self.page:
            self.top = self.index - self.page + 1
        self.top = max(0, min(self.top, count - self.page))

    def key(self, key, count):
        step = {curses.KEY_UP: -1, curses.KEY_DOWN: 1, curses.KEY_PPAGE: -self.page,
                curses.KEY_NPAGE: self.page, curses.KEY_HOME: -count, curses.KEY_END: count}.get(key)
        if step is None:
            return False
        self.index = max(0, min(self.index + step, count - 1))
        return True

    def draw(self, canvas, y, columns, rows, empty="(no data)", active=True):
        """columns: [(heading, width)], width 0 = the rest. rows: [(cells, attr)]."""
        t = canvas.theme
        rest = canvas.w - 1 - sum(w + 1 for _, w in columns if w)
        flexible = sum(1 for _, w in columns if not w) or 1
        widths = [w or max(4, (rest - flexible) // flexible) for _, w in columns]
        height = canvas.h - y - 1
        self.clamp(len(rows), height)

        def line(cells):
            return " " + " ".join(clean(str(c))[:w].ljust(w) for c, w in zip(cells, widths))

        canvas.put(y, 0, line([c for c, _ in columns]), t.title, canvas.w)
        if not rows:
            canvas.put(y + 1, 1, empty, t.dim)
        for i, (cells, attr) in enumerate(rows[self.top:self.top + height]):
            chosen = active and self.top + i == self.index
            canvas.put(y + 1 + i, 0, line(cells), t.select if chosen else attr, canvas.w)
        if len(rows) > height > 0:
            pos = self.top * (height - 1) // max(1, len(rows) - height)
            canvas.put(y + 1 + pos, canvas.w - 1, "█", t.frame)


# --- dialogs: draw(canvas) draws, key(k) returns True when the dialog is done ---

class Dialog:
    result = None

    def key(self, key):
        raise NotImplementedError

    def draw(self, canvas):
        raise NotImplementedError

    @staticmethod
    def frame(canvas, h, w, title, alert=False):
        t = canvas.theme
        h, w = min(h, canvas.h), min(w, canvas.w)
        attr = t.alert if alert else t.dialog
        return canvas.box((canvas.h - h) // 2, (canvas.w - w) // 2, h, w, title,
                          attr, t.alert if alert else t.dialog_title, attr), attr


def wrap(text, width):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            while len(word) > width:
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:width])
                word = word[width:]
            if line and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        lines.append(line)
    return lines


class Message(Dialog):
    def __init__(self, title, text, alert=False):
        self.title, self.text, self.alert = title, text, alert
        self.top = 0

    def draw(self, canvas):
        w = min(canvas.w - 4, max(40, max(len(p) for p in self.text.split("\n")) + 6))
        lines = wrap(self.text, w - 6)
        h = min(canvas.h - 2, len(lines) + 5)
        inner, attr = self.frame(canvas, h, w, self.title, self.alert)
        room = inner.h - 3
        self.top = max(0, min(self.top, len(lines) - room))
        for i, line in enumerate(lines[self.top:self.top + room]):
            inner.put(1 + i, 2, line, attr)
        hint = "[ Enter ]" if len(lines) <= room else "[ Enter ]  arrows: scroll"
        inner.put(inner.h - 1, (inner.w - len(hint)) // 2, hint, attr)

    def key(self, key):
        step = {curses.KEY_UP: -1, curses.KEY_DOWN: 1, curses.KEY_PPAGE: -10, curses.KEY_NPAGE: 10}.get(key)
        if step:
            self.top = max(0, self.top + step)
            return False
        return key in KEY_ENTER or key in (ESC, " ")


class Confirm(Dialog):
    """Yes/no; No is the default."""
    result = False

    def __init__(self, title, text, alert=False):
        self.title, self.text, self.alert = title, text, alert
        self.yes = False

    def draw(self, canvas):
        t = canvas.theme
        w = min(canvas.w - 4, 62)
        lines = wrap(self.text, w - 6)
        inner, attr = self.frame(canvas, len(lines) + 5, w, self.title, self.alert)
        for i, line in enumerate(lines):
            inner.put(1 + i, 2, line, attr)
        x = inner.w // 2 - 9
        inner.put(inner.h - 1, x, "  Yes  ", t.dialog_select if self.yes else attr)
        inner.put(inner.h - 1, x + 11, "  No  ", attr if self.yes else t.dialog_select)

    def key(self, key):
        if key in (curses.KEY_LEFT, curses.KEY_RIGHT, "\t"):
            self.yes = not self.yes
        elif key in ("y", "Y"):
            self.result = True
            return True
        elif key in KEY_ENTER:
            self.result = self.yes
            return True
        return key in ("n", "N", ESC)


class Input(Dialog):
    def __init__(self, title, prompt, value="", limit=200):
        self.title, self.prompt, self.value, self.limit = title, prompt, value, limit

    def draw(self, canvas):
        w = min(canvas.w - 4, 70)
        inner, attr = self.frame(canvas, 7, w, self.title)
        inner.put(1, 2, self.prompt, attr)
        room = inner.w - 5
        inner.put(2, 2, self.value[-room:] + "_", canvas.theme.dialog_field, room + 1)
        inner.put(4, 2, "Enter: OK   Esc: cancel", attr)

    def key(self, key):
        if key in KEY_ENTER:
            self.result = self.value
            return True
        if key in KEY_BACK:
            self.value = self.value[:-1]
        elif key == "\x15":
            self.value = ""
        elif isinstance(key, str) and key.isprintable() and len(self.value) < self.limit:
            self.value += key
        return key == ESC


class Choice(Dialog):
    """List to pick one row from; the result is the index or None."""

    def __init__(self, title, options, index=0):
        self.title, self.options = title, options
        self.view = ListView()
        self.view.index = index

    def draw(self, canvas):
        w = min(canvas.w - 4, max([len(self.title) + 6] + [len(o) + 6 for o in self.options]))
        inner, attr = self.frame(canvas, min(canvas.h - 2, len(self.options) + 2), w, self.title)
        self.view.clamp(len(self.options), inner.h)
        for i, option in enumerate(self.options[self.view.top:self.view.top + inner.h]):
            chosen = self.view.top + i == self.view.index
            inner.put(i, 0, "  " + option, canvas.theme.dialog_select if chosen else attr, inner.w)

    def key(self, key):
        if key in KEY_ENTER and self.options:
            self.result = self.view.index
            return True
        self.view.key(key, len(self.options))
        return key == ESC


class MenuBar(Dialog):
    """Pull-down menus. menus: [(title, [(label, action) or None])]; the result is the action."""

    def __init__(self, menus, column=0):
        self.menus, self.column, self.row = menus, column, 0
        self._first()

    def _first(self):
        self.row = next(i for i, item in enumerate(self.menus[self.column][1]) if item)

    def _move(self, step):
        items = self.menus[self.column][1]
        row = (self.row + step) % len(items)
        while not items[row]:
            row = (row + step) % len(items)
        self.row = row

    @staticmethod
    def draw_bar(canvas, menus, column=None):
        t = canvas.theme
        canvas.put(0, 0, "", t.bar, canvas.w)
        x, starts = 1, []
        for i, (title, _) in enumerate(menus):
            starts.append(x)
            canvas.put(0, x, f" {title} ", t.bar_select if i == column else t.bar)
            x += len(title) + 2
        return starts, x

    def draw(self, canvas):
        t = canvas.theme
        starts, _ = self.draw_bar(canvas, self.menus, self.column)
        items = self.menus[self.column][1]
        w = max(len(item[0]) for item in items if item) + 4
        h = min(len(items) + 2, canvas.h - 2)
        x = max(0, min(starts[self.column] - 1, canvas.w - w))
        inner = canvas.box(1, x, h, w, "", t.dialog, None, t.dialog)
        top = max(0, self.row - inner.h + 1)
        for i, item in enumerate(items[top:top + inner.h]):
            if item is None:
                inner.put(i, 0, "─" * inner.w, t.dialog)
            else:
                chosen = top + i == self.row
                inner.put(i, 0, " " + item[0], t.dialog_select if chosen else t.dialog, inner.w)

    def key(self, key):
        if key in KEY_ENTER:
            self.result = self.menus[self.column][1][self.row][1]
            return True
        if key in (curses.KEY_LEFT, curses.KEY_RIGHT, "\t"):
            self.column = (self.column + (-1 if key == curses.KEY_LEFT else 1)) % len(self.menus)
            self._first()
        elif key == curses.KEY_UP:
            self._move(-1)
        elif key == curses.KEY_DOWN:
            self._move(1)
        elif isinstance(key, str) and key.isalnum():      # jump to first letter
            items = self.menus[self.column][1]
            order = list(range(self.row + 1, len(items))) + list(range(self.row + 1))
            self.row = next((i for i in order if items[i] and items[i][0].lower().startswith(key.lower())),
                            self.row)
        return key in (ESC, curses.KEY_F9, curses.KEY_F10)
