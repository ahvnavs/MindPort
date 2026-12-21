"""Exercise exploration through the installed entry point and UI state."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from mindport import explore, store
from mindport.explore_cli import load
from mindport.repository import MindPortError
from mindport.terminal import Session, fit


class ExplorerWorkflow(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.root = self.base / "sample"
        self.root.mkdir()
        environment = patch.dict(os.environ, {"MINDPORT_HOME": str(self.base / "state")})
        environment.start()
        self.addCleanup(environment.stop)
        self.git("init", "-q")
        for path, content in {
            "pkg/__init__.py": "",
            "pkg/auth.py": "from . import cache\nimport missing_library\n"
                           "def refresh_token(): pass\ndef refreshToken(): pass\n"
                           "def café_token(): pass\nclass Token:\n    def expiry(self): pass\n",
            "pkg/cache.py": "from . import auth\n",
            "pkg/routes.py": "from .auth import refresh_token\n",
            "pkg/server.py": "from . import routes\n",
            "tests/test_integration.py": "from pkg import routes\n",
            "tests/test_auth.py": "def test_configuration(): pass\n",
            "scripts/tool.ts": "import './fake';\n",
            "isolated.txt": "independent\n",
        }.items():
            self.write(path, content)
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Fixture")
        self.cli("init")
        self.cli("scan")

    def write(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode())

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True)

    def cli(self, *args, code=0, repo=None):
        result = subprocess.run([sys.executable, "-m", "mindport", "--repo", str(repo or self.root), *args],
                                capture_output=True, timeout=25)
        self.assertEqual(result.returncode, code, result.stderr.decode())
        return result.stdout if code == 0 else result.stderr

    def data(self, *args, **options):
        return json.loads(self.cli(*args, "--json", **options))

    def memory(self):
        task = self.data("task", "start", "Harden authentication", "--goal", "Refresh token safely",
                         "--file", "pkg/auth.py", "--criterion", "Preserve error behavior")
        self.cli("task", "decision", "Authentication uses opaque tokens", "--file", "pkg/auth.py")
        self.cli("note", "Cache rollover can block retries", "--kind", "problem", "--file", "pkg/cache.py")
        self.cli("checkpoint", "--summary", "Checked authentication flow", "--completed", "Read routes",
                 "--unfinished", "Verify retry behavior", "--blockers", "Need sample fixture")
        return task

    def test_map_and_graph(self):
        result = self.data("map")
        self.assertEqual(result, self.data("map"))
        self.assertEqual(result["indexed_files"], 9)
        self.assertEqual(result["languages"]["TypeScript"], 1)
        self.assertNotIn("scripts/tool.ts", {item["from"] for item in result["internal_dependencies"]})
        self.assertTrue(any(item["kind"] == "method" for item in result["symbols"]))
        small = self.data("map", "--depth", "1", "--limit", "1", "--path", "pkg")
        self.assertGreater(small["omitted"]["structure"], 0)
        self.assertEqual(small["matching_files"], 5)
        model = load(self.root)
        self.assertEqual(model.children["directory:."][0]["provenance"], "observed")
        self.assertEqual(model.children["module:pkg/auth.py"][0]["type"], "defines")
        self.assertEqual(self.data("dependencies", "isolated.txt")["relationships"], [])

    def test_directions_bounds_and_cycle(self):
        outgoing = self.data("dependencies", "pkg/auth.py")
        self.assertEqual(outgoing["direction"], "outgoing")
        self.assertEqual(outgoing["relationships"][0]["path"][0]["to"], "pkg/cache.py")
        self.assertEqual(outgoing["relationships"][0]["path"][0]["provenance"], "static inference")
        self.assertEqual(outgoing["unresolved_outgoing"][0]["module"], "missing_library")
        incoming = self.data("dependents", "pkg.auth")
        self.assertIn("pkg/routes.py", {item["file"] for item in incoming["relationships"]})
        shallow = self.data("trace", "pkg/auth.py", "--depth", "1")
        self.assertFalse(shallow["cycles"])
        self.assertTrue(shallow["truncated"])
        deep = self.data("trace", "pkg/auth.py", "--depth", "2")
        self.assertTrue(deep["cycles"])
        self.assertEqual(deep["revisited_edges"], 1)
        self.assertEqual(self.data("trace", "pkg/auth.py", "--direction", "incoming", "--limit", "1")["truncated"], True)
        self.assertIn(b"between", self.cli("trace", "pkg/auth.py", "--depth", "100000", code=2))
        self.assertIn(b"No indexed file", self.cli("dependencies", "../outside", code=1))

    def test_ambiguous_imports_and_references(self):
        self.write("src/pkg/cache.py", "def refresh_token(): pass\n")
        self.cli("scan")
        data = self.data("dependencies", "pkg/auth.py")
        self.assertIn("ambiguous local module", {item["reason"] for item in data["unresolved_outgoing"]})
        for reference in ("pkg.cache", "refresh_token"):
            self.assertIn(b"Ambiguous reference", self.cli("trace", reference, code=1))
        symbol = self.data("search", "refresh_token", "--type", "symbol")["results"][0]
        self.assertEqual(self.data("dependencies", symbol["id"])["subject"]["type"], "symbol")

    def test_search_and_impact(self):
        task = self.memory()
        for query, name in [("refreshToken", "refreshToken"), ("refresh_token", "refresh_token"),
                            ("rt", "refreshToken"), ("cafe\u0301", "café_token")]:
            hits = self.data("search", query, "--type", "symbol")["results"]
            self.assertIn(name, {hit["label"] for hit in hits})
            self.assertTrue(all(hit["match"] for hit in hits))
        self.assertEqual(self.data("search", "n0-miss-9qzx")["results"], [])
        self.assertEqual(self.data("search", "authentication", "--type", "decision")["results"][0]["type"],
                         "decision")
        self.assertEqual(self.data("search", "authentication", "--type", "checkpoint")["results"][0]["type"],
                         "checkpoint")
        self.assertIn(task["id"], self.data("search", "authentication", "--type", "task")["results"][0]["id"])
        impact = self.data("impact", "pkg/auth.py")
        self.assertEqual({item["file"] for item in impact["direct_dependents"]},
                         {"pkg/cache.py", "pkg/routes.py"})
        self.assertEqual({item["file"] for item in impact["transitive_dependents"]},
                         {"pkg/server.py", "tests/test_integration.py"})
        self.assertEqual({item["file"]: item["reason"] for item in impact["potential_tests"]},
                         {"tests/test_auth.py": "filename heuristic", "tests/test_integration.py": "indexed import path"})
        self.assertEqual({item["record"]["type"] for item in impact["recorded_associations"]},
                         {"task", "decision", "note"})
        self.assertIn("Need sample fixture", {item["record"]["label"] for item in impact["recorded_concerns"]})
        for item in impact["recorded_associations"]:
            self.assertEqual(item["path"][-1]["provenance"], "user-authored")
        multi = self.data("impact", "pkg/auth.py", "pkg/routes.py")
        self.assertNotIn("pkg/routes.py", {item["file"] for item in multi["direct_dependents"]})

    def test_freshness_edits_rename_branch_and_deleted_symbols(self):
        self.memory()
        self.git("checkout", "-qb", "changed")
        self.write("pkg/auth.py", "def replacement(): pass\n")
        self.git("mv", "pkg/cache.py", "pkg/storage.py")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Change imports and rename module")
        self.assertEqual(self.data("map")["status"]["freshness"], "stale")
        self.assertEqual(self.data("search", "refreshToken", "--type", "symbol")["results"], [])
        self.assertTrue(self.data("search", "authentication", "--type", "decision")["results"])
        self.assertIn(b"scan", self.cli("impact", "pkg/auth.py", code=1))
        self.cli("scan")
        self.assertFalse(self.data("dependencies", "pkg/auth.py")["relationships"])
        self.assertTrue(self.data("search", "replacement", "--type", "symbol")["results"])
        self.git("checkout", "-q", "-")
        self.assertEqual(self.data("ui")["freshness"], "stale")
        self.cli("scan")
        self.assertTrue(self.data("trace", "pkg/auth.py")["cycles"])

    def test_terminal_navigation_context_export_and_redirect(self):
        task = self.memory()
        snapshot = self.data("ui")
        self.assertEqual(snapshot["selected_task"]["id"], task["id"])
        rendered = self.cli("ui", "--no-color")
        self.assertIn(b"Verify retry behavior", rendered)
        self.assertNotIn(b"\x1b", rendered)
        session = Session(self.root, load(self.root), allow_color=False)
        self.assertTrue(session.handle("TAB"))
        self.assertEqual(session.view, 1)
        session.handle("BACKTAB")
        self.assertEqual(session.view, 0)
        session.handle("/")
        for key in "refreshToken":
            session.handle(key)
        session.handle("ENTER")
        session.handle("ENTER")
        self.assertEqual(session.view, 2)
        session.handle("ESC")
        self.assertEqual(session.view, 3)
        session.handle("7")
        self.assertEqual(json.loads(session.artifact)["task"]["id"], task["id"])
        session.handle("b")
        session.input_text = "16384"
        session.handle("ENTER")
        self.assertEqual(session.budget, 16384)
        session.handle("e")
        target = self.base / "handoff.json"
        session.input_text = str(target)
        session.handle("ENTER")
        self.assertFalse(target.exists())
        session.handle("y")
        self.assertEqual(json.loads(target.read_bytes())["type"], "handoff")
        session.handle("e")
        session.input_text = str(target)
        session.handle("ENTER")
        with self.assertRaises(FileExistsError):
            session.handle("y")
        with patch("mindport.terminal.Path.expanduser", side_effect=RuntimeError("unknown home")):
            session.handle("e")
            session.input_text = "~unknown/output.json"
            with self.assertRaisesRegex(MindPortError, "unknown home directory"):
                session.handle("ENTER")
        self.assertNotIn("\x1b", session.render(30, 8))
        self.assertEqual(len(session.render(30, 8).split("\r\n")), 8)
        self.assertEqual(len(session.render(90, 20).split("\r\n")), 20)
        session.allow_color = True
        self.assertIn("\x1b[", session.render(90, 20))
        session.handle("t")
        self.assertEqual(session.theme, "light")
        session.handle("t")
        self.assertNotIn("\x1b[", session.render(90, 20))
        self.assertFalse(session.handle("q"))

    def test_imported_associations_and_stale_terminal(self):
        task = self.memory()
        bundle = self.base / "import.json"
        self.cli("handoff", "--format", "json", "--output", str(bundle))
        destination = self.base / "clone"
        self.git("clone", "-q", str(self.root), str(destination))
        self.cli("init", repo=destination)
        self.cli("scan", repo=destination)
        self.cli("import-pack", str(bundle), "--apply", "--allow-other-project", repo=destination)
        imported = self.data("dependents", "pkg/auth.py", repo=destination)["recorded_incoming"]
        self.assertEqual({item["provenance"] for item in imported}, {"historical imported claim"})
        self.assertEqual({item["type"] for item in imported}, {"task file association",
                                                              "decision file association"})
        self.cli("task", "select", task["id"], repo=destination)
        self.cli("checkpoint", "--summary", "Local observation of progress", repo=destination)
        session = Session(destination, load(destination), allow_color=False)
        self.assertIn("Local observation of progress", session.render(90, 20))
        (destination / "pkg/auth.py").write_bytes(b"def new_symbol(): pass\n")
        session.check_freshness()
        self.assertIn("index stale", session.render(90, 20))
        self.assertEqual(session.graph.files, {})
        self.assertTrue(session.graph.search("authentication", "decision")["results"])

    def test_uninitialized_and_empty_repository_ui(self):
        empty = self.base / "empty"
        empty.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=empty, check=True)
        self.assertIn(b"mindport init", self.cli("ui", repo=empty, code=1))
        self.cli("init", repo=empty)
        snapshot = self.data("ui", repo=empty)
        self.assertEqual(snapshot["freshness"], "unscanned")
        self.assertIsNone(snapshot["selected_task"])
        session = Session(empty, load(empty), allow_color=False)
        session.handle("2")
        self.assertIn("No indexed files", session.render(70, 15))
        session.handle("7")
        self.assertIn("Select a task", session.render(70, 15))

    def test_untrusted_display_and_corrupt_storage(self):
        with store.connect(self.root, write=True) as db:
            store.add_note(db, "decision", "alert\x1b]52;evil\x07\u202e", ["pkg/auth.py"])
        session = Session(self.root, load(self.root), allow_color=False)
        session.query = "alert"
        session.search()
        session.navigate(3)
        screen = session.render(100, 15)
        self.assertIn(r"\x1b", screen)
        self.assertNotIn("\u202e", screen)
        self.assertNotIn("\x07", screen)
        self.assertEqual(fit("界a", 2), "界")
        database = store.store_path(self.root)
        database.write_bytes(b"bad sqlite")
        self.assertIn(b"Storage error", self.cli("ui", "--snapshot", code=1))


class LargeGraph(unittest.TestCase):
    def test_iterative_traversal_and_bounded_results(self):
        count = 1500
        files = []
        for slot in range(count):
            path = f"pkg/f{slot:04d}.py"
            target = f"pkg/f{slot + 1:04d}.py" if slot + 1 < count else "pkg/f0000.py"
            files.append({"path": path, "language": "Python", "bytes": 1,
                          "imports": [{"module": "target", "line": 1, "relationship": {"target": target}}]})
        with (patch.object(store, "inspect", return_value=({"freshness": "fresh"}, files)),
              patch.object(store, "notes", return_value=[]),
              patch.object(explore.continuity, "tasks", return_value={"selected_task": None, "tasks": []}),
              patch.object(explore.continuity, "project_records", return_value={})):
            model = explore.Explorer(None, None, ({}, []))
        data = model.relationships("pkg/f0000.py", "outgoing", 12, 4)
        self.assertEqual(len(data["relationships"]), 4)
        self.assertTrue(data["truncated"])
        self.assertFalse(data["cycles"])
        self.assertEqual(model.repository_map(3, 5)["indexed_files"], count)
        self.assertEqual(len(model.search("pkg", limit=10)["results"]), 10)
