"""Build the Linux zipapp and, on Windows, a .NET bootstrap with the same sources."""
from pathlib import Path
import hashlib
import os
import subprocess
import tempfile
import zipfile

BASE=Path(__file__).resolve().parents[1]
DIST=BASE/"dist"
SOURCES="""
app/catalogue.py
app/config.py
app/controls.py
app/cues.py
app/detector.py
app/home.js
app/index.html
app/index_library.py
app/keyboard.py
app/living-room-tv.service
app/media.css
app/media.js
app/media_audio.py
app/media_index.py
app/media_player.py
app/playback.py
app/playback_bar.py
app/portable.py
app/portable_video.py
app/remote.html
app/remote.py
app/ridge.svg
app/room.css
app/room.js
app/streaming-tv.js
app/style.css
app/transport.py
app/tv.py
app/your-media-audio.service
app/youtube-tv.js
app/room_dialog.py
tests/test_core.py
tests/desktop_smoke.py
requirements.txt
installer/install.py
installer/Setup.cs
installer/build.py
README.md
LICENSE
.gitignore
""".split()


def build():
    DIST.mkdir(exist_ok=True)
    linux=DIST/"LivingRoom-Linux.run"
    files=[linux]
    with tempfile.TemporaryDirectory() as tmp:
        payload=Path(tmp)/"livingroom.pyz"
        with zipfile.ZipFile(payload,"w") as z:
            for path in [*SOURCES,"__main__.py"]:
                source=BASE/("installer/install.py" if path=="__main__.py" else path)
                if source.is_symlink() or BASE not in source.resolve().parents:
                    raise ValueError(path)
                info=zipfile.ZipInfo(path)
                info.compress_type=zipfile.ZIP_DEFLATED
                z.writestr(info,source.read_text(encoding="utf-8").encode("utf-8"))
        linux.write_bytes(b"#!/usr/bin/env python3\n"+payload.read_bytes())
        linux.chmod(0o755)
        if os.name=="nt":
            compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
            exe=DIST/"LivingRoom-Setup.exe"
            subprocess.run([str(compiler),"/nologo","/target:exe","/optimize+","/platform:anycpu",
                            "/out:"+str(exe),"/resource:"+str(payload)+",livingroom.pyz",
                            str(BASE/"installer/Setup.cs")],check=True)
            files.append(exe)
    for file in files:print(file.name,file.stat().st_size)
    sums="".join(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in files)
    (DIST/"SHA256SUMS").write_text(sums,encoding="ascii",newline="\n")


if __name__=="__main__":
    build()
