"""Measure exploration and capture real pseudoterminal frames on POSIX.

Screenshot capture uses an optional, separately installed Playwright/Chromium.
The demo and performance measurements require only the installed MindPort CLI.
"""

import argparse
import base64
import errno
import fcntl
import html
import json
import os
from pathlib import Path
import platform
import pty
import re
import select
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from examples.exploration_demo import prepare


class Terminal:
    def __init__(self, repo, env, width=112, height=27, mono=False):
        self.master, self.slave = pty.openpty()
        self.resize(width, height)
        # Round-trip the PTY defaults so the driver can normalize implicit speeds.
        termios.tcsetattr(self.slave, termios.TCSANOW, termios.tcgetattr(self.slave))
        self.initial = termios.tcgetattr(self.slave)
        clean_env = {key: value for key, value in env.items() if key not in ("CI", "NO_COLOR")}
        if mono:
            clean_env["NO_COLOR"] = "1"
        self.start = time.perf_counter()
        self.process = subprocess.Popen(["mindport", "ui"], cwd=repo, stdin=self.slave,
                                       stdout=self.slave, stderr=self.slave,
                                       env={**clean_env, "TERM": "xterm-256color"})
        self.data = b""
        self.first_frame = None

    def resize(self, width, height):
        self.width, self.height = width, height
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0))

    def send(self, data):
        self.data = b""
        os.write(self.master, data)

    def completed_frame(self, expected):
        expected = (expected,) if isinstance(expected, bytes) else expected
        for frame in reversed(self.data.split(b"\x1b[H\x1b[2J")[1:]):
            rows = frame.split(b"\n", self.height - 1)
            if len(rows) != self.height:
                continue
            footer = rows[-1]
            if frame.startswith(b"\x1b["):
                styled, reset, _ = footer.partition(b"\x1b[0m")
                if not reset:
                    continue
                rows[-1] = styled + reset
            else:
                text = footer.decode("utf-8", errors="replace")
                cells = 0
                for offset, char in enumerate(text, 1):
                    if not unicodedata.combining(char):
                        cells += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
                    if cells >= max(1, self.width - 1):
                        rows[-1] = text[:offset].encode("utf-8")
                        break
                else:
                    continue
            complete = b"\n".join(rows)
            if all(item in complete for item in expected):
                return complete.decode("utf-8")
        return None

    def frame(self, expected, timeout=10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not select.select([self.master], [], [], 0.1)[0]:
                continue
            try:
                self.data += os.read(self.master, 65536)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if frame := self.completed_frame(expected):
                if self.first_frame is None:
                    self.first_frame = time.perf_counter()
                return frame
        raise AssertionError(f"Expected {expected!r}, received {self.data[-1000:]!r}")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        os.close(self.master)
        os.close(self.slave)

    def close(self, interrupt=False, *, key=b"q", expected=None):
        if interrupt:
            self.data = b""
            self.process.send_signal(2)
        elif key is not None:
            self.send(key)
        # Some tty drivers block mode restoration until the master drains output.
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if select.select([self.master], [], [], 0.05)[0]:
                self.data += os.read(self.master, 65536)
                continue
            if self.process.poll() is not None:
                break
        result = self.process.wait(timeout=1)
        if expected is None:
            expected = 130 if interrupt else 0
        assert result == expected, (result, self.data[-1000:])
        restored = termios.tcgetattr(self.slave)
        # A zero input speed denotes the output speed. VMIN and VTIME only
        # affect noncanonical reads and can be normalized by the PTY driver.
        # Darwin sets PENDIN while switching back to canonical mode.
        # It describes the kernel's input queue and clears on the next read.
        pending_input = getattr(termios, "PENDIN", 0)
        assert restored[:3] == self.initial[:3], (restored, self.initial)
        assert (restored[3] ^ self.initial[3]) & ~pending_input == 0, (restored, self.initial)
        assert restored[5] == self.initial[5], (restored, self.initial)
        assert (restored[4] or restored[5]) == (self.initial[4] or self.initial[5]), (restored, self.initial)
        indices = set(range(len(self.initial[6])))
        if self.initial[3] & termios.ICANON:
            indices -= {termios.VMIN, termios.VTIME} - {termios.VEOF, termios.VEOL}
        assert all(restored[6][slot] == self.initial[6][slot] for slot in indices), (restored, self.initial)
        assert b"\x1b[0m\x1b[?2004l\x1b[?25h\x1b[?1049l" in self.data


def ansi_html(frame):
    """Convert only MindPort's emitted SGR color spans from captured stdout."""
    parts = re.split(r"\x1b\[([0-9;]+)m", frame.replace("\r", ""))
    result = [html.escape(parts[0])]
    for style, value in zip(parts[1::2], parts[2::2]):
        values = style.split(";")
        if len(values) == 10 and values[:2] == ["38", "2"] and values[5:7] == ["48", "2"]:
            foreground = ",".join(values[2:5])
            background = ",".join(values[7:10])
            result.append(f'<span style="color:rgb({foreground});background:rgb({background})">'
                          f"{html.escape(value)}</span>")
        else:
            result.append(html.escape(value))
    return "".join(result)


def screenshot(frames, output):
    from playwright.sync_api import sync_playwright

    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1300, "height": 650}, device_scale_factor=1)
        font = Path("/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf")
        font_style = ""
        if font.is_file():
            encoded = base64.b64encode(font.read_bytes()).decode("ascii")
            font_style = ("<style>@font-face { font-family: CaptureMono; src: url(data:font/ttf;base64,"
                          + encoded + "); }</style>")
        for name, frame in frames.items():
            page.set_content(font_style + '<body style="margin:0;background:#111827;color:#e5e7eb">'
                             '<pre style="display:inline-block;margin:0;padding:16px;font:'
                             '16px/21px CaptureMono, monospace">' + ansi_html(frame) + "</pre>")
            page.evaluate("document.fonts.ready")
            page.locator("pre").screenshot(path=str(output / f"{name}.png"))
        browser.close()


def exercise(base, output):
    repo, env, _ = prepare(base)
    with Terminal(repo, env) as terminal:
        frames = {"home": terminal.frame(b"Clarify test fixture ownership")}
        startup_ms = round((terminal.first_frame - terminal.start) * 1000, 2)
        terminal.send(b"\t")
        terminal.frame(b"MindPort / Repository")
        terminal.send(b"\x1b[Z")
        terminal.frame(b"MindPort / Home")
        terminal.send(b"2")
        terminal.frame(b"MindPort / Repository")
        terminal.send(b"/refresh_token\r")
        frames["search"] = terminal.frame(b"exact match")
        terminal.send(b"\r")
        frames["relationships"] = terminal.frame(b"Outgoing")
        assert "Incoming" in frames["relationships"]
        terminal.send(b"5")
        terminal.frame(b"Document cache ownership")
        terminal.send(b"6")
        frames["timeline"] = terminal.frame(b"user-reported")
        terminal.send(b"7")
        frames["context"] = terminal.frame(b"Resume")
        terminal.send(b"e")
        terminal.frame(b"Export new JSON handoff")
        terminal.send(str(base / "pty-handoff.json").encode() + b"\r")
        terminal.frame(b"Create a new JSON handoff")
        terminal.send(b"y")
        terminal.frame(b"Wrote")
        assert json.loads((base / "pty-handoff.json").read_bytes())["type"] == "handoff"
        terminal.send(b"t")
        assert "48;2;248;250;252" in terminal.frame(b"Theme: light")
        terminal.resize(54, 12)
        terminal.send(b"8")
        narrow = terminal.frame(b"Help")
        assert len(narrow.replace("\r", "").split("\n")) == 12
        terminal.close()
    with Terminal(repo, env, mono=True) as mono:
        frame = mono.frame(b"MindPort")
        assert not re.search(r"\x1b\[[0-9;]+m", frame)
        mono.close(interrupt=True)
    if output:
        screenshot(frames, output)
    return startup_ms


def benchmark(base, startup_ms):
    from mindport import explore, store

    repo, env, command = prepare(base)
    os.environ["MINDPORT_HOME"] = env["MINDPORT_HOME"]
    package = repo / "service"
    for number in range(1000):
        next_number = (number + 1) % 1000
        path = package / f"component_{number:04}.py"
        path.write_text(f"from . import component_{next_number:04}\n"
                        + "\n".join(f"def operation_{index}(value): return value"
                                    for index in range(12)), encoding="utf-8")
    command("scan")
    with store.connect(repo) as db:
        model = explore.Explorer(db, repo)
        cycles = 11

        def measure(fn):
            samples = []
            for _ in range(cycles):
                start = time.perf_counter()
                fn()
                samples.append((time.perf_counter() - start) * 1000)
            return {"median_ms": round(statistics.median(samples), 2),
                    "max_ms": round(max(samples), 2), "samples": cycles}

        results = {
            "graph_with_freshness_check": measure(lambda: explore.Explorer(db, repo)),
            "repository_map": measure(lambda: model.repository_map(3, 30)),
            "search": measure(lambda: model.search("operation_11", "symbol", 30)),
            "dependency_trace": measure(lambda: model.relationships("service/component_0000.py", "outgoing", 12, 30)),
            "impact": measure(lambda: model.impact(["service/auth.py"], 8, 30)),
            "cli_context": measure(lambda: command("resume", "--json", "--budget", "16384")),
            "cli_dashboard": measure(lambda: command("ui", "--snapshot")),
        }
    return {"environment": {"platform": platform.platform(), "python": platform.python_version(),
                            "visible_cpus": os.cpu_count(), "git": subprocess.check_output(
                                [shutil.which("git"), "--version"], text=True).strip()},
            "indexed_files": len(model.files), "graph_nodes": len(model.nodes),
            "resolved_imports": sum(map(len, model.outgoing.values())),
            "first_home_frame_ms_small_demo": startup_ms, "measurements": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--measurements", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        startup = exercise(base / "demo", args.screenshots)
        print(f"PTY traversal, resize, theme, export and tty restoration passed ({startup} ms to Home).")
        if args.measurements:
            results = benchmark(base / "benchmark", startup)
            args.measurements.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
