"""Living Room per-user setup. Also the entry point in each installer."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

WINDOWS=os.name=="nt"
DEFAULT=(Path(os.environ["LOCALAPPDATA"])/"LivingRoom" if WINDOWS else
         Path.home()/".local/share/living-room-tv-portable")


def run(*args,**kwargs):
    subprocess.run(list(map(str,args)),check=True,**kwargs)


def shortcuts(prefix,exe):
    if WINDOWS:
        script="""
$ErrorActionPreference='Stop'
$target=[Environment]::GetFolderPath('Programs')
$link=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $target 'Living Room.lnk'))
$link.TargetPath=$env:ROOM_EXEC
$link.Arguments='"'+$env:ROOM_ENTRY+'"'
$link.WorkingDirectory=$env:ROOM_HOME
$link.Save()
"""
        run(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe",
            "-NoProfile","-NonInteractive","-Command",script,
            env=dict(os.environ,ROOM_EXEC=str(exe),ROOM_ENTRY=str(prefix/"app/portable.py"),ROOM_HOME=str(prefix)))
    else:
        menu=Path.home()/".local/share/applications"
        menu.mkdir(exist_ok=True,parents=True)
        def quote(path):
            return '"'+str(path).replace("%","%%").replace("\\","\\\\\\\\").replace('"','\\\\"').replace("$","\\\\$").replace(chr(96),"\\\\"+chr(96))+'"'
        command=quote(exe)+" "+quote(prefix/"app/portable.py")
        (menu/"living-room-tv.desktop").write_text("[Desktop Entry]\nType=Application\nName=Living Room\n"
             "Categories=AudioVideo;Player;\nIcon=video-display\nTerminal=false\nExec="+command+"\n",encoding="utf-8")


def install(src,args):
    if sys.platform.startswith("linux") and (os.environ.get("QT_QPA_PLATFORM")=="xcb" or not os.environ.get("WAYLAND_DISPLAY")):
        import ctypes
        try:ctypes.CDLL("libxcb-cursor.so.0")
        except OSError:raise SystemExit("Install libxcb-cursor0 (Ubuntu/Debian) or xcb-util-cursor (Fedora/Arch) then rerun setup.")
    dest=args.prefix.expanduser().resolve()
    marker=dest/".living-room-install"
    if dest.is_dir() and any(dest.iterdir()) and not marker.is_file():
        raise SystemExit("Choose an empty install directory with --prefix.")
    if any(c in str(dest) for c in "\n\r"):raise SystemExit("Invalid install path")
    dest.mkdir(parents=True,exist_ok=True)
    marker.touch()
    env=dest/"venv"
    print("Installing Living Room in",dest,flush=True)
    run(sys.executable,"-I","-m","venv",env)
    py=env/("Scripts/python.exe" if WINDOWS else "bin/python")
    run(py,"-I","-m","pip","install","--disable-pip-version-check","--only-binary=:all:",
        "--no-input","-r",src/"requirements.txt")
    run(py,"-c","import sys;sys.path.insert(0,'app');import portable,detector,PIL,requests,pygame",cwd=src)
    shutil.copytree(src/"app",dest/"app",dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    shutil.copy2(src/"LICENSE",dest)
    exe=py.with_name("pythonw.exe") if WINDOWS else py
    if not args.no_shortcuts:
        shortcuts(dest,exe)
        print("Open Living Room from your applications menu.")
    print('Launch with "{}" "{}"'.format(exe,dest/"app/portable.py"))


def main():
    parser=argparse.ArgumentParser(description="Install Living Room for the current user.")
    parser.add_argument("--prefix",type=Path,default=DEFAULT)
    parser.add_argument("--no-shortcuts",action="store_true")
    parser.add_argument("--extract",type=Path,metavar="DIRECTORY",help="Extract sources without installing")
    args=parser.parse_args()
    if not (3,10)<=sys.version_info[:2]<=(3,14):
        raise SystemExit("Use Python 3.10 to 3.14 (3.12 recommended).")
    if not WINDOWS and os.getuid()==0 and not args.extract:
        raise SystemExit("Run setup as your desktop user without sudo.")
    with tempfile.TemporaryDirectory() as temp:
        src=Path(temp)
        if zipfile.is_zipfile(sys.argv[0]):
            with zipfile.ZipFile(sys.argv[0]) as z:z.extractall(src)
        else:
            src=Path(__file__).resolve().parents[1]
        if args.extract:
            if args.extract.exists():raise SystemExit("Choose a new folder for --extract.")
            if src!=Path(temp):raise SystemExit("This is already a source checkout.")
            shutil.copytree(src,args.extract,ignore=shutil.ignore_patterns("__main__.py"))
            print("Extracted to",args.extract)
        else:install(src,args)


if __name__=="__main__":
    main()
