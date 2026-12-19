"""Native, resolution-independent playback controls for the living room player."""
import math
import mmap
import os
import tempfile
import time

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

from transport import Layout, Transport, OVERLAY_ID, WHITE, DARK, PI, RED, DIM, clock

class Canvas(Layout):
    """Draw in 1920-wide coordinates, directly into a premultiplied BGRA overlay."""
    def __init__(self, surface, scale):
        self.ctx = c = cairo.Context(surface)
        c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_rgba(0,0,0,0)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        c.scale(scale,scale)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        gradient = cairo.LinearGradient(0,0,0,510)
        for pos, opacity in ((0,0),(.18,.24),(.37,.65),(.67,.86),(1,.975)):
            gradient.add_color_stop_rgba(pos,.012,.013,.019,opacity)
        c.set_source(gradient)
        c.paint()

    def text(self, x, y, text, size, bold=False, color=WHITE, align=0, width=None):
        c=self.ctx
        layout=PangoCairo.create_layout(c)
        font=Pango.FontDescription("Inter Bold" if bold else "Inter Medium")
        font.set_absolute_size(size*Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(str(text),-1)
        layout.set_single_paragraph_mode(True)
        if width:
            layout.set_width(width*Pango.SCALE)
            layout.set_ellipsize(Pango.EllipsizeMode.END)
        w,h=layout.get_pixel_size()
        # Pango layout sizes use the current user coordinate system.
        if color!=DARK:
            c.move_to(x-w*align+1,y-h/2+2)
            c.set_source_rgba(0,0,0,.58)
            PangoCairo.show_layout(c,layout)
        c.move_to(x-w*align,y-h/2)
        c.set_source_rgb(*color)
        PangoCairo.show_layout(c,layout)
        c.new_path()

    def line(self,x1,y1,x2,y2,width,color,opacity=1):
        c=self.ctx
        c.set_source_rgba(*color,opacity)
        c.set_line_width(width)
        c.move_to(x1,y1)
        c.line_to(x2,y2)
        c.stroke()

    def circle(self,x,y,r,color,opacity=1):
        c=self.ctx
        c.set_source_rgba(*color,opacity)
        c.arc(x,y,r,0,2*PI)
        c.fill()

    def polygon(self,points,color):
        c=self.ctx
        c.set_source_rgb(*color)
        c.move_to(*points[0])
        for point in points[1:]:
            c.line_to(*point)
        c.close_path()
        c.fill()

    def pill(self,x,y,w,h,color,opacity=1):
        self.line(x+h/2,y,x+w-h/2,y,h,color,opacity)

    def play(self,x,y,paused,color):
        if paused:
            self.polygon([(x-12,y-20),(x+20,y),(x-12,y+20)],color)
        else:
            for a in (-9,9):
                self.line(x+a,y-15,x+a,y+15,9,color)

    def jump(self,x,y,forward,color):
        c=self.ctx
        c.save()
        c.translate(x,y+2)
        if not forward:
            c.scale(-1,1)
        c.set_source_rgb(*color)
        c.set_line_width(3.5)
        c.new_path()
        c.arc(0,0,21,-PI*.19,1.53*PI)
        c.stroke()
        self.polygon([(-3,-30),(9,-21),(-3,-12)],color)
        c.restore()
        self.text(x,y+3,"10",18,True,color,.5)

    def speaker(self,x,y,value,color):
        self.polygon([(x-24,y-7),(x-14,y-7),(x-3,y-17),(x-3,y+17),(x-14,y+7),(x-24,y+7)],color)
        if value:
            for radius in ([13,22] if value>40 else [13]):
                c=self.ctx
                c.set_source_rgb(*color)
                c.set_line_width(3.6)
                c.arc(x-3,y,radius,-.79,.79)
                c.stroke()
        else:
            for sign in (-1,1):
                self.line(x+6,y+sign*7,x+20,y-sign*7,3.5,color)

class PlaybackBar(Transport):
    def resize(self,width,height):
        if width>0 and height>0 and self.size!=(width,height):
            self.release()
            self.size=width,height
            self.last_frame=None

    def release(self):
        if self.buffer is not None:
            self.buffer.close()
            self.buffer=None
        if self.directory:
            self.directory.cleanup()
            self.directory=None

    def paint(self):
        try:
            self.draw_frame()
        except (OSError, MemoryError, cairo.Error) as error:
            print("Playback bar unavailable",error,flush=True)
            self.hide()

    def draw_frame(self):
        p=self.player
        w,h=self.size
        if not (self.focus or self.prompt) or not w or not p.loaded:
            return
        signature=(self.focus,p.paused,int(p.position),int(p.duration),self.level,self.has_subs,self.subs) if self.focus else self.prompt
        if self.last_frame==signature:
            return
        scale=w/1920
        height=min(h,math.ceil(510*scale))
        stride=w*4
        length=stride*height
        if self.buffer is None:
            self.directory=tempfile.TemporaryDirectory(prefix="ym-controls-",dir=os.environ.get("XDG_RUNTIME_DIR"))
            self.path=os.path.join(self.directory.name,"controls.bgra")
            with open(self.path,"w+b") as f:
                os.posix_fallocate(f.fileno(),0,2*length)
                self.buffer=mmap.mmap(f.fileno(),2*length)
        # Double buffer so the decoder always sees a complete frame.
        offset=self.frame*length
        with memoryview(self.buffer)[offset:offset+length] as region:
            surface=cairo.ImageSurface.create_for_data(region,cairo.FORMAT_ARGB32,w,height,stride)
            try:
                Canvas(surface,scale).draw(self)
                surface.flush()
            finally:
                surface.finish()
                del surface
        p.command("overlay-add",OVERLAY_ID,0,h-height,self.path,offset,"bgra",w,height,stride)
        self.frame=1-self.frame
        self.last_frame=signature
