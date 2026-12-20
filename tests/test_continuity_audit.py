"""Independent regression cases for continuity trust and transfer boundaries."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4


class PortabilityAudit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.repo = self.base / "ledger"
        self.git("init", "-q", str(self.repo))
        self.git("-C", str(self.repo), "config", "core.autocrlf", "false")
        (self.repo / "billing.py").write_bytes(b"def invoice(): return 1\n")
        self.src = self.base / "source"
        self.dst = self.base / "destination"
        self.pack = self.base / "transfer.json"
        self.project = self.data("init")
        self.task = self.data("task", "start", "Invoice", "--goal", "Verify billing")
        self.checkpoint = self.data("checkpoint", "--summary", "Invoice checkpoint")
        self.evidence = self.data("evidence", "--command", "run checks", "--outcome", "all passed",
                                  "--exit-code", "7", "--checkpoint", self.checkpoint["id"])

    def git(self, *args):
        return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)

    def cli(self, *args, home=None, code=0):
        result = subprocess.run([sys.executable, "-m", "mindport", "--repo", str(self.repo), *args],
                                cwd=self.base, env={**os.environ, "MINDPORT_HOME": str(home or self.src)},
                                capture_output=True, timeout=45)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(result.stderr if code == 0 else result.stdout)
        return result.stdout if code == 0 else result.stderr

    def data(self, *args, **kwargs):
        return json.loads(self.cli(*args, "--json", **kwargs))

    def source_pack(self):
        return self.data("handoff", "--budget", "24000")

    def write(self, document):
        self.pack.write_text(json.dumps(document), encoding="utf-8")

    def test_spoofed_local_project_id_needs_explicit_authorization(self):
        document = self.source_pack()
        document["evidence"][0]["id"] = uuid4().hex
        self.write(document)
        dry = self.data("import-pack", str(self.pack))
        self.assertFalse(dry["foreign_project"])
        self.assertEqual(dry["identity_verified"], False)
        self.cli("import-pack", str(self.pack), "--apply", code=1)
        self.assertEqual(len(self.data("history")["records"]), 2)
        self.data("import-pack", str(self.pack), "--apply", "--allow-unverified-source")
        self.assertEqual(len(self.data("history")["records"]), 3)

    def test_compact_pack_coverage_and_checkpoint_dependencies(self):
        document = self.source_pack()
        document["checkpoints"] = []
        document["omitted"]["checkpoints"] = 1
        self.write(document)
        self.data("init", home=self.dst)
        review = self.data("inspect-pack", str(self.pack), home=self.dst)
        self.assertEqual(review["transfer_scope"], "selected-history")
        self.assertEqual(review["omitted"]["checkpoints"], 1)
        dry = self.data("import-pack", str(self.pack), home=self.dst)
        self.assertEqual(dry["unresolved_checkpoint_references"], [self.checkpoint["id"]])
        self.cli("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst, code=1)
        self.assertEqual(self.data("task", "list", home=self.dst)["tasks"], [])
        complete = self.source_pack()
        complete["evidence"] = []
        complete["omitted"]["evidence"] = 1
        self.write(complete)
        self.data("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst)
        self.write(document)
        imported = self.data("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst)
        self.assertEqual(imported["new_records"], [self.evidence["id"]])
        self.assertEqual(self.data("show", self.evidence["id"], home=self.dst)["provenance"], "imported")

    def test_local_progress_wins_over_future_imported_claim_and_evidence_labels(self):
        document = self.source_pack()
        document["checkpoints"][0]["created_at"] = "2090-01-01T00:00:00+00:00"
        document["checkpoints"][0]["next_action"] = "Obsolete imported direction"
        self.write(document)
        self.data("init", home=self.dst)
        self.data("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst)
        self.data("task", "select", self.task["id"], home=self.dst)
        self.data("checkpoint", "--summary", "New local observation", "--next-action", "Use local plan", home=self.dst)
        result = self.data("resume", "--budget", "24000", home=self.dst)
        self.assertEqual(result["next_action"], "Use local plan")
        self.assertEqual(result["evidence"][0]["exit_code_status"], "reported-nonzero")
        self.assertEqual(result["evidence"][0]["repository_alignment"], "imported-historical")
        self.assertEqual(result["evidence"][0]["original_provenance"], "user-reported")
        self.assertEqual(self.data("resume", "--budget", "24000")["evidence"][0]["repository_alignment"],
                         "same-eligible-snapshot")

    def test_pack_invalid_structure_ignores_forged_presentation(self):
        original = self.source_pack()
        for edit in (
            lambda row: row.pop("source_revision"),
            lambda row: row["omitted"].update(checkpoints=True),
            lambda row: row["checkpoints"].append(row["checkpoints"][0]),
            lambda row: row["evidence"][0].update(created_at="not a time"),
            lambda row: row["evidence"][0].update(excerpt="password=SYNTHETIC_CANARY_442"),
            lambda row: row["task"].update(state="invented"),
        ):
            doc = json.loads(json.dumps(original))
            edit(doc)
            self.write(doc)
            self.cli("inspect-pack", str(self.pack), code=1)
        original["files"] = [{"path": "/home/synthetic/FORGED_CANARY", "proof": "verified"}]
        self.write(original)
        self.data("init", home=self.dst)
        self.data("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst)
        self.assertNotIn(b"FORGED_CANARY", self.cli("resume", "--task", self.task["id"], home=self.dst))

    def test_ignored_path_does_not_establish_deletion(self):
        (self.repo / ".gitignore").write_bytes(b"billing.py\n")
        comparison = self.data("resume")["comparison"]
        billing = next(row for row in comparison["changes"] if row["path"] == "billing.py")
        self.assertEqual(billing["kind"], "left-coverage")
        self.assertTrue((self.repo / "billing.py").is_file())

    def test_pack_dry_run_does_not_upgrade_legacy_store(self):
        self.write(self.source_pack())
        database = next(self.src.glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            for table in ("selection", "continuity", "tasks"):
                connection.execute(f"DROP TABLE {table}")
            connection.execute("PRAGMA user_version=2")
        before = database.read_bytes()
        self.cli("import-pack", str(self.pack), "--dry-run", code=1)
        self.assertEqual(database.read_bytes(), before)

    def test_every_lifecycle_edge_and_selection_independence(self):
        allowed = {
            "planned": {"activate", "abandon"},
            "active": {"pause", "complete", "abandon"},
            "paused": {"activate", "complete", "abandon"},
            "completed": set(),
            "abandoned": set(),
        }
        targets = {"activate": "active", "pause": "paused", "complete": "completed", "abandon": "abandoned"}
        for state, actions in allowed.items():
            for action, target in targets.items():
                args = ("--planned",) if state == "planned" else ()
                task = self.data("task", "start", "Duplicate title", "--goal", "Lifecycle", *args)
                if state in ("paused", "completed", "abandoned"):
                    self.data("task", {"paused": "pause", "completed": "complete", "abandoned": "abandon"}[state])
                self.data("task", "select", self.task["id"])
                if action in actions:
                    self.assertEqual(self.data("task", action, "--task", task["id"])["state"], target)
                    expected_selection = task["id"] if action == "activate" else self.task["id"]
                else:
                    before = self.data("task", "list")
                    self.cli("task", action, "--task", task["id"], code=1)
                    self.assertEqual(self.data("task", "list"), before)
                    expected_selection = self.task["id"]
                self.assertEqual(self.data("task", "list")["selected_task"], expected_selection)
                self.data("task", "select", task["id"])
                self.assertEqual(self.data("task", "show")["state"], target if action in actions else state)
        self.cli("task", "select", self.task["id"][:8], code=1)
        self.cli("task", "select", uuid4().hex, code=1)

    def test_dirty_snapshot_evidence_belongs_to_original_endpoint(self):
        original = self.data("checkpoint", "--summary", "Independent immutable text")
        (self.repo / "billing.py").write_bytes(b"def invoice(): return 2\n")
        result = self.data("resume", "--budget", "24000")
        self.assertEqual(result["evidence"][0]["repository_alignment"], "different-eligible-snapshot")
        self.data("task", "update", "--description", "Any later task text")
        self.data("note", "--kind", "decision", "Different project note")
        self.assertEqual(self.data("show", original["id"]), original)
        failure = self.cli("checkpoint", "--summary", "password=SYNTHETIC_CANARY_919", code=1)
        self.assertNotIn(b"SYNTHETIC_CANARY", failure)
        database = next(self.src.glob("*/project.sqlite3"))
        self.assertNotIn(b"SYNTHETIC_CANARY", database.read_bytes())

    def test_invalid_legacy_scan_aborts_migration(self):
        database = next(self.src.glob("*/project.sqlite3"))
        with closing(sqlite3.connect(database)) as connection, connection:
            for table in ("selection", "continuity", "tasks"):
                connection.execute(f"DROP TABLE {table}")
            connection.execute("INSERT INTO scans VALUES (1,'{}')")
            connection.execute("PRAGMA user_version=2")
        before = database.read_bytes()
        self.cli("init", code=1)
        self.assertEqual(database.read_bytes(), before)

    def test_compact_generated_pack_omits_evidence_if_dependency_cannot_fit(self):
        key = self.data("checkpoint", "--summary", "café" * 700, "--unfinished", "Later")["id"]
        evidence = self.data("evidence", "--command", "a", "--outcome", "b", "--checkpoint", key)
        for budget in (3500, 5000, 12000):
            payload = self.cli("handoff", "--format", "json", "--budget", str(budget))
            self.assertLessEqual(len(payload), budget)
            doc = json.loads(payload)
            checkpoint_ids = {item["id"] for item in doc["checkpoints"]}
            self.assertTrue(all(row["checkpoint_id"] in checkpoint_ids for row in doc["evidence"]))
            if evidence["id"] not in {row["id"] for row in doc["evidence"]}:
                self.assertGreater(doc["omitted"]["evidence"], 0)

    def test_concurrent_repeated_import_and_apply_rechecks_conflicts(self):
        from concurrent.futures import ThreadPoolExecutor

        self.write(self.source_pack())
        self.data("init", home=self.dst)
        preview = self.data("import-pack", str(self.pack), home=self.dst)
        self.assertEqual(len(preview["new_records"]), 2)

        def apply(_):
            return self.data("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(apply, range(2)))
        self.assertEqual(sorted(len(result["new_records"]) for result in results), [0, 2])
        self.assertEqual(len(self.data("history", "--task", self.task["id"], home=self.dst)["records"]), 2)
        dry = self.data("import-pack", str(self.pack), home=self.dst)
        self.assertFalse(dry["conflicts"])
        self.data("task", "update", "--task", self.task["id"], "--description", "Destination edit", home=self.dst)
        self.cli("import-pack", str(self.pack), "--apply", "--allow-other-project", home=self.dst, code=1)
        self.assertEqual(self.data("task", "show", "--task", self.task["id"], home=self.dst)["description"],
                         "Destination edit")
