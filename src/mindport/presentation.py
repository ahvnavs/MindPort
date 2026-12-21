"""Terminal-safe projection and exclusive export shared by CLI and explorer."""

import os
import sys
import unicodedata


def safe_text(value):
    return "".join(character if character.isprintable() and unicodedata.category(character) != "Cf"
                   else ascii(character)[1:-1] for character in str(value))


def print_text(value):
    encoding = sys.stdout.encoding or "utf-8"
    text = safe_text(value).encode(encoding, errors="backslashreplace").decode(encoding)
    print(text)


def write_export(path, payload):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return len(payload)
