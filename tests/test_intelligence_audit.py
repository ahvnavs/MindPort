"""Independent fixture and expected graph, exercised through separate CLI processes."""

import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import unittest


SOURCES = {
    "engine/__init__.py": "value = 1\n",
    "engine/core.py": "def refreshToken(): pass\ndef rotate_nonce(): pass\ndef café(): pass\n",
    "engine/left.py": "from .core import refreshToken as refresh\n",
    "engine/right.py": "import engine.core as base\nimport engine.core; import engine.core\n",
    "engine/entry.py": "from . import left, right\nimport socket\nimport fictitious_extension\n",
    "engine/nested/__init__.py": "",
    "engine/nested/jobs.py": "from .. import entry\nclass Controller:\n"
                             "    def run(self):\n        def child(): pass\n",
    "engine/a.py": "from . import b\n",
    "engine/b.py": "from . import a\n",
    "engine/selfref.py": "import engine.selfref\n",
    "engine/ambiguous.py": "import twin\nfrom . import value\n",
    "engine/value.py": "",
    "twin.py": "",
    "src/twin.py": "",
    "other/__init__.py": "",
    "other/core.py": "def refreshment(): pass\ndef token_display(): pass\n",
    "other/spare.py": "def spare(): pass\n",
    "tests/test_entry.py": "import engine.entry\n",
    "tests/test_core.py": "def test_placeholder(): pass\n",
    "web/adapter.ts": "import './engine';\n",
}
IMPORTS = {
    "engine/left.py": {"engine/core.py"},
    "engine/right.py": {"engine/core.py"},
    "engine/entry.py": {"engine/left.py", "engine/right.py"},
    "engine/nested/jobs.py": {"engine/entry.py"},
    "engine/a.py": {"engine/b.py"},
    "engine/b.py": {"engine/a.py"},
    "engine/selfref.py": {"engine/selfref.py"},
    "tests/test_entry.py": {"engine/entry.py"},
}


class Fixture:
    def __init__(self, base, executable=None):
        self.root = base / "work"
        self.root.mkdir()
        self.command = executable or [sys.executable, "-m", "mindport"]
        self.env = {**os.environ, "MINDPORT_HOME": str(base / "state"), "PYTHONIOENCODING": "utf-8"}
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        for name, content in SOURCES.items():
            self.write(name, content)
        self.commit("Independent import fixture")
        self.cli("init")
        self.cli("scan")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True).stdout

    def commit(self, message):
        self.git("add", ".")
        self.git("-c", "user.name=Audit", "-c", "user.email=audit@example.invalid", "commit", "-qm", message)

    def write(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(value.encode() if isinstance(value, str) else value)
        return file

    def cli(self, *args, code=0):
        child = subprocess.run([*self.command, *args], cwd=self.root, env=self.env,
                               capture_output=True, timeout=30)
        if child.returncode != code:
            raise AssertionError((args, child.returncode, child.stderr.decode(errors="replace")))
        return child.stderr if code else child.stdout

    def data(self, *args):
        return json.loads(self.cli(*args, "--json"))

    def memory(self):
        task = self.data("task", "start", "Harden engine rotation", "--goal", "Preserve session behavior",
                         "--description", "Review obsolete nonce rotation")
        self.cli("task", "decision", "Prefer refresh token rotation", "--file", "engine/core.py")
        self.cli("task", "decision", "Retain refresh token reuse for legacy clients", "--file", "engine/core.py")
        self.cli("checkpoint", "--summary", "Reviewed nonce rotation policy", "--blockers", "Needs policy approval")
        unrelated = self.data("task", "start", "Update landing page", "--goal", "Revise footer")
        self.cli("task", "decision", "Refresh token design in marketing style guide", "--file", "web/adapter.ts")
        self.cli("task", "select", task["id"])
        return task, unrelated


def relevance(fixture):
    cases = [
        ("refreshToken", "symbol", {"refreshToken"}),
        ("refresh_token", "symbol", {"refreshToken"}),
        ("rotate_n", "symbol", {"rotate_nonce"}),
        ("cafe\u0301", "symbol", {"café"}),
        ("engine/nested/jobs.py", "file", {"engine/nested/jobs.py"}),
        ("twin", "module", {"module:twin.py", "module:src/twin.py"}),
        ("obsolete nonce rotation", "task", {"Harden engine rotation"}),
        ("nonce rotation policy", "checkpoint", {"Reviewed nonce rotation policy"}),
        ("refresh token rotation", "decision", {"Prefer refresh token rotation"}),
        ("unrelated_z39", None, set()),
    ]
    rows = []
    for query, kind, expected in cases:
        filters = ["--type", kind] if kind else []
        output = fixture.data("search", query, *filters, "--limit", "5")
        actual = [row["id" if kind == "module" else "label"] for row in output["results"]]
        rows.append({"query": query, "expected": sorted(expected), "top_five": actual,
                     "relevant": len(expected.intersection(actual)),
                     "irrelevant": len(set(actual) - expected)})
    return rows


class IntelligenceAudit(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.fixture = Fixture(self.base)

    def test_graph_and_map_against_expected_fixture(self):
        f = self.fixture
        mapped = f.data("map", "--depth", "5", "--limit", "200")
        self.assertEqual(mapped, f.data("map", "--depth", "5", "--limit", "200"))
        self.assertEqual(mapped["indexed_files"], len(SOURCES))
        dirs = {str(parent) for path in SOURCES for parent in PurePosixPath(path).parents
                if str(parent) != "."}
        self.assertEqual({row["label"] for row in mapped["structure"] if row["type"] == "directory"}, dirs)
        self.assertEqual({row["label"] for row in mapped["structure"] if row["type"] == "file"}, set(SOURCES))
        self.assertIn(b"20", f.cli("map", "--format", "text"))
        scoped = f.data("map", "--path", "engine/nested", "--depth", "2")
        self.assertEqual(scoped["matching_files"], 2)
        node_ids = {node["id"] for key in ("structure", "symbols", "relationship_nodes") for node in mapped[key]}
        for row in mapped["structure_relationships"]:
            self.assertIn(row["from"], node_ids)
            self.assertIn(row["to"], node_ids)
        graph_edges = {(row["from"], row["to"]) for row in mapped["internal_dependencies"]}
        self.assertEqual(graph_edges, {(source, target) for source, targets in IMPORTS.items() for target in targets})
        for name in ("Controller", "Controller.run", "Controller.run.child"):
            node = next(row for row in mapped["symbols"] if row["label"] == name)
            self.assertEqual(node["kind"], {"Controller": "class", "Controller.run": "method",
                                          "Controller.run.child": "function"}[name])
        ambiguous = f.data("dependencies", "engine/ambiguous.py")
        self.assertEqual(len(ambiguous["unresolved_outgoing"]), 2)
        self.assertIn(b"Ambiguous", f.cli("trace", "twin", code=1))
        self.assertIn(b"Ambiguous", f.cli("dependents", "core.py", code=1))
        self.assertEqual(f.data("dependencies", "other/spare.py")["relationships"], [])
        right = [row for row in mapped["internal_dependencies"] if row["from"] == "engine/right.py"]
        self.assertEqual(len(right), 3)
        self.assertEqual(len({row["column"] for row in right}), 2)

    def test_traversal_and_impact_paths(self):
        f = self.fixture
        task, unrelated = f.memory()
        result = f.data("trace", "engine/entry.py", "--direction", "outgoing", "--depth", "4")
        self.assertEqual({row["file"] for row in result["relationships"]},
                         {"engine/left.py", "engine/right.py", "engine/core.py"})
        self.assertEqual(len(result["relationships"]), 3)
        self.assertEqual(result["revisited_edges"], 3)
        self.assertFalse(result["cycles"])
        self.assertEqual({row["module"] for row in result["unresolved_outgoing"]},
                         {"socket", "fictitious_extension"})
        for row in result["relationships"]:
            self.check_path("engine/entry.py", row, "outgoing")
        self.assertTrue(f.data("trace", "engine/a.py", "--depth", "4")["cycles"])
        for command, direction in (("dependencies", "outgoing"), ("dependents", "incoming")):
            self_edge = f.data(command, "engine/selfref.py")
            self.assertTrue(self_edge["cycles"])
            self.assertEqual([row["file"] for row in self_edge["relationships"]], ["engine/selfref.py"])
            self.check_path("engine/selfref.py", self_edge["relationships"][0], direction)
        self.assertEqual(f.data("impact", "engine/selfref.py")["direct_dependents"], [])
        self.assertTrue(f.data("trace", "engine/entry.py", "--depth", "1", "--limit", "1")["truncated"])
        incoming = f.data("trace", "engine/core.py", "--direction", "incoming", "--depth", "4")
        for row in incoming["relationships"]:
            self.check_path("engine/core.py", row, "incoming")
        impact = f.data("impact", "engine/core.py", "engine/left.py")
        self.assertEqual({row["file"] for row in impact["direct_dependents"]}, {"engine/right.py", "engine/entry.py"})
        self.assertEqual({row["file"] for row in impact["transitive_dependents"]},
                         {"engine/nested/jobs.py", "tests/test_entry.py"})
        self.assertEqual({row["file"]: row["reason"] for row in impact["potential_tests"]},
                         {"tests/test_entry.py": "indexed import path", "tests/test_core.py": "filename heuristic"})
        self.assertEqual(len(impact["recorded_associations"]), 2)
        self.assertNotIn(unrelated["id"], json.dumps(impact))
        concern = impact["recorded_concerns"][0]
        self.assertEqual(concern["record"]["label"], "Needs policy approval")
        self.assertEqual(concern["path"][-2]["from"], f"task:{task['id']}")
        for a, b in zip(concern["path"], concern["path"][1:]):
            self.assertEqual(a["from"], b["to"])
        for command in (("dependencies", "engine/entry.py"), ("dependents", "engine/core.py"),
                        ("trace", "engine/entry.py"), ("impact", "engine/core.py")):
            self.assertIn(b"Index: fresh", f.cli(*command, "--format", "text"))

    def check_path(self, start, row, direction):
        current = start
        for item in row["path"]:
            self.assertIn(item["to"], IMPORTS[item["from"]])
            self.assertEqual(item["provenance"], "static inference")
            a, b = (item["from"], item["to"]) if direction == "outgoing" else (item["to"], item["from"])
            self.assertEqual(current, a)
            current = b
        self.assertEqual(row["file"], current)
        self.assertEqual(row["distance"], len(row["path"]))

    def test_relevance_and_invalid_queries(self):
        f = self.fixture
        f.memory()
        rows = relevance(f)
        self.assertEqual(sum(item["relevant"] for item in rows), 10)
        self.assertEqual(rows[1]["top_five"][0], "refreshToken")
        self.assertEqual(rows[8]["top_five"][0], "Prefer refresh token rotation")
        self.assertEqual(rows[-1]["top_five"], [])
        self.assertIn(b"1\xe2\x80\x93512", f.cli("search", "", code=1))
        self.assertIn(b"characters", f.cli("search", "a" * 513, code=1))
        self.assertIn(b"refreshToken", f.cli("search", "refreshToken", "--type", "symbol"))

    def test_stale_rename_and_same_size_edit(self):
        f = self.fixture
        f.memory()
        source = f.root / "engine/core.py"
        times = source.stat()
        before = source.read_bytes()
        source.write_bytes(before.replace(b"refreshToken", b"refreshValue"))
        os.utime(source, ns=(times.st_atime_ns, times.st_mtime_ns))
        self.assertEqual(f.data("ui")["freshness"], "stale")
        self.assertEqual(f.data("map")["indexed_files"], 0)
        self.assertFalse(f.data("search", "refreshToken", "--type", "symbol")["results"])
        self.assertTrue(f.data("search", "rotation", "--type", "decision")["results"])
        for command in ("trace", "dependencies", "dependents", "impact"):
            self.assertIn(b"mindport scan", f.cli(command, "engine/core.py", code=1))
        resume = f.data("resume", "--budget", "16384")
        self.assertEqual(resume["status"]["freshness"], "stale")
        self.assertEqual(resume["files"], [])
        f.git("checkout", "-qb", "restructure")
        f.git("mv", "engine/core.py", "engine/base.py")
        (f.root / "engine/a.py").unlink()
        f.write("engine/new.py", "from . import new\n")
        f.commit("Rename, delete and add a self cycle")
        f.cli("scan")
        self.assertEqual(f.data("ui")["freshness"], "fresh")
        self.assertTrue(f.data("dependencies", "engine/new.py")["cycles"])
        self.assertIn(b"No indexed file", f.cli("dependencies", "engine/core.py", code=1))
        self.assertFalse(f.data("dependencies", "engine/b.py")["cycles"])
        f.git("checkout", "-q", "-")
        self.assertEqual(f.data("map")["status"]["freshness"], "stale")

    def test_fanout_result_limit(self):
        f = self.fixture
        for index in range(240):
            f.write(f"fanout/use_{index:03}.py", "import engine.core\n")
        f.cli("scan")
        rows = f.data("dependents", "engine/core.py", "--limit", "200")
        self.assertEqual(len(rows["relationships"]), 200)
        self.assertTrue(rows["truncated"])
        self.assertEqual(rows, f.data("dependents", "engine/core.py", "--limit", "200"))
        self.assertIn(b"between", f.cli("trace", "engine/core.py", "--depth", "13", code=2))

    def test_export_is_exclusive_and_publishes_only_complete_payloads(self):
        from unittest.mock import patch

        from mindport import presentation

        f = self.fixture
        f.memory()
        folder = self.base / "nested"
        folder.mkdir()
        target = folder / "artifact.json"
        binary = f.cli("handoff", "--format", "json", "--budget", "16384")
        self.assertEqual(json.loads(binary)["type"], "handoff")

        def interrupt(fd, payload):
            try:
                self.assertFalse(target.exists())
                os.write(fd, payload[:10])
                raise KeyboardInterrupt
            finally:
                os.close(fd)

        with patch.object(presentation, "write_payload", interrupt), self.assertRaises(KeyboardInterrupt):
            presentation.write_export(target, binary)
        self.assertEqual(list(folder.iterdir()), [])
        def denied(fd, _):
            os.close(fd)
            raise PermissionError("test denied write")

        with patch.object(presentation, "write_payload", denied), self.assertRaises(PermissionError):
            presentation.write_export(target, binary)
        f.cli("handoff", "--format", "json", "--budget", "16384", "--output", str(target))
        self.assertEqual(target.read_bytes(), binary)
        f.cli("handoff", "--output", str(target), code=1)
        self.assertEqual(target.read_bytes(), binary)
        f.cli("handoff", "--output", str(folder / "missing" / "file"), code=1)
        if os.name != "nt":
            linked = folder / "linked.json"
            linked.symlink_to(target)
            f.cli("handoff", "--output", str(linked), code=1)
            destination_link = self.base / "redirected"
            destination_link.symlink_to(folder, target_is_directory=True)
            f.cli("handoff", "--output", str(destination_link / "redirect.json"), code=1)
            self.assertFalse((folder / "redirect.json").exists())

    def test_terminal_safe_text_and_machine_record_fidelity(self):
        from mindport.explore_cli import load
        from mindport.terminal import Session, cell_wrap
        from unittest.mock import patch

        f = self.fixture
        value = "AuditDisplay\x1b[2J\x1b]52;invalid\x07\r\b\u202e"
        task = f.data("task", "start", value, "--goal", "Verify rendering",
                      "--description", value + "界" * 700)
        f.cli("checkpoint", "--summary", value)
        f.cli("task", "decision", value, "--file", "engine/entry.py")
        f.cli("evidence", "--command", value, "--outcome", value)
        f.write(".env", "password=excluded_audit_canary\n")
        f.write("other/config.py", "password = 'marker_audit_canary'\n")
        f.write("other/wide.py", "def 解析_東京(): pass\n")
        f.cli("scan")
        self.assertIn("解析_東京".encode(), f.cli("search", "東京", "--type", "symbol"))
        if os.name != "nt":
            f.write("other/display\x1b[2J.py", "")
            f.cli("scan")
            mapping = f.cli("map", "--depth", "5", "--limit", "200")
            self.assertIn(b"display\\x1b[2J.py", mapping)
            self.assertNotIn(b"\x1b", mapping)
        for command in (("ui", "--snapshot"), ("search", "AuditDisplay"), ("impact", "engine/entry.py"),
                        ("resume", "--budget", "16384"), ("handoff", "--budget", "16384")):
            data = f.cli(*command).replace(b"\r\n", b"\n")
            self.assertIn(b"AuditDisplay", data)
            for canary in (b"\x1b", b"\x07", b"\r", b"\b", "\u202e".encode(), b"marker_audit_canary",
                           b"excluded_audit_canary"):
                self.assertNotIn(canary, data, command)
        issue = f.cli("map", "--unexpected-" + value, code=2)
        self.assertNotIn(b"\x1b", issue)
        self.assertIn(b"\\x1b", issue)
        artifact = f.data("resume", "--budget", "16384")
        self.assertEqual(artifact["task"]["id"], task["id"])
        self.assertEqual(artifact["task"]["title"], value)
        self.assertLessEqual(len(f.cli("handoff", "--format", "json", "--budget", "8192")), 8192)
        self.assertEqual("".join(cell_wrap("解析_東京e\u0301", 4)), "解析_東京e\u0301")
        with patch.dict(os.environ, {"MINDPORT_HOME": f.env["MINDPORT_HOME"]}):
            session = Session(f.root, load(f.root), allow_color=False)
            for view in range(8):
                session.navigate(view)
                if view == 3:
                    session.query = "AuditDisplay"
                    session.search()
                frame = session.render(34, 12)
                for control in ("\x1b", "\x07", "\u202e"):
                    self.assertNotIn(control, frame)

    def test_scan_contract_and_ancestor_resolution(self):
        from contextlib import closing
        import sqlite3
        from unittest.mock import patch

        from mindport.store import store_path

        f = self.fixture
        f.write("engine/parent.py", "")
        f.write("engine/parent/child.py", "")
        f.write("engine/nested/ambig.py", "import engine.parent.child\nfrom .... import outside\n")
        f.cli("scan")
        rows = f.data("dependencies", "engine/nested/ambig.py")
        self.assertEqual(rows["relationships"], [])
        self.assertEqual({row["reason"] for row in rows["unresolved_outgoing"]},
                         {"local module ancestor is not a package", "relative import has no indexed package context"})
        with patch.dict(os.environ, {"MINDPORT_HOME": f.env["MINDPORT_HOME"]}):
            with closing(sqlite3.connect(store_path(f.root))) as db:
                stored = json.loads(db.execute("SELECT data FROM scans").fetchone()[0])
                del stored["analysis_version"]
                db.execute("UPDATE scans SET data=?", (json.dumps(stored),))
                db.commit()
        self.assertEqual(f.data("map")["status"]["freshness"], "stale")
        f.cli("scan")
        self.assertEqual(f.data("map")["status"]["freshness"], "fresh")

    def test_interrupted_scan_preserves_previous_snapshot(self):
        import time

        f = self.fixture
        before = f.data("status")
        f.write("engine/core.py", "def update_pending_scan(): pass\n")
        barrier = self.base / "scan-ready"
        worker = """
import sys
from pathlib import Path
from mindport import store
from mindport.cli import main
real_snapshot = store.snapshot
barrier = Path(sys.argv.pop(1))
def blocked(root, *, semantic=False):
    result = real_snapshot(root, semantic=semantic)
    if semantic:
        barrier.touch()
        sys.stdin.buffer.read()
    return result
store.snapshot = blocked
raise SystemExit(main())
"""
        child = subprocess.Popen([sys.executable, "-c", worker, str(barrier), "scan"],
                                 cwd=f.root, env=f.env, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 20
            while not barrier.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(barrier.exists())
        finally:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)
        after = f.data("status")
        self.assertEqual(after["freshness"], "stale")
        self.assertEqual(after["scanned_at"], before["scanned_at"])
        self.assertEqual(f.data("map")["indexed_files"], 0)
        f.cli("scan")
        self.assertTrue(f.data("search", "update_pending_scan", "--type", "symbol")["results"])

    @unittest.skipUnless(os.name == "posix", "directory descriptor anchoring")
    def test_export_refuses_replaced_parent(self):
        from unittest.mock import patch

        from mindport import presentation
        from mindport.repository import MindPortError

        original = self.base / "export-directory"
        renamed = self.base / "previous-directory"
        original.mkdir()
        real_write = presentation.write_payload

        def replace_parent(fd, payload):
            real_write(fd, payload)
            original.rename(renamed)
            original.mkdir()
            (original / "keep.json").write_bytes(b"untouched")

        with patch.object(presentation, "write_payload", replace_parent):
            with self.assertRaisesRegex(MindPortError, "directory changed"):
                presentation.write_export(original / "artifact.json", b"{}")
        self.assertEqual(list(renamed.iterdir()), [])
        self.assertEqual((original / "keep.json").read_bytes(), b"untouched")
        self.assertFalse((original / "artifact.json").exists())
