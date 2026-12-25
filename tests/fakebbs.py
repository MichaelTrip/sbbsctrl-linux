"""An imitation /sbbs directory. Also useful to look at the panel without a BBS:
    python tests/fakebbs.py /tmp/fake && SBBSCTRL=/tmp/fake/ctrl sbbsctrl
"""
import struct
import sys
import time
from pathlib import Path

NODE = struct.Struct("<BBBHHHHI")


def build(root):
    root = Path(root)
    for d in ("ctrl", "data/user", "data/qnet", "data/logs", "data/msgs", "exec", "text/menu",
              "node1", "node2", "node3", "node4"):
        (root / d).mkdir(parents=True, exist_ok=True)
    ctrl = root / "ctrl"
    (ctrl / "main.ini").write_text(
        "name=TestBBS\noperator=Sysop\n[dir]\ndata=../data/\nexec=../exec/\nlogs=../data/\n"
        "[node_dir]\n1=../node1/\n2=../node2/\n3=../node3/\n4=..\\node4\\\n[mqtt]\nenabled=false\n")
    (ctrl / "node.dab").write_bytes(
        NODE.pack(3, 0, 8, 1, 0xFFFF, 0x10, 5, 0) + NODE.pack(0, 0, 0, 0, 0, 0, 0, 0)
        + NODE.pack(5, 2, 0, 0, 0, 2, 0, 0) + NODE.pack(4, 0, 1, 2, 0xFFFD, 0, 0, 0))
    (root / "data/user/name.dat").write_bytes(b"".join(
        n.encode("cp437").ljust(25, b"\x03") + b"\r\n" for n in ("Sysop", "Zoë", "")))
    (root / "node1/client.ini").write_text(f"addr=192.0.2.10\nhost=caller.example\nprot=Telnet\ntime={int(time.time()) - 65}\n")
    (root / "node1/status.ini").write_text("xtrn=LORD\n")
    (root / "node1/terminal.ini").write_text("cols=80\nrows=24\ntype=ANSI\nchars=CP437\n")
    (ctrl / "dsts.ini").write_text(
        "Date=Dec 25 2026\nLastWrite=x\n\n[Today]\n\tLogons=3\n\tTimeon=42\n\tDnloads=4\n\tDnloadB=261933\n\tUploadB=2K\n"
        "\n[Total]\n\tLogons=1936\n\tTimeon=286425394\n")
    pad = "\t" * 40 + "\n"
    (ctrl / "csts.tab").write_text(
        "Date\tLogons\tTimeon\tUploads\tUploadB\tDnloads\tDnloadB\tPosts\tEmail\tFeedback\tNewUsers\t" + pad
        + "20261224\t0\t3\t0\t0\t0\t0\t0\t0\t0\t0\t" + pad + "20261225\t2\t5\t0\t0\t3\t257247\t1\t0\t0\t0\t" + pad)
    (ctrl / "xtrn.ini").write_text(
        "[event:FIDOIN]\ndays=255\ntime=0\nnode_num=1\nsettings=16384\nfreq=0\n"
        "[event:MSGMAINT]\ndays=129\ntime=300\nnode_num=1\nsettings=0\nfreq=0\n"
        "[event:DYNDNS]\ndays=255\ntime=0\nnode_num=1\nsettings=8\nfreq=30\n")
    (ctrl / "msgs.ini").write_text("[qhubsub:VERT:2002]\nsub=DOVE-ADS\n[qhub:VERT]\ntime=0\nfreq=60\ndays=255\nnode_num=1\n")
    (ctrl / "time.ini").write_text(
        "[Events]\nfidoin   =Dec 25 2026 15:13:09\nmsgmaint =Dec 20 2026 05:00:44\ndyndns   =Never\n"
        "[QWK_NetworkHubs]\nVERT    =Dec 25 2026 15:11:31\n")
    (root / "data/hack.log").write_bytes(
        b"SUSPECTED Raw LOGIN HACK ATTEMPT for user 'Shell' on Sun Dec 20 2026 05:42:41\r\n"
        b"Using port 18628 at <no name> [198.51.100.7]\r\n\r\n"
        b"SUSPECTED FTP HACK ATTEMPT for user 'root' on Sun Dec 20 2026 06:00:00\r\n"
        b"Using port 2 at x.example [198.51.100.8]\r\nDetails: PORT abuse\r\n\r\n")
    return root


if __name__ == "__main__":
    print(build(sys.argv[1]) / "ctrl")
