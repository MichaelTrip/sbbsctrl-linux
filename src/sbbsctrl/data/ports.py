"""Is a server really listening? Fallback for when MQTT has no usable status.

After a broker restart, Synchronet does not report the status of a server
until it next changes; until then it reads "DISCONNECTED".
"""
from .ini import Ini

# server: (section in sbbs.ini, key, default port)
_PORTS = {"term": ("BBS", "TelnetPort", 23), "mail": ("Mail", "SMTPPort", 25),
          "ftp": ("FTP", "Port", 21), "web": ("Web", "Port", 80)}


def server_ports(cfg):
    """Per server the ports of which at least one must be listening."""
    ini = Ini.load(cfg.ctrl / "sbbs.ini")
    ports = {key: {ini.getint(section, name, default)} for key, (section, name, default) in _PORTS.items()}
    services = Ini.load(cfg.ctrl / "services.ini")
    ports["srvc"] = {services.getint(name, "Port") for name in services.names
                     if services.getbool(name, "Enabled", True)
                     and "udp" not in services.get(name, "Options").lower()} - {0}
    return ports


def parse_listening(text):
    """Listening ports from the contents of /proc/net/tcp or tcp6."""
    result = set()
    for line in text.splitlines()[1:]:
        f = line.split()
        if len(f) > 3 and f[3] == "0A":
            result.add(int(f[1].rpartition(":")[2], 16))
    return result


def listening():
    result = set()
    for name in ("tcp", "tcp6"):
        try:
            with open(f"/proc/net/{name}") as f:
                result |= parse_listening(f.read())
        except OSError:
            pass
    return result
