"""Main loop: keys, screens, dialogs and external programs."""
import argparse
import curses
import locale
import os
import shlex
import signal
import subprocess
import sys
import threading
import time

from . import menus
from .data import control, nodes, ports, stats
from .data.config import Config, find_file
from .data.journal import Journal
from .data.mqtt import SERVERS, MqttClient
from .screens.clients import Clients
from .screens.dashboard import Dashboard
from .screens.events import Events
from .screens.logs import Logs
from .screens.nodes import Nodes
from .screens.security import Security
from .screens.statistics import Statistics
from .ui import ESC, Canvas, Choice, Confirm, Input, MenuBar, Message, Theme

STATES = {"ready": "running", "paused": "paused", "stopped": "stopped", "initializing": "starting",
          "reloading": "reloading", "stopping": "stopping"}
SERVICE = {"active": "running", "inactive": "STOPPED", "failed": "CRASHED", "activating": "starting",
           "deactivating": "stopping", "reloading": "reloading", "?": "unknown"}

HELP = """F2 Dashboard     F3 Nodes          F4 Logs       F5 Clients
F6 Events        F7 Statistics     F8 Security
F9 Menu          F1 Help           F10 or Q Quit

Function keys not working? Use 1 to 9 and 0 instead.

DASHBOARD  arrows: select server, P: pause or resume, R: recycle
NODES      L: lock, I: interrupt, D: down (busy node: after logoff),
           R: rerun, E: clear errors, M: message, C: chat, S: spy
LOGS       S: server, L: level, /: search, space: freeze, Esc: clear
EVENTS     Enter: run now
SECURITY   Tab: other list, Enter: details, C: clear failed logins

Pausing keeps new connections out; existing ones stay. A recycle reloads the configuration as soon as the \
server has no more connections. Only the whole BBS can be stopped, because all servers share one process.

Spying always starts without the keyboard; F2 takes over the keyboard, Ctrl-C stops."""


class App:
    def __init__(self, stdscr, cfg):
        self.stdscr, self.cfg = stdscr, cfg
        self.theme = Theme()
        curses.curs_set(0)
        curses.raw()                 # deliver Ctrl-C and Ctrl-Z as keys
        stdscr.keypad(True)
        stdscr.bkgd(" ", self.theme.normal)
        self.running, self.nodes, self.stats = True, [], stats.Stats()
        self._notice, self._notice_until, self._next_tick = "", 0, 0
        self.server_ports, self.listening = ports.server_ports(cfg), set()
        self.journal = Journal()
        self.journal.start()
        self.mqtt = MqttClient(cfg)
        self.service = control.ServiceWatcher()
        self.screens = [cls(self) for cls in (Dashboard, Nodes, Logs, Clients, Events, Statistics, Security)]
        self.screen_names = [s.title for s in self.screens]
        self.current = self.screens[0]
        self.refresh(True)

    def close(self):
        self.mqtt.close()
        self.journal.close()
        self.service.close()

    # --- data ---

    def refresh(self, now=False):
        if not now and time.monotonic() < self._next_tick:
            return
        self._next_tick = time.monotonic() + 1
        self.nodes = nodes.read_nodes(self.cfg) or self.nodes
        self.stats = stats.read_stats(self.cfg)
        self.listening = ports.listening()
        self.current.refresh()

    tick = refresh

    def node(self, number):
        return self.nodes[number - 1] if 0 < number <= len(self.nodes) else None

    def server_state(self, key):
        """(text, color) of a server; MQTT remembers old states, so the service status comes first."""
        t, service = self.theme, self.service.status
        if not service.active:
            return SERVICE.get(service.state, service.state).lower(), t.bad if service.state != "activating" else t.warn
        paused = control.is_paused(self.cfg, key)
        state = self.mqtt.servers[key].state if self.mqtt.connected else ""
        if state in ("", "DISCONNECTED"):       # no usable report: see whether the port is listening
            if paused:
                return "pause pending", t.warn
            return ("running", t.good) if self.server_ports[key] & self.listening else ("not listening", t.bad)
        if paused and state == "ready":
            return "pausing...", t.warn
        return STATES.get(state, state), t.good if state == "ready" else t.bad if state == "stopped" else t.warn

    def clients(self):
        """Connections of all servers, without leftovers from before the last start of the BBS."""
        status = self.service.status
        if not status.active or not self.mqtt.connected:
            return []
        with self.mqtt.lock:
            found = [c for key, _ in SERVERS for c in self.mqtt.servers[key].client_list]
        found = [c for c in found if not (status.since and c.since and c.since < status.since)]
        return sorted(found, key=lambda c: str(c.since))

    # --- drawing and keys ---

    def draw(self):
        rows, cols = self.stdscr.getmaxyx()
        self.stdscr.erase()
        screen = Canvas(self.stdscr, self.theme)
        if rows < 24 or cols < 80:
            screen.put(0, 0, f"Window too small: {cols}x{rows}, minimum 80x24.", self.theme.bad)
            return
        _, x = MenuBar.draw_bar(screen, [(m, None) for m in
                                         ("BBS", "Users", "Terminal", "Mail", "FTP", "Web", "Services",
                                          "FidoNet", "View")])
        state = SERVICE.get(self.service.status.state, self.service.status.state)
        right = f"{self.cfg.name}: {state} {time.strftime('%H:%M')} "
        if len(right) > cols - x - 1:
            right = f"{state} {time.strftime('%H:%M')} "
        if len(right) > cols - x - 1:       # 80 columns: clock only; red = BBS not running
            right = time.strftime("%H:%M ")
        screen.put(0, cols - len(right), right, self.theme.bar if self.service.status.active else self.theme.alert)
        self.current.draw(Canvas(self.stdscr, self.theme, 1, 0, rows - 2, cols))
        self._draw_keys(screen, rows - 1)

    def _draw_keys(self, screen, y):
        t = self.theme
        if time.monotonic() < self._notice_until:
            screen.put(y, 0, " " + self._notice, t.bar_select, screen.w)
            return
        screen.put(y, 0, "", t.bar, screen.w)
        labels = ["Help", "Dash", "Nodes", "Logs", "Client", "Event", "Stats", "Secur", "Menu", "Quit"]
        x = 0
        for i, label in enumerate(labels, 1):
            selected = 2 <= i <= 8 and self.screens[i - 2] is self.current
            screen.put(y, x, str(i), t.bar_key)
            screen.put(y, x + len(str(i)), label, t.bar_select if selected else t.bar)
            x += screen.w // 10

    def getkey(self, timeout=200):
        """Key as str (character) or int (special key); None if nothing arrived."""
        self.stdscr.timeout(timeout)
        try:
            key = self.stdscr.get_wch()
        except curses.error:
            return None
        if key == curses.KEY_RESIZE:
            curses.update_lines_cols()
            self.stdscr.clear()
            return None
        return key

    def run_loop(self):
        while self.running:
            self.refresh()
            self.draw()
            self.stdscr.refresh()
            key = self.getkey()
            if key is not None:
                self.handle(key)

    def handle(self, key):
        if isinstance(key, str) and key.isdigit():
            key = curses.KEY_F0 + (int(key) or 10)
        if key == curses.KEY_F1:
            self.help()
        elif isinstance(key, int) and curses.KEY_F2 <= key <= curses.KEY_F8:
            self.show(self.screen_names[key - curses.KEY_F2])
        elif key == curses.KEY_F9:
            action = self.dialog(MenuBar(menus.build(self)))
            if action:
                action()
                self.refresh(True)
        elif key in (curses.KEY_F10, "q", "Q", "\x03"):
            self.quit()
        else:
            self.current.key(key)

    # --- dialogs ---

    def dialog(self, dialog):
        """Shows a dialog on top of the screen, which keeps updating meanwhile."""
        while True:
            self.refresh()
            self.draw()
            dialog.draw(Canvas(self.stdscr, self.theme))
            self.stdscr.refresh()
            key = self.getkey()
            if key == "\x03":
                key = ESC
            if key is not None and dialog.key(key):
                return dialog.result

    def message(self, title, text, alert=False):
        self.dialog(Message(title, text, alert))

    def confirm(self, title, text, alert=False):
        return self.dialog(Confirm(title, text, alert))

    def input(self, title, prompt, value=""):
        return self.dialog(Input(title, prompt, value))

    def choose(self, title, options):
        return self.dialog(Choice(title, options))

    def notice(self, text):
        """Short message on the bottom line."""
        self._notice, self._notice_until = text, time.monotonic() + 4

    def attempt(self, action):
        """Runs an action and shows an error instead of crashing."""
        try:
            action()
            return True
        except (OSError, nodes.NodeError) as e:
            self.message("Failed", str(e), True)
            return False

    def background(self, label, function):
        """Long-running work in a thread, while the screen keeps updating."""
        result = []
        thread = threading.Thread(target=lambda: result.append(function()), daemon=True)
        thread.start()
        while thread.is_alive():
            self.notice(label)
            self.refresh()
            self.draw()
            self.stdscr.refresh()
            self.getkey(100)
        self._notice_until = 0
        return result[0] if result else "unexpected error"

    # --- actions ---

    def quit(self):
        self.running = False

    def help(self):
        self.message("Help", HELP)

    def show(self, name):
        self.current = self.screens[self.screen_names.index(name)]
        self.refresh(True)

    def show_log(self, source):
        self.show("Logs")
        self.current.source = source

    def toggle_pause(self, server, label):
        if control.is_paused(self.cfg, server):
            if (self.cfg.ctrl / "pause").exists():
                self.message("Resume", "The file ctrl/pause keeps all servers paused; "
                                          "remove that file to resume.")
            elif self.attempt(lambda: control.resume(self.cfg, server)):
                self.notice(f"{label}: resuming")
        elif self.confirm("Pause", f"Pause {label}? New connections will no longer be accepted."):
            if self.attempt(lambda: control.pause(self.cfg, server)):
                self.notice(f"{label}: pausing")

    def recycle(self, server, label):
        if self.confirm("Recycle", f"{label}: reload the configuration? This happens once there are no more connections."):
            if self.attempt(lambda: control.recycle(self.cfg, server)):
                self.notice(f"{label}: recycle requested")

    def service_action(self, action):
        verb = {"start": "Start", "stop": "Stop", "restart": "Restart"}[action]
        if action != "start":
            busy = [n for n in self.nodes if n.online]
            warning = f"\nWARNING: {len(busy)} node(s) in use; those connections will be dropped." if busy else ""
            if not self.confirm(f"{verb} BBS", f"{verb} the entire BBS?{warning}", bool(busy)):
                return
        error = self.background(f"{verb} BBS...", lambda: control.service_action(action))
        self.service.refresh()
        if error:
            self.message(f"{verb} BBS", f"Failed: {error}", True)
        else:
            self.notice(f"{verb} BBS: done" + (
                "" if action == "stop" else "; it can take over a minute before all ports are open"))

    def run(self, argv):
        """Hands the whole screen to another program for a while."""
        curses.def_prog_mode()
        curses.endwin()
        problem = ""
        try:
            code = subprocess.run(argv, cwd=self.cfg.ctrl).returncode
            if code:
                problem = f"{argv[0]} exited with code {code}."
        except OSError as e:
            problem = f"Cannot start {argv[0]}: {e.strerror}"
        finally:
            curses.reset_prog_mode()
            curses.curs_set(0)
            self.stdscr.keypad(True)
            curses.flushinp()
            self.stdscr.clear()
        if problem:
            self.message("Program", problem, True)

    def edit(self, path):
        editor = shlex.split(os.environ.get("EDITOR") or "nano")
        self.run(editor + [str(find_file(path))])

    def view_file(self, path):
        path = find_file(path)
        if path.exists():
            self.run(["less", "+G", str(path)])
        else:
            self.message("View", f"{path} does not exist.")


def _terminate(_signal, _frame):
    raise SystemExit(0)          # lets chat and curses clean up


def main():
    parser = argparse.ArgumentParser(prog="sbbsctrl", description="Control panel for Synchronet BBS")
    parser.add_argument("--ctrl", default=os.environ.get("SBBSCTRL", "/sbbs/ctrl"),
                        help="Synchronet's ctrl directory (default: $SBBSCTRL or /sbbs/ctrl)")
    args = parser.parse_args()
    cfg = Config(args.ctrl)
    if not cfg.loaded:
        sys.exit(f"sbbsctrl: {cfg.ctrl}/main.ini is missing or not readable")
    if not sys.stdout.isatty():
        sys.exit("sbbsctrl: run this program in a terminal")
    locale.setlocale(locale.LC_ALL, "")
    os.umask(0o007)
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, _terminate)
    curses.set_escdelay(50)

    def start(stdscr):
        app = App(stdscr, cfg)
        try:
            app.run_loop()
        finally:
            app.close()
    try:
        curses.wrapper(start)
    except curses.error as e:
        sys.exit(f"sbbsctrl: terminal not usable ({e})")
