"""Reproducible retrieval benchmark. Run with an installed mindport on PATH."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

FILES = {
    "service/__init__.py": "",
    "service/session.py": "from .vault import rotate_key\n\ndef refresh_session(): return rotate_key()\n",
    "service/vault.py": "def rotate_key(): return 'synthetic'\n",
    "service/routes.py": "from .session import refresh_session\n\ndef dispatch_endpoint(): return refresh_session()\n",
    "service/records.py": "import sqlite3\n\ndef persist_invoice(): return sqlite3.connect(':memory:')\n",
    "service/settings.py": "def load_config(): return {'timeout': 5}\n",
    "service/failures.py": "class RetryDeadline(Exception): pass\n\ndef handle_timeout(): raise RetryDeadline()\n",
    "tests/test_routes.py": "from service.routes import dispatch_endpoint\n\ndef test_endpoint_contract(): assert dispatch_endpoint()\n",
    "web/dashboard.ts": "export const dashboard = 'sample';\n",
    "ops/timeout/timeout.md": "# Timeout for office projector\n",
    "docs/session/refresh_session_notes.md": "# Refresh a browser design mockup\n",
    "docs/db.md": "# Invoice persistence with SQLite\n",
    "docs/config.md": "# Service config and timeout\n",
    "docs/roadmap.md": "# Implement dashboard export next quarter\n",
}
MEMORY = (
    ("decision", "service/records.py", "Persist invoice rows in SQLite, one transaction per invoice."),
    ("constraint", "service/settings.py", "The timeout config defaults to five seconds."),
    ("problem", "service/failures.py", "Timeout handling can raise RetryDeadline."),
    ("task", "tests/test_routes.py", "Finish the endpoint contract test."),
    ("observation", "web/dashboard.ts", "The dashboard TypeScript fixture has no parser."),
    ("decision", "service/vault.py", "Keep session refresh key rotation isolated in the vault."),
)
# Task, expected first path, relevant paths, expected symbols, edges, and note kinds.
CASES = (
    ("refresh session key rotation", "service/session.py",
     {"service/session.py", "service/vault.py"}, {"refresh_session", "rotate_key"},
     {("service/session.py", "service/vault.py")}, {"decision"}),
    ("dispatch endpoint routing", "service/routes.py",
     {"service/routes.py", "tests/test_routes.py"}, {"dispatch_endpoint"},
     {("service/routes.py", "service/session.py")}, {"task"}),
    ("persist invoice SQLite", "service/records.py",
     {"service/records.py", "docs/db.md"}, {"persist_invoice"}, set(), {"decision"}),
    ("load config", "service/settings.py",
     {"service/settings.py", "docs/config.md"}, {"load_config"}, set(), {"constraint"}),
    ("handle timeout RetryDeadline", "service/failures.py",
     {"service/failures.py"}, {"handle_timeout", "RetryDeadline"}, set(), {"problem"}),
    ("test endpoint contract", "tests/test_routes.py",
     {"tests/test_routes.py", "service/routes.py"}, {"test_endpoint_contract"},
     {("tests/test_routes.py", "service/routes.py")}, {"task"}),
    ("dashboard TypeScript", "web/dashboard.ts",
     {"web/dashboard.ts", "docs/roadmap.md"}, set(), set(), {"observation"}),
    ("xylophone", None, set(), set(), set(), set()),
)


def verify(executable="mindport"):
    with TemporaryDirectory(prefix="mindport-audit-") as folder:
        base = Path(folder).resolve()
        repo = base / "ledger"
        repo.mkdir()
        env = {**os.environ, "MINDPORT_HOME": str(base / "state"),
               "HTTP_PROXY": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1"}

        def call(*args: str) -> bytes:
            return subprocess.check_output([executable, "--repo", str(repo), *args], cwd=base, env=env)

        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        for name, content in FILES.items():
            file = repo / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content.encode())
        # Independent measurement against files eligible under the published contract.
        writeup = json.dumps([{"account": i, "minutes": i % 60} for i in range(350)], indent=2)
        (repo / "samples.json").write_bytes(writeup.encode())
        corpus = sum(len(value.encode()) for value in FILES.values()) + len(writeup.encode())
        call("init", "--json")
        scan = json.loads(call("scan", "--json"))
        assert scan["eligible_bytes"] == corpus
        for kind, path, content in MEMORY:
            call("note", "--kind", kind, "--file", path, content, "--json")

        report = {"eligible_bytes": corpus, "files": scan["eligible_files"],
                  "notes": len(MEMORY), "budget": 4096, "tasks": []}
        for query, expected_top, expected, symbols, edges, notes in CASES:
            args = ("context", query, "--json", "--budget", "4096")
            payload = call(*args)
            assert len(payload) <= 4096 and payload == call(*args)
            obj = json.loads(payload)
            paths = [record["path"] for record in obj["files"]]
            found_symbols = {symbol["name"] for f in obj["files"] for symbol in f["symbols"]}
            found_edges = {(f["path"], item["relationship"]["target"])
                           for f in obj["files"] for item in f["imports"] if "relationship" in item}
            assert all(f["provenance"] == "observed" for f in obj["files"])
            assert all(n["provenance"] == "user-provided" for n in obj["notes"])
            assert all(item["relationship"]["provenance"] == "derived"
                       for f in obj["files"] for item in f["imports"] if "relationship" in item)
            report["tasks"].append({
                "query": query, "top": paths[0] if paths else None,
                "top_correct": (paths[0] if paths else None) == expected_top,
                "expected_files": len(expected), "recalled_files": len(expected.intersection(paths)),
                "irrelevant_files": sorted(set(paths) - expected),
                "missing_symbols": sorted(symbols - found_symbols),
                "missing_edges": sorted(edges - found_edges),
                "missing_note_kinds": sorted(notes - {note["kind"] for note in obj["notes"]}),
                "bytes": len(payload),
            })
        query = CASES[0][0]
        for fmt in ("markdown", "json"):
            preview = call("handoff", query, "--format", fmt, "--budget", "4096")
            location = base / f"detached.{fmt}"
            call("handoff", query, "--format", fmt, "--budget", "4096", "--output", str(location))
            assert preview == location.read_bytes() and len(preview) <= 4096
            assert os.fsencode(repo) not in preview and os.fsencode(base / "state") not in preview
            report[f"{fmt}_bytes"] = len(preview)
        return report


if __name__ == "__main__":
    import sys
    print(json.dumps(verify(*sys.argv[1:]), indent=2))
