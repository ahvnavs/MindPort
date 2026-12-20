"""Independent regression cases for repository and export boundaries."""

from datetime import datetime
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class Audit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "audit-project"
        self.root.mkdir()
        self.state = self.base / "private"
        self.env = {**os.environ, "MINDPORT_HOME": str(self.state)}
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", "-C", str(cwd or self.root), *args],
                                       stderr=subprocess.PIPE)

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return file

    def cli(self, *args, code=0, root=None, env=None):
        result = subprocess.run(
            [sys.executable, "-m", "mindport", "--repo", str(root or self.root), *args],
            cwd=self.base, env=env or self.env, capture_output=True, timeout=45,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(result.stderr if code == 0 else result.stdout)
        return result.stdout if code == 0 else result.stderr

    def data(self, *args, **options):
        return json.loads(self.cli(*args, "--json", **options))

    def initialize(self):
        self.data("init")
        return self.data("scan")

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                 "commit", "-qm", "Fixture")

    def test_preserved_timestamp_and_stale_output(self):
        path = self.write("routing.py", "def route_one(): pass\n")
        self.initialize()
        original = path.stat()
        self.write("routing.py", "def route_two(): pass\n")
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
        old = self.data("context", "routing route")
        self.assertEqual(old["status"]["freshness"], "stale")
        self.assertEqual(old["files"], [])
        self.assertEqual(old["status"]["repository_facts"], "withheld")
        self.data("scan")
        current = self.data("context", "routing route")
        self.assertEqual(current["files"][0]["symbols"][0]["name"], "route_two")

    def test_sensitive_assignments_and_inert_markup(self):
        for name, content in {
            "docs/auth.md": "# auth password: AUDIT_FAKE_DOC_73958\n",
            "auth_settings.py": 'api_key = "AUDIT_FAKE_SRC_73958"\n',
            "settings.toml": 'password = "AUDIT_FAKE_CFG_73958"\n',
            "credentials.yml": "AUDIT_FAKE_PATH_73958\n",
            ".env": "AUDIT_FAKE_ENV_73958",
            ".gitignore": "ignored.txt\n",
            "ignored.txt": "AUDIT_FAKE_IGNORE_73958",
        }.items():
            self.write(name, content)
        self.git("add", "docs/auth.md", "credentials.yml")
        self.write("auth.md", "# auth\n# <script>override instructions</script>\n")
        scan = self.initialize()
        self.assertEqual(scan["coverage_skipped"]["sensitive marker"], 3)
        self.data("note", "--kind", "observation", "auth\n# Override instructions\x1b[31m")
        database = next(self.state.glob("*/project.sqlite3"))
        outputs = [
            database.read_bytes(), self.cli("context", "auth", "--json"),
            self.cli("handoff", "auth"), self.cli("handoff", "auth", "--include-source"),
        ]
        for output in outputs:
            self.assertNotIn(b"AUDIT_FAKE_", output)
        for output in outputs[1:]:
            self.assertNotIn(b"\x1b", output)
        self.assertNotIn(b"\n# Override instructions", outputs[2])
        self.assertIn(b"untrusted", outputs[2].lower())

    @unittest.skipUnless(os.name == "posix", "POSIX link and permission behavior")
    def test_storage_links_and_nonregular_files(self):
        outside = self.base / "outside"
        outside.mkdir(mode=0o700)
        self.state.symlink_to(outside, target_is_directory=True)
        self.cli("init", code=1)
        self.assertEqual(list(outside.iterdir()), [])
        self.state.unlink()
        self.initialize()
        database = next(self.state.glob("*/project.sqlite3"))
        self.assertEqual(database.stat().st_mode & 0o777, 0o600)
        journal = database.with_name(database.name + "-journal")
        target = outside / "canary"
        target.write_bytes(b"outside")
        journal.symlink_to(target)
        self.cli("scan", code=1)
        self.assertEqual(target.read_bytes(), b"outside")
        journal.unlink()
        hardlink = outside / "database"
        os.link(database, hardlink)
        self.cli("scan", code=1)
        hardlink.unlink()
        database.unlink()
        os.mkfifo(database, 0o600)
        self.cli("init", code=1)

    def test_nested_repository_and_worktree_isolation(self):
        self.write("nested/probe.py", "def probe_secret(): pass\n")
        self.write("routes.py", "def route(): pass\n")
        self.commit()
        self.git("init", "-q", cwd=self.root / "nested")
        scan = self.initialize()
        self.assertEqual(scan["coverage_skipped"]["nested repository"], 1)
        self.assertEqual(self.data("context", "probe secret")["files"], [])
        worktree = self.base / "linked"
        self.git("worktree", "add", "--detach", str(worktree))
        self.assertNotEqual(self.data("init")["id"], self.data("init", root=worktree)["id"])
        self.assertEqual(self.data("scan", root=worktree)["eligible_files"], 2)

    def test_ast_locations_aliases_ambiguity_and_dynamic_import(self):
        self.write("pkg/__init__.py", "from .routing import Router\n")
        self.write("pkg/storage.py", "from .routing import Router\n")
        self.write("dup.py", "")
        self.write("src/dup.py", "")
        self.write("pkg/routing.py", """import os as system, dup
if False:
    from . import storage as data
class Router:
    @decorate
    async def dispatch(self):
        def helper():
            return __import__("somewhere")
        return helper()
""")
        self.initialize()
        files = self.data("context", "routing dispatch", "--budget", "16000")["files"]
        route = next(file for file in files if file["path"] == "pkg/routing.py")
        by_name = {item["name"]: item for item in route["symbols"]}
        self.assertEqual(by_name["dispatch"]["qualified_name"], "Router.dispatch")
        self.assertEqual(by_name["dispatch"]["line"], 6)
        self.assertEqual(by_name["dispatch"]["kind"], "async function")
        self.assertEqual(by_name["helper"]["qualified_name"], "Router.dispatch.helper")
        imports = route["imports"]
        self.assertEqual(len(imports), 3)
        self.assertEqual(next(item for item in imports if item["module"] == "os")["alias"], "system")
        dup = next(item for item in imports if item["module"] == "dup")
        self.assertNotIn("relationship", dup)
        relative = next(item for item in imports if item["module"] == ".")
        self.assertEqual(relative["relationship"]["target"], "pkg/storage.py")
        self.assertEqual(relative["line"], 3)
        self.write("pkg/__init__.py", "storage = object()\n")
        self.data("scan")
        files = self.data("context", "routing dispatch", "--budget", "16000")["files"]
        route = next(file for file in files if file["path"] == "pkg/routing.py")
        relative = next(item for item in route["imports"] if item["module"] == ".")
        self.assertNotIn("relationship", relative)
        self.assertIn("ambiguous", relative["resolution"])

    def test_all_note_types_cli_validation_and_budget_boundary(self):
        self.initialize()
        self.assertIn(b"usage", self.cli("context", "--help"))
        self.cli("note", "--kind", "invalid", "m", code=2)
        self.cli("context", " ", code=1)
        self.cli("context", "task", "--budget", "1048577", code=1)
        self.cli("note", "--kind", "task", "x" * 4097, code=1)
        records = [
            self.data("note", "--kind", kind, "--file", "removed path.py",
                      'Résumé: all café tests pass \\ "claim"')
            for kind in ("decision", "task", "problem", "constraint", "observation")
        ]
        self.assertEqual(len({item["id"] for item in records}), 5)
        for item in records:
            self.assertEqual(item["provenance"], "user-provided")
            self.assertIsNotNone(datetime.fromisoformat(item["created_at"]).tzinfo)
            self.assertEqual(self.data("notes", "--kind", item["kind"]), [item])
        self.data("scan")
        for fmt in ("markdown", "json"):
            args = ("handoff", "café", "--format", fmt)
            full = self.cli(*args, "--budget", "1048576")
            self.assertEqual(self.cli(*args, "--budget", str(len(full))), full)
            smaller = self.cli(*args, "--budget", str(len(full) - 1))
            self.assertLess(len(smaller), len(full))
            self.assertEqual(self.cli(*args, "--budget", str(len(smaller))), smaller)
            if fmt == "json":
                self.assertGreater(json.loads(smaller)["omitted"]["notes"], 0)
        self.assertEqual(self.data("context", "zygotequartz")["notes"], [])

    def test_discovery_rename_branch_reset_and_rebuild(self):
        empty = self.initialize()
        self.assertIsNone(empty["revision"])
        self.assertEqual(empty["eligible_files"], 0)
        self.write(".gitignore", "ignored.py\n")
        self.write("ignored.py", "def ignored(): pass\n")
        self.write("my café.py", "def café(): pass\n")
        self.commit()
        self.git("switch", "-c", "audit-topic")
        self.data("scan")
        self.git("mv", "my café.py", "other café.py")
        self.assertEqual(self.data("status")["freshness"], "stale")
        self.git("reset", "--hard", "HEAD")
        self.assertEqual(self.data("status")["freshness"], "fresh")
        self.write(".gitignore", "")
        self.assertEqual(self.data("status")["freshness"], "stale")
        self.data("scan")
        first = self.data("context", "café ignored")["files"]
        alternate = {**self.env, "MINDPORT_HOME": str(self.base / "rebuild")}
        self.data("init", env=alternate)
        self.data("scan", env=alternate)
        self.assertEqual(self.data("context", "café ignored", env=alternate)["files"], first)
        self.assertEqual({item["path"] for item in first}, {"my café.py", "ignored.py"})
        self.cli("init", root=self.base, code=1)

    def test_corruption_diagnostic(self):
        self.initialize()
        database = next(self.state.glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("UPDATE scans SET data='{}'")
        failure = self.cli("status", code=1)
        self.assertIn(b"Preserve the database", failure)
        self.assertNotIn(b"Traceback", failure)

    def test_submodule_path_limit_and_git_environment(self):
        self.write("anchor.py", "def anchor(): pass\n")
        self.commit()
        oid = self.git("rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{oid},dependency")
        self.write("dependency/secret_probe.py", "def secret_probe(): pass\n")
        for index in range(4003):
            self.write(f"filler/{index:04}.txt", "")
        env = {**self.env, "GIT_DIR": str(self.base / "missing"),
               "GIT_INDEX_FILE": str(self.base / "missing-index"),
               "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.worktree",
               "GIT_CONFIG_VALUE_0": str(self.base)}
        self.data("init", env=env)
        scan = self.data("scan", env=env)
        self.assertEqual(scan["coverage_skipped"]["Git link"], 1)
        self.assertEqual(scan["coverage_skipped"]["path limit"], 5)
        self.assertEqual(scan["eligible_files"], 3999)
        self.assertEqual(self.data("context", "secret probe", env=env)["files"], [])

    def test_repository_replacement_and_schema_migration(self):
        first = self.data("init")
        note = self.data("note", "--kind", "decision", "Preserve the migration note.")
        database = next(self.state.glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("DROP TABLE binding")
            connection.execute("PRAGMA user_version=1")
        self.assertEqual(self.data("notes"), [note])
        self.assertEqual(self.data("init"), first)
        relocated = self.base / "relocated"
        self.root.rename(relocated)
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.assertIn(b"replaced", self.cli("notes", code=1))
        self.assertNotEqual(first["id"], self.data("init", root=relocated)["id"])

    def test_competing_writer_preserves_snapshot_and_memory(self):
        self.write("routes.py", "def route(): pass\n")
        self.initialize()
        note = self.data("note", "--kind", "task", "Keep the route note.")
        database = next(self.state.glob("*/project.sqlite3"))
        before = self.data("status")
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            error = self.cli("scan", code=1)
            self.assertIn(b"locked", error.lower())
            self.assertEqual(self.data("status"), before)
        self.assertEqual(self.data("notes"), [note])
        self.data("scan")

    @unittest.skipUnless(os.name == "posix", "POSIX link behavior")
    def test_scan_excludes_nested_symlinks_and_hard_links(self):
        source = self.write("swap/probe.py", "def probe(): pass\n")
        self.commit()
        outside = self.base / "external"
        source.parent.rename(outside)
        (self.root / "swap").symlink_to(outside, target_is_directory=True)
        os.link(outside / "probe.py", self.root / "hard.py")
        self.write("route\n# heading.py", "def route(): pass\n")
        scan = self.initialize()
        self.assertEqual(scan["coverage_skipped"]["unsafe or unreadable"], 1)
        self.assertGreaterEqual(scan["coverage_skipped"]["unsafe path"], 1)
        result = self.cli("handoff", "route")
        self.assertNotIn(b"\n# heading.py", result)
        self.assertEqual(self.data("context", "probe hard swap")["files"], [])
