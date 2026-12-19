"""Shared playback controls for Qt and GTK."""
import math
import time

WHITE = (1, 1, 1)
DIM = (.83, .84, .87)
DARK = (.055, .06, .075)
RED = (.98, .075, .18)
OVERLAY_ID = 17
PI = math.pi


def clock(seconds):
    h, rest = divmod(max(0, int(seconds)), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


class Layout:
    def timeline(self,pos,duration,active):
        y=302
        start,end=228,1692
        elapsed=min(duration,pos) if duration>0 else pos
        self.text(94,y,clock(elapsed),29,True)
        self.text(1826,y,"−"+clock(duration-elapsed),29,True,WHITE,1)
        x=start+(end-start)*min(1,max(0,elapsed/max(duration,1)))
        thickness=11 if active else 7
        self.line(start,y,end,y,thickness,WHITE,.37)
        self.line(start,y,x,y,thickness,RED)
        if active:
            self.circle(x,y,26,RED,.26)
            self.circle(x,y,15,WHITE)
            self.circle(x,y,10,RED)
        else:
            self.circle(x,y,8,RED)

    def draw(self,bar):
        p=bar.player
        if bar.prompt and not bar.focus:
            self.pill(1488,401,339,82,WHITE)
            self.polygon([(1521,385),(1545,401),(1521,417)],DARK)
            self.line(1552,386,1552,416,5,DARK)
            self.text(1577,401,bar.prompt[1],29,True,DARK)
            return
        item=p.items[p.current]
        show=next(s["name"] for s in p.shows if s["key"]==item["show"])
        tag=f"S{item['season']}  E{item['ep']}" if item["season"] else f"Extra {item['ep']}"
        self.line(98,153,98,175,7,RED)
        self.text(119,164,show.upper()+"    /    "+tag,26,True,DIM)
        self.text(94,225,item["title"],47,True,width=1720)
        self.timeline(p.position,p.duration,bar.focus=="timeline")
        y=407
        for action,x in (("play",133),("rewind",250),("forward",350)):
            focused=bar.focus==action
            color=DARK if focused else WHITE
            if focused:
                self.circle(x,y,43,WHITE)
            if action=="play":
                self.play(x,y,p.paused,color)
            else:
                self.jump(x,y,action=="forward",color)
        volume=bar.level
        focus=bar.focus in ("volume","adjust")
        editing=bar.focus=="adjust"
        if focus:
            self.pill(433,y,398,78,WHITE)
        color=DARK if focus else WHITE
        self.speaker(484,y,volume,color)
        self.line(534,y,716,y,8,color,.3)
        x=534+182*volume/100
        self.line(534,y,x,y,8,RED if focus else WHITE)
        self.circle(x,y,12 if editing else 7,RED if focus else WHITE)
        self.text(806,y,f"{volume}%",25,True,color,1)
        if editing:
            self.text(854,y,"‹   Adjust volume   ›",25,True)
        if bar.has_subs:
            x=1435 if item["next"] else 1750
            if bar.focus=="subs":
                self.pill(x-53,y,106,72,WHITE)
            self.text(x,y,"CC",29,True,DARK if bar.focus=="subs" else WHITE,.5)
            if bar.subs:
                self.line(x-15,y+21,x+15,y+21,4,RED)
        if item["next"]:
            active=bar.focus=="next"
            self.pill(1535,y,291,74,WHITE,1 if active else .16)
            color=DARK if active else WHITE
            self.polygon([(1570,y-14),(1592,y),(1570,y+14)],color)
            self.line(1599,y-12,1599,y+12,5,color)
            self.text(1622,y,"Next episode",26,True,color)


class Transport:
    def __init__(self, player):
        self.player=player
        self.focus=None
        self.prompt=None
        self.level=100
        self.next_check=0
        self.has_subs=self.subs=False
        self.last_frame=None
        self.deadline=0
        self.size=(0,0)
        self.directory=None
        self.buffer=None
        self.frame=0
        self.volume_prop="volume" if player.muted else "ao-volume"

    def tick(self):
        # PulseAudio can change routes without an mpv property-change notification.
        if self.player.loaded and not self.player.ended and time.monotonic()>=self.next_check:
            self.player.command("get_property",self.volume_prop,request_id=102)
            self.next_check=time.monotonic()+(1 if self.focus else 4)
        p=self.player
        desired=p.prompts.at(p.position,p.duration,p.items[p.current]["next"]) if p.loaded and not p.ended else None
        if desired!=self.prompt:
            self.prompt=desired
            if not self.focus:
                if desired:self.paint()
                else:self.hide()
        if not self.focus:
            return
        if not self.player.paused and time.monotonic()>=self.deadline:
            self.hide()
        else:
            self.paint()

    def hide(self):
        if self.last_frame is not None:
            self.player.command("overlay-remove",OVERLAY_ID)
        self.focus=self.last_frame=None
        self.prompt=None

    def show(self,focus):
        if not self.focus:
            self.next_check=0
        self.focus=focus
        self.deadline=time.monotonic()+5
        self.paint()

    def toggle(self):
        self.player.command("cycle","pause")
        self.show("play")

    def volume(self,change):
        self.level=min(100,max(0,self.level+change))
        self.player.command("set_property",self.volume_prop,self.level)
        self.show("adjust")
        self.next_check=time.monotonic()+.48

    def seek(self,seconds,focus="timeline"):
        self.player.command("seek",seconds,"relative+exact")
        self.show(focus)

    def buttons(self):
        row=["play","rewind","forward","volume"]
        if self.has_subs:
            row.append("subs")
        if self.player.items[self.player.current]["next"]:
            row.append("next")
        return row

    def control(self,key):
        focus=self.focus
        if not focus and self.prompt and key in ("select","back"):
            kind,_,dest=self.prompt
            self.player.prompts.dismissed.add(kind)
            self.hide()
            if key=="select":
                if kind=="intro":
                    self.player.command("seek",dest,"absolute+exact")
                else:
                    self.player.control("next")
            return
        if key=="back":
            if focus:
                self.hide()
            else:
                self.player.stop()
        elif key=="play":
            self.toggle()
        elif key=="up":
            self.show("timeline")
        elif key=="down":
            self.show("play" if focus=="timeline" else "adjust")
        elif key in ("louder","quieter"):
            self.volume(5 if key=="louder" else -5)
        elif key in ("left","right"):
            direction=1 if key=="right" else -1
            if focus=="adjust":
                self.volume(direction*5)
            elif focus in (None,"timeline"):
                self.seek(direction*10)
            else:
                row=self.buttons()
                i=row.index(focus) if focus in row else 0
                self.show(row[min(len(row)-1,max(0,i+direction))])
        elif key=="skip":
            self.seek(60)
        elif key in ("next","prev") or (key=="select" and focus=="next"):
            target=self.player.items[self.player.current]["prev" if key=="prev" else "next"]
            if target:
                self.player.stop(next_key=target)
            else:
                self.show("play")
        elif key=="subs" or (key=="select" and focus=="subs"):
            if self.has_subs:
                self.player.command("cycle","sub")
                self.show("subs")
        elif key=="select":
            if focus in ("rewind","forward"):
                self.seek(-10 if focus=="rewind" else 10,focus)
            elif focus in ("volume","adjust"):
                self.show("adjust" if focus=="volume" else "volume")
            else:
                self.toggle()
