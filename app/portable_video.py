"""Qt Multimedia host for Windows and the portable Linux build."""
import time
import json

from PySide6.QtCore import Qt, QPointF, QRectF, QUrl, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtMultimedia import (QMediaPlayer,QVideoSink,QAudioOutput,QCamera,QMediaDevices,
                                  QMediaCaptureSession,QAudioInput)
from PySide6.QtWidgets import QWidget

import config
from media_index import DATA,read_json,scan,build
from catalogue import Catalogue
from cues import Prompts
from transport import Layout,Transport,DARK,WHITE


def rgb(color,opacity=1):
    return QColor.fromRgbF(*color,opacity)


class Paint(Layout):
    def __init__(self,p):
        self.p=p
        grad=QLinearGradient(0,0,0,510)
        for i,a in [(0,0),(.35,165),(1,250)]:grad.setColorAt(i,QColor(4,5,7,a))
        p.fillRect(QRectF(0,0,1920,510),grad)

    def line(self,x,y,u,v,size,color,opacity=1):
        self.p.setPen(QPen(rgb(color,opacity),size,Qt.SolidLine,Qt.RoundCap))
        self.p.drawLine(QPointF(x,y),QPointF(u,v))

    def circle(self,x,y,r,color,opacity=1):
        self.p.setBrush(rgb(color,opacity))
        self.p.setPen(Qt.NoPen)
        self.p.drawEllipse(QPointF(x,y),r,r)

    def polygon(self,points,color):
        self.p.setBrush(rgb(color))
        self.p.setPen(Qt.NoPen)
        self.p.drawPolygon(QPolygonF([QPointF(*xy) for xy in points]))

    def text(self,x,y,text,size,bold=False,color=WHITE,align=0,width=None):
        font=QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        self.p.setFont(font)
        metrics=self.p.fontMetrics()
        if width:text=metrics.elidedText(text,Qt.ElideRight,width)
        self.p.setPen(rgb(color))
        self.p.drawText(QPointF(x-align*metrics.horizontalAdvance(text),y+(metrics.ascent()-metrics.descent())/2),text)

    def pill(self,x,y,w,h,color,opacity=1):
        self.line(x+h/2,y,x+w-h/2,y,h,color,opacity)

    def play(self,x,y,paused,color):
        if paused:self.polygon([(x-12,y-20),(x+20,y),(x-12,y+20)],color)
        else:
            for dx in (-9,9):self.line(x+dx,y-15,x+dx,y+15,9,color)

    def jump(self,x,y,forward,color):
        self.text(x,y,("10 ↻" if forward else "↺ 10"),26,True,color,.5)

    def speaker(self,x,y,value,color):
        self.polygon([(x-24,y-7),(x-14,y-7),(x-3,y-17),(x-3,y+17),(x-14,y+7),(x-24,y+7)],color)
        self.text(x+10,y,")" if value else "×",29,True,color,.5)


class Bar(Transport):
    def paint(self):
        self.player.update()

    def hide(self):
        self.focus=self.prompt=None
        self.player.update()


class Video(QWidget,Catalogue):
    def __init__(self,host):
        super().__init__()
        self.tv=host
        self.process=None
        self.camera=self.capture=None
        self.current=None
        self.muted=False
        self.error=""
        self.version=0
        self.shows=[]
        self.items={}
        self.files={}
        DATA.mkdir(parents=True,exist_ok=True)
        self.state_file=DATA/"watch.json"
        self.state=read_json(self.state_file,{"autoplay":True,"history":{}})
        self.image=QImage()
        self.sink=QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.frame)
        self.audio=QAudioOutput(self)
        self.audio.setVolume(self.state.get("level",80)/100)
        self.player=QMediaPlayer(self)
        self.player.setVideoSink(self.sink)
        self.player.setAudioOutput(self.audio)
        self.player.mediaStatusChanged.connect(self.status)
        self.player.errorOccurred.connect(self.failed)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(140)

    def frame(self,frame):
        if frame.isValid():
            self.image=frame.toImage()
            self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.fillRect(self.rect(),Qt.black)
            p.setRenderHint(QPainter.Antialiasing)
            if not self.image.isNull():
                size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio)
                x=(self.width()-size.width())/2
                y=(self.height()-size.height())/2
                p.drawImage(QRectF(x,y,size.width(),size.height()),self.image)
            if self.process:
                p.translate(0,self.height())
                p.scale(self.width()/1920,self.width()/1920)
                p.translate(0,-510)
                if self.bar.subs and self.sink.subtitleText():
                    p.setPen(Qt.white)
                    p.setFont(QFont("Sans Serif",24))
                    p.drawText(QRectF(160,-160 if self.bar.focus else 260,1600,156),
                        Qt.AlignCenter|Qt.TextWordWrap,self.sink.subtitleText())
                if self.bar.focus or self.bar.prompt:Paint(p).draw(self.bar)
        finally:p.end()

    def browse(self):
        self.version+=1
        self.tv.js("YourMedia.loading()")
        self.tv.load_catalogue(self.version)

    def start(self,key,restart=False,paused=False):
        path=self.files[key]
        if not path.is_file() or not path.resolve().is_relative_to(config.root()):
            self.tv.notice("Video is unavailable.")
            return
        self.current=key
        self.process=True
        self.loaded=self.ended=self.paused=False
        self.duration=self.items[key]["seconds"]
        self.position=0
        self.last_save=0
        self.prompts=Prompts(path,DATA/"analysis")
        self.bar=Bar(self)
        self.bar.level=round(self.audio.volume()*100)
        history=self.state["history"].get(key,{})
        self.resume=0 if restart or history.get("done") else max(0,history.get("position",0)-2)
        self.tv.stack.setCurrentWidget(self)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def status(self,status):
        if not self.process:return
        if status==QMediaPlayer.LoadedMedia:
            self.loaded=True
            if self.resume:self.player.setPosition(int(self.resume*1000))
        elif status==QMediaPlayer.EndOfMedia:
            self.ended=True
            nxt=self.items[self.current]["next"] if self.state["autoplay"] else None
            QTimer.singleShot(0,lambda:self.stop(nxt,True) if self.process and self.ended else None)

    def failed(self,*args):
        if self.process:
            self.error="This video could not be decoded."
            QTimer.singleShot(0,self.stop)

    def tick(self):
        if not self.process:return
        self.position=self.player.position()/1000
        self.duration=self.player.duration()/1000 or self.duration
        paused=self.player.playbackState()==QMediaPlayer.PausedState
        if self.paused and not paused:self.bar.deadline=time.monotonic()+5
        self.paused=paused
        self.bar.has_subs=bool(self.player.subtitleTracks())
        self.bar.subs=self.player.activeSubtitleTrack()>=0
        self.bar.tick()
        if self.loaded and not paused and time.monotonic()-self.last_save>=10:self.save()

    def save(self,done=False):
        if self.current and (done or self.position>2):
            self.last_save=time.monotonic()
            self.state["history"][self.current]=dict(position=int(self.position),done=done,at=time.time())
            self.persist()

    def command(self,op,*args,**kw):
        if op=="seek":
            dest=args[0]+(self.position if args[1].startswith("relative") else 0)
            self.player.setPosition(max(0,int(dest*1000)))
        elif op=="set_property":
            self.audio.setVolume(args[1]/100)
            self.state["level"]=args[1]
            self.persist()
        elif op=="cycle":
            if args[0]=="pause":
                if self.player.isPlaying():self.player.pause()
                else:self.player.play()
            else:
                idx=self.player.activeSubtitleTrack()+1
                self.player.setActiveSubtitleTrack(idx if idx<len(self.player.subtitleTracks()) else -1)

    def control(self,key):
        if self.camera:
            if key=="back":self.stop()
        elif self.process:self.bar.control(key)

    def open_camera(self):
        selected=config.ui()["capture"]
        devices=QMediaDevices.videoInputs()
        device=next((d for d in devices if d.description()==selected),None)
        if not device and selected=="Auto":
            device=next((d for d in devices if any(word in d.description().lower()
                         for word in ("usb2 video","usb3 video","capture","hdmi"))),None)
        if not device:
            self.tv.notice("Choose a capture device in Customise.")
            return
        self.player.setVideoSink(None)
        self.capture=QMediaCaptureSession(self)
        self.camera=QCamera(device,self.capture)
        self.capture.setCamera(self.camera)
        self.capture.setVideoSink(self.sink)
        mic=next((d for d in QMediaDevices.audioInputs() if device.description().lower() in d.description().lower()),None)
        if mic:
            self.input=QAudioInput(mic,self.capture)
            self.output=QAudioOutput(self.capture)
            self.capture.setAudioInput(self.input)
            self.capture.setAudioOutput(self.output)
        self.tv.stack.setCurrentWidget(self)
        self.camera.start()

    def stop(self,next_key=None,done=False,home=False):
        if self.camera:
            self.camera.stop()
            self.capture.setVideoSink(None)
            self.capture.deleteLater()
            self.camera=self.capture=None
            self.player.setVideoSink(self.sink)
        if self.process:self.save(done)
        key=self.current
        self.current=self.process=None
        self.player.stop()
        self.player.setSource(QUrl())
        self.image=QImage()
        if next_key:
            self.start(next_key)
            return
        self.tv.stack.setCurrentWidget(self.tv.web)
        self.tv.web.setFocus()
        if key and not home:
            self.tv.js("YourMedia.returned("+",".join(map(json.dumps,[key,self.state,self.error]))+")")
            self.error=""
