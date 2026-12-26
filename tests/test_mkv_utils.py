import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import mkv_utils


def track_info(audio=None, subtitles=None):
    return {
        "audioTracks": audio or [],
        "subtitleTracks": subtitles or [],
        "error": None,
    }


class ToolDiscoveryTests(unittest.TestCase):
    def test_windows_install_without_path(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "MKVToolNix"
            folder.mkdir()
            for name in ("mkvmerge", "mkvpropedit"):
                (folder / f"{name}.exe").touch()
            with patch.object(sys, "platform", "win32"), patch.dict(
                os.environ, {"ProgramW6432": "", "ProgramFiles": root}
            ), patch.object(mkv_utils.shutil, "which", return_value=None):
                for name in ("mkvmerge", "mkvpropedit"):
                    self.assertEqual(mkv_utils._find_tool(name), str(folder / f"{name}.exe"))


class TrackInfoTests(unittest.TestCase):
    def test_reads_utf8_track_name(self):
        run = subprocess.run
        payload = '{"tracks":[{"type":"subtitles","properties":{"track_name":"日本語"}}]}'

        def emit_metadata(command, **kwargs):
            script = f"import sys; sys.stdout.buffer.write({payload.encode('utf-8')!r})"
            return run([sys.executable, "-c", script], **kwargs)

        with patch.object(subprocess, "run", side_effect=emit_metadata):
            info = mkv_utils.get_track_info("movie.mkv")

        self.assertIsNone(info["error"])
        self.assertEqual(info["subtitleTracks"][0]["name"], "日本語")

    def test_missing_output_reports_mkvmerge_error(self):
        for output in (None, "", "  "):
            with self.subTest(output=output), patch.object(subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, output, "")
                info = mkv_utils.get_track_info("movie.mkv")
                self.assertIn("mkvmerge", info["error"])


class TrackGroupingTests(unittest.TestCase):
    def test_signature_keeps_track_order_and_ids(self):
        first = track_info(
            audio=[
                {
                    "id": 1,
                    "language": "eng",
                    "codec": "AAC",
                    "channels": "2.0",
                    "name": None,
                },
                {
                    "id": 2,
                    "language": "jpn",
                    "codec": "AAC",
                    "channels": "2.0",
                    "name": None,
                },
            ]
        )
        reordered = track_info(audio=list(reversed(first["audioTracks"])))

        self.assertNotEqual(
            mkv_utils.get_track_layout_signature(first),
            mkv_utils.get_track_layout_signature(reordered),
        )

    def test_group_keeps_relative_path(self):
        info = track_info(audio=[{"id": 1, "isDefault": True}])
        groups = mkv_utils.group_files_by_layout(
            [
                {
                    "path": "C:/shows/season/file.mkv",
                    "filename": "file.mkv",
                    "relativePath": "season/file.mkv",
                    "tracks": info,
                }
            ]
        )

        self.assertEqual(groups[0]["files"][0]["relativePath"], "season/file.mkv")


class RemuxTests(unittest.TestCase):
    def test_remux_uses_supported_options_and_validates_output(self):
        source_info = track_info(
            audio=[{"id": 1}, {"id": 2}], subtitles=[{"id": 3}]
        )
        output_info = track_info(
            audio=[{"id": 0, "isDefault": True}],
            subtitles=[{"id": 1, "isDefault": True}],
        )

        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "movie.mkv")
            with open(source, "wb") as file:
                file.write(b"x" * 100)

            captured_command = []

            def run_mkvmerge(command, **_kwargs):
                captured_command.extend(command)
                with open(command[2], "wb") as output:
                    output.write(b"y" * 80)
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(
                mkv_utils, "get_track_info", side_effect=[source_info, output_info]
            ), patch.object(
                mkv_utils.subprocess, "run", side_effect=run_mkvmerge
            ), patch.object(mkv_utils.shutil, "copy2") as copy:
                result = mkv_utils.remux_file(source, [1], [3], 1, 3)

            self.assertTrue(result["success"])
            copy.assert_not_called()
            self.assertEqual(os.listdir(directory), ["movie.mkv"])
            self.assertNotIn("--engage", captured_command)
            self.assertIn("--audio-tracks", captured_command)
            self.assertEqual(Path(source).read_bytes(), b"y" * 80)

    def test_remux_preserves_original_if_commit_fails_or_is_interrupted(self):
        info = track_info(audio=[{"id": 1, "isDefault": True}])
        for step, error in [
            ("fsync", OSError("disk full")),
            ("replace", PermissionError("file in use")),
            ("replace", KeyboardInterrupt()),
        ]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "movie.mkv"
                source.write_bytes(b"original")

                def run_mkvmerge(command, **_kwargs):
                    Path(command[2]).write_bytes(b"new video")
                    return subprocess.CompletedProcess(command, 0, "", "")

                with patch.object(mkv_utils, "get_track_info", return_value=info), patch.object(
                    subprocess, "run", side_effect=run_mkvmerge
                ), patch.object(os, step, side_effect=error):
                    if isinstance(error, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            mkv_utils.remux_file(str(source), [1], [], 1, None)
                    else:
                        result = mkv_utils.remux_file(str(source), [1], [], 1, None)
                        self.assertFalse(result["success"])
                        self.assertIn(str(error), result["error"])
                        self.assertEqual(os.listdir(directory), ["movie.mkv"])

                self.assertEqual(source.read_bytes(), b"original")
                self.assertEqual(mkv_utils.scan_mkv_files(directory), [str(source)])

    def test_remux_preserves_original_on_structural_warning(self):
        source_info = track_info(audio=[{"id": 1}], subtitles=[])

        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "movie.mkv")
            original = b"x" * 100
            with open(source, "wb") as file:
                file.write(original)

            def run_mkvmerge(command, **_kwargs):
                with open(command[2], "wb") as output:
                    output.write(b"y" * 80)
                return subprocess.CompletedProcess(
                    command, 1, "", "Error: damaged file structure"
                )

            with patch.object(
                mkv_utils, "get_track_info", return_value=source_info
            ), patch.object(mkv_utils.subprocess, "run", side_effect=run_mkvmerge):
                result = mkv_utils.remux_file(source, [1], [], 1, None)

            self.assertFalse(result["success"])
            self.assertEqual(Path(source).read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
