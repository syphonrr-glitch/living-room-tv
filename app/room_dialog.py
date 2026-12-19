"""Shared TV picker. Web views only receive choices from the current page."""
import getpass
import json
import os
from pathlib import Path
import config


class Picker:
    def __init__(self,js,cameras):
        self.js=js
        self.cameras=cameras
        self.choices=[]

    def locations(self):
        home=Path.home()
        choices=[home,home/"Pictures",home/"Downloads",config.root()]
        if os.name=="nt":
            import ctypes
            mask=ctypes.windll.kernel32.GetLogicalDrives()
            # Probing a disconnected network drive can freeze a TV session.
            drives=[Path(chr(65+i)+":/") for i in range(26) if mask & (1<<i)]
            return list(dict.fromkeys([*choices,*drives]))
        else:
            for mount in (Path("/media")/getpass.getuser(),Path("/run/media")/getpass.getuser(),Path("/mnt")):
                try:choices.extend(d for d in mount.iterdir() if d.is_dir())
                except OSError:pass
        return list(dict.fromkeys(x for x in choices if x.is_dir()))

    def add(self,label,action,value=None,detail=""):
        self.choices.append((label,action,value,detail))

    def show(self,path=None,page=0):
        self.choices=[]
        title={"image":"Choose a photo","library":"Media folder","card":"Capture device"}[self.kind]
        subtitle="Locations"
        if self.kind=="card":
            subtitle="Select a video input"
            for device in ["Auto",*self.cameras()]:
                self.add(device,"capture",device,"Selected" if device==config.ui()["capture"] else "")
        elif path is None:
            for folder in self.locations():
                self.add(str(folder),"browse",folder,"Open")
        else:
            subtitle=str(path)
            if self.kind=="library":self.add("Use this folder","library",path,"Select")
            self.add("All locations","browse")
            if path!=path.parent:self.add("Parent folder","browse",path.parent,"Up")
            entries=[]
            for f in path.iterdir():
                if f.name.startswith(".") or f.is_symlink():continue
                if f.is_dir():entries.append((0,f))
                elif self.kind=="image" and f.suffix.lower() in (".jpg",".jpeg",".png",".webp") and f.is_file():
                    entries.append((1,f))
            entries.sort(key=lambda x:(x[0],x[1].name.casefold()))
            if page:self.add("Previous page","page",(path,page-1))
            for photo,f in entries[page*60:(page+1)*60]:
                self.add(f.name,"image" if photo else "browse",f,"Use photo" if photo else "Open")
            if len(entries)>(page+1)*60:self.add("More files","page",(path,page+1))
        self.js("Room.picker("+json.dumps([title,subtitle,[(k,v) for k,_,_,v in self.choices]])+")")

    def handle(self,command):
        _,kind,*args=command.split(":",2)
        if kind=="name" and args:
            config.update("name",args[0])
            self.js("Room.saved('name')")
        elif kind in ("image","library","card"):
            self.kind=kind
            self.show()
        elif kind=="pick" and args and args[0].isdecimal() and int(args[0])<len(self.choices):
            _,action,value,_=self.choices[int(args[0])]
            if action=="browse":self.show(value)
            elif action=="page":self.show(*value)
            else:
                if action=="image":config.wallpaper(value)
                else:config.update(action,value)
                self.choices=[]
                self.js("Room.saved("+json.dumps(action)+")")
        else:return False
        return True
