"""Versioned local storage with one transaction per scan or note."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from typing import Iterator
from uuid import uuid4

from .repository import MindPortError, snapshot

SCHEMA = 3
SCAN_ANALYSIS_VERSION = 2
KINDS = ("decision", "task", "problem", "constraint", "observation")


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def is_redirected(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 1024)


def validate_storage(path: Path, *, directory: bool = False) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    correct_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (not correct_type or getattr(info, "st_file_attributes", 0) & 1024
            or (not directory and info.st_nlink != 1)):
        raise MindPortError("Refusing redirected, linked, or nonregular project storage.")
    if os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise MindPortError("MindPort storage must be owned by you and private (directories 700, files 600).")


def store_path(root: Path) -> Path:
    base = Path(os.environ.get("MINDPORT_HOME") or
                (Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "mindport"))
    base = base.expanduser()
    if not base.is_absolute() or ".." in base.parts:
        raise MindPortError("Set MindPort state storage to an absolute path without traversal.")
    if any(is_redirected(part) for part in (base, *base.parents)):
        raise MindPortError("Refusing redirected state storage. Use its canonical absolute path.")
    base = base.resolve()
    if base.is_relative_to(root):
        raise MindPortError("Set MINDPORT_HOME to a private directory outside the repository.")
    identity = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()
    return base / identity / "project.sqlite3"


@contextmanager
def connect(root: Path, *, initialize: bool = False, write: bool = False, migrate: bool = True) -> Iterator[sqlite3.Connection]:
    path = store_path(root)
    validate_storage(path.parent.parent, directory=True)
    validate_storage(path.parent, directory=True)
    for suffix in ("", "-journal", "-wal", "-shm"):
        validate_storage(path.with_name(path.name + suffix))
    if initialize:
        path.parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        validate_storage(path.parent.parent, directory=True)
        validate_storage(path.parent, directory=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_NONBLOCK", 0), 0o600)
        os.close(fd)
    elif not path.is_file():
        raise MindPortError("Run mindport init in this repository first.")
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        old_schema = db.execute("PRAGMA user_version").fetchone()[0]
        if not migrate and old_schema in (1, 2):
            raise MindPortError("Run mindport init to upgrade storage before this read-only operation.")
        db.execute("BEGIN IMMEDIATE" if initialize or write or old_schema in (1, 2) else "BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        root_info, git_info = root.stat(), (root / ".git").stat()
        binding = encode([root_info.st_dev, root_info.st_ino, git_info.st_dev, git_info.st_ino])
        if version == 0 and initialize:
            db.execute("CREATE TABLE project (id TEXT NOT NULL, name TEXT NOT NULL)")
            db.execute("CREATE TABLE scans (slot INTEGER PRIMARY KEY CHECK(slot=1), data TEXT NOT NULL)")
            db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("INSERT INTO project VALUES (?,?)", (uuid4().hex, root.name))
        elif version not in (1, 2, SCHEMA):
            raise MindPortError(f"Unsupported storage schema {version}. Preserve the database and use a compatible MindPort version.")
        if version in (0, 1):
            db.execute("CREATE TABLE binding (identity TEXT NOT NULL)")
            db.execute("INSERT INTO binding VALUES (?)", (binding,))
        elif db.execute("SELECT identity FROM binding").fetchall() != [(binding,)]:
            raise MindPortError("Repository directory or Git metadata was replaced. Preserve the old "
                                "database and initialize with a different MINDPORT_HOME.")
        if version in (1, 2):
            project(db)
            read_scan(db)
            notes(db)
        if version < SCHEMA:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY, data TEXT NOT NULL, baseline TEXT, origin TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS continuity (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
                kind TEXT NOT NULL, data TEXT NOT NULL, origin TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS continuity_task ON continuity(task_id)")
            db.execute("CREATE TABLE IF NOT EXISTS selection (slot INTEGER PRIMARY KEY CHECK(slot=1), task_id TEXT REFERENCES tasks(id))")
            db.execute(f"PRAGMA user_version={SCHEMA}")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def project(db: sqlite3.Connection) -> dict:
    rows = db.execute("SELECT id,name FROM project LIMIT 2").fetchall()
    if len(rows) != 1 or any(not isinstance(value, str) for value in rows[0]):
        raise MindPortError("Project metadata is invalid. Preserve the database for recovery.")
    return {"id": rows[0][0], "name": rows[0][1]}


def signature(state: dict, files: list[dict]) -> str:
    manifest = [(item["path"], item["sha256"]) for item in files]
    return hashlib.sha256(encode([2, state, manifest]).encode("ascii")).hexdigest()


def scan(db: sqlite3.Connection, root: Path) -> dict:
    # Serialize scan writers before observing the working tree.
    db.execute("UPDATE scans SET slot=slot WHERE slot=1")
    state, files = snapshot(root, semantic=True)
    fingerprint = signature(state, files)
    checked_state, checked_files = snapshot(root)
    if signature(checked_state, checked_files) != fingerprint:
        raise MindPortError("Repository changed during scan. Retry when edits have settled.")
    data = {"state": state, "files": files, "signature": fingerprint, "scanned_at": timestamp(),
            "analysis_version": SCAN_ANALYSIS_VERSION}
    db.execute("INSERT OR REPLACE INTO scans VALUES (1,?)", (encode(data),))
    return {"scanned_at": data["scanned_at"], **state}


def read_scan(db: sqlite3.Connection) -> dict | None:
    row = db.execute("SELECT data FROM scans WHERE slot=1").fetchone()
    record = json.loads(row[0]) if row else None
    if row and (not isinstance(record, dict) or
                not isinstance(record.get("state"), dict) or
                not isinstance(record.get("files"), list) or
                not isinstance(record.get("signature"), str) or
                not isinstance(record.get("scanned_at"), str) or
                "revision" not in record["state"]):
        raise MindPortError("Invalid stored scan. Preserve the database and run mindport scan to rebuild repository facts.")
    return record


def inspect(db: sqlite3.Connection, root: Path,
            observation: tuple[dict, list[dict]] | None = None) -> tuple[dict, list[dict]]:
    record = read_scan(db)
    state, files = observation if observation is not None else snapshot(root)
    freshness = "unscanned"
    if record:
        if (record.get("analysis_version") == SCAN_ANALYSIS_VERSION and
                signature(state, files) == record["signature"]):
            freshness = "fresh"
        else:
            freshness = "stale"
    return {
        "project": project(db), "observed": state, "freshness": freshness,
        "scanned_at": record["scanned_at"] if record else None,
        "repository_facts": "current within coverage" if freshness == "fresh" else "withheld",
        "indexed_revision": record["state"]["revision"] if record else None,
    }, record["files"] if record and freshness == "fresh" else []


def notes(db: sqlite3.Connection) -> list[dict]:
    records = [json.loads(row[0]) for row in db.execute("SELECT data FROM notes")]
    if any(not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) for key in ("id", "kind", "created_at", "content")
            ) or item.get("provenance") != "user-provided" or not isinstance(item.get("paths"), list)
           or not all(isinstance(path, str) for path in item["paths"]) for item in records):
        raise MindPortError("Invalid stored note. Preserve the database and restore a known-good backup.")
    return sorted(records, key=lambda item: (item["created_at"], item["id"]))


def add_note(db: sqlite3.Connection, kind: str, content: str, paths: list[str]) -> dict:
    db.execute("UPDATE notes SET id=id WHERE 0")
    if db.execute("SELECT count(*) FROM notes").fetchone()[0] >= 2000:
        raise MindPortError("Note storage limit reached. Preserve this database before starting a new store.")
    record = {"id": uuid4().hex, "kind": kind, "created_at": timestamp(),
              "content": content, "paths": paths, "provenance": "user-provided"}
    db.execute("INSERT INTO notes VALUES (?,?)", (record["id"], encode(record)))
    return record
