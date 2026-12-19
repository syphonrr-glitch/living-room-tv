"""Per-user paths and room preferences. No machine identifiers are shipped."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

BASE=Path(__file__).resolve().parent
DATA=Path(os.getenv("ROOM_DATA",Path.home()/".local/share/living-room-tv-data")).resolve()
SETTINGS=DATA/"room.json"
THEMES=("grove","ocean","dusk","slate")
ACCENTS=("lime","ice","coral","gold")


def read():
    try:
        value=json.loads(SETTINGS.read_text(encoding="utf-8"))
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):
        return {}


def root():
    return Path(os.getenv("ROOM_MEDIA",read().get("library",Path.home()/"Videos"))).expanduser().resolve()


def ui():
    opts=read()
    bg=DATA/"wallpaper.jpg"
    from browsers import labels
    return dict(browsers=labels(),theme=opts.get("theme","grove"),accent=opts.get("accent","lime"),
                name=opts.get("name","Living Room"),image=bg.as_uri()+"?v="+str(bg.stat().st_mtime_ns) if bg.is_file() else "",
                library=str(root()),shelf=opts.get("shelf",True),clock=opts.get("clock",True),
                capture=opts.get("capture","Auto"),compact=opts.get("compact",False))


def update(key,value):
    if key=="name":
        value=" ".join(value.split())[:30] or "Living Room"
    elif key=="browsers":
        from browsers import OPTIONS,BROWSERS
        if not isinstance(value,dict) or any(k not in OPTIONS or v not in BROWSERS for k,v in value.items()):
            raise ValueError(key)
    elif key=="library":
        value=str(Path(value).resolve(strict=True))
        if not Path(value).is_dir():raise ValueError("Not a folder")
    elif key=="capture":
        value=str(value)
    elif key in ("shelf","clock","compact"):
        value=bool(value)
    elif key=="theme":
        if value not in (*THEMES,"custom"):raise ValueError(key)
    elif key=="accent":
        if value not in ACCENTS:raise ValueError(key)
    else:
        raise ValueError(key)
    opts=read()
    opts[key]=value
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=SETTINGS.with_suffix(".new")
    tmp.write_text(json.dumps(opts,indent=2),encoding="utf-8")
    tmp.replace(SETTINGS)


def wallpaper(path):
    from PIL import Image,ImageOps
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    with Image.open(path,formats=["JPEG","PNG","WEBP"]) as src:
        if src.width*src.height>50000000:raise ValueError("Image too large")
        src=ImageOps.exif_transpose(src)
        src.thumbnail((3840,2160))
        tmp=DATA/"wallpaper.new"
        src.convert("RGB").save(tmp,"JPEG",quality=92)
        tmp.replace(DATA/"wallpaper.jpg")
    update("theme","custom")


def analyse():
    from media_index import runtime
    logfile=DATA/"analysis.log"
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
    with logfile.open("w",encoding="utf-8") as log:
        return subprocess.Popen([sys.executable,"-u",str(BASE/"index_library.py")],stdout=log,stderr=log,env=runtime(),
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

def add_tools():
    import sysconfig
    tools=Path(sysconfig.get_paths()["purelib"])/"ffmpeg/binaries"
    if os.name=="nt":tools=tools/"bin"
    if tools.is_dir():
        os.environ["PATH"]=str(tools)+os.pathsep+os.environ.get("PATH","")


add_tools()
