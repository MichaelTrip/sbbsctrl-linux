"""F5: all connections of all servers."""
import datetime

from ..data.mqtt import SERVERS
from .base import Screen, duration


class Clients(Screen):
    title = "Clients"

    def draw(self, canvas):
        app, t = self.app, canvas.theme
        now, labels = datetime.datetime.now(), dict(SERVERS)
        rows = [((labels[c.server], c.protocol, c.user, c.addr,
                  duration((now - c.since).total_seconds()) if c.since else "", c.host),
                 t.good if c.usernum else t.normal) for c in app.clients()]
        box = canvas.box(0, 0, canvas.h, canvas.w, f"Clients ({len(rows)})")
        empty = "No connections." if app.mqtt.connected else f"No data: {app.mqtt.error}"
        address = 39 if canvas.w >= 110 else 20
        self.view.draw(box, 0, [("Server", 8), ("Protocol", 8), ("User", 16), ("Address", address),
                                ("Time", 8), ("Host", 0)], rows, empty)

    def key(self, key):
        return self.view.key(key, len(self.app.clients()))
