"""Installed CLI probes for task isolation and practical history scale."""

import json
import os
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter


def main() -> None:
    with TemporaryDirectory(prefix="mindport-continuity-audit-") as directory:
        base = Path(directory).resolve()
        source, target = (base / label / "ledger" for label in ("source", "target"))
        for root in (source, target):
            root.mkdir(parents=True)
        env = {**os.environ, "MINDPORT_HOME": str(base / "state")}

        def run(root, *args):
            return subprocess.check_output(["mindport", "--repo", str(root), *args],
                                           cwd=base, env=env)

        def data(root, *args):
            return json.loads(run(root, *args, "--json"))

        def git(root, *args):
            subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)

        for root, value in ((source, 1), (target, 2)):
            git(root, "init", "-q")
            git(root, "config", "core.autocrlf", "false")
            (root / "auth.py").write_bytes(f"def authenticate(): return {value}\n".encode())
            (root / "billing.py").write_bytes(b"def collect_invoice(): return True\n")
            (root / "samples.json").write_bytes(json.dumps([
                {"device": i, "environment": "synthetic", "payload": "sensor telemetry"}
                for i in range(150)
            ]).encode())
            git(root, "add", ".")
            git(root, "-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                "commit", "-qm", f"Project {value}")
            data(root, "init")
            data(root, "scan")
        auth = data(source, "task", "start", "Authentication", "--goal", "Revise authenticate",
                    "--file", "auth.py", "--criterion", "Reject anonymous callers")
        billing = data(source, "task", "start", "Billing", "--goal", "Review invoice collection",
                       "--file", "billing.py")
        data(source, "task", "decision", "Use billing policy VENUS_ONLY", "--task", billing["id"])
        data(target, "note", "--kind", "decision", "Keep target project SATURN_ONLY")
        data(source, "task", "decision", "Gate auth with AUTH_POLICY", "--task", auth["id"])
        worktree = base / "linked"
        git(source, "worktree", "add", "--detach", str(worktree))
        assert data(worktree, "init")["id"] != data(source, "init")["id"]
        assert data(worktree, "task", "list")["tasks"] == []
        start = perf_counter()
        for index in range(300):
            data(source, "checkpoint", "--task", auth["id"], "--summary", f"Auth iteration {index}",
                 "--next-action", f"Continue auth iteration {index + 1}")
        append_seconds = perf_counter() - start
        data(source, "evidence", "--task", auth["id"], "--command", "test auth",
             "--outcome", "Reported smoke checks")
        payloads = []
        times = []
        for _ in range(5):
            start = perf_counter()
            payloads.append(run(source, "resume", "--task", auth["id"], "--json", "--budget", "8192"))
            times.append(perf_counter() - start)
        assert all(payload == payloads[0] for payload in payloads)
        auth_context = json.loads(payloads[0])
        assert auth_context["next_action"] == "Continue auth iteration 300"
        assert auth_context["task"]["criteria"] == ["Reject anonymous callers"]
        assert any(item["path"] == "auth.py" and item["symbols"] for item in auth_context["files"])
        assert b"AUTH_POLICY" in payloads[0] and b"VENUS_ONLY" not in payloads[0]
        billing_context = run(source, "resume", "--task", billing["id"], "--json")
        assert b"VENUS_ONLY" in billing_context and b"Auth iteration" not in billing_context
        artifacts = {}
        for kind in ("json", "markdown"):
            artifact = run(source, "handoff", "--task", auth["id"], "--format", kind, "--budget", "8192")
            artifacts[kind] = len(artifact)
            assert len(artifact) <= 8192 and b"SATURN_ONLY" not in artifact
            if kind == "json":
                pack = base / "transfer.json"
                pack.write_bytes(artifact)
                preview = data(target, "import-pack", str(pack))
                assert preview["foreign_project"] and not preview["same_revision"]
                assert preview["omitted"]["checkpoints"] > 0
                assert data(target, "import-pack", str(pack), "--apply", "--allow-other-project")["applied"]
                repeated = data(target, "import-pack", str(pack), "--apply", "--allow-other-project")
                assert not repeated["new_records"] and repeated["duplicates"]
        print(json.dumps({
            "checkpoints": 300, "append_seconds": round(append_seconds, 3),
            "median_resume_seconds": round(median(times), 3), "resume_bytes": len(payloads[0]),
            "handoff_bytes": artifacts, "omitted_checkpoints_in_resume": auth_context["omitted"]["checkpoints"],
            "eligible_corpus_bytes": auth_context["status"]["observed"]["eligible_bytes"],
            "relevant_task_contexts": 2, "repeated_outputs_equal": True,
        }, indent=2))


if __name__ == "__main__":
    main()
