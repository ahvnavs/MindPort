"""CLI argument declarations and dispatch for continuity operations."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import continuity as tasks, packs, store
from .repository import MindPortError

OPERATIONS = frozenset(("task", "checkpoint", "history", "show", "evidence",
                        "resume", "inspect-pack", "import-pack"))


def format_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--format", choices=("markdown", "json"), default="markdown")
    command.add_argument("--budget", type=int, default=8192, help="Maximum serialized UTF-8 bytes")


def configure(commands: argparse._SubParsersAction) -> None:
    summaries = {
        "task": "Create, select and manage project tasks",
        "checkpoint": "Append a knowledge checkpoint to a task",
        "history": "List task history records",
        "show": "Inspect an individual checkpoint, decision or evidence record",
        "evidence": "Record a verification claim without executing a command",
        "resume": "Reconstruct the selected task for a new session",
        "inspect-pack": "Validate and inspect a portable JSON pack",
        "import-pack": "Preview or explicitly import portable task memory",
    }
    for name, help_text in summaries.items():
        command = commands.add_parser(name, help=help_text, description=help_text)
        if name == "task":
            actions = command.add_subparsers(dest="task_action", required=True)
            for action in ("start", "list", "show", "update", "select", "activate",
                           "pause", "complete", "abandon", "decision"):
                sub = actions.add_parser(action)
                sub.add_argument("--json", action="store_true")
                if action == "start":
                    sub.add_argument("title")
                    sub.add_argument("--planned", action="store_true")
                    sub.add_argument("--goal", required=True)
                elif action == "select":
                    sub.add_argument("task_id")
                elif action != "list":
                    sub.add_argument("--task", dest="task_id")
                if action in ("start", "update"):
                    if action == "update":
                        sub.add_argument("--title")
                        sub.add_argument("--goal")
                        sub.add_argument("--clear-files", action="store_true")
                        sub.add_argument("--clear-criteria", action="store_true")
                    sub.add_argument("--description")
                    sub.add_argument("--criterion", dest="criteria", action="append")
                    sub.add_argument("--file", dest="paths", action="append")
                if action == "decision":
                    sub.add_argument("content")
                    sub.add_argument("--file", dest="paths", action="append", default=[])
            continue
        command.add_argument("--json", action="store_true")
        if name in ("checkpoint", "history", "evidence", "resume"):
            command.add_argument("--task", dest="task_id")
        if name == "checkpoint":
            for key in tasks.CHECKPOINT_FIELDS:
                command.add_argument("--" + key.replace("_", "-"))
            command.add_argument("--input", default=None, metavar="JSON_OR_DASH",
                                 help="Read structured fields from a JSON file or standard input")
        elif name == "show":
            command.add_argument("record_id")
        elif name == "evidence":
            command.add_argument("--command", dest="verification_command")
            command.add_argument("--outcome")
            command.add_argument("--exit-code", type=int)
            command.add_argument("--excerpt")
            command.add_argument("--checkpoint", dest="checkpoint_id")
            command.add_argument("--provenance", choices=("user-reported", "imported", "static-analysis",
                                                           "unverified-assumption"))
            command.add_argument("--input", default=None, metavar="JSON_OR_DASH")
        elif name == "resume":
            format_options(command)
        elif name in ("import-pack", "inspect-pack"):
            command.add_argument("pack", type=Path)
            if name == "import-pack":
                modes = command.add_mutually_exclusive_group()
                modes.add_argument("--dry-run", action="store_true", help="Preview only (default)")
                modes.add_argument("--apply", action="store_true", help="Write the proposed records atomically")
                command.add_argument("--allow-other-project", action="store_true")
                command.add_argument("--allow-unverified-source", action="store_true",
                                     help="Authorize new records claiming this project's ID")


def input_fields(args: argparse.Namespace, names: tuple[str, ...]) -> dict:
    fields = {}
    if args.input:
        if args.input == "-":
            data = sys.stdin.buffer.read(65537)
        else:
            # Share the bounded regular-file checks used for packs.
            data = packs.read_bytes(Path(args.input), 65536)
        if len(data) > 65536:
            raise MindPortError("Structured input exceeds 65536 bytes.")
        try:
            fields = packs.mapping(json.loads(data.decode("utf-8"), object_pairs_hook=packs.unique_keys),
                                   "Structured input")
        except (ValueError, RecursionError):
            raise MindPortError("Expected bounded UTF-8 JSON structured input.") from None
        if fields.keys() - set(names):
            raise MindPortError("Structured input contains unsupported fields.")
    for key in names:
        value = getattr(args, "verification_command" if key == "command" else key, None)
        if value is not None:
            fields[key] = value
    return fields


def run(db: sqlite3.Connection, root: Path, args: argparse.Namespace) -> tuple[object, bytes | None]:
    command = args.command
    key = getattr(args, "task_id", None)
    if command == "task":
        action = args.task_action
        if action == "list":
            return tasks.tasks(db), None
        if action == "show":
            data, baseline, origin = tasks.task(db, key)
            return {**data, "selected": data["id"] == tasks.selected(db),
                    "provenance": "imported" if origin else "user-provided",
                    "baseline": baseline["state"] if baseline else None,
                    "history": [{item_key: item[item_key] for item_key in ("id", "kind", "created_at")}
                                for item in tasks.records(db, data["id"])]}, None
        if action == "decision":
            content = tasks.text(args.content, 4096, "Decision")
            paths = tasks.references(args.paths)
            data, _, _ = tasks.task(db, key)
            return tasks.record(db, data["id"], "decision",
                                {"content": content, "paths": paths, "provenance": "user-provided"}), None
        fields = {name: getattr(args, name) for name in (*tasks.TEXT_FIELDS, "criteria", "paths")
                  if getattr(args, name, None) is not None}
        if action == "start":
            return tasks.create_task(db, root, {"description": "", "criteria": [], "paths": [], **fields},
                                     planned=args.planned), None
        if getattr(args, "clear_files", False):
            fields["paths"] = []
        if getattr(args, "clear_criteria", False):
            fields["criteria"] = []
        target = {"activate": "active", "pause": "paused", "complete": "completed",
                  "abandon": "abandoned"}.get(action, action)
        return tasks.mutate_task(db, key, target, fields), None
    if command == "checkpoint":
        fields = input_fields(args, tuple(tasks.CHECKPOINT_FIELDS))
        return tasks.checkpoint(db, root, key, fields), None
    if command == "evidence":
        fields = tasks.evidence_fields(input_fields(
            args, ("command", "outcome", "exit_code", "excerpt", "checkpoint_id", "provenance"),
        ))
        data, _, _ = tasks.task(db, key)
        if fields["checkpoint_id"]:
            row = db.execute(
                "SELECT data,origin FROM continuity WHERE id=? AND task_id=? AND kind='checkpoint'",
                (fields["checkpoint_id"], data["id"]),
            ).fetchone()
            if row is None:
                raise MindPortError("Checkpoint does not belong to this task.")
            observation = json.loads(row[0])["observation"]
            fields.update(source_revision=observation["revision"],
                          snapshot_signature=observation.get("snapshot_signature") if row[1] is None else None)
        else:
            observed = tasks.observation(root)
            fields.update(source_revision=observed[0]["revision"], snapshot_signature=store.signature(*observed))
        return tasks.record(db, data["id"], "evidence", fields), None
    if command == "history":
        data, _, _ = tasks.task(db, key)
        return {"task_id": data["id"], "records": tasks.records(db, data["id"])}, None
    if command == "show":
        row = db.execute("SELECT data,origin FROM continuity WHERE id=?",
                         (tasks.identifier(args.record_id),)).fetchone()
        if row is None:
            raise MindPortError("Continuity record was not found in this project.")
        return tasks.public_record(json.loads(row[0]), row[1]), None
    if command == "import-pack":
        return packs.import_pack(db, root, packs.read(args.pack), apply=args.apply,
                                 allow_other_project=args.allow_other_project,
                                 allow_unverified_source=args.allow_unverified_source), None
    return None, render(db, root, args)


def render(db: sqlite3.Connection, root: Path, args: argparse.Namespace) -> bytes:
    if not 1 <= args.budget <= packs.MAX_BYTES:
        raise MindPortError("Use a byte budget between 1 and 1048576.")
    return packs.build(db, root, args.task_id, args.budget,
                       markdown=not args.json and args.format == "markdown",
                       handoff=args.command == "handoff")
