"""Playback prompts shared by the native and portable players."""
import hashlib
import json
from pathlib import Path
import time

VERSION=1

def identity(path):
    stat=path.stat()
    return hashlib.sha256(f"{VERSION}-{path.name}-{stat.st_size}-{stat.st_mtime_ns}".encode()).hexdigest()[:32]



class Prompts:
    def __init__(self,path,cache):
        self.path=cache/(identity(path)+".json")
        self.next_check=0
        self.marks={}
        self.dismissed=set()

    def at(self,position,duration,has_next):
        if time.monotonic()>=self.next_check:
            self.next_check=time.monotonic()+15
            try:
                data=json.loads(self.path.read_text())
                if isinstance(data,dict):self.marks=data
            except (OSError,ValueError):
                pass
        try:
            a,b=self.marks.get("intro",[0,0])
            if 0<=a<=position<b-0.4 and 8<=b-a<=180 and b<duration and "intro" not in self.dismissed:
                return ("intro","Skip intro",b)
            when=self.marks.get("credits",duration)
            if has_next and duration*.65<when<=position<duration and "next" not in self.dismissed:
                return ("next","Next episode",None)
        except (TypeError,ValueError):
            pass
        return None
