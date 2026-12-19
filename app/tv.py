#!/usr/bin/python3
import json
import config
from room_dialog import Picker
from browsers import BrowserChoice, ALIASES
from commands import NAVIGATION,valid_action
from remote import Remote,CECReader
import os
from pathlib import Path
import signal
import sys
import time
import warnings
import gi


def use_local_display():
    # A separate Chrome Remote Desktop login can overwrite the user manager's DISPLAY.
    for command in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if command.stat().st_uid != os.getuid():
                continue
            args = os.fsdecode(command.read_bytes()).rstrip("\0").split("\0")
            if Path(args[0]).name != "Xwayland" or "-rootless" not in args:
                continue
            display = args[1]
            authority = Path(args[args.index("-auth") + 1])
            if display.startswith(":") and authority.name.startswith(".mutter-Xwaylandauth.") and authority.is_file():
                os.environ.update(DISPLAY=display, XAUTHORITY=str(authority))
                return
        except (OSError, IndexError, ValueError):
            continue


if __name__ == "__main__":
    use_local_display()
os.environ.setdefault("GDK_BACKEND", "x11")
for name, version in (("Gtk","3.0"),("Gdk","3.0"),("WebKit2","4.1"),("Gst","1.0"),("Wnck","3.0")):
    gi.require_version(name, version)
from gi.repository import Gdk, GLib, Gst, Gtk, WebKit2, Wnck
from media_player import Media, HDMI
from controls import DesktopInput, DualSense
from keyboard import OnScreenKeyboard
from playback import SITES, Streaming, FirefoxWindow, history, resume_url, youtube_tv

BASE = Path(__file__).resolve().parent
def devices():
    return [str(p) for p in sorted(Path("/dev/v4l/by-id").glob("*video-index0")) if p.exists()] or [str(p) for p in sorted(Path("/dev").glob("video[0-9]*"))]


def selected_card():
    selected=config.read().get("capture","Auto")
    if selected!="Auto":
        return Path(selected)
    for card in devices():
        if any(tag in card.lower() for tag in ("capture","hdmi","macrosilicon","usb2_video","usb3_video")):
            return Path(card)
    return Path("/dev/v4l/no-capture-device")


AUDIO=config.read().get("source")
warnings.filterwarnings("ignore", category=DeprecationWarning)


class LivingRoom:
    def __init__(self):
        self.win = Gtk.Window(title="Living Room")
        self.win.set_wmclass("living-room-tv","LivingRoomTV")
        self.win.set_decorated(False)
        self.win.connect("destroy", lambda *_: Gtk.main_quit())
        self.win.connect("key-press-event", self.keypress)
        self.screen = self.win.get_screen()
        self.windows = Wnck.Screen.get_default()
        self.pad = DualSense()
        self.input = DesktopInput()
        self.keyboard = OnScreenKeyboard(self.input, self.close_keyboard)
        self.keyboard_target = None
        self.stack = Gtk.Stack()
        self.win.add(self.stack)
        self.media = Media(self)
        self.indexer = None
        self.browsers=BrowserChoice(self.js,self.launch_site)
        self.picker=Picker(self.js,devices)
        self.remote=Remote(lambda k: GLib.idle_add(self.remote_key,k))
        self.cec=None
        manager = WebKit2.UserContentManager()
        manager.register_script_message_handler("livingRoom")
        manager.connect("script-message-received::livingRoom", self.message)
        self.web = WebKit2.WebView.new_with_user_content_manager(manager)
        self.web.connect("load-changed", self.loaded)
        self.web.connect("key-press-event",self.page_key)
        self.web.connect("context-menu", lambda *_: True)
        self.web.set_zoom_level(1.)
        self.stack.add_named(self.web,"home")
        self.ready = False
        self.last_state = None
        self.recent = history()
        self.stream = None
        self.stream_action = self.pending_action = None
        self.positioned = set()
        self.pointer_mode = False
        self.pipeline = self.audio = self.capture_widget = None
        self.monitor = self.monitor_signature = None
        self.hint_timer = self.notice_timer = None
        self.screen.connect("monitors-changed", lambda *_: GLib.idle_add(self.display))
        self.web.load_uri((BASE / "index.html").as_uri())
        self.display()
        GLib.timeout_add(30, self.controls)
        GLib.timeout_add(450, self.update)

    def display(self):
        name = self.screen.get_monitor_plug_name
        index = next((i for i in range(self.screen.get_n_monitors()) if (name(i) or "").startswith("HDMI")), None)
        if index is None and not config.read().get("hdmi_only",False) and self.screen.get_n_monitors():
            index=max(0,self.screen.get_primary_monitor())
        if index is None:
            if self.monitor is not None:
                self.home()
            self.monitor = self.monitor_signature = None
            self.win.hide()
            return False
        rect = self.screen.get_monitor_geometry(index)
        signature = (index, rect.x, rect.y, rect.width, rect.height)
        if self.monitor_signature != signature:
            self.monitor, self.monitor_signature = index, signature
            self.rect = rect
            self.win.move(rect.x + 20, rect.y + 20)
            self.win.fullscreen_on_monitor(self.screen, index)
            self.win.show_all()
            if not self.media.process and not self.pipeline:
                self.stack.set_visible_child(self.web)
                self.web.grab_focus()
            self.positioned.clear()
        return False

    def js(self, script):
        if self.ready:
            self.web.evaluate_javascript(script, -1, None, None, None, None, None)

    def loaded(self, _, event):
        if event == WebKit2.LoadEvent.FINISHED:
            self.ready = True
            self.last_state = None
            self.update()
            self.browsers.start()
            if self.monitor is not None:
                self.media.restore_once()

    def notice(self, message):
        self.js("document.getElementById('notice').textContent=" + json.dumps(message))
        if self.notice_timer:
            GLib.source_remove(self.notice_timer)
        def clear():
            self.js("document.getElementById('notice').textContent=''")
            self.notice_timer = None
            return False
        self.notice_timer = GLib.timeout_add_seconds(8, clear)

    def message(self, _, result):
        if self.web.get_uri()!=(BASE/"index.html").as_uri():return
        action=result.get_js_value().to_string()
        if valid_action(action):self.open_action(action)

    def page_key(self,_,event):
        if event.state & (Gdk.ModifierType.MOD1_MASK|Gdk.ModifierType.CONTROL_MASK):return False
        action=NAVIGATION.get(Gdk.keyval_name(event.keyval))
        if not action or self.media.process or self.pipeline or self.stream:return False
        self.js("control("+json.dumps(action)+")")
        return True

    def remote_key(self,key):
        if self.monitor is None or self.keyboard_target:return False
        if key=="home":
            self.home()
        elif self.media.process:
            self.media.control(key)
        elif self.pipeline:
            if key=="back":self.home()
        elif self.stream:
            if self.is_stream_window(self.windows.get_active_window()):
                button={"up":"Up","down":"Down","left":"Left","right":"Right","select":"Return",
                        "play":"space","back":"Escape","prev":"XF86AudioPrev","next":"XF86AudioNext"}.get(key)
                if button:self.input.key(button)
        else:
            self.js("control("+json.dumps(key)+")")
        return False

    def room(self,action):
        if self.browsers.handle(action):
            self.update()
            return
        try:
            what=action.split(":")
            kind=what[1]
            if kind=="remote":
                self.remote.toggle()
            elif kind=="diagnose":
                self.js("Room.diagnose("+json.dumps(self.remote.status)+")")
            elif kind=="cec":
                if self.cec and self.cec.proc.poll() is None:
                    self.cec.stop()
                    self.cec=None
                else:
                    try:self.cec=CECReader(lambda k:GLib.idle_add(self.remote_key,k))
                    except OSError:self.js("Room.note('Install cec-utils and connect a compatible HDMI-CEC adapter.')")
            elif self.picker.handle(action):pass
            elif kind in ("theme","accent"):
                config.update(kind,what[2])
            elif kind=="toggle" and what[2] in ("shelf","compact","clock"):
                config.update(what[2],not config.ui()[what[2]])
            elif kind=="index" and (not self.indexer or self.indexer.poll()!=None):
                self.indexer=config.analyse()
                self.js("Room.note('Scanning in the background. Reopen Your Media to see new artwork.')")
            self.update()
        except (OSError,ValueError):
            self.js("Room.note('Could not use this selection. Check the file or folder.')")

    def open_action(self, action):
        if self.monitor is None or self.pipeline:
            return
        if self.stream:
            if self.stream_action == action and not self.stream.stop.is_set():
                self.positioned.clear()
                self.position_browser()
            else:
                self.pending_action = action
                self.stream.close()
            return
        if action.startswith("room:"):
            self.room(action)
            return
        if action == "media" or action.startswith("ym:"):
            self.media.action(action)
            return
        if self.media.process:
            return
        if action == "capture":
            self.open_capture()
            return
        service=ALIASES.get(action,action)
        if action.startswith("recent-") and action[7:].isdigit():
            index=int(action[7:])
            if index>=len(self.recent):return
            service="youtube" if youtube_tv(resume_url(self.recent[index])) else "netflix"
        self.browsers.open(action,service)

    def launch_site(self,action,browser,exe):
        if self.stream or self.pipeline or self.media.process:return
        if action.startswith("recent-"):
            index=int(action[7:])
            if index>=len(self.recent):return
            url=resume_url(self.recent[index])
        else:url=SITES[action]
        if browser=="firefox":
            self.stream=FirefoxWindow(exe,action,url)
        else:
            self.stream=Streaming(url,self.rect,browser,exe)
        self.stream_action=action
        self.positioned.clear()
        self.pointer_mode=False
        self.notice("Opening app…   L3 or Alt+K opens the keyboard. PS returns home.")

    def pipeline_watch(self, pipeline, audio=False):
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        def failed(_, message):
            if message.type not in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
                return
            if audio and self.audio == pipeline:
                self.audio.set_state(Gst.State.NULL)
                self.audio = None
                self.hint.set_label("Audio unavailable   ·   Return home")
                self.show_hint()
            elif self.pipeline == pipeline:
                error = message.parse_error()[0].message if message.type == Gst.MessageType.ERROR else ""
                self.home()
                if "busy" in error.lower():
                    self.notice("Card in use. Close the other capture preview and try again.")
                else:
                    self.notice("Capture stopped. Check the card and HDMI source.")
        bus.connect("message", failed)

    def open_capture(self):
        card=selected_card()
        if not card.exists():
            self.notice("Choose a connected capture card in Customise.")
            return
        self.pipeline = Gst.parse_launch(
            ("v4l2src name=card ! image/jpeg,width=1920,height=1080,framerate=50/1 ! "
             "queue leaky=downstream max-size-buffers=1 ! jpegdec ! videoconvert ! gtksink name=screen sync=false"
             if config.read().get("mjpeg50") else
             "v4l2src name=card ! decodebin ! queue leaky=downstream max-size-buffers=1 ! videoconvert ! gtksink name=screen sync=false"))
        self.pipeline.get_by_name("card").set_property("device", str(card))
        video = self.pipeline.get_by_name("screen").get_property("widget")
        self.capture_widget = Gtk.Overlay()
        self.capture_widget.add(video)
        self.hint = Gtk.Button(label="‹   Return home   ·   PS / Alt+H")
        self.hint.set_halign(Gtk.Align.START)
        self.hint.set_valign(Gtk.Align.START)
        self.hint.set_margin_start(32)
        self.hint.set_margin_top(32)
        self.hint.connect("clicked", lambda *_: self.home())
        self.capture_widget.add_overlay(self.hint)
        video.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        video.connect("motion-notify-event", lambda *_: self.show_hint())
        self.stack.add_named(self.capture_widget,"capture")
        self.capture_widget.show_all()
        self.stack.set_visible_child(self.capture_widget)
        self.show_hint()
        self.pipeline_watch(self.pipeline)
        self.pipeline.set_state(Gst.State.PLAYING)
        if not AUDIO:return
        self.audio = Gst.parse_launch("pulsesrc name=input ! queue ! audioconvert ! audioresample ! pulsesink name=output sync=false")
        if HDMI:self.audio.get_by_name("output").set_property("device", HDMI)
        self.audio.get_by_name("input").set_property("device", AUDIO)
        self.pipeline_watch(self.audio, audio=True)
        self.audio.set_state(Gst.State.PLAYING)

    def show_hint(self):
        self.hint.show()
        if self.hint_timer:
            GLib.source_remove(self.hint_timer)
        def hide():
            self.hint.hide()
            self.hint_timer = None
            return False
        self.hint_timer = GLib.timeout_add_seconds(4, hide)
        return False

    def home(self):
        self.media.stop(home=True)
        self.close_keyboard()
        self.pending_action = None
        if self.stream:
            self.stream.close()
        if self.hint_timer:
            GLib.source_remove(self.hint_timer)
            self.hint_timer = None
        for pipe in (self.audio, self.pipeline):
            if pipe:
                pipe.get_bus().remove_signal_watch()
                pipe.set_state(Gst.State.NULL)
        self.pipeline = self.audio = None
        self.stack.set_visible_child(self.web)
        if self.capture_widget:
            self.capture_widget.destroy()
            self.capture_widget = None
        if self.monitor is not None:
            self.win.present_with_time(Gtk.get_current_event_time() or (int(time.monotonic()*1000) & 0xffffffff))
        self.web.grab_focus()
        self.js("control('home')")

    def keypress(self, _, event):
        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        if (modifiers == Gdk.ModifierType.MOD1_MASK and Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_h
                or self.pipeline and event.keyval == Gdk.KEY_Escape):
            self.home()
            return True
        media_key={"XF86AudioPlay":"play","XF86AudioPause":"play","XF86AudioNext":"next","XF86AudioPrev":"prev",
                   "XF86Back":"back","XF86HomePage":"home","XF86AudioStop":"back","XF86AudioRewind":"left","XF86AudioForward":"right"}.get(Gdk.keyval_name(event.keyval))
        if media_key:
            self.remote_key(media_key)
            return True
        if self.media.process:
            return self.media.keypress(event)
        return False

    def is_stream_window(self, window):
        return window and self.stream and (window.get_pid() == self.stream.process.pid
                 or (window.get_class_group_name() or "").lower() == self.stream.window_class)

    def close_keyboard(self):
        if self.keyboard_target is not None:
            self.keyboard.win.hide()
            self.input.bind(self.keyboard_target, self.input.keyboard_keys, enabled=False)
            self.keyboard_target = None

    def open_keyboard(self, active):
        self.keyboard_target = active.get_xid()
        self.input.bind(self.keyboard_target, self.input.keyboard_keys)
        self.keyboard.show(self.rect)

    def position_browser(self):
        if self.stream.stop.is_set():
            return
        rect = self.rect
        stamp = Gtk.get_current_event_time() or (int(time.monotonic()*1000) & 0xffffffff)
        for w in self.windows.get_windows():
            if not self.is_stream_window(w) or w.get_xid() in self.positioned:
                continue
            if w.get_window_type() != Wnck.WindowType.NORMAL:
                continue
            if w.is_minimized():
                w.unminimize(stamp)
                continue
            x,y,width,height = w.get_geometry()
            on_tv = (rect.x <= x+width/2 < rect.x+rect.width and rect.y <= y+height/2 < rect.y+rect.height)
            if w.is_fullscreen():
                if on_tv and width >= rect.width-2 and height >= rect.height-2:
                    self.input.bind(w.get_xid(), self.input.shortcuts)
                    w.activate(stamp)
                    self.positioned.add(w.get_xid())
                else:
                    w.set_fullscreen(False)
                continue
            if not on_tv or width < 200 or height < 150:
                mask = Wnck.WindowMoveResizeMask
                w.set_geometry(Wnck.WindowGravity.STATIC, mask.X | mask.Y | mask.WIDTH | mask.HEIGHT,
                               rect.x+24, rect.y+24, min(1050,rect.width-48), min(700,rect.height-48))
                continue
            w.set_fullscreen(True)

    def controls(self):
        active = self.windows.get_active_window()
        browsing = self.is_stream_window(active)
        tv_menu = browsing and self.stream.tv_navigation
        on_home = self.win.is_active() and not self.pipeline and not browsing
        keyboard_open = self.keyboard_target is not None
        actions = self.pad.poll(navigate=self.monitor is not None and (on_home or tv_menu or keyboard_open))
        shortcuts = self.input.grabbed_actions()
        if self.monitor is None:
            return True
        if "ps" in actions or ("home" in shortcuts and self.stream):
            self.home()
            return True
        if keyboard_open:
            if not browsing or active.get_xid() != self.keyboard_target:
                self.close_keyboard()
            else:
                for action in shortcuts + actions:
                    self.keyboard.control(action)
                    if self.keyboard_target is None:
                        break
            return True
        if browsing and "keyboard" in shortcuts + actions:
            self.open_keyboard(active)
            return True
        if not browsing and not self.win.is_active():
            return True
        for action in actions:
            if action == "home" or (self.pipeline and action == "back"):
                self.home()
                return True
            if self.media.process:
                self.media.control(action)
                continue
            if self.pipeline or action in ("next","prev","skip","subs"):
                continue
            if not browsing:
                self.js("control(" + json.dumps(action) + ")")
            elif action == "select" and self.pointer_mode:
                self.input.click()
            elif action in ("left","up","right","down"):
                self.pointer_mode = False
                if self.stream.tv_navigation:
                    self.input.key(action.title())
                else:
                    self.input.key("Tab", shift=action in ("left","up"))
            elif action == "select":
                self.input.key("Return")
            elif action == "back":
                self.input.key("Escape" if self.stream.native or self.stream.youtube else "XF86Back")
            elif action == "play":
                self.input.key("space")
        pointer_axes = self.pad.right_axes
        if not tv_menu and max(map(abs, pointer_axes)) <= .2:
            pointer_axes = self.pad.axes
        if browsing and max(map(abs, pointer_axes)) > .2:
            pointer = self.win.get_display().get_default_seat().get_pointer()
            screen, x, y = pointer.get_position()
            step = max(8,self.rect.width // 95)
            dx,dy = [int(v * abs(v) * step) if abs(v)>.18 else 0 for v in pointer_axes]
            r = self.rect
            pointer.warp(screen, max(r.x,min(r.x+r.width-1,x+dx)), max(r.y,min(r.y+r.height-1,y+dy)))
            self.pointer_mode = True
        return True

    def update(self):
        if self.stream:
            if self.stream.process.poll() is not None:
                pending = self.pending_action
                exit_code = self.stream.process.returncode
                closed = self.stream.stop.is_set()
                self.stream.close()
                self.stream = None
                self.stream_action = None
                self.recent = history()
                self.home()
                self.notice("Could not open the app." if exit_code and not closed else "")
                if pending:
                    self.open_action(pending)
            elif self.monitor is not None:
                self.position_browser()
        room=config.ui()
        room["scanning"]=bool(self.indexer and self.indexer.poll() is None)
        if self.indexer and not room["scanning"]:
            self.js("Room.note('Scan complete.')" if self.indexer.returncode==0 else "Room.note('Scan failed. Check the media folder and analysis log.')")
            self.indexer=None
        room.update(remote=self.remote.label(),cec=bool(self.cec and self.cec.proc.poll() is None))
        self.remote.status={"Player":"Playing" if self.media.process else "Idle","Capture card":"Connected" if selected_card().exists() else "Choose device",
            "Media folder":"Available" if config.root().is_dir() else "Check mount","Controller":"Connected" if self.pad.fd is not None else "Keyboard",
            "HDMI-CEC":"Active" if room["cec"] else "Off","Analysis":"Running" if room["scanning"] else "Idle",
            "Episodes indexed":len(self.media.items)}
        state = dict(room=room,card=selected_card().exists(), pad=self.pad.fd is not None, recent=self.recent[:6])
        if self.ready and state != self.last_state:
            self.last_state = state
            self.js("render(" + json.dumps(state) + ")")
        return True


if __name__ == "__main__":
    os.umask(0o077)
    Gst.init(None)
    app = LivingRoom()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (Gtk.main_quit(),False)[1])
    Gtk.main()
    app.remote.stop()
    if app.cec:app.cec.stop()
    app.media.stop(home=True)
    if app.stream:
        app.stream.close()
    for pipe in (app.audio, app.pipeline):
        if pipe:
            pipe.set_state(Gst.State.NULL)
