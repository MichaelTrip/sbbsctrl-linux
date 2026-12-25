# sbbsctrl for Linux

A terminal control panel for [Synchronet BBS](https://www.synchro.net/), as a replacement for the Windows program
`sbbsctrl.exe`. Built for Synchronet 3.21e on Debian 13 and meant to be used over SSH, in a window of at least 80x24.

This is an independent project, not part of Synchronet.

    sbbsctrl

All screens, menus and common problems are explained in the [manual](docs/MANUAL.md).

| Key | Screen |
|---|---|
| F2 | Dashboard: servers, nodes, today, latest log lines |
| F3 | Nodes: lock, interrupt, down, rerun, message, chat, spy |
| F4 | Logs: live, with server and level filters, and search |
| F5 | Clients: all connections |
| F6 | Events and QWK hubs, with run now |
| F7 | Statistics |
| F8 | Security: failed logins and hack log |
| F9 | Menu: configuration, users, texts, filters, log files, start and stop |
| F1 / F10 | Help / quit |

The digits 1 to 9 and 0 do the same as F1 to F10. The editor is `$EDITOR`, or `nano` if that is not set.

## Requirements

- Synchronet in `/sbbs`, running as user `sbbs` under the systemd service `sbbs.service`
- Debian 13 or similar (the install script uses `apt`), with Python 3.11 or later and paho-mqtt 2.0 or later
- `sudo` rights for whoever runs the panel, which runs itself as user `sbbs`

## Installing

On the BBS server:

    git clone https://github.com/MichaelTrip/sbbsctrl-linux.git
    cd sbbsctrl-linux
    sudo deploy/install.sh

The script is safe to repeat. It installs Mosquitto (on 127.0.0.1 only, with a password), writes `[mqtt]` to
`ctrl/main.ini`, puts the program in `/opt/sbbsctrl` and gives user `sbbs` sudo rights for four exact commands. The
MQTT password is generated on the server. It is stored in `ctrl/main.ini` (mode 640) and, hashed, in Mosquitto's
password file. The original `main.ini` is kept as `main.ini.before-sbbsctrl`.
After the first installation, `sbbs` has to be restarted once.

## Updating

    cd sbbsctrl-linux
    git pull
    sudo deploy/install.sh

This does not restart the BBS.

## Where does the data come from?

- **Servers, clients, failed logins:** MQTT. If the broker is gone, the dashboard says so and the rest keeps working.
- **Nodes:** `ctrl/node.dab`, with the same per-record locking as Synchronet itself.
- **Logs:** `journalctl -u sbbs`.
- **Statistics:** `ctrl/dsts.ini` and `ctrl/csts.tab`.
- **Events:** `ctrl/xtrn.ini`, `ctrl/msgs.ini` and `ctrl/time.ini`; started through `.now` files in `data`.
- **Pause, recycle, clearing logins:** semaphore files in `ctrl`. These work without a broker too.

## Good to know

- A single server cannot be stopped on its own: all servers run in one process. It can be paused.
- After a restart it can take over a minute before, for example, telnet is listening again: Linux holds a port with
  recently dropped connections for 60 seconds and Synchronet retries every 15 seconds.
- A recycle only happens once the server has no more connections.
- Only one program at a time can spy on a node, so not together with `umonitor`.
- PETSCII sessions are not displayed correctly while spying.
- Texts with CP437 line drawing characters look odd in `nano`, but stay intact when saved.
- When Synchronet moves to 3.22 or later, compare `nodedefs.h`, `userdat.c`, `mqtt.c`, `getstats.c` and
  `umonitor/{spyon,chat}.c` with `src/sbbsctrl/data`, `spy.py` and `chat.py`.

## Development

    uv venv -p 3.13 .venv && uv pip install -p .venv -e '.[test]'
    .venv/bin/python -m pytest
    .venv/bin/python tests/fakebbs.py /tmp/fake && .venv/bin/sbbsctrl --ctrl /tmp/fake/ctrl

The last line shows the panel with made-up data, without a BBS.

## License

GNU General Public License, version 2 or (at your option) any later version. See [LICENSE](LICENSE).
