"""F2: servers, nodes, today's statistics and the latest log lines."""
import curses

from ..data import control, nodes, stats
from ..data.mqtt import SERVERS
from ..ui import Canvas, ListView
from .base import Screen
from .logs import draw_lines


class Dashboard(Screen):
    title = "Dashboard"
    keys = "Arrows: server  P:pause/resume  R:recycle"

    def draw(self, canvas):
        app, t = self.app, canvas.theme
        wide = canvas.w >= 120
        left = canvas.w * 3 // 5 if wide else canvas.w
        status = "" if app.mqtt.connected else f"MQTT: {app.mqtt.error}"
        servers = canvas.box(0, 0, 8, left, "Servers", right=status or "MQTT connected")
        self.view.draw(servers, 0, [("Server", 9), ("Status", 14), ("Clients", 9), ("Served", 8),
                                    ("Errors", 7), ("Version", 0)], self._servers(t))
        count = max(1, len(app.nodes))
        node_height = min(count + 2, max(4, canvas.h - 8 - 4 - 4)) if not wide else min(count + 2, canvas.h - 12)
        box = canvas.box(8, 0, node_height, left, "Nodes")
        self._nodes(box)
        if wide:
            self._stats(canvas.box(0, left, 8 + node_height, canvas.w - left, "Statistics"), 1)
            y = 8 + node_height
        else:
            self._stats(canvas.box(8 + node_height, 0, 4, canvas.w, "Today"), 3)
            y = 8 + node_height + 4
        if canvas.h - y >= 3:
            box = canvas.box(y, 0, canvas.h - y, canvas.w, "Log", right=self.keys)
            draw_lines(box, app.journal.snapshot()[-box.h:], app.journal.error)

    def _servers(self, t):
        rows = []
        for key, label in SERVERS:
            s = self.app.mqtt.servers[key]
            text, attr = self.app.server_state(key)
            live = self.app.service.status.active and self.app.mqtt.connected
            clients = f"{s.clients}/{s.max_clients}" if s.max_clients else str(s.clients)
            rows.append(((label, text, clients if live else "-", s.served if live else "-",
                          s.errors if live else "-", s.version),
                         t.bad if live and s.errors else attr))
        return rows

    def _nodes(self, box):
        app, t = self.app, box.theme
        if not app.nodes:
            box.put(0, 1, "node.dab is not readable", t.bad)
        shown = app.nodes
        if len(shown) > box.h:             # little room: nodes in use first
            shown = sorted(shown, key=lambda n: not n.online)[:box.h]
        for y, node in enumerate(shown):
            attr = node_attr(t, node)
            text = nodes.describe(app.cfg, node)
            if node.online:
                text += f" ({node.connection_text})"
            if node.flags_text:
                text += f" [{node.flags_text}]"
            if node.errors:
                text += f"  {node.errors} errors"
            box.put(y, 1, f"{node.number:3}  {text}", attr)

    def _stats(self, box, columns):
        t, today = box.theme, self.app.stats.today
        items = [("Logins", today.logons), ("Minutes", today.timeon), ("Messages", today.posts),
                 ("E-mail", today.email), ("Feedback", today.fbacks), ("New", today.nusers),
                 ("Uploads", f"{today.uls} ({stats.human_bytes(today.ulb)})"),
                 ("Downloads", f"{today.dls} ({stats.human_bytes(today.dlb)})")]
        if columns == 1:
            total = self.app.stats.total
            items += [("", ""), ("Total logins", total.logons),
                      ("Sysop chat", "on" if control.sysop_available(self.app.cfg) else "off")]
            for y, (label, value) in enumerate(items):
                box.put(y, 1, label, t.normal)
                box.put(y, 17, value, t.title)
            return
        short = [items[0], items[1], items[2], items[3], items[4], items[5]]
        x = 1
        for label, value in short:
            box.put(0, x, label, t.normal)
            box.put(0, x + len(label) + 1, value, t.title)
            x += len(label) + 6
        box.put(1, 1, "Uploads", t.normal)
        box.put(1, 9, items[6][1], t.title)
        box.put(1, 30, "Downloads", t.normal)
        box.put(1, 40, items[7][1], t.title)

    def key(self, key):
        server, label = SERVERS[self.view.index]
        if self.view.key(key, len(SERVERS)):
            return True
        if key in ("p", "P"):
            self.app.toggle_pause(server, label)
        elif key in ("r", "R"):
            self.app.recycle(server, label)
        else:
            return False
        return True


def node_attr(t, node):
    if node.errors:
        return t.bad
    if node.status == nodes.OFFLINE or node.misc & (nodes.LOCK | nodes.DOWN | nodes.INTR):
        return t.warn
    return t.good if node.online else t.normal
