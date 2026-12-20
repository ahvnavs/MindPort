"""MindPort command-line interface."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from . import __version__, context, packs, store, task_cli
from .repository import MARKER, MindPortError, excluded, git, root_at, safe_parts


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="MindPort — Switch your AI. Keep your context.")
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
    task_cli.configure(commands)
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
    root = root_at(args.repo)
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
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
        except BaseException:
            output.unlink(missing_ok=True)
            raise
        emit({"bytes_written": len(payload)}, args.json)
    else:
        sys.stdout.buffer.write(payload)


def main() -> int:
    args = parser().parse_args()
    try:
        run(args)
    except BrokenPipeError:
        return 1
    except (sqlite3.Error, json.JSONDecodeError) as error:
        print(f"mindport: Storage error ({error}). Preserve the database and retry or restore a backup.",
              file=sys.stderr)
        return 1
    except OSError as error:
        print(f"mindport: Filesystem operation failed ({error.strerror or type(error).__name__}). "
              "Check permissions and whether the destination already exists.", file=sys.stderr)
        return 1
    except (MindPortError, UnicodeError, ValueError) as error:
        print(f"mindport: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("mindport: Interrupted.", file=sys.stderr)
        return 130
    return 0
