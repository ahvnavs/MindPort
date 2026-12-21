"""Bounded Git discovery and static analysis of working-tree files."""

import ast
from collections import Counter
import hashlib
import importlib.util
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tomllib
from threading import Timer

FILE_LIMIT = 256 * 1024
CORPUS_LIMIT = 16 * 1024 * 1024
PATH_LIMIT = 4000
GIT_LIMIT = 4 * 1024 * 1024
BLOCKED = {
    ".git", ".aws", ".ssh", ".gnupg", ".azure", ".kube", ".codex", ".claude",
    ".cursor", ".agents", ".venv", "venv", "node_modules", "vendor", "dist",
    "build", "target", "__pycache__", ".cache", ".pytest_cache", "coverage",
    ".terraform", ".mypy_cache", ".next", ".idea",
}
SECRET = re.compile(
    r"(^|[._-])(?:env|secret[s]?|credential[s]?|password[s]?|private)($|[._-])"
    r"|^(?:id_rsa|id_ed25519|\.npmrc|\.netrc|\.pypirc|\.git-credentials|"
    r"\.dockercfg|\.gitconfig|\.gitmodules|kubeconfig|config\.json)$"
    r"|^tokens?(?:\.(?:txt|json|ya?ml|toml|ini))?$"
    r"|\.(?:pem|key|pfx|p12|jks|tfstate|sqlite3?|db)$", re.I,
)
MARKER = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}"
    rb"|(?i:(?<![\w-])(?:password|passwd|client[_-]secret|api[_-]key|access[_-]token)"
    rb"['\"]?[ \t]*[:=][ \t]*['\`\"]?[A-Za-z0-9_./+=!@#$%^-]{8,})"
    rb"|(?i:https?://[^/@\s:]+:[^/@\s]+@)"
)
LANGUAGES = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java",
    ".rb": "Ruby", ".c": "C", ".h": "C", ".cpp": "C++", ".sh": "Shell",
    ".md": "Markdown", ".rst": "reStructuredText", ".toml": "TOML",
    ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".html": "HTML",
    ".css": "CSS", ".sql": "SQL", ".cs": "C#", ".php": "PHP",
}


class MindPortError(Exception):
    """An actionable command error."""


def git_executable() -> Path:
    name = "git.exe" if os.name == "nt" else "git"
    for directory in os.get_exec_path():
        location = Path(directory)
        if not location.is_absolute():
            continue
        candidate = location / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise MindPortError("Git is required. Add its installation directory to PATH.")


def git(cwd: Path, *args: str, allowed: tuple[int, ...] = (0,), return_status: bool = False) -> bytes | int:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    command = [str(git_executable()), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
               "-c", "core.untrackedCache=false", "-c", "core.excludesFile=" + os.devnull,
               "-c", "protocol.allow=never", *args]
    with subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        assert process.stdout is not None
        watchdog = Timer(20, process.kill)
        watchdog.daemon = True
        watchdog.start()
        try:
            data = process.stdout.read(GIT_LIMIT + 1)
            if len(data) > GIT_LIMIT:
                raise MindPortError("Git metadata exceeds the discovery limit.")
            status = process.wait()
            if status not in allowed:
                raise MindPortError(f"Git {args[0]} failed. Check repository access and Git configuration.")
        finally:
            watchdog.cancel()
            if process.poll() is None:
                process.kill()
    return status if return_status else data


def root_at(cwd: Path) -> Path:
    root = Path(os.fsdecode(git(cwd, "rev-parse", "--show-toplevel").removesuffix(b"\n"))).resolve()
    if not cwd.resolve().is_relative_to(root) or not (root / ".git").exists():
        raise MindPortError("Git reported a working tree outside the selected project.")
    return root


def safe_parts(name: str) -> tuple[str, ...]:
    parts = tuple(name.split("/"))
    if any(part in ("", ".", "..") or "\\" in part or ":" in part or "\0" in part
           for part in parts):
        raise MindPortError("Use a repository-relative path without traversal or drive prefixes.")
    return parts


def excluded(parts: tuple[str, ...]) -> bool:
    return any(part.casefold() in BLOCKED or SECRET.search(part) for part in parts)


def read_file(root: Path, parts: tuple[str, ...], *, limit: int = FILE_LIMIT) -> bytes:
    """Refuse symlinks, reparse points, special files and multiply linked files."""
    path = root.joinpath(*parts)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = None
    directories: list[int] = []
    try:
        if os.open in os.supports_dir_fd and nofollow:
            parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | nofollow)
            directories.append(parent)
            for part in parts[:-1]:
                parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=parent)
                directories.append(parent)
                try:
                    os.stat(".git", dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ValueError("nested repository")
            before = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            location, options = parts[-1], {"dir_fd": parent}
        else:
            for parent in (root, *reversed(path.parents[:len(parts) - 1])):
                info = parent.lstat()
                if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
                    raise ValueError("unsafe path")
                if parent != root and os.path.lexists(parent / ".git"):
                    raise ValueError("nested repository")
            before = path.lstat()
            location, options = path, {}
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or getattr(before, "st_file_attributes", 0) & 1024):
            raise ValueError("unsafe path")
        if before.st_size > FILE_LIMIT:
            raise ValueError("oversized")
        if before.st_size > limit:
            raise ValueError("corpus limit")
        fd = os.open(location, os.O_RDONLY | nofollow | getattr(os, "O_BINARY", 0)
                     | getattr(os, "O_NONBLOCK", 0), **options)
        opened = os.fstat(fd)
        if not os.path.samestat(before, opened) or opened.st_nlink != 1:
            raise MindPortError("A file changed during inspection. Retry when edits have settled.")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after = os.fstat(fd)
        if (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise MindPortError("A file changed during inspection. Retry when edits have settled.")
        if len(data) > limit:
            raise MindPortError("A file grew during inspection. Retry when edits have settled.")
        return data
    finally:
        if fd is not None:
            os.close(fd)
        for directory in reversed(directories):
            os.close(directory)


def module_name(path: str) -> str | None:
    parts = path.rsplit(".", 1)[0].split("/")
    if len(parts) > 1 and parts[0] == "src":
        parts.pop(0)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) if parts and all(part.isidentifier() for part in parts) else None


def analyze(path: str, content: str, language: str | None) -> dict:
    result: dict = {}
    if language == "Python":
        try:
            tree = ast.parse(content, filename=path)
        except (SyntaxError, ValueError, RecursionError):
            return {"semantic_status": "Python parse failed"}
        symbols = []
        imports = []
        bindings: set[str] = set()
        pending: list[tuple[ast.AST, str]] = [(tree, "")]
        while pending:
            node, scope = pending.pop()
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if not scope:
                    bindings.add(node.name)
                qualifier = f"{scope}.{node.name}" if scope else node.name
                kind = {ast.ClassDef: "class", ast.FunctionDef: "function",
                        ast.AsyncFunctionDef: "async function"}[type(node)]
                symbols.append({"name": node.name, "qualified_name": qualifier,
                                "line": node.lineno, "kind": kind})
                scope = qualifier
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    module = alias.name if isinstance(node, ast.Import) else "." * node.level + (node.module or "")
                    item = {"module": module, "line": node.lineno, "column": alias.col_offset}
                    if isinstance(node, ast.ImportFrom):
                        item["name"] = alias.name
                    if not scope:
                        bindings.add(alias.asname or alias.name.split(".")[0])
                    if alias.asname:
                        item["alias"] = alias.asname
                    if scope:
                        item["scope"] = scope
                    imports.append(item)
            elif not scope and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bindings.add(node.id)
            pending.extend((child, scope) for child in reversed(list(ast.iter_child_nodes(node))))
        result.update(symbols=sorted(symbols, key=lambda item: item["line"])[:128],
                      imports=sorted(imports, key=lambda item: item["line"])[:128],
                      semantic_status="Python AST", bindings=sorted(bindings),
                      semantic_omitted=max(0, len(symbols)-128) + max(0, len(imports)-128))
    else:
        result["semantic_status"] = "file-level only"
    if language == "Markdown":
        result["metadata"] = {"headings": [
            line.strip()[:160] for line in content.splitlines() if re.match(r"^#{1,6}\s", line)
        ][:12]}
    if PurePosixPath(path).name == "pyproject.toml":
        try:
            config = tomllib.loads(content)
            project = config.get("project", {})
            if isinstance(project, dict):
                result["metadata"] = {key: project[key][:160] for key in ("name", "requires-python")
                                      if isinstance(project.get(key), str)}
        except (ValueError, RecursionError):
            result["semantic_status"] = "TOML parse failed"
    return result


def resolve_imports(files: list[dict]) -> None:
    modules: dict[str, list[dict]] = {}
    for file in files:
        if file["language"] == "Python" and (name := module_name(file["path"])):
            modules.setdefault(name, []).append(file)
    def is_package(entry):
        return PurePosixPath(entry["path"]).stem == "__init__"

    def bad_ancestor(name):
        parent = name.rpartition(".")[0]
        while parent:
            matches = modules.get(parent, ())
            if len(matches) > 1:
                return "ambiguous local package ancestor"
            if matches and not is_package(matches[0]):
                return "local module ancestor is not a package"
            parent = parent.rpartition(".")[0]
        return None

    for file in files:
        name = module_name(file["path"])
        package = name if is_package(file) else (name or "").rpartition(".")[0]
        for item in file.get("imports", []):
            module = item["module"]
            if module.startswith("."):
                try:
                    module = importlib.util.resolve_name(module, package)
                except ImportError:
                    item["resolution"] = "relative import has no indexed package context"
                    continue
            candidates = [module]
            if "name" in item:
                child = f"{module}.{item['name']}"
                parents = modules.get(module, [])
                bindings = parents[0].get("bindings") if len(parents) == 1 else None
                if child in modules and parents and (bindings is None or
                        item["name"] in bindings or {"*", "__getattr__"}.intersection(bindings)):
                    item["resolution"] = "ambiguous package member and local module"
                    continue
                if not parents or len(parents) != 1 or is_package(parents[0]):
                    candidates.insert(0, child)
            for candidate in candidates:
                matches = modules.get(candidate, [])
                if matches:
                    if reason := bad_ancestor(candidate):
                        item["resolution"] = reason
                    elif len(matches) == 1:
                        item["relationship"] = {"target": matches[0]["path"], "provenance": "derived"}
                    else:
                        item["resolution"] = "ambiguous local module"
                    break
    for file in files:
        file.pop("bindings", None)


def head_revision(root: Path) -> str | None:
    return git(root, "rev-parse", "--verify", "HEAD", allowed=(0, 128)).decode("ascii").strip() or None


def snapshot(root: Path, *, semantic: bool = False) -> tuple[dict, list[dict]]:
    revision = head_revision(root)
    object_format = git(root, "rev-parse", "--show-object-format").decode("ascii").strip()
    staged = git(root, "ls-files", "--stage", "-z")
    staged_entries = {}
    for entry in staged.split(b"\0")[:-1]:
        meta, name = entry.split(b"\t", 1)
        mode, digest, stage = meta.split()
        staged_entries[name] = (mode, digest, stage)
    staged_changes = git(root, "diff", "--cached", "--name-only", "-z",
                         "--no-ext-diff", "--no-textconv", "--ignore-submodules=all")
    paths = sorted(set(staged_entries) | set(git(
        root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")[:-1]))
    files = []
    skipped: Counter[str] = Counter()
    working: Counter[str] = Counter()
    total = 0
    for raw in paths[:PATH_LIMIT]:
        try:
            name = raw.decode("utf-8")
            parts = safe_parts(name)
        except (UnicodeError, MindPortError):
            skipped["unsupported path"] += 1
            continue
        if excluded(parts) or MARKER.search(raw):
            skipped["excluded path"] += 1
            continue
        entry = staged_entries.get(raw)
        if entry and entry[0] in (b"160000", b"120000"):
            skipped["Git link"] += 1
            continue
        if total >= CORPUS_LIMIT:
            skipped["corpus limit"] += 1
            continue
        try:
            data = read_file(root, parts, limit=min(FILE_LIMIT, CORPUS_LIMIT - total))
        except FileNotFoundError:
            skipped["missing"] += 1
            if entry:
                working["deleted"] += 1
            continue
        except OSError:
            skipped["unsafe or unreadable"] += 1
            continue
        except ValueError as error:
            skipped[str(error)] += 1
            continue
        total += len(data)
        if b"\0" in data or sum(byte < 32 and byte not in (9, 10, 12, 13) for byte in data) > len(data) // 20:
            skipped["binary"] += 1
            continue
        if MARKER.search(data):
            skipped["sensitive marker"] += 1
            continue
        try:
            content = data.decode("utf-8-sig")
        except UnicodeError:
            skipped["unsupported encoding"] += 1
            continue
        blob = hashlib.new(object_format, f"blob {len(data)}\0".encode() + data).hexdigest().encode()
        if not entry:
            working["untracked"] += 1
        elif entry[1] != blob or entry[2] != b"0":
            working["modified"] += 1
        language = LANGUAGES.get(PurePosixPath(name).suffix.lower())
        file = {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                "language": language, "provenance": "observed"}
        if semantic:
            file.update(analyze(name, content, language))
        files.append(file)
    if len(paths) > PATH_LIMIT:
        skipped["path limit"] = len(paths) - PATH_LIMIT
    if semantic:
        resolve_imports(files)
    return {
        "revision": revision, "staged_paths": staged_changes.count(b"\0"),
        "working_tree_eligible": dict(working), "coverage_skipped": dict(skipped),
        "eligible_bytes": sum(file["bytes"] for file in files), "eligible_files": len(files),
        "git_index_fingerprint": hashlib.sha256(staged).hexdigest(),
    }, files
