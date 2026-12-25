#!/bin/sh
# /usr/local/bin/sbbsctrl - runs the panel as user sbbs
: "${SBBSCTRL:=/sbbs/ctrl}"
set -- env "TERM=${TERM:-linux}" LANG=C.UTF-8 LC_ALL=C.UTF-8 "EDITOR=${EDITOR:-nano}" \
	"SBBSCTRL=$SBBSCTRL" SBBSEXEC=/sbbs/exec PYTHONPATH=/opt/sbbsctrl/src \
	/usr/bin/python3 -P -m sbbsctrl "$@"
[ "$(id -un)" = sbbs ] && exec "$@"
exec sudo -H -u sbbs "$@"
