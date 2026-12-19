"""Output selection for the TV's private mpv process. Does not change default sinks."""
import json
import os
from pathlib import Path
import subprocess
import sys

from media_index import PLAYER
from config import read

HDMI = read().get("hdmi","")
BUSH = read().get("speaker","__no_preferred_device__") or "__no_preferred_device__"
PACTL = str(PLAYER/"bin/pactl")
MPV = PLAYER/"bin/mpv"
ENV = dict(os.environ, LC_ALL="C")
ERRORS = (OSError, subprocess.SubprocessError, ValueError)


def pactl(*args):
    return subprocess.check_output([PACTL,*map(str,args)],env=ENV,timeout=2,text=True)


def listing(kind):
    return json.loads(pactl("-f","json","list",kind))


def choose(sinks):
    # A connected Bluetooth output is usually SUSPENDED until it receives audio.
    bush = [s for s in sinks if s["name"].startswith(BUSH)]
    if bush:
        return next((s for s in bush if s.get("state")=="RUNNING"),bush[0])
    return next((s for s in sinks if s["name"]==HDMI),None)


def initial_output():
    try:
        target = choose(listing("sinks"))
        if target:
            return target["name"]
    except ERRORS:
        pass
    return HDMI or "@DEFAULT_SINK@"


def owned(stream):
    props = stream.get("properties",{})
    pid = props.get("application.process.id","")
    if props.get("application.process.binary") != "mpv" or not pid.isdecimal():
        return False
    proc = Path("/proc")/pid
    try:
        return (proc.joinpath("exe").readlink()==MPV and
                any(row.endswith("/living-room-tv.service") for row in
                    proc.joinpath("cgroup").read_text().splitlines()))
    except OSError:
        return False


def route(stream,target,previous,run=pactl):
    """Trim only the app stream at launch or a device change. Respect later adjustments."""
    i = stream["index"]
    dest = target["name"]
    move = stream["sink"] != target["index"]
    if previous == dest and not move:
        return dest
    levels = stream.get("volume",{})
    vol = next(iter(levels.values()),{}).get("value_percent")
    # Avoid a sudden jump when moving from the quiet TV to a full-volume speaker.
    if dest.startswith(BUSH) and vol not in (None,"68%","0%") and int(vol.rstrip("%"))>68:
        run("set-sink-input-volume",i,"68%")
    if move:
        run("move-sink-input",i,dest)
    if dest==HDMI and vol=="68%" and (previous or not move):
        run("set-sink-input-volume",i,"100%")
    return dest


def reconcile(previous):
    streams = [s for s in listing("sink-inputs") if owned(s)]
    target = choose(listing("sinks")) if streams else None
    current = {}
    if target:
        for s in streams:
            key = (s["properties"]["application.process.id"],s["index"])
            current[key] = route(s,target,previous.get(key))
    return current


def watch():
    subscription = subprocess.Popen([PACTL,"subscribe"],stdout=subprocess.PIPE,text=True,env=ENV)
    previous = {}
    def refresh():
        nonlocal previous
        try:
            previous = reconcile(previous)
        except ERRORS as exc:
            print("Audio device changed during routing:",type(exc).__name__,file=sys.stderr)
    try:
        refresh()
        for line in subscription.stdout:
            if " on sink-input " in line or " on sink " in line or " on server " in line:
                refresh()
    finally:
        subscription.terminate()
        subscription.wait()
    raise SystemExit(1)  # Reconnect via systemd after a PulseAudio restart.


if __name__ == "__main__":
    watch()
