"""Drawing without a real terminal: a fake window that remembers everything."""
import types

import pytest

from sbbsctrl import spy, ui
from sbbsctrl.terminal import Terminal


class Window:
    def __init__(self, rows, cols):
        self.rows, self.cols = rows, cols
        self.cells = [[" "] * cols for _ in range(rows)]

    def getmaxyx(self):
        return self.rows, self.cols

    def addstr(self, y, x, text, _attr):
        assert 0 <= y < self.rows and x + len(text) <= self.cols
        self.cells[y][x:x + len(text)] = text

    def row(self, y):
        return "".join(self.cells[y])


THEME = types.SimpleNamespace(pair=lambda fg, bg: 0, **{name: 0 for name in (
    "normal", "bright", "frame", "title", "dim", "good", "warn", "bad", "select", "bar", "bar_key", "bar_select",
    "dialog", "dialog_title", "dialog_select", "dialog_field", "alert")})


@pytest.mark.parametrize("rows,cols", [(24, 80), (10, 40), (50, 160)])
def test_spy_screen(rows, cols):
    t = Terminal(80, 24)
    t.feed("\x1b[2J\x1b[1;5;33;44mAB\x1b[0;7mC\x1b[1;94md\x1b[24;75Hatend")
    win = Window(rows, cols)
    spy.draw_screen(ui.Canvas(win, THEME), t)
    if rows >= 24 and cols >= 80:
        assert win.row(0).startswith("ABCd") and win.row(23)[74:79] == "atend"
    else:
        assert "atend" in win.row(rows - 1)        # the view follows the cursor


def test_canvas_clips_and_cleans():
    win = Window(5, 10)
    c = ui.Canvas(win, THEME, 1, 1, 3, 8)
    c.put(0, 5, "too long for this")
    c.put(1, -2, "xxgood")
    c.put(2, 0, "a\x1b[2J\u202e漢")
    c.put(9, 0, "outside")
    assert win.row(1) == "      too " and win.row(2) == " good     "
    assert win.row(3) == " a·[2J·? "[:10].ljust(10)
    c.box(0, 0, 9, 99, "a title that is too long")


def test_dialogs_draw_and_answer():
    win = Window(24, 80)
    c = ui.Canvas(win, THEME)
    question = ui.Confirm("Question", "word " * 40)
    for d in (question, ui.Message("M", "x" * 500), ui.Input("I", "?"), ui.Choice("C", list("abc")),
              ui.MenuBar([("BBS", [("One", 1), None, ("Two", 2)])])):
        d.draw(c)
    assert question.key("\n") and question.result is False      # Enter without choosing = No
    menu = ui.MenuBar([("BBS", [("One", 1), None, ("Two", 2)])])
    menu.key("t")
    assert menu.key("\n") and menu.result == 2
