"""Project-scoped task state, append-only progress, and observed endpoint comparisons."""

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from . import store
from .repository import MARKER, MindPortError, excluded, git, read_file, safe_parts, snapshot

STATES = ("planned", "active", "paused", "completed", "abandoned")
TRANSITIONS = {
    "planned": {"active", "abandoned"},
    "active": {"paused", "completed", "abandoned"},
    "paused": {"active", "completed", "abandoned"},
    "completed": set(),
    "abandoned": set(),
}
TEXT_FIELDS = {"title": 200, "description": 4096, "goal": 1024}
CHECKPOINT_FIELDS = {
    "summary": 4096, "decisions": 4096, "completed": 4096,
    "unfinished": 4096, "blockers": 4096, "next_action": 2048,
}
IDENTIFIER = re.compile(r"[a-f0-9]{32}")
REVISION = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")


MACHINE_PATH = re.compile(r"(?i)(?:[a-z]:[\\/]|\\\\[^\s]+\\|"
                          r"(?<![\w/])/(?:home|users|private|tmp|var|mnt|root|opt)/)[^\s\"'<>]*")

def text(value: object, limit: int, label: str, *, optional: bool = False) -> str:
    if not isinstance(value, str):
        raise MindPortError(f"{label} must be text.")
    try:
        data = value.encode("utf-8")
    except UnicodeError:
        raise MindPortError(f"{label} must be valid UTF-8.") from None
    if (not optional and not value.strip()) or len(data) > limit or "\0" in value:
        raise MindPortError(f"{label} must fit within {limit} UTF-8 bytes and contain no NUL.")
    if MACHINE_PATH.search(value):
        raise MindPortError(f"{label} contains a machine-specific path. Use a relative reference.")
    if MARKER.search(data):
        raise MindPortError(f"{label} contains a sensitive marker. Remove it first.")
    return value


def identifier(value: object) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise MindPortError("Expected a full 32-character MindPort identifier.")
    return value


def revision(value: object) -> str | None:
    if value is not None and (not isinstance(value, str) or not REVISION.fullmatch(value)):
        raise MindPortError("Invalid Git revision in continuity data.")
    return value


def timestamp(value: object) -> str:
    value = text(value, 40, "Timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise MindPortError("Invalid continuity timestamp.") from None
    if parsed.tzinfo is None:
        raise MindPortError("Continuity timestamps require a timezone.")
    return value


def references(value: object) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise MindPortError("Use at most 20 relative file references.")
    paths = [text(path, 512, "File reference") for path in value]
    if any(excluded(safe_parts(path)) for path in paths):
        raise MindPortError("File reference is excluded by the privacy rules.")
    return sorted(set(paths))


def criteria(value: object) -> list[str]:
    if not isinstance(value, list) or len(value) > 12:
        raise MindPortError("Use at most 12 acceptance criteria.")
    return [text(item, 512, "Acceptance criterion") for item in value]


def selected(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT task_id FROM selection WHERE slot=1").fetchone()
    return row[0] if row else None


def task(db: sqlite3.Connection, key: str | None = None) -> tuple[dict, dict | None, str | None]:
    key = identifier(key) if key is not None else selected(db)
    if key is None:
        raise MindPortError("No task selected. Start a task or use mindport task select TASK_ID.")
    row = db.execute("SELECT data,baseline,origin FROM tasks WHERE id=?", (key,)).fetchone()
    if row is None:
        raise MindPortError("Task ID was not found in this project.")
    data, baseline, origin = row
    return json.loads(data), json.loads(baseline) if baseline else None, origin


def tasks(db: sqlite3.Connection) -> dict:
    return {"selected_task": selected(db), "tasks": [
        {**json.loads(data), "provenance": "imported" if origin else "user-provided"}
        for data, origin in db.execute("SELECT data,origin FROM tasks ORDER BY id")
    ]}


def select(db: sqlite3.Connection, key: str) -> None:
    db.execute("INSERT OR REPLACE INTO selection VALUES (1,?)", (key,))


def observation(root: Path) -> tuple[dict, list[dict]]:
    return snapshot(root)


def baseline_from(observed: tuple[dict, list[dict]]) -> dict:
    state, files = observed
    manifest = {}
    used = 0
    for item in files:
        path = item["path"]
        cost = len(store.encode(path)) + 68
        if used + cost > 256 * 1024:
            break
        manifest[path] = item["sha256"]
        used += cost
    return {"state": state, "files": manifest, "manifest_omitted": len(files) - len(manifest)}


def create_task(db: sqlite3.Connection, root: Path, fields: dict, *, planned: bool) -> dict:
    details = task_fields(fields)
    check_capacity(db, "tasks", 500)
    baseline = baseline_from(observation(root))
    now = store.timestamp()
    data = {"id": uuid4().hex, **details, "state": "planned" if planned else "active",
            "created_at": now, "updated_at": now}
    db.execute("INSERT INTO tasks VALUES (?,?,?,NULL)",
               (data["id"], store.encode(data), store.encode(baseline)))
    select(db, data["id"])
    return data


def check_capacity(db: sqlite3.Connection, table: str, limit: int, incoming: int = 1) -> None:
    counts = {"tasks": "SELECT count(*) FROM tasks", "continuity": "SELECT count(*) FROM continuity"}
    if db.execute(counts[table]).fetchone()[0] + incoming > limit:
        raise MindPortError(f"Project {table} storage limit reached.")


def task_fields(fields: dict) -> dict:
    result = {name: text(fields[name], limit, name, optional=name == "description")
              for name, limit in TEXT_FIELDS.items() if name in fields}
    if "criteria" in fields:
        result["criteria"] = criteria(fields["criteria"])
    if "paths" in fields:
        result["paths"] = references(fields["paths"])
    return result


def mutate_task(db: sqlite3.Connection, key: str | None, action: str, fields: dict) -> dict:
    data, _, _ = task(db, key)
    if action == "select":
        select(db, data["id"])
        return data
    if action == "update":
        if not fields:
            raise MindPortError("Provide at least one field to update.")
        data.update(task_fields(fields))
    else:
        if action not in TRANSITIONS[data["state"]]:
            raise MindPortError(f"Cannot transition a {data['state']} task to {action}.")
        data["state"] = action
        if action == "active":
            select(db, data["id"])
    data["updated_at"] = store.timestamp()
    db.execute("UPDATE tasks SET data=? WHERE id=?", (store.encode(data), data["id"]))
    return data


def observed_absent(root: Path, path: str) -> bool:
    try:
        read_file(root, safe_parts(path), limit=0)
    except FileNotFoundError:
        return True
    except (OSError, ValueError, MindPortError):
        pass
    return False


def changes(root: Path, baseline: dict | None, observed: tuple[dict, list[dict]]) -> dict:
    current = baseline_from(observed)
    head = current["state"]["revision"]
    result: dict = {"baseline_revision": None, "current_revision": head, "revision_relation": "unavailable",
                    "comparison": "unavailable", "changes": [], "omitted": 0}
    if baseline is None:
        return result
    old_head = baseline["state"]["revision"]
    result["baseline_revision"] = old_head
    if old_head == head:
        result["revision_relation"] = "same" if head else "both-unborn"
    elif old_head and head:
        code = git(root, "merge-base", "--is-ancestor", old_head, head,
                   allowed=(0, 1, 128), return_status=True)
        result["revision_relation"] = {0: "baseline-ancestor", 1: "ancestry-not-established",
                                       128: "unavailable"}[code]
    before, after = baseline["files"], current["files"]
    removed = set(before) - set(after)
    added = set(after) - set(before)
    # A disappearance from bounded coverage can also mean newly excluded/unreadable.
    coverage_gap = (set(baseline["state"]["coverage_skipped"]) |
                    set(current["state"]["coverage_skipped"])) - {"missing"}
    if coverage_gap or baseline.get("manifest_omitted") or current["manifest_omitted"]:
        result["comparison"] = "partial eligible snapshots"
    else:
        result["comparison"] = "eligible snapshots"
    before_counts, after_counts = Counter(before.values()), Counter(after.values())
    added_by_hash = {after[path]: path for path in sorted(added)}
    entries = [{"path": path, "kind": "modified"} for path in before.keys() & after.keys()
               if before[path] != after[path]]
    for path in sorted(removed):
        digest = before[path]
        target = added_by_hash.get(digest)
        if target and before_counts[digest] == after_counts[digest] == 1:
            added.remove(target)
            entries.append({"path": target, "from": path, "kind": "possible-rename"})
        else:
            entries.append({"path": path, "kind": "deleted" if observed_absent(root, path) else "left-coverage"})
    entries.extend({"path": path, "kind": "entered-coverage"} for path in added)
    safe = [entry for entry in entries if all(
        len(path.encode("utf-8")) <= 512 and not MARKER.search(path.encode("utf-8"))
        for path in (entry["path"], entry.get("from", "")))]
    result["changes"] = sorted(safe, key=lambda item: (item["path"], item["kind"]))[:80]
    result["omitted"] = len(entries) - len(result["changes"])
    return result


def public_record(data: dict, origin: str | None) -> dict:
    if origin is None:
        return data
    result = {**data, "imported_from": origin, "original_provenance": data["provenance"],
              "provenance": "imported"}
    if "observation" in result:
        result["observation"] = {**result["observation"], "provenance": "imported"}
    return result


def records(db: sqlite3.Connection, key: str, kind: str | None = None) -> list[dict]:
    rows = db.execute(
        "SELECT data,origin FROM continuity WHERE task_id=? AND (? IS NULL OR kind=?) ORDER BY rowid",
        (key, kind, kind),
    )
    items = [public_record(json.loads(data), origin) for data, origin in rows]
    return order_records(items)


def order_records(items):
    imported = sorted((item for item in items if "imported_from" in item),
                      key=lambda item: (datetime.fromisoformat(item["created_at"]), item["sequence"], item["id"]))
    return imported + [item for item in items if "imported_from" not in item]


def project_records(db: sqlite3.Connection) -> dict[str, list[dict]]:
    by_task: dict[str, list[dict]] = {}
    for key, data, origin in db.execute("SELECT task_id,data,origin FROM continuity ORDER BY rowid"):
        by_task.setdefault(key, []).append(public_record(json.loads(data), origin))
    return {key: order_records(items) for key, items in by_task.items()}


def record(db: sqlite3.Connection, key: str, kind: str, fields: dict) -> dict:
    check_capacity(db, "continuity", 2000)
    # The writer transaction serializes the task-local append order.
    sequence = db.execute("SELECT count(*) FROM continuity WHERE task_id=?", (key,)).fetchone()[0] + 1
    item = {"id": uuid4().hex, "task_id": key, "kind": kind, "created_at": store.timestamp(),
            "sequence": sequence, **fields}
    db.execute("INSERT INTO continuity VALUES (?,?,?,?,NULL)",
               (item["id"], key, kind, store.encode(item)))
    return item


def checkpoint(db: sqlite3.Connection, root: Path, key: str | None, fields: dict) -> dict:
    details = checkpoint_fields(fields)
    data, baseline, _ = task(db, key)
    observed = observation(root)
    status, _ = store.inspect(db, root, observed)
    return record(db, data["id"], "checkpoint", {
        **details, "provenance": "user-provided",
        "observation": {"provenance": "observed", "freshness": status["freshness"],
                        **observed[0], **changes(root, baseline, observed),
                        "snapshot_signature": store.signature(*observed)},
    })


def checkpoint_fields(fields: dict) -> dict:
    return {key: text(fields.get(key, ""), limit, key, optional=key != "summary")
            for key, limit in CHECKPOINT_FIELDS.items()}


def evidence_fields(fields: dict) -> dict:
    provenance = fields.get("provenance", "user-reported")
    if provenance not in ("user-reported", "imported", "static-analysis", "unverified-assumption"):
        raise MindPortError("Use a supported claim provenance. MindPort does not execute verification commands.")
    code = fields.get("exit_code")
    if code is not None and (type(code) is not int or not -2147483648 <= code <= 2147483647):
        raise MindPortError("Exit code must be a 32-bit integer.")
    checkpoint_id = fields.get("checkpoint_id")
    if checkpoint_id is not None:
        identifier(checkpoint_id)
    return {"command": text(fields.get("command"), 512, "Command description"),
            "outcome": text(fields.get("outcome"), 1024, "Reported outcome"),
            "excerpt": text(fields.get("excerpt", ""), 2048, "Evidence excerpt", optional=True),
            "exit_code": code, "checkpoint_id": checkpoint_id, "provenance": provenance}


def evidence_alignment(item: dict, current_signature: str) -> str:
    if item.get("imported_from") or item["provenance"] == "imported":
        return "imported-historical"
    signature = item.get("snapshot_signature")
    if not signature:
        return "unavailable"
    if signature == current_signature:
        return "same-eligible-snapshot"
    return "different-eligible-snapshot"


def evidence_status(item: dict) -> str:
    code = item.get("exit_code")
    return "unreported" if code is None else ("reported-zero" if code == 0 else "reported-nonzero")
