# Storage and provenance

Foundation SQLite schema version 2 uses one project identity row, one replaceable scan row,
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

## Schema 3 and task records

Schema 3 adds task, selection, and continuity tables. Opening a schema 2 store
creates these tables in one immediate transaction. The project identity,
worktree binding, notes, and saved scan remain intact. Back up the entire
private database directory while MindPort is idle before upgrading. An older
client requires the pre-upgrade backup. Interrupted migrations roll back.

Tasks have stable IDs and states. Planned tasks may activate or be abandoned.
Active tasks may pause, complete or be abandoned. Paused tasks may activate,
complete or be abandoned. Completed and abandoned states are terminal. Task
selection works for any state and is independent of lifecycle.

Each local task retains an eligible baseline manifest with a 256 KiB path/digest
budget. Changes compare it with the current endpoint. Missing imported baselines
have explicitly unavailable comparisons. Checkpoints, decisions and evidence
append to one task's history. A checkpoint includes user claims and a
separately attributed observation. A verification entry records a claim labeled
`user-reported`, `imported`, `static-analysis`, or `unverified-assumption`.
These labels describe supplied evidence. MindPort observes Git and parses
files locally without executing verification commands. Imported records carry
`imported_from` plus the original claim label.

## Version 2 continuity documents

The JSON envelope has `format: "mindport-continuity"`, `version: 2`, and
`type: "resume"` or `"handoff"`. It includes the project ID and name,
`source_revision`, task definition and provenance, current local `status`,
baseline `comparison`, and a derived `next_action`. It also contains progress
projections, scoped decisions, selected checkpoints, evidence, references,
relevant project memory and source facts, limitations, and omission counts.
The task, criteria, current summary and safety framing must fit or output
fails with no artifact. Older history and detail are conditional on the budget.

Import only accepts version 2 JSON up to 1 MiB. Accepted fields are projected
into the task definition and supported immutable records. Repository facts,
presentation fields, project-wide notes, and baseline manifests are ignored.
Imports record source IDs, never adopt the source project ID, never set task
selection, and require evidence checkpoint references to resolve to a checkpoint
within the pack or already stored for the same destination task and accepted
source scope. Older partial packs can be inspected even when their dependencies
cannot yet be imported. Exact existing IDs and bodies deduplicate. A differing body or
ownership conflict requires resolution outside import; the transaction applies
nothing. Foreign project imports require `--allow-other-project` in addition
to `--apply`. A matching claimed project ID and revision prove neither origin
nor authorship. A matching-ID pack that would add a task or records requires
`--allow-unverified-source`. An exact same-project no-op needs no additional
authorization. Dry run reports identity as unverified and never upgrades a
legacy store. Run `mindport init` separately if an upgrade is required.

The `transfer_scope` is always `selected-history`, even when all locally
available records happen to fit. Included JSON task history records are whole.
Inspection and import preview expose omitted counts and referenced checkpoints
outside the artifact. New compact exports withhold linked evidence unless the
checkpoint also fits. There is no complete history backup/export mode.

Evidence records created by the audited engine retain an eligible snapshot
fingerprint and source revision when available. Linked evidence references the
checkpoint's sampled endpoint. Resume distinguishes a matching eligible
snapshot, a different eligible snapshot, unavailable alignment, and imported
historical claims. Exit codes are reported separately from free-form outcomes.
An outcome reporting success alongside a nonzero exit code remains visible as
an unresolved discrepancy. Alignment never verifies that a command actually ran.

Local progress follows local append order and takes precedence over imported
checkpoint timestamps for resume. Imported records remain inspectable in
historical order and retain their provenance across exports. Tasks can receive
new retrospective entries after closure; earlier history remains immutable.
A newly eligible file is labeled as entering coverage. A departed file is
labeled deleted only when safe path inspection also finds it absent.

## Exploration projections

The explorer reads the existing schema and emits transient JSON projections.
Stored scans carry an analysis version. Scans from the previous version are
stale until rebuilt. The database schema, observation signature and portable
task-handoff format keep their existing versions. Files and symbols appear only
when the local scan is fresh.
A resolved import has `from` (importer path), `to` (imported path), `type`,
`provenance`, source line, zero-based UTF-8 byte column and import text.
The column distinguishes separate import occurrences on the same line.
Unresolved import candidates have
`to: null` and a separate reason. Structure uses graph node IDs. Recorded
associations carry an indexed flag for path availability and identify their
claim provenance. Omission counts and traversal flags report output bounds.
These projections are inspection results. Versioned task handoffs remain the
interchange format.
