"""Reproducible two-client-session MCP continuity demo; no model/API needed."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from mcp import Client
from mindport.mcp_server import build_server


def cli(root: Path, env: dict[str, str], *args: str) -> bytes:
    return subprocess.run([sys.executable, "-m", "mindport", "--repo", str(root), *args],
                          cwd=root, env=env, check=True, capture_output=True).stdout


async def session(root: Path, operation):
    async with Client(build_server(root)) as client:
        return await operation(client)


async def main(root: Path, env: dict[str, str], task_id: str) -> dict:
    async def session_a(client):
        return {name: (await client.call_tool(name, args)).structured_content for name, args in (
            ("project_status", {}), ("task_list", {}),
            ("search", {"query": "refreshToken", "type": "symbol"}),
            ("impact", {"references": ["auth.py"]}),
        )}

    first = await session(root, session_a)
    cli(root, env, "checkpoint", "--summary", "Session A checked refreshToken",
        "--unfinished", "Add regression coverage for invalid refresh tokens",
        "--next-action", "Write the invalid-token test and rerun it")

    async def session_b(client):
        details = await client.call_tool("task_details", {"task_id": task_id})
        resume = await client.call_tool("resume", {})
        handoff = await client.call_tool("handoff_preview", {"budget_bytes": 8192})
        return {"task_details": details.structured_content, "resume": resume.structured_content,
                "handoff_preview": handoff.structured_content}

    second = await session(root, session_b)
    return {"session_a": first, "session_b": second}


def main_sync() -> int:
    with tempfile.TemporaryDirectory(prefix="mindport mcp demo ") as temp:
        base = Path(temp)
        root = base / "agent project ☕"
        root.mkdir()
        env = {**os.environ, "MINDPORT_HOME": str(base / "mindport state")}
        subprocess.run(["git", "init", "-q"], cwd=root, env=env, check=True)
        subprocess.run(["git", "config", "user.name", "MindPort Demo"], cwd=root, env=env, check=True)
        subprocess.run(["git", "config", "user.email", "demo@example.invalid"], cwd=root, env=env, check=True)
        (root / "auth.py").write_text("def refreshToken():\n    return True\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, env=env, check=True)
        subprocess.run(["git", "commit", "-qm", "Add token refresh"], cwd=root, env=env, check=True)
        cli(root, env, "init")
        cli(root, env, "scan")
        task = json.loads(cli(root, env, "task", "start", "Harden refresh handling", "--goal",
                              "Preserve supported refresh behavior", "--criterion", "Valid tokens refresh",
                              "--file", "auth.py"))
        cli(root, env, "task", "decision", "Keep token parsing separate from persistence", "--file", "auth.py")
        print(json.dumps(asyncio.run(main(root, env, task["id"])), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main_sync())
