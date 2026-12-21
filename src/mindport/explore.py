"""Read-only repository exploration over one freshness-checked index."""

from collections import Counter, defaultdict, deque
from datetime import datetime
import heapq
from pathlib import PurePosixPath
import re
import unicodedata

from . import continuity, store
from .context import tokens
from .repository import MindPortError, module_name, snapshot

TYPES = ("file", "symbol", "module", "note", "task", "decision", "checkpoint")
LIMITATIONS = [
    "Python AST imports are static candidates. Dynamic imports and runtime calls are outside coverage.",
    "Other languages have file-level coverage. Scan exclusions and parser limits can hide relationships.",
    "Recorded associations are claims. Imported records describe historical information.",
]
MAX_DEPTH = 12
MAX_VISITS = 10000


def edge(source, target, kind, provenance, **evidence):
    return {"from": source, "to": target, "type": kind, "provenance": provenance, **evidence}


def normalized(value):
    return unicodedata.normalize("NFKC", value)


def terms(value):
    return tokens(re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", normalized(value)))


def match(query, value, query_terms, *, identifier=False):
    value = normalized(value)
    folded = value.casefold()
    if query == folded:
        return 100, "exact match"
    if query in folded:
        return 40, "literal substring"
    overlap = sorted(query_terms & terms(value))
    if overlap and len(overlap) * (1 if identifier else 2) >= len(query_terms):
        complete = len(overlap) == len(query_terms)
        return (55 if complete else 10 + 20 * len(overlap) // len(query_terms),
                "matched terms " + ", ".join(overlap))
    if value.isidentifier() and len(query) >= 2:
        parts = re.split(r"_+|(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", value)
        if "".join(part[0] for part in parts if part).casefold() == query:
            return 8, "identifier initials"
    return 0, ""


class Explorer:
    def __init__(self, db, root, observation=None, inspection=None):
        observation = snapshot(root) if observation is None else observation
        self.status, files = store.inspect(db, root, observation) if inspection is None else inspection
        self.observation_signature = store.signature(*observation)
        self.files = {item["path"]: item for item in files}
        self.tasks = continuity.tasks(db)
        self.notes = store.notes(db)
        self.latest_checkpoints = {}
        self.history = []
        for key, history in continuity.project_records(db).items():
            for item in history:
                self.history.append(item)
                if item["kind"] == "checkpoint":
                    self.latest_checkpoints[key] = item
        self.history.sort(key=lambda item: (datetime.fromisoformat(item["created_at"]), item["task_id"],
                                            item["sequence"], item["id"]))
        self.nodes = {}
        self.children = defaultdict(list)
        self.outgoing = defaultdict(list)
        self.incoming = defaultdict(list)
        self.unresolved = defaultdict(list)
        self.associations = defaultdict(list)
        self.references = defaultdict(list)
        self.node("directory:.", "directory", ".", provenance="observed")
        for path, file in self.files.items():
            self.index_file(path, file)
        for record in [*self.notes, *self.tasks["tasks"], *self.history]:
            self.index_record(record)

    def node(self, key, node_type, label, **details):
        self.nodes[key] = {"id": key, "type": node_type, "label": label, **details}
        return key

    def child(self, parent, child, kind, provenance, **details):
        self.children[parent].append(edge(parent, child, kind, provenance, **details))

    def index_file(self, path, file):
        parent = "directory:."
        for directory in reversed(PurePosixPath(path).parents):
            if str(directory) == ".":
                continue
            key = f"directory:{directory}"
            if key not in self.nodes:
                self.node(key, "directory", str(directory), provenance="observed")
                self.child(parent, key, "contains", "observed")
            parent = key
        key = self.node(f"file:{path}", "file", path, path=path, provenance="observed",
                        language=file["language"], bytes=file["bytes"],
                        semantic_status=file.get("semantic_status", "unknown"))
        self.child(parent, key, "contains", "observed")
        self.references[PurePosixPath(path).name].append(key)
        symbol_parent = key
        module = module_name(path) if file["language"] == "Python" else None
        if module:
            symbol_parent = self.node(f"module:{path}", "module", module, path=path,
                                      provenance="static inference")
            self.child(key, symbol_parent, "module candidate", "static inference")
            self.references[module].append(symbol_parent)
        scopes = {}
        for slot, symbol in enumerate(file.get("symbols", [])):
            name = symbol["qualified_name"]
            scope = name.rpartition(".")[0]
            kind = symbol["kind"]
            parent_key = scopes.get(scope, symbol_parent)
            if scope in scopes and self.nodes[parent_key]["kind"] == "class" and kind.endswith("function"):
                kind = kind.replace("function", "method")
            symbol_key = self.node(f"symbol:{path}:{symbol['line']}:{slot}", "symbol", name,
                                   path=path, line=symbol["line"], kind=kind,
                                   provenance="observed Python AST")
            scopes[name] = symbol_key
            self.child(parent_key, symbol_key, "defines", "observed Python AST",
                       path=path, line=symbol["line"])
            aliases = {name, symbol["name"]}
            if module:
                aliases.add(f"{module}.{name}")
            for alias in sorted(aliases):
                self.references[alias].append(symbol_key)
        seen = set()
        for item in file.get("imports", []):
            details = {"line": item["line"], "module": item["module"]}
            if "column" in item:
                details["column"] = item["column"]
            details.update({name: item[name] for name in ("name", "alias", "scope") if name in item})
            target = item.get("relationship", {}).get("target")
            occurrence = (target, *details.items())
            if occurrence in seen:
                continue
            seen.add(occurrence)
            if target in self.files:
                relationship = edge(path, target, "resolved internal import", "static inference", **details)
                self.outgoing[path].append(relationship)
                self.incoming[target].append(relationship)
            else:
                self.unresolved[path].append(edge(path, None, "static import candidate", "unresolved",
                                                 reason=item.get("resolution", "no indexed target"),
                                                 **details))

    def index_record(self, record):
        kind = record.get("kind", "task")
        if "state" in record:
            kind = "task"
        elif "task_id" not in record and kind != "decision":
            kind = "note"
        label = next((record[key] for key in ("title", "summary", "content", "outcome") if record.get(key)),
                     kind)
        key = self.node(f"{kind}:{record['id']}", kind, label, provenance=record["provenance"],
                        record=record)
        for path in record.get("paths", []):
            indexed = path in self.files
            reference = f"file:{path}" if indexed else f"reference:{path}"
            if not indexed:
                self.node(reference, "reference", path, provenance="recorded reference")
            provenance = "historical imported claim" if record["provenance"] == "imported" else "user-authored"
            relationship = edge(key, reference, f"{kind} file association", provenance,
                                path=path, indexed=indexed)
            self.children[key].append(relationship)
            self.associations[path].append(relationship)

    def resolve(self, reference):
        if reference in self.files:
            return self.nodes[f"file:{reference}"]
        matches = self.references.get(reference, [])
        if reference in self.nodes and self.nodes[reference]["type"] in ("file", "module", "symbol"):
            return self.nodes[reference]
        if not matches:
            advice = " Run mindport scan." if self.status["freshness"] != "fresh" else ""
            raise MindPortError(f"No indexed file, module, or symbol matches {reference!r}.{advice}")
        if len(matches) > 1:
            options = ", ".join(matches[:10])
            raise MindPortError(f"Ambiguous reference {reference!r}. Use an explicit ID: {options}"
                                f" ({len(matches)} matches).")
        return self.nodes[matches[0]]

    def base(self):
        return {"status": self.status, "limitations": LIMITATIONS}

    def repository_map(self, depth, limit, prefix=""):
        paths = [path for path in self.files if not prefix or path == prefix or path.startswith(prefix + "/")]
        paths_set = set(paths)
        tree = [node for node in self.nodes.values() if
                (node["type"] == "file" and node["path"] in paths_set or
                 node["type"] == "directory" and node["label"] != "." and
                 (not prefix or node["label"] == prefix or node["label"].startswith(prefix + "/"))) ]
        tree.sort(key=lambda node: (node["label"].count("/"), node["label"]))
        visible = [node for node in tree if node["label"].count("/") < depth + prefix.count("/")]
        important = heapq.nsmallest(limit, paths, key=lambda path: (
            -len(self.incoming[path]), not bool(self.outgoing[path]), path))
        symbols = [node for node in self.nodes.values() if node["type"] == "symbol" and node["path"] in paths_set]
        edges = [relationship for path in paths for relationship in self.outgoing[path]]
        visible_ids = {node["id"] for node in visible[:limit] + symbols[:limit]}
        structure_relationships = [item for links in self.children.values()
                                   for item in links if item["to"] in visible_ids
                                   and item["type"] in ("contains", "defines")]
        module_ids = {item["from"] for item in structure_relationships if item["from"].startswith("module:")}
        structure_relationships.extend(item for key in sorted(module_ids)
                                       for item in self.children[f"file:{self.nodes[key]['path']}"]
                                       if item["to"] == key)
        relationship_nodes = sorted({key for item in structure_relationships[:limit]
                                     for key in (item["from"], item["to"])} - visible_ids)
        return {**self.base(), "indexed_files": len(self.files), "matching_files": len(paths),
                "languages": dict(sorted(Counter(self.files[path]["language"] or "Unrecognized"
                                                  for path in paths).items())),
                "structure": visible[:limit], "important_files": important,
                "structure_relationships": structure_relationships[:limit],
                "relationship_nodes": [self.nodes[key] for key in relationship_nodes],
                "importance": "Ranked by incoming indexed imports, then outgoing imports and path.",
                "symbols": symbols[:limit], "internal_dependencies": edges[:limit],
                "unresolved_imports": sum(len(self.unresolved[path]) for path in paths),
                "omitted": {"structure": len(tree) - min(limit, len(visible)),
                            "symbols": max(0, len(symbols) - limit),
                            "structure_relationships": max(0, len(structure_relationships) - limit),
                            "important_files": max(0, len(paths) - limit),
                            "internal_dependencies": max(0, len(edges) - limit),
                            "index_semantics": sum(self.files[path].get("semantic_omitted", 0) for path in paths)}}

    def search(self, query, kind=None, limit=30):
        query = normalized(query.strip())
        if not query or len(query) > 512:
            raise MindPortError("Enter a search query of 1–512 characters.")
        query_terms = terms(query)
        query = query.casefold()
        hits = []
        for key, node in self.nodes.items():
            if node["type"] not in TYPES or (kind and node["type"] != kind):
                continue
            fields = {"label": node["label"]}
            identifier = node["type"] in ("file", "module", "symbol")
            record = node.get("record", {})
            for name in ("goal", "description", "content", "summary", "rationale"):
                if record.get(name):
                    fields[name] = record[name]
            score, field, reason = max((score, name, reason) for name, value in fields.items()
                                       for score, reason in [match(query, value, query_terms, identifier=identifier)])
            if score:
                hits.append({"id": key, "type": node["type"], "label": node["label"][:240],
                             "path": node.get("path"), "provenance": node["provenance"],
                             "match": f"{field}: {reason}", "score": score})
        return {**self.base(), "results": heapq.nsmallest(limit, hits, key=lambda hit: (
            -hit["score"], hit["label"].casefold(), hit["id"])),
                "omitted": max(0, len(hits) - limit)}

    def walk(self, starts, direction, depth, limit=None):
        adjacent = self.outgoing if direction == "outgoing" else self.incoming
        paths = dict.fromkeys(starts, ())
        pending = deque(starts)
        results = []
        reported_self = set()
        repeated = 0
        truncated = False
        while pending:
            path = pending.popleft()
            route = paths[path]
            if len(route) == depth:
                truncated |= bool(adjacent[path])
                continue
            for relationship in adjacent[path]:
                target = relationship["to" if direction == "outgoing" else "from"]
                if target in paths:
                    repeated += 1
                    if limit is not None and not route and target == path and path not in reported_self:
                        reported_self.add(path)
                        if len(results) < limit:
                            results.append({"file": path, "distance": 1, "path": [relationship],
                                            "revisited": True})
                        else:
                            truncated = True
                    continue
                if len(paths) >= MAX_VISITS:
                    truncated = True
                    continue
                new_route = (*route, relationship)
                paths[target] = new_route
                pending.append(target)
                if limit is None:
                    continue
                if len(results) < limit:
                    results.append({"file": target, "distance": len(new_route),
                                    "path": list(new_route), "revisited": False})
                else:
                    truncated = True
        return paths, results, repeated, truncated

    def has_cycle(self, paths, direction, depth):
        adjacent = self.outgoing if direction == "outgoing" else self.incoming
        degrees = dict.fromkeys(paths, 0)
        targets = defaultdict(list)
        for path in paths:
            if len(paths[path]) >= depth:
                continue
            for item in adjacent[path]:
                target = item["to" if direction == "outgoing" else "from"]
                if target in degrees:
                    degrees[target] += 1
                    targets[path].append(target)
        pending = deque(path for path, degree in degrees.items() if degree == 0)
        removed = 0
        while pending:
            removed += 1
            for target in targets[pending.popleft()]:
                degrees[target] -= 1
                if degrees[target] == 0:
                    pending.append(target)
        return removed < len(paths)

    def relationships(self, reference, direction, depth, limit):
        subject = self.resolve(reference)
        paths, related, repeated, truncated = self.walk([subject["path"]], direction, depth, limit)
        unresolved = [item for path in paths for item in self.unresolved[path]]
        associations = self.associations[subject["path"]] if direction == "incoming" else []
        return {**self.base(), "subject": subject, "direction": direction, "depth": depth,
                "scope": "Imports are file-level, including when a symbol or module identifies the file.",
                "relationships": related, "revisited_edges": repeated, "truncated": truncated,
                "cycles": self.has_cycle(paths, direction, depth),
                "unresolved_outgoing": unresolved[:limit], "unresolved_omitted": max(0, len(unresolved) - limit),
                "recorded_incoming": associations[:limit], "recorded_omitted": max(0, len(associations) - limit)}

    def impact(self, references, depth, limit):
        starts = sorted({self.resolve(reference)["path"] for reference in references})
        routes, _, repeated, truncated = self.walk(starts, "incoming", depth)
        direct = []
        transitive = []
        records = []
        related_tests = []
        for path, route in routes.items():
            item = {"file": path, "path": list(route)}
            if route:
                (direct if len(route) == 1 else transitive).append(item)
            for relationship in self.associations[path]:
                node = self.nodes[relationship["from"]]
                records.append({"record": node, "via_file": path, "path": [*route, relationship]})
            if is_test(path):
                related_tests.append({**item, "reason": "indexed import path" if route else "selected file"})
        # An exact test naming convention is a heuristic even when an import path is absent.
        stems = {PurePosixPath(path).stem for path in starts}
        test_names = {name for stem in stems for name in (f"test_{stem}", f"{stem}_test")}
        related_tests.extend({"file": path, "path": [], "reason": "filename heuristic"}
                             for path in self.files if path not in routes and is_test(path)
                             and PurePosixPath(path).stem in test_names)
        concerns = []
        task_paths = {}
        for item in records:
            node = item["record"]
            claim = node["record"]
            task_key = claim.get("task_id") if node["type"] == "decision" else claim["id"]
            if node["type"] in ("task", "decision") and task_key:
                path_to_task = item["path"]
                if node["type"] == "decision":
                    task_node = self.nodes.get(f"task:{task_key}", {})
                    provenance = ("historical imported claim" if task_node.get("provenance") == "imported"
                                  else "user-authored")
                    path_to_task = [*path_to_task, edge(f"task:{task_key}", node["id"],
                                                       "task records decision", provenance)]
                if task_key not in task_paths or len(path_to_task) < len(task_paths[task_key]):
                    task_paths[task_key] = path_to_task
            if claim.get("kind") in ("problem", "constraint"):
                concerns.append(item)
        for record in self.history:
            if record["kind"] == "checkpoint" and record["task_id"] in task_paths and record.get("blockers"):
                relationship = edge(f"checkpoint:{record['id']}", f"task:{record['task_id']}",
                                    "recorded checkpoint for task", "historical")
                concerns.append({"record": {**self.nodes[f"checkpoint:{record['id']}"],
                                            "label": record["blockers"]},
                                 "path": [*task_paths[record["task_id"]], relationship]})
        unresolved = [item for path in routes for item in self.unresolved[path]]
        groups = {"direct_dependents": direct, "transitive_dependents": transitive,
                  "recorded_associations": records, "recorded_concerns": concerns, "potential_tests": related_tests,
                  "unresolved_outgoing": unresolved}
        return {**self.base(), "files": starts, "depth": depth, "revisited_edges": repeated,
                "coverage_limited": truncated, "direction": "incoming",
                "cycles": self.has_cycle(routes, "incoming", depth),
                **{key: rows[:limit] for key, rows in groups.items()},
                "omitted": {key: max(0, len(rows) - limit) for key, rows in groups.items()}}


def is_test(path):
    parsed = PurePosixPath(path)
    return ("tests" in parsed.parts or parsed.stem.startswith("test_") or
            parsed.stem.endswith(("_test", ".test", ".spec")))
