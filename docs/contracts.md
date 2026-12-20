# Storage and provenance

SQLite schema version 1 uses one project identity row, one replaceable scan row,
and a separate notes table. A random project ID persists for its initialized
store. A digest of the canonical worktree path chooses the private database
directory. Renames and clones select different stores. Each note has a UUID,
UTC timestamp, kind, content and optional relative references. The store allows
2,000 notes of up to 4,096 UTF-8 bytes each. File references may refer to planned
files and are never opened by the notes command.

Observed file facts refer to paths, with AST locations using one-based line
numbers. Import declarations come from the AST. A unique local module candidate
is a derived relationship. Unknown languages, unsupported encodings and parse
failures carry no inferred semantics. Each Python file keeps up to 128 symbols
and 128 import declarations. Explicit notes are user-provided claims.

Freshness compares eligible path fingerprints and Git revision, staged state,
and scan coverage. The working-tree summary compares eligible raw file bytes
with Git index object IDs and ignores mode-only changes, filters and excluded
file edits. State is sampled and may change immediately after inspection.
SQLite serializes writers with a five-second busy timeout and rolls back
interrupted writes. Concurrent source edits can cause a scan to be rejected.
Readers may hold an older transaction snapshot during an overlapping scan.

For recovery, stop MindPort commands, preserve the database and any SQLite
journal, and restore a known-good backup or use a compatible version. A new
private `MINDPORT_HOME` can rebuild repository facts while keeping the old
store available for note recovery.

Version 1 JSON exports contain project and repository status, task, ranked
file and note arrays, coverage limitations, and omitted counts. Markdown
presents the same brief with task, evidence and memory sections. Byte budgets
include all emitted bytes. Budgets too small for mandatory fields fail with
exit code 1 and no payload. Success is 0, operational errors are 1, invalid
CLI syntax is 2, and interrupts handled by the CLI return 130.
