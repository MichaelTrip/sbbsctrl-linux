"""F6: timed events and QWK hubs."""
from ..data import events
from ..ui import KEY_ENTER
from .base import Screen, moment


class Events(Screen):
    title = "Events"

    def __init__(self, app):
        super().__init__(app)
        self.items = []

    def refresh(self):
        self.items = events.read_events(self.app.cfg)

    def draw(self, canvas):
        t = canvas.theme
        rows = []
        for e in self.items:
            status = "pending" if e.pending else "" if e.enabled else "disabled"
            rows.append((("QWK hub" if e.kind == "hub" else "Event", e.code, moment(e.last), e.schedule,
                          e.node or "any", status), t.warn if e.pending else t.normal if e.enabled else t.dim))
        box = canvas.box(0, 0, canvas.h, canvas.w, "Events", right="Enter: run now")
        self.view.draw(box, 0, [("Type", 7), ("Code", 10), ("Last run", 19), ("Schedule", 0),
                                ("Node", 4), ("Status", 13)], rows, "No events configured.")

    def key(self, key):
        if self.view.key(key, len(self.items)):
            return True
        if key not in KEY_ENTER:
            return False
        if self.view.index < len(self.items):
            start(self.app, self.items[self.view.index])
            self.refresh()
        return True


def start(app, event):
    if not event.enabled:
        app.message("Run event", f"{event.code} is disabled in scfg; the BBS will not run it.")
    elif app.confirm("Run event", f"Run {event.code} now?"):
        if app.attempt(lambda: events.run_now(app.cfg, event)):
            app.notice(f"{event.code} will start within a few seconds")
