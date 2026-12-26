import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from remux_progress import run_remux


class RemuxProgressTests(unittest.TestCase):
    def test_reports_live_monotonic_percentages(self):
        script = """
import pathlib, sys, time
for value in ('0', '27', '27', '22', '999', 'bad'):
    print('#GUI#progress ' + value + '%', flush=True)
while not pathlib.Path(sys.argv[1]).exists():
    time.sleep(0.01)
print('#GUI#progress 100%')
print('#GUI#progress 100%')
"""
        with tempfile.TemporaryDirectory() as folder:
            signal = Path(folder) / "continue"
            updates = []

            def progress(value):
                updates.append(value)
                if value == 27:
                    signal.touch()

            result = run_remux([sys.executable, "-c", script, signal], progress, timeout=5)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(updates, [0, 27, 100])

    def test_keeps_structural_warnings_and_limits_both_streams(self):
        script = """
import sys
for stream, warning in [(sys.stdout, 'Damaged file structure'), (sys.stderr, 'Unknown exception')]:
    stream.buffer.write(b'x' * 8190 + warning.encode() + b'x' * 300000 + b'\\xffend')
sys.exit(1)
"""
        result = run_remux([sys.executable, "-c", script], self.fail, timeout=5)
        self.assertEqual(result.returncode, 1)
        self.assertIn("damaged file structure", result.stdout.lower())
        self.assertIn("unknown exception", result.stderr.lower())
        for stream in (result.stdout, result.stderr):
            self.assertLess(len(stream), 66000)
            self.assertIn("�end", stream)

    def test_timeout_and_callback_failure_reap_process(self):
        popen = subprocess.Popen
        children = []

        def start(*args, **kwargs):
            children.append(popen(*args, **kwargs))
            return children[-1]

        def fail(value):
            raise RuntimeError("callback failed")

        script = "import time; print('#GUI#progress 1%', flush=True); time.sleep(15)"
        with patch("remux_progress.subprocess.Popen", start):
            for callback, timeout, error in (
                (lambda value: None, 0.2, subprocess.TimeoutExpired),
                (fail, 5, RuntimeError),
            ):
                with self.subTest(error=error), self.assertRaises(error):
                    run_remux([sys.executable, "-c", script], callback, timeout=timeout)
                child = children[-1]
                self.assertIsNotNone(child.returncode)
                self.assertTrue(child.stdout.closed)
                self.assertTrue(child.stderr.closed)

    @unittest.skipUnless(shutil.which("mkvmerge"), "mkvmerge unavailable")
    def test_real_mkvmerge(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.srt"
            source.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
            output = Path(folder) / "output.mkv"
            updates = []
            result = run_remux(
                ["mkvmerge", "--gui-mode", "-o", output, source],
                updates.append,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertGreater(output.stat().st_size, 0)
            self.assertEqual(updates[-1], 100)


if __name__ == "__main__":
    unittest.main()
