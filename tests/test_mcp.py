"""Optional SDK and real subprocess protocol checks for the local MCP boundary."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from mindport.mcp_server import ProjectTools
from mindport.repository import MindPortError


class McpTools(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "repo with spaces ☕"
        self.root.mkdir()
        self.env = {**os.environ, "MINDPORT_HOME": str(self.base / "state")}
        self.env_patch = patch.dict(os.environ, {"MINDPORT_HOME": self.env["MINDPORT_HOME"]})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.run_git("init", "-q")
        self.run_git("config", "user.name", "MCP test")
        self.run_git("config", "user.email", "mcp@example.invalid")
        (self.root / "auth.py").write_text("def refreshToken():\n    return True\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "initial")
        self.cli("init")
        self.cli("scan")
        self.tools = ProjectTools(self.root)

    def run_git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "mindport", "--repo", str(self.root), *args],
                              cwd=self.root, env=self.env, check=True, capture_output=True, timeout=15)

    def test_tools_are_real_bounded_and_read_only(self):
        database = next((self.base / "state").rglob("project.sqlite3"))
        before = database.stat().st_mtime_ns
        status = self.tools.project_status()
        self.assertEqual(status["freshness"], "fresh")
        mapping = self.tools.repository_map()
        self.assertEqual(mapping["data"]["indexed_files"], 1)
        result = self.tools.search("refreshToken", type="symbol")
        self.assertEqual(result["data"]["results"][0]["label"], "refreshToken")
        self.assertEqual(self.tools.dependencies("auth.py")["data"]["relationships"], [])
        self.assertEqual(self.tools.dependents("auth.py")["data"]["relationships"], [])
        self.assertIn("direct_dependents", self.tools.impact(["auth.py"])["data"])
        self.assertEqual(self.tools.task_list()["data"]["tasks"], [])
        self.assertEqual(database.stat().st_mtime_ns, before)
        task = json.loads(self.cli("task", "start", "Persist protocol memory", "--goal", "Use durable task state").stdout)
        self.cli("checkpoint", "--summary", "Session A checked token refresh",
                 "--unfinished", "Add token regression coverage")
        self.assertEqual(self.tools.task_details(task["id"])["data"]["title"], "Persist protocol memory")
        self.assertEqual(self.tools.resume()["data"]["task"]["id"], task["id"])
        self.assertEqual(self.tools.handoff_preview()["data"]["type"], "handoff")
        self.assertEqual(self.tools.context("refreshToken")["data"]["task"], "refreshToken")
        tight = self.tools.search("refreshToken", budget_bytes=512)
        self.assertLessEqual(len(json.dumps(tight, ensure_ascii=False).encode()), 512)
        self.assertGreater(tight["omitted"]["data"], 0)
        for method, args in ((self.tools.search, ("secret",)),
                             (self.tools.repository_map, ()),
                             (self.tools.project_status, ())):
            response = method(*args, **({"budget_bytes": 700} if method is self.tools.project_status else {}))
            self.assertLessEqual(len(json.dumps(response, ensure_ascii=False).encode()), 700 if method is self.tools.project_status else 24_000)
        with self.assertRaises(MindPortError):
            self.tools.dependencies("../outside.py")
        with self.assertRaises(MindPortError):
            self.tools.search("x", budget_bytes=511)
        with self.assertRaises(MindPortError):
            self.tools.repository_map(depth=True)
        cli_search = json.loads(self.cli("search", "refreshToken", "--type", "symbol", "--json").stdout)
        self.assertEqual(cli_search["results"], result["data"]["results"])
        (self.root / "auth.py").write_text("def replacement(): return True\n", encoding="utf-8")
        stale = self.tools.search("refreshToken", type="symbol")
        self.assertEqual(stale["freshness"], "stale")
        self.assertEqual(stale["data"]["results"], [])

    def test_connection_snippets_preserve_unicode_and_spaces_without_writing(self):
        # Match legacy Windows consoles where a Unicode path may not encode.
        self.env["PYTHONIOENCODING"] = "cp1252"
        for client in ("claude", "gemini", "antigravity"):
            result = self.cli("connect", client)
            config = json.loads(result.stdout.decode().split("\n", 1)[1])
            self.assertEqual(config["mcpServers"]["mindport"]["args"],
                             ["mcp", "--project", str(self.root)])
        codex = self.cli("connect", "codex").stdout.decode()
        parsed_codex = tomllib.loads(codex)
        self.assertEqual(parsed_codex["mcp_servers"]["mindport"]["args"],
                         ["mcp", "--project", str(self.root)])
        self.assertTrue(codex.isascii())

    @unittest.skipUnless(__import__("importlib").util.find_spec("mcp"), "optional MCP SDK not installed")
    def test_mcp_protocol_tool_calls_and_second_session(self):
        from mcp import Client
        from mindport.mcp_server import build_server

        async def exchange(target, *, task_id=None):
            async with Client(target, read_timeout_seconds=8) as session:
                listed = await session.list_tools()
                self.assertEqual({item.name for item in listed.tools}, {
                    "project_status", "repository_map", "search", "dependencies", "dependents", "impact",
                    "task_list", "task_details", "resume", "context", "handoff_preview"})
                schemas = {item.name: item.input_schema for item in listed.tools}
                self.assertTrue(all("project" not in schema.get("properties", {}) for schema in schemas.values()))
                unknown = await session.call_tool("arbitrary_filesystem_read", {})
                self.assertTrue(unknown.is_error)
                unauthorized = await session.call_tool("project_status", {"project": str(self.base)})
                self.assertFalse(unauthorized.is_error, unauthorized.content)
                expected_id = self.tools.project_status()["project"]["id"]
                self.assertEqual(unauthorized.structured_content["project"]["id"], expected_id)
                status = await session.call_tool("project_status", {})
                self.assertFalse(status.is_error, status.content)
                self.assertEqual(status.structured_content["freshness"], "fresh")
                found = await session.call_tool("search", {"query": "refreshToken", "type": "symbol"})
                self.assertFalse(found.is_error, found.content)
                self.assertEqual(found.structured_content["data"]["results"][0]["label"], "refreshToken")
                for name, arguments in (
                    ("repository_map", {}),
                    ("dependencies", {"reference": "auth.py"}),
                    ("dependents", {"reference": "auth.py"}),
                    ("impact", {"references": ["auth.py"]}),
                    ("task_list", {}),
                    ("resume", {}),
                    ("context", {"query": "refreshToken"}),
                    ("handoff_preview", {}),
                ):
                    result = await session.call_tool(name, arguments)
                    self.assertFalse(result.is_error, (name, result.content))
                    self.assertIn("freshness", result.structured_content)
                if task_id:
                    details = await session.call_tool("task_details", {"task_id": task_id})
                    self.assertFalse(details.is_error, details.content)
                    self.assertEqual(details.structured_content["data"]["title"], "Persist across assistants")
                    self.assertEqual(details.structured_content["data"]["id"], task_id)

        async def exchanges():
            await exchange(build_server(self.root))
            task = json.loads(self.cli("task", "start", "Persist across assistants", "--goal",
                                       "Resume durable engineering work").stdout)
            self.cli("checkpoint", "--summary", "Session A inspected the token module",
                     "--unfinished", "Add refresh token test coverage")
            # A newly constructed server and client session read the persisted task with no prior messages.
            await exchange(build_server(self.root), task_id=task["id"])

        asyncio.run(exchanges())

    @unittest.skipIf(os.environ.get("MINDPORT_SKIP_MCP_STDIO") == "1",
                     "stdio subprocess disabled for constrained local sandbox")
    @unittest.skipUnless(__import__("importlib").util.find_spec("mcp"), "optional MCP SDK not installed")
    def test_stdio_subprocess_protocol(self):
        from mcp import Client, StdioServerParameters

        async def exchange():
            server = StdioServerParameters(command=sys.executable,
                args=["-m", "mindport", "mcp", "--project", str(self.root)], env=self.env)
            async with Client(server, read_timeout_seconds=8) as client:
                tools = await client.list_tools()
                self.assertIn("project_status", {tool.name for tool in tools.tools})
                result = await client.call_tool("project_status", {})
                self.assertFalse(result.is_error, result.content)
                self.assertEqual(result.structured_content["freshness"], "fresh")
                rejected = await client.call_tool("project_status", {"project": str(self.base)})
                self.assertFalse(rejected.is_error, rejected.content)
                self.assertEqual(rejected.structured_content["project"]["id"],
                                 self.tools.project_status()["project"]["id"])
                recovered = await client.call_tool("project_status", {})
                self.assertFalse(recovered.is_error, recovered.content)

        asyncio.run(exchange())


if __name__ == "__main__":
    unittest.main()
