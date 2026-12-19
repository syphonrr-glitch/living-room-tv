"""Build the Linux zipapp and, on Windows, a .NET bootstrap with the same sources."""
from pathlib import Path
import hashlib
import argparse
import shutil
import os
import subprocess
import tempfile
import zipfile

BASE=Path(__file__).resolve().parents[1]
DIST=BASE/"dist"
VERSION="v1.1.1"
SOURCES="""
app/catalogue.py
app/config.py
app/controls.py
app/cues.py
app/detector.py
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
app/screen.js
app/commands.py
Install-Windows.cmd
installer/source.sha256
installer/Release.bat.in
Build-Windows.bat
Install-Linux.sh
.gitattributes
installer/Runtime.cmd
app/browsers.py
tests/test_browsers.py
""".split()


def sign(exe,thumbprint):
    signer=shutil.which("signtool.exe")
    if not signer:raise SystemExit("Add the Windows SDK SignTool folder to PATH.")
    subprocess.run([signer,"sign","/sha1",thumbprint,"/fd","SHA256","/tr","http://timestamp.digicert.com",
                    "/td","SHA256","/d","Living Room TV",str(exe)],check=True)
    subprocess.run([signer,"verify","/pa","/v",str(exe)],check=True)


def build():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sign",metavar="CERT_THUMBPRINT",help="Sign with a Windows certificate in the current user's store")
    parser.add_argument("--exe-only",action="store_true",help="Build the Windows installer from verified local source")
    args=parser.parse_args()
    if args.exe_only and os.name!="nt":parser.error("The EXE build requires Windows.")
    if args.sign and os.name!="nt":parser.error("SignTool requires Windows.")
    DIST.mkdir(exist_ok=True)
    manifest=[]
    for path in SOURCES:
        if path.startswith("app/") or path in {"LICENSE","requirements.txt"}:
            source=BASE/path
            if source.is_symlink() or BASE not in source.resolve().parents:raise ValueError(path)
            digest=hashlib.sha256(source.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            manifest.append(digest+"  "+path+"\n")
    checksum_file=BASE/"installer/source.sha256"
    if args.exe_only:
        if checksum_file.read_text(encoding="ascii")!="".join(manifest):
            raise SystemExit("Source verification failed. Nothing built.")
    else:
        checksum_file.write_text("".join(manifest),encoding="ascii",newline="\n")
    windows=DIST/"LivingRoom-Windows.zip"
    linux=DIST/"LivingRoom-Linux.run"
    files=[]
    with tempfile.TemporaryDirectory() as tmp:
        payload=Path(tmp)/"livingroom.pyz"
        with zipfile.ZipFile(payload,"w") as z, zipfile.ZipFile(Path(tmp)/"source.zip","w") as win:
            for path in [*SOURCES,"__main__.py"]:
                source=BASE/("installer/install.py" if path=="__main__.py" else path)
                if source.is_symlink() or BASE not in source.resolve().parents:
                    raise ValueError(path)
                info=zipfile.ZipInfo(path)
                info.compress_type=zipfile.ZIP_DEFLATED
                data=source.read_text(encoding="utf-8").encode("utf-8")
                if path.endswith((".cmd",".bat")):data=data.replace(b"\n",b"\r\n")
                z.writestr(info,data)
                if path!="__main__.py":
                    win.writestr(zipfile.ZipInfo("LivingRoom/"+path),data,compress_type=zipfile.ZIP_DEFLATED)
        if not args.exe_only:
            windows.write_bytes((Path(tmp)/"source.zip").read_bytes())
            digest=hashlib.sha256(windows.read_bytes()).hexdigest()
            bat=DIST/"LivingRoom-Windows.bat"
            template=(BASE/"installer/Release.bat.in").read_text(encoding="ascii")
            bat.write_bytes(template.replace("@VERSION@",VERSION).replace("@SHA256@",digest).replace("\n","\r\n").encode("ascii"))
            linux.write_bytes(b"#!/usr/bin/env python3\n"+payload.read_bytes())
            linux.chmod(0o755)
            files.extend([bat,windows,linux])
        if args.exe_only or args.sign:
            compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
            exe=Path(tmp)/"LivingRoom-Setup.exe"
            if not compiler.is_file():raise SystemExit("Missing .NET Framework 4.x C# compiler.")
            subprocess.run([str(compiler),"/nologo","/target:exe","/optimize+","/platform:anycpu",
                            "/out:"+str(exe),"/resource:"+str(payload)+",livingroom.pyz",
                            str(BASE/"installer/Setup.cs")],check=True)
            if args.sign:sign(exe,args.sign)
            target=DIST/exe.name
            shutil.copy2(exe,target)
            files.append(target)
    for file in files:print(file.name,file.stat().st_size)
    sums="".join(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in files)
    (DIST/("Setup.sha256" if args.exe_only else "SHA256SUMS")).write_text(sums,encoding="ascii",newline="\n")


if __name__=="__main__":
    build()
