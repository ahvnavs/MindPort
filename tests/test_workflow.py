"""Exercise the real CLI against disposable Git repositories."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from mindport.repository import FILE_LIMIT


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / "project"
        self.repo.mkdir()
        self.env = {**os.environ, "MINDPORT_HOME": str(self.base / "state")}
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.write("auth/__init__.py", "")
        self.write("auth/refresh.py", "from . import cache\n\nclass RefreshError(Exception): pass\n\ndef refresh_token(): return cache.load()\n")
        self.write("auth/cache.py", "def load(): return None\n")
        self.write("tests/test_refresh.py", "from auth.refresh import refresh_token\n")
        self.write("README.md", "# Authentication token refresh\n")
        self.git("add", ".")
        self.git("-c", "user.name=Tester", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "Fixture")

    def write(self, name, content):
        file = self.repo / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode() if isinstance(content, str) else content)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def cli(self, *args, code=0, repo=None):
        result = subprocess.run(
            [sys.executable, "-m", "mindport", "--repo", str(repo or self.repo), *args],
            env=self.env, capture_output=True, timeout=25,
        )
        self.assertEqual(result.returncode, code, result.stderr.decode())
        if code:
            self.assertFalse(result.stdout)
            return result.stderr.decode()
        self.assertFalse(result.stderr)
        return result.stdout

    def data(self, command, *args, **kwargs):
        return json.loads(self.cli(command, *args, "--json", **kwargs))

    def test_workflow_and_freshness(self):
        self.assertIn(b"handoff", self.cli("--help"))
        self.assertIn(b"0.1.0", self.cli("--version"))
        self.assertIn("sqlite", self.data("doctor"))
        self.assertIn("init", self.cli("status", code=1))
        project = self.data("init")
        self.assertEqual(project, self.data("init"))
        self.assertEqual(self.data("status")["freshness"], "unscanned")
        scan = self.data("scan")
        self.assertEqual(scan["eligible_files"], 5)
        self.assertEqual(scan["working_tree_eligible"], {})
        note = self.data("note", "--kind", "decision", "--file", "auth/cache.py", "Serialize token refresh")
        self.assertEqual(note["provenance"], "user-provided")
        self.assertEqual(self.data("notes", "--kind", "decision"), [note])
        initial = self.data("context", "token refresh")
        file = next(item for item in initial["files"] if item["path"] == "auth/refresh.py")
        self.assertEqual({item["name"] for item in file["symbols"]}, {"RefreshError", "refresh_token"})
        self.assertEqual(file["imports"][0]["relationship"]["target"], "auth/cache.py")
        self.assertEqual(initial["notes"][0]["id"], note["id"])
        self.assertNotIn("source_excerpt", file)
        self.assertIn("source_excerpt", self.data("context", "refresh", "--include-source")["files"][0])
        self.write("auth/refresh.py", "def refresh_token(): return 2\n")
        (self.repo / "auth/cache.py").unlink()
        self.assertEqual(self.data("status")["freshness"], "stale")
        self.assertEqual(self.data("status")["observed"]["working_tree_eligible"], {"deleted": 1, "modified": 1})
        fresh = self.data("scan")
        self.assertEqual(fresh["eligible_files"], 4)
        self.assertEqual(self.data("status")["freshness"], "fresh")
        self.assertNotIn("auth/cache.py", [item["path"] for item in self.data("context", "cache")["files"]])

    def test_privacy_bounds_and_malformed_inputs(self):
        for name in (".env", "service.pem", "node_modules/auth.py", ".claude/history.json"):
            self.write(name, "PRIVATE_SENTINEL")
        self.write("auth/keys.txt", "-----BEGIN PRIVATE KEY-----\nPRIVATE_SENTINEL")
        self.write("auth/binary.dat", b"x\0y")
        self.write("auth/encoding.py", b"\xff")
        self.write("auth/large.py", b"x" * (FILE_LIMIT + 1))
        self.write("auth/refresh-broken.py", "def :")
        self.write("auth/réfresh file.py", "def refresh(): pass")
        outside = self.base / "outside"
        outside.write_text("PRIVATE_SENTINEL")
        try:
            (self.repo / "auth/refresh-link.py").symlink_to(outside)
        except OSError:
            pass
        self.data("init")
        scan = self.data("scan")
        for reason in ("excluded path", "sensitive marker", "binary", "unsupported encoding", "oversized"):
            self.assertGreater(scan["coverage_skipped"][reason], 0)
        output = self.cli("context", "auth refresh", "--json", "--include-source")
        self.assertNotIn(b"PRIVATE_SENTINEL", output)
        files = {item["path"]: item for item in json.loads(output)["files"]}
        self.assertNotIn("auth/refresh-link.py", files)
        self.assertIn("auth/réfresh file.py", files)
        self.assertEqual(files["auth/refresh-broken.py"]["semantic_status"], "Python parse failed")
        for path in ("../outside", "/etc/passwd", "C:\\outside", "auth/../outside"):
            self.assertIn("relative path", self.cli("note", "--kind", "task", "--file", path, "Test", code=1))

    def test_handoff_budget_and_isolation(self):
        first = self.data("init")
        self.data("scan")
        self.data("note", "--kind", "problem", "Unicode café in token refresh")
        for fmt in ("json", "markdown"):
            args = ("handoff", "token refresh", "--format", fmt, "--budget", "1750")
            preview = self.cli(*args)
            self.assertLessEqual(len(preview), 1750)
            self.assertEqual(preview, self.cli(*args))
            self.assertNotIn(os.fsencode(str(self.repo)), preview)
            export = self.base / fmt
            self.cli(*args, "--output", str(export))
            self.assertEqual(export.read_bytes(), preview)
            self.cli(*args, "--output", str(export), code=1)
            if fmt == "json":
                self.assertEqual(json.loads(preview)["version"], 1)
            else:
                self.assertIn(b"## Task", preview)
        self.assertIn("budget", self.cli("context", "refresh", "--budget", "10", code=1))
        second = self.base / "other"
        second.mkdir()
        subprocess.run(["git", "init", "-q", str(second)], check=True, capture_output=True)
        self.assertNotEqual(first["id"], self.data("init", repo=second)["id"])
        self.assertEqual(self.data("notes", repo=second), [])

    def test_static_scan_ignores_executable_git_drivers_and_project_code(self):
        marker = self.repo / "executed"
        self.write("auth/token.py", "raise RuntimeError('must never execute')\ndef token(): pass\n")
        self.write("auth/token.go", "package auth\nimport \"example.invalid/token\"\n")
        self.write("pyproject.toml", '[project]\nname = "refresh-demo"\nrequires-python = ">=3.11"\n')
        self.write(".gitattributes", "*.py filter=mindport-test diff=mindport-test\n")
        command = "echo ran > executed"
        self.git("config", "core.fsmonitor", command)
        self.git("config", "filter.mindport-test.clean", command)
        self.git("config", "diff.mindport-test.textconv", command)
        self.data("init")
        self.data("scan")
        self.assertFalse(marker.exists())
        result = self.data("context", "auth token refresh-demo", "--budget", "12000")
        files = {item["path"]: item for item in result["files"]}
        self.assertEqual(files["auth/token.py"]["symbols"][0]["name"], "token")
        self.assertEqual(files["auth/token.go"]["imports"], [])
        self.assertEqual(files["pyproject.toml"]["metadata"]["name"], "refresh-demo")

    def test_killed_writer_and_schema_error(self):
        self.data("init")
        self.data("scan")
        database = next((self.base / "state").glob("*/project.sqlite3"))
        before = self.data("status")
        child = subprocess.Popen([
            sys.executable, "-c",
            "import sqlite3,sys,time; d=sqlite3.connect(sys.argv[1]); "
            "d.execute('delete from scans'); print('ready',flush=True); time.sleep(30)",
            str(database),
        ], stdout=subprocess.PIPE)
        try:
            self.assertEqual(child.stdout.readline().rstrip(b"\r\n"), b"ready")
        finally:
            child.kill()
            child.communicate(timeout=5)
        self.assertEqual(before, self.data("status"))
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=999")
        self.assertIn("Unsupported storage schema", self.cli("status", code=1))


if __name__ == "__main__":
    unittest.main()
