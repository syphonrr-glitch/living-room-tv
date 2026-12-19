"""Qt integration check with two disposable, silent videos."""
from pathlib import Path
import os,sys,json,subprocess,tempfile,time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
tmp=tempfile.TemporaryDirectory()
os.environ.update(ROOM_DATA=tmp.name,ROOM_MEDIA=tmp.name,SDL_VIDEODRIVER="dummy")
if sys.platform=="win32":os.environ["QT_QPA_PLATFORM"]="offscreen"
else:os.environ.setdefault("QT_QPA_PLATFORM","xcb")
from portable import QApplication,Window,config
from media_index import DATA
from cues import identity
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget

cache=DATA/"analysis"
cache.mkdir(parents=True)
for n in (1,2):
    p=Path(tmp.name)/f"Example S01E0{n} Demo.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=480x270:rate=15:duration=35",
                    "-f","lavfi","-i","anullsrc","-t","35","-c:v","libx264","-preset","ultrafast",
                    "-c:a","aac","-shortest",p],check=True)
    (cache/(identity(p)+".json")).write_text('{"intro":[0,10],"credits":26}')
from unittest.mock import patch,Mock
available=patch("browsers.executable",side_effect=lambda value:"installed" if value in ("edge","chrome") else None)
available.start()
app=QApplication([])
w=Window()
w.show()
def wait(cond,seconds=10):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        app.processEvents()
        if cond():return
        time.sleep(.01)
    raise RuntimeError("Timed out",cond)
def js(script):
    results=[]
    w.web.page().runJavaScript(script,results.append)
    wait(lambda:len(results))
    return results[0]
wait(lambda:w.ready)
wait(lambda:js("!!window.roomBridge"))
assert js("document.querySelector('h1').textContent")=="Capture Card"
launch=Mock()
w.browsers.launch=launch
with patch("browsers.executable",side_effect=lambda value:"installed" if value in ("edge","chrome") else None):
    wait(lambda:js("get('sheet-title').textContent")=="Choose your browser")
    js("control('back')")
    assert js("!get('room-modal').hidden")
    assert js("document.querySelectorAll('[data-engine]:disabled').length")==2
    assert js("document.activeElement.dataset.engine")=="edge"
    js("control('down');control('select')")
    wait(lambda:js("get('drawer').hidden"))
    assert config.read()["browsers"]=={"default":"chrome"} and not launch.called
    loads=[]
    w.web.loadFinished.connect(loads.append)
    w.web.reload()
    wait(lambda:loads)
    wait(lambda:js("!!window.roomBridge"))
    wait(lambda:js("get('folder').textContent.length>0 && get('drawer').hidden"))
    js("get('service-youtube').click()")
    wait(lambda:launch.called)
    launch.assert_called_once_with("youtube","chrome","installed")
    wait(lambda:js("get('drawer').hidden"))
    js("get('service-yt-history').click()")
    wait(lambda:launch.call_count==2)
    launch.assert_called_with("yt-history","chrome","installed")
    js("get('service-netflix').click()")
    wait(lambda:launch.call_count==3)
    launch.assert_called_with("netflix","chrome","installed")
    assert js("get('drawer').hidden")
    js("get('custom').click();document.querySelector('[data-browser=youtube]').click()")
    wait(lambda:js("document.activeElement.dataset.engine")=="chrome")
    js("control('up');control('select')")
    wait(lambda:config.ui()["browsers"]["youtube"]=="Microsoft Edge")
    assert launch.call_count==3
    js("Room.close();get('service-yt-feed').click()")
    wait(lambda:launch.call_count==4)
    launch.assert_called_with("yt-feed","edge","installed")
    js("control('home')")
js("control('up');control('select')")
assert js("!get('drawer').hidden")
js(" document.querySelector('[data-accent=ice]').click()")
wait(lambda:config.ui()["accent"]=="ice")
js("get('rename').click()")
assert js("document.activeElement.textContent")=="q"
def move(*keys):
    js(";".join("control('"+key+"')" for key in keys))
move("down","down","down","left","left","select")
assert js("get('sheet-value').textContent.trim()")==""
move("up","up","up","select")
assert js("get('sheet-value').textContent")=="i"
js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:':'}))")
move("down","down","down","right","select")
wait(lambda:config.ui()["name"]=="i:")
wait(lambda:js("get('room-modal').hidden"))
js("get('rename').click();control('select');control('back')")
assert js("document.activeElement.id")=="rename" and config.ui()["name"]=="i:"
for field in ("library","image","card"):
    js(f"""document.querySelector('[data-room="{field}"]').click()""")
    wait(lambda:js("!get('room-modal').hidden && !!document.querySelector('.files button')"))
    move("back")
from PIL import Image
Image.new("RGB",(20,20),"blue").save(Path(tmp.name)/"Photo.png")
js("""document.querySelector('[data-room="image"]').click()""")
wait(lambda:js("!get('room-modal').hidden"))
def choose(text):
    js("[...document.querySelectorAll('.files strong')].find(el=>el.textContent==="+json.dumps(text)+").parentElement.click()")
choose(tmp.name)
wait(lambda:js("get('sheet-value').textContent")==tmp.name)
choose("Photo.png")
wait(lambda:config.ui()["theme"]=="custom" and js("get('room-modal').hidden"))
assert (config.DATA/"wallpaper.jpg").is_file()
js("Room.close();get('your-media').click()")
wait(lambda:len(w.video.items)==2)
wait(lambda:js("!!document.querySelector('.ym-play')"))
js("document.querySelector('.ym-play').click()")
v=w.video
wait(lambda:v.process and v.loaded and v.position>.15 and v.bar.prompt)
assert v.bar.prompt[0]=="intro"
w.control("select")
wait(lambda:v.position>9)
w.control("up")
assert v.bar.focus=="timeline"
w.control("down")
w.control("down")
w.control("left")
assert v.bar.level==75
w.control("back")
v.player.setPosition(27000)
wait(lambda:v.bar.prompt)
assert v.bar.prompt[0]=="next"
w.control("select")
wait(lambda:v.current and v.items[v.current]["ep"]==2 and v.loaded)
w.control("home")
assert not v.process
w.close()
available.stop()
print("PASS Qt first launch, browser selection, room, catalogue, playback, prompts, navigation and volume")
