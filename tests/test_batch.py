import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from api import API
import mkv_utils as mkv


class BatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "movie.mkv"
        self.source.write_bytes(b"original")
        self.path = str(self.source)
        self.api = API()
        self.info = {
            "audioTracks": [{"id": 0, "isDefault": True}, {"id": 1, "isDefault": False}],
            "subtitleTracks": [],
            "error": None,
        }

    def test_skip_matching_defaults_and_refuse_stale_layout(self):
        with patch.object(mkv, "get_track_info", return_value=self.info), patch.object(
            subprocess, "run"
        ) as run:
            result = self.api.apply_track_defaults(self.path, 0, None)
            self.assertTrue(result["unchanged"])
            self.assertFalse(self.api.apply_track_defaults(self.path, 1, None, "old")["success"])
            self.assertFalse(self.api.remux_file(self.path, [0], [], 0, None, "old")["success"])
            run.assert_not_called()

    def test_external_edit_during_remux_survives(self):
        def remux(cmd, *args, **kwargs):
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"output")
            self.source.write_bytes(b"external change")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        output = dict(self.info, audioTracks=self.info["audioTracks"][:1])
        with patch.object(mkv, "get_track_info", side_effect=[self.info, output]), patch.object(
            mkv, "run_remux", side_effect=remux
        ):
            result = self.api.remux_file(self.path, [0], [], 0, None)
        self.assertIn("Source changed", result["error"])
        self.assertEqual(self.source.read_bytes(), b"external change")
        self.assertEqual(list(self.source.parent.iterdir()), [self.source])

    def test_refresh_only_reuses_unchanged_results_once_and_in_order(self):
        files = [self.source.parent / f"{i}.mkv" for i in range(12)]
        for path in files:
            path.touch()
            self.api._validated[str(path)] = (mkv.file_stamp(path), self.info)
        files[3].write_bytes(b"changed")
        paths = list(map(str, files))
        with patch("api.get_track_info", return_value=self.info) as identify:
            result = self.api.scan_files(paths + paths, True)
            identify.assert_called_once_with(paths[3])
            self.assertEqual([f["path"] for f in result["groups"][0]["files"]], paths)
            identify.reset_mock()
            self.api.scan_files(paths, True)
            self.assertEqual(identify.call_count, len(paths))

    @unittest.skipUnless(shutil.which("mkvmerge") and shutil.which("mkvpropedit"), "MKVToolNix unavailable")
    def test_real_edit_remux_and_refresh(self):
        one = self.source.with_suffix(".srt")
        two = self.source.with_name("two.srt")
        for path in (one, two):
            path.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf8")
        subprocess.run(["mkvmerge", "-q", "-o", self.path, one, two], check=True)
        window = Mock()
        self.api.set_window(window)
        group = self.api.scan_files([self.path])["groups"][0]
        result = self.api.apply_track_defaults(self.path, None, 1, group["id"])
        self.assertTrue(result["success"], result)
        self.assertTrue(mkv.get_track_info(self.path)["subtitleTracks"][1]["isDefault"])
        result = self.api.remux_file(self.path, [], [1], None, 1, group["id"])
        self.assertTrue(result["success"], result)
        self.assertTrue(window.run_js.called)
        with patch("api.get_track_info", wraps=mkv.get_track_info) as identify:
            refreshed = self.api.scan_files([self.path], True)
            identify.assert_not_called()
        self.assertEqual(refreshed, self.api.scan_files([self.path]))
        self.assertEqual(len(refreshed["groups"][0]["subtitleTracks"]), 1)
