"""Base for the screens."""
from ..ui import ListView


class Screen:
    title = ""
    keys = ""              # short help line at the bottom of the box

    def __init__(self, app):
        self.app = app
        self.view = ListView()

    def draw(self, canvas):
        raise NotImplementedError

    def key(self, key):
        """True if the key was handled."""
        return False

    def refresh(self):
        """Called every second while the screen is visible."""


def duration(seconds):
    seconds = max(0, int(seconds))
    if seconds >= 86400:
        return f"{seconds // 86400}d{seconds % 86400 // 3600:02d}u"
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def moment(when):
    return when.strftime("%Y-%m-%d %H:%M:%S") if when else "never"
