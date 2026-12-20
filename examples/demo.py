"""Run the installed MindPort against a disposable synthetic project."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main() -> None:
    with TemporaryDirectory(prefix="mindport-demo-") as temporary:
        base = Path(temporary)
        repo = base / "observatory-client"
        repo.mkdir()
        env = {**os.environ, "MINDPORT_HOME": str(base / "state")}

        def write(name: str, content: str) -> None:
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())

        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

        def mindport(*args: str) -> bytes:
            return subprocess.check_output(["mindport", *args], cwd=repo, env=env)

        git("init", "-q")
        write("auth/__init__.py", "")
        write("auth/cache.py", "def load_token(account):\n    return None\n")
        write("auth/refresh.py", "from .cache import load_token\n\ndef refresh_token(account):\n    return load_token(account)\n")
        write("tests/test_refresh.py", "from auth.refresh import refresh_token\n\ndef test_empty_account():\n    assert refresh_token('sample') is None\n")
        write("README.md", "# Observatory client\n\nThis client retrieves scheduled telescope observations.\n")
        write("docs/authentication.md", "# Authentication token refresh\n\nAccounts have separate cached sessions.\n")
        for name, description in (
            ("weather", "measurement by weather station"),
            ("catalog", "catalog entry by observation target"),
            ("schedule", "schedule item by telescope"),
            ("telemetry", "telemetry sample by sensor"),
        ):
            write(f"fixtures/{name}.json", json.dumps([
                {"id": number, "description": description, "value": number % 13}
                for number in range(160)
            ], indent=2) + "\n")
        git("add", ".")
        git("-c", "user.name=MindPort Demo", "-c", "user.email=demo@example.invalid",
            "commit", "-qm", "Initial synthetic project")
        write(".env", "PRIVATE_DEMO_SENTINEL=synthetic\n")
        mindport("init", "--json")
        first = json.loads(mindport("scan", "--json"))
        mindport("note", "--kind", "decision", "--file", "auth/cache.py",
                 "Serialize token refresh per account to preserve independent sessions.")
        mindport("note", "--kind", "task", "--file", "tests/test_refresh.py",
                 "Add a regression test for concurrent token refresh on the same account.")
        mindport("note", "--kind", "problem", "Concurrent token refresh can reuse a stale token.")
        write("auth/refresh.py", "from .cache import load_token\n\nclass RefreshError(Exception): pass\n\ndef refresh_token(account):\n    return load_token(account)\n")
        write("docs/authentication.md", "# Authentication token refresh\n\nAccounts have separate cached sessions. Serialize refresh per account.\n")
        write("tests/test_refresh.py", "from auth.refresh import refresh_token\n\ndef test_empty_account_token():\n    assert refresh_token('sample') is None\n")
        stale = json.loads(mindport("status", "--json"))
        assert stale["freshness"] == "stale"
        assert stale["observed"]["working_tree_eligible"] == {"modified": 3}
        second = json.loads(mindport("scan", "--json"))
        assert json.loads(mindport("status", "--json"))["freshness"] == "fresh"
        task = "Fix authentication failing after token refresh"
        budget = "4096"
        context_args = ("context", task, "--json", "--budget", budget)
        payload = mindport(*context_args)
        assert payload == mindport(*context_args)
        preview = mindport("handoff", task, "--budget", budget)
        output = base / "handoff.json"
        mindport("handoff", task, "--format", "json", "--budget", budget, "--output", str(output))
        detached = subprocess.check_output([
            sys.executable, "-I", "-c",
            "import json,sys; d=json.load(open(sys.argv[1])); "
            "print(d['task']); print(', '.join(n['kind'] for n in d['notes'])); "
            "print(', '.join(f['path'] for f in d['files']))",
            str(output),
        ], cwd=base, env={**env, "MINDPORT_HOME": str(base / "empty-state")})
        assert b"auth/refresh.py" in detached and b"decision" in detached and b"task" in detached
        assert second["coverage_skipped"]["excluded path"] >= 1
        for artifact in (payload, preview, output.read_bytes()):
            assert len(artifact) <= int(budget)
            assert len(artifact) < second["eligible_bytes"]
            assert b"PRIVATE_DEMO_SENTINEL" not in artifact and os.fsencode(str(repo)) not in artifact
        print(f"Initial corpus {first['eligible_bytes']} bytes across {first['eligible_files']} files")
        print("Stale after three file edits, fresh after rescan")
        print(f"Updated corpus {second['eligible_bytes']} bytes across {second['eligible_files']} files")
        print(f"JSON context {len(payload)} bytes, Markdown handoff {len(preview)} bytes, "
              f"JSON handoff {output.stat().st_size} bytes")
        print("Fresh process read:")
        print(detached.decode(), end="")
        print("\nActual Markdown preview:")
        print(preview.decode(), end="")


if __name__ == "__main__":
    main()
