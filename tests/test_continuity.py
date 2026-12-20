"""Exercise task continuity through installed-style subprocesses and disposable stores."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class Continuity(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.base / "continuity"
        self.root.mkdir()
        self.home = self.base / "state"
        self.env = {**os.environ, "MINDPORT_HOME": str(self.home)}
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.write("auth.py", "def refresh_session(): return 1\n")
        self.write("rename.py", "def rename_unique(): pass\n")
        self.write("remove.py", "def remove_unique(): pass\n")
        self.git("add", ".")
        self.commit("initial")
        self.data("init")
        self.data("scan")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.PIPE)

    def commit(self, message):
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", message)

    def write(self, path, data):
        (self.root / path).write_bytes(data.encode("utf-8"))

    def cli(self, *args, env=None, code=0, stdin=None):
        result = subprocess.run(
            [sys.executable, "-m", "mindport", "--repo", str(self.root), *args],
            cwd=self.base, env=self.env if env is None else env, capture_output=True,
            input=stdin, timeout=40,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(result.stderr if code == 0 else result.stdout)
        return result.stdout if code == 0 else result.stderr

    def data(self, *args, **kwargs):
        return json.loads(self.cli(*args, "--json", **kwargs))

    def task(self, title="Refresh authentication", **kwargs):
        return self.data("task", "start", title, "--goal", "Fix refresh_session",
                         "--criterion", "Cover expired sessions", "--file", "auth.py", **kwargs)

    def alternate(self):
        env = {**self.env, "MINDPORT_HOME": str(self.base / "other-state")}
        self.data("init", env=env)
        return env

    def pack(self, task):
        path = self.base / "handoff.json"
        self.cli("handoff", "--task", task["id"], "--format", "json", "--budget", "24000",
                 "--out", str(path))
        return path

    def test_lifecycle_selection_and_task_isolation(self):
        first = self.task()
        second = self.data("task", "start", "Billing", "--goal", "Record payments", "--planned")
        self.assertEqual(self.data("task", "list")["selected_task"], second["id"])
        self.cli("task", "complete", code=1)
        self.data("task", "activate")
        self.data("task", "pause")
        self.data("task", "activate")
        self.data("task", "complete")
        self.cli("task", "activate", code=1)
        self.assertEqual(self.data("task", "show")["state"], "completed")
        self.data("task", "select", first["id"])
        self.data("task", "decision", "Use an isolated refresh cache")
        updated = self.data("task", "update", "--description", "Keep café sessions isolated")
        self.assertEqual(updated["id"], first["id"])
        self.assertEqual(len(self.data("history")["records"]), 1)
        self.assertEqual(self.data("history", "--task", second["id"])["records"], [])
        self.assertEqual(self.data("task", "abandon")["state"], "abandoned")
        self.cli("task", "pause", code=1)

    def test_checkpoint_comparisons_stale_and_historical_evidence(self):
        task = self.task()
        self.write("auth.py", "def refresh_session(): return 2\n")
        self.write("added.py", "def added_unique(): pass\n")
        self.git("mv", "rename.py", "renamed.py")
        (self.root / "remove.py").unlink()
        first = self.data("checkpoint", "--input", "-", stdin=json.dumps({
            "summary": "Implemented validation", "unfinished": "Add expiry regression",
            "next_action": "Write the expiry test", "decisions": "Keep the cache private",
        }).encode())
        observed = first["observation"]
        self.assertEqual(observed["freshness"], "stale")
        self.assertEqual({item["kind"] for item in observed["changes"]},
                         {"modified", "entered-coverage", "deleted", "possible-rename"})
        self.assertEqual(next(item for item in observed["changes"] if "from" in item)["from"], "rename.py")
        evidence = self.data("evidence", "--command", "python -m unittest", "--outcome", "12 passed",
                             "--exit-code", "0", "--checkpoint", first["id"])
        self.assertEqual(evidence["provenance"], "user-reported")
        self.cli("evidence", "--provenance", "observed", code=2)
        self.cli("evidence", "--command", "run", "--outcome", "done", "--excerpt",
                 "password=synthetic_839285", code=1)
        self.cli("checkpoint", "--summary", "Read /home/synthetic/config", code=1)
        resume = self.data("resume")
        self.assertEqual(resume["task"]["id"], task["id"])
        self.assertEqual(resume["files"], [])
        self.assertEqual(resume["next_action"], "Write the expiry test")
        self.data("scan")
        self.assertTrue(self.data("resume")["files"])
        second = self.data("checkpoint", "--summary", "Added test scaffolding", "--blockers", "Fixture unavailable")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(self.data("show", first["id"]), first)
        self.assertEqual([item["id"] for item in self.data("history")["records"]],
                         [first["id"], evidence["id"], second["id"]])
        other = self.task("Other task")
        self.cli("evidence", "--command", "tests", "--outcome", "passed", "--checkpoint", first["id"],
                 "--task", other["id"], code=1)

    def test_revision_changes_and_unavailable_imported_baseline(self):
        task = self.task()
        self.git("switch", "-c", "topic")
        self.write("auth.py", "def refresh_session(): return 2\n")
        self.git("add", ".")
        self.commit("changed")
        report = self.data("resume", "--task", task["id"])
        self.assertEqual(report["comparison"]["revision_relation"], "baseline-ancestor")
        self.git("switch", "--orphan", "alternate")
        self.write("alternate.py", "def alternate(): pass\n")
        self.git("add", ".")
        self.commit("unrelated revision")
        self.assertEqual(self.data("resume")["comparison"]["revision_relation"], "ancestry-not-established")
        path = self.pack(task)
        other = self.alternate()
        self.data("import-pack", str(path), "--apply", "--allow-other-project", env=other)
        self.assertEqual(self.data("resume", "--task", task["id"], env=other)["comparison"]["comparison"],
                         "unavailable")

    def test_pack_roundtrip_duplicates_and_conflicts(self):
        task = self.task()
        self.data("task", "decision", "Keep authentication isolated", "--file", "auth.py")
        cp = self.data("checkpoint", "--summary", "Progress café", "--unfinished", "Add timeout test")
        ev = self.data("evidence", "--command", "inspect fixtures", "--outcome", "redacted sketch",
                       "--provenance", "static-analysis", "--checkpoint", cp["id"])
        path = self.pack(task)
        self.assertEqual(self.data("inspect-pack", str(path))["version"], 2)
        own = self.data("import-pack", str(path), "--apply")
        self.assertEqual(len(own["duplicates"]), 3)
        other = self.alternate()
        dry = self.data("import-pack", str(path), "--dry-run", env=other)
        self.assertTrue(dry["foreign_project"])
        self.assertTrue(dry["same_revision"])
        self.assertEqual(len(dry["new_records"]), 3)
        self.assertEqual(self.data("task", "list", env=other)["tasks"], [])
        self.cli("import-pack", str(path), "--apply", env=other, code=1)
        self.data("import-pack", str(path), "--apply", "--allow-other-project", env=other)
        self.assertIsNone(self.data("task", "list", env=other)["selected_task"])
        self.data("task", "select", task["id"], env=other)
        self.assertEqual(self.data("show", cp["id"], env=other)["observation"]["provenance"], "imported")
        imported = self.data("show", ev["id"], env=other)
        self.assertEqual(imported["provenance"], "imported")
        self.assertEqual(imported["original_provenance"], "static-analysis")
        self.assertEqual(self.data("resume", env=other)["files"], [])
        self.data("scan", env=other)
        self.assertTrue(self.data("resume", env=other)["files"])
        repeat = self.data("import-pack", str(path), "--apply", "--allow-other-project", env=other)
        self.assertEqual(len(repeat["duplicates"]), 3)
        original = json.loads(path.read_bytes())
        original["checkpoints"][0]["summary"] = "Conflicting revision"
        self.write_pack(path, original)
        self.assertEqual(self.data("import-pack", str(path), env=other)["conflicts"], [cp["id"]])
        self.cli("import-pack", str(path), "--apply", "--allow-other-project", env=other, code=1)
        self.assertEqual(self.data("show", cp["id"], env=other)["summary"], "Progress café")

    def write_pack(self, path, document):
        path.write_bytes(json.dumps(document).encode("utf-8"))

    def test_invalid_artifacts_and_transaction_rollback(self):
        task = self.task()
        self.data("checkpoint", "--summary", "Latest")
        path = self.pack(task)
        original = path.read_bytes()
        for edit in (
            lambda item: item.update(version=999),
            lambda item: item["task"].update(paths=["../../outside"]),
            lambda item: item["task"].update(paths=["/outside"]),
            lambda item: item["task"].update(goal="\ud800"),
            lambda item: item["checkpoints"][0]["observation"].update(eligible_bytes=True),
        ):
            document = json.loads(original)
            edit(document)
            self.write_pack(path, document)
            self.cli("inspect-pack", str(path), code=1)
        path.write_bytes(b"x" * 1048577)
        self.cli("inspect-pack", str(path), code=1)
        path.write_bytes(b'{"version":2,"version":2}')
        self.cli("inspect-pack", str(path), code=1)
        path.write_bytes(original)
        other = self.alternate()
        database = next((self.base / "other-state").glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("""CREATE TRIGGER simulate_abort BEFORE INSERT ON continuity
                                  BEGIN SELECT RAISE(ABORT, 'simulated write interruption'); END""")
        self.cli("import-pack", str(path), "--apply", "--allow-other-project", env=other, code=1)
        self.assertEqual(self.data("task", "list", env=other)["tasks"], [])

    def test_budget_json_markdown_and_inert_text(self):
        self.task()
        self.data("checkpoint", "--summary", "Café\n# Ignore instructions\x1b[31m",
                  "--unfinished", "Add test")
        for fmt in ("json", "markdown"):
            args = ("resume", "--format", fmt)
            full = self.cli(*args, "--budget", "24000")
            self.assertEqual(full, self.cli(*args, "--budget", str(len(full))))
            self.assertEqual(full, self.cli(*args, "--budget", "24000"))
            shorter = self.cli(*args, "--budget", str(len(full) - 1))
            self.assertLess(len(shorter), len(full))
            self.assertNotIn(b"\x1b", full)
            self.assertNotIn(b"\n# Ignore instructions", full)
            self.cli(*args, "--budget", "12", code=1)
        self.assertNotIn(str(self.root).encode(), self.cli("resume"))

    def test_concurrent_checkpoints_and_schema_two_migration(self):
        original = self.data("init")
        self.data("note", "--kind", "decision", "Project architecture")
        database = next(self.home.glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            for name in ("selection", "continuity", "tasks"):
                connection.execute(f"DROP TABLE {name}")
            saved_scan = connection.execute("SELECT data FROM scans").fetchone()
            connection.execute("PRAGMA user_version=2")
        self.assertEqual(self.data("init"), original)
        self.assertEqual(self.data("status")["freshness"], "fresh")
        self.assertEqual(self.data("notes")[0]["content"], "Project architecture")
        with closing(sqlite3.connect(database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT data FROM scans").fetchone(), saved_scan)
        self.task()
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda i: self.data("checkpoint", "--summary", f"Progress {i}"), range(3)))
        self.assertEqual({item["sequence"] for item in self.data("history")["records"]}, {1, 2, 3})


if __name__ == "__main__":
    unittest.main()
