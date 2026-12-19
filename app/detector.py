"""Local opening and credits analysis. Only time ranges leave the feature cache."""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess

import numpy as np

RATE = 4
from cues import identity


def run(binary, args, timeout=150):
    target = os.environ.get("ROOM_"+binary.upper()) or shutil.which(binary) or binary
    return subprocess.check_output([target, *map(str,args)],timeout=timeout,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


def details(path):
    result = run("ffprobe",["-v","error","-show_entries","format=duration:chapter=start_time,end_time:chapter_tags=title","-of","json",path])
    data = json.loads(result)
    duration = float(data["format"]["duration"])
    chapters = [(round(float(c["start_time"]),2),round(float(c["end_time"]),2),
                 c.get("tags",{}).get("title","")) for c in data.get("chapters",[])]
    return duration, chapters


def features(path, offset, length):
    # Quarter-second log-frequency embeddings, insensitive to the track level.
    data = run("ffmpeg",["-v","error","-ss",offset,"-threads",1,"-i",path,"-t",length,
                         "-map","0:a:0","-vn","-sn","-ac",1,"-ar",4000,"-f","s16le","-"])
    samples = np.frombuffer(data,dtype="<i2")
    frames = samples[:len(samples)//1000*1000].reshape(-1,1000)
    bins = np.unique(np.geomspace(7,490,37).astype(int))
    out = []
    win = np.hanning(1000)
    for start in range(0,len(frames),256):
        batch = frames[start:start+256] * win
        power = abs(np.fft.rfft(batch))**2
        bands = np.add.reduceat(power,bins,axis=1)[:,:-1]
        out.append(np.log1p(bands / np.diff(bins)))
    return np.vstack(out).astype(np.float32)


def extract(path,cache):
    cache.mkdir(parents=True,exist_ok=True)
    target=cache/(identity(path)+".npz")
    if target.is_file():
        return target
    duration,chapters=details(path)
    head=features(path,0,min(duration, 1140 if duration>2000 else 420))
    offset=max(0,int(duration)-255)
    tail=features(path,offset,270)
    tmp=target.with_suffix(f".{os.getpid()}.tmp")
    with tmp.open("wb") as f:
        np.savez(f,head=head.astype("f2"),tail=tail.astype("f2"),offset=offset,
                 duration=duration,chapters=json.dumps(chapters))
    tmp.replace(target)
    return target

def labelled(chapters, duration):
    marks={}
    for start,end,label in chapters:
        if start<duration*.5 and 8<=end-start<=180 and re.fullmatch(
            r"(intro|opening(?: credits| titles| sequence)?|title sequence|main titles?)",label.strip(),re.I):
            marks["intro"]=[start,end]
        if start>duration*.65 and re.fullmatch(r"(?:(?:end|closing) )?credits?",label.strip(),re.I):
            marks.setdefault("credits",start)
    return marks


def normalise(values):
    """Remove stationary EQ and slow level changes before comparing recordings."""
    a=values.astype(np.float32)
    a-=a.mean(axis=1,keepdims=True)
    integral=np.vstack([np.zeros((1,a.shape[1])),np.cumsum(a,axis=0,dtype=np.float64)])
    idx=np.arange(len(a))
    lo=np.maximum(idx-12,0)
    hi=np.minimum(idx+13,len(a))
    a-=(integral[hi]-integral[lo])/(hi-lo)[:,None]
    return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),2)


def align(left,right):
    # Vote for an offset, then locate the longest sustained run at that offset.
    n=1<<(len(left)+len(right)-1).bit_length()
    scores=np.fft.irfft((np.fft.rfft(left,n,axis=0)*np.fft.rfft(right,n,axis=0).conj()).sum(1),n)
    result=None
    for index in np.argsort(scores)[-5:]:
        lag=int(index) if index<n//2 else int(index)-n
        i,j=max(lag,0),max(-lag,0)
        span=min(len(left)-i,len(right)-j)
        if span<48:
            continue
        values=(left[i:i+span]*right[j:j+span]).sum(axis=1)
        smooth=np.convolve(values,np.ones(20)/20,"same")
        regions=np.flatnonzero(np.diff(np.r_[False,recurring(smooth),False])).reshape(-1,2)
        runs=[]
        for a,b in regions:
            if runs and a-runs[-1][1]<12:
                runs[-1][1]=b
            else:
                runs.append([a,b])
        for a,b in runs:
            confidence=float(values[a:b].mean())
            if 44<=b-a<=720 and confidence>.44:
                candidate=(round(confidence*(b-a),3),int(i+a)/RATE,int(i+b)/RATE,int(j+a)/RATE,int(j+b)/RATE)
                if not result or candidate>result:
                    result=candidate
    return result


def vectors(path,cache):
    with np.load(cache/(identity(path)+".npz"),allow_pickle=False) as f:
        return normalise(f["head"]), normalise(f["tail"]), int(f["offset"]), float(f["duration"]), json.loads(str(f["chapters"]))


def chapter_prior(chapters,duration):
    marks=labelled(chapters,duration)
    # A common short first/second chapter is a candidate, never a fixed skip.
    for a,b,_ in chapters[:3]:
        if 29<b-a<37 and duration<1900 and len(chapters)>=4:
            marks.setdefault("intro",[a,b])
    if len(chapters)>=4 and 18<=duration-chapters[-1][0]<=156:
        marks.setdefault("credits",chapters[-1][0])
    return marks


def markfile(path,cache):
    return cache/(identity(path)+".json")


def read_marks(path,cache):
    try:
        marks=json.loads(markfile(path,cache).read_text())
        if not isinstance(marks,dict):return {}
        return marks
    except (OSError,ValueError):
        return {}


def write_marks(path,cache,marks):
    dest=markfile(path,cache)
    temp=dest.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(marks,sort_keys=True))
    temp.replace(dest)


def recurring(values):
    """Fit a two-centroid classifier to this episode pair, rejecting weak matches."""
    centers=np.array([np.median(values),np.max(values)])
    for _ in range(12):
        labels=values>centers.mean()
        if not labels.any() or labels.all():
            break
        fitted=np.array([values[~labels].mean(),values[labels].mean()])
        if np.allclose(fitted,centers,atol=.001):
            break
        centers=fitted
    return values>max(.29,min(.43,centers.mean()))


def visual_credits(path,duration):
    # Decode only keyframes. Sparse bright text on near-black must persist.
    start=max(0,int(duration)-(225 if duration>1800 else 88))
    binary=os.environ.get("ROOM_FFMPEG","ffmpeg")
    proc=subprocess.run([binary,"-hide_banner","-nostdin","-ss",str(start),"-threads","1",
        "-skip_frame","nokey","-i",str(path),"-an","-sn","-vf",
        "scale=160:90:flags=fast_bilinear,format=gray,showinfo","-fps_mode","passthrough",
        "-f","rawvideo","-"],capture_output=True,timeout=100,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    times=re.findall(rb"pts_time:\s*(-?[0-9.]+)",proc.stderr)
    frames=np.frombuffer(proc.stdout,dtype=np.uint8).reshape(-1,90,160)
    samples=[]
    for t,x in zip(times,frames):
        ink=(x>100).mean()
        text=(x<24).mean()>.78 and .002<ink<.16
        samples.append((start+float(t),text))
    for i,(when,text) in enumerate(samples):
        if not text or not duration*.65<when<duration-10:
            continue
        window=[v for sec,v in samples[i:] if sec<=when+23]
        later=[v for _,v in samples[i:]]
        sustained=(sum(window)>=4 and np.mean(window)>=.73) or (len(window)<4 and len(later)>=5 and sum(later[:5])>=4)
        if sustained and np.mean(later)>.52:
            return round(when,2)


def seed(path,cache):
    marks=read_marks(path,cache)
    if marks.get("checked"):
        return marks
    duration,chapters=details(path)
    result=chapter_prior(chapters,duration)
    if "credits" not in result:
        credit=visual_credits(path,duration)
        if credit:
            result["credits"]=credit
    result.update(marks)
    result["checked"]=True
    write_marks(path,cache,result)
    return result


def learn(group,cache):
    """Fit a recurring sequence model within a season, then transfer the strongest match."""
    batch={}
    for path in group:
        if (cache/(identity(path)+".npz")).is_file():
            batch[path]=vectors(path,cache)
    votes={p:[] for p in batch}
    for i,(path,(a,_,_,_,_)) in enumerate(batch.items()):
        # A small reference set bounds work even for long seasons.
        for ref in list(batch)[:min(i,4)]:
            pair=align(a,batch[ref][0])
            if pair:
                score,start,end,b,c=pair
                votes[path].append((score,start,end))
                votes[ref].append((score,b,c))
    lengths=[max(v)[2]-max(v)[1] for v in votes.values() if v]
    # Some end cards use a bright design. Confirm a matching end theme across episodes.
    for path,(_,tail,offset,duration,_) in batch.items():
        marks=read_marks(path,cache)
        if marks.get("credits"):continue
        for ref in list(batch)[:4]:
            if ref==path:continue
            pair=align(tail,batch[ref][1])
            if pair and pair[0]>48 and pair[2]-pair[1]>17 and pair[1]+offset>duration-120 and pair[2]+offset>duration-15:
                marks["credits"]=pair[1]+offset
                write_marks(path,cache,marks)
                break
    if not lengths:
        return
    prototype=float(np.median(lengths))
    for path,options in votes.items():
        if not options:continue
        score,start,end=max(options)
        if end-start<max(12,.72*prototype) or score<30:continue
        _,_,_,duration,chapters=batch[path]
        if end>duration*.49:continue
        marks=read_marks(path,cache)
        if not labelled(chapters,duration).get("intro"):
            # Tune the inexact audio boundaries to nearby edit points.
            for a,b,_ in chapters:
                if abs(a-start)<3: start=a
                if abs(b-end)<4: end=b
            if start<2:start=0
            if marks.get("intro") and abs(marks["intro"][1]-end)<6:
                start,end=marks["intro"]
            marks["intro"]=[round(start,2),round(end,2)]
            marks["learned"]=True
            write_marks(path,cache,marks)


def analyse(groups,cache):
    cache.mkdir(parents=True,exist_ok=True)
    for group in groups:
        for p in group:
            try:
                seed(p,cache)
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                print("Chapter scan skipped",type(exc).__name__,flush=True)
    for group in groups:
        if len(group)<2:continue
        for i,p in enumerate(group):
            try:
                extract(p,cache)
                if i==2 or i==len(group)-1:learn(group[:i+1],cache)
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                print("Audio scan skipped",type(exc).__name__,flush=True)
