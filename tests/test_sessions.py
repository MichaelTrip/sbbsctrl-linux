"""Terminal filter, spy and chat, with an imitated BBS on the other side."""
import os
import socket

import pytest

import fakebbs
from sbbsctrl import chat, spy
from sbbsctrl.data import nodes
from sbbsctrl.data.config import Config
from sbbsctrl.terminal import Terminal


@pytest.fixture
def cfg(tmp_path):
    return Config(fakebbs.build(tmp_path) / "ctrl")


def test_terminal_ansi_bbs():
    t = Terminal()
    t.feed("junk\x1b[5;5Hx\x1b[2JA")                 # 2J moves the cursor to the top left
    assert t.screen.display[0].startswith("A ")
    t.feed("\x1b[1;3H\x1b[sB\x1b[10;10H\x1b[uC")        # s/u: save cursor
    assert t.screen.display[0].startswith("A C")
    t.feed("\x0cclean")
    assert t.screen.display[0].startswith("clean")


def test_terminal_drops_unknown_sequences():
    t = Terminal()
    for part in ("a\x1b[?31h\x1b[=255h\x1b[<0cb", "\x1b", "[1;3", "1mc", "\x1b_SyncTERM:C;", "L;x\x1b\\d",
                 "\x1bP0;1q###\x1b\\e", "\x0e\x0fé░"):
        t.feed(part)
    assert t.screen.display[0].rstrip() == "abcdeé░"
    assert t.screen.buffer[0][2].fg == "red"


def test_terminal_survives_garbage():
    t = Terminal()
    for _ in range(50):
        t.feed(os.urandom(4000).decode("cp437"))
    for final in map(chr, range(0x40, 0x7F)):
        for params in ("", "0", "1;2;3;4", "999999", ";;", "?7", "38;5", "38;2;1"):
            t.feed(f"\x1b[{params}{final}x")


def test_spy(cfg):
    path = str(cfg.ctrl / "localspy1.sock")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(1)
    s = spy.SpySession(cfg, 1)
    bbs, _ = server.accept()
    bbs.sendall(b"\x1b[1;33mHello \xb0\xb1")
    assert s.poll() and s.terminal.screen.display[0].startswith("Hello ░▒")
    s.send(spy.encode_key("é", s.encoding))
    assert bbs.recv(10) == b"\x82"
    (cfg.node_dir(1) / "terminal.ini").write_text("cols=132\nrows=50\ntype=ANSI\nchars=UTF-8\n")
    bbs.sendall("\r\nZoë".encode()[:-1])                # half a UTF-8 sequence
    s.poll()
    bbs.sendall("ë".encode()[1:])
    s.poll()
    assert s.terminal.screen.columns == 132 and s.terminal.screen.display[1].startswith("Zoë")
    bbs.close()
    s.poll()
    assert s.closed
    s.close()


def test_spy_without_socket(cfg):
    with pytest.raises(OSError):
        spy.SpySession(cfg, 2)


def _bbs_joins(node):
    node.misc &= ~nodes.LCHAT
    node.action = nodes.ACTION_PCHT


def test_chat_both_ways(cfg):
    s = chat.ChatSession(cfg, 1)
    node = nodes.read_nodes(cfg)[0]
    assert node.misc & nodes.LCHAT
    s.poll(node)
    s.send("too early")
    assert s.state == chat.WAITING and s.sent == ""
    nodes.modify(cfg, 1, _bbs_joins)
    node = nodes.read_nodes(cfg)[0]
    s.poll(node)
    assert s.state == chat.ACTIVE
    text = (b"Hey \x89\r" * 250)[:1700]                 # longer than the 1000-byte ring
    pos = 0
    for start in range(0, len(text), 500):
        with open(cfg.node_dir(1) / "chat.dab", "r+b") as f:
            for b in text[start:start + 500]:
                f.seek(pos)
                f.write(bytes([b]))
                pos = (pos + 1) % chat.SIZE
        s.poll(node)
    assert s.received == text.decode("cp437").replace("\r", "\n")
    for ch in "Bye\r":
        s.send(ch)
    assert (cfg.node_dir(1) / "lchat.dab").read_bytes()[:5] == b"Bye\r\0"
    s.close()
    node = nodes.read_nodes(cfg)[0]
    assert node.action == nodes.ACTION_XTRN and not node.misc & nodes.LCHAT


def test_chat_ends_when_user_leaves(cfg):
    s = chat.ChatSession(cfg, 1)

    def leave(node):
        node.status, node.useron = nodes.WFC, 0
    nodes.modify(cfg, 1, leave)
    s.poll(nodes.read_nodes(cfg)[0])
    assert s.state == chat.ENDED
    s.close()
    assert not nodes.read_nodes(cfg)[0].misc & nodes.LCHAT


def test_chat_needs_a_user(cfg):
    with pytest.raises(nodes.NodeError):
        chat.ChatSession(cfg, 2)
    assert nodes.read_nodes(cfg)[1].misc == 0
