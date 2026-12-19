"""Browser discovery, per-service preferences and new-window launches."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

import config

BROWSERS={"firefox":"Firefox","opera":"Opera","edge":"Microsoft Edge","chrome":"Google Chrome"}
SERVICES={"youtube":"YouTube","netflix":"Netflix","disney":"Disney+","prime":"Prime Video",
          "apple":"Apple TV","plex":"Plex"}
OPTIONS={"default":"All streaming apps",**SERVICES}
ALIASES={"yt-history":"youtube","yt-feed":"youtube","nf-list":"netflix"}
DESKTOP={"youtube":"https://www.youtube.com/","yt-history":"https://www.youtube.com/feed/history",
         "yt-feed":"https://www.youtube.com/feed/subscriptions"}
WINDOWS={
    "firefox":("Mozilla Firefox/firefox.exe",),
    "opera":("Opera/launcher.exe","Opera/opera.exe","Opera Stable/launcher.exe"),
    "edge":("Microsoft/Edge/Application/msedge.exe",),
    "chrome":("Google/Chrome/Application/chrome.exe",),
}
LINUX={"firefox":("firefox","firefox-esr"),"opera":("opera","opera-stable"),
       "edge":("microsoft-edge","microsoft-edge-stable"),"chrome":("google-chrome","google-chrome-stable")}


def windows_paths(browser):
    import winreg
    names=WINDOWS[browser]
    for name in names:
        exe=Path(name).name
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            for bits in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
                try:
                    key="SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\"+exe
                    with winreg.OpenKey(hive,key,0,winreg.KEY_READ|bits) as entry:
                        path=Path(os.path.expandvars(winreg.QueryValueEx(entry,"")[0].strip('"')))
                    if path.name.lower()==exe and (exe!="launcher.exe" or "opera" in path.parent.name.lower()):
                        yield path
                except (OSError,AttributeError):pass
    for variable in ("ProgramFiles","ProgramFiles(x86)","LOCALAPPDATA"):
        if not os.getenv(variable):continue
        root=Path(os.environ[variable])
        for name in names:
            yield root/name
            if variable=="LOCALAPPDATA":yield root/"Programs"/name


def executable(browser):
    if browser not in BROWSERS:return None
    if sys.platform=="win32":
        paths=windows_paths(browser)
    else:
        paths=(Path(found) for name in LINUX[browser] if (found:=shutil.which(name)))
    for path in paths:
        if path.is_absolute() and path.is_file() and os.access(path,os.X_OK):
            return str(path)
    return None


def preferences():
    saved=config.read().get("browsers",{})
    if not isinstance(saved,dict):return {}
    return {k:v for k,v in saved.items() if k in OPTIONS and isinstance(v,str) and v in BROWSERS}


def labels():
    saved=preferences()
    default=BROWSERS.get(saved.get("default"))
    result={"default":default or "Choose browser"}
    for service in SERVICES:
        result[service]=BROWSERS.get(saved.get(service),"Default · "+default if default else "Use default")
    return result


def window_command(browser,exe,action):
    from playback import SITES
    url=DESKTOP.get(action) or SITES[action]
    if browser not in BROWSERS or urlsplit(url).scheme!="https":raise ValueError("Invalid selection")
    return [exe,"-new-window" if browser=="firefox" else "--new-window",url]


def open_window(browser,exe,action):
    return subprocess.Popen(window_command(browser,exe,action),stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


class BrowserChoice:
    def __init__(self,js,launch):
        self.js=js
        self.launch=launch
        self.pending=None

    def start(self):
        if not executable(preferences().get("default")):
            self.show("default",welcome=True)

    def show(self,service,action=None,welcome=False):
        self.pending=(service,action)
        saved=preferences()
        current=saved.get(service,saved.get("default"))
        choices=[[k,name,bool(executable(k)),k==current] for k,name in BROWSERS.items()]
        mode="welcome" if welcome else "launch" if action else "settings"
        self.js("Room.browser("+json.dumps([OPTIONS[service],choices,mode,service=="default"])+")")

    def open(self,action,service=None):
        service=service or ALIASES.get(action,action)
        if service not in SERVICES:return
        saved=preferences()
        browser=saved.get(service,saved.get("default"))
        exe=executable(browser)
        if exe:
            try:
                self.launch(action,browser,exe)
                return
            except OSError:pass
        self.show(service,action)

    def handle(self,command):
        if command.startswith("room:browser:"):
            service=command.split(":")[-1]
            if service in OPTIONS:self.show(service)
            return True
        if command=="room:cancel-browser":
            self.pending=None
            return True
        if not command.startswith("room:use-browser:"):return False
        if not self.pending:return True
        service,action=self.pending
        key=command.split(":")[-1]
        saved=preferences()
        if key=="ask" and action is None and service!="default":saved.pop(service,None)
        else:
            exe=executable(key)
            if not exe:
                self.js("Room.note('Browser unavailable. Install it or choose another one.')")
                return True
            saved[service]=key
        try:
            config.update("browsers",saved)
        except OSError:
            self.js("Room.note('Could not save this browser choice.')")
            return True
        self.pending=None
        self.js("Room.browserDone()")
        if action:
            try:self.launch(action,key,exe)
            except OSError:
                self.show(service,action)
                self.js("Room.note('Could not open this browser. Choose another one.')")
        return True
