"""Stream mkvmerge --gui-mode output while retaining bounded diagnostics."""

import re
import subprocess
from concurrent.futures import ThreadPoolExecutor


CRITICAL_WARNINGS = ("unknown exception", "damaged file structure")
_TAIL_SIZE = 64 * 1024
_OVERLAP = max(map(len, CRITICAL_WARNINGS)) - 1
_PROGRESS = re.compile(rb"#GUI#progress ([0-9]{1,3})%")


def _drain(stream, process, progress=None):
    tail = bytearray()
    warnings = set()
    overlap = ""
    last = -1
    try:
        # Cap individual reads too, even when a diagnostic lacks a newline.
        while chunk := stream.readline(8192):
            tail.extend(chunk)
            if len(tail) > _TAIL_SIZE:
                del tail[:-_TAIL_SIZE]

            # Keep structural failures even if later output displaces them.
            text = overlap + chunk.decode("utf-8", errors="replace").lower()
            warnings.update(w for w in CRITICAL_WARNINGS if w in text)
            overlap = text[-_OVERLAP:]

            if progress is not None:
                match = _PROGRESS.fullmatch(chunk.strip())
                if match:
                    percent = int(match[1])
                    if last < percent <= 100:
                        progress(percent)
                        last = percent
    except BaseException:
        # Wake wait() immediately if a reader or the callback fails.
        process.kill()
        raise

    output = tail.decode("utf-8-sig", errors="replace")
    for warning in sorted(warnings):
        if warning not in output.lower():
            output += "\n" + warning
    return output


def run_remux(cmd, progress, *, timeout, **kwargs):
    """Report integer percentages on the stdout reader thread, then reap mkvmerge."""
    with ThreadPoolExecutor(max_workers=2) as readers, subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs
    ) as process:
        try:
            stdout = readers.submit(_drain, process.stdout, process, progress)
            stderr = readers.submit(_drain, process.stderr, process)
            code = process.wait(timeout=timeout)
            return subprocess.CompletedProcess(cmd, code, stdout.result(), stderr.result())
        except BaseException:
            # Kill before joining the readers so blocked reads reach EOF.
            process.kill()
            raise
