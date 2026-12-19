"""Only fixed TV actions and validated values can cross the local page bridge."""
import re

from config import THEMES, ACCENTS
from playback import SITES
from browsers import BROWSERS,OPTIONS

NAVIGATION={"Up":"up","Down":"down","Right":"right","Left":"left",
            "Return":"select","KP_Enter":"select","Escape":"back"}

ACTIONS=frozenset({
    *("room:browser:"+key for key in OPTIONS),
    *("room:use-browser:"+key for key in (*BROWSERS,"ask")),
    "room:cancel-browser",
    *SITES,"media","capture","ym:auto","ym:exit",
    "room:toggle:clock","room:toggle:compact","room:toggle:shelf",
    "room:image","room:library","room:index","room:card",
    "room:remote","room:cec","room:diagnose",
    *("room:theme:"+item for item in THEMES),
    *("room:accent:"+item for item in ACCENTS),
    *("recent-"+str(i) for i in range(6))
})


def valid_action(value):
    if not isinstance(value,str) or len(value)>100:
        return False
    if value in ACTIONS:
        return True
    if value.startswith("room:name:"):
        name=value[10:]
        return len(name)<=30 and all(c.isprintable() for c in name)
    return re.fullmatch(r"room:pick:[0-9]{1,3}|ym:(play|restart):(?:local[a-f0-9]{14}|sp|st|videos)-[0-9]{1,4}-[0-9]{1,16}",value) is not None
