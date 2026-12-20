# Milestone 003. Task continuity

The starting checkout matched the independently accepted foundation commit
`47c1c8d07082700cd3fe34b1cdd96bbfcefc7fe2`. Project notes, Git and AST
indexing, privacy checks, retrieval, and version 1 query handoffs remain
available alongside task continuity.

## Implemented workflow

- Start, select, update, pause, activate, complete or abandon a project task.
  Each task records an objective, description, acceptance criteria, relative
  file references, timestamps and a bounded local baseline.
- Append task-scoped decisions, checkpoints and attributed evidence. The
  checkpoint keeps authored progress separate from a sampled repository
  observation and eligible file changes.
- Resume with the latest useful progress, blockers, next action, previous
  decisions and evidence, freshness and ranked repository context.
- Preview or write a version 2 JSON or Markdown handoff. Inspect JSON without
  a checkout, preview the import against a destination, and apply explicitly.
  Foreign project identity requires a separate flag. Duplicate records are
  recognized and conflicts abort before any partial publication.

The [CLI reference](../cli.md), [tutorial](../continuation-tutorial.md),
[contracts](../contracts.md) and [threat model](../threat-model.md) document
the commands, history semantics, portable format and trust boundaries.

## Independent processes

The installed CLI ran [the continuity demo](../../examples/continuity_demo.py)
against a synthetic authentication and routing project. Session A captured a
baseline, started the task, recorded a scoped decision, modified authentication,
and added a checkpoint and reported test outcome. Session B began in fresh CLI
processes. It recovered the task and next action, observed a stale index with
indexed source facts withheld, changed routing and tests, and appended a
checkpoint with a blocker and unfinished regression test.

Session C wrote and inspected a JSON handoff from a separate directory. It
initialized a separate local store and clone, previewed import, then explicitly
approved the foreign project. Two checkpoints, one decision and one evidence
record survived. Evidence was imported with the original user-reported label.
A local destination scan independently restored fresh file and symbol facts.
The automation exercised processes and stores. No coding model was invoked.

| Measured UTF-8 artifact | Bytes |
| --- | ---: |
| Eligible repository corpus | 67,671 |
| Markdown handoff | 5,315 |
| JSON handoff | 9,130 |
| JSON resume after import and independent scan | 9,254 |

All artifacts fit the 12,288-byte budget. Repeated destination resumes were
byte-identical. [Machine-readable measurements](continuity-demo-measurements.json)

## Verification

The complete 24-test local suite ran against the installed wheel, including the
17 accepted foundation tests and seven continuity integration tests. Tests
exercised concurrent checkpoint writers, project/task separation, moved and
unrelated revisions, stale facts, provenance, strict byte limits, malicious and
oversized input, and an injected SQLite write failure that rolled back the
entire import. The native matrix installs both build formats, runs the complete
suite, and exercises the installed continuity demo. [Native CI](https://github.com/ahvnavs/MindPort/actions/workflows/ci.yml)

A separate migration check initialized a real database with the accepted schema
2 executable. Opening it with the continuity wheel advanced it to schema 3.
The project identity, binding row, project note, and serialized scan were
preserved. The scan remained fresh and the initial task list was empty.

Imports carry selected task records. Local repository facts must be
independently scanned. Endpoint comparisons are bounded, possible renames
are content-based hints, historical Git ancestry can be unknown, and evidence
claims remain attributed. Hand-offs can contain hostile text and secret
filtering is heuristic. No formal release was published.
