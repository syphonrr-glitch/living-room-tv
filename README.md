# Living Room TV

A full-screen launcher for a TV connected to a PC. Open **Your Media** to browse local episodes, resume a video and control playback with a gamepad. Pin a personal photo to the home screen, rename the room with an on-screen keyboard or switch to a USB **Capture Card**. No videos, accounts, streaming subscriptions, remote access credentials or personal settings are included.

[Windows setup](https://github.com/syphonrr-glitch/living-room-tv/raw/main/dist/LivingRoom-Setup.exe) · [Linux installer](https://github.com/syphonrr-glitch/living-room-tv/raw/main/dist/LivingRoom-Linux.run) · [SHA-256 checksums](dist/SHA256SUMS) · [Source ZIP](https://github.com/syphonrr-glitch/living-room-tv/archive/refs/heads/main.zip)

## Install

The installers include all application sources. They create a private Python environment, download binary packages from PyPI and add a **Living Room** shortcut to the applications menu. Use a 64-bit desktop and Python 3.12 with venv. The setup accepts 3.10–3.14 where compatible wheels are available. Allow several hundred MB for Qt, media tools and other dependencies. Use the app as a regular user. The Windows executable is unsigned. Compare the downloaded files against the checksum list before running them.

### Windows 10 or 11, x64

If needed, install Python from a PowerShell terminal and reopen the terminal.

```powershell
winget install -e --id Python.Python.3.12
```

Double-click the downloaded EXE, or run these commands from the download folder.

```powershell
Get-FileHash .\LivingRoom-Setup.exe -Algorithm SHA256
.\LivingRoom-Setup.exe
```

Use the Start menu or launch it directly.

```powershell
& "$env:LOCALAPPDATA\LivingRoom\venv\Scripts\pythonw.exe" "$env:LOCALAPPDATA\LivingRoom\app\portable.py"
```

### Linux desktop, x86-64

Use a recent glibc distribution with a graphical session. Install prerequisites using the line for your system. Older distributions may need a newer Python or Qt runtime.

```sh
# Zorin 18, Ubuntu 24.04 or recent Debian
sudo apt install python3 python3-venv libxcb-cursor0 libxkbcommon-x11-0 libnss3 libegl1 libgl1 libpulse0
# Fedora
sudo dnf install python3 python3-pip xcb-util-cursor libxkbcommon-x11 nss libglvnd-egl pulseaudio-libs
# Arch Linux
sudo pacman -S --needed python python-pip xcb-util-cursor libxkbcommon-x11 nss libglvnd libpulse
```

In the download folder run

```sh
sha256sum LivingRoom-Linux.run
chmod +x LivingRoom-Linux.run
./LivingRoom-Linux.run
```

Open Living Room in the applications menu or run

```sh
dir="$HOME/.local/share/living-room-tv-portable"
"$dir/venv/bin/python" "$dir/app/portable.py"
```

You can also run `python3.12 LivingRoom-Linux.run`. Both installers support `--prefix PATH` for a separate installation, `--no-shortcuts` for testing and `--extract NEW_FOLDER` to unpack just the sources. Windows also supports `--python PATH_TO_PYTHON_EXE` and `--quiet` to skip the final pause.

## Use your TV

* From **Capture Card**, press Up and select **Customise**. Choose **Room name** to type with the D-pad, stick, remote or keyboard. Use Shift, symbols, Delete or Clear, then Save. Back cancels. Photo, capture input and media folder selection stay inside the TV interface. Choose a JPG, PNG or WebP photo or one of the built-in scenes.
* Under **Devices and media**, open **Media folder**, choose a location, browse and select **Use this folder**. The initial location is `~/Videos`. Organise episodes as `Series Name S01E02 Episode Title.mkv` or `.mp4`. Other files appear as individual videos. Reopen Your Media after changing folders. Only use media and services you have permission to access.
* Select **Scan for intros and credits**. Supported South Park and Stranger Things episodes can fetch descriptions, ratings and artwork from [TVmaze](https://www.tvmaze.com/api). Other series use local filenames. Keep the app open during a scan. Large collections take time. Rerunning the scan reuses completed work.
* Intro detection uses chapters, locally computed audio features and recurring sequences within each season. Credits use chapter markers, visual patterns and repeated music. No media is uploaded for analysis. Detection is approximate. Some episodes have no reliable match or a different opening. The app offers **Skip intro** or **Next episode** only when there is a marker. Back dismisses a prompt. End-of-file autoplay is a separate toggle.
* Use arrows and Enter or D-pad and OK to navigate. During playback, Up opens the timeline. Left and Right seek, Down moves to the controls, and OK activates the selected button or a visible prompt. Back closes controls before leaving playback. Press Alt+H for home. On the portable host, F11 toggles fullscreen. Gamepad mappings vary by device.
* The portable host opens streaming links in the default browser. Your service login, region, codec, DRM and browser support apply. The native Linux host includes a separate Chrome profile, a TV keyboard for browser apps with L3 or Alt+K and integrated app navigation. A compatible USB video device is needed for capture. Some HDMI sources restrict capture and audio support depends on the device.

## Remotes and support

* USB remotes that send arrows, Enter, Back and media keys work like a keyboard. To try HDMI-CEC, connect a compatible adapter, install `cec-client` (the `cec-utils` package on Ubuntu) and turn on **HDMI-CEC** under Customise.
* On a trusted private network, select **Phone remote → Start**. Open the exact HTTP address displayed on the TV. Enter the eight-digit code on your phone within three minutes. Pairing accepts one client and at most six attempts. The session expires after four hours. **Stop** immediately disconnects it. The remote starts off. The connection uses unencrypted HTTP. Keep it on a trusted private network and never forward the port to the internet. Set `ROOM_REMOTE_IP` to a private IPv4 address of this computer if it chooses the wrong interface.
* Open **Troubleshoot** locally or **Diagnostics** on the paired phone for device, scan and playback status. The remote accepts a fixed set of control buttons. It does not provide a shell or stream the screen. Use Stop when finished.
* Settings, artwork, markers, history and local logs are kept in `~/.local/share/living-room-tv-data`. Override this with `ROOM_DATA` for an isolated profile. `ROOM_MEDIA` overrides the selected media folder. Keep your profile and logs private.

## Source and builds

```sh
git clone https://github.com/syphonrr-glitch/living-room-tv.git
cd living-room-tv
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app/portable.py --windowed
```

Windows PowerShell equivalent

```powershell
git clone https://github.com/syphonrr-glitch/living-room-tv.git
Set-Location living-room-tv
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app\portable.py --windowed
```

From an activated environment run

```sh
python -m unittest discover -s tests
python tests/desktop_smoke.py
python app/index_library.py --local-only
python installer/build.py
```

The smoke test creates temporary, silent video files. On a headless Linux test machine, install Xvfb and run `xvfb-run -a python tests/desktop_smoke.py` with the X11 libraries listed above. The local scan uses the selected library and skips online metadata. The build script reads an explicit file list and creates the Linux Python zipapp in `dist/`. On Windows it also uses the .NET Framework 4.x C# compiler to embed the same source archive in an EXE. For updates, close the app and rerun setup. To uninstall, remove the installation directory and its application menu shortcut. The separate data folder remains available for reinstalling.

### Optional native Linux TV host

The installers use the cross-platform Qt host. The alternative `app/tv.py` host is for an X11 or XWayland TV with GTK, WebKitGTK 4.1, Wnck, GStreamer, mpv, PulseAudio-compatible audio and Chrome. For a Zorin 18 desktop with Chrome already installed, run the following from the checkout.

```sh
sudo apt install python3-gi python3-gi-cairo python3-cairo python3-pil python3-requests python3-numpy gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-wnck-3.0 gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-gtk3 libxtst6 mpv ffmpeg pulseaudio-utils
/usr/bin/python3 app/tv.py
```

The example user service files in `app/` expect the native source files under `~/.local/share/living-room-tv`. They are optional. Check display selection, audio routing and input permissions on your machine before enabling autostart.

## License

Original code and artwork are available under the [MIT License](LICENSE). Dependencies retain their own licenses. Service names and trademarks belong to their owners. TVmaze metadata is provided under [CC BY-SA](https://www.tvmaze.com/api#licensing). Artwork and video remain subject to their respective rights. No media library is distributed.
