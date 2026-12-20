# Storage and provenance

SQLite schema version 2 uses one project identity row, one replaceable scan row,
a separate notes table, and a worktree binding. A random project ID persists for its initialized
store. A digest of the canonical worktree path chooses the private database
directory. Renames and clones select different stores. The database records
filesystem identities for the root and its Git marker and rejects a replacement
at the same path when those identities differ. The first successful command on
a schema version 1 store adopts the current worktree identity and preserves notes.
Back up the store before using it with a different version. Each note has a UUID,
UTC timestamp, kind, content and optional relative references. The store allows
2,000 notes of up to 4,096 UTF-8 bytes each. File references may refer to planned
files and are never opened by the notes command.

Observed file facts refer to paths. Python AST locations are one-based,
definitions carry qualified names and synchronous/asynchronous kinds, and
explicit aliases and lexical import scopes are recorded where present. Import declarations come from the AST. A unique local module candidate
is a derived relationship. Competing local modules and detected package-member
ambiguity suppress the edge. The scanner does not load module search paths or
resolve dynamic calls. Unknown languages, unsupported encodings and parse
failures carry no inferred semantics. Each Python file keeps up to 128 symbols
and 128 import declarations. Explicit notes are user-provided claims.

Freshness compares eligible path fingerprints and Git revision, staged state,
scan coverage, and a scanner contract revision. Stale and unscanned export
requests retain observed working-tree summary and relevant user notes, while
indexed file facts are withheld. Scan again after changes or an index-policy
upgrade. The working-tree summary compares eligible raw file bytes
with Git index object IDs and ignores mode-only changes, filters and excluded
file edits. State is sampled and may change immediately after inspection.
SQLite serializes writers with a five-second busy timeout and rolls back
interrupted writes. Concurrent source edits can cause a scan to be rejected.
Readers may hold an older transaction snapshot during an overlapping scan.

For recovery, stop MindPort commands, preserve the database and any SQLite
journal, and restore a known-good backup or use a compatible version. A new
private `MINDPORT_HOME` can rebuild repository facts while keeping the old
store available for note recovery.

Version 1 JSON exports contain project and repository status, task and
`task_provenance`, ranked file and note arrays, coverage limitations, and
omitted counts. The status includes `freshness` and `repository_facts`.
The `omitted` object counts matching items left out by retrieval caps or byte
budgets. It does not count low-confidence candidates filtered during ranking. Markdown
presents the same brief with task, evidence and memory sections. Byte budgets
include all emitted bytes. Budgets too small for mandatory fields fail with
exit code 1 and no payload. Success is 0, operational errors are 1, invalid
CLI syntax is 2, and interrupts handled by the CLI return 130.

Handoffs are portable documents for inspection. The CLI has no import or agent-memory restoration command.
