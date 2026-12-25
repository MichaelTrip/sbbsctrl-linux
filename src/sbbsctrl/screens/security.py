"""F8: failed logins and hack attempts."""
from ..data import control
from ..data.hacklog import read_hacklog
from ..ui import KEY_ENTER, ListView
from .base import Screen, moment


class Security(Screen):
    title = "Security"

    def __init__(self, app):
        super().__init__(app)
        self.hacks, self._mtime = [], None
        self.other = ListView()
        self.focus = 0            # 0 = failed logins, 1 = hack log

    def refresh(self):
        try:
            mtime = (self.app.cfg.logs / "hack.log").stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime != self._mtime:
            self._mtime, self.hacks = mtime, read_hacklog(self.app.cfg)

    def _fails(self):
        with self.app.mqtt.lock:
            return sorted(self.app.mqtt.login_fails, key=lambda f: str(f.when), reverse=True)

    def draw(self, canvas):
        app, t = self.app, canvas.theme
        fails = self._fails()
        half = canvas.h // 2
        box = canvas.box(0, 0, half, canvas.w, "Failed logins", right="C:clear  Tab:switch  Enter:details")
        empty = "No failed logins since the panel was started." if app.mqtt.connected else \
            f"No data: {app.mqtt.error}"
        self.view.draw(box, 0, [("Time", 19), ("Protocol", 8), ("User", 16), ("Address", 16), ("Host", 0)],
                       [((moment(f.when), f.protocol, f.user, f.addr, f.host), t.warn) for f in fails],
                       empty, self.focus == 0)
        box = canvas.box(half, 0, canvas.h - half, canvas.w, "Hack log (newest first)")
        self.other.draw(box, 0, [("Time", 24), ("Type", 11), ("User", 16), ("Address", 0)],
                        [((h.when, h.kind.replace(" LOGIN", ""), h.user, f"{h.addr} {h.host}"), t.normal)
                         for h in self.hacks], "No entries.", self.focus == 1)

    def key(self, key):
        app = self.app
        fails = self._fails()
        view, items = (self.view, fails) if self.focus == 0 else (self.other, self.hacks)
        if view.key(key, len(items)):
            return True
        if key == "\t":
            self.focus = 1 - self.focus
        elif key in ("c", "C"):
            clear_failed(app)
        elif key in KEY_ENTER and view.index < len(items):
            x = items[view.index]
            if self.focus == 0:
                app.message("Failed login", f"Time     : {moment(x.when)}\nProtocol : {x.protocol}\n"
                                              f"User     : {x.user}\nAddress  : {x.addr}\nHost     : {x.host}")
            else:
                app.message("Hack attempt", f"Time     : {x.when}\nType     : {x.kind}\nUser     : {x.user}\n"
                                           f"Address  : {x.addr}\nHost     : {x.host}\n{x.details}")
        else:
            return False
        return True


def clear_failed(app):
    if app.confirm("Clear failed logins", "Clear the BBS's list of failed logins? "
                                             "This also lifts temporary bans."):
        if app.attempt(lambda: control.clear_failed_logins(app.cfg)):
            with app.mqtt.lock:
                app.mqtt.login_fails.clear()
            app.notice("The list is being cleared")
