"""Terminal emulation for spying: ANSI-BBS output to a pyte screen.

BBS programs send sequences that pyte does not know and would print as
letters. A small filter only lets through the sequences we understand.
"""
import re

import pyte

# Allowed final characters with the highest number of parameters pyte accepts for them
_ALLOWED = {**dict.fromkeys("ABCDEFGJKLMPX@d", 1), **dict.fromkeys("Hfr", 2), **dict.fromkeys("su", 0)}
_CSI = re.compile(r"\x1b\[([0-9;]*)([@-~])")
_CSI_ANY = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_STRING = re.compile(r"\x1b[P\]X^_].*?(?:\x1b\\|\x07)", re.S)
_MAX_PENDING = 65536
_IGNORED = dict.fromkeys((0x00, 0x0B, 0x0E, 0x0F))   # SO/SI would switch the character set


class _Stream(pyte.Stream):
    csi = {**pyte.Stream.csi, "s": "save_cursor", "u": "restore_cursor"}


class _Screen(pyte.Screen):
    def save_cursor(self, *_args):      # pyte always passes a parameter for CSI s/u
        super().save_cursor()

    def restore_cursor(self, *_args):
        super().restore_cursor()

    def erase_in_line(self, how=0, *_args, **_kwargs):
        if how in (0, 1, 2):
            super().erase_in_line(how)

    def erase_in_display(self, how=0, *args, **kwargs):
        if how in (0, 1, 2, 3):         # pyte crashes on other values
            super().erase_in_display(how)
        if how == 2:                    # ANSI.SYS then moves the cursor to the top left
            self.cursor_position()


class Terminal:
    def __init__(self, cols=80, rows=24):
        self.screen = _Screen(cols, rows)
        self._stream = _Stream(self.screen)
        self._pending = ""

    def resize(self, cols, rows):
        if (cols, rows) != (self.screen.columns, self.screen.lines):
            self.screen.resize(rows, cols)

    def feed(self, text):
        self._stream.feed(self._filter(text))

    def _filter(self, text):
        """Removes unknown sequences; an incomplete one is kept until the rest arrives."""
        text = self._pending + text
        self._pending = ""
        out, pos = [], 0
        while True:
            esc = text.find("\x1b", pos)
            if esc < 0:
                out.append(text[pos:])
                break
            out.append(text[pos:esc])
            kind = text[esc + 1:esc + 2]
            if kind == "[":
                m = _CSI_ANY.match(text, esc)
                if m:
                    ok = _CSI.fullmatch(m.group())
                    if ok and ok.group(2) == "m":
                        out.append(m.group())
                    elif ok and ok.group(2) in _ALLOWED:
                        params = ok.group(1).split(";")[:_ALLOWED[ok.group(2)]]
                        out.append("\x1b[" + ";".join(params) + ok.group(2))
                elif re.fullmatch(r"\x1b\[[0-?]*[ -/]*", text[esc:]) and len(text) - esc < 64:
                    self._pending = text[esc:]
                    break
                else:                   # broken sequence: skip only the ESC
                    pos = esc + 1
                    continue
                pos = m.end()
            elif kind and kind in "P]X^_":
                m = _STRING.match(text, esc)
                if m:
                    pos = m.end()
                elif len(text) - esc < _MAX_PENDING:
                    self._pending = text[esc:]
                    break
                else:
                    pos = esc + 2
            elif not kind:
                self._pending = "\x1b"
                break
            else:
                pos = esc + (3 if kind in "()#%" else 2)
        clean = "".join(out).replace("\x0c", "\x1b[2J\x1b[H")
        return clean.translate(_IGNORED)
