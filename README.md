# MKV Default Track Switcher

A simple desktop application to set default audio and subtitle tracks for MKV files, with the option to remove unwanted tracks.

## Features

- **Select a single MKV file or an entire folder** (scans recursively through subfolders)
- **Automatic grouping** — Files with identical track layouts are grouped together for batch processing
- **Set default tracks** — Choose which audio and subtitle tracks should be the default
- **Remove unwanted tracks** — Delete tracks you don't need (e.g., foreign language subtitles)
- **Smart UI** — Handle multiple groups with different track layouts in a single session
- **Fast metadata changes** — Setting defaults is instant (no re-encoding)
- **Dark mode UI**

## How It Works

The app uses two tools from MKVToolNix under the hood:

| Operation | Tool Used | Speed | What Happens |
|-----------|-----------|-------|--------------|
| **Change defaults only** | `mkvpropedit` | Instant (~milliseconds) | Only modifies metadata flags in the file header |
| **Remove tracks** | `mkvmerge` | Slower (~3-10 seconds per file) | Remuxes the file, creating a new copy with only selected tracks |

### Why the speed difference?

- **`mkvpropedit`** edits the file in-place — it just flips a few bytes in the header
- **`mkvmerge`** has to read the entire file and write a new one with only the tracks you want to keep

For a typical 1-2GB episode, remuxing takes about 3-10 seconds depending on your disk speed.

## Requirements

### MKVToolNix (Required)

This application requires [MKVToolNix](https://mkvtoolnix.download/) to be installed on your system.

**Installation:**

- **Windows**: Download and install from https://mkvtoolnix.download/downloads.html#windows
- **macOS**: `brew install mkvtoolnix` or download from the website
- **Linux**: Available in most package managers:
  - Ubuntu/Debian: `sudo apt install mkvtoolnix`
  - Fedora: `sudo dnf install mkvtoolnix`
  - Arch: `sudo pacman -S mkvtoolnix-cli`

Make sure `mkvmerge` and `mkvpropedit` are available in your system PATH. You can verify by running:

```bash
mkvmerge --version
mkvpropedit --version
```

## Installation

### Option 1: Use the Standalone Executable (Recommended)

Download `MKV Default Track Switcher.exe` from the releases — no installation required, just double-click to run.

### Option 2: Run from Source

1. Clone or download this repository

2. Create a virtual environment (recommended):
   ```bash
   python -m venv venv
   ```

3. Activate the virtual environment:
   - Windows: `venv\Scripts\activate`
   - macOS/Linux: `source venv/bin/activate`

4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

5. Run the application:
   ```bash
   python main.py
   ```

## Usage

### Basic Workflow

1. Click **"Select File"** to choose a single MKV file, or **"Select Folder"** to choose a folder containing MKV files
2. The app will scan all MKV files and group them by their track layout
3. For each group, you'll see:
   - The number of files in that group
   - A list of audio tracks with language, codec, and channel info
   - A list of subtitle tracks with language and format info
4. **To set defaults:** Click on the track you want as the default (radio button selection)
5. **To remove tracks:** Hover over a track and click the ✕ icon — the track will be grayed out and marked for removal
6. Click **"Apply Changes"** to update all files
7. Progress will show details like `Processing 5/12: filename.mkv` as it works

### Tips

- **Just changing defaults?** This is instant — the app uses `mkvpropedit` which only modifies metadata
- **Removing tracks?** This takes a few seconds per file since the entire file needs to be remuxed
- **Files with structural issues?** Some files may fail to remux. You can still change their defaults — just don't remove any tracks
- **Large batches?** The app handles them fine. A 24-episode season with track removal takes about 1-2 minutes

## Building the Executable

To create a standalone executable:

```bash
pip install pyinstaller
pyinstaller --clean "MKV Track Changer.spec"
```

The executable will be created in the `dist` folder.

## Project Structure

```
MKVDefaultTrackSwitcher/
├── main.py              # Application entry point
├── requirements.txt     # Python dependencies
├── README.md            # This file
├── LICENSE              # GPL v3 License
├── MKV Default Track Switcher.spec  # PyInstaller configuration
├── src/
│   ├── __init__.py      # Package marker
│   ├── api.py           # Python API exposed to JavaScript frontend
│   └── mkv_utils.py     # MKV file operations (mkvmerge/mkvpropedit wrappers)
└── ui/
    ├── index.html       # Main UI structure
    ├── styles.css       # Dark mode styles
    └── app.js           # Frontend JavaScript logic
```

## Troubleshooting

### "MKVToolNix not found" error

Make sure MKVToolNix is installed and the executables are in your PATH:

- On Windows, the installer should add them automatically. If not, add `C:\Program Files\MKVToolNix` to your PATH
- On macOS/Linux, you may need to restart your terminal after installation

### Track removal fails but changing defaults works

Some MKV files have minor structural issues that prevent remuxing. The app will show an error like:

> "File has structural issues. Try changing defaults without removing tracks."

This means:
- The original file has some internal corruption (but is still playable)
- You can still change the default tracks — just keep all tracks checked
- If you need to remove tracks, try re-downloading the file or remuxing it with another tool first

### Antivirus warning when running the executable

PyInstaller-generated executables are sometimes flagged as false positives. You can:

- Add an exception in your antivirus software
- Run from source instead using `python main.py`

## License

This project is licensed under the GNU General Public License v3.0 - see the [LICENSE](LICENSE) file for details.

This means you are free to use, modify, and distribute this software, but any modifications must also be open-sourced under the same license.

### Third-Party Software

This application requires [MKVToolNix](https://mkvtoolnix.download/), which is also GPL-licensed. MKVToolNix is not bundled with this application - users must install it separately.