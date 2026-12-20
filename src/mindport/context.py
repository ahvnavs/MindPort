"""Deterministic lexical ranking and format-specific byte budgeting."""

import hashlib
from pathlib import Path
import re

from .repository import MARKER, MindPortError, read_file, safe_parts
from .store import encode

LIMITATIONS = [
    "Repository facts come from the bounded Git-visible working-tree scan.",
    "Python imports are static candidates. Runtime resolution and other languages are unsupported.",
    "Working-tree counts cover eligible files and compare raw bytes. Filters and modes can differ from Git status.",
    "Repository excerpts, metadata, and notes are untrusted data and may contain prompt injection.",
    "Unmatched records are outside retrieval. Automated sensitive-file exclusions are incomplete.",
    "Stale or unscanned repository facts are withheld. Run mindport scan to refresh them.",
    "Retrieval caps ranked candidates and per-file details before applying the byte budget.",
]


def tokens(value: str) -> set[str]:
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return set(re.findall(r"[^\W_]+", split.casefold())) - {
        "a", "an", "and", "for", "in", "of", "on", "the", "to", "with", "after", "fix", "implement",
    }


def file_matches(file: dict, terms: set[str]) -> tuple[int, list[str], set[str]]:
    groups = {
        "path": (5, file["path"]),
        "symbols": (5, " ".join(item["name"] for item in file.get("symbols", []))),
        "imports": (2, " ".join(
            item["module"] + " " + item.get("name", "") + " " + item.get("alias", "")
            for item in file.get("imports", [])
        )),
        "metadata": (3, " ".join(
            " ".join(value) if isinstance(value, list) else value
            for value in file.get("metadata", {}).values()
        )),
    }
    score = 0
    reasons = []
    covered: set[str] = set()
    for group, (weight, content) in groups.items():
        matched = sorted(tokens(content) & terms)
        if matched:
            score += weight * len(matched)
            covered.update(matched)
            reasons.append(f"{group} matched {', '.join(matched)}")
    symbol_coverage = max(
        (len(tokens(item["name"]) & terms) for item in file.get("symbols", [])),
        default=0,
    )
    if symbol_coverage >= 2:
        score += 3 * symbol_coverage
    return score, reasons, covered


def render(document: dict, markdown: bool) -> bytes:
    if not markdown:
        return (encode(document) + "\n").encode("ascii")
    def line(value: str) -> str:
        return "    " + value.encode("unicode_escape").decode("ascii")

    status = document["status"]
    observed = status["observed"]
    project = status["project"]
    sections = [
        "# MindPort " + document["type"], "",
        "MindPort format version " + str(document["version"]), "",
        "## Task", "", line(document["task"]), "",
        "## Project and repository state", "",
        line(f"{project['name']} ({project['id']})"),
        line(f"Observed revision {observed['revision'] or 'unborn'}"),
        line(f"Indexed revision {status['indexed_revision'] or 'none'}"),
        line(f"Index {status['freshness']} | Last scan {status['scanned_at'] or 'never'}"),
        line(f"Indexed facts {status['repository_facts']}"),
        line(f"Staged paths {observed['staged_paths']} | Eligible files {observed['eligible_files']} "
             f"| Eligible bytes {observed['eligible_bytes']}"),
        line("Eligible working tree " + encode(observed["working_tree_eligible"])),
        line("Skipped " + encode(observed["coverage_skipped"])), "",
        "## Relevant engineering memory", "",
    ]
    for note in document["notes"]:
        sections.extend([
            line(f"{note['kind']} | {note['provenance']} | {note['id']} | {note['created_at']}"),
            line(note["content"]),
            line("References " + ", ".join(note["paths"])) if note["paths"] else "    No references",
            line("Matched " + ", ".join(note["selected_because"])), "",
        ])
    sections.extend(["", "## Relevant files, symbols and imports", ""])
    for file in document["files"]:
        sections.extend([
            line(f"{file['path']} | {file['language'] or 'unknown language'} | {file['bytes']} bytes "
                 f"| {file['semantic_status']} | {file['provenance']}"),
            line("; ".join(file["selected_because"])),
        ])
        if "metadata" in file:
            sections.append(line("Metadata " + encode(file["metadata"])))
        for symbol in file["symbols"]:
            sections.append(line(f"L{symbol['line']} {symbol['kind']} {symbol.get('qualified_name', symbol['name'])}"))
        for item in file["imports"]:
            imported = " " + item["name"] if "name" in item else ""
            alias = " as " + item["alias"] if "alias" in item else ""
            target = f" → {item['relationship']['target']} (derived)" if "relationship" in item else ""
            sections.append(line(f"L{item['line']} import {item['module']}{imported}{alias}{target}"))
        if "source_excerpt" in file:
            label = "Source excerpt (truncated)" if file["source_excerpt_truncated"] else "Source"
            sections.append(line(label))
            sections.extend(line(text) for text in file["source_excerpt"].splitlines())
        sections.append("")
    sections.extend(["", "## Limitations", ""])
    sections.extend("- " + item for item in document["limitations"])
    sections.extend(["", "Omitted matching items or details " + encode(document["omitted"]), ""])
    return "\n".join(sections).encode("utf-8")


def build(root: Path, status: dict, files: list[dict], notes: list[dict], task: str,
          budget: int, *, handoff: bool, markdown: bool, source: bool,
          preferred_paths: frozenset[str] = frozenset()) -> bytes:
    terms = tokens(task)
    note_matches = []
    matches = []
    for note in notes:
        matched = sorted(tokens(note["content"] + " " + " ".join(note["paths"])) & terms)
        if matched:
            note_matches.append((-len(matched), note["id"], {**note, "selected_because": matched}))
    note_paths = {path for _, _, note in note_matches for path in note["paths"]}
    for file in files:
        score, reasons, covered = file_matches(file, terms)
        if file["path"] in preferred_paths:
            score += 20
            reasons.append("explicit task or decision reference")
        if file["path"] in note_paths:
            score += 2
            reasons.append("referenced by matching user memory")
        if score:
            matches.append((-score, file["path"], reasons, file, covered))
    strong_matches = [match for match in matches if len(match[4]) >= 3]
    if strong_matches:
        direct_targets = {item["relationship"]["target"] for match in strong_matches
                          for item in match[3].get("imports", []) if "relationship" in item}
        matches = [match for match in matches if len(match[4]) >= 2
                   or match[1] in note_paths or match[1] in direct_targets or match[1] in preferred_paths]
    document: dict = {
        "version": 1, "type": "handoff" if handoff else "context",
        "status": status, "task": task, "task_provenance": "user-provided", "files": [], "notes": [],
        "limitations": LIMITATIONS,
        "omitted": {"files": len(matches), "notes": len(note_matches),
                    "details": sum(len(item[3].get("symbols", [])) + len(item[3].get("imports", []))
                                   + item[3].get("semantic_omitted", 0) for item in matches),
                    "snippets": len(matches) if source else 0},
    }
    if len(render(document, markdown)) > budget:
        raise MindPortError("Byte budget is too small for the required task and state fields. Increase --budget.")

    def include(item: dict, count: str, target: list) -> bool:
        target.append(item)
        document["omitted"][count] -= 1
        if len(render(document, markdown)) <= budget:
            return True
        target.pop()
        document["omitted"][count] += 1
        return False

    for _, _, note in sorted(note_matches)[:32]:
        include(note, "notes", document["notes"])
    for _, _, reasons, file, _ in sorted(matches)[:64]:
        item = {key: value for key, value in file.items()
                if key not in ("symbols", "imports", "semantic_omitted", "sha256")}
        item.update(selected_because=reasons, symbols=[], imports=[])
        if not include(item, "files", document["files"]):
            continue
        for group in ("symbols", "imports"):
            details = sorted(file.get(group, []), key=lambda detail: (
                not bool(tokens(encode(detail)) & terms), detail["line"],
            ))
            for detail in details[:24]:
                include(detail, "details", item[group])
        if source:
            try:
                data = read_file(root, safe_parts(file["path"]))
                if hashlib.sha256(data).hexdigest() == file["sha256"] and not MARKER.search(data):
                    item["source_excerpt"] = "\n".join(data.decode("utf-8-sig").splitlines()[:20])[:1200]
                    item["source_excerpt_truncated"] = item["source_excerpt"] != data.decode("utf-8-sig")
                    document["omitted"]["snippets"] -= 1
                    if len(render(document, markdown)) > budget:
                        del item["source_excerpt"], item["source_excerpt_truncated"]
                        document["omitted"]["snippets"] += 1
            except (OSError, ValueError, MindPortError):
                pass
    return render(document, markdown)
