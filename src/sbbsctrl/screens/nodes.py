"""F3: viewing and controlling nodes."""
import datetime

from .. import chat, spy
from ..data import control, nodes
from .base import Screen, duration
from .dashboard import node_attr


class Nodes(Screen):
    title = "Nodes"
    keys = "L:lock I:interrupt D:down R:rerun E:clear errors M:message C:chat S:spy"

    def draw(self, canvas):
        app, t = self.app, canvas.theme
        detail = 6 if canvas.h >= 16 else 0
        box = canvas.box(0, 0, canvas.h - detail, canvas.w, "Nodes")
        rows = []
        for n in app.nodes:
            rows.append(((n.number, nodes.describe(app.cfg, n), n.connection_text if n.online else "",
                          n.errors or "", n.flags_text), node_attr(t, n)))
        self.view.draw(box, 0, [("Nr", 3), ("Status", 0), ("Via", 7), ("Errors", 6), ("Flags", 22)],
                       rows, "node.dab is not readable")
        if not detail:
            return
        node = self.selected()
        box = canvas.box(canvas.h - detail, 0, detail, canvas.w, f"Node {node.number}" if node else "Node")
        if node and node.online:
            info = nodes.client_info(app.cfg, node)
            name = nodes.username(app.cfg, node.useron) if node.useron else "(not logged in yet)"
            box.put(0, 1, f"User      : {name}  #{node.useron}")
            box.put(1, 1, f"Address   : {info['addr']}  {info['host']}")
            if info["time"]:
                since = datetime.datetime.fromtimestamp(info["time"])
                box.put(2, 1, f"Connected : {since:%H:%M:%S}  "
                              f"({duration((datetime.datetime.now() - since).total_seconds())})")
        elif node:
            box.put(0, 1, node.status_text)
        box.put(box.h - 1, 1, self.keys, t.title)

    def selected(self):
        return self.app.nodes[self.view.index] if self.view.index < len(self.app.nodes) else None

    def key(self, key):
        app = self.app
        if self.view.key(key, len(app.nodes)):
            return True
        node = self.selected()
        if node is None or not isinstance(key, str):
            return False
        k, n = key.lower(), node.number
        if k == "l":
            app.attempt(lambda: nodes.toggle(app.cfg, n, nodes.LOCK))
        elif k == "r":
            app.attempt(lambda: nodes.toggle(app.cfg, n, nodes.RRUN))
        elif k == "e":
            app.attempt(lambda: nodes.clear_errors(app.cfg, n))
        elif k == "d":
            app.attempt(lambda: nodes.toggle_down(app.cfg, n))
        elif k == "i":
            if node.misc & nodes.INTR:
                app.attempt(lambda: nodes.toggle(app.cfg, n, nodes.INTR))
            elif not node.online:
                app.message("Interrupt", f"Node {n} is not in use.")
            elif app.confirm("Interrupt", f"Drop the connection on node {n}?\n"
                                            f"{nodes.describe(app.cfg, node)}"):
                app.attempt(lambda: nodes.modify(app.cfg, n, _interrupt))
        elif k == "m":
            self._telegram(node)
        elif k == "c":
            if node.has_user:
                chat.run(app, n)
            else:
                app.message("Chat", f"There is no user on node {n}.")
        elif k == "s":
            spy.run(app, n)
        else:
            return False
        app.refresh(True)
        return True

    def _telegram(self, node):
        app = self.app
        if not node.has_user:
            app.message("Message", f"There is no user on node {node.number}.")
            return
        number, name = node.useron, nodes.username(app.cfg, node.useron)
        text = app.input("Message", f"Message to {name}:")
        if text and text.strip():
            error = app.background("Sending message...", lambda: control.send_telegram(
                app.cfg, number, text.strip(), app.cfg.operator))
            app.notice(f"Message sent to {name}") if not error else \
                app.message("Message", f"Sending failed: {error}", True)


def _interrupt(node):
    node.misc |= nodes.INTR
