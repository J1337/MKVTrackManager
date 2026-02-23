"""
API module for PyWebView frontend-backend communication.
Exposes methods that can be called from JavaScript.
"""

import os
import sys
from pathlib import Path
from typing import Optional

import webview

# Add src directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from mkv_utils import (
    check_mkvtoolnix_installed,
    get_track_info,
    group_files_by_layout,
    scan_mkv_files,
    set_default_tracks,
)


class API:
    """API class exposed to the JavaScript frontend."""

    def __init__(self):
        self._window = None
        self._cancel_requested = False

    def set_window(self, window):
        """Set the webview window reference."""
        self._window = window

    def check_mkvtoolnix(self) -> dict:
        """
        Check if MKVToolNix is installed and accessible.

        Returns:
            dict: {
                "installed": bool,
                "mkvmerge_path": str or None,
                "mkvpropedit_path": str or None,
                "version": str or None,
                "error": str or None
            }
        """
        return check_mkvtoolnix_installed()

    def select_folder(self) -> dict:
        """
        Open a folder selection dialog.

        Returns:
            dict: {"path": str or None}
        """
        if not self._window:
            return {"path": None}

        try:
            result = self._window.create_file_dialog(
                webview.FOLDER_DIALOG
                if not hasattr(webview, "FileDialog")
                else webview.FileDialog.FOLDER,
                allow_multiple=False,
            )

            if result and len(result) > 0:
                return {"path": result[0]}
        except Exception as e:
            print(f"Error in select_folder: {e}")

        return {"path": None}

    def select_file(self) -> dict:
        """
        Open a file selection dialog for MKV files.

        Returns:
            dict: {"path": str or None}
        """
        if not self._window:
            return {"path": None}

        try:
            result = self._window.create_file_dialog(
                webview.OPEN_DIALOG
                if not hasattr(webview, "FileDialog")
                else webview.FileDialog.OPEN,
                allow_multiple=False,
                file_types=("MKV Files (*.mkv)",),
            )

            if result and len(result) > 0:
                return {"path": result[0]}
        except Exception as e:
            print(f"Error in select_file: {e}")

        return {"path": None}

    def scan_files(self, paths: list) -> dict:
        """
        Scan files or folders for MKV files and analyze their track layouts.

        Args:
            paths: List of file or folder paths.

        Returns:
            dict: {
                "groups": [...],
                "totalFiles": int,
                "error": str or None
            }
        """
        try:
            all_mkv_files = []
            base_folder = None

            for path in paths:
                if not os.path.exists(path):
                    continue

                if os.path.isfile(path):
                    if path.lower().endswith(".mkv"):
                        all_mkv_files.append(path)
                        if base_folder is None:
                            base_folder = os.path.dirname(path)
                else:
                    # It's a directory
                    if base_folder is None:
                        base_folder = path
                    mkv_files = scan_mkv_files(path, recursive=True)
                    all_mkv_files.extend(mkv_files)

            if not all_mkv_files:
                return {
                    "groups": [],
                    "totalFiles": 0,
                    "error": "No MKV files found in the selected location.",
                }

            # Get track info for each file
            file_tracks = []
            total = len(all_mkv_files)

            for i, filepath in enumerate(all_mkv_files):
                # Report progress via JS callback
                if self._window:
                    try:
                        filename = os.path.basename(filepath)
                        self._window.evaluate_js(
                            f'if(window.onScanProgress) window.onScanProgress({i + 1}, {total}, "{self._escape_js_string(filename)}")'
                        )
                    except Exception:
                        pass

                track_info = get_track_info(filepath)
                if track_info and not track_info.get("error"):
                    # Calculate relative path for display
                    if base_folder:
                        try:
                            rel_path = os.path.relpath(filepath, base_folder)
                        except ValueError:
                            rel_path = os.path.basename(filepath)
                    else:
                        rel_path = os.path.basename(filepath)

                    file_tracks.append(
                        {
                            "path": filepath,
                            "filename": os.path.basename(filepath),
                            "relativePath": rel_path,
                            "tracks": track_info,
                        }
                    )

            if not file_tracks:
                return {
                    "groups": [],
                    "totalFiles": 0,
                    "error": "Could not read track information from any MKV files.",
                }

            # Group files by track layout
            groups = group_files_by_layout(file_tracks)

            return {"groups": groups, "totalFiles": len(file_tracks), "error": None}

        except Exception as e:
            return {"groups": [], "totalFiles": 0, "error": str(e)}

    def apply_track_defaults(
        self,
        file_path: str,
        audio_track_id: Optional[int],
        subtitle_track_id: Optional[int],
    ) -> dict:
        """
        Apply default track settings to a single file.

        Args:
            file_path: Path to the MKV file.
            audio_track_id: Track ID to set as default audio (None to skip).
            subtitle_track_id: Track ID to set as default subtitle (None to skip).

        Returns:
            dict: {"success": bool, "error": str or None}
        """
        try:
            result = set_default_tracks(file_path, audio_track_id, subtitle_track_id)
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    def remux_file(
        self,
        file_path: str,
        audio_track_ids: list,
        subtitle_track_ids: list,
        default_audio_id: Optional[int],
        default_subtitle_id: Optional[int],
    ) -> dict:
        """
        Remux an MKV file, keeping only specified tracks and setting defaults.
        This creates a new file and replaces the original.

        Args:
            file_path: Path to the MKV file.
            audio_track_ids: List of audio track IDs to keep.
            subtitle_track_ids: List of subtitle track IDs to keep.
            default_audio_id: Track ID to set as default audio.
            default_subtitle_id: Track ID to set as default subtitle.

        Returns:
            dict: {"success": bool, "error": str or None}
        """
        try:
            from mkv_utils import remux_file as do_remux

            return do_remux(
                file_path,
                audio_track_ids,
                subtitle_track_ids,
                default_audio_id,
                default_subtitle_id,
            )
        except Exception as e:
            return {"success": False, "error": str(e)}

    def cancel_operation(self):
        """Request cancellation of the current operation."""
        self._cancel_requested = True

    def get_app_info(self) -> dict:
        """Get application information."""
        return {
            "name": "MKV Default Track Switcher",
            "version": "1.0.0",
            "description": "Set default audio and subtitle tracks for MKV files.",
        }

    def _escape_js_string(self, s: str) -> str:
        """Escape a string for safe use in JavaScript."""
        return (
            s.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
        )
