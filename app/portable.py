"""Desktop host for Windows and Linux. Keeps the media library local."""
import json
import os
import sys
import threading
import time
from browsers import BrowserChoice,open_window

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT","1")
from PySide6.QtCore import Qt,QFile,QEvent,QObject,Signal,Slot,QTimer,QUrl
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QApplication,QMainWindow,QStackedWidget
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineScript,QWebEngineSettings
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtMultimedia import QMediaDevices
from portable_video import Video
from remote import Remote, CECReader
from commands import NAVIGATION,valid_action
from media_index import build,scan
from playback import SITES
import config
from room_dialog import Picker


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self,url,nav,main):
        return url==QUrl.fromLocalFile(str(config.BASE/"index.html"))


class Bridge(QObject):
    command=Signal(str)
    found=Signal(int,object,object)
    key=Signal(str)
    @Slot(str)
    def send(self,s):self.command.emit(s)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Living Room")
        self.resize(1280,720)
        self.stack=QStackedWidget()
        self.setCentralWidget(self.stack)
        self.web=QWebEngineView()
        self.stack.addWidget(self.web)
        self.video=Video(self)
        self.stack.addWidget(self.video)
        self.web.setPage(LocalPage(self.web))
        page=self.web.page()
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls,False)
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls,True)
        self.channel=QWebChannel(page)
        self.bridge=Bridge(self.channel)
        self.bridge.command.connect(self.action)
        self.bridge.key.connect(self.control)
        self.bridge.found.connect(self.video.present)
        self.channel.registerObject("host",self.bridge)
        page.setWebChannel(self.channel)
        resource=QFile(":/qtwebchannel/qwebchannel.js")
        if not resource.open(QFile.ReadOnly):raise RuntimeError("Missing Qt bridge")
        script=QWebEngineScript()
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        script.setSourceCode(bytes(resource.readAll()).decode()+"\nnew QWebChannel(qt.webChannelTransport,c=>{window.roomBridge=c.objects.host;});")
        page.scripts().insert(script)
        self.web.setContextMenuPolicy(Qt.NoContextMenu)
        self.web.loadFinished.connect(self.loaded)
        self.ready=False
        self.old=None
        self.cec=self.indexer=None
        self.browsers=BrowserChoice(self.js,self.launch_site)
        self.picker=Picker(self.js,lambda:[d.description() for d in QMediaDevices.videoInputs()])
        self.remote=Remote(self.bridge.key.emit)
        self.pad=None
        self.joy=None
        self.last_move=0
        self.direction=None
        try:
            import pygame
            pygame.display.init()
            pygame.joystick.init()
            self.pad=pygame
        except (ImportError,RuntimeError):pass
        self.pad_timer=QTimer(self)
        self.pad_timer.timeout.connect(self.gamepad)
        self.pad_timer.start(40)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(650)
        self.web.load(QUrl.fromLocalFile(str(config.BASE/"index.html")))
        # Keep shortcuts window-local. A global Python event filter can wrap
        # partially constructed WebEngine objects and crash Qt on Linux.
        QShortcut(QKeySequence("Alt+H"),self,activated=lambda:self.control("home"))
        QShortcut(QKeySequence("F11"),self,activated=self.fullscreen)
        for name,action in NAVIGATION.items():
            key=Qt.Key_Enter if name=="KP_Enter" else getattr(Qt,"Key_"+name)
            shortcut=QShortcut(QKeySequence(key),self,activated=lambda k=action:self.control(k))
            shortcut.setAutoRepeat(action in ("up","down","left","right"))
        for qt_key,action in ((Qt.Key_MediaPlay,"play"),(Qt.Key_MediaPause,"play"),
                (Qt.Key_MediaTogglePlayPause,"play"),(Qt.Key_MediaPrevious,"prev"),
                (Qt.Key_MediaNext,"next"),(Qt.Key_MediaStop,"back"),(Qt.Key_Back,"back")):
            QShortcut(QKeySequence(qt_key),self,activated=lambda k=action:self.control(k))

    def loaded(self,ok):
        self.ready=ok
        self.old=None
        self.refresh()
        if ok:self.browsers.start()

    def js(self,script):
        if self.ready:self.web.page().runJavaScript(script)

    def notice(self,msg):
        self.js("get('notice').textContent="+json.dumps(msg))
        QTimer.singleShot(5000,lambda:self.js("get('notice').textContent=''"))

    def load_catalogue(self,version):
        def work():
            try:
                files=scan()
                rows=build(files)
            except OSError:
                files,rows={},[]
            self.bridge.found.emit(version,files,rows)
        threading.Thread(target=work,daemon=True).start()

    def launch_site(self,action,browser,exe):
        open_window(browser,exe,action)

    def action(self,s):
        if not valid_action(s):return
        if self.video.process or self.video.camera:return
        if s=="media" or s.startswith("ym:"):self.video.action(s)
        elif s=="capture":self.video.open_camera()
        elif s in SITES:self.browsers.open(s)
        elif s.startswith("room:"):
            try:self.room(s)
            except (OSError,ValueError):self.js("Room.note('Could not complete that action. Check your device or folder.')")
            self.refresh()

    def room(self,s):
        if self.browsers.handle(s):return
        kind,*args=s.split(":")[1:]
        if kind in ("theme","accent"):config.update(kind,args[0])
        elif kind=="toggle" and args[0] in ("shelf","clock","compact"):
            config.update(args[0],not config.ui()[args[0]])
        elif self.picker.handle(s):pass
        elif kind=="index" and not self.indexer:
            self.indexer=config.analyse()
            self.js("Room.note('Scanning in the background. Reopen Your Media to see new artwork.')")
        elif kind=="remote":self.remote.toggle()
        elif kind=="diagnose":self.js("Room.diagnose("+json.dumps(self.remote.status)+")")
        elif kind=="cec":
            if self.cec and self.cec.proc.poll() is None:
                self.cec.stop()
                self.cec=None
            else:
                try:self.cec=CECReader(self.bridge.key.emit)
                except OSError:self.js("Room.note('Connect a CEC adapter and install cec-client for HDMI control.')")

    def refresh(self):
        if not self.ready:return
        if self.indexer and self.indexer.poll() is not None:
            self.js("Room.note('Scan complete.')" if self.indexer.returncode==0 else "Room.note('Scan failed. Check the media folder and analysis log.')")
            self.indexer=None
        room=config.ui()
        room.update(remote=self.remote.label(),cec=bool(self.cec and self.cec.proc.poll() is None),scanning=bool(self.indexer))
        state=dict(recent=[],room=room,pad=bool(self.joy),card=bool(QMediaDevices.videoInputs()))
        self.remote.status={"Player":"Active" if self.video.process else "Idle",
            "Media folder":"Available" if config.root().is_dir() else "Check folder",
            "Analysis":"Running" if self.indexer else "Idle","Controller":"Connected" if self.joy else "Keyboard",
            "Video input":"Available" if state["card"] else "None","Episodes indexed":len(self.video.items)}
        if self.old!=state:
            self.js("render("+json.dumps(state)+")")
            self.old=state

    def control(self,key):
        if QApplication.activeModalWidget():return
        if key=="home":
            self.video.version+=1
            self.video.stop(home=True)
            self.js("control('home')")
        elif self.video.process or self.video.camera:self.video.control(key)
        elif key in ("up","down","left","right","back","select","play"):
            self.js("control("+json.dumps(key)+")")

    def fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self,e):
        if self.player_key(e):e.accept()
        else:super().keyPressEvent(e)

    def player_key(self,e):
        k=e.key()
        shortcuts={}
        if self.video.process or self.video.camera:
            shortcuts.update({Qt.Key_Escape:"back",Qt.Key_Backspace:"back",Qt.Key_Up:"up",Qt.Key_Down:"down",
                Qt.Key_Left:"left",Qt.Key_Right:"right",Qt.Key_Space:"play",Qt.Key_Return:"select",
                Qt.Key_Enter:"select",Qt.Key_P:"prev",Qt.Key_N:"next",Qt.Key_S:"skip",Qt.Key_C:"subs",
                Qt.Key_Plus:"louder",Qt.Key_Equal:"louder",Qt.Key_Minus:"quieter"})
        if k in shortcuts:
            key=shortcuts[k]
            if not e.isAutoRepeat() or key in ("left","right","louder","quieter"):self.control(key)
            return True
        return False

    def gamepad(self):
        p=self.pad
        if not p:return
        try:
            if not self.joy and p.joystick.get_count():
                self.joy=p.joystick.Joystick(0)
                self.joy.init()
            for e in p.event.get():
                if e.type==p.JOYDEVICEREMOVED:self.joy=None
                if e.type==p.JOYBUTTONDOWN and self.isActiveWindow():
                    key={0:"select",1:"back",2:"skip",3:"play",4:"prev",5:"next",6:"subs",7:"home",
                         11:"up",12:"down",13:"left",14:"right"}.get(e.button)
                    if key:self.control(key)
            if not self.joy or not self.isActiveWindow():return
            x,y=(self.joy.get_hat(0) if self.joy.get_numhats() else (0,0))
            if not x and not y and self.joy.get_numaxes()>=2:x,y=self.joy.get_axis(0),-self.joy.get_axis(1)
            direction=None
            if max(abs(x),abs(y))>.55:
                direction=("left" if x<0 else "right") if abs(x)>abs(y) else ("up" if y>0 else "down")
            if direction and (direction!=self.direction or time.monotonic()>self.last_move):
                self.control(direction)
                self.last_move=time.monotonic()+(.18 if direction==self.direction else .45)
            self.direction=direction
        except p.error:self.joy=None

    def closeEvent(self,event):
        self.remote.stop()
        if self.cec:self.cec.stop()
        self.video.stop(home=True)
        super().closeEvent(event)


if __name__=="__main__":
    app=QApplication(sys.argv)
    w=Window()
    if "--windowed" in sys.argv:w.show()
    else:w.showFullScreen()
    sys.exit(app.exec())
