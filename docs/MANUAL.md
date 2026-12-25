# sbbsctrl for Linux: manual

For the sysop. Installing and updating is covered in the [README](../README.md).

1. [Starting and quitting](#1-starting-and-quitting)
2. [The screen](#2-the-screen)
3. [Dashboard (F2)](#3-dashboard-f2)
4. [Nodes (F3)](#4-nodes-f3)
5. [Message, chat and spy](#5-message-chat-and-spy)
6. [Logs (F4)](#6-logs-f4)
7. [Clients (F5)](#7-clients-f5)
8. [Events (F6)](#8-events-f6)
9. [Statistics (F7)](#9-statistics-f7)
10. [Security (F8)](#10-security-f8)
11. [The menu (F9)](#11-the-menu-f9)
12. [Starting, stopping and restarting the BBS](#12-starting-stopping-and-restarting-the-bbs)
13. [Troubleshooting](#13-troubleshooting)

## 1. Starting and quitting

Log in to the server over SSH and type:

    sbbsctrl

Or in one go from your own computer:

    ssh -t -p <port> <user>@<server> sbbsctrl

The `-t` is required, otherwise there is no real terminal. You need sudo rights: the panel runs itself as user
`sbbs`. The window must be at least 80x24; from 120 columns the dashboard shows more side by side. You can resize the
window at any time.

Quit with **F10**, **Q** or **Ctrl-C**. The BBS simply keeps running.

To use an editor other than `nano`:

    EDITOR=vi sbbsctrl

## 2. The screen

- **Top line:** the menus, with the name and state of the BBS and the clock on the right. At 80 columns only the clock
  is shown. If that part is red, the BBS is not running.
- **Bottom line:** the function keys. Short messages appear here too.

| Key | Alternative | Screen |
|---|---|---|
| F1 | 1 | Help |
| F2 | 2 | Dashboard |
| F3 | 3 | Nodes |
| F4 | 4 | Logs |
| F5 | 5 | Clients |
| F6 | 6 | Events |
| F7 | 7 | Statistics |
| F8 | 8 | Security |
| F9 | 9 | Menu |
| F10 | 0 or Q | Quit |

Use the digits if your terminal keeps the function keys to itself; F10 is notorious for that.

**In lists** you can use the arrows, PgUp, PgDn, Home and End. **In questions** press Y or N, or use the arrows and
Enter. No is always the default and Esc cancels.

Colors: green is running or in use, yellow needs attention, red is an error or stopped.

## 3. Dashboard (F2)

Shows the five servers, the nodes, today's figures and the latest log lines.

| Status | Meaning |
|---|---|
| running | The server accepts connections |
| pausing... / paused | No new connections are accepted |
| pause pending | Pause is on, but without MQTT there is no telling whether the server has got that far |
| starting / reloading / stopping | Temporary state |
| not listening | The server has not reported anything and its port is closed |
| stopped / crashed | The entire BBS is not running |

*Served* and *Errors* count from the last start of the BBS. A dash means there is no data.

Select a server with the arrows and press:

- **P** to pause or resume. Existing connections carry on as usual. The pause stays in effect, even after a restart of
  the BBS, until you resume.
- **R** for a recycle: the server reloads its configuration as soon as it has no more connections.

## 4. Nodes (F3)

Select a node with the arrows. The bottom part shows the user, the address and how long they have been connected.

| Key | Action |
|---|---|
| L | Lock or unlock: only sysops can log in |
| I | Interrupt: drop the connection (asks for confirmation) |
| D | Down: an idle node goes offline right away, a busy one after logoff. Press D again to undo |
| R | Rerun: the node restarts after logoff |
| E | Clear the node's error counter |
| M | Send a message |
| C | Chat |
| S | Spy |

The *Flags* column shows what is switched on, for example "locked" or "going down".

## 5. Message, chat and spy

**Message (M).** Type one line and press Enter. The user sees the message the next time they reach a menu or prompt of
the BBS, so not in the middle of a door. The character `@` is replaced by `(at)`, because the BBS would otherwise read
it as a formatting code.

**Chat (C).** The panel calls the user and waits until it says "connected". That only happens once the BBS looks at the
node again, so it can take a while, especially if the user is idle or in a door. Anything you type before that is not
sent. The user's text is at the top, yours at the bottom. **Esc** hangs up; the user then returns to where they were.

**Spy (S).** You see exactly what is on the caller's screen, in doors too.

- Spying always starts without the keyboard: typing does nothing.
- **F2** takes over the keyboard; the bottom line turns red. Press F2 again to release it. The caller can still type as
  well.
- **Esc** goes back. With the keyboard taken over, Esc goes to the BBS; use **Ctrl-C** instead.
- The screen starts out empty, until something new is sent to the caller.
- Only one program at a time can spy on a node. Close `umonitor` if you get no picture.
- PETSCII sessions (Commodore) are not displayed correctly.

## 6. Logs (F4)

The log of the BBS, live. The last 1000 lines are loaded at startup.

| Key | Action |
|---|---|
| S | Next server: all, term, evnt, mail, ftp, web, srvc |
| L | Level: up to debug, info, notice, warning or error |
| / | Search: only lines containing this text |
| Space | Freeze the view or go live again |
| Up, PgUp | Scroll back; this freezes the view |
| End | Back to the end and live |
| Left, right | Scroll long lines sideways |
| Esc | Clear all filters |

Older lines are available outside the panel with `sudo journalctl -u sbbs --since yesterday`.

## 7. Clients (F5)

All connections of all servers, with protocol, user, address and duration. Green is a logged-in user. This screen
needs MQTT.

## 8. Events (F6)

All timed events and QWK hubs, with their last run and schedule. "On demand only" means that the BBS does not schedule
the event itself.

**Enter** runs the selected event after confirmation. The status becomes "pending" until the BBS picks it up, usually
within a few seconds. A disabled event cannot be run; enable it in `scfg` first.

## 9. Statistics (F7)

At the top, today and then the total for each subject. Below that the history per day, newest first. Days with logins
are bright white.

## 10. Security (F8)

- **Failed logins:** what came in while the panel was open, plus the last failed login per protocol.
- **Hack log:** the newest entries from `data/hack.log`.

**Tab** switches between the lists and **Enter** shows the full entry. **C** clears the BBS's list of failed logins.
That also lifts temporary bans, which is handy when a user has locked themselves out.

To block an address permanently, use **F9 > BBS > Edit filters > IP addresses**.

## 11. The menu (F9)

Left and right select a menu, up and down a row, Enter runs it. A letter jumps to the next row starting with it.

| Menu | Contents |
|---|---|
| BBS | Stop, start, restart, recycle all, `scfg`, `sbbs.ini`, run an event or call a QWK hub, texts, filters |
| Users | `uedit`, connected clients, failed logins |
| Terminal | Pause, recycle, log files per day, RLogin list, sysop available for chat |
| Mail | Pause, recycle, spam log, aliases, domains, spam and DNS lists |
| FTP | Pause, recycle, messages, file aliases |
| Web | Pause, recycle, MIME types, CGI, handlers, aliases |
| Services | Pause, recycle, `services.ini` |
| FidoNet | `echocfg`, `sbbsecho.ini`, areas, poll uplinks, logs and statistics |
| View | All screens, error log, hack log, guru log |

Rows ending in `...` open another program, a file or a question. An external program gets the whole screen; when you
close it, you are back in the panel.

- **Log files** open in `less`: arrows scroll, `/` searches, **q** closes.
- **Editing files** happens in `nano`: Ctrl-O saves, Ctrl-X closes. If the file does not exist, saving creates it.
  CP437 line drawing characters look odd in `nano`, but stay intact.
- Most **settings** only take effect after a recycle of the server concerned.

## 12. Starting, stopping and restarting the BBS

This is under **F9 > BBS**. All servers run in one process, so a single server cannot be stopped on its own. Pause it
instead.

If someone is still online, the confirmation shows in red how many nodes are in use. If you do not want to cut callers
off, set D (down) on every node first and wait until they are empty.

After a restart it can take **over a minute** before, for example, telnet is open again. Linux holds a port with
recently dropped connections for 60 seconds and Synchronet retries every 15 seconds. The log then shows "Address
already in use". Just wait; restarting once more only makes it take longer.

## 13. Troubleshooting

| What you see | Cause and solution |
|---|---|
| "Window too small" | Make the window at least 80x24 |
| "run this program in a terminal" | Use `ssh -t` |
| "main.ini is missing or not readable" | Wrong directory; pass the right one with `sbbsctrl --ctrl /path/to/ctrl` |
| "MQTT: broker unreachable" | `sudo systemctl restart mosquitto`. Nodes, logs, events and controls keep working meanwhile |
| "MQTT: Not authorized" | The password is no longer correct; run `deploy/install.sh` again |
| "MQTT is disabled in main.ini" | Same, and restart the BBS afterwards |
| Broker connected, but no clients or counts | The BBS was started while the broker was away; restart the BBS |
| A caller is missing from Clients | They called while the broker was away; Nodes does show them |
| A sudo error in the log screen | The rules in `/etc/sudoers.d/sbbsctrl` are missing; run `deploy/install.sh` again |
| A server stays "paused" | Does `ctrl/pause` or `ctrl/pause.<server>` still exist? Resume with P or remove the file |
| Spying does not work | Another program is already spying, or the terminal server is not running |

If the terminal keeps acting up after a failure, type `reset` and press Enter.
