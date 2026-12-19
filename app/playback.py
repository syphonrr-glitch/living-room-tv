"""Launch isolated browser windows on the native TV host."""
import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

from config import DATA
PROFILE = DATA / "chrome"
HISTORY = DATA / "watch-next.json"
SITES = {
    "youtube": "https://www.youtube.com/tv", "netflix": "https://www.netflix.com/browse",
    "disney": "https://www.disneyplus.com/", "prime": "https://www.primevideo.com/",
    "apple": "https://tv.apple.com/", "plex": "https://app.plex.tv/",
    "yt-history": "https://www.youtube.com/tv#/browse?c=FEhistory",
    "yt-feed": "https://www.youtube.com/tv#/browse?c=FEsubscriptions",
    "nf-list": "https://www.netflix.com/browse/my-list",
}
TV_WEB_HOSTS = {"www.netflix.com", "www.disneyplus.com", "www.primevideo.com", "tv.apple.com"}


def youtube_tv(url):
    u = urlsplit(url)
    return u.scheme == "https" and u.hostname == "www.youtube.com" and u.path.rstrip("/") == "/tv"


def browser_tv(url):
    u = urlsplit(url)
    return u.scheme == "https" and u.hostname in TV_WEB_HOSTS


def watch_url(url):
    u = urlsplit(url)
    if u.scheme != "https":
        return None
    if u.hostname in ("www.youtube.com", "youtube.com") and (u.path == "/watch" or youtube_tv(url)):
        query = urlsplit(u.fragment).query if u.fragment else u.query
        video = parse_qs(query).get("v", [""])[0]
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            return "YouTube", "https://www.youtube.com/watch?v=" + video
    if u.hostname in ("www.netflix.com", "netflix.com") and re.fullmatch(r"/watch/[0-9]+", u.path):
        return "Netflix", "https://www.netflix.com" + u.path
    return None


def history():
    try:
        return [r for r in json.loads(HISTORY.read_text()) if isinstance(r, dict)
                and watch_url(r.get("url", "")) and isinstance(r.get("title"), str)][:24]
    except (OSError, TypeError, ValueError):
        return []


def remember(url, sample):
    match = watch_url(url)
    if not match or not isinstance(sample, dict):
        return
    service, url = match
    position = sample.get("position")
    if not isinstance(position, (int, float)) or not math.isfinite(position) or position < 2:
        return
    title = re.sub(r"(?:\s+[-|–]\s+)?(?:YouTube|Netflix)\s*$", "", str(sample.get("title", ""))).strip()
    entries = history()
    old = next((r for r in entries if r["url"] == url), None)
    title = title or (old or {}).get("title") or "Resume on " + service
    row = dict(service=service, title=title[:180], url=url, position=int(position))
    rows = [row] + [r for r in entries if r["url"] != url]
    if entries != rows[:24]:
        tmp = HISTORY.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows[:24], ensure_ascii=False))
        os.replace(tmp, HISTORY)


def resume_url(row):
    url = watch_url(row["url"])[1]
    if row["service"] == "YouTube":
        return SITES["youtube"] + "#/watch?" + urlsplit(url).query + "&t=" + str(int(row["position"]))
    return url


class Streaming:
    window_class = "livingroomstream"
    native = False

    def __init__(self, url, rect, browser, exe):
        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        profile=DATA/browser
        profile.mkdir(mode=0o700, exist_ok=True)
        chrome_in, self.write = os.pipe()
        self.read, chrome_out = os.pipe()
        self.pending = b""
        self.sequence = 0
        self.stop = threading.Event()
        self.youtube = youtube_tv(url)
        self.web_tv = browser_tv(url)
        self.tv_navigation = self.youtube or self.web_tv
        self.youtube_start = url if self.youtube else None
        size = (rect.width, rect.height) if self.tv_navigation else (1050, 700)
        tv_flags = ["--user-agent=Mozilla/5.0 (SMART-TV; Linux; Tizen 9.0) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) SamsungBrowser/8.0 Chrome/120.0.6099.5 TV Safari/537.36"] if self.youtube else []
        self.process = subprocess.Popen(
            [sys.executable, __file__, str(chrome_in), str(chrome_out),
             exe, "--user-data-dir=" + str(profile), "--remote-debugging-pipe",
             "--ozone-platform=x11", "--class=LivingRoomStream", "--no-first-run",
             "--no-default-browser-check", "--disable-background-mode", "--disable-session-crashed-bubble",
             "--window-position=%d,%d" % (rect.x + 32, rect.y + 32),
             "--window-size=%d,%d" % size, *tv_flags, "--app=" + url],
            pass_fds=(chrome_in, chrome_out), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(chrome_in)
        os.close(chrome_out)
        threading.Thread(target=self.monitor, daemon=True).start()

    def request(self, method, params=None, session=None):
        self.sequence += 1
        msg = dict(id=self.sequence, method=method, params=params or {})
        if session:
            msg["sessionId"] = session
        os.write(self.write, json.dumps(msg).encode() + b"\0")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if b"\0" not in self.pending:
                if not select.select([self.read], [], [], max(0, deadline-time.monotonic()))[0]:
                    break
                chunk = os.read(self.read, 65536)
                if not chunk:
                    raise EOFError
                self.pending += chunk
                continue
            raw, self.pending = self.pending.split(b"\0", 1)
            reply = json.loads(raw)
            if reply.get("id") == self.sequence:
                return reply.get("result", {})
        raise TimeoutError(method)

    def monitor(self):
        sessions = {}
        youtube_script = Path(__file__).with_name("youtube-tv.js").read_text() if self.youtube else None
        web_script = Path(__file__).with_name("streaming-tv.js").read_text() if self.web_tv else None
        configured = set()
        sample = """(() => {
          const v = document.querySelector('video');
          if (!v || document.hidden || !v.played.length || document.querySelector('.ad-showing')) return null;
          const meta = navigator.mediaSession?.metadata;
          return {position:v.currentTime,title:document.querySelector('[data-uia="video-title"]')?.innerText || meta?.title || document.title,
            artwork:meta?.artwork?.[0]?.src || ''};
        })()"""
        try:
            while self.process.poll() is None and not self.stop.is_set():
                try:
                    tabs = self.request("Target.getTargets").get("targetInfos", [])
                    for tab in tabs:
                        url = tab["url"]
                        watch = watch_url(url)
                        web = self.web_tv and browser_tv(url)
                        if tab["type"] != "page" or not (watch or web or youtube_tv(url)):
                            continue
                        key = tab["targetId"]
                        if key not in sessions:
                            attached = self.request("Target.attachToTarget", dict(targetId=key, flatten=True))
                            if not attached.get("sessionId"):
                                continue
                            sessions[key] = attached["sessionId"]
                        session = sessions[key]
                        if web and key not in configured:
                            self.request("Page.enable", session=session)
                            script = self.request("Page.addScriptToEvaluateOnNewDocument",
                                                  dict(source=web_script, runImmediately=True), session)
                            if script.get("identifier"):
                                configured.add(key)
                        if self.youtube_start and youtube_tv(url):
                            self.request("Page.enable", session=session)
                            script = self.request("Page.addScriptToEvaluateOnNewDocument", dict(source=youtube_script), session)
                            if script.get("identifier"):
                                self.youtube_start = None
                                self.request("Page.reload", session=session)
                            continue
                        if not (watch or youtube_tv(url)):
                            continue
                        response = self.request("Runtime.evaluate", dict(expression=sample, returnByValue=True), session)
                        value = response.get("result", {}).get("value")
                        if youtube_tv(url) and not watch_url(url) and isinstance(value, dict):
                            art = urlsplit(value.get("artwork",""))
                            match = re.match(r"/vi(?:_webp)?/([A-Za-z0-9_-]{11})/", art.path)
                            if art.hostname in ("i.ytimg.com","img.youtube.com") and match:
                                url = "https://www.youtube.com/watch?v=" + match[1]
                        remember(url, value)
                except TimeoutError:
                    pass
                self.stop.wait(3)
            if self.process.poll() is None:
                try:
                    self.request("Browser.close")
                except TimeoutError:
                    self.process.terminate()
        except (BrokenPipeError, EOFError, OSError):
            pass
        finally:
            os.close(self.write)
            os.close(self.read)

    def close(self):
        self.stop.set()


class FirefoxWindow:
    """Give the TV its own Firefox profile and only close that process."""
    window_class="livingroomfirefox"
    native=False
    tv_navigation=False

    def __init__(self,exe,action,url):
        from browsers import DESKTOP
        self.stop=threading.Event()
        self.youtube=youtube_tv(url)
        if self.youtube and action.startswith("recent-"):
            url="https://www.youtube.com/watch?"+urlsplit(url.fragment).query
        profile=DATA/"firefox"
        profile.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.process=subprocess.Popen([exe,"-no-remote","-profile",str(profile),
            "--class",self.window_class,"-new-window",DESKTOP.get(action,url)],
            env=dict(os.environ,MOZ_ENABLE_WAYLAND="0"),stdin=subprocess.DEVNULL)

    def close(self):
        if not self.stop.is_set() and self.process.poll() is None:
            self.process.terminate()
        self.stop.set()


class PlexHTPC:
    window_class = "plex htpc"
    native = True
    tv_navigation = True

    def __init__(self):
        self.stop = threading.Event()
        self.instance_fd, writer = os.pipe()
        os.set_blocking(self.instance_fd, False)
        try:
            self.process = subprocess.Popen(
                ["flatpak", "run", "--user", "--env=QT_QPA_PLATFORM=xcb",
                 f"--instance-id-fd={writer}", "tv.plex.PlexHTPC"],
                pass_fds=(writer,))
        except OSError:
            os.close(self.instance_fd)
            raise
        finally:
            os.close(writer)

    def close(self):
        if self.stop.is_set():
            return
        self.stop.set()
        instance = ""
        try:
            instance = os.read(self.instance_fd, 32).decode().strip()
        except BlockingIOError:
            pass
        finally:
            os.close(self.instance_fd)
        if self.process.poll() is not None:
            return
        if instance.isdigit():
            subprocess.Popen(["flatpak", "kill", instance])
        else:
            self.process.terminate()


if __name__ == "__main__":
    # The browser protocol travels only over inherited pipes (Chrome fds 3 and 4).
    import fcntl
    read_fd = fcntl.fcntl(int(sys.argv[1]), fcntl.F_DUPFD_CLOEXEC, 10)
    write_fd = fcntl.fcntl(int(sys.argv[2]), fcntl.F_DUPFD_CLOEXEC, 10)
    os.dup2(read_fd, 3)
    os.dup2(write_fd, 4)
    for fd in set(map(int, sys.argv[1:3])) - {3, 4}:
        os.close(fd)
    os.execvp(sys.argv[3], sys.argv[3:])
