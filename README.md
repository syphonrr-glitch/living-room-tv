# Living Room TV

A full-screen launcher for a TV connected to a PC. Open **Your Media** to browse local episodes, resume a video and control playback with a gamepad. Pin a personal photo to the home screen, rename the room with an on-screen keyboard or switch to a USB **Capture Card**. No videos, accounts, streaming subscriptions, remote access credentials or personal settings are included.

## Install Living Room

| Platform | Download from [Releases](https://github.com/syphonrr-glitch/living-room-tv/releases/latest) | From a source checkout |
| --- | --- | --- |
| **Windows 11** · x64 | [Double-click the Windows BAT](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Windows.bat) | [Build-Windows.bat](Build-Windows.bat) |
| **Windows 11** · install directly | [Windows source ZIP](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Windows.zip) | [Install-Windows.cmd](Install-Windows.cmd) |
| **Linux** · x86-64 | [Linux installer](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Linux.run) | [Install-Linux.sh](Install-Linux.sh) |

[View checksums](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/SHA256SUMS) · [Windows 11 guide](#windows-11) · [Linux guide](#linux) · [Controller and TV setup](#use-your-tv) · [Phone remote](#remotes-and-support)

> **Security update for v1.1.0** — Microsoft Defender flagged `app/home.js` in the earlier packages. Leave those files quarantined. This release removes that component, handles navigation keys in the native host and checks app requests against an allowlist. Keep security software enabled. Stop if it reports a threat. A local build is unsigned and does not establish publisher trust.

Use a regular desktop account with internet access and around 2 GB of available disk space. Setup installs Qt, gamepad support, image processing, audio analysis, networking and FFmpeg tools into a per-user Python environment. Streaming requires one of the supported browsers.

## Windows 11

1. Download [LivingRoom-Windows.bat](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Windows.bat). This is the only file you need.
2. Double-click it. Setup verifies the release ZIP, checks for compatible 64-bit Python, builds the EXE locally and installs Living Room. Watch the progress window and respond to any Windows permission prompts.
3. Open **Living Room** from Start and choose your browser. The choice applies to all streaming services in this app.

If Python 3.10–3.14 with venv and pip support is missing, setup downloads [Python 3.14.11 for Windows x64](https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe) from python.org. It checks the pinned SHA-256 before running the installer for your account. It leaves PATH and file associations alone. Python remains installed if you remove Living Room.

To check the BAT yourself, compare `certutil -hashfile LivingRoom-Windows.bat SHA256` with [SHA256SUMS](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/SHA256SUMS). To build without installing the app, run `LivingRoom-Windows.bat --build-only`. This can still install Python. Builds go under `%LOCALAPPDATA%\LivingRoomBuilds`. If the .NET compiler is absent, normal setup installs from the verified source instead.

If you skipped the shortcut, launch Living Room with this command.

```bat
"%LOCALAPPDATA%\LivingRoom\venv\Scripts\pythonw.exe" "%LOCALAPPDATA%\LivingRoom\app\portable.py"
```

**Already have the source?** Extract the entire [Windows ZIP](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Windows.zip). In its LivingRoom folder, double-click **Install-Windows.cmd** to install directly with Python. Or run **Build-Windows.bat** for a local EXE in `dist`. These commands also work from the Code tab checkout.

```bat
Install-Windows.cmd --check
Install-Windows.cmd
```

The source installer checks Python automatically. `--check` only verifies an existing runtime and app files. Run `Install-Windows.cmd` without flags to set up missing prerequisites. The release BAT can reuse a matching `LivingRoom-Windows.zip` in the same folder. A failed checksum, incomplete extraction or missing file stops setup. Use files from one release. If a security tool reports a threat, stop and review it.

## Linux

Use a recent glibc distribution with a graphical session. Install prerequisites using the line for your system. Older distributions may need a newer Python or Qt runtime.

```sh
# Zorin 18, Ubuntu 24.04 or recent Debian
sudo apt install python3 python3-venv libxcb-cursor0 libxkbcommon-x11-0 libnss3 libegl1 libgl1 libpulse0
# Fedora
sudo dnf install python3 python3-pip xcb-util-cursor libxkbcommon-x11 nss libglvnd-egl pulseaudio-libs
# Arch Linux
sudo pacman -S --needed python python-pip xcb-util-cursor libxkbcommon-x11 nss libglvnd libpulse
```

Download [LivingRoom-Linux.run](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/LivingRoom-Linux.run) and [SHA256SUMS](https://github.com/syphonrr-glitch/living-room-tv/releases/download/v1.1.1/SHA256SUMS). In the download folder run

```sh
grep -F '  LivingRoom-Linux.run' SHA256SUMS | sha256sum -c - &&
chmod +x LivingRoom-Linux.run &&
./LivingRoom-Linux.run
```

When installing from the Code tab instead, open the extracted source folder in a terminal and run `sh Install-Linux.sh`. No root access is needed for the application itself.

Open Living Room in the applications menu or run

```sh
dir="$HOME/.local/share/living-room-tv-portable"
"$dir/venv/bin/python" "$dir/app/portable.py"
```

You can also run `python3.12 LivingRoom-Linux.run`. Both installers support `--prefix PATH` for a separate installation, `--no-shortcuts` for testing and `--extract NEW_FOLDER` to unpack just the sources. The Windows EXE also supports `--python PATH_TO_PYTHON_EXE` and `--quiet` to skip the final pause.

## Choose a browser

On first launch, select **Firefox**, **Opera**, **Microsoft Edge** or **Google Chrome**. The app detects installed browsers and remembers your choice in the local room profile. It never changes the operating system default or installs browsers. If none are available, select **Continue offline** to use local playback and capture.

* YouTube, Netflix, Disney+, Prime Video, Apple TV and Plex each open in a new browser window. YouTube History and Subscriptions share the YouTube preference. My List follows Netflix.
* Select **Customise → App browsers** to change the default or override an individual service. Choose **Use default browser** to remove an override.
* If the selected browser is removed, the picker reappears. Windows checks registered App Paths and common install locations. Linux checks executable names on PATH. Some sandboxed or portable installations may need a system launcher.
* The portable app uses normal browser windows and their own sign-ins. The optional native Linux TV host uses isolated TV profiles. Browser-specific video and DRM support still apply.

## Use your TV

* From **Capture Card**, press Up and select **Customise**. Choose **Room name** to type with the D-pad, stick, remote or keyboard. Use Shift, symbols, Delete or Clear, then Save. Back cancels. Photo, capture input and media folder selection stay inside the TV interface. Choose a JPG, PNG or WebP photo or one of the built-in scenes.
* Under **Devices and media**, open **Media folder**, choose a location, browse and select **Use this folder**. The initial location is `~/Videos`. Organise episodes as `Series Name S01E02 Episode Title.mkv` or `.mp4`. Other files appear as individual videos. Reopen Your Media after changing folders. Only use media and services you have permission to access.
* Select **Scan for intros and credits**. Supported South Park and Stranger Things episodes can fetch descriptions, ratings and artwork from [TVmaze](https://www.tvmaze.com/api). Other series use local filenames. Keep the app open during a scan. Large collections take time. Rerunning the scan reuses completed work.
* Intro detection uses chapters, locally computed audio features and recurring sequences within each season. Credits use chapter markers, visual patterns and repeated music. No media is uploaded for analysis. Detection is approximate. Some episodes have no reliable match or a different opening. The app offers **Skip intro** or **Next episode** only when there is a marker. Back dismisses a prompt. End-of-file autoplay is a separate toggle.
* Use arrows and Enter or D-pad and OK to navigate. During playback, Up opens the timeline. Left and Right seek, Down moves to the controls, and OK activates the selected button or a visible prompt. Back closes controls before leaving playback. Press Alt+H for home. On the portable host, F11 toggles fullscreen. Gamepad mappings vary by device.
* The native Linux host includes a TV keyboard for browser apps with L3 or Alt+K. A compatible USB video device is needed for capture. Some HDMI sources restrict capture and audio support depends on the device.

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

The smoke test creates temporary, silent video files. On a headless Linux test machine, install Xvfb and run `xvfb-run -a python tests/desktop_smoke.py` with the X11 libraries listed above. The local scan uses the selected library and skips online metadata. The build script uses an explicit file list to generate the Windows release BAT, source ZIP, Linux zipapp and SHA256SUMS in `dist/`. The release BAT pins the version and ZIP checksum. Publish the four files together on the matching Releases tag. On Windows, `python installer/build.py --exe-only` builds just the installer. Maintainers with a trusted code-signing certificate can put SignTool on PATH and add `--sign CERT_THUMBPRINT` for timestamped Authenticode signing and verification before checksumming. See [Microsoft’s signing guide](https://learn.microsoft.com/en-us/windows/win32/seccrypto/using-signtool-to-sign-a-file). For updates, close the app and rerun setup. To uninstall, remove the installation directory and its application menu shortcut. The separate data folder remains available for reinstalling.

### Optional native Linux TV host

The installers use the cross-platform Qt host. The alternative `app/tv.py` host is for an X11 or XWayland TV with GTK, WebKitGTK 4.1, Wnck, GStreamer, mpv, PulseAudio-compatible audio and a supported browser. For a Zorin 18 desktop with a browser already installed, run the following from the checkout.

```sh
sudo apt install python3-gi python3-gi-cairo python3-cairo python3-pil python3-requests python3-numpy gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-wnck-3.0 gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-gtk3 libxtst6 mpv ffmpeg pulseaudio-utils
/usr/bin/python3 app/tv.py
```

The example user service files in `app/` expect the native source files under `~/.local/share/living-room-tv`. They are optional. Check display selection, audio routing and input permissions on your machine before enabling autostart.

## License

Original code and artwork are available under the [MIT License](LICENSE). Dependencies retain their own licenses. Service names and trademarks belong to their owners. TVmaze metadata is provided under [CC BY-SA](https://www.tvmaze.com/api#licensing). Artwork and video remain subject to their respective rights. No media library is distributed.
