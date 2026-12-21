"""Create and explore a disposable synthetic service with an installed MindPort."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FILES = {
    "service/__init__.py": "",
    "service/auth.py": """from . import database
from . import config

class Authenticator:
    def validate(self, token):
        return database.lookup(token) and token != config.DISABLED_TOKEN

def refresh_token(token):
    return Authenticator().validate(token)
""",
    "service/routes.py": """from .auth import refresh_token
from .utils import response

def refresh_route(token):
    return response(refresh_token(token))
""",
    "service/config.py": "DISABLED_TOKEN = 'disabled-in-demo'\n",
    "service/database.py": """from . import cache

def lookup(token):
    return cache.is_cached(token)
""",
    "service/cache.py": """from . import database

def is_cached(token):
    return token == 'synthetic'
""",
    "service/utils.py": "def response(value): return {'ok': bool(value)}\n",
    "service/server.py": "from .routes import refresh_route\n",
    "tests/test_routes.py": "from service.routes import refresh_route\n",
    "tests/test_auth.py": "def test_config_for_auth(): assert True\n",
    "client/session.ts": "export const endpoint = '/refresh';\n",
    "README.md": "# Synthetic authentication service\n",
}


def prepare(base):
    cli = shutil.which("mindport")
    if not cli:
        raise RuntimeError("Install MindPort and put mindport on PATH.")
    repo = base / "repository"
    repo.mkdir(parents=True)
    for name, content in FILES.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())
    env = {**os.environ, "MINDPORT_HOME": str(base / "state"), "PYTHONIOENCODING": "utf-8"}

    def git(*args):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=Demo", "-c", "user.email=demo@example.invalid", "commit", "-qm", "Synthetic service")

    def command(*args):
        return subprocess.run([cli, *args], cwd=repo, env=env, check=True,
                              capture_output=True, timeout=30).stdout

    command("init")
    command("scan")
    command("task", "start", "Document cache ownership", "--goal", "Clarify the persistence cycle",
            "--file", "service/database.py")
    command("checkpoint", "--summary", "Mapped cache and database cycle", "--unfinished", "Document ownership")
    command("task", "pause")
    command("task", "start", "Harden authentication refresh", "--goal", "Preserve token rejection and route behavior",
            "--criterion", "Document legacy cache interaction", "--file", "service/auth.py")
    command("task", "decision", "Keep token validation behind Authenticator", "--file", "service/auth.py")
    command("note", "The cache and database form a static import cycle", "--kind", "problem",
            "--file", "service/database.py")
    command("checkpoint", "--summary", "Mapped authentication and route dependencies",
            "--completed", "Traced imports", "--unfinished", "Add a refresh regression case",
            "--blockers", "Clarify test fixture ownership")
    command("evidence", "--command", "Review synthetic imports", "--outcome",
            "Observed route-to-auth import in fixture", "--provenance", "user-reported")
    return repo, env, command


def demonstrate(base, interactive):
    repo, env, command = prepare(base)
    mapping = json.loads(command("map", "--depth", "3", "--format", "json"))
    assert mapping["indexed_files"] == len(FILES)
    hits = json.loads(command("search", "refresh_token", "--type", "symbol", "--json"))["results"]
    assert hits[0]["path"] == "service/auth.py"
    dependencies = json.loads(command("dependencies", "service/auth.py", "--json"))
    assert {item["file"] for item in dependencies["relationships"]} == {"service/config.py", "service/database.py"}
    trace = json.loads(command("trace", "service/auth.py", "--depth", "4", "--json"))
    assert trace["cycles"]
    impact = json.loads(command("impact", "service/auth.py", "--json"))
    assert {item["file"] for item in impact["direct_dependents"]} == {"service/routes.py"}
    assert {item["file"] for item in impact["transitive_dependents"]} == {"service/server.py", "tests/test_routes.py"}
    assert {item["file"]: item["reason"] for item in impact["potential_tests"]} == {
        "tests/test_auth.py": "filename heuristic", "tests/test_routes.py": "indexed import path",
    }
    assert any(item["record"]["type"] == "decision" for item in impact["recorded_associations"])
    task = json.loads(command("task", "show", "--json"))
    history = json.loads(command("history", "--json"))
    resume = json.loads(command("resume", "--json", "--budget", "16384"))
    assert resume["task"]["id"] == task["id"]
    assert len(history["records"]) == 3
    handoff = base / "handoff.json"
    command("handoff", "--format", "json", "--output", str(handoff))
    command("inspect-pack", str(handoff))
    for args in (("map", "--depth", "3", "--limit", "12"), ("search", "refresh_token", "--type", "symbol"),
                 ("dependencies", "service/auth.py"), ("impact", "service/auth.py"), ("ui", "--snapshot")):
        print("mindport", *args, flush=True)
        sys.stdout.buffer.write(command(*args))
        sys.stdout.buffer.flush()
    print(f"Verified resume and portable handoff ({handoff.stat().st_size} bytes).", flush=True)
    if interactive:
        subprocess.run(["mindport", "ui"], cwd=repo, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive", action="store_true", help="Open the interactive explorer after CLI checks")
    parser.add_argument("--keep", type=Path, help="Keep repository and handoff under a new directory")
    args = parser.parse_args()
    if args.keep:
        folder = args.keep.resolve()
        folder.mkdir()
        demonstrate(folder, args.interactive)
    else:
        with tempfile.TemporaryDirectory() as directory:
            demonstrate(Path(directory).resolve(), args.interactive)


if __name__ == "__main__":
    main()
