"""Read-only SSD library. Run separately to refresh the offline metadata cache."""
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
import time

import config
import shutil
import hashlib
DATA = config.DATA/"your-media"
PLAYER = DATA/"player/usr"
if not (PLAYER/"bin/mpv").is_file():
    PLAYER=Path("/usr")
SERIES = {"sp": ("South Park", 112, 543839), "st": ("Stranger Things", 2993, 1018063)}
EXTRAS = [None, (2021,1), (2021,2), (2022,1), (2022,2), (2023,1), (2023,2)]
SPECIALS = {"The Pandemic Special":1, "South ParQ Vaccination Special":2}


def runtime():
    if PLAYER==Path("/usr"):return dict(os.environ)
    lib = PLAYER/"lib/x86_64-linux-gnu"
    return dict(os.environ, PATH=str(PLAYER/"bin")+os.pathsep+os.environ.get("PATH",""), LD_LIBRARY_PATH=f"{lib}:{lib}/blas:{lib}/lapack")


def read_json(file, default=None):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (ValueError,OSError):
        return default


def atomic(file, content):
    temp = file.with_name(file.name + f".{os.getpid()}.tmp")
    temp.write_bytes(content)
    temp.replace(file)


def identify(path):
    stem = path.stem
    if re.match(r"^X[1-6M] South Park\b", stem):
        return "sp", 0, "M123456".index(stem[1])+1
    for key,(name,_,_) in SERIES.items():
        if stem.lower().startswith(name.lower()):
            m = re.search(r"\bS(\d{1,3})E(\d{1,3})\b",stem,re.I)
            if m and int(m[1]) and int(m[2]):
                return key, int(m[1]), int(m[2])


def scan(root=None):
    root=root or config.root()
    found = {}
    if not root.is_dir() or root.is_symlink():
        return found
    for f in sorted(root.rglob("*")):
        if f.suffix.lower() not in (".mp4",".mkv") or f.is_symlink():
            continue
        key = identify(f)
        if not key:
            m=re.match(r"^(.*?)\bS(\d{1,3})E(\d{1,3})\b",f.stem,re.I)
            if m:
                name=m[1].strip(" ._-").replace("."," ") or (f.parent.parent.name if f.parent.name.lower().startswith("season") else f.parent.name)
                key="local"+hashlib.sha256(name.casefold().encode()).hexdigest()[:14],int(m[2]),int(m[3])
            else:
                key="videos",1,int(hashlib.sha256(str(f.relative_to(root)).encode()).hexdigest()[:12],16)
        if key and f.is_file() and f.stat().st_size and f.resolve().is_relative_to(root):
            found.setdefault(key, f)
    return found


def metadata(cache):
    result = {}
    for key,number in (("sp",112),("st",2993),("sp",59210)):
        for row in read_json(cache/f"{number}-episodes.json",[]):
            s,e = row["season"],row["number"]
            if number == 59210:
                if (s,e) not in EXTRAS:
                    continue
                s,e = 0,EXTRAS.index((s,e))+1
            elif key == "sp" and s == 24 and not e:
                e = SPECIALS.get(row["name"])
            if e:
                result[key,s,e] = row
    result["sp",0,1] = dict(name="Bigger, Longer & Uncut",airdate="1999",certificate="R",
        summary="A trip to a Terrance and Phillip film sparks a parents’ revolt. The boys must stop a war with Canada.",runtime=90)
    return result


def clean(markup):
    return ' '.join(unescape(re.sub(r"<[^>]*>", " ", markup or "")).split())


def uid(key):
    return "-".join(map(str,key))


def build(files,cache=DATA):
    series = []
    durations = read_json(cache/"durations.json",{})
    rows = metadata(cache)
    def art(name):
        path = cache/f"{name}-hd.jpg"
        if not path.exists():
            path = cache/f"{name}.jpg"
        return path.as_uri() if path.is_file() else ""
    catalog=dict(SERIES)
    for (key,_,_),file in files.items():
        if key not in catalog:
            name=re.split(r"\bS\d+E\d+\b",file.stem,flags=re.I)[0].strip(" ._-").replace("."," ")
            catalog[key]=("Videos" if key=="videos" else name or file.parent.parent.name,0,0)
    for key,(name,number,backdrop) in catalog.items():
        show = read_json(cache/f"{number}.json",{})
        result = []
        for item in sorted(files,key=lambda v: (v[1] or 9999,v[2])):
            k,season,ep = item
            if k != key:
                continue
            f = files[item]
            r = rows.get(item,{})
            info = durations.get(uid(item),{})
            if info.get("size") == f.stat().st_size and not info.get("seconds"):
                continue
            seconds = info.get("seconds") or (r.get("runtime") or 0)*60
            result.append(dict(id=uid(item),season=season,ep=ep,title=r.get("name") or re.sub(r"^.*?\bS\d+E\d+\b[ ._-]*","",f.stem,flags=re.I) or f.stem,
                year=(r.get("airdate") or "")[:4],seconds=seconds,score=(r.get("rating") or {}).get("average"),
                certificate=r.get("certificate",""),summary=clean(r.get("summary")),image=art(uid(item))))
        if key=="videos":
            result.sort(key=lambda x:x["title"].casefold())
            for i,item in enumerate(result,1):item["ep"]=i
        if result:
            series.append(dict(key=key,name=name,image=art(backdrop) or result[0]["image"],summary=clean(show.get("summary")),
                score=show.get("rating",{}).get("average"),genres=show.get("genres",[]),episodes=result))
    return series


def fetch(url,dest):
    import requests
    for attempt in range(3):
        try:
            res = requests.get(url,timeout=12)
            res.raise_for_status()
            if dest.suffix == ".json":
                res.json()
            elif not res.content.startswith(b"\xff\xd8"):
                raise ValueError("Invalid JPEG")
            atomic(dest,res.content)
            return
        except (requests.RequestException,ValueError):
            time.sleep(1+attempt*2)
    print("Unavailable",dest.name,flush=True)


def inspect(file):
    cmd = ["ffprobe","-v","error","-show_entries","stream=codec_type,codec_name:format=duration","-of","json",file]
    try:
        probe = json.loads(subprocess.check_output(cmd,env=runtime(),timeout=18,stderr=subprocess.DEVNULL))
        codecs = {x["codec_type"]:x["codec_name"] for x in probe["streams"]}
        if "video" in codecs and "audio" in codecs:
            return dict(seconds=round(float(probe["format"]["duration"])),video=codecs["video"],audio=codecs["audio"])
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        pass
    return {}


def refresh(force=False):
    DATA.mkdir(parents=True,exist_ok=True)
    files = scan()
    if not files:
        raise SystemExit("No local media. Check the SSD mount.")
    for number in (112,2993,59210):
        if not any(item[0]==("st" if number==2993 else "sp") for item in files):continue
        for path in ("","/episodes?specials=1","/images"):
            dest = DATA/(str(number)+path.split("?")[0].replace("/","-")+".json")
            if force or not dest.exists():
                fetch(f"https://api.tvmaze.com/shows/{number}{path}",dest)
    urls = {}
    for _,number,art in SERIES.values():
        for row in read_json(DATA/f"{number}-images.json",[]):
            if row["id"] == art:
                urls[str(art)] = row["resolutions"]["original"]["url"]
    for item,row in metadata(DATA).items():
        if item in files and row.get("image"):
            if row["image"].get("original"):
                urls[uid(item)+"-hd"] = row["image"]["original"]
            else:
                urls[uid(item)] = row["image"]["medium"]
    def picture(pair):
        name,url = pair
        target = DATA/(name+".jpg")
        if not target.exists() and url.startswith("https://static.tvmaze.com/"):
            fetch(url,target)
    durations = read_json(DATA/"durations.json",{})
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(picture,pair) for pair in urls.items()]
        for item,f in files.items():
            old = durations.get(uid(item),{})
            stat = f.stat()
            if shutil.which("ffprobe",path=runtime().get("PATH")) and (old.get("mtime") != stat.st_mtime_ns or not old.get("seconds")):
                durations[uid(item)] = dict(inspect(f),size=stat.st_size,mtime=stat.st_mtime_ns)
        atomic(DATA/"durations.json",json.dumps(durations).encode())
        for job in jobs:
            job.result()
    for item,f in files.items():
        if not shutil.which("ffmpeg",path=runtime().get("PATH")):break
        out = DATA/(uid(item)+".jpg")
        if not out.exists() and not (DATA/(uid(item)+"-hd.jpg")).exists() and durations.get(uid(item),{}).get("seconds"):
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-ss",str(min(257,int(durations[uid(item)]["seconds"]*.24))),"-i",f,
                            "-frames:v","1","-vf","scale=854:-2","-q:v","3",out],env=runtime(),timeout=20,check=False)
    for show in build(files):
        rows = show["episodes"]
        print(show["name"],len(rows),"playable,",sum(bool(r["image"]) for r in rows),"images")


if __name__ == "__main__":
    import sys
    os.umask(0o077)
    refresh("--refresh" in sys.argv)
