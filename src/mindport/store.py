"""Versioned local storage with one transaction per scan or note."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterator
from uuid import uuid4

from .repository import MindPortError, snapshot

SCHEMA = 1
KINDS = ("decision", "task", "problem", "constraint", "observation")


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def store_path(root: Path) -> Path:
    base = Path(os.environ.get("MINDPORT_HOME") or
                (Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "mindport"))
    base = base.expanduser().resolve()
    if base.is_relative_to(root):
        raise MindPortError("Set MINDPORT_HOME to a private directory outside the repository.")
    identity = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()
    return base / identity / "project.sqlite3"


@contextmanager
def connect(root: Path, *, initialize: bool = False) -> Iterator[sqlite3.Connection]:
    path = store_path(root)
    if initialize:
        path.parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.parent.mkdir(mode=0o700, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise MindPortError("Refusing symlinked project storage.")
    if not initialize and not path.is_file():
        raise MindPortError("Run mindport init in this repository first.")
    if os.name == "posix":
        if any(item.stat().st_mode & 0o077 for item in (path.parent, path.parent.parent)):
            raise MindPortError("MindPort storage requires private directories (chmod 700).")
        if path.exists() and path.stat().st_mode & 0o077:
            raise MindPortError("MindPort database requires private permissions (chmod 600).")
    if initialize:
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        os.close(fd)
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE" if initialize else "BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0 and initialize:
            db.execute("CREATE TABLE project (id TEXT NOT NULL, name TEXT NOT NULL)")
            db.execute("CREATE TABLE scans (slot INTEGER PRIMARY KEY CHECK(slot=1), data TEXT NOT NULL)")
            db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("INSERT INTO project VALUES (?,?)", (uuid4().hex, root.name))
            db.execute("PRAGMA user_version=1")
        elif version != SCHEMA:
            raise MindPortError(f"Unsupported storage schema {version}. Preserve the database and use a compatible MindPort version.")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def project(db: sqlite3.Connection) -> dict:
    row = db.execute("SELECT id,name FROM project").fetchone()
    if row is None:
        raise MindPortError("Project metadata is missing. Preserve the database for recovery.")
    return {"id": row[0], "name": row[1]}


def signature(state: dict, files: list[dict]) -> str:
    manifest = [(item["path"], item["sha256"]) for item in files]
    return hashlib.sha256(encode([state, manifest]).encode("ascii")).hexdigest()


def scan(db: sqlite3.Connection, root: Path) -> dict:
    # Serialize scan writers before observing the working tree.
    db.execute("UPDATE scans SET slot=slot WHERE slot=1")
    state, files = snapshot(root, semantic=True)
    fingerprint = signature(state, files)
    checked_state, checked_files = snapshot(root)
    if signature(checked_state, checked_files) != fingerprint:
        raise MindPortError("Repository changed during scan. Retry when edits have settled.")
    data = {"state": state, "files": files, "signature": fingerprint, "scanned_at": timestamp()}
    db.execute("INSERT OR REPLACE INTO scans VALUES (1,?)", (encode(data),))
    return {"scanned_at": data["scanned_at"], **state}


def inspect(db: sqlite3.Connection, root: Path) -> tuple[dict, list[dict]]:
    row = db.execute("SELECT data FROM scans WHERE slot=1").fetchone()
    record = json.loads(row[0]) if row else None
    state, files = snapshot(root)
    freshness = "unscanned"
    if record:
        freshness = "fresh" if signature(state, files) == record["signature"] else "stale"
    return {
        "project": project(db), "observed": state, "freshness": freshness,
        "scanned_at": record["scanned_at"] if record else None,
        "indexed_revision": record["state"]["revision"] if record else None,
    }, record["files"] if record else []


def notes(db: sqlite3.Connection) -> list[dict]:
    records = [json.loads(row[0]) for row in db.execute("SELECT data FROM notes")]
    return sorted(records, key=lambda item: (item["created_at"], item["id"]))


def add_note(db: sqlite3.Connection, kind: str, content: str, paths: list[str]) -> dict:
    db.execute("UPDATE notes SET id=id WHERE 0")
    if db.execute("SELECT count(*) FROM notes").fetchone()[0] >= 2000:
        raise MindPortError("Note storage limit reached. Preserve this database before starting a new store.")
    record = {"id": uuid4().hex, "kind": kind, "created_at": timestamp(),
              "content": content, "paths": paths, "provenance": "user-provided"}
    db.execute("INSERT INTO notes VALUES (?,?)", (record["id"], encode(record)))
    return record
