"""Terminal-safe projection and exclusive, atomic export."""

from contextlib import contextmanager
import os
from pathlib import Path
import sys
import tempfile
import unicodedata
from uuid import uuid4

from .repository import MindPortError
from .store import is_redirected


def safe_text(value):
    return "".join(character if character.isprintable() and unicodedata.category(character) != "Cf"
                   else ascii(character)[1:-1] for character in str(value))


def print_text(value):
    encoding = sys.stdout.encoding or "utf-8"
    text = safe_text(value).encode(encoding, errors="backslashreplace").decode(encoding)
    print(text)


@contextmanager
def open_directory(path):
    """Walk an absolute directory path without following redirected components."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for name in path.parts[1:]:
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def write_payload(fd, payload):
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def publish_at(path, payload):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with open_directory(path.parent) as parent:
        stage = f".mindport-export-{uuid4().hex}"
        os.mkdir(stage, 0o700, dir_fd=parent)
        try:
            fd = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            try:
                identity = os.fstat(fd)
                if identity.st_uid != os.geteuid() or identity.st_mode & 0o077:
                    raise MindPortError("The export staging directory cannot be trusted.")
                write_payload(os.open("payload", flags, 0o600, dir_fd=fd), payload)
                with open_directory(path.parent) as current:
                    if not os.path.samestat(os.fstat(parent), os.fstat(current)):
                        raise MindPortError("The export directory changed. Retry with a stable destination.")
                os.link("payload", path.name, src_dir_fd=fd, dst_dir_fd=parent, follow_symlinks=False)
            finally:
                try:
                    os.unlink("payload", dir_fd=fd)
                except FileNotFoundError:
                    pass
                os.close(fd)
        finally:
            os.rmdir(stage, dir_fd=parent)


def publish_windows(path, payload):
    parent = path.parent
    if any(is_redirected(directory) for directory in (parent, *parent.parents)):
        raise MindPortError("Choose an export directory without links or reparse points.")
    identity = parent.stat()
    with tempfile.TemporaryDirectory(prefix=".mindport-export-", dir=parent) as temporary:
        stage = Path(temporary) / "payload"
        fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_BINARY, 0o600)
        write_payload(fd, payload)
        if (not os.path.samestat(identity, parent.stat()) or
                any(is_redirected(directory) for directory in (parent, *parent.parents))):
            raise MindPortError("The export directory changed. Retry with a stable destination.")
        os.link(stage, path)


def write_export(path, payload):
    path = path.absolute()
    if not path.name or path.name in (".", ".."):
        raise MindPortError("Choose a new export filename.")
    if os.name == "posix":
        publish_at(path, payload)
    else:
        publish_windows(path, payload)
    return len(payload)
