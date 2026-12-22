"""MindPort command-line interface."""

import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import sys

from . import __version__, context, explore_cli, packs, store, task_cli
from .presentation import safe_text, write_export
from .repository import MARKER, MindPortError, excluded, git, root_at, safe_parts


class TerminalArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        super().error(safe_text(message))


def parser() -> argparse.ArgumentParser:
    cli = TerminalArgumentParser(description="MindPort — Switch your AI. Keep your context.")
    cli.add_argument("--version", action="version", version=f"mindport {__version__}")
    cli.add_argument("--repo", type=Path, default=Path.cwd(), help="Git working directory")
    commands = cli.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("doctor", "Check Git and SQLite availability"),
        ("init", "Initialize private storage for this Git project"),
        ("scan", "Build an atomic snapshot of the working tree"),
        ("status", "Compare the current working tree with the saved scan"),
        ("note", "Record user-authored engineering memory"),
        ("notes", "List engineering memory"),
        ("context", "Retrieve task-relevant evidence and memory"),
        ("handoff", "Preview or write a portable task handoff"),
        ("mcp", "Serve read-only project intelligence over local MCP stdio"),
        ("connect", "Show reviewed setup for a coding assistant"),
    ):
        command = commands.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
        if name == "note":
            command.add_argument("content", help="Note text")
            command.add_argument("--kind", choices=store.KINDS, required=True)
            command.add_argument("--file", action="append", default=[], help="Relative reference, repeatable")
        if name == "notes":
            command.add_argument("--kind", choices=store.KINDS)
        if name in ("context", "handoff"):
            command.add_argument("task", nargs="?" if name == "handoff" else None, help="Task or search query")
            command.add_argument("--budget", type=int, default=8192, help="Maximum UTF-8 bytes, including framing")
            command.add_argument("--include-source", action="store_true", help="Include bounded excerpts from matching files")
        if name == "handoff":
            command.add_argument("--format", choices=("markdown", "json"), default="markdown")
            command.add_argument("--output", "--out", type=Path, help="Write a new file instead of printing the preview")
            command.add_argument("--task", dest="task_id", help="Export task continuity by full task ID")
        if name == "mcp":
            command.add_argument("--project", type=Path, required=True,
                                 help="Explicit Git project authorized for this server process")
        if name == "connect":
            command.add_argument("client", nargs="?", choices=("codex", "claude", "gemini", "antigravity"))
    task_cli.configure(commands)
    explore_cli.configure(commands)
    return cli


def emit(value: object, machine: bool) -> None:
    print(json.dumps(value, ensure_ascii=True, indent=None if machine else 2))


def validate_text(value: str, limit: int, label: str) -> None:
    if not value.strip() or len(value.encode("utf-8")) > limit:
        raise MindPortError(f"{label} must contain 1–{limit} UTF-8 bytes.")
    if MARKER.search(value.encode("utf-8")):
        raise MindPortError(f"{label} contains a sensitive marker. Remove it first.")


def run(args: argparse.Namespace) -> None:
    if args.command == "doctor":
        emit({"git": git(Path.cwd(), "--version").decode().strip(),
              "sqlite": sqlite3.sqlite_version, "python": sys.version.split()[0]}, args.json)
        return
    if args.command == "inspect-pack":
        emit(packs.preview(packs.read(args.pack)), args.json)
        return
    if args.command == "connect":
        root = root_at(args.repo)
        client = args.client
        executable = shutil.which("mindport") or "mindport"
        command = {"command": executable, "args": ["mcp", "--project", str(root)]}
        if client == "codex":
            print(f"# Add this entry to {Path.home() / '.codex' / 'config.toml'}; merge with existing settings.\n")
            print("[mcp_servers.mindport]")
            print("command = " + json.dumps(command["command"], ensure_ascii=False))
            print("args = " + json.dumps(command["args"], ensure_ascii=False))
        elif client in ("claude", "gemini", "antigravity"):
            target = {"claude": ".mcp.json", "gemini": ".gemini/settings.json",
                      "antigravity": ".agents/mcp_config.json"}[client]
            config = {"mcpServers": {"mindport": command}}
            print(f"# Merge this JSON into {root / target}; preserve existing entries.\n")
            print(json.dumps(config, ensure_ascii=False, indent=2))
        else:
            print("MindPort stores project memory locally and exposes it through an optional read-only MCP stdio server.")
            print("Install: python -m pip install 'mindport[mcp]'")
            print("Run from this project: " + " ".join(json.dumps(item) for item in
                                                   [command["command"], *command["args"]]))
            print("Documented configuration formats: Codex, Claude Code, Gemini CLI, Google Antigravity.")
            print("Configuration examples are not claims of native client execution verification.")
            print("Generic fallback: mindport handoff --format json --budget 8192")
        return
    if args.command == "mcp":
        from .mcp_server import serve
        serve(root_at(args.project))
        return
    root = root_at(args.repo)
    if args.command in explore_cli.COMMANDS:
        explore_cli.run(root, args)
        return
    payload = None
    write = (args.command in ("scan", "note", "checkpoint", "evidence") or
             (args.command == "task" and args.task_action not in ("list", "show")) or
             (args.command == "import-pack" and args.apply))
    with store.connect(root, initialize=args.command == "init", write=write,
                       migrate=args.command != "import-pack" or args.apply) as db:
        if args.command == "init":
            result = store.project(db)
        elif args.command == "scan":
            result = store.scan(db, root)
        elif args.command == "notes":
            result = [note for note in store.notes(db) if not args.kind or note["kind"] == args.kind]
        elif args.command == "note":
            validate_text(args.content, 4096, "Note")
            if len(args.file) > 20:
                raise MindPortError("Use at most 20 file references per note.")
            for name in args.file:
                validate_text(name, 512, "File reference")
                if excluded(safe_parts(name)):
                    raise MindPortError("File reference is excluded by the privacy rules.")
            result = store.add_note(db, args.kind, args.content, sorted(set(args.file)))
        elif args.command in task_cli.OPERATIONS:
            result, payload = task_cli.run(db, root, args)
        elif args.command == "handoff" and (args.task_id or args.task is None):
            if args.task is not None or args.include_source:
                raise MindPortError("Task handoffs take --task or the selected task and omit raw source.")
            result, payload = None, task_cli.render(db, root, args)
        else:
            status, files = store.inspect(db, root)
            result = status
            if args.command in ("context", "handoff"):
                validate_text(args.task, 2048, "Task")
                if not 1 <= args.budget <= 1024 * 1024:
                    raise MindPortError("Use a byte budget between 1 and 1048576.")
                handoff = args.command == "handoff"
                payload = context.build(root, status, files, store.notes(db), args.task, args.budget,
                                        handoff=handoff,
                                        markdown=not args.json and (not handoff or args.format == "markdown"),
                                        source=args.include_source)
    if payload is None:
        emit(result, args.json)
    elif output := getattr(args, "output", None):
        emit({"bytes_written": write_export(output, payload)}, args.json)
    else:
        sys.stdout.buffer.write(payload)


def main() -> int:
    args = parser().parse_args()
    try:
        run(args)
    except BrokenPipeError:
        return 1
    except (sqlite3.Error, json.JSONDecodeError) as error:
        print(f"mindport: Storage error ({safe_text(error)}). Preserve the database and retry or restore a backup.",
              file=sys.stderr)
        return 1
    except OSError as error:
        print(f"mindport: Filesystem operation failed ({safe_text(error.strerror or type(error).__name__)}). "
              "Check permissions and whether the destination already exists.", file=sys.stderr)
        return 1
    except (MindPortError, UnicodeError, ValueError) as error:
        print(f"mindport: {safe_text(error)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("mindport: Interrupted.", file=sys.stderr)
        return 130
    return 0
