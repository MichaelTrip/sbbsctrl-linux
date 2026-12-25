#!/usr/bin/env bash
# install.sh - installs sbbsctrl on the BBS server. Run as root; safe to repeat.
# Does NOT restart sbbs; the script says at the end whether that is needed.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this as root (sudo)."; exit 1; }
SRC=$(cd "$(dirname "$0")/.." && pwd)
CTRL=${SBBSCTRL:-/sbbs/ctrl}
[ -f "$CTRL/main.ini" ] || { echo "$CTRL/main.ini not found"; exit 1; }

echo "== Packages"
need=()
for p in mosquitto python3-paho-mqtt python3-pyte less nano; do
	[ "$(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null || true)" = installed ] || need+=("$p")
done
if [ ${#need[@]} -gt 0 ]; then
	apt-get update -qq
	DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${need[@]}"
fi

echo "== Program"
rm -rf /opt/sbbsctrl.new
install -d /opt/sbbsctrl.new
cp -r "$SRC/src" "$SRC/js" /opt/sbbsctrl.new/
find /opt/sbbsctrl.new -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root /opt/sbbsctrl.new
chmod -R u=rwX,go=rX /opt/sbbsctrl.new
rm -rf /opt/sbbsctrl
mv /opt/sbbsctrl.new /opt/sbbsctrl
python3 -m compileall -q /opt/sbbsctrl/src
install -m 755 "$SRC/deploy/sbbsctrl.sh" /usr/local/bin/sbbsctrl

echo "== Permissions (sudo)"
visudo -cqf "$SRC/deploy/sudoers-sbbsctrl"
install -m 440 "$SRC/deploy/sudoers-sbbsctrl" /etc/sudoers.d/sbbsctrl

echo "== MQTT"
# Writes [mqtt] to main.ini (an existing password is kept) and Mosquitto's password file.
umask 077
changed=$(PYTHONPATH=/opt/sbbsctrl/src python3 -P - "$CTRL/main.ini" /etc/mosquitto/sbbs.passwd.new <<'PY'
import os, secrets, sys
from sbbsctrl.data.ini import Ini, replace_section
path, passwd = sys.argv[1:]
with open(path, "rb") as f:
    old = f.read()
text = old.decode("latin-1")
password = Ini(text).get("mqtt", "password") or secrets.token_urlsafe(24)
values = dict(Ini(text).section("mqtt"))
values.update(enabled="true", verbose="true", broker_addr="127.0.0.1", broker_port="1883",
              username="sbbs", password=password)
new = old if values == Ini(text).section("mqtt") else replace_section(text, "mqtt", values).encode("latin-1")
st = os.stat(path)
if new != old:
    backup = path + ".before-sbbsctrl"
    if not os.path.exists(backup):
        with open(backup, "wb") as f:
            f.write(old)
        os.chown(backup, st.st_uid, st.st_gid)
    with open(path + ".new", "wb") as f:
        f.write(new)
    os.chown(path + ".new", st.st_uid, st.st_gid)
    os.replace(path + ".new", path)
os.chmod(path, 0o640)          # contains passwords; not world-readable
with open(passwd, "w") as f:
    f.write(f"sbbs:{password}\n")
print("yes" if new != old else "no")
PY
)
mosquitto_passwd -U /etc/mosquitto/sbbs.passwd.new
chown mosquitto:mosquitto /etc/mosquitto/sbbs.passwd.new
chmod 600 /etc/mosquitto/sbbs.passwd.new
mv /etc/mosquitto/sbbs.passwd.new /etc/mosquitto/sbbs.passwd
umask 022
broker=reload        # a restart drops the connection with the BBS; only do it when necessary
if ! cmp -s "$SRC/deploy/mosquitto-sbbs.conf" /etc/mosquitto/conf.d/sbbs.conf; then
	install -m 644 "$SRC/deploy/mosquitto-sbbs.conf" /etc/mosquitto/conf.d/sbbs.conf
	broker=restart
fi
install -d /etc/systemd/system/sbbs.service.d
install -m 644 "$SRC/deploy/sbbs-mqtt.conf" /etc/systemd/system/sbbs.service.d/mqtt.conf
systemctl daemon-reload
systemctl enable -q mosquitto
if [ $broker = restart ] || ! systemctl is-active -q mosquitto; then
	systemctl restart mosquitto
else
	systemctl reload mosquitto
fi
systemctl is-active -q mosquitto || { echo "Mosquitto does not start; see: journalctl -u mosquitto"; exit 1; }
if ss -Hltn 'sport = :1883' | awk '{print $4}' | grep -vqE '^(127\.0\.0\.1|\[::1\]):'; then
	echo "WARNING: port 1883 is not listening on localhost only!"; exit 1
fi

echo "== Done. Start the panel with: sbbsctrl"
if [ "$changed" = yes ]; then
	echo "main.ini has changed: restart the BBS once nobody is online (sudo systemctl restart sbbs)."
fi
