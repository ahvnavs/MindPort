"""Command-line entry points for repository exploration."""

import argparse
import json

from . import explore, store
from .presentation import print_text
from .repository import MindPortError, safe_parts

COMMANDS = ("map", "search", "dependencies", "dependents", "trace", "impact", "ui")


def bounded(low, high):
    def parse(value):
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"expected a number between {low} and {high}")
        return number
    return parse


def configure(commands):
    descriptions = {
        "map": "Summarize indexed files, symbols and imports",
        "search": "Find code and recorded engineering memory",
        "dependencies": "Show outgoing static imports",
        "dependents": "Show files with incoming static imports",
        "trace": "Follow import relationships across multiple files",
        "impact": "Find potentially affected files and associated memory",
        "ui": "Open the terminal explorer or print a dashboard snapshot",
    }
    for name in COMMANDS:
        command = commands.add_parser(name, help=descriptions[name], description=descriptions[name])
        command.add_argument("--json", action="store_true", help="Emit JSON")
        command.add_argument("--format", choices=("text", "json"), default="text")
        if name == "ui":
            command.add_argument("--snapshot", action="store_true", help="Print the Home view and exit")
            command.add_argument("--theme", choices=("dark", "light", "mono"), default="dark")
            command.add_argument("--no-color", action="store_true")
            continue
        command.add_argument("--limit", type=bounded(1, 200), default=30, help="Limit per result group")
        if name in ("map", "trace", "impact"):
            command.add_argument("--depth", type=bounded(1, explore.MAX_DEPTH),
                                 default={"map": 2, "trace": 3, "impact": 8}[name])
        if name == "map":
            command.add_argument("--path", default="", help="Repository-relative file or directory")
        elif name == "search":
            command.add_argument("query")
            command.add_argument("--type", choices=explore.TYPES)
        else:
            command.add_argument("reference", nargs="+" if name == "impact" else None)
            if name == "trace":
                command.add_argument("--direction", choices=("incoming", "outgoing"), default="outgoing")


def graph_from(db, root, observation=None, inspection=None):
    try:
        return explore.Explorer(db, root, observation, inspection)
    except (KeyError, TypeError, IndexError, AttributeError):
        raise MindPortError("Invalid explorer data. Preserve the database and restore a known-good backup.") from None


def load(root):
    with store.connect(root, migrate=False) as db:
        return graph_from(db, root)


def run(root, args):
    if args.command == "ui":
        from . import terminal
        terminal.run(root, args)
        return
    graph = load(root)
    if args.command == "map":
        prefix = "/".join(safe_parts(args.path)) if args.path else ""
        result = graph.repository_map(args.depth, args.limit, prefix)
    elif args.command == "search":
        result = graph.search(args.query, args.type, args.limit)
    elif args.command == "impact":
        if len(args.reference) > 100:
            raise MindPortError("Use at most 100 impact references.")
        result = graph.impact(args.reference, args.depth, args.limit)
    else:
        direction = getattr(args, "direction", "incoming" if args.command == "dependents" else "outgoing")
        result = graph.relationships(args.reference, direction, getattr(args, "depth", 1), args.limit)
    if args.json or args.format == "json":
        print(json.dumps(result, ensure_ascii=True))
    else:
        for line in readable(result):
            print_text(line)


def describe_edge(item):
    detail = f" line {item['line']}" if "line" in item else ""
    target = item["to"] or item.get("module", "?")
    reason = f"; {item['reason']}" if "reason" in item else ""
    return f"{item['from']} -> {target}  [{item['type']}, {item['provenance']}{detail}{reason}]"


def readable(result):
    yield f"Index: {result['status']['freshness']}"
    if result["status"]["freshness"] != "fresh":
        yield "Run mindport scan to make repository facts available."
    elif skipped := result["status"]["observed"]["coverage_skipped"]:
        yield "Scan exclusions: " + ", ".join(f"{key} ({count})" for key, count in sorted(skipped.items()))
    if "indexed_files" in result:
        yield f"Indexed files: {result['indexed_files']} ({result['matching_files']} match)"
        yield "Languages: " + (", ".join(f"{name} ({count})" for name, count in result["languages"].items()) or "none")
        yield "Structure"
        for node in result["structure"]:
            yield "  " * (1 + node["label"].count("/")) + node["label"]
        yield "Important files • " + result["importance"]
        yield from ("  " + path for path in result["important_files"])
        yield "Symbols"
        for node in result["symbols"]:
            yield f"  {node['label']} ({node['kind']})  {node['path']}:{node['line']}"
        yield "Internal imports"
        yield from ("  " + describe_edge(item) for item in result["internal_dependencies"])
        yield f"Unresolved import candidates: {result['unresolved_imports']}"
    if "results" in result:
        if not result["results"]:
            yield "No matching code or memory."
        for item in result["results"]:
            yield f"{item['type']}  {item['label']}  [{item['provenance']}, {item['match']}]"
            yield f"  {item['id']}"
    if "relationships" in result:
        yield f"{result['direction'].capitalize()} imports for {result['subject']['path']}"
        yield result["scope"]
        if not result["relationships"]:
            yield "No resolved relationships in this direction."
        for item in result["relationships"]:
            yield f"  {item['file']} • {item['distance']} hop(s)"
            yield from ("    " + describe_edge(step) for step in item["path"])
        yield "Unresolved outgoing candidates"
        yield from ("  " + describe_edge(item) for item in result["unresolved_outgoing"])
        if result["unresolved_omitted"]:
            yield f"  Omitted: {result['unresolved_omitted']}"
        if result["recorded_incoming"]:
            yield "Recorded incoming associations"
            yield from ("  " + describe_edge(item) for item in result["recorded_incoming"])
        if result["recorded_omitted"]:
            yield f"  Recorded associations omitted: {result['recorded_omitted']}"
    if "direct_dependents" in result:
        yield "Potential impact of " + ", ".join(result["files"])
        for key in ("direct_dependents", "transitive_dependents", "recorded_associations",
                    "recorded_concerns", "potential_tests"):
            yield key.replace("_", " ").capitalize()
            for item in result[key]:
                if "record" in item:
                    node = item["record"]
                    yield f"  {node['label'][:240]} [{node['provenance']}]"
                else:
                    yield "  " + item["file"] + (f" [{item['reason']}]" if item.get("reason") else "")
                yield from ("    " + describe_edge(step) for step in item["path"])
        if result["unresolved_outgoing"]:
            yield "Unresolved outgoing candidates on associated files"
            yield from ("  " + describe_edge(item) for item in result["unresolved_outgoing"])
    if result.get("revisited_edges"):
        yield f"Revisited edges: {result['revisited_edges']}"
    if result.get("cycles"):
        yield "Cycles detected within the traversed relationships."
    if result.get("truncated") or result.get("coverage_limited"):
        yield "Traversal or output bounds were reached."
    if result.get("omitted"):
        yield f"Omitted: {result['omitted']}"
    yield from result["limitations"]
