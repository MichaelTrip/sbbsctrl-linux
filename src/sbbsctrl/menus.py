"""The pull-down menus (F9), arranged like sbbsctrl.exe."""
import datetime

from .data import control, events
from .data.mqtt import SERVERS
from .screens.events import start
from .screens.security import clear_failed

FILTERS = [("IP addresses", "ip"), ("IP addresses (silent)", "ip-silent"), ("Host names", "host"),
           ("User names", "name"), ("E-mail addresses", "email"), ("E-mail subjects", "subject"),
           ("Passwords", "password"), ("File names", "file"), ("Phone numbers", "phone")]


def build(app):
    cfg = app.cfg

    def edit(label, path):
        return f"{label}...", lambda: app.edit(path)

    def view(label, path):
        return f"{label}...", lambda: app.view_file(path)

    def program(label, name, *args):
        return f"{label}...", lambda: app.run([str(cfg.exec / name), *args])

    def day_log(prefix):
        """Log files are named after the date: MMDDYY.log."""
        def show(day):
            app.view_file(cfg.logs / "logs" / f"{prefix}{day:%m%d%y}.log")

        def other():
            text = app.input("Log file", "Date (yyyy-mm-dd):")
            if text:
                try:
                    show(datetime.datetime.strptime(text.strip(), "%Y-%m-%d"))
                except ValueError:
                    app.message("Log file", f"Not a valid date: {text}", True)
        today = datetime.date.today
        return [("Today's log...", lambda: show(today())),
                ("Yesterday's log...", lambda: show(today() - datetime.timedelta(days=1))),
                ("Another day's log...", other)]

    def server_items(key):
        label = dict(SERVERS)[key]
        paused = control.is_paused(cfg, key)
        return [("Resume" if paused else "Pause", lambda: app.toggle_pause(key, label)),
                ("Recycle (reload configuration)", lambda: app.recycle(key, label)),
                ("Log", lambda: app.show_log(key)), None]

    def choose_event(kind, title):
        items = [e for e in events.read_events(cfg) if e.kind == kind and e.enabled]
        if not items:
            app.message(title, "Nothing has been configured.")
            return
        index = app.choose(title, [f"{e.code:10} {e.schedule}" for e in items])
        if index is not None:
            start(app, items[index])

    def poll_fido():
        poll = next((e for e in events.read_events(cfg) if e.code.lower() == "binkpoll"), None)
        if poll:
            start(app, poll)
        else:
            app.message("FidoNet", "There is no BINKPOLL event configured in scfg.")

    def filters():
        labels = [label for label, _ in FILTERS] + ["Twit list"]
        index = app.choose("Edit filter", labels)
        if index is not None:
            app.edit(cfg.ctrl / "twitlist.cfg" if index == len(FILTERS) else cfg.text / f"{FILTERS[index][1]}.can")

    def texts():
        files = [("System information", cfg.text / "system.msg"),
                 ("New user: message", cfg.text / "newuser.msg"),
                 ("New user: welcome e-mail", cfg.text / "welcome.msg"),
                 ("New user: feedback instructions", cfg.text / "feedback.msg"),
                 ("All nodes in use", cfg.text / "nonodes.txt"),
                 ("Login screen (answer)", cfg.text / "answer.msg"),
                 ("Logoff screen (logoff)", cfg.text / "menu" / "logoff.msg"),
                 ("Auto-message", cfg.data / "msgs" / "auto.msg"),
                 ("ZIP file comment", cfg.text / "zipmsg.txt"),
                 ("Text strings (text.dat)", cfg.ctrl / "text.dat"),
                 ("Text strings, custom (text.ini)", cfg.ctrl / "text.ini"),
                 ("Colors (attr.ini)", cfg.ctrl / "attr.ini"),
                 ("Modules (modopts.ini)", cfg.ctrl / "modopts.ini")]
        index = app.choose("Edit text file", [label for label, _ in files])
        if index is not None:
            app.edit(files[index][1])

    available = control.sysop_available(cfg)
    active = app.service.status.active
    bbs = [("Stop BBS", lambda: app.service_action("stop")) if active else
           ("Start BBS", lambda: app.service_action("start")),
           ("Restart BBS", lambda: app.service_action("restart")),
           ("Recycle all servers", lambda: app.recycle(None, "All servers")), None,
           program("Configuration (scfg)", "scfg"),
           ("Server settings (sbbs.ini)...", lambda: app.edit(cfg.ctrl / "sbbs.ini")), None,
           ("Run event...", lambda: choose_event("event", "Run event")),
           ("Call QWK hub...", lambda: choose_event("hub", "Call QWK hub")), None,
           ("Edit texts...", texts), ("Edit filters...", filters), None,
           ("Quit", app.quit)]
    users = [program("Edit users (uedit)", "uedit"), None,
             ("Connected clients", lambda: app.show("Clients")),
             ("Failed logins", lambda: app.show("Security")),
             ("Clear failed logins", lambda: clear_failed(app))]
    terminal = server_items("term") + day_log("") + [
        ("Events log", lambda: app.show_log("evnt")), None,
        edit("Allowed RLogin addresses", cfg.ctrl / "rlogin.cfg"),
        ("Sysop not available for chat" if available else "Sysop available for chat",
         lambda: app.attempt(lambda: control.set_sysop_available(cfg, not available)))]
    mail = server_items("mail") + [
        view("Spam log", cfg.logs / "spam.log"), None,
        edit("Aliases", cfg.ctrl / "alias.cfg"), edit("Domains", cfg.ctrl / "domains.cfg"),
        edit("Spam bait addresses", cfg.ctrl / "spambait.cfg"), edit("Spam blocks", cfg.ctrl / "spamblock.cfg"),
        edit("Spam block exemptions", cfg.ctrl / "spamblock_exempt.cfg"),
        edit("Allowed relays", cfg.ctrl / "relay.cfg"),
        edit("DNS blacklists", cfg.ctrl / "dns_blacklist.cfg"),
        edit("DNS blacklist exemptions", cfg.ctrl / "dnsbl_exempt.cfg"),
        edit("External mail processing", cfg.ctrl / "mailproc.ini")]
    ftp = server_items("ftp") + [
        edit("Login message", cfg.text / "ftplogin.txt"), edit("Failed login message", cfg.text / "ftpbadlogin.txt"),
        edit("Welcome message", cfg.text / "ftphello.txt"), edit("Goodbye message", cfg.text / "ftpbye.txt"),
        edit("File aliases", cfg.ctrl / "ftpalias.cfg")]
    web = server_items("web") + [
        edit("MIME types", cfg.ctrl / "mime_types.ini"), edit("CGI environment", cfg.ctrl / "cgi_env.ini"),
        edit("Handlers", cfg.ctrl / "web_handler.ini"), edit("Aliases", cfg.ctrl / "web_alias.ini")]
    services = server_items("srvc") + [edit("services.ini", cfg.ctrl / "services.ini")]
    fido = [program("Configuration (echocfg)", "echocfg"),
            edit("sbbsecho.ini", cfg.ctrl / "sbbsecho.ini"), edit("Areas (areas.bbs)", cfg.data / "areas.bbs"), None,
            ("Poll uplinks now", poll_fido), None,
            view("SBBSecho log", cfg.logs / "sbbsecho.log"), view("BinkP statistics", cfg.data / "binkstats.ini"),
            view("EchoMail statistics", cfg.data / "echostats.ini"), view("Unknown areas", cfg.data / "badareas.lst")]
    screens = [(f"{name:14} F{number}", lambda name=name: app.show(name))
               for number, name in enumerate(app.screen_names, 2)]
    look = screens + [None, view("Error log", cfg.logs / "error.log"), view("Hack log", cfg.logs / "hack.log"),
                      view("Guru chat log", cfg.logs / "guru.log"), None, ("Help", app.help)]
    return [("BBS", bbs), ("Users", users), ("Terminal", terminal), ("Mail", mail), ("FTP", ftp),
            ("Web", web), ("Services", services), ("FidoNet", fido), ("View", look)]
