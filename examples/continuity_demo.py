"""Exercise continuity through separate installed CLI processes and stores."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def main() -> None:
    with TemporaryDirectory(prefix="mindport-continuity-") as folder:
        base = Path(folder).resolve()
        source = base / "observatory"
        target = base / "detached"
        source.mkdir()
        state_a = base / "state-a"
        state_c = base / "state-c"
        portable = base / "portable"
        portable.mkdir()

        def call(*args: str, isolated: bool = False, stdin: bytes | None = None,
                 directory: Path | None = None) -> bytes:
            state = state_c if isolated else state_a
            repo = directory or (target if isolated else source)
            return subprocess.check_output(
                ["mindport", "--repo", str(repo), *args], cwd=base,
                env={**os.environ, "MINDPORT_HOME": str(state)}, input=stdin,
            )

        def data(*args: str, **kwargs) -> dict:
            return json.loads(call(*args, "--json", **kwargs))

        def git(*args: str) -> None:
            subprocess.run(["git", "-C", str(source), *args], check=True, capture_output=True)

        def write(path: str, content: str) -> None:
            file = source / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content.encode("utf-8"))

        git("init", "-q")
        git("config", "core.autocrlf", "false")
        write("observatory/__init__.py", "")
        write("observatory/auth.py", "from .sessions import lookup\n\ndef validate_session(key):\n    return lookup(key)\n")
        write("observatory/sessions.py", "def lookup(key):\n    return {'expires': 120, 'key': key}\n")
        write("observatory/routes.py", "from .auth import validate_session\n\ndef dispatch_request(key):\n    return validate_session(key)\n")
        write("tests/test_auth.py", "from observatory.auth import validate_session\n")
        write("docs/authentication.md", "# Authentication and session expiry\n\nRequests have capped session lifetimes.\n")
        for region in ("north", "south", "orbital"):
            write(f"samples/{region}.json", json.dumps([
                {"id": index, "region": region, "duration": (index * 7) % 120, "sample": "telemetry"}
                for index in range(240)
            ], indent=2))
        git("add", ".")
        git("-c", "user.name=Demo", "-c", "user.email=demo@example.invalid", "commit", "-qm", "Fixture")
        # Session A. Each operation starts its own installed CLI process.
        data("init")
        data("scan")
        task = data("task", "start", "Handle authentication session expiry", "--goal",
                    "Reject expired sessions consistently in validate_session",
                    "--criterion", "Protect request dispatch from expired sessions",
                    "--criterion", "Add a boundary test for the expiration instant",
                    "--file", "observatory/auth.py", "--file", "tests/test_auth.py")
        data("task", "decision", "Keep expiry enforcement in authentication rather than in each route.",
             "--file", "observatory/auth.py")
        write("observatory/auth.py", "from .sessions import lookup\n\ndef validate_session(key, now=0):\n"
              "    session = lookup(key)\n    return session if session['expires'] > now else None\n")
        checkpoint_a = data("checkpoint", "--input", "-", stdin=json.dumps({
            "summary": "Implemented expiry comparison in authentication.",
            "completed": "Added a clock parameter to validate_session.",
            "unfinished": "Update callers and add a boundary regression test.",
            "next_action": "Thread a clock into request dispatch.",
        }).encode())
        evidence = data("evidence", "--command", "python -m unittest tests.test_auth", "--outcome",
                        "Developer reports smoke checks passed", "--exit-code", "0",
                        "--checkpoint", checkpoint_a["id"])

        # Session B. Read only tracked state before continuing in a new CLI process.
        assert data("task", "show")["id"] == task["id"]
        resume_b = data("resume")
        assert resume_b["status"]["freshness"] == "stale" and resume_b["files"] == []
        assert resume_b["next_action"] == "Thread a clock into request dispatch."
        assert any(item["path"] == "observatory/auth.py" for item in resume_b["comparison"]["changes"])
        write("observatory/routes.py", "from .auth import validate_session\n\ndef dispatch_request(key, now):\n"
              "    return validate_session(key, now)\n")
        write("tests/test_auth.py", "from observatory.auth import validate_session\n\ndef test_active():\n"
              "    assert validate_session('example', 0)\n")
        data("checkpoint", "--summary", "Connected request dispatch to the clock parameter.",
             "--blockers", "Need the product owner's expiry boundary expectation.",
             "--unfinished", "Add a test at the exact expiry boundary.",
             "--next-action", "Confirm expiry boundary behavior and add the regression test.")
        corpus = data("scan")["eligible_bytes"]

        # Session C. Read the pack away from the source and independently index a fresh clone.
        budget = "12288"
        export = portable / "handoff.json"
        json_preview = call("handoff", "--task", task["id"], "--format", "json", "--budget", budget)
        markdown = call("handoff", "--task", task["id"], "--budget", budget)
        call("handoff", "--task", task["id"], "--format", "json", "--budget", budget, "--out", str(export))
        assert export.read_bytes() == json_preview
        inspection = data("inspect-pack", str(export), isolated=True, directory=portable)
        assert inspection["task"]["id"] == task["id"]
        subprocess.run(["git", "clone", "-q", "--no-local", str(source), str(target)],
                       check=True, capture_output=True)
        for name in ("observatory/auth.py", "observatory/routes.py", "tests/test_auth.py"):
            (target / name).write_bytes((source / name).read_bytes())
        data("init", isolated=True)
        preview = data("import-pack", str(export), "--dry-run", isolated=True)
        assert preview["foreign_project"] and preview["same_revision"] and len(preview["new_records"]) == 4
        data("import-pack", str(export), "--apply", "--allow-other-project", isolated=True)
        data("task", "select", task["id"], isolated=True)
        assert data("resume", isolated=True)["files"] == []
        data("scan", isolated=True)
        resume_args = ("resume", "--format", "json", "--budget", budget)
        resume_c = call(*resume_args, isolated=True)
        assert resume_c == call(*resume_args, isolated=True)
        recovered = json.loads(resume_c)
        history = data("history", isolated=True)["records"]
        assert recovered["status"]["freshness"] == "fresh" and recovered["task"]["id"] == task["id"]
        assert sum(item["kind"] == "checkpoint" for item in history) == 2
        assert any(item["kind"] == "decision" for item in history)
        assert any(item["id"] == evidence["id"] and item["provenance"] == "imported"
                   and item["original_provenance"] == "user-reported" for item in recovered["evidence"])
        assert any(item["field"] == "blockers" for item in recovered["progress"])
        assert any(item["field"] == "unfinished" for item in recovered["progress"])
        assert any(item["path"] == "observatory/auth.py" and item["symbols"] for item in recovered["files"])
        for artifact in (markdown, json_preview, resume_c):
            assert len(artifact) <= int(budget) and len(artifact) < corpus
            assert str(base).encode() not in artifact
        print(json.dumps({
            "eligible_corpus_bytes": corpus, "artifact_budget_bytes": int(budget),
            "markdown_handoff_bytes": len(markdown), "json_handoff_bytes": len(json_preview),
            "imported_json_resume_bytes": len(resume_c), "imported_records": len(history),
            "session_b_freshness": resume_b["status"]["freshness"],
            "session_c_freshness": recovered["status"]["freshness"],
            "evidence": "imported (originally user-reported)", "deterministic": True,
        }, indent=2))


if __name__ == "__main__":
    main()
