"""F7: statistics for today, in total and per day."""
import dataclasses

from ..data import stats
from .base import Screen


class Statistics(Screen):
    title = "Statistics"

    def __init__(self, app):
        super().__init__(app)
        self.history, self._mtime = [], None

    def refresh(self):
        try:
            mtime = (self.app.cfg.ctrl / "csts.tab").stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime != self._mtime:
            self._mtime, self.history = mtime, stats.read_history(self.app.cfg)

    def draw(self, canvas):
        t, s = canvas.theme, self.app.stats
        top = canvas.box(0, 0, 7, canvas.w, "Today and total")
        fields = [f.name for f in dataclasses.fields(stats.Totals)]
        for i, name in enumerate(fields):
            x, y = 1 + (i // 5) * (top.w // 2), i % 5
            show = stats.human_bytes if name in ("ulb", "dlb") else str
            top.put(y, x, stats.LABELS[name], t.normal)
            top.put(y, x + 18, show(getattr(s.today, name)), t.title, 8)
            top.put(y, x + 27, show(getattr(s.total, name)), t.bright)
        box = canvas.box(7, 0, canvas.h - 7, canvas.w, f"History ({len(self.history)} days)")
        rows = [((f"{d:%Y-%m-%d}", v.logons, v.timeon, v.posts, v.email, v.uls, stats.human_bytes(v.ulb), v.dls,
                  stats.human_bytes(v.dlb), v.nusers), t.bright if v.logons else t.normal)
                for d, v in self.history]
        self.view.draw(box, 0, [("Date", 10), ("Logins", 6), ("Min.", 5), ("Msgs", 5), ("Mail", 4), ("Upl", 4),
                                ("Bytes", 7), ("Downl", 5), ("Bytes", 7), ("New", 0)], rows, "No history.")

    def key(self, key):
        return self.view.key(key, len(self.history))
