import datetime
import json
import os
import struct
import subprocess
import sys

import pytest

import fakebbs
from sbbsctrl.data import control, events, hacklog, ini, journal, mqtt, nodes, ports, stats
from sbbsctrl.data.config import Config


@pytest.fixture
def cfg(tmp_path):
    return Config(fakebbs.build(tmp_path) / "ctrl")


# --- ini and config ---

def test_ini_quirks():
    i = ini.Ini("a=1\n; x=2\n[S] note\n\tKey = v=w \n[s]\nkey=second\n[T]\nempty=\n")
    assert i.get("", "A") == "1"
    assert i.get("s", "key") == "v=w"
    assert i.get("T", "empty", "std") == "std"
    assert i.names == ["S", "T"]


def test_replace_section_keeps_the_rest():
    text = "name=X\n[mqtt]\nenabled=false\npassword=old\n[dir]\ndata=../data/\n"
    new = ini.replace_section(text, "mqtt", {"enabled": "true"})
    assert "old" not in new and "data=../data/" in new and "name=X" in new
    assert ini.Ini(new).getbool("mqtt", "enabled")
    assert ini.replace_section(new, "mqtt", {"enabled": "true"}) == new


def test_config(cfg):
    assert cfg.name == "TestBBS" and len(cfg.node_dirs) == 4
    assert cfg.node_dir(4).is_dir() and cfg.data.is_dir()


# --- nodes ---

def test_read_nodes(cfg):
    n = nodes.read_nodes(cfg)
    assert [x.status for x in n] == [nodes.INUSE, nodes.WFC, nodes.OFFLINE, nodes.QUIET]
    assert nodes.describe(cfg, n[0]) == "Sysop: running LORD"
    assert nodes.describe(cfg, n[3]) == "Zoë: reading messages"
    assert (n[0].connection_text, n[3].connection_text, n[2].errors) == ("telnet", "ssh", 2)


def test_modify_touches_only_one_record(cfg):
    before = (cfg.ctrl / "node.dab").read_bytes()
    nodes.toggle(cfg, 2, nodes.LOCK)
    after = (cfg.ctrl / "node.dab").read_bytes()
    assert after[:15] == before[:15] and after[30:] == before[30:]
    assert nodes.read_nodes(cfg)[1].misc == nodes.LOCK


def test_down_like_umonitor(cfg):
    for number in (1, 2, 3):
        nodes.toggle_down(cfg, number)
    n = nodes.read_nodes(cfg)
    assert n[0].misc & nodes.DOWN and n[0].status == nodes.INUSE
    assert n[1].status == nodes.OFFLINE
    assert n[2].status == nodes.WFC


def test_lock_is_per_record(cfg):
    """Another process holds node 1: node 1 refuses, node 2 is fine."""
    code = ("import fcntl,struct,sys,os\nf=os.open(sys.argv[1],os.O_RDWR)\n"
            "fcntl.fcntl(f,37,struct.pack('hhqqi4x',fcntl.F_WRLCK,0,0,15,0))\n"
            "print('ok',flush=True)\nsys.stdin.read()")
    p = subprocess.Popen([sys.executable, "-c", code, cfg.ctrl / "node.dab"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdout.readline()
    with pytest.raises(nodes.NodeError):
        nodes.modify(cfg, 1, lambda n: None, attempts=2, delay=0.01)
    nodes.toggle(cfg, 2, nodes.LOCK)
    p.communicate()
    nodes.modify(cfg, 1, lambda n: None, attempts=2, delay=0.01)


def test_missing_and_short_node_file(cfg):
    with pytest.raises(nodes.NodeError):
        nodes.toggle(cfg, 9, nodes.LOCK)
    os.unlink(cfg.ctrl / "node.dab")
    assert nodes.read_nodes(cfg) == []


# --- mqtt ---

def test_mqtt_messages():
    m = mqtt.MqttState()
    base = "sbbs/TESTBBS/host/bbs/server/web"
    m.handle(base, b"ready\t1/100 clients\t3 served\t")
    m.handle(base + "/client", b"1 total\t100 max")
    m.handle(base + "/served", b"3")
    m.handle(base + "/client/list",
             "20261225T151819+01:00\tHTTP\t0\t<unknown>\t192.0.2.1\t<no name>\t5000\t71\n"
             "20261225T151900+01:00\tHTTPS\t2\tZoë\t2001:db8::1\thost\t5001\t72".encode())
    s = m.servers["web"]
    assert (s.state, s.clients, s.max_clients, s.served) == ("ready", 1, 100, 3)
    assert [c.user for c in s.client_list] == ["<unknown>", "Zoë"]
    assert s.client_list[0].since == datetime.datetime(2026, 12, 25, 15, 18, 19)
    m.handle(base + "/version", b"Synchronet Web Server 3.21e  Compiled HEAD/d2a6dcb271")
    assert s.version == "3.21e"
    m.handle(base + "/client/list", b"")
    assert s.client_list == []
    m.handle(base, b"DISCONNECTED")
    assert s.state == "DISCONNECTED" and s.clients == 0


def test_mqtt_login_fail_once():
    m = mqtt.MqttState()
    for _ in range(2):         # a retained message arrives again after reconnecting
        m.handle("sbbs/A/action/login_fail/ssh", b"20261225T150000+01:00\troot\t192.0.2.9\thost")
    assert len(m.login_fails) == 1 and m.login_fails[0].user == "root"
    m.handle("sbbs/A/action/login_fail/ssh", b"broken")
    m.handle("something/else/entirely", b"\xff")


# --- ports ---

def test_ports(cfg):
    (cfg.ctrl / "sbbs.ini").write_text("[BBS]\tTerminal\nTelnetPort = 2323\n[Mail]\n[Web]\nPort=\n")
    (cfg.ctrl / "services.ini").write_text("[IRC]\nPort=6667\n[Off]\nPort=99\nEnabled=false\n[X]\nPort=79\nOptions=UDP\n")
    assert ports.server_ports(cfg) == {"term": {2323}, "mail": {25}, "ftp": {21}, "web": {80}, "srvc": {6667}}
    text = ("  sl  local_address rem_address   st\n   0: 00000000:0017 00000000:0000 0A 0 0\n"
            "   1: 0100007F:075B 0100007F:1234 01 0 0\n")
    assert ports.parse_listening(text) == {23}


# --- journal ---

def _record(message, **extra):
    return json.dumps({"__REALTIME_TIMESTAMP": "1798208299979511", "PRIORITY": "4",
                       "SYSLOG_IDENTIFIER": "synchronet", "MESSAGE": message, **extra})


def test_journal_lines():
    line = journal.parse(_record("ftp  0012 <x> test"))
    assert (line.source, line.level, line.text) == ("ftp", 4, "0012 <x> test")
    assert journal.parse(_record("Started x", SYSLOG_IDENTIFIER="systemd")).source == ""
    assert journal.parse(_record([116, 101, 114, 109, 32, 0x81])).text == "ü"
    assert journal.parse("not json") is None and journal.parse("[]") is None
    assert journal.parse(_record(None)).text == ""


def test_journal_command_matches_sudoers():
    rules = open(os.path.join(os.path.dirname(__file__), "../deploy/sudoers-sbbsctrl")).read()
    assert " ".join(journal.COMMAND[2:]) in rules
    for action in control.SERVICE_ACTIONS:
        assert f"/usr/bin/systemctl {action} sbbs" in rules


# --- statistics ---

def test_stats(cfg):
    s = stats.read_stats(cfg)
    assert (s.today.logons, s.today.dlb, s.today.ulb, s.total.logons) == (3, 261933, 2048, 1936)
    history = stats.read_history(cfg)
    assert [d.day for d, _ in history] == [25, 24]
    assert (history[0][1].logons, history[0][1].dlb, history[0][1].posts) == (2, 257247, 1)


def test_legacy_stats(cfg):
    os.unlink(cfg.ctrl / "dsts.ini")
    (cfg.ctrl / "dsts.dab").write_bytes(struct.pack("<12IH2x", 1798200000, 100, 5, 999, 60, 1, 2, 3, 4, 6, 7, 8, 9))
    s = stats.read_stats(cfg)
    assert (s.total.logons, s.today.logons, s.today.posts, s.today.nusers) == (100, 5, 6, 9)


# --- events ---

def test_events(cfg):
    e = {x.code: x for x in events.read_events(cfg)}
    assert list(e) == ["FIDOIN", "MSGMAINT", "DYNDNS", "VERT"]
    assert e["FIDOIN"].last == datetime.datetime(2026, 12, 25, 15, 13, 9)
    assert e["DYNDNS"].last is None and not e["DYNDNS"].enabled
    assert e["MSGMAINT"].schedule == "at 05:00, Sun"
    assert e["VERT"].kind == "hub" and e["VERT"].schedule == "every 60 min"
    assert events.schedule_text(0, 0, 0) == "on demand only"
    events.run_now(cfg, e["VERT"])
    events.run_now(cfg, e["FIDOIN"])
    assert (cfg.data / "qnet/VERT.now").exists() and (cfg.data / "FIDOIN.now").exists()
    assert {x.code for x in events.read_events(cfg) if x.pending} == {"VERT", "FIDOIN"}


def test_events_legacy_times(cfg):
    os.unlink(cfg.ctrl / "time.ini")
    (cfg.ctrl / "time.dab").write_bytes(struct.pack("<3I", 1798200000, 0, 0xFFFFFFFF))
    e = events.read_events(cfg)
    assert e[0].last == datetime.datetime.fromtimestamp(1798200000)
    assert e[1].last is None and e[2].last is None and e[3].last is None


# --- control ---

def test_semaphores(cfg):
    control.pause(cfg, "srvc")
    assert (cfg.ctrl / "pause.services").exists() and control.is_paused(cfg, "srvc")
    assert not control.is_paused(cfg, "web")
    control.resume(cfg, "srvc")
    control.resume(cfg, "srvc")
    assert not control.is_paused(cfg, "srvc")
    control.recycle(cfg, "ftp")
    control.recycle(cfg)
    control.clear_failed_logins(cfg)
    assert all((cfg.ctrl / n).exists() for n in ("recycle.ftp", "recycle", "clear"))
    control.set_sysop_available(cfg, True)
    assert control.sysop_available(cfg)
    control.set_sysop_available(cfg, False)
    assert not control.sysop_available(cfg)


def test_service_status(monkeypatch, tmp_path):
    fake = tmp_path / "systemctl"
    fake.write_text("#!/bin/sh\nprintf 'ActiveState=active\\nActiveEnterTimestamp=@1798200000\\n'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("SBBSCTRL_SYSTEMCTL", str(fake))
    s = control.read_service()
    assert s.active and s.since == datetime.datetime.fromtimestamp(1798200000)
    monkeypatch.setenv("SBBSCTRL_SYSTEMCTL", "/does/not/exist")
    assert not control.read_service().active


def test_hacklog(cfg):
    h = hacklog.read_hacklog(cfg)
    assert [x.user for x in h] == ["root", "Shell"]
    assert h[0].addr == "198.51.100.8" and h[0].details == "Details: PORT abuse"
