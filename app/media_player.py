"""Local-only mpv playback inside the Living Room GTK window."""
import json
import socket
import subprocess
import threading
import time

import gi
gi.require_version("GdkX11","3.0")
from gi.repository import Gdk, GdkX11, GLib, Gtk
import config
from cues import Prompts
from media_index import DATA, PLAYER, atomic, build, read_json, runtime, scan, uid

from media_audio import HDMI, initial_output
from playback_bar import PlaybackBar


from catalogue import Catalogue

class Media(Catalogue):
    def __init__(self, tv, state_file=DATA/"watch.json", muted=False):
        self.tv = tv
        self.state_file = state_file
        self.muted = muted
        self.state = read_json(state_file, {})
        self.state.setdefault("history", {})
        self.state.setdefault("autoplay", True)
        self.process = self.screen = self.channel = self.timer = None
        self.bar = None
        self.current = None
        self.files = {}
        self.items = {}
        self.shows = []
        self.version = 0
        self.error = ""

    def restore_once(self):
        # Only an explicit launcher update writes this short-lived request.
        marker = self.state_file.with_name("restart-playback.json")
        request = read_json(marker,{})
        if not request:
            return
        try:
            marker.unlink()
        except OSError:
            return
        if not self.process and 0 <= time.time()-request.get("at",0) < 90:
            self.browse(request.get("id"),request.get("paused",False))

    def browse(self, resume=None, paused=False):
        self.version += 1
        version = self.version
        self.tv.js("YourMedia.loading()")
        def index():
            try:
                files = scan()
                shows = build(files)
                GLib.idle_add(self.present, version, files, shows, resume, paused)
            except OSError:
                GLib.idle_add(self.present, version, {}, [])
        threading.Thread(target=index,daemon=True).start()

    def start(self, key, restart=False, paused=False):
        self.current = key
        row = self.items[key]
        self.duration = row["seconds"]
        self.last_save = self.position = 0
        self.incoming = b""
        self.loaded = False
        self.paused = False
        self.bar = PlaybackBar(self)
        self.ended = False
        history = self.state["history"].get(key,{})
        seek = 0 if restart or history.get("done") else int(history.get("position",0))
        try:
            path = self.files[key]
            if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(config.root()):
                raise OSError("Media disconnected")
            self.prompts = Prompts(path,DATA/"analysis")
            self.screen = Gtk.DrawingArea()
            self.screen.set_can_focus(True)
            self.tv.stack.add_named(self.screen,"your-media-player")
            self.screen.show()
            self.tv.stack.set_visible_child(self.screen)
            self.screen.grab_focus()
            xid = self.screen.get_window().get_xid()
            self.channel, child = socket.socketpair()
            with child:
                cmd = [PLAYER/"bin/mpv","--no-config","--no-terminal","--no-input-default-bindings",
                       "--no-input-cursor","--no-input-vo-keyboard","--no-osc","--no-ytdl","--no-load-scripts","--no-sub-auto",
                       "--no-audio-file-auto","--no-resume-playback","--no-save-position-on-quit",
                       "--no-osd-bar","--osd-level=0","--osd-on-seek=no",
                       "--hwdec=vaapi","--vo=gpu,x11","--gpu-context=x11egl",
                       "--ao=null" if self.muted else "--ao=pulse","--audio-channels=stereo","--audio-client-name=Your Media",
                       "--pause=yes" if paused else "--pause=no",
                       "--sid=no","--wid="+str(xid),"--start="+str(max(0,seek-2)),
                       "--input-ipc-client=fd://"+str(child.fileno()),"--",path]
                env = runtime()
                if not self.muted:
                    env["PULSE_SINK"] = initial_output()
                self.process = subprocess.Popen(cmd,pass_fds=(child.fileno(),),env=env,stdin=subprocess.DEVNULL)
            self.channel.setblocking(False)
            for i,prop in enumerate(("time-pos","duration","pause","osd-dimensions",
                                     "track-list","sid")):
                self.command("observe_property",i+1,prop)
            self.timer = GLib.timeout_add(120,self.poll)
        except OSError:
            self.error = "Could not play this video. Check the SSD connection and try again."
            self.stop()

    def command(self,*args,request_id=0):
        if self.channel:
            try:
                self.channel.sendall((json.dumps({"command":args,"request_id":request_id})+"\n").encode())
            except OSError:
                pass

    def save(self, done=False):
        if self.loaded and (done or self.position >= 3):
            self.last_save = time.monotonic()
            self.state["history"][self.current] = dict(position=int(self.position), done=done, at=time.time())
            self.persist()

    def poll(self):
        try:
            data = self.channel.recv(131072)
        except BlockingIOError:
            self.bar.tick()
            return True
        except OSError:
            data = b""
        if data:
            lines = (self.incoming+data).split(b"\n")
            self.incoming = lines.pop()
            for line in lines:
                if line:
                    self.event(json.loads(line))
            self.bar.tick()
            if self.loaded and not self.ended and not self.paused and time.monotonic()-self.last_save >= 10:
                self.save()
            return True
        self.timer = None
        if not self.ended:
            self.error = "Playback stopped. Check this file and the SSD connection."
        dest = self.items[self.current]["next"] if self.ended and self.state["autoplay"] else None
        self.stop(next_key=dest,done=self.ended)
        return False

    def event(self, event):
        if event.get("request_id")==102:
            if isinstance(event.get("data"),(int,float)):
                self.bar.level=min(100,max(0,round(event["data"])))
            return
        kind = event.get("event")
        if kind == "file-loaded":
            self.loaded = True
        elif kind == "end-file":
            self.ended = event.get("reason") == "eof" and self.loaded
        elif kind == "property-change":
            prop,val = event.get("name"),event.get("data")
            if prop == "time-pos" and val is not None:
                self.position = val
            elif prop == "osd-dimensions" and val:
                self.bar.resize(int(val["w"]),int(val["h"]))
            elif prop == "track-list":
                self.bar.has_subs=any(t["type"]=="sub" for t in val or [])
            elif prop == "sid":
                self.bar.subs=bool(val and val!="no")
            elif prop == "duration" and val:
                self.duration = val
            elif prop == "pause" and val is not None:
                if self.paused and not val:
                    self.bar.deadline=time.monotonic()+5
                self.paused = val
                if val:
                    self.save()

    def control(self, key):
        if self.process and self.bar:
            self.bar.control(key)

    def keypress(self, event):
        key = Gdk.keyval_name(event.keyval)
        action = {"Return":"select","KP_Enter":"select","space":"play","Escape":"back","BackSpace":"back",
                  "Up":"up","Down":"down","Left":"left","Right":"right","n":"next","p":"prev","s":"skip",
                  "c":"subs","plus":"louder","equal":"louder","minus":"quieter",
                  "KP_Add":"louder","KP_Subtract":"quieter","XF86AudioNext":"next","XF86AudioPrev":"prev","XF86AudioPlay":"play"}.get(key)
        if action and not (action in ("next","prev") and time.monotonic()-getattr(self,"switched",0)<0.7):
            if action in ("next","prev"):
                self.switched = time.monotonic()
            self.control(action)
        return bool(action)

    def stop(self, next_key=None, done=False, home=False):
        if home:
            self.version += 1
            self.files.clear()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.current:
            self.save(done or self.ended)
        if self.process:
            self.command("quit")
            try:
                self.process.wait(timeout=.45)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        if self.bar:
            self.bar.release()
            self.bar = None
        if self.channel:
            self.channel.close()
            self.channel = None
        if self.screen:
            self.screen.destroy()
            self.screen = None
        prior,self.current = self.current,None
        if next_key:
            self.start(next_key)
            return
        if prior and not home:
            self.tv.stack.set_visible_child(self.tv.web)
            self.tv.web.grab_focus()
            self.tv.js("YourMedia.returned("+",".join(map(json.dumps,[prior,self.state,self.error]))+")")
            self.error = ""
