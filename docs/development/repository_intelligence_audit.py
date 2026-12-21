"""Run independent installed-CLI retrieval, PTY and performance verification."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import select
import shutil
import statistics
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_intelligence_audit import Fixture, relevance
from explorer_evidence import Terminal, screenshot


# Strip only the application's documented SGR sequences. Any other escape in
# an actual frame is a failure, including untrusted cursor, link or OSC bytes.
SGR = re.compile(r"\x1b\[(?:0|38;2;\d+;\d+;\d+;48;2;\d+;\d+;\d+)m")


def assert_inert(frame):
    display = re.sub(r"\r+\n", "\n", SGR.sub("", frame))
    invalid = [repr(display[max(0, index - 16):index + 18]) for index, char in enumerate(display)
               if char in ("\x1b", "\x07", "\b", "\r", "\u202e")]
    assert not invalid, invalid


def verify_frame_boundaries():
    terminal = Terminal.__new__(Terminal)
    terminal.width, terminal.height = 17, 2
    redraw = b"\x1b[H\x1b[2J"
    complete = "\x1b[38;2;1;2;3;48;2;4;5;6mAudit frame     \x1b[0m\r\n" + (
        "\x1b[38;2;1;2;3;48;2;4;5;6mComplete footer \x1b[0m"
    )
    for next_write in (b"\x1b", b"\x1b[H", redraw + b"partial"):
        terminal.data = redraw + complete.encode() + next_write
        assert terminal.completed_frame(b"Audit frame") == complete
    terminal.data = redraw + complete.encode()[:-2]
    assert terminal.completed_frame(b"Audit frame") is None


def run_terminal(fixture, destination):
    f = fixture
    task, unrelated = f.memory()
    display = "DisplayAudit \x1b[2J\x1b]52;invalid\x07\x1b]8;invalid\x07\r\b\u202e"
    f.cli("task", "decision", display, "--file", "engine/core.py")
    f.cli("evidence", "--command", display, "--outcome", display)
    f.cli("checkpoint", "--summary", display, "--completed", "Reviewed independent evidence")
    f.write(".env", "password=terminal_audit_secret_canary\n")
    f.write("engine/canary.py", "password = 'terminal_audit_content_canary'\n")
    f.cli("scan")
    frames = {}
    with Terminal(f.root, f.env, width=116, height=27) as tty:
        def observe(key, expected, name=None):
            if key is not None:
                tty.send(key)
            frame = tty.frame(expected, timeout=20)
            assert_inert(frame)
            assert "terminal_audit_secret_canary" not in frame
            assert "terminal_audit_content_canary" not in frame
            if name is not None:
                frames[name] = frame
            return frame

        observe(None, b"Reviewed independent evidence", "home")
        startup = round((tty.first_frame - tty.start) * 1000, 2)
        observe(b"\t", b"MindPort / Repository", "repository")
        observe(b"\x1b[Z", b"MindPort / Home")
        observe(b"/refreshToken\r", b"exact match", "search")
        observe(b"\r", b"Incoming", "relationships")
        observe(b"\x1b", b"MindPort / Search")
        observe(b"5", b"Update landing page", "tasks")
        if unrelated["id"] > task["id"]:
            observe(b"\x1b[B", b"> Update landing page")
        observe(b"s", b"Context task selected")
        observe(b"7", b"Resume ", "context")
        observe(b"b16384\r", b"16384 bytes")
        exported = f.root.parent / "outside.json"
        observe(b"e../outside.json\r", b"Create a new JSON handoff", "export-review")
        assert not exported.exists()
        observe(b"\x1b", b"e Export handoff")
        assert not exported.exists()
        observe(b"e../outside.json\r", b"Create a new JSON handoff")
        observe(b"y", b"Wrote")
        payload = exported.read_bytes()
        assert len(payload) <= 16384 and json.loads(payload)["task"]["id"] == unrelated["id"]
        assert b"terminal_audit_content_canary" not in payload
        observe(b"e../outside.json\r", b"Create a new JSON handoff")
        observe(b"y", b"File exists")
        assert exported.read_bytes() == payload
        observe(b"e../missing/invalid.json\r", (b"Create a new JSON handoff", b"invalid.json"))
        observe(b"y", b"No such file")
        observe(b"6", b"Chronological recorded history", "timeline")
        observe(b"8", b"Tab / Shift+Tab", "help")
        observe(b"t", b"Theme: light", "light")
        mono = observe(b"t", b"Theme: mono", "monochrome")
        assert not SGR.search(mono)
        observe(b"/refreshToken\r", b"exact match")
        core = f.root / "engine/core.py"
        saved = core.stat()
        core.write_bytes(core.read_bytes().replace(b"refreshToken", b"refreshValue"))
        os.utime(core, ns=(saved.st_atime_ns, saved.st_mtime_ns))
        stale = observe(None, b"index stale", "stale")
        assert "symbol  refreshToken" not in stale
        f.cli("scan")
        observe(b"r", b"index fresh")
        observe(b"/refreshValue\r", b"exact match")
        tty.resize(22, 7)
        resized = observe(b"8", b"MindPort / Help", "narrow")
        assert len(resized.replace("\r", "").split("\n")) == 7
        tty.close(key=b"q" + b"Z" * 512 + b"\n")
        assert not select.select([tty.slave], [], [], 0)[0], "terminal input remained queued"

    with Terminal(f.root, f.env, mono=True) as tty:
        plain = tty.frame(b"MindPort / Home")
        assert not SGR.search(plain)
        tty.close(interrupt=True)

    with Terminal(f.root, f.env, mono=True) as tty:
        tty.frame(b"MindPort / Home")
        tty.send(b"/")
        tty.frame(b"Search>")
        tty.close(key=b"\x04")

    with Terminal(f.root, f.env, mono=True) as tty:
        tty.frame(b"MindPort / Home")
        database = next((f.root.parent / "state").glob("*/project.sqlite3"))
        original = database.read_bytes()
        database.write_bytes(b"invalid sqlite payload")
        tty.close(key=None, expected=1)
        assert b"Explorer refresh failed" in tty.data
        database.write_bytes(original)

    if destination:
        screenshot({name: frames[name] for name in ("repository", "relationships", "timeline", "export-review",
                                                      "light", "stale", "narrow")}, destination)
    return {"first_home_frame_ms": startup, "verified_views": sorted(set(frames)),
            "normal_exit": True, "interrupt": True, "eof_during_prompt": True,
            "application_error_cleanup": True, "same_size_edit_detected_live": True,
            "outside_export_confirmed": True, "existing_destination_preserved": True}


def benchmark(fixture):
    from mindport import continuity, explore, store
    from mindport.terminal import Session

    f = fixture
    for index in range(1000):
        source = f"from . import unit_{(index + 1) % 1000:04}\n"
        source += "\n".join(f"def process_{name:02}(data): return data" for name in range(12))
        f.write(f"generated/unit_{index:04}.py", source)
    f.memory()

    def samples(operation, count=7):
        results = []
        for _ in range(count):
            start = time.perf_counter()
            operation()
            results.append((time.perf_counter() - start) * 1000)
        return {"median_ms": round(statistics.median(results), 2),
                "first_ms": round(results[0], 2), "max_ms": round(max(results), 2), "samples": count}

    results = {
        "scan_new_process": samples(lambda: f.cli("scan"), 3),
        "status_new_process": samples(lambda: f.cli("status")),
        "map_new_process": samples(lambda: f.cli("map", "--limit", "20", "--json")),
        "resume_new_process": samples(lambda: f.cli("resume", "--json", "--budget", "16384")),
    }
    with patch.dict(os.environ, {"MINDPORT_HOME": f.env["MINDPORT_HOME"]}):
        with store.connect(f.root, migrate=False) as db:
            observation = continuity.observation(f.root)
            inspection = store.inspect(db, f.root, observation)
            model = explore.Explorer(db, f.root, observation, inspection)
            results["graph_prechecked"] = samples(lambda: explore.Explorer(db, f.root, observation, inspection))
            results["map_in_memory"] = samples(lambda: model.repository_map(3, 30))
            results["search_in_memory"] = samples(lambda: model.search("process_11", "symbol", 30))
            results["trace_in_memory"] = samples(lambda: model.relationships("generated/unit_0000.py", "outgoing", 12, 30))
            results["impact_in_memory"] = samples(lambda: model.impact(["generated/unit_0000.py"], 12, 30))
            session = Session(f.root, model, allow_color=False)
            session.navigate(1)

            def navigate():
                for _ in range(20):
                    session.handle("DOWN")
                    session.render(110, 27)

            results["twenty_navigation_steps_in_memory"] = samples(navigate)
            tracemalloc.start()
            try:
                explore.Explorer(db, f.root, observation, inspection)
                peak_bytes = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()

    startup_samples = []
    for _ in range(5):
        with Terminal(f.root, f.env) as terminal:
            terminal.frame(b"MindPort / Home")
            startup_samples.append(round((terminal.first_frame - terminal.start) * 1000, 2))
            terminal.close()
    return {"indexed_files": len(model.files), "nodes": len(model.nodes),
            "resolved_import_occurrences": sum(map(len, model.outgoing.values())),
            "prechecked_graph_peak_python_allocated_bytes": peak_bytes, "measurements": results,
            "large_fixture_pty_startup": {"indexed_files": len(model.files),
                                          "pty_home_first_frame_ms": startup_samples}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    verify_frame_boundaries()
    cli = shutil.which("mindport")
    if not cli:
        parser.error("Install MindPort and put its CLI on PATH.")
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory).resolve()
        project = base / "fixture"
        project.mkdir()
        fixture = Fixture(project, [cli])
        observed = run_terminal(fixture, args.screenshots)
        search_root = base / "search"
        search_root.mkdir()
        search_fixture = Fixture(search_root, [cli])
        search_fixture.memory()
        search = relevance(search_fixture)
        results = {"environment": {"platform": platform.platform(), "python": platform.python_version(),
                                   "cpus": os.cpu_count(), "git": fixture.git("--version").decode().strip()},
                   "interactive": observed, "search": search}
        if args.benchmark:
            location = base / "performance"
            location.mkdir()
            results["performance"] = benchmark(Fixture(location, [cli]))
        if args.results:
            args.results.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print("Independent graph fixture displayed and verified in a real pseudoterminal.")


if __name__ == "__main__":
    main()
