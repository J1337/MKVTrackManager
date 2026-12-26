"""
MKV utility functions for reading track info and modifying default flags.
Uses mkvmerge for reading and mkvpropedit for writing.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

if __package__:
    from .remux_progress import CRITICAL_WARNINGS, run_remux
else:
    from remux_progress import CRITICAL_WARNINGS, run_remux

# Hide console window on Windows for subprocess calls
SUBPROCESS_FLAGS = {}
if sys.platform == "win32":
    SUBPROCESS_FLAGS["creationflags"] = subprocess.CREATE_NO_WINDOW


def _find_tool(name: str) -> Optional[str]:
    """Respect PATH, then check standard Windows installs without changing PATH."""
    found = shutil.which(name)
    if found or sys.platform != "win32":
        return found
    for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(key)
        if root:
            candidate = Path(root) / "MKVToolNix" / f"{name}.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def check_mkvtoolnix_installed() -> dict:
    """
    Check if MKVToolNix (mkvmerge and mkvpropedit) is installed and accessible.

    Returns:
        dict: {
            "installed": bool,
            "mkvmerge_path": str or None,
            "mkvpropedit_path": str or None,
            "version": str or None,
            "error": str or None
        }
    """
    result = {
        "installed": False,
        "mkvmerge_path": None,
        "mkvpropedit_path": None,
        "version": None,
        "error": None,
    }

    # Find mkvmerge
    mkvmerge_path = _find_tool("mkvmerge")
    if not mkvmerge_path:
        result["error"] = (
            "mkvmerge not found. Please install MKVToolNix from https://mkvtoolnix.download"
        )
        return result

    result["mkvmerge_path"] = mkvmerge_path

    # Find mkvpropedit
    mkvpropedit_path = _find_tool("mkvpropedit")
    if not mkvpropedit_path:
        result["error"] = (
            "mkvpropedit not found. Please install MKVToolNix from https://mkvtoolnix.download"
        )
        return result

    result["mkvpropedit_path"] = mkvpropedit_path

    # Get version
    try:
        proc = subprocess.run(
            [mkvmerge_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            **SUBPROCESS_FLAGS,
        )
        if proc.returncode == 0:
            result["version"] = proc.stdout.strip().split("\n")[0]
            result["installed"] = True
        else:
            result["error"] = f"mkvmerge returned error: {proc.stderr}"
    except subprocess.TimeoutExpired:
        result["error"] = "mkvmerge timed out"
    except Exception as e:
        result["error"] = f"Error running mkvmerge: {str(e)}"

    return result


def get_track_info(file_path: str) -> Optional[dict]:
    """
    Read track information from an MKV file using mkvmerge -J.

    Args:
        file_path: Path to the MKV file.

    Returns:
        dict or None: Track information dict, or None if error.
        {
            "audioTracks": [
                {
                    "id": int,
                    "name": str or None,
                    "language": str or None,
                    "codec": str,
                    "channels": str or None,
                    "isDefault": bool,
                    "isForced": bool
                },
                ...
            ],
            "subtitleTracks": [
                {
                    "id": int,
                    "name": str or None,
                    "language": str or None,
                    "codec": str,
                    "isDefault": bool,
                    "isForced": bool
                },
                ...
            ],
            "error": str or None
        }
    """
    try:
        proc = subprocess.run(
            [_find_tool("mkvmerge") or "mkvmerge", "-J", file_path],
            capture_output=True,
            # mkvmerge emits UTF-8 JSON even on Windows with a legacy code page.
            encoding="utf-8-sig",
            errors="replace",
            timeout=30,
            **SUBPROCESS_FLAGS,
        )

        if not proc.stdout or not proc.stdout.strip():
            return {
                "audioTracks": [],
                "subtitleTracks": [],
                "error": proc.stderr or "mkvmerge returned no track information",
            }

        if proc.returncode != 0:
            return {"audioTracks": [], "subtitleTracks": [], "error": proc.stderr or proc.stdout}

        data = json.loads(proc.stdout)

        audio_tracks = []
        subtitle_tracks = []

        for track in data.get("tracks", []):
            track_type = track.get("type")
            props = track.get("properties", {})

            track_info = {
                "id": track.get("id"),
                "name": props.get("track_name"),
                "language": props.get("language"),
                "codec": track.get("codec"),
                "isDefault": props.get("default_track", False),
                "isForced": props.get("forced_track", False),
            }

            if track_type == "audio":
                # Get audio channel info
                channels = props.get("audio_channels")
                if channels:
                    channel_map = {1: "1.0", 2: "2.0", 6: "5.1", 8: "7.1"}
                    track_info["channels"] = channel_map.get(channels, f"{channels}ch")
                else:
                    track_info["channels"] = None
                audio_tracks.append(track_info)

            elif track_type == "subtitles":
                subtitle_tracks.append(track_info)

        return {
            "audioTracks": audio_tracks,
            "subtitleTracks": subtitle_tracks,
            "error": None,
        }

    except json.JSONDecodeError as e:
        return {
            "audioTracks": [],
            "subtitleTracks": [],
            "error": f"Failed to parse mkvmerge output: {e}",
        }
    except subprocess.TimeoutExpired:
        return {"audioTracks": [], "subtitleTracks": [], "error": "mkvmerge timed out"}
    except Exception as e:
        return {"audioTracks": [], "subtitleTracks": [], "error": str(e)}


def scan_mkv_files(folder_path: str, recursive: bool = True) -> list:
    """
    Scan a folder for MKV files.

    Args:
        folder_path: Path to the folder to scan.
        recursive: If True, scan subdirectories recursively.

    Returns:
        list: List of absolute paths to MKV files.
    """
    mkv_files = []
    folder = Path(folder_path)

    if recursive:
        for root, _, files in os.walk(folder):
            for file in files:
                if file.lower().endswith(".mkv"):
                    mkv_files.append(str(Path(root) / file))
    else:
        for item in folder.iterdir():
            if item.is_file() and item.suffix.lower() == ".mkv":
                mkv_files.append(str(item))

    return sorted(mkv_files)


def get_track_layout_signature(track_info: dict) -> str:
    """
    Generate a signature string representing the track layout.
    Files with the same signature have identical track structures.

    Args:
        track_info: Track info dict from get_track_info().

    Returns:
        str: Layout signature string.
    """
    audio_sigs = []
    for t in track_info.get("audioTracks", []):
        sig = f"a:{t.get('id')}|{t.get('language')}|{t.get('codec')}|{t.get('channels')}|{t.get('name')}"
        audio_sigs.append(sig)

    sub_sigs = []
    for t in track_info.get("subtitleTracks", []):
        sig = f"s:{t.get('id')}|{t.get('language')}|{t.get('codec')}|{t.get('name')}"
        sub_sigs.append(sig)

    # Keep the source order. A batch is safe only when track IDs and positions
    # match in every file.
    return "||".join(audio_sigs + sub_sigs)


def group_files_by_layout(file_tracks: list) -> list:
    """
    Group files by their track layout.

    Args:
        file_tracks: List of dicts with "path", "filename", and "tracks" keys.

    Returns:
        list: List of group dicts, each containing:
            {
                "id": str,
                "files": [{"path": str, "filename": str, "relativePath": str}, ...],
                "audioTracks": [...],
                "subtitleTracks": [...],
                "currentDefaultAudio": int or None,
                "currentDefaultSubtitle": int or None
            }
    """
    groups_map = {}

    for file_info in file_tracks:
        tracks = file_info.get("tracks", {})
        if tracks.get("error"):
            continue

        signature = get_track_layout_signature(tracks)

        if signature not in groups_map:
            # Find current defaults
            current_default_audio = None
            current_default_subtitle = None

            for track in tracks.get("audioTracks", []):
                if track.get("isDefault"):
                    current_default_audio = track.get("id")
                    break

            for track in tracks.get("subtitleTracks", []):
                if track.get("isDefault"):
                    current_default_subtitle = track.get("id")
                    break

            groups_map[signature] = {
                "id": signature,
                "files": [],
                "audioTracks": tracks.get("audioTracks", []),
                "subtitleTracks": tracks.get("subtitleTracks", []),
                "currentDefaultAudio": current_default_audio,
                "currentDefaultSubtitle": current_default_subtitle,
            }

        groups_map[signature]["files"].append(
            {
                "path": file_info.get("path"),
                "filename": file_info.get("filename"),
                "relativePath": file_info.get("relativePath")
                or file_info.get("filename"),
            }
        )

    return list(groups_map.values())


def file_stamp(path):
    stat = os.stat(path)
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def set_default_tracks(
    file_path: str,
    default_audio_id: Optional[int] = None,
    default_subtitle_id: Optional[int] = None,
    *,
    expected_layout: Optional[str] = None,
) -> dict:
    """
    Set default flags for audio and subtitle tracks using mkvpropedit.
    This modifies the file in-place without remuxing.

    Args:
        file_path: Path to the MKV file.
        default_audio_id: Track ID to set as default audio (None to skip).
        default_subtitle_id: Track ID to set as default subtitle (None to skip).

    Returns:
        dict: {"success": bool, "error": str or None}
    """
    # First get current track info
    track_info = get_track_info(file_path)
    if track_info.get("error"):
        return {"success": False, "error": track_info["error"]}
    if expected_layout is not None and get_track_layout_signature(track_info) != expected_layout:
        return {"success": False, "error": "Track layout changed. Reload the file before editing."}

    cmd = [_find_tool("mkvpropedit") or "mkvpropedit", file_path]

    # Only edit flags that actually change. Track selectors are one-based per type.
    for key, prefix, selected in (
        ("audioTracks", "a", default_audio_id),
        ("subtitleTracks", "s", default_subtitle_id),
    ):
        if selected is None:
            continue
        tracks = track_info[key]
        if not any(track["id"] == selected for track in tracks):
            return {"success": False, "error": "Selected track no longer exists."}
        for idx, track in enumerate(tracks, 1):
            desired = track["id"] == selected
            if bool(track.get("isDefault")) != desired:
                cmd.extend(["--edit", f"track:{prefix}{idx}", "--set", f"flag-default={int(desired)}"])

    if len(cmd) == 2:
        return {"success": True, "error": None, "unchanged": True}

    try:
        proc = subprocess.run(
            cmd, capture_output=True, encoding="utf-8", errors="replace",
            timeout=60, **SUBPROCESS_FLAGS
        )

        if proc.returncode == 0:
            return {"success": True, "error": None}
        else:
            return {"success": False, "error": proc.stderr or proc.stdout or "mkvpropedit failed"}

    except subprocess.TimeoutExpired:
        return {"success": False, "error": "mkvpropedit timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def remux_file(
    file_path: str,
    audio_track_ids: list,
    subtitle_track_ids: list,
    default_audio_id: Optional[int] = None,
    default_subtitle_id: Optional[int] = None,
    *,
    expected_layout: Optional[str] = None,
    progress=None,
) -> dict:
    """
    Remux an MKV file, keeping only specified tracks and setting defaults.
    Uses mkvmerge to create a new file, then replaces the original.

    Args:
        file_path: Path to the MKV file.
        audio_track_ids: List of audio track IDs to keep.
        subtitle_track_ids: List of subtitle track IDs to keep.
        default_audio_id: Track ID to set as default audio.
        default_subtitle_id: Track ID to set as default subtitle.

    Returns:
        dict: {"success": bool, "error": str or None}
    """
    # Recheck the source before committing a potentially long remux.
    try:
        source_stamp = file_stamp(file_path)
    except OSError as e:
        return {"success": False, "error": str(e)}
    track_info = get_track_info(file_path)
    if track_info.get("error"):
        return {"success": False, "error": track_info["error"]}
    if expected_layout is not None and get_track_layout_signature(track_info) != expected_layout:
        return {"success": False, "error": "Track layout changed. Reload the file before editing."}

    # Build mkvmerge command
    # Create temp file in same directory to ensure same filesystem (for rename)
    file_dir = os.path.dirname(file_path)
    file_name = os.path.basename(file_path)
    temp_handle, temp_path = tempfile.mkstemp(
        prefix=f".{file_name}.", suffix=".remux.tmp", dir=file_dir
    )
    os.close(temp_handle)
    os.remove(temp_path)

    # mkvmerge command structure:
    # mkvmerge -o output [global options] [per-file options] input_file
    # Track selection and default flags are per-file options that come BEFORE the input file

    # AV1 support is standard in current MKVToolNix releases. The old
    # ``--engage enable_av1`` option now causes mkvmerge to reject the command.
    cmd = [_find_tool("mkvmerge") or "mkvmerge", "-o", temp_path]

    # Audio tracks: keep only specified
    if audio_track_ids:
        cmd.extend(
            ["--audio-tracks", ",".join(str(track_id) for track_id in audio_track_ids)]
        )
    else:
        cmd.extend(["--no-audio"])

    # Subtitle tracks: keep only specified
    if subtitle_track_ids:
        cmd.extend(
            [
                "--subtitle-tracks",
                ",".join(str(track_id) for track_id in subtitle_track_ids),
            ]
        )
    else:
        cmd.extend(["--no-subtitles"])

    # Set default flags BEFORE the input file (they are per-source-file options)
    # Use --default-track TID:bool format
    for track in track_info.get("audioTracks", []):
        if track["id"] in audio_track_ids:
            flag = "yes" if track["id"] == default_audio_id else "no"
            cmd.extend(["--default-track", f"{track['id']}:{flag}"])

    for track in track_info.get("subtitleTracks", []):
        if track["id"] in subtitle_track_ids:
            flag = "yes" if track["id"] == default_subtitle_id else "no"
            cmd.extend(["--default-track", f"{track['id']}:{flag}"])

    # Add input file LAST
    cmd.append(file_path)

    try:
        if progress is not None:
            proc = run_remux([cmd[0], "--gui-mode", *cmd[1:]], progress, timeout=600, **SUBPROCESS_FLAGS)
        else:
            proc = subprocess.run(
                cmd, capture_output=True, encoding="utf-8", errors="replace",
                timeout=600, **SUBPROCESS_FLAGS
            )

        output_lower = f"{proc.stdout}\n{proc.stderr}".lower()
        has_critical_warning = any(text in output_lower for text in CRITICAL_WARNINGS)

        # Accept return code 0 (success) or 1 (warnings) if no critical warnings
        if proc.returncode in (0, 1) and not has_critical_warning:
            # Verify the output file exists and has reasonable size
            if os.path.exists(temp_path):
                original_size = os.path.getsize(file_path)
                new_size = os.path.getsize(temp_path)

                # New file should be at least 10% of original (sanity check)
                if new_size < original_size * 0.1:
                    os.remove(temp_path)
                    return {
                        "success": False,
                        "error": f"Output file too small ({new_size} bytes vs {original_size} bytes original). Aborting to prevent data loss.",
                    }

                # Confirm that mkvmerge can read the result and that it contains
                # the requested number of audio and subtitle tracks.
                output_info = get_track_info(temp_path)
                if output_info.get("error"):
                    os.remove(temp_path)
                    return {
                        "success": False,
                        "error": "The remuxed file failed validation. The original file was preserved.",
                    }
                if (
                    len(output_info.get("audioTracks", [])) != len(audio_track_ids)
                    or len(output_info.get("subtitleTracks", []))
                    != len(subtitle_track_ids)
                ):
                    os.remove(temp_path)
                    return {
                        "success": False,
                        "error": "The remuxed file has an unexpected track count. The original file was preserved.",
                    }
                if default_audio_id is not None and sum(
                    bool(track.get("isDefault"))
                    for track in output_info.get("audioTracks", [])
                ) != 1:
                    os.remove(temp_path)
                    return {
                        "success": False,
                        "error": "The remuxed file has an unexpected default audio track. The original file was preserved.",
                    }
                if default_subtitle_id is not None and sum(
                    bool(track.get("isDefault"))
                    for track in output_info.get("subtitleTracks", [])
                ) != 1:
                    os.remove(temp_path)
                    return {
                        "success": False,
                        "error": "The remuxed file has an unexpected default subtitle track. The original file was preserved.",
                    }

                # Keep the original in place until a single same-directory
                # replacement. A second copy or rollback rename is unnecessary.
                try:
                    with open(temp_path, "r+b") as output:
                        os.fsync(output.fileno())
                    output_stamp = file_stamp(temp_path)
                    if file_stamp(file_path) != source_stamp:
                        raise OSError("Source changed during processing. Reload the file.")
                    os.replace(temp_path, file_path)
                except OSError as e:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                    return {
                        "success": False,
                        "error": f"Failed to save the remuxed file: {e}",
                    }
                return {
                    "success": True, "error": None,
                    "validated": (output_stamp, output_info),
                }
            else:
                return {
                    "success": False,
                    "error": "mkvmerge did not create output file",
                }
        else:
            # Return code != 0 or critical warning detected
            if os.path.exists(temp_path):
                os.remove(temp_path)

            if has_critical_warning:
                return {
                    "success": False,
                    "error": "mkvmerge reported file structure issues. Original file preserved.",
                }
            return {
                "success": False,
                "error": proc.stderr or proc.stdout or "mkvmerge failed",
            }

    except subprocess.TimeoutExpired:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return {"success": False, "error": "mkvmerge timed out (file may be too large)"}
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return {"success": False, "error": str(e)}
