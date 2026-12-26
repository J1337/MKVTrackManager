# MKV Track Manager

Set the default audio and subtitle tracks in MKV files or remove tracks you don’t want. You can edit one file or multiple files at once.

## Requirements

- Windows 10 or 11

### MKVToolNix (required)

If you already have MKVToolNix installed, skip ahead to [Download](#download).

Otherwise, [download and install MKVToolNix for Windows](https://mkvtoolnix.download/downloads.html#windows) before opening MKV Track Manager.

## Download

[Download mkv-trackmanager.exe](https://github.com/J1337/MKVTrackManager/releases/latest/download/mkv-trackmanager.exe) · [View release notes](https://github.com/J1337/MKVTrackManager/releases/latest)

MKV Track Manager is a portable application. No installation is required. Double-click the downloaded file to start the app.

## How to use it

Drag files or folders into the window, or click **Select File** or **Select Folder**.

![MKV Track Manager showing where to drop files or folders](docs/start.png)

Files with the same audio and subtitle tracks appear together. Each group has its own settings, and your choices apply to every file in that group.

- **Choose a default.** Click the audio or subtitle track you want to use by default. You can still switch to any other track you keep during playback.
- **Remove a track.** Hover over it and click **×**. The track will appear crossed out. Click **+** to undo that choice.
- **Keep only a few tracks.** Click **Remove all** in the audio or subtitle list, then click **+** beside each track you want to keep. The first track you restore becomes the default.

![Japanese audio and English subtitles selected as defaults, with Spanish subtitles marked for removal](docs/tracks.png)

Review each group, then click **Apply Changes**. **This permanently removes crossed-out tracks from the original files.**

Changing defaults is usually quick. Removing tracks takes longer because the app rewrites each file without re-encoding the video.

<details>
<summary>Run from source or build the Windows app</summary>

Install MKVToolNix and Python 3.11, then download or clone this repository. To run the app from source, open PowerShell in the project folder and run these commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

To build the Windows executable, close the app and run these commands in the same folder.

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --clean "MKV Track Manager.spec"
```

The executable is saved as `dist\MKV Track Manager.exe`.

</details>

[License (GPL v3)](LICENSE)
